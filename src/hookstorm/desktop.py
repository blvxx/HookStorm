"""Native desktop shell for the local HookStorm console.

The desktop shell deliberately reuses the existing loopback HTTP UI and Python
execution core. Qt is an optional dependency and is imported only when the
desktop entry point is launched.
"""

from __future__ import annotations

import os
import queue
import re
import sys
import tempfile
import threading
from collections.abc import Mapping
from pathlib import Path

from hookstorm import __version__
from hookstorm.data_backup import create_backup, restore_backup, verify_backup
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


def _safe_download_filename(candidate: str) -> str:
    """Keep a WebEngine-suggested filename inside the user-selected directory."""
    filename = (candidate or "").replace("\\", "/").rsplit("/", 1)[-1]
    filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", filename).strip(" .")
    if not filename:
        return "hookstorm-report"

    stem = filename.split(".", 1)[0].upper()
    if stem in {"CON", "PRN", "AUX", "NUL"} or re.fullmatch(r"(?:COM|LPT)[1-9]", stem):
        filename = "_" + filename

    if len(filename) > 180:
        suffix = Path(filename).suffix[:20]
        filename = filename[: 180 - len(suffix) - 1].rstrip(" .") + suffix
    return filename


def _run_tls_backend_smoke_test() -> int:
    """Verify that Qt can load a TLS backend in the packaged Windows application."""
    try:
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtNetwork import QSslSocket
    except ImportError:
        print("The packaged Qt TLS backend is unavailable.", file=sys.stderr)
        return 2

    _app = QCoreApplication.instance() or QCoreApplication(sys.argv[:1])
    available = {name.lower() for name in QSslSocket.availableBackends()}
    active_backend = QSslSocket.activeBackend().lower()

    if not QSslSocket.supportsSsl() or "schannel" not in available:
        print(
            "Qt could not initialize the packaged Schannel TLS backend.",
            file=sys.stderr,
        )
        return 3
    if active_backend != "schannel":
        print(
            f"Expected Qt Schannel backend, but Qt selected {active_backend or 'none'}.",
            file=sys.stderr,
        )
        return 3

    print("HookStorm desktop TLS backend is available: schannel.")
    return 0


class _LocalServerThread:
    """Own the local UI server thread and verify it has stopped before closing it."""

    def __init__(self, server, *, join_timeout: float = 3.0) -> None:
        self._server = server
        self._join_timeout = join_timeout
        self._thread: threading.Thread | None = None
        self._stopped = False

    @property
    def is_running(self) -> bool:
        """Whether the managed local UI server thread is currently serving."""
        return self._thread is not None and self._thread.is_alive() and not self._stopped

    def start(self) -> None:
        if self._stopped:
            raise RuntimeError("The local HookStorm server has already been stopped.")
        if self.is_running:
            raise RuntimeError("The local HookStorm server is already running.")

        thread = threading.Thread(
            target=self._server.serve_forever,
            kwargs={"poll_interval": 0.25},
            name="hookstorm-local-engine",
            daemon=True,
        )
        self._thread = thread
        try:
            thread.start()
        except RuntimeError:
            self._server.server_close()
            self._stopped = True
            raise

    def ensure_running(self) -> bool:
        """Restart the serving thread if it exited unexpectedly."""
        if self._stopped:
            return False
        if self.is_running:
            return True

        self._thread = None
        try:
            self.start()
        except RuntimeError:
            return False
        return True

    def stop(self) -> None:
        if self._stopped:
            return

        thread = self._thread
        if thread is None:
            self._server.server_close()
            self._stopped = True
            return

        if thread.is_alive():
            self._server.shutdown()

        thread.join(timeout=self._join_timeout)
        if thread.is_alive():
            raise RuntimeError(
                "The local HookStorm server did not stop within "
                f"{self._join_timeout:.1f} seconds; its listening socket remains open."
            )

        self._server.server_close()
        self._stopped = True


def run_desktop(*, smoke_test: bool = False) -> int:
    """Start the local engine and display it in a native Qt WebEngine window."""
    try:
        from PySide6.QtCore import QStandardPaths, QTimer, QUrl
        from PySide6.QtGui import QAction
        from PySide6.QtWebEngineCore import QWebEngineDownloadRequest
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtWidgets import (
            QApplication,
            QFileDialog,
            QMainWindow,
            QMessageBox,
            QPushButton,
            QStatusBar,
        )
    except ImportError:
        print(
            'The desktop interface requires the optional dependency. '
            'Install it with: python -m pip install "hookstorm[desktop]"',
            file=sys.stderr,
        )
        return 2

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("HookStorm")
    app.setApplicationVersion(__version__)

    smoke_downloads = (
        tempfile.TemporaryDirectory(prefix="hookstorm-desktop-download-")
        if smoke_test
        else None
    )
    try:
        data_dir = user_data_directory()
        scenarios_dir = data_dir / "scenarios"
        scenarios_dir.mkdir(parents=True, exist_ok=True)
        data_dir.mkdir(parents=True, exist_ok=True)

        def start_local_engine():
            engine = create_server(
                scenarios_dir=scenarios_dir,
                history_db=data_dir / "history.sqlite3",
                evidence_dir=data_dir,
                port=0,
            )
            supervisor = _LocalServerThread(engine)
            supervisor.start()
            return engine, supervisor

        server, local_server = start_local_engine()
    except (OSError, RuntimeError, ValueError) as exc:
        if smoke_downloads is not None:
            smoke_downloads.cleanup()
        print(f"HookStorm could not start its local engine: {exc}", file=sys.stderr)
        return 2

    def stop_server() -> bool:
        try:
            local_server.stop()
        except RuntimeError as exc:
            print(f"HookStorm local engine shutdown failed: {exc}", file=sys.stderr)
            return False
        return True

    class MainWindow(QMainWindow):
        def __init__(self) -> None:
            super().__init__()
            self.setWindowTitle(f"HookStorm {__version__}")
            self.resize(1280, 860)
            self.setMinimumSize(820, 600)
            self._smoke_loaded = False
            self._smoke_downloaded = False

            view = QWebEngineView(self)
            self._view = view
            if smoke_test:
                view.loadFinished.connect(self._smoke_load_finished)
            view.page().profile().downloadRequested.connect(self._handle_download)
            view.setUrl(QUrl(f"http://127.0.0.1:{server.server_port}/"))
            self.setCentralWidget(view)

            status = QStatusBar(self)
            status.showMessage("Local-only mode · data stays on this device")
            self.setStatusBar(status)

            data_menu = self.menuBar().addMenu("Data")
            self._backup_action = QAction("Create backup…", self)
            self._verify_action = QAction("Verify backup…", self)
            self._restore_action = QAction("Restore backup…", self)
            data_menu.addAction(self._backup_action)
            data_menu.addAction(self._verify_action)
            data_menu.addSeparator()
            data_menu.addAction(self._restore_action)
            self._backup_action.triggered.connect(self._create_backup)
            self._verify_action.triggered.connect(self._verify_backup)
            self._restore_action.triggered.connect(self._restore_backup)
            self._data_actions = (
                self._backup_action,
                self._verify_action,
                self._restore_action,
            )
            self._data_results = queue.Queue()
            self._data_thread = None
            self._data_busy = False
            self._restore_pending = False
            self._data_timer = QTimer(self)
            self._data_timer.setInterval(150)
            self._data_timer.timeout.connect(self._poll_data_task)

            reconnect = QPushButton("Reconnect", self)
            reconnect.setToolTip("Reconnect to the local HookStorm engine")
            reconnect.clicked.connect(self._reconnect_engine)
            status.addPermanentWidget(reconnect)
            self._reconnect_button = reconnect

            self._engine_monitor = QTimer(self)
            self._engine_monitor.setInterval(2000)
            self._engine_monitor.timeout.connect(self._monitor_engine)
            self._engine_monitor.start()

            if not smoke_test:
                view.loadFinished.connect(self._report_load_state)

        def _set_data_actions_enabled(self, enabled: bool) -> None:
            for action in self._data_actions:
                action.setEnabled(enabled)

        def _launch_data_task(self, label: str, operation, *, restore: bool = False) -> None:
            if self._data_busy:
                return
            if restore:
                self._view.setUrl(QUrl("about:blank"))
                app.processEvents()
                if not stop_server():
                    QMessageBox.warning(
                        self,
                        "HookStorm engine is busy",
                        "The local engine could not stop safely. No data was restored. Try again after reconnecting.",
                    )
                    self._view.setUrl(QUrl(f"http://127.0.0.1:{server.server_port}/"))
                    return

            self._data_busy = True
            self._restore_pending = restore
            self._set_data_actions_enabled(False)
            self.statusBar().showMessage(label)
            self._data_results = queue.Queue()

            def run_operation() -> None:
                try:
                    self._data_results.put((True, operation()))
                except Exception as exc:  # surfaced in the GUI without a traceback
                    self._data_results.put((False, str(exc)))

            self._data_thread = threading.Thread(
                target=run_operation,
                name="hookstorm-data-operation",
                daemon=True,
            )
            self._data_thread.start()
            self._data_timer.start()

        def _create_backup(self) -> None:
            download_location = QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.DownloadLocation
            )
            if not download_location or not Path(download_location).is_dir():
                download_location = str(Path.home())
            suggested = Path(download_location) / "hookstorm-backup.zip"
            selected, _ = QFileDialog.getSaveFileName(
                self,
                "Create HookStorm backup",
                str(suggested),
                "HookStorm backup (*.zip)",
            )
            if not selected:
                return
            destination = Path(selected)
            if destination.suffix.lower() != ".zip":
                destination = destination.with_suffix(".zip")
            self._launch_data_task(
                "Creating a local backup…",
                lambda: create_backup(data_dir, destination),
            )

        def _verify_backup(self) -> None:
            selected, _ = QFileDialog.getOpenFileName(
                self,
                "Verify HookStorm backup",
                str(Path.home()),
                "HookStorm backup (*.zip);;All files (*)",
            )
            if not selected:
                return
            archive = Path(selected)
            self._launch_data_task(
                "Checking backup integrity…",
                lambda: verify_backup(archive),
            )

        def _restore_backup(self) -> None:
            selected, _ = QFileDialog.getOpenFileName(
                self,
                "Restore HookStorm backup",
                str(Path.home()),
                "HookStorm backup (*.zip);;All files (*)",
            )
            if not selected:
                return
            archive = Path(selected)
            answer = QMessageBox.warning(
                self,
                "Replace local HookStorm data?",
                "Restoring this backup replaces the current scenarios, run history, and local evidence files. "
                "The archive will be checked before anything is replaced.\n\n"
                "Close any other HookStorm windows before continuing. This action cannot be undone from the app.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            self._launch_data_task(
                "Verifying the archive and restoring local data…",
                lambda: restore_backup(archive, data_dir),
                restore=True,
            )

        def _restart_local_engine(self) -> bool:
            nonlocal server, local_server
            try:
                server, local_server = start_local_engine()
            except (OSError, RuntimeError, ValueError) as exc:
                self.statusBar().showMessage(
                    f"Local engine could not restart after the data operation: {exc}",
                    15000,
                )
                QMessageBox.critical(
                    self,
                    "HookStorm could not reconnect",
                    "The data operation has finished, but the local engine could not restart. "
                    "Close and reopen HookStorm. Your restored files remain on this device.",
                )
                return False
            self._view.setUrl(QUrl(f"http://127.0.0.1:{server.server_port}/"))
            return True

        def _poll_data_task(self) -> None:
            try:
                succeeded, result = self._data_results.get_nowait()
            except queue.Empty:
                return
            self._data_timer.stop()
            if self._data_thread is not None:
                self._data_thread.join(timeout=0)
            self._data_thread = None
            self._data_busy = False
            self._set_data_actions_enabled(True)

            if self._restore_pending:
                self._restore_pending = False
                self._restart_local_engine()

            if not succeeded:
                self.statusBar().showMessage("Data operation failed.", 10000)
                QMessageBox.warning(self, "HookStorm data operation failed", str(result))
                return

            if isinstance(result, dict):
                if "path" in result:
                    details = f"File: {result['path']}\nFiles: {result.get('files', 0)}"
                    if "bytes" in result:
                        details += f"\nArchive size: {result['bytes']:,} bytes"
                    elif "uncompressed_bytes" in result:
                        details += f"\nUncompressed data: {result['uncompressed_bytes']:,} bytes"
                else:
                    details = (
                        f"Backup is valid.\nCreated: {result.get('created_at', 'unknown')}\n"
                        f"Files: {result.get('files', 0)}"
                    )
            else:
                details = str(result)
            self.statusBar().showMessage("Data operation completed successfully.", 10000)
            QMessageBox.information(self, "HookStorm data operation complete", details)

        def _report_load_state(self, ok: bool) -> None:
            if ok:
                self.statusBar().showMessage(
                    "Connected to the local HookStorm engine · data stays on this device",
                    6000,
                )
                self._reconnect_button.setEnabled(True)
            else:
                self.statusBar().showMessage(
                    "The local engine is unavailable. Select Reconnect to try again.",
                    12000,
                )
                self._reconnect_button.setEnabled(True)

        def _reconnect_engine(self) -> None:
            if not local_server.ensure_running():
                self.statusBar().showMessage(
                    "The local engine could not be restarted. Close HookStorm and try again.",
                    15000,
                )
                return
            self.statusBar().showMessage("Reconnecting to the local engine…", 8000)
            self._view.reload()

        def _monitor_engine(self) -> None:
            if self._data_busy:
                return
            if local_server.is_running:
                return
            if local_server.ensure_running():
                self.statusBar().showMessage(
                    "The local engine restarted. Reconnecting…",
                    10000,
                )
                self._view.reload()
            else:
                self.statusBar().showMessage(
                    "The local engine stopped and could not restart. Try Reconnect or close the app.",
                    15000,
                )

        def _handle_download(self, download) -> None:
            filename = _safe_download_filename(
                download.downloadFileName() or download.suggestedFileName()
            )
            if smoke_downloads is not None:
                destination = Path(smoke_downloads.name) / filename
            else:
                download_location = QStandardPaths.writableLocation(
                    QStandardPaths.StandardLocation.DownloadLocation
                )
                if not download_location or not Path(download_location).is_dir():
                    download_location = str(Path.home())
                suggested_path = Path(download_location) / filename
                selected_path, _ = QFileDialog.getSaveFileName(
                    self,
                    "Save HookStorm report",
                    str(suggested_path),
                    "All files (*)",
                )
                if not selected_path:
                    download.cancel()
                    self.statusBar().showMessage("Report download cancelled.", 8000)
                    return
                destination = Path(selected_path)

            if not destination.parent.is_dir():
                download.cancel()
                self.statusBar().showMessage(
                    "Could not save the report. Choose an existing folder and try again.",
                    12000,
                )
                if smoke_downloads is not None:
                    app.exit(3)
                return

            destination = destination.parent / _safe_download_filename(destination.name)
            download.setDownloadDirectory(str(destination.parent))
            download.setDownloadFileName(destination.name)

            def update_download_status(state) -> None:
                download_state = QWebEngineDownloadRequest.DownloadState
                if state == download_state.DownloadCompleted:
                    self.statusBar().showMessage(f"Report saved to {destination}", 10000)
                    if smoke_downloads is not None:
                        self._smoke_downloaded = destination.is_file() and destination.stat().st_size > 0
                        app.quit() if self._smoke_downloaded else app.exit(3)
                elif state == download_state.DownloadInterrupted:
                    reason = download.interruptReasonString() or "The file could not be written."
                    self.statusBar().showMessage(
                        f"Could not save {destination.name}: {reason}. "
                        "Check folder permissions and free space, then retry.",
                        15000,
                    )
                    if smoke_downloads is not None:
                        app.exit(3)
                elif state == download_state.DownloadCancelled:
                    self.statusBar().showMessage(f"Download cancelled: {destination.name}", 8000)
                    if smoke_downloads is not None:
                        app.exit(3)

            download.stateChanged.connect(update_download_status)
            self.statusBar().showMessage(f"Saving report to {destination}…", 8000)
            download.accept()

        def _smoke_load_finished(self, ok: bool) -> None:
            self._smoke_loaded = bool(ok)
            if not smoke_test:
                return
            if not ok:
                app.exit(3)
                return
            self._view.page().runJavaScript(
                "(() => {"
                "const link = document.createElement('a');"
                "link.href = 'data:text/plain,HookStorm%20desktop%20download%20smoke';"
                "link.download = 'hookstorm-desktop-smoke.txt';"
                "document.body.appendChild(link); link.click(); link.remove();"
                "})()"
            )

        def smoke_loaded(self) -> bool:
            return self._smoke_loaded

        def smoke_downloaded(self) -> bool:
            return self._smoke_downloaded

        def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
            if self._data_busy:
                QMessageBox.information(
                    self,
                    "HookStorm is working",
                    "Wait for the backup, verification, or restore operation to finish before closing the app.",
                )
                event.ignore()
                return
            if stop_server():
                event.accept()
            else:
                self.statusBar().showMessage(
                    "The local engine is still stopping. Please try closing HookStorm again.",
                    12000,
                )
                event.ignore()

    window = MainWindow()
    window.show()
    if smoke_test:
        QTimer.singleShot(15_000, app.quit)
    try:
        app.exec()
        exit_code = (
            0
            if not smoke_test or (window.smoke_loaded() and window.smoke_downloaded())
            else 3
        )
    finally:
        stopped = stop_server()
        if smoke_downloads is not None:
            smoke_downloads.cleanup()

    return exit_code if stopped else 4


def main() -> int:
    """Console entry point for launching the optional desktop shell."""
    if "--version" in sys.argv[1:]:
        if sys.stdout is not None:
            print(f"HookStorm {__version__}")
        return 0
    if "--tls-backend-smoke-test" in sys.argv[1:]:
        return _run_tls_backend_smoke_test()
    return run_desktop(smoke_test="--smoke-test" in sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
