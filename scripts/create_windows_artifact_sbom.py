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

    distribution_records = environment.get("distributions", [])
    if not isinstance(distribution_records, list):
        raise ValueError("build_environment.distributions must be a list when present")
