"""HookStorm desktop override for PySide6.QtGui.

The desktop shell does not use Qt's on-screen virtual keyboard. PyInstaller's
normal QtGui hook collects every platforminputcontexts plugin available in the
installed wheel; the Community PySide6 wheel includes the GPL-only Qt Virtual
Keyboard plugin. Keep the normal QtGui dependency analysis but omit that unused
plugin for HookStorm's desktop package.
"""

from __future__ import annotations

from PyInstaller.utils.hooks.qt import add_qt6_dependencies

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)

binaries = [
    entry
    for entry in binaries
    if not entry[0].replace("\\", "/").lower().endswith(
        "/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll"
    )
]
