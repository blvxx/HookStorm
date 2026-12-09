"""Tests for the optional desktop shell's platform data paths."""

import re
import tomllib
from pathlib import Path

from hookstorm.desktop import _safe_download_filename, user_data_directory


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

