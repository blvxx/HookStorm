"""Native desktop shell for the local HookStorm console.

The desktop shell deliberately reuses the existing loopback HTTP UI and Python
execution core. Qt is an optional dependency and is imported only when the
desktop entry point is launched.
"""

from __future__ import annotations

import os
import sys
import threading
from collections.abc import Mapping
from pathlib import Path

from hookstorm import __version__
from hookstorm.ui import create_server


def user_data_directory(
    *,
    platform: str | None = None,
    environ: Mapping[str, str] | None = None,
    home: Path | None = None,
) -> Path:
    """Return the per-user HookStorm data directory without extra dependencies."""
    current_platform = sys.platform if platform is None else platform
    environment = os.environ if environ is None else environ
    user_home = Path.home() if home is None else Path(home)

    if current_platform == "win32":
        base = environment.get("LOCALAPPDATA") or environment.get("APPDATA")
        root = Path(base) if base else user_home / "AppData" / "Local"
    elif current_platform == "darwin":
        root = user_home / "Library" / "Application Support"
    else:
        root = Path(environment.get("XDG_DATA_HOME", user_home / ".local" / "share"))

    return root / "HookStorm"


def run_desktop(*, smoke_test: bool = False) -> int:
    """Start the local engine and display it in a native Qt WebEngine window."""
    try:
        from PySide6.QtCore import QTimer, QUrl
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtWidgets import QApplication, QMainWindow, QStatusBar
    except ImportError:
        print(
            'The desktop interface requires the optional dependency. '
            'Install it with: python -m pip install "hookstorm[desktop]"',
            file=sys.stderr,
        )
        return 2

    data_dir = user_data_directory()
    scenarios_dir = data_dir / "scenarios"
    scenarios_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)

    try:
        server = create_server(
            scenarios_dir=scenarios_dir,
            history_db=data_dir / "history.sqlite3",
            evidence_dir=data_dir,
            port=0,
        )
    except (OSError, ValueError) as exc:
        print(f"HookStorm could not start its local engine: {exc}", file=sys.stderr)
        return 2

    server_thread = threading.Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": 0.25},
        name="hookstorm-local-engine",
        daemon=True,
    )
    server_thread.start()
    stopped = False

    def stop_server() -> None:
        nonlocal stopped
        if stopped:
            return
        stopped = True
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=3)

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("HookStorm")
    app.setApplicationVersion(__version__)

    class MainWindow(QMainWindow):
        def __init__(self) -> None:
            super().__init__()
            self.setWindowTitle(f"HookStorm {__version__}")
            self.resize(1280, 860)
            self.setMinimumSize(820, 600)

            view = QWebEngineView(self)
            if smoke_test:
                view.loadFinished.connect(self._smoke_load_finished)
            view.setUrl(QUrl(f"http://127.0.0.1:{server.server_port}/"))
            self.setCentralWidget(view)
            self._smoke_loaded = False

            status = QStatusBar(self)
            status.showMessage("Local-only mode · data stays on this device")
            self.setStatusBar(status)

        def _smoke_load_finished(self, ok: bool) -> None:
            self._smoke_loaded = bool(ok)
            if smoke_test:
                app.quit()

        def smoke_loaded(self) -> bool:
            return self._smoke_loaded

        def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
            stop_server()
            event.accept()

    window = MainWindow()
    window.show()
    if smoke_test:
        QTimer.singleShot(15_000, app.quit)
    try:
        app.exec()
        return 0 if not smoke_test or window.smoke_loaded() else 3
    finally:
        stop_server()


def main() -> int:
    """Console entry point for launching the optional desktop shell."""
    if "--version" in sys.argv[1:]:
        if sys.stdout is not None:
            print(f"HookStorm {__version__}")
        return 0
    return run_desktop(smoke_test="--smoke-test" in sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
