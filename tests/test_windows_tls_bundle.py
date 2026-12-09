from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "prepare_windows_tls_bundle.py"


def _touch(root: Path, relative: str) -> Path:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"fixture")
    return target


def _fixture_bundle(root: Path) -> None:
    _touch(root, "_internal/PySide6/plugins/tls/qopensslbackend.dll")
    _touch(root, "_internal/PySide6/plugins/tls/qschannelbackend.dll")
    _touch(root, "_internal/PySide6/plugins/tls/qcertonlybackend.dll")
    _touch(root, "_internal/libssl-3-x64.dll")
    _touch(root, "_internal/libcrypto-3-x64.dll")
    _touch(root, "_internal/libssl-3.dll")
    _touch(root, "_internal/libcrypto-3.dll")
    _touch(root, "_internal/Qt6Network.dll")


def test_windows_tls_bundle_keeps_schannel_and_python_openssl(tmp_path: Path) -> None:
    _fixture_bundle(tmp_path)

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "_internal/PySide6/plugins/tls/qschannelbackend.dll").is_file()
    assert (tmp_path / "_internal/PySide6/plugins/tls/qcertonlybackend.dll").is_file()
    assert (tmp_path / "_internal/libssl-3.dll").is_file()
    assert (tmp_path / "_internal/libcrypto-3.dll").is_file()
    assert (tmp_path / "_internal/Qt6Network.dll").is_file()
    assert not (tmp_path / "_internal/PySide6/plugins/tls/qopensslbackend.dll").exists()
    assert not (tmp_path / "_internal/libssl-3-x64.dll").exists()
    assert not (tmp_path / "_internal/libcrypto-3-x64.dll").exists()
    assert "Preserved: qschannelbackend.dll" in result.stdout


def test_windows_tls_bundle_fails_before_mutation_if_schannel_is_missing(
    tmp_path: Path,
) -> None:
    openssl = _touch(tmp_path, "_internal/PySide6/plugins/tls/qopensslbackend.dll")
    _touch(tmp_path, "_internal/libssl-3.dll")
    _touch(tmp_path, "_internal/libcrypto-3.dll")

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "Schannel TLS backend is missing" in result.stderr
    assert openssl.is_file()


def test_windows_tls_bundle_requires_the_python_openssl_pair(tmp_path: Path) -> None:
    _touch(tmp_path, "_internal/PySide6/plugins/tls/qschannelbackend.dll")
    openssl = _touch(tmp_path, "_internal/PySide6/plugins/tls/qopensslbackend.dll")
    _touch(tmp_path, "_internal/libssl-3.dll")

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "CPython OpenSSL runtime DLLs are missing" in result.stderr
    assert openssl.is_file()


def test_windows_tls_bundle_is_idempotent(tmp_path: Path) -> None:
    _fixture_bundle(tmp_path)
    first = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    second = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    assert "(none; bundle was already clean)" in second.stdout
