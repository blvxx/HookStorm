#!/usr/bin/env python3
"""Export a coverage-limited CycloneDX SBOM from a HookStorm Windows manifest.

The exporter inventories every file recorded in the build manifest, captures the
Python distributions present in the build environment, and translates resolved
static PE imports into file-level relationships where the imported file is also
in the artifact. It deliberately does not infer missing licenses or map every
native binary to an upstream project. The resulting composition is marked
incomplete and must not be presented as a complete SBOM or license opinion.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import uuid
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote

MANIFEST_SCHEMA = "hookstorm.windows-build-manifest.v1"
CYCLONEDX_SPEC_VERSION = "1.6"
EXPORTER_VERSION = "0.1.0"


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _normalise_pypi_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _normalise_path(value: str) -> str:
    path = value.replace("\\", "/")
    parts = path.split("/")
    if (
        not path
        or path.startswith("/")
        or re.match(r"^[a-zA-Z]:", path)
        or any(part in {"", ".", ".."} for part in parts)
        or ":" in parts[0]
    ):
        raise ValueError(f"Unsafe artifact path in manifest: {value!r}")
    return PurePosixPath(path).as_posix()


def _property(name: str, value: str | int | None) -> dict[str, str] | None:
    if value is None or value == "":
        return None
    return {"name": name, "value": str(value)}


def _file_component(record: dict[str, Any]) -> dict[str, Any]:
    path = _normalise_path(str(record["path"]))
    digest = str(record["sha256"]).lower()
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError(f"Invalid SHA-256 for artifact file {path!r}")
    size = record.get("size_bytes")
    if not isinstance(size, int) or size < 0:
        raise ValueError(f"Invalid size for artifact file {path!r}")

    component: dict[str, Any] = {
        "type": "file",
        "bom-ref": f"urn:hookstorm:file:{_sha256_bytes(path.encode('utf-8'))}",
        "name": path,
        "hashes": [{"alg": "SHA-256", "content": digest}],
        "properties": [
            {"name": "hookstorm:artifact:path", "value": path},
            {"name": "hookstorm:artifact:size-bytes", "value": str(size)},
            {"name": "hookstorm:artifact:kind", "value": str(record.get("kind", "unknown"))},
            {"name": "hookstorm:license:file-level-mapping", "value": "unresolved"},
        ],
    }

    pe = record.get("pe")
    if isinstance(pe, dict):
        values = [
            _property("hookstorm:pe:machine", pe.get("machine")),
            _property("hookstorm:pe:file-version", pe.get("file_version")),
            _property("hookstorm:pe:product-version", pe.get("product_version")),
            _property("hookstorm:pe:company-name", pe.get("company_name")),
            _property("hookstorm:pe:product-name", pe.get("product_name")),
            _property("hookstorm:pe:original-filename", pe.get("original_filename")),
        ]
        for field in ("imports", "delay_imports"):
            entries = pe.get(field)
            if isinstance(entries, list) and entries:
                values.append(
                    {
                        "name": f"hookstorm:pe:{field.replace('_', '-')}",
                        "value": json.dumps(sorted({str(item).lower() for item in entries}), separators=(",", ":")),
                    }
                )
        component["properties"].extend(item for item in values if item is not None)
    return component



def _distribution_component(record: dict[str, Any]) -> dict[str, Any]:
    name = str(record.get("name") or "unknown")
    raw_version = record.get("version")
    version = str(raw_version) if raw_version not in (None, "") else None
    normalised = _normalise_pypi_name(name)
    purl = f"pkg:pypi/{quote(normalised, safe='-._')}"
    if version is not None:
        purl += f"@{quote(version, safe='-._+')}"

    component: dict[str, Any] = {
        "type": "library",
        "bom-ref": purl,
        "name": name,
        "purl": purl,
        "properties": [
            {"name": "hookstorm:inventory:scope", "value": "build-environment"},
        ],
    }

    if version is not None:
        component["version"] = version

    license_expression = record.get("license_expression")
    license_name = record.get("license")
    if isinstance(license_expression, str) and license_expression.strip():
        component["licenses"] = [{"expression": license_expression.strip()}]
        component["properties"].append(
            {"name": "hookstorm:license-metadata:source", "value": "License-Expression"}
        )
    elif isinstance(license_name, str) and license_name.strip():
        component["licenses"] = [{"license": {"name": license_name.strip()}}]
        component["properties"].append(
            {"name": "hookstorm:license-metadata:source", "value": "License"}
        )
    else:
        component["properties"].append(
            {"name": "hookstorm:license-metadata:status", "value": "missing"}
        )

    for source_key, property_name in (
        ("license_classifiers", "hookstorm:license:classifiers"),
        ("declared_license_files", "hookstorm:license:declared-files"),
        ("installed_license_files", "hookstorm:license:installed-files"),
        ("requires_dist", "hookstorm:python:requires-dist"),
    ):
        value = record.get(source_key)
        if isinstance(value, list) and value:
            component["properties"].append(
                {
                    "name": property_name,
                    "value": json.dumps(sorted(str(item) for item in value), separators=(",", ":")),
                }
            )
    return component


def create_sbom(manifest: dict[str, Any], manifest_bytes: bytes | None = None) -> dict[str, Any]:
    if manifest.get("schema") != MANIFEST_SCHEMA:
        raise ValueError(f"Unsupported manifest schema: {manifest.get('schema')!r}")

    application = manifest.get("application")
    source = manifest.get("source")
    environment = manifest.get("build_environment")
    files = manifest.get("files")
    if not isinstance(application, dict) or not isinstance(source, dict):
        raise ValueError("Manifest must contain application and source objects")
    if not isinstance(environment, dict) or not isinstance(files, list):
        raise ValueError("Manifest must contain build_environment and files")

    app_name = str(application.get("name") or "HookStorm")
    app_version = str(application.get("version") or "unknown")
    app_purl = f"pkg:generic/{quote(app_name.lower(), safe='-._')}@{quote(app_version, safe='-._+')}"
    app_ref = app_purl
    source_commit = str(source.get("commit") or "unknown")
    source_ref = str(source.get("ref") or "unknown")
    workflow_run_id = str(source.get("workflow_run_id") or "unknown")
    manifest_digest = _sha256_bytes(manifest_bytes) if manifest_bytes is not None else _sha256_bytes(
        json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )

    components: list[dict[str, Any]] = []
    file_components: dict[str, dict[str, Any]] = {}
    path_to_ref: dict[str, str] = {}
    basename_to_refs: dict[str, list[str]] = {}
    basename_to_paths: dict[str, list[str]] = {}
    records_by_path: dict[str, dict[str, Any]] = {}

    seen_paths: set[str] = set()
    for record in files:
        if not isinstance(record, dict) or "path" not in record:
            raise ValueError("Every manifest file record must have a path")
        path = _normalise_path(str(record["path"]))
        if path in seen_paths:
            raise ValueError(f"Duplicate file path in manifest: {path!r}")
        seen_paths.add(path)
        component = _file_component(record)
        components.append(component)
        file_components[path] = component
        path_to_ref[path] = component["bom-ref"]
        records_by_path[path] = record
        basename_to_refs.setdefault(PurePosixPath(path).name.casefold(), []).append(component["bom-ref"])
        basename_to_paths.setdefault(PurePosixPath(path).name.casefold(), []).append(path)

    distribution_records = environment.get("distributions", [])
    if not isinstance(distribution_records, list):
        raise ValueError("build_environment.distributions must be a list when present")
    seen_distributions: dict[str, dict[str, Any]] = {}
    for record in distribution_records:
        if not isinstance(record, dict):
            continue
        component = _distribution_component(record)
        previous = seen_distributions.get(component["bom-ref"])
        if previous is not None:
            for key in ("type", "name", "version", "purl"):
                if previous.get(key) != component.get(key):
                    raise ValueError(
                        "Conflicting build-environment identity for distribution "
                        f"{component['bom-ref']} ({key})"
                    )
            if previous.get("licenses") != component.get("licenses"):
                raise ValueError(
                    "Conflicting build-environment license metadata for distribution "
                    f"{component['bom-ref']}"
                )
            # importlib.metadata may expose the same installed distribution through
            # more than one path (for example an editable project plus its dist-info).
            # Union the observations rather than losing installed license-file paths.
            property_values = {
                (str(item.get("name", "")), str(item.get("value", "")))
                for item in previous.get("properties", []) + component.get("properties", [])
            }
            previous["properties"] = [
                {"name": name, "value": value}
                for name, value in sorted(property_values)
            ]
            continue
        seen_distributions[component["bom-ref"]] = component
        components.append(component)

    components.sort(key=lambda item: (item.get("type", ""), item.get("name", "").casefold(), item["bom-ref"]))

    # Add only static/delay import edges that resolve to an included artifact file.
    dependency_edges: dict[str, set[str]] = {}
    for path, component in file_components.items():
        pe = records_by_path[path].get("pe")
        if not isinstance(pe, dict):
            continue
        imports: set[str] = set()
        for field in ("imports", "delay_imports"):
            values = pe.get(field)
            if isinstance(values, list):
                imports.update(PurePosixPath(str(item).replace("\\", "/")).name.casefold() for item in values)
        refs: set[str] = set()
        ambiguous: dict[str, list[str]] = {}
        not_in_bundle: list[str] = []
        for imported_name in sorted(imports):
            candidates = basename_to_refs.get(imported_name, [])
            if len(candidates) == 1:
                refs.add(candidates[0])
            elif len(candidates) > 1:
                ambiguous[imported_name] = sorted(basename_to_paths.get(imported_name, []))
            else:
                not_in_bundle.append(imported_name)
        refs.discard(component["bom-ref"])
        if refs:
            dependency_edges[component["bom-ref"]] = refs
        # Never turn basename-only ambiguous matches into false dependency edges.
        if ambiguous:
            component["properties"].append(
                {
                    "name": "hookstorm:pe:ambiguous-included-imports",
                    "value": json.dumps(ambiguous, sort_keys=True, separators=(",", ":")),
                }
            )
        if not_in_bundle:
            component["properties"].append(
                {
                    "name": "hookstorm:pe:imports-not-found-in-bundle",
                    "value": json.dumps(not_in_bundle, separators=(",", ":")),
                }
            )

    dependencies = [
        {"ref": ref, "dependsOn": sorted(depends_on)}
        for ref, depends_on in sorted(dependency_edges.items())
    ]

    root_component = {
        "type": "application",
        "bom-ref": app_ref,
        "name": app_name,
        "version": app_version,
        "purl": app_purl,
        "licenses": [{"expression": "MIT"}],
        "properties": [
            {"name": "hookstorm:source:commit", "value": source_commit},
            {"name": "hookstorm:source:ref", "value": source_ref},
            {"name": "hookstorm:source:workflow-run-id", "value": workflow_run_id},
            {"name": "hookstorm:sbom:coverage", "value": "partial"},
        ],
        "externalReferences": [
            {
                "type": "vcs",
                "url": f"https://github.com/blvxx/HookStorm/tree/{quote(source_commit, safe='')}",
            }
        ] if source_commit != "unknown" else [],
    }

    # CycloneDX recommends a unique serial number for each generated BOM.
    # The manifest digest remains in metadata so consumers can identify the source.
    serial_number = f"urn:uuid:{uuid.uuid4()}"
    build_environment_properties = [
        {"name": "hookstorm:sbom:coverage", "value": "partial"},
        {"name": "hookstorm:sbom:license-coverage", "value": "incomplete"},
        {"name": "hookstorm:sbom:scope", "value": "all files in the build manifest plus Python distributions observed in the build environment"},
        {"name": "hookstorm:sbom:manifest-sha256", "value": manifest_digest},
        {"name": "hookstorm:sbom:limitation", "value": "This is not a complete resolved dependency graph. Build-environment distributions are not proof that every package is shipped. Native/embedded components may remain unmapped; dynamic loading is not represented by static PE imports; missing license metadata is not inferred."},
        {"name": "hookstorm:sbom:import-mapping", "value": "Static PE import edges are emitted only when a DLL basename resolves to exactly one included artifact file. Ambiguous basename matches and imports absent from the bundle remain unmapped."},
    ]

    return {
        "bomFormat": "CycloneDX",
        "specVersion": CYCLONEDX_SPEC_VERSION,
        "serialNumber": serial_number,
        "version": 1,
        "metadata": {
            "tools": {
                "components": [
                    {
                        "type": "application",
                        "name": "HookStorm Windows artifact SBOM exporter",
                        "version": EXPORTER_VERSION,
                    }
                ]
            },
            "component": root_component,
            "properties": build_environment_properties,
        },
        "components": components,
        "dependencies": dependencies,
        "compositions": [
            {
                "aggregate": "incomplete",
                "assemblies": sorted(path_to_ref.values()),
                "dependencies": sorted(dependency_edges),
            }
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True, help="Input HookStorm Windows build manifest")
    parser.add_argument("--output", type=Path, required=True, help="Output CycloneDX JSON path")
    args = parser.parse_args(argv)

    try:
        manifest_bytes = args.manifest.read_bytes()
        manifest = json.loads(manifest_bytes)
        sbom = create_sbom(manifest, manifest_bytes)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(sbom, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        parser.error(str(exc))

    print(
        f"Wrote partial CycloneDX {CYCLONEDX_SPEC_VERSION} SBOM: "
        f"{len(sbom['components'])} components, {len(sbom['dependencies'])} static-import relationships; "
        "composition marked incomplete.",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
