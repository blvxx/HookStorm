#!/usr/bin/env python3
"""Reject known Qt 6.12 GPL-only modules and unused Qt PDF files in the Windows bundle.

PyInstaller's Qt hooks collect imports and their runtime dependencies. The desktop
workflow installs only PySide6 Essentials and WebEngine, avoiding the broad PySide6
meta-package and the unused PySide6_Pdf add-on. This audit prevents known GPLv3-only
Qt 6.12 components and the unused Qt PDF runtime from re-entering the bundle.

This is a packaging guard, not a complete SBOM or a license opinion. Refresh the
patterns when the Qt major/minor line or the desktop module set changes.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# Patterns are matched against paths relative to the PyInstaller bundle directory.
# They cover the Python extension module, Qt runtime DLL, and QML/plugin locations
# that correspond to Qt 6.12 modules listed as GPLv3-only by Qt.
_FORBIDDEN_PATTERNS = (
    # The desktop app uses WebEngine to display local reports, but no QtPdf binding.
    # This package is not required by PySide6_Essentials or PySide6_WebEngine.
    re.compile(
        r"(?:^|/)PySide6/(?:QtPdf\.(?:pyd|pyi)|Qt6Pdf\.dll|plugins/imageformats/qpdf\.dll)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:^|/)PySide6/Qt(?:CanvasPainter|Coap|Graphs(?:Widgets)?|Grpc|HttpServer|"
        r"Lottie|Mqtt|NetworkAuth|QmlCompiler|Quick3D(?:Physics)?|QuickTimeline|"
        r"VirtualKeyboard|WaylandCompositor)\.(?:pyd|pyi)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:^|/)PySide6/Qt6(?:CanvasPainter|Coap|Graphs(?:Widgets)?|Grpc|HttpServer|"
        r"Lottie|Mqtt|NetworkAuth|QmlCompiler|Quick3D[^/]*|QuickTimeline[^/]*|VirtualKeyboard[^/]*|"
        r"WaylandCompositor)\.dll$",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:^|/)PySide6/plugins/(?:vectorimageformats/qlottievectorimage|"
        r"platforminputcontexts/qtvirtualkeyboardplugin|qmltooling/qmldbg_quick3dprofiler)\.dll$",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:^|/)PySide6/qml/(?:QtGraphs|QtQuick3D|QtQuick/Timeline|"
        r"QtQuick/VirtualKeyboard|QtCoap|QtGrpc|QtMqtt|QtWaylandCompositor)(?:/|$)",
        re.IGNORECASE,
    ),
)


def find_forbidden_components(bundle_dir: Path) -> list[str]:
    """Return sorted bundle-relative paths matching known GPL-only Qt components."""
    root = Path(bundle_dir)
    if not root.is_dir():
        raise ValueError(f"Bundle directory does not exist: {root}")

    matches: list[str] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if any(pattern.search(relative) for pattern in _FORBIDDEN_PATTERNS):
            matches.append(relative)
    return sorted(matches)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle_dir", type=Path, help="PyInstaller onedir output directory")
    args = parser.parse_args(argv)

    try:
        matches = find_forbidden_components(args.bundle_dir)
    except ValueError as exc:
        parser.error(str(exc))

    if matches:
        print(
            "ERROR: known Qt 6.12 GPL-only components or excluded Qt PDF runtime files are present in the desktop bundle:",
            file=sys.stderr,
        )
        for path in matches:
            print(f"  - {path}", file=sys.stderr)
        print(
            "Use an approved compatible licensing route or adjust collection before distribution.",
            file=sys.stderr,
        )
        return 1

    print("Qt bundle audit passed: no known Qt 6.12 GPL-only components or excluded Qt PDF runtime files were found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
