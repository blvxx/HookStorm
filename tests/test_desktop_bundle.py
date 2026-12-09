import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT_SCRIPT = ROOT / "scripts" / "audit_windows_qt_bundle.py"


def _called_names(source: str, filename: str) -> set[str]:
    syntax_tree = ast.parse(source, filename=filename)
    names: set[str] = set()
    for node in ast.walk(syntax_tree):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name):
            names.add(node.func.id)
        elif isinstance(node.func, ast.Attribute):
            names.add(node.func.attr)
    return names


def _touch(root: Path, relative: str) -> None:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"fixture")


def test_qt_bundle_audit_accepts_only_required_webengine_runtime(tmp_path: Path) -> None:
    _touch(tmp_path, "_internal/PySide6/QtCore.pyd")
    _touch(tmp_path, "_internal/PySide6/QtWidgets.pyd")
    _touch(tmp_path, "_internal/PySide6/QtWebEngineCore.pyd")
    _touch(tmp_path, "_internal/PySide6/QtWebEngineWidgets.pyd")
    _touch(tmp_path, "_internal/PySide6/Qt6WebEngineCore.dll")
    _touch(tmp_path, "_internal/PySide6/QtWebEngineProcess.exe")
    _touch(tmp_path, "_internal/PySide6/resources/qtwebengine_resources.pak")

    result = subprocess.run(
        [sys.executable, str(AUDIT_SCRIPT), str(tmp_path)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "no known Qt 6.12 GPL-only components or excluded Qt PDF runtime files" in result.stdout


def test_qt_bundle_audit_rejects_unused_pdf_runtime(tmp_path: Path) -> None:
    offenders = (
        "_internal/PySide6/QtPdf.pyd",
        "_internal/PySide6/Qt6Pdf.dll",
        "_internal/PySide6/plugins/imageformats/qpdf.dll",
    )
    for offender in offenders:
        _touch(tmp_path, offender)

    result = subprocess.run(
        [sys.executable, str(AUDIT_SCRIPT), str(tmp_path)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "excluded Qt PDF runtime files" in result.stderr
    for offender in offenders:
        assert offender in result.stderr


def test_qt_bundle_audit_rejects_gpl_only_modules_and_plugins(tmp_path: Path) -> None:
    offenders = (
        "_internal/PySide6/QtGraphs.pyd",
        "_internal/PySide6/Qt6GraphsWidgets.dll",
        "_internal/PySide6/Qt6QmlCompiler.dll",
        "_internal/PySide6/Qt6VirtualKeyboard.dll",
        "_internal/PySide6/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll",
        "_internal/PySide6/Qt6Quick3DUtils.dll",
        "_internal/PySide6/plugins/vectorimageformats/qlottievectorimage.dll",
        "_internal/PySide6/qml/QtQuick/VirtualKeyboard/qtvkbcomponentsplugin.dll",
    )
    for offender in offenders:
        _touch(tmp_path, offender)

    result = subprocess.run(
        [sys.executable, str(AUDIT_SCRIPT), str(tmp_path)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    for offender in offenders:
        assert offender in result.stderr


def test_qt_bundle_audit_fails_for_a_missing_directory(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, str(AUDIT_SCRIPT), str(tmp_path / "missing")],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 2
    assert "Bundle directory does not exist" in result.stderr


def test_desktop_qtqml_hook_avoids_collecting_the_entire_qml_tree() -> None:
    hook_path = ROOT / "packaging" / "pyinstaller-hooks" / "hook-PySide6.QtQml.py"
    source = hook_path.read_text(encoding="utf-8")
    called_names = _called_names(source, str(hook_path))

    assert "add_qt6_dependencies" in called_names
    assert "collect_qtqml_files" not in called_names
    assert "qmldbg_quick3dprofiler.dll" in source


def test_desktop_qtgui_hook_excludes_the_unused_virtual_keyboard_plugin() -> None:
    hook_path = ROOT / "packaging" / "pyinstaller-hooks" / "hook-PySide6.QtGui.py"
    source = hook_path.read_text(encoding="utf-8")
    called_names = _called_names(source, str(hook_path))

    assert "add_qt6_dependencies" in called_names
    assert "qtvirtualkeyboardplugin.dll" in source

def test_windows_desktop_workflow_runs_isolated_installer_lifecycle_smoke() -> None:
    workflow_path = ROOT / ".github" / "workflows" / "windows-desktop.yml"
    workflow = workflow_path.read_text(encoding="utf-8")
    lifecycle_script_path = ROOT / "scripts" / "smoke_windows_installer_lifecycle.ps1"
    lifecycle_script = lifecycle_script_path.read_text(encoding="utf-8")

    assert workflow.count("scripts/smoke_windows_installer_lifecycle.ps1") == 3
    compile_step = workflow.index("name: Compile per-user Windows installer")
    lifecycle_step = workflow.index(
        "name: Smoke-test Windows installer install, upgrade, and uninstall"
    )
    manifest_step = workflow.index("name: Create reproducible Windows build manifest")
    assert compile_step < lifecycle_step < manifest_step
    assert "run: ./scripts/smoke_windows_installer_lifecycle.ps1" in workflow

    # The runner test must fail closed on an existing install and redirect
    # application data to a unique temporary profile before testing retention.
    assert "Refusing to overwrite an existing HookStorm installation" in lifecycle_script
    assert '"/SP-"' in lifecycle_script
    assert '"/LOG"' in lifecycle_script
    assert "Start-Process -FilePath $installerPath -ArgumentList $arguments -Wait -PassThru" in lifecycle_script
    assert "$env:TEMP = $testRoot" in lifecycle_script
    assert '"/DIR=' not in lifecycle_script
    assert "$env:LOCALAPPDATA = $isolatedLocalAppData" in lifecycle_script
    assert "lifecycle-retention.marker" in lifecycle_script
    assert "if (!(Test-Path $markerPath))" in lifecycle_script
    assert "unins000.exe" in lifecycle_script
    assert "Remove-Item -LiteralPath $testRoot" in lifecycle_script
    assert "Inno Setup uninstaller log tail:" in lifecycle_script
    assert "Remaining install directory contents:" in lifecycle_script
    assert 'Get-Process -Name "HookStorm", "QtWebEngineProcess", "unins000"' in lifecycle_script
    assert "Start-Process -FilePath $uninstaller -ArgumentList $uninstallArguments -Wait -PassThru" in lifecycle_script
    assert "Inno Setup uninstaller exited with code" in lifecycle_script
    assert "Inno Setup uninstaller log:" in lifecycle_script
