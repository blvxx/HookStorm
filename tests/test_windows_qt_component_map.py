# isort: skip_file
import hashlib
import json
import pathlib
import runpy

import pytest


ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "create_windows_qt_component_map.py"
MODULE = runpy.run_path(str(SCRIPT_PATH))
build_component_map = MODULE["build_component_map"]
render_markdown = MODULE["render_markdown"]
main = MODULE["main"]


def _record(path: str, data: bytes = b"component", pe: dict | None = None) -> dict:
    item = {
        "path": path,
        "size_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "kind": "data",
    }
    if pe is not None:
        item["pe"] = pe
    return item


def _manifest(files: list[dict]) -> dict:
    return {
        "schema": "hookstorm.windows-build-manifest.v1",
        "application": {"name": "HookStorm", "version": "0.1.0a5"},
        "source": {
            "commit": "abc123",
            "ref": "refs/heads/main",
            "workflow_run_id": "123",
        },
        "build_environment": {"distributions": []},
        "files": files,
    }


def test_component_map_exhaustively_selects_qt_and_shiboken_paths_and_classifies_them() -> None:
    files = [
        _record("HookStorm/_internal/PySide6/QtCore.pyd", b"binding", {"imports": ["Qt6Core.dll"]}),
        _record("HookStorm/_internal/PySide6/Qt6Core.dll", b"core", {"file_version": "6.12.1.0"}),
        _record("HookStorm/_internal/PySide6/plugins/tls/qschannelbackend.dll"),
        _record("HookStorm/_internal/PySide6/resources/icudtl.dat"),
        _record("HookStorm/_internal/PySide6/translations/qtwebengine_locales/en-US.pak"),
        _record("HookStorm/_internal/PySide6/translations/qt_en.qm"),
        _record("HookStorm/_internal/PySide6/qt.conf"),
        _record("HookStorm/_internal/PySide6/MSVCP140.dll"),
        _record("HookStorm/_internal/PySide6/opengl32sw.dll"),
        _record("HookStorm/_internal/shiboken6/Shiboken.pyd"),
        _record("HookStorm/_internal/shiboken6/shiboken6.abi3.dll"),
        _record("HookStorm/_internal/other.dll"),
    ]

    result = build_component_map(_manifest(files))
    by_path = {item["bundle_path"]: item for item in result["components"]}

    assert len(result["components"]) == 11
    assert "HookStorm/_internal/other.dll" not in by_path
    assert by_path["HookStorm/_internal/PySide6/QtCore.pyd"]["category"] == "pyside-python-binding-extension"
    assert by_path["HookStorm/_internal/PySide6/Qt6Core.dll"]["category"] == "qt-runtime-library"
    assert by_path["HookStorm/_internal/PySide6/plugins/tls/qschannelbackend.dll"]["category"] == "qt-plugin:tls"
    assert by_path["HookStorm/_internal/PySide6/resources/icudtl.dat"]["category"] == "qt-webengine-resource-candidate"
    assert by_path["HookStorm/_internal/PySide6/translations/qtwebengine_locales/en-US.pak"]["category"] == "qt-webengine-locale-resource"
    assert by_path["HookStorm/_internal/PySide6/translations/qt_en.qm"]["category"] == "qt-translation-catalog"
    assert by_path["HookStorm/_internal/PySide6/qt.conf"]["category"] == "qt-runtime-configuration"
    assert by_path["HookStorm/_internal/PySide6/MSVCP140.dll"]["category"] == "microsoft-vc-runtime-dll-candidate"
    assert by_path["HookStorm/_internal/PySide6/opengl32sw.dll"]["category"] == "software-opengl-driver-candidate"
    assert by_path["HookStorm/_internal/shiboken6/Shiboken.pyd"]["category"] == "shiboken-python-extension"
    assert by_path["HookStorm/_internal/shiboken6/shiboken6.abi3.dll"]["category"] == "shiboken-runtime-library"
    assert by_path["HookStorm/_internal/PySide6/Qt6Core.dll"]["static_importer_candidates"] == [
        "HookStorm/_internal/PySide6/QtCore.pyd"
    ]
    assert result["scope"]["selected_package_paths_exhaustive_within_manifest"] is True
    assert result["coverage"]["license_coverage"] == "incomplete"


def test_component_map_reports_only_exact_source_distribution_matches() -> None:
    file_path = "HookStorm/_internal/PySide6/QtCore.pyd"
    data = b"exact wheel file"
    record = _record(file_path, data)
    digest = record["sha256"]
    manifest = _manifest([record])
    manifest["build_environment"]["distributions"] = [
        {
            "name": "PySide6_Essentials",
            "version": "6.12.1",
            "license_expression": "LGPL-3.0-only OR GPL-3.0-only",
            "license": None,
            "license_classifiers": [],
            "declared_license_files": ["LicenseRef-Qt-Commercial.txt"],
            "installed_license_files": ["licenses/LicenseRef-Qt-Commercial.txt"],
        }
    ]
    manifest["distribution_file_provenance"] = {
        "schema": "hookstorm.windows-distribution-file-provenance.v1",
        "matches": [
            {
                "distribution": "PySide6_Essentials",
                "version": "6.12.1",
                "source_path": "PySide6/QtCore.pyd",
                "size_bytes": len(data),
                "sha256": digest,
                "matches_in_artifact": [file_path],
            }
        ],
    }

    result = build_component_map(manifest)
    item = result["components"][0]

    assert item["source_distribution_status"] == "one-exact-distribution-match"
    assert item["source_distribution_matches"] == [
        {
            "name": "PySide6_Essentials",
            "version": "6.12.1",
            "source_path": "PySide6/QtCore.pyd",
        }
    ]
    assert result["coverage"]["exact_distribution_source_match_file_count"] == 1
    assert result["build_environment_qt_distributions"][0]["license_expression"].startswith("LGPL")


def test_component_map_does_not_choose_between_multiple_exact_source_distributions() -> None:
    path = "HookStorm/_internal/PySide6/QtCore.pyd"
    record = _record(path)
    manifest = _manifest([record])
    manifest["distribution_file_provenance"] = {
        "schema": "hookstorm.windows-distribution-file-provenance.v1",
        "matches": [
            {
                "distribution": name,
                "version": "1.0",
                "source_path": "QtCore.pyd",
                "size_bytes": record["size_bytes"],
                "sha256": record["sha256"],
                "matches_in_artifact": [path],
            }
            for name in ("Package-A", "Package-B")
        ],
    }

    item = build_component_map(manifest)["components"][0]

    assert item["source_distribution_status"] == "multiple-exact-distribution-matches"
    assert len(item["source_distribution_matches"]) == 2


def test_component_map_marks_missing_source_provenance_as_not_collected() -> None:
    result = build_component_map(_manifest([_record("HookStorm/_internal/shiboken6/Shiboken.pyd")]))
    item = result["components"][0]

    assert item["source_distribution_status"] == "not-collected"
    assert result["coverage"]["exact_distribution_source_match_file_count"] == 0


def test_component_map_rejects_bad_schema_paths_hashes_and_dangling_provenance() -> None:
    with pytest.raises(ValueError, match="Unsupported manifest schema"):
        build_component_map({"schema": "wrong", "files": []})

    manifest = _manifest([_record("HookStorm/_internal/PySide6/QtCore.pyd")])
    manifest["files"][0]["path"] = "../outside.dll"
    with pytest.raises(ValueError, match="Unsafe artifact path"):
        build_component_map(manifest)

    manifest = _manifest([_record("HookStorm/_internal/PySide6/QtCore.pyd")])
    manifest["files"][0]["sha256"] = "bad"
    with pytest.raises(ValueError, match="Invalid SHA-256"):
        build_component_map(manifest)

    manifest = _manifest([_record("HookStorm/_internal/PySide6/QtCore.pyd")])
    manifest["distribution_file_provenance"] = {
        "schema": "hookstorm.windows-distribution-file-provenance.v1",
        "matches": [
            {
                "distribution": "PySide6",
                "version": "1.0",
                "source_path": "QtCore.pyd",
                "size_bytes": 1,
                "sha256": hashlib.sha256(b"different").hexdigest(),
                "matches_in_artifact": ["HookStorm/_internal/PySide6/QtCore.pyd"],
            }
        ],
    }
    with pytest.raises(ValueError, match="hash/size mismatch"):
        build_component_map(manifest)


def test_component_map_markdown_and_cli_write_report_files(tmp_path: pathlib.Path) -> None:
    manifest = _manifest([_record("HookStorm/_internal/PySide6/QtCore.pyd")])
    result = build_component_map(manifest)

    markdown = render_markdown(result)
    assert "Component records" in markdown
    assert "License coverage: **incomplete**" in markdown
    assert "not a complete SBOM or legal opinion" in markdown

    manifest_path = tmp_path / "manifest.json"
    json_path = tmp_path / "component-map.json"
    markdown_path = tmp_path / "component-map.md"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    assert main([
        "--manifest", str(manifest_path),
        "--json-output", str(json_path),
        "--markdown-output", str(markdown_path),
    ]) == 0
    assert json.loads(json_path.read_text(encoding="utf-8"))["schema"] == "hookstorm.windows-qt-component-map.v1"
    assert markdown_path.exists()
