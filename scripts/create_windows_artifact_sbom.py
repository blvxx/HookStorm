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

