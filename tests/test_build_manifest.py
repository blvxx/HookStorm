from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib


ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "create_windows_build_manifest.py"

SPEC = importlib.util.spec_from_file_location("hookstorm_build_manifest", SCRIPT_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Could not load build manifest script: {SCRIPT_PATH}")
MANIFEST_MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MANIFEST_MODULE)
create_manifest = MANIFEST_MODULE.create_manifest
main = MANIFEST_MODULE.main


def _assert_value_error(action, expected_message: str) -> None:
    try:
        action()
    except ValueError as exc:
        assert expected_message in str(exc)
    else:
        raise AssertionError(f"Expected ValueError containing {expected_message!r}")


def test_manifest_records_sorted_paths_hashes_and_build_source(tmp_path: pathlib.Path) -> None:
    bundle = tmp_path / "dist" / "HookStorm"
    bundle.mkdir(parents=True)
    (bundle / "z-data.txt").write_text("last", encoding="utf-8")
    (bundle / "a-data.txt").write_text("first", encoding="utf-8")
    (tmp_path / "dist" / "installer").mkdir()
    (tmp_path / "dist" / "installer" / "HookStorm-Setup.exe").write_bytes(b"installer")

    manifest = create_manifest(
        root=tmp_path / "dist",
        include_paths=["HookStorm", "installer/HookStorm-Setup.exe"],
        app_version="0.1.0a5",
        source_commit="abc123",
        workflow_run_id="123456",
        include_environment=False,
    )

    records = manifest["files"]
    assert [record["path"] for record in records] == [
        "HookStorm/a-data.txt",
        "HookStorm/z-data.txt",
        "installer/HookStorm-Setup.exe",
    ]
    assert records[0]["sha256"] == hashlib.sha256(b"first").hexdigest()
    assert records[0]["size_bytes"] == 5
    assert records[2]["kind"] == "pe-image"
    assert manifest["application"] == {"name": "HookStorm", "version": "0.1.0a5"}
    assert manifest["source"]["commit"] == "abc123"
    assert manifest["source"]["workflow_run_id"] == "123456"
    assert "distributions" not in manifest["build_environment"]


def test_manifest_rejects_missing_and_outside_include_paths(tmp_path: pathlib.Path) -> None:
    root = tmp_path / "dist"
    root.mkdir()

    _assert_value_error(
        lambda: create_manifest(
            root=root,
            include_paths=["missing"],
            app_version="0.1.0a5",
            include_environment=False,
        ),
        "does not exist",
    )

    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")
    _assert_value_error(
        lambda: create_manifest(
            root=root,
            include_paths=["../outside.txt"],
            app_version="0.1.0a5",
            include_environment=False,
        ),
        "escapes the artifact root",
    )


def test_manifest_cli_writes_valid_json(tmp_path: pathlib.Path) -> None:
    root = tmp_path / "dist"
    app = root / "HookStorm"
    app.mkdir(parents=True)
    (app / "HookStorm.exe").write_bytes(b"not-a-real-pe")
    output = root / "HookStorm-build-manifest.json"

    result = main(
        [
            "--root",
            str(root),
            "--include",
            "HookStorm",
            "--app-version",
            "0.1.0a5",
            "--source-commit",
            "deadbeef",
            "--workflow-run-id",
            "777",
            "--output",
            str(output),
        ]
    )

    assert result == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["source"]["commit"] == "deadbeef"
    assert payload["files"][0]["path"] == "HookStorm/HookStorm.exe"
    assert payload["files"][0]["sha256"] == hashlib.sha256(b"not-a-real-pe").hexdigest()
    assert "distributions" in payload["build_environment"]
