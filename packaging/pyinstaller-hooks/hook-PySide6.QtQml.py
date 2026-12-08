"""HookStorm desktop override for PySide6.QtQml.

The desktop shell embeds the existing local browser UI through QtWebEngineWidgets.
It does not load application-authored QML modules. PyInstaller's default QtQml
hook collects every QML plugin shipped by the installed PySide6 wheel, including
GPL-only optional modules that are not used by this application.

Keep PyInstaller's normal QtQml dependency analysis and plugin/translation
collection, but do not copy the full QML import tree. Also omit the known
GPL-only Qt Quick 3D profiler plugin from the qmltooling plugin directory.

This hook is scoped to the Windows desktop build via --additional-hooks-dir.
It does not change standard PyInstaller behavior for other HookStorm users.
"""

from __future__ import annotations

from PyInstaller.utils.hooks.qt import add_qt6_dependencies

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)

# Qt's QML tooling directory contains optional developer tooling. The Quick 3D
# profiler plugin is GPL-only in the Qt 6.12 Community distribution and is not
# needed by the HookStorm Widgets-based desktop shell.
binaries = [
    entry
    for entry in binaries
    if not entry[0].replace("\\", "/").lower().endswith(
        "/plugins/qmltooling/qmldbg_quick3dprofiler.dll"
    )
]

# Intentionally do not call pyside6_library_info.collect_qtqml_files().
# The desktop app uses QtWebEngineWidgets rather than a QML application, so
# shipping every QML module/plugin would add unrelated Qt components.
