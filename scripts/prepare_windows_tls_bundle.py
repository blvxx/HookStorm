#!/usr/bin/env python3
"""Use the native Windows Schannel backend instead of ambient Qt OpenSSL DLLs.

Qt 6.12 ships a Schannel TLS backend for Windows. HookStorm's desktop UI is
loopback-only and does not require the additional OpenSSL Qt backend. The Python
runtime's separate OpenSSL pair remains in the bundle for Python _ssl/_hashlib.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_QOPENSSL_PLUGIN = "qopensslbackend.dll"
_QSCHANNEL_PLUGIN = "qschannelbackend.dll"
_QCERTONLY_PLUGIN = "qcertonlybackend.dll"
_QT_OPENSSL_DLLS = {"libssl-3-x64.dll", "libcrypto-3-x64.dll"}
_PYTHON_OPENSSL_DLLS = {"libssl-3.dll", "libcrypto-3.dll"}


def prepare_windows_tls_bundle(bundle_dir: Path) -> list[str]:
    """Remove Qt's optional OpenSSL backend while preserving Schannel and CPython."""
    root = Path(bundle_dir)
    if not root.is_dir():
        raise ValueError(f"Bundle directory does not exist: {root}")

    files = [path for path in root.rglob("*") if path.is_file()]
    names = {path.name.casefold() for path in files}

    if _QSCHANNEL_PLUGIN not in names:
        raise ValueError("Qt Schannel TLS backend is missing from the Windows bundle")
    missing_python_ssl = sorted(
        name for name in _PYTHON_OPENSSL_DLLS if name not in names
    )
    if missing_python_ssl:
        raise ValueError(
            "CPython OpenSSL runtime DLLs are missing and must be retained: "
            + ", ".join(missing_python_ssl)
        )

    removed: list[str] = []
    for path in files:
        name = path.name.casefold()
        if name == _QOPENSSL_PLUGIN or name in _QT_OPENSSL_DLLS:
            removed.append(path.relative_to(root).as_posix())
            path.unlink()

    remaining = [
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file()
        and (
            path.name.casefold() == _QOPENSSL_PLUGIN
            or path.name.casefold() in _QT_OPENSSL_DLLS
        )
    ]
    if remaining:
        raise RuntimeError(
            "Qt OpenSSL files remain in the Windows bundle: " + ", ".join(remaining)
        )

    print("Windows TLS bundle uses Qt Schannel backend.")
    print(f"Preserved: {_QSCHANNEL_PLUGIN}")
    print("Preserved CPython OpenSSL runtime: " + ", ".join(sorted(_PYTHON_OPENSSL_DLLS)))
    print("Removed optional Qt OpenSSL files:")
    if removed:
        for item in sorted(removed):
            print(f"  - {item}")
    else:
        print("  (none; bundle was already clean)")
    return sorted(removed)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle_dir", type=Path, help="PyInstaller onedir output directory")
    args = parser.parse_args(argv)
    try:
        prepare_windows_tls_bundle(args.bundle_dir)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
