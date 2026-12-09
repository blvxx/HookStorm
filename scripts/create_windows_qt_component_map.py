#!/usr/bin/env python3
"""Create an artifact-derived Qt/PySide/Shiboken component map.

The map is exhaustive only for files under the PySide6 and shiboken6 package
directories recorded in the supplied build manifest. Component categories are
path/name classifications. Distribution provenance is reported only when an
installed distribution file has an exact SHA-256 and byte-size match.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
from typing import Any

MANIFEST_SCHEMA = "hookstorm.windows-build-manifest.v1"
MAP_SCHEMA = "hookstorm.windows-qt-component-map.v1"


def _safe_path(value: Any) -> str:
    raw = str(value).replace("\\", "/")
    path = PurePosixPath(raw)
    if (
        not raw
        or path.is_absolute()
        or not path.parts
        or any(part in {"", ".", ".."} for part in path.parts)
        or ":" in path.parts[0]
    ):
        raise ValueError(f"Unsafe artifact path in manifest: {value!r}")
    return path.as_posix()


def _package_location(path: str) -> tuple[str, str] | None:
    parts = PurePosixPath(path).parts
    for index, part in enumerate(parts):
        normalized = part.casefold()
        if normalized in {"pyside6", "shiboken6"} and index + 1 < len(parts):
            return part, PurePosixPath(*parts[index + 1 :]).as_posix()
    return None


def _classify_file(package_root: str, relative_path: str) -> tuple[str, str]:
    parts = PurePosixPath(relative_path).parts
    filename = parts[-1]
    lower_name = filename.casefold()
    lower_parts = tuple(part.casefold() for part in parts)
    suffix = Path(filename).suffix.casefold()

    if package_root.casefold() == "shiboken6":
        if lower_name == "shiboken.pyd":
            return "shiboken-python-extension", "package path and filename"
        if lower_name == "shiboken6.abi3.dll":
            return "shiboken-runtime-library", "package path and filename"

    if len(lower_parts) >= 2 and lower_parts[0] == "plugins":
        return f"qt-plugin:{lower_parts[1]}", "plugins/<group> package path"

    if lower_name.startswith(("msvcp", "vcruntime")) and suffix == ".dll":
        return "microsoft-vc-runtime-dll-candidate", "Microsoft runtime filename"
    if lower_name == "opengl32sw.dll":
        return "software-opengl-driver-candidate", "filename; upstream identity unresolved"

    if suffix == ".pyd":
        return "pyside-python-binding-extension", "PySide6 package path and .pyd suffix"
    if lower_name.startswith("qt6") and suffix == ".dll":
        return "qt-runtime-library", "Qt6 DLL filename"
    if lower_name.startswith("pyside6") and suffix == ".dll":
        return "pyside-runtime-support-library", "PySide6 support DLL filename"
    if lower_name == "qtwebengineprocess.exe":
        return "qt-webengine-helper-process", "Qt WebEngine helper filename"
    if lower_parts and lower_parts[0] == "resources":
        return "qt-webengine-resource-candidate", "resources package path"
    if lower_parts and lower_parts[0] == "translations":
        if len(lower_parts) > 1 and lower_parts[1] == "qtwebengine_locales":
            return "qt-webengine-locale-resource", "Qt WebEngine locale directory"
        if lower_name.startswith("qtwebengine_") and suffix == ".qm":
            return "qt-webengine-translation-catalog", "Qt WebEngine translation filename"
        if suffix == ".qm":
            return "qt-translation-catalog", "Qt translation catalog suffix"
    if lower_name == "qt.conf":
        return "qt-runtime-configuration", "Qt configuration filename"
    if suffix == ".dll":
        return "native-runtime-unclassified", "DLL under selected package directory"
    return "package-data-unclassified", "selected package directory; file role unresolved"


def _normalise_distribution_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).casefold()


def build_component_map(manifest: dict[str, Any]) -> dict[str, Any]:
    """Build a deterministic per-file map from a Windows build manifest."""
    if manifest.get("schema") != MANIFEST_SCHEMA:
        raise ValueError(f"Unsupported manifest schema: {manifest.get('schema')!r}")

    records = manifest.get("files")
    if not isinstance(records, list):
        raise ValueError("Manifest files must be a list")

    artifact_by_path: dict[str, dict[str, Any]] = {}
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Manifest file records must be objects")
        path = _safe_path(record.get("path", ""))
        if path in artifact_by_path:
            raise ValueError(f"Duplicate artifact file path: {path}")
        digest = str(record.get("sha256", "")).lower()
        size = record.get("size_bytes")
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"Invalid SHA-256 for artifact file: {path}")
        if not isinstance(size, int) or size < 0:
            raise ValueError(f"Invalid byte size for artifact file: {path}")
        artifact_by_path[path] = {**record, "path": path, "sha256": digest}

    provenance = manifest.get("distribution_file_provenance")
    provenance_collected = isinstance(provenance, dict)
    sources_by_artifact: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if provenance_collected:
        if provenance.get("schema") != "hookstorm.windows-distribution-file-provenance.v1":
            raise ValueError("Unsupported distribution file provenance schema")
        for source in provenance.get("matches", []):
            source_digest = str(source.get("sha256", "")).lower()
            source_size = source.get("size_bytes")
            if not re.fullmatch(r"[0-9a-f]{64}", source_digest) or not isinstance(source_size, int):
                raise ValueError("Invalid source distribution file hash or size")
            for artifact_path_value in source.get("matches_in_artifact", []):
                artifact_path = _safe_path(artifact_path_value)
                artifact = artifact_by_path.get(artifact_path)
                if artifact is None:
                    raise ValueError(f"Distribution provenance refers to missing artifact file: {artifact_path}")
                if artifact["sha256"] != source_digest or artifact["size_bytes"] != source_size:
                    raise ValueError(f"Distribution provenance hash/size mismatch: {artifact_path}")
                sources_by_artifact[artifact_path].append(source)

    reverse_imports: dict[str, set[str]] = defaultdict(set)
    for record in artifact_by_path.values():
        pe = record.get("pe") or {}
        for imported in [*(pe.get("imports") or []), *(pe.get("delay_imports") or [])]:
            reverse_imports[Path(str(imported)).name.casefold()].add(record["path"])

    relevant: list[dict[str, Any]] = []
    for path, record in sorted(artifact_by_path.items()):
        location = _package_location(path)
        if location is None:
            continue
        package_root, relative_path = location
        category, category_basis = _classify_file(package_root, relative_path)
        source_records = sorted(
            sources_by_artifact.get(path, []),
            key=lambda item: (
                str(item.get("distribution", "")).casefold(),
                str(item.get("version", "")),
                str(item.get("source_path", "")),
            ),
        )
        source_distributions = sorted(
            {
                (str(item.get("distribution", "unknown")), str(item.get("version", "unknown")))
                for item in source_records
            },
            key=lambda item: (item[0].casefold(), item[1]),
        )
        if not provenance_collected:
            source_status = "not-collected"
        elif not source_distributions:
            source_status = "no-exact-hash-match"
        elif len(source_distributions) == 1:
            source_status = "one-exact-distribution-match"
        else:
            source_status = "multiple-exact-distribution-matches"

        pe = record.get("pe") or {}
        consumers = sorted(reverse_imports.get(Path(path).name.casefold(), set()) - {path})
        relevant.append(
            {
                "component_id": f"{package_root.casefold()}:{relative_path}",
                "package_root": package_root,
                "relative_path": relative_path,
                "bundle_path": path,
                "category": category,
                "category_basis": category_basis,
                "size_bytes": record["size_bytes"],
                "sha256": record["sha256"],
                "pe": {
                    key: pe[key]
                    for key in ("machine", "file_version", "product_version")
                    if pe.get(key) is not None
                },
                "static_imports": sorted(set(pe.get("imports") or [])),
                "static_delay_imports": sorted(set(pe.get("delay_imports") or [])),
                "static_importer_candidates": consumers,
                "source_distribution_status": source_status,
                "source_distribution_matches": [
                    {
                        "name": str(item.get("distribution", "unknown")),
                        "version": str(item.get("version", "unknown")),
                        "source_path": str(item.get("source_path", "")),
                    }
                    for item in source_records
                ],
                "file_level_license_status": "unresolved",
            }
        )

    category_counts = Counter(item["category"] for item in relevant)
    root_counts = Counter(item["package_root"] for item in relevant)
    source_counts = Counter(item["source_distribution_status"] for item in relevant)
    exact_match_count = sum(
        item["source_distribution_status"] in {
            "one-exact-distribution-match",
            "multiple-exact-distribution-matches",
        }
        for item in relevant
    )

    build_environment = manifest.get("build_environment") or {}
    qt_distribution_names = {
        "pyside6-essentials",
        "pyside6-addons",
        "pyside6-webengine",
        "shiboken6",
    }
    distributions = [
        {
            "name": str(item.get("name", "unknown")),
            "version": str(item.get("version", "unknown")),
            "license_expression": item.get("license_expression"),
            "license": item.get("license"),
            "license_classifiers": sorted(item.get("license_classifiers") or []),
            "declared_license_files": sorted(item.get("declared_license_files") or []),
            "installed_license_files": sorted(item.get("installed_license_files") or []),
        }
        for item in (build_environment.get("distributions") or [])
        if _normalise_distribution_name(str(item.get("name", ""))) in qt_distribution_names
    ]
    distributions.sort(key=lambda item: (item["name"].casefold(), item["version"]))

    source = manifest.get("source") or {}
    return {
        "schema": MAP_SCHEMA,
        "application": manifest.get("application") or {},
        "source": {
            "commit": source.get("commit"),
            "ref": source.get("ref"),
            "workflow_run_id": source.get("workflow_run_id"),
        },
        "scope": {
            "description": (
                "Every manifest file located under a PySide6 or shiboken6 package directory."
            ),
            "selected_package_paths_exhaustive_within_manifest": True,
            "classification_basis": "bundle path and filename",
            "distribution_provenance_method": (
                "exact SHA-256 and byte-size match to an installed distribution file inventory"
                if provenance_collected
                else "not collected by the source manifest"
            ),
            "static_dependency_limit": (
                "PE import and delay-import tables only; dynamic loads, plugin discovery, "
                "system libraries and embedded third-party code are not fully resolved"
            ),
            "license_limit": (
                "file-level license remains unresolved; distribution metadata is not a license "
                "opinion or proof that license texts were shipped"
            ),
        },
        "coverage": {
            "selected_package_file_count": len(relevant),
            "exact_distribution_source_match_file_count": exact_match_count,
            "source_distribution_status_counts": dict(sorted(source_counts.items())),
            "category_counts": dict(sorted(category_counts.items())),
            "package_root_counts": dict(sorted(root_counts.items())),
            "license_coverage": "incomplete",
            "native_dependency_coverage": "partial",
        },
        "build_environment_qt_distributions": distributions,
        "components": relevant,
    }


def render_markdown(component_map: dict[str, Any]) -> str:
    coverage = component_map["coverage"]
    lines = [
        "# HookStorm Windows Qt / PySide / Shiboken Component Map",
        "",
        f"- Application: {component_map['application'].get('name', 'HookStorm')} "
        f"{component_map['application'].get('version', 'unknown')}",
        f"- Source ref: {component_map['source'].get('ref') or 'unknown'}",
        f"- Source commit: {component_map['source'].get('commit') or 'unknown'}",
        f"- Workflow run: {component_map['source'].get('workflow_run_id') or 'unknown'}",
        f"- Selected package files: **{coverage['selected_package_file_count']}**",
        f"- Files with exact installed-distribution SHA-256 + size match: "
        f"**{coverage['exact_distribution_source_match_file_count']}**",
        f"- License coverage: **{coverage['license_coverage']}**",
        "",
        "## Scope and limitations",
        "",
        component_map["scope"]["description"],
        "",
        "Categories are derived from bundle paths and filenames. A source distribution "
        "is shown only when its installed file inventory has the exact same SHA-256 and "
        "byte size as the bundled file. No owner is inferred from a folder name alone.",
        "",
        "Static import consumers are candidates from PE import tables; they do not capture "
        "dynamic library loads or Qt plugin discovery. File-level licenses remain unresolved. "
        "This report is engineering evidence, not a complete SBOM or legal opinion.",
        "",
        "## Files by category",
        "",
        "| Category | Files |",
        "|---|---:|",
    ]
    for category, count in component_map["coverage"]["category_counts"].items():
        lines.append(f"| {category} | {count} |")
    lines.extend(
        [
            "",
            "## Component records",
            "",
            "| Bundle path | Category | Bytes | SHA-256 | PE version | Exact source matches | Source distribution file(s) | Static importer candidates |",
            "|---|---|---:|---|---|---:|---|---:|",
        ]
    )
    for item in component_map["components"]:
        pe_version = item["pe"].get("file_version") or "—"
        source_matches = sorted(
            {
                f"{source['name']}@{source['version']}: {source['source_path']}"
                for source in item["source_distribution_matches"]
            }
        )
        source_count = len(item["source_distribution_matches"])
        source_text = "; ".join(source_matches) if source_matches else "—"
        importer_count = len(item["static_importer_candidates"])
        path = item["bundle_path"].replace("|", "\\|")
        source_text = source_text.replace("|", "\\|")
        lines.append(
            f"| {path} | {item['category']} | {item['size_bytes']} | "
            f"{item['sha256']} | {pe_version} | {source_count} | "
            f"{source_text} | {importer_count} |"
        )

    lines.extend(
        [
            "",
            "## Build-environment Qt distribution metadata",
            "",
            "These are the metadata records visible to the Windows build environment. "
            "They do not prove that the corresponding license files are in the app bundle "
            "or establish a selected Qt licensing route.",
            "",
            "| Distribution | Version | License expression | Declared license files | Installed license files |",
            "|---|---|---|---|---|",
        ]
    )
    for item in component_map["build_environment_qt_distributions"]:
        expression = item["license_expression"] or item["license"] or "not declared"
        declared = ", ".join(item["declared_license_files"]) or "—"
        installed = ", ".join(item["installed_license_files"]) or "—"
        lines.append(
            f"| {item['name']} | {item['version']} | {expression} | "
            f"{declared} | {installed} |"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--json-output", type=Path, required=True)
    parser.add_argument("--markdown-output", type=Path, required=True)
    args = parser.parse_args(argv)

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    component_map = build_component_map(manifest)
    args.json_output.parent.mkdir(parents=True, exist_ok=True)
    args.markdown_output.parent.mkdir(parents=True, exist_ok=True)
    args.json_output.write_text(
        json.dumps(component_map, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    args.markdown_output.write_text(render_markdown(component_map), encoding="utf-8")
    print(
        f"Wrote {component_map['coverage']['selected_package_file_count']} "
        "Qt/PySide/Shiboken component records",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
