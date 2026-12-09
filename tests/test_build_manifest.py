# isort: skip_file
import hashlib
import json
import pathlib
import runpy


ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "create_windows_build_manifest.py"

MANIFEST_MODULE = runpy.run_path(str(SCRIPT_PATH))
create_manifest = MANIFEST_MODULE["create_manifest"]
main = MANIFEST_MODULE["main"]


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


def test_native_dependency_inventory_matches_source_candidates_by_sha256(
    tmp_path: pathlib.Path,
) -> None:
    source_root = tmp_path / "site-packages" / "PySide6"
    python_root = tmp_path / "python" / "DLLs"
    source_root.mkdir(parents=True)
    python_root.mkdir(parents=True)

    pyside_ssl = b"pyside OpenSSL build"
    python_ssl = b"CPython OpenSSL build"
    (source_root / "libssl-3-x64.dll").write_bytes(pyside_ssl)
    (python_root / "libssl-3.dll").write_bytes(python_ssl)
    (source_root / "libcrypto-3-x64.dll").write_bytes(b"pyside crypto")

    packaged = [
        {
            "path": "HookStorm/_internal/libssl-3-x64.dll",
            "sha256": hashlib.sha256(pyside_ssl).hexdigest(),
        },
        {
            "path": "HookStorm/_internal/libssl-3.dll",
            "sha256": hashlib.sha256(b"a different file").hexdigest(),
        },
    ]

    inventory = MANIFEST_MODULE["_native_dependency_source_inventory"](
        packaged,
        [
            ("pyside6_package", source_root),
            ("python_dlls", python_root),
        ],
    )

    assert inventory["schema"] == "hookstorm.windows-native-source-inventory.v1"
    by_name = {item["filename"]: item for item in inventory["files"]}
    assert by_name["libssl-3-x64.dll"]["search_roots"] == ["pyside6_package"]
    assert by_name["libssl-3-x64.dll"]["search_root_hints"] == ["site-packages/PySide6"]
    assert by_name["libssl-3-x64.dll"]["matches_in_artifact"] == [
        "HookStorm/_internal/libssl-3-x64.dll"
    ]
    assert by_name["libssl-3.dll"]["search_roots"] == ["python_dlls"]
    assert by_name["libssl-3.dll"]["matches_in_artifact"] == []
    assert by_name["libcrypto-3-x64.dll"]["matches_in_artifact"] == []
    assert inventory["absolute_paths_recorded"] is False
    assert str(tmp_path) not in json.dumps(inventory)
    assert "libcrypto-3.dll" in inventory["unresolved_filenames"]


def test_native_dependency_inventory_is_empty_when_no_candidates_exist(
    tmp_path: pathlib.Path,
) -> None:
    root = tmp_path / "empty"
    root.mkdir()

    inventory = MANIFEST_MODULE["_native_dependency_source_inventory"](
        [],
        [("empty_root", root)],
    )

    assert inventory["files"] == []
    assert inventory["unresolved_filenames"] == [
        "libcrypto-3-x64.dll",
        "libcrypto-3.dll",
        "libssl-3-x64.dll",
        "libssl-3.dll",
    ]


def test_native_dependency_root_hints_are_safe_and_useful() -> None:
    root_hint = MANIFEST_MODULE["_safe_source_root_hint"]

    assert (
        root_hint(
            pathlib.Path(
                "/hostedtoolcache/windows/Python/3.12.10/x64/Lib/site-packages/PySide6"
            )
        )
        == "site-packages/PySide6"
    )
    assert (
        root_hint(pathlib.Path("/Program Files/OpenSSL-Win64/bin"))
        == "Program Files/OpenSSL-Win64/bin"
    )
    assert (
        root_hint(pathlib.Path("/Users/runneradmin/AppData/Local/Temp/build"))
        == "other-path"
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
def test_distribution_file_provenance_requires_exact_hash_and_size_without_absolute_paths(
    tmp_path: pathlib.Path,
) -> None:
    source_root = tmp_path / "site-packages"
    package_root = source_root / "demo_pkg"
    package_root.mkdir(parents=True)
    source_bytes = b"native package file"
    (package_root / "native.dll").write_bytes(source_bytes)

    outside = tmp_path / "outside.dll"
    outside.write_bytes(source_bytes)

    class FakeDistribution:
        metadata = {"Name": "Demo-Package"}
        version = "1.2.3"
        files = [
            pathlib.PurePosixPath("demo_pkg/native.dll"),
            pathlib.PurePosixPath("../../outside.dll"),
        ]

        def locate_file(self, entry):
            return source_root / pathlib.Path(str(entry))

    digest = hashlib.sha256(source_bytes).hexdigest()
    artifact_files = [
        {"path": "HookStorm/_internal/native.dll", "size_bytes": len(source_bytes), "sha256": digest},
        {"path": "HookStorm/_internal/copy/native.dll", "size_bytes": len(source_bytes), "sha256": digest},
        {"path": "HookStorm/_internal/other.dll", "size_bytes": 5, "sha256": hashlib.sha256(b"other").hexdigest()},
    ]

    inventory = MANIFEST_MODULE["_distribution_file_provenance"](
        artifact_files, [FakeDistribution()]
    )

    assert inventory["schema"] == "hookstorm.windows-distribution-file-provenance.v1"
    assert inventory["matching_method"] == "sha256+size_bytes"
    assert inventory["artifact_files_total"] == 3
    assert inventory["artifact_files_with_exact_distribution_match"] == 2
    assert inventory["artifact_files_without_exact_distribution_match"] == [
        "HookStorm/_internal/other.dll"
    ]
    assert inventory["matches"] == [
        {
            "distribution": "Demo-Package",
            "version": "1.2.3",
            "source_path": "demo_pkg/native.dll",
            "size_bytes": len(source_bytes),
            "sha256": digest,
            "matches_in_artifact": [
                "HookStorm/_internal/copy/native.dll",
                "HookStorm/_internal/native.dll",
            ],
        }
    ]
    assert str(tmp_path) not in json.dumps(inventory)
    assert str(outside) not in json.dumps(inventory)


def test_distribution_file_provenance_does_not_match_same_hash_with_different_size(
    tmp_path: pathlib.Path,
) -> None:
    source_root = tmp_path / "site-packages"
    source_root.mkdir()
    content = b"source"
    (source_root / "module.bin").write_bytes(content)

    class FakeDistribution:
        metadata = {"Name": "Demo"}
        version = "1.0"
        files = [pathlib.PurePosixPath("module.bin")]

        def locate_file(self, entry):
            return source_root / pathlib.Path(str(entry))

    inventory = MANIFEST_MODULE["_distribution_file_provenance"](
        [
            {
                "path": "HookStorm/module.bin",
                "size_bytes": len(content) + 1,
                "sha256": hashlib.sha256(content).hexdigest(),
            }
        ],
        [FakeDistribution()],
    )

    assert inventory["matches"] == []
    assert inventory["artifact_files_with_exact_distribution_match"] == 0
    assert inventory["artifact_files_without_exact_distribution_match"] == [
        "HookStorm/module.bin"
    ]
