"""Tests for the optional desktop shell's platform data paths."""

import json
import re
import threading
import tomllib
from pathlib import Path
from urllib.request import urlopen

from hookstorm.desktop import _LocalServerThread, _safe_download_filename, user_data_directory
from hookstorm.ui import create_server


def test_windows_installer_fallback_version_matches_project_version() -> None:
    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    installer = (root / "packaging" / "windows-installer.iss").read_text(
        encoding="utf-8"
    )
    match = re.search(
        r'^\s*#define AppVersion "([^"]+)"$',
        installer,
        re.MULTILINE,
    )

    assert match is not None
    assert match.group(1) == project["project"]["version"]


def test_windows_data_directory_prefers_local_app_data(tmp_path: Path) -> None:
    result = user_data_directory(
        platform="win32",
        environ={"LOCALAPPDATA": str(tmp_path / "Local"), "APPDATA": str(tmp_path / "Roaming")},
        home=tmp_path,
    )

    assert result == tmp_path / "Local" / "HookStorm"


def test_windows_data_directory_falls_back_to_home(tmp_path: Path) -> None:
    result = user_data_directory(platform="win32", environ={}, home=tmp_path)

    assert result == tmp_path / "AppData" / "Local" / "HookStorm"


def test_macos_data_directory_uses_application_support(tmp_path: Path) -> None:
    result = user_data_directory(platform="darwin", environ={}, home=tmp_path)

    assert result == tmp_path / "Library" / "Application Support" / "HookStorm"


def test_linux_data_directory_honors_xdg_data_home(tmp_path: Path) -> None:
    custom_data = tmp_path / "xdg-data"
    result = user_data_directory(
        platform="linux",
        environ={"XDG_DATA_HOME": str(custom_data)},
        home=tmp_path,
    )

    assert result == custom_data / "HookStorm"


def test_linux_data_directory_uses_default_when_xdg_is_missing(tmp_path: Path) -> None:
    result = user_data_directory(platform="linux", environ={}, home=tmp_path)

    assert result == tmp_path / ".local" / "share" / "HookStorm"


def test_desktop_version_flag_does_not_require_qt(monkeypatch, capsys) -> None:
    import sys

    from hookstorm.desktop import main

    monkeypatch.setattr(sys, "argv", ["hookstorm-desktop", "--version"])
    assert main() == 0
    assert capsys.readouterr().out.startswith("HookStorm ")


def test_desktop_tls_backend_smoke_flag_does_not_open_the_ui(monkeypatch) -> None:
    import sys

    import hookstorm.desktop as desktop

    monkeypatch.setattr(sys, "argv", ["hookstorm-desktop", "--tls-backend-smoke-test"])
    monkeypatch.setattr(desktop, "_run_tls_backend_smoke_test", lambda: 7)

    assert desktop.main() == 7


def test_desktop_download_filename_uses_safe_basename() -> None:
    assert _safe_download_filename(r"C:\reports\HookStorm?.json") == "HookStorm_.json"


def test_desktop_download_filename_handles_empty_and_reserved_names() -> None:
    assert _safe_download_filename("../") == "hookstorm-report"
    assert _safe_download_filename("CON") == "_CON"
    assert len(_safe_download_filename("a" * 220 + ".json")) <= 180



class _FakeLocalServer:
    def __init__(self, *, release_on_shutdown: bool = True) -> None:
        self.release = threading.Event()
        self.release_on_shutdown = release_on_shutdown
        self.shutdown_calls = 0
        self.close_calls = 0

    def serve_forever(self, *, poll_interval: float) -> None:
        self.release.wait()

    def shutdown(self) -> None:
        self.shutdown_calls += 1
        if self.release_on_shutdown:
            self.release.set()

    def server_close(self) -> None:
        self.close_calls += 1


def test_local_server_thread_stops_and_closes_exactly_once() -> None:
    server = _FakeLocalServer()
    managed = _LocalServerThread(server, join_timeout=1)

    managed.start()
    managed.stop()
    managed.stop()

    assert server.shutdown_calls == 1
    assert server.close_calls == 1
    assert managed._thread is not None
    assert not managed._thread.is_alive()


def test_local_server_thread_does_not_close_socket_while_thread_is_alive() -> None:
    server = _FakeLocalServer(release_on_shutdown=False)
    managed = _LocalServerThread(server, join_timeout=0.01)

    managed.start()
    try:
        try:
            managed.stop()
        except RuntimeError as exc:
            assert "did not stop within" in str(exc)
        else:
            raise AssertionError("A stuck local server thread must fail shutdown.")
        assert server.close_calls == 0
    finally:
        server.release.set()
        managed.stop()

    assert server.close_calls == 1
    assert managed._thread is not None
    assert not managed._thread.is_alive()


def test_local_server_thread_can_close_server_before_start() -> None:
    server = _FakeLocalServer()
    managed = _LocalServerThread(server)

    managed.stop()
    managed.stop()

    assert server.shutdown_calls == 0
    assert server.close_calls == 1


class _RestartableFakeServer:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runs: list[threading.Event] = []
        self.started = [threading.Event(), threading.Event()]
        self.shutdown_calls = 0
        self.close_calls = 0

    def serve_forever(self, *, poll_interval: float) -> None:
        with self._lock:
            index = len(self._runs)
            release = threading.Event()
            self._runs.append(release)
            if index < len(self.started):
                self.started[index].set()
        release.wait()

    def release_current(self) -> None:
        with self._lock:
            release = self._runs[-1]
        release.set()

    def shutdown(self) -> None:
        self.shutdown_calls += 1
        self.release_current()

    def server_close(self) -> None:
        self.close_calls += 1


def test_local_server_thread_restarts_after_unexpected_exit() -> None:
    server = _RestartableFakeServer()
    managed = _LocalServerThread(server, join_timeout=1)

    managed.start()
    assert server.started[0].wait(timeout=1)
    assert managed.is_running

    previous_thread = managed._thread
    server.release_current()
    assert previous_thread is not None
    previous_thread.join(timeout=1)
    assert not managed.is_running

    assert managed.ensure_running()
    assert server.started[1].wait(timeout=1)
    assert managed.is_running

    managed.stop()
    assert not managed.is_running
    assert server.shutdown_calls == 1
    assert server.close_calls == 1


def test_local_server_thread_cannot_restart_after_shutdown() -> None:
    server = _FakeLocalServer()
    managed = _LocalServerThread(server, join_timeout=1)

    managed.start()
    managed.stop()

    assert not managed.ensure_running()
    assert not managed.is_running
    assert server.close_calls == 1


def test_local_server_supervisor_recovers_same_loopback_listener(tmp_path: Path) -> None:
    server = create_server(
        scenarios_dir=tmp_path,
        history_db=tmp_path / "history.sqlite3",
        evidence_dir=tmp_path,
        port=0,
    )
    managed = _LocalServerThread(server, join_timeout=2)
    health_url = f"http://127.0.0.1:{server.server_port}/api/health"

    try:
        managed.start()
        with urlopen(health_url, timeout=2) as response:
            first_health = json.loads(response.read())
        assert first_health["ok"] is True

        first_thread = managed._thread
        assert first_thread is not None
        server.shutdown()
        first_thread.join(timeout=2)
        assert not first_thread.is_alive()

        assert managed.ensure_running()
        with urlopen(health_url, timeout=2) as response:
            recovered_health = json.loads(response.read())
        assert recovered_health["ok"] is True
        assert recovered_health["loopback_only"] is True
        assert managed.is_running
    finally:
        managed.stop()
