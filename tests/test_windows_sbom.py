from __future__ import annotations

import hashlib
import json
import pathlib
import runpy

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "create_windows_artifact_sbom.py"
SBOM_MODULE = runpy.run_path(str(SCRIPT_PATH))
create_sbom = SBOM_MODULE["create_sbom"]
main = SBOM_MODULE["main"]


def _record(path: str, payload: bytes, *, pe: dict | None = None) -> dict:
    record = {
        "path": path,
        "size_bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "kind": "pe-image" if pe is not None else "data",
    }
    if pe is not None:
        record["pe"] = pe
    return record


def _manifest() -> dict:
    files = [
        _record(
            "HookStorm/_internal/_ssl.pyd",
            b"ssl extension",
            pe={"machine": "x64", "file_version": "3.14.11", "imports": ["libssl-3.dll", "libcrypto-3.dll"], "delay_imports": []},
        ),
        _record("HookStorm/_internal/libcrypto-3.dll", b"crypto dll", pe={"machine": "x64", "file_version": "3.5.10.0", "imports": [], "delay_imports": []}),
        _record("HookStorm/_internal/libssl-3.dll", b"ssl dll", pe={"machine": "x64", "file_version": "3.5.10.0", "imports": ["libcrypto-3.dll"], "delay_imports": []}),
        _record("HookStorm/_internal/PySide6/plugins/tls/qschannelbackend.dll", b"schannel", pe={"machine": "x64", "file_version": "6.12.1.0", "imports": ["Qt6Core.dll", "crypt32.dll"], "delay_imports": []}),
        _record("installer/HookStorm-Setup.exe", b"installer", pe={"machine": "x64", "file_version": "0.1.0.5", "imports": ["kernel32.dll"], "delay_imports": []}),
    ]
    return {
        "schema": "hookstorm.windows-build-manifest.v1",
        "application": {"name": "HookStorm", "version": "0.1.0a5"},
        "source": {"commit": "deadbeef", "ref": "refs/heads/main", "workflow_run_id": "123"},
        "build_environment": {
            "python_version": "3.14.11",
            "python_implementation": "CPython",
            "platform": "Windows-11-AMD64",
            "architecture": "AMD64",
            "distributions": [
                {
                    "name": "PySide6_Essentials",
                    "version": "6.12.1",
                    "license_expression": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only",
                    "license": None,
                    "license_classifiers": [],
                    "declared_license_files": ["LicenseRef-Qt-Commercial.txt"],
                    "installed_license_files": ["pyside6_essentials-6.12.1.dist-info/licenses/LicenseRef-Qt-Commercial.txt"],
                    "requires_dist": [],
                },
                {
                    "name": "ExampleUnknown",
                    "version": "1.2.3",
                    "license_expression": None,
                    "license": None,
                    "license_classifiers": [],
                    "declared_license_files": [],
                    "installed_license_files": [],
                    "requires_dist": [],
                },
                {
                    "name": "ExampleUnknown",
                    "version": "1.2.3",
                    "license_expression": None,
                    "license": None,
                    "license_classifiers": [],
                    "declared_license_files": [],
                    "installed_license_files": [],
                    "requires_dist": [],
                },
            ],
        },
        "files": files,
    }


def test_sbom_is_cyclonedx_and_explicitly_marks_incomplete_coverage() -> None:
    manifest = _manifest()
    payload = create_sbom(manifest, b"manifest bytes")

    assert payload["bomFormat"] == "CycloneDX"
    assert payload["specVersion"] == "1.6"
    assert payload["metadata"]["component"]["name"] == "HookStorm"
    assert payload["metadata"]["component"]["version"] == "0.1.0a5"
    assert {item["aggregate"] for item in payload["compositions"]} == {"incomplete"}
    properties = {p["name"]: p["value"] for p in payload["metadata"]["properties"]}
    assert properties["hookstorm:sbom:coverage"] == "partial"
    assert properties["hookstorm:sbom:license-coverage"] == "incomplete"
    root_properties = {p["name"]: p["value"] for p in payload["metadata"]["component"]["properties"]}
    assert root_properties["hookstorm:source:commit"] == "deadbeef"


def test_sbom_includes_all_manifest_files_and_file_hashes() -> None:
    manifest = _manifest()
    payload = create_sbom(manifest)
    files = [c for c in payload["components"] if c["type"] == "file"]

    assert len(files) == len(manifest["files"])
    by_path = {c["name"]: c for c in files}
    expected = manifest["files"][0]
    actual = by_path[expected["path"]]
    assert actual["hashes"] == [{"alg": "SHA-256", "content": expected["sha256"]}]
    properties = {p["name"]: p["value"] for p in actual["properties"]}
    assert properties["hookstorm:license:file-level-mapping"] == "unresolved"


def test_sbom_includes_build_environment_distributions_without_inventing_licenses() -> None:
    payload = create_sbom(_manifest())
    packages = [c for c in payload["components"] if c["type"] == "library"]
    by_name = {c["name"]: c for c in packages}

    assert len(packages) == 2  # duplicate distribution records are deduplicated
    qt = by_name["PySide6_Essentials"]
    assert qt["licenses"] == [{"expression": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only"}]
    unknown = by_name["ExampleUnknown"]
    assert "licenses" not in unknown
    assert {p["name"]: p["value"] for p in unknown["properties"]}["hookstorm:license-metadata:status"] == "missing"


def test_sbom_resolves_only_static_import_edges_to_included_files() -> None:
    payload = create_sbom(_manifest())
    files = [c for c in payload["components"] if c["type"] == "file"]
    by_path = {c["name"]: c["bom-ref"] for c in files}
    dependencies = {item["ref"]: set(item["dependsOn"]) for item in payload["dependencies"]}

    assert dependencies[by_path["HookStorm/_internal/_ssl.pyd"]] == {
        by_path["HookStorm/_internal/libssl-3.dll"],
        by_path["HookStorm/_internal/libcrypto-3.dll"],
    }
    assert dependencies[by_path["HookStorm/_internal/libssl-3.dll"]] == {
        by_path["HookStorm/_internal/libcrypto-3.dll"]
    }
    # Windows system DLLs not in the artifact are not invented as packaged components.
    assert all("kernel32.dll" not in x for item in payload["dependencies"] for x in item["dependsOn"])


def test_sbom_component_and_dependency_references_are_consistent() -> None:
    payload = create_sbom(_manifest())
    component_refs = {c["bom-ref"] for c in payload["components"]}
    root_ref = payload["metadata"]["component"]["bom-ref"]
    all_refs = component_refs | {root_ref}

    assert len(component_refs) == len(payload["components"])
    assert set(payload["compositions"][0]["assemblies"]) == {
        c["bom-ref"] for c in payload["components"] if c["type"] == "file"
    }
    assert set(payload["compositions"][0]["dependencies"]) == {
        item["ref"] for item in payload["dependencies"]
    }
    for dependency in payload["dependencies"]:
        assert dependency["ref"] in all_refs
        assert set(dependency["dependsOn"]) <= all_refs


def test_sbom_rejects_an_unsupported_manifest_schema() -> None:
    manifest = _manifest()
    manifest["schema"] = "unknown.schema.v9"
    with pytest.raises(ValueError, match="Unsupported manifest schema"):
        create_sbom(manifest)

def test_sbom_rejects_invalid_hashes_and_duplicate_paths() -> None:
    manifest = _manifest()
    manifest["files"][0]["sha256"] = "not-a-hash"
    with pytest.raises(ValueError, match="Invalid SHA-256"):
        create_sbom(manifest)

    manifest = _manifest()
    manifest["files"].append(dict(manifest["files"][0]))
    with pytest.raises(ValueError, match="Duplicate file path"):
        create_sbom(manifest)


def test_sbom_cli_writes_cyclonedx_json(tmp_path: pathlib.Path) -> None:
    manifest_path = tmp_path / "HookStorm-build-manifest.json"
    output = tmp_path / "HookStorm-build-sbom.cdx.json"
    manifest_path.write_text(json.dumps(_manifest()), encoding="utf-8")

    result = main(["--manifest", str(manifest_path), "--output", str(output)])

    assert result == 0
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["bomFormat"] == "CycloneDX"
    assert saved["metadata"]["component"]["purl"] == "pkg:generic/hookstorm@0.1.0a5"


def test_sbom_rejects_windows_drive_and_traversal_paths() -> None:
    for unsafe in ("C:/Windows/system32/kernel32.dll", "../outside.dll", "HookStorm\\..\\outside.dll", "/absolute/file.dll"):
        manifest = _manifest()
        manifest["files"][0]["path"] = unsafe
        with pytest.raises(ValueError, match="Unsafe artifact path"):
            create_sbom(manifest)


def test_sbom_does_not_invent_edges_for_ambiguous_basename_matches() -> None:
    manifest = _manifest()
    manifest["files"].append(
        _record("HookStorm/_internal/alternate/libcrypto-3.dll", b"second crypto dll")
    )
    payload = create_sbom(manifest)
    files = [c for c in payload["components"] if c["type"] == "file"]
    by_path = {c["name"]: c for c in files}
    ssl_ref = by_path["HookStorm/_internal/_ssl.pyd"]["bom-ref"]
    dependencies = {item["ref"]: set(item["dependsOn"]) for item in payload["dependencies"]}

    # libssl-3.dll resolves uniquely; the duplicate libcrypto basename is recorded
    # as ambiguous and does not create false links to both candidate files.
    assert dependencies[ssl_ref] == {
        by_path["HookStorm/_internal/libssl-3.dll"]["bom-ref"]
    }
    properties = {p["name"]: p["value"] for p in by_path["HookStorm/_internal/_ssl.pyd"]["properties"]}
    ambiguous = json.loads(properties["hookstorm:pe:ambiguous-included-imports"])
    assert len(ambiguous["libcrypto-3.dll"]) == 2


def test_sbom_unions_duplicate_distribution_observations() -> None:
    manifest = _manifest()
    original = manifest["build_environment"]["distributions"][1]
    duplicate = dict(original)
    duplicate["installed_license_files"] = ["example.dist-info/licenses/LICENSE"]
    manifest["build_environment"]["distributions"].append(duplicate)

    payload = create_sbom(manifest)
    component = next(
        item for item in payload["components"]
        if item["type"] == "library" and item["name"] == "ExampleUnknown"
    )
    properties = {p["name"]: p["value"] for p in component["properties"]}
    installed = json.loads(properties["hookstorm:license:installed-files"])
    assert installed == ["example.dist-info/licenses/LICENSE"]
    assert "licenses" not in component  # no license was invented


def test_sbom_rejects_conflicting_distribution_license_metadata_for_same_purl() -> None:
    manifest = _manifest()
    conflict = dict(manifest["build_environment"]["distributions"][1])
    conflict["license"] = "Apache-2.0"
    manifest["build_environment"]["distributions"].append(conflict)

    with pytest.raises(ValueError, match="Conflicting build-environment license metadata"):
        create_sbom(manifest)
