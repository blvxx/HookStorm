#!/usr/bin/env python3
"""Create a deterministic inventory for a Windows desktop build artifact.

The manifest records every included file's relative path, byte size and SHA-256,
plus best-effort PE version/import metadata and the installed Python distribution
metadata available in the build environment.

This is an evidence inventory, not an SPDX/CycloneDX SBOM or a license opinion.
Missing upstream license metadata remains visible as missing data; it is never
filled by guessing from a package name.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import sys
from pathlib import Path, PurePosixPath
from typing import Any


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _text(value: bytes | str) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace").rstrip("\x00")
    return str(value).rstrip("\x00")


def _version_from_fixed_info(value: Any) -> str | None:
    try:
        parts = (
            value.FileVersionMS >> 16,
            value.FileVersionMS & 0xFFFF,
            value.FileVersionLS >> 16,
            value.FileVersionLS & 0xFFFF,
        )
    except AttributeError:
        return None
    return ".".join(str(part) for part in parts)


def _pe_metadata(path: Path) -> dict[str, Any] | None:
    """Return safe, non-secret PE metadata when pefile is available."""
    try:
        import pefile
    except ImportError:
        return None

    try:
        pe = pefile.PE(str(path), fast_load=True)
        requested_directories = [
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"],
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"],
        ]
        pe.parse_data_directories(directories=requested_directories)

        machine_values = {
            0x014C: "x86",
            0x8664: "x64",
            0xAA64: "ARM64",
        }
        result: dict[str, Any] = {
            "machine": machine_values.get(pe.FILE_HEADER.Machine, f"0x{pe.FILE_HEADER.Machine:04x}"),
            "file_version": None,
            "product_version": None,
            "company_name": None,
            "product_name": None,
            "original_filename": None,
            "imports": [],
            "delay_imports": [],
        }

        fixed_info = getattr(pe, "VS_FIXEDFILEINFO", None) or []
        if fixed_info:
            result["file_version"] = _version_from_fixed_info(fixed_info[0])
            try:
                fixed = fixed_info[0]
                result["product_version"] = ".".join(
                    str(part)
                    for part in (
                        fixed.ProductVersionMS >> 16,
                        fixed.ProductVersionMS & 0xFFFF,
                        fixed.ProductVersionLS >> 16,
                        fixed.ProductVersionLS & 0xFFFF,
                    )
                )
            except AttributeError:
                pass

        string_values: dict[str, str] = {}
        for file_info in getattr(pe, "FileInfo", None) or []:
            if getattr(file_info, "Key", None) != b"StringFileInfo":
                continue
            for table in getattr(file_info, "StringTable", None) or []:
                for key, value in getattr(table, "entries", {}).items():
                    string_values[_text(key)] = _text(value)

        for source_key, target_key in (
            ("CompanyName", "company_name"),
            ("ProductName", "product_name"),
            ("OriginalFilename", "original_filename"),
        ):
            if string_values.get(source_key):
                result[target_key] = string_values[source_key]

        imports = getattr(pe, "DIRECTORY_ENTRY_IMPORT", None) or []
        result["imports"] = sorted(
            {
                _text(entry.dll).lower()
                for entry in imports
                if getattr(entry, "dll", None)
            }
        )
        delay_imports = getattr(pe, "DIRECTORY_ENTRY_DELAY_IMPORT", None) or []
        result["delay_imports"] = sorted(
            {
                _text(entry.dll).lower()
                for entry in delay_imports
                if getattr(entry, "dll", None)
            }
        )
        pe.close()
        return result
    except Exception as exc:
        # A malformed or non-PE file must not abort the inventory. Preserve the
        # parse failure category, but do not serialize local paths or tracebacks.
        return {"parse_error": type(exc).__name__}


def _license_file_names(distribution: importlib.metadata.Distribution) -> list[str]:
    names: set[str] = set()
    for entry in distribution.files or ():
        parts = tuple(part.lower() for part in Path(str(entry)).parts)
        filename = parts[-1] if parts else ""
        if "licenses" in parts or filename in {
            "license",
            "license.txt",
            "license.md",
            "copying",
            "copying.txt",
            "notice",
            "notice.txt",
            "third-party-notices.txt",
        }:
            names.add(str(entry).replace("\\", "/"))
    return sorted(names)


def _distribution_inventory(distributions: list[Any] | None = None) -> list[dict[str, Any]]:
    """Collect available metadata without inferring missing license information."""
    items: list[dict[str, Any]] = []
    source_distributions = distributions if distributions is not None else importlib.metadata.distributions()
    for distribution in source_distributions:
        metadata = distribution.metadata
        name = metadata.get("Name") or "unknown"
        items.append(
            {
                "name": name,
                "version": distribution.version,
                "license_expression": metadata.get("License-Expression"),
                "license": metadata.get("License"),
                "license_classifiers": sorted(
                    value
                    for value in (metadata.get_all("Classifier") or [])
                    if value.startswith("License ::")
                ),
                "declared_license_files": sorted(metadata.get_all("License-File") or []),
                "installed_license_files": _license_file_names(distribution),
                "requires_dist": sorted(metadata.get_all("Requires-Dist") or []),
            }
        )
    return sorted(
        items,
        key=lambda item: (
            item["name"].casefold(),
            item["version"],
            json.dumps(item, sort_keys=True, separators=(",", ":")),
        ),
    )



def _distribution_file_provenance(
    artifact_files: list[dict[str, Any]],
    distributions: list[Any] | None = None,
) -> dict[str, Any]:
    """Match included artifact bytes to files recorded by installed distributions.

    A match requires both SHA-256 and byte-size equality. Paths are relative to
    each distribution's installed root; absolute runner paths are never emitted.
    This is source-file provenance evidence, not proof of license compliance.
    """
    artifact_lookup: dict[tuple[str, int], list[str]] = {}
    artifact_paths: set[str] = set()
    for record in artifact_files:
        path = str(record.get("path", ""))
        digest = str(record.get("sha256", "")).lower()
        size = record.get("size_bytes")
        artifact_paths.add(path)
        if len(digest) == 64 and isinstance(size, int) and size >= 0:
            artifact_lookup.setdefault((digest, size), []).append(path)

    installed = distributions if distributions is not None else importlib.metadata.distributions()
    matches: dict[tuple[str, str, str, str, int], dict[str, Any]] = {}
    matched_artifact_paths: set[str] = set()

    for distribution in installed:
        metadata = getattr(distribution, "metadata", {})
        name = metadata.get("Name") or "unknown"
        version = str(getattr(distribution, "version", "unknown"))
        try:
            distribution_files = distribution.files or ()
            distribution_root = Path(distribution.locate_file("")).resolve()
        except (OSError, RuntimeError, TypeError, ValueError):
            continue

        for entry in distribution_files:
            raw_path = str(entry).replace("\\", "/")
            relative_path = PurePosixPath(raw_path)
            if (
                not raw_path
                or relative_path.is_absolute()
                or not relative_path.parts
                or any(part in {"", ".", ".."} for part in relative_path.parts)
                or ":" in relative_path.parts[0]
            ):
                continue

            try:
                source_file = Path(distribution.locate_file(entry)).resolve()
                source_file.relative_to(distribution_root)
                if not source_file.is_file():
                    continue
                size_bytes = source_file.stat().st_size
                digest = _sha256(source_file)
            except (OSError, RuntimeError, TypeError, ValueError):
                continue

            artifact_matches = sorted(
                artifact_lookup.get((digest, size_bytes), [])
            )
            if not artifact_matches:
                continue

            key = (str(name), version, relative_path.as_posix(), digest, size_bytes)
            matches[key] = {
                "distribution": str(name),
                "version": version,
                "source_path": relative_path.as_posix(),
                "size_bytes": size_bytes,
                "sha256": digest,
                "matches_in_artifact": artifact_matches,
            }
            matched_artifact_paths.update(artifact_matches)

    records = sorted(
        matches.values(),
        key=lambda item: (
            item["distribution"].casefold(),
            item["version"],
            item["source_path"],
            item["sha256"],
        ),
    )
    return {
        "schema": "hookstorm.windows-distribution-file-provenance.v1",
        "scope": "exact SHA-256 and byte-size matches from installed distribution file inventories",
        "matching_method": "sha256+size_bytes",
        "absolute_paths_recorded": False,
        "artifact_files_total": len(artifact_files),
        "artifact_files_with_exact_distribution_match": len(matched_artifact_paths),
        "artifact_files_without_exact_distribution_match": sorted(
            artifact_paths - matched_artifact_paths
        ),
        "matches": records,
    }

_OPENSSL_DLL_NAMES = {
    "libcrypto-3.dll",
    "libcrypto-3-x64.dll",
    "libssl-3.dll",
    "libssl-3-x64.dll",
}


def _native_dependency_search_roots() -> list[tuple[str, Path]]:
    """Return labelled native-DLL search roots without exposing absolute paths."""
    roots: dict[Path, list[str]] = {}

    def add(label: str, candidate: Path | None) -> None:
        if candidate is None:
            return
        try:
            resolved = candidate.expanduser().resolve()
            if not resolved.is_dir():
                return
        except OSError:
            return
        roots.setdefault(resolved, []).append(label)

    python_root = Path(sys.base_prefix)
    add("python_base", python_root)
    add("python_dlls", python_root / "DLLs")

    for package, label in (("PySide6", "pyside6_package"), ("shiboken6", "shiboken6_package")):
        try:
            spec = importlib.util.find_spec(package)
        except (ImportError, ModuleNotFoundError, ValueError):
            spec = None
        locations = getattr(spec, "submodule_search_locations", None) if spec else None
        if locations:
            add(label, Path(next(iter(locations))))
        elif spec is not None and spec.origin:
            add(label, Path(spec.origin).parent)

    for index, value in enumerate(os.environ.get("PATH", "").split(os.pathsep)):
        if value.strip():
            add(f"PATH[{index:03d}]", Path(value))

    return [
        (label, root)
        for root, labels in sorted(roots.items(), key=lambda item: str(item[0]).casefold())
        for label in sorted(labels)
    ]


def _safe_source_root_hint(path: Path) -> str:
    """Return a short path suffix rooted at a known non-user directory marker."""
    parts = list(path.parts)
    normalized = [part.casefold() for part in parts]
    for marker in ("site-packages", "program files (x86)", "program files", "system32", "python"):
        try:
            index = normalized.index(marker)
        except ValueError:
            continue
        suffix = parts[index : index + 4]
        if any(part.casefold() in {"users", "appdata", "temp", "_temp", "_work"} for part in suffix):
            return "user-or-temporary-path"
        return "/".join(suffix)[:160]
    return "other-path"


def _native_dependency_source_inventory(
    artifact_files: list[dict[str, Any]],
    search_roots: list[tuple[str, Path]],
) -> dict[str, Any]:
    """Inventory OpenSSL DLL candidates in build roots and match them by hash.

    Only allowlisted filenames are inspected. Absolute paths are intentionally
    omitted; source-root labels are stable, reviewable identifiers.
    """
    candidates: dict[tuple[str, str, int], dict[str, Any]] = {}

    for label, root in search_roots:
        try:
            children = list(root.iterdir())
        except OSError:
            continue
        for path in children:
            filename = path.name.casefold()
            if filename not in _OPENSSL_DLL_NAMES or not path.is_file():
                continue
            try:
                size_bytes = path.stat().st_size
                digest = _sha256(path)
            except OSError:
                continue
            key = (filename, digest, size_bytes)
            record = candidates.setdefault(
                key,
                {
                    "filename": filename,
                    "size_bytes": size_bytes,
                    "sha256": digest,
                    "search_roots": [],
                    "search_root_hints": [],
                    "pe": _pe_metadata(path),
                    "matches_in_artifact": [],
                },
            )
            record["search_roots"].append(label)
            record["search_root_hints"].append(_safe_source_root_hint(root))

    for record in candidates.values():
        record["search_roots"] = sorted(set(record["search_roots"]))
        record["search_root_hints"] = sorted(set(record["search_root_hints"]))
        record["matches_in_artifact"] = sorted(
            item["path"]
            for item in artifact_files
            if Path(item["path"]).name.casefold() == record["filename"]
            and item["sha256"] == record["sha256"]
        )

    records = sorted(
        candidates.values(),
        key=lambda item: (item["filename"], item["sha256"], item["search_roots"]),
    )
    unresolved = sorted(
        name
        for name in _OPENSSL_DLL_NAMES
        if not any(item["filename"] == name for item in records)
    )
    return {
        "schema": "hookstorm.windows-native-source-inventory.v1",
        "scope": "allowlisted OpenSSL DLL candidates in known build-time search roots",
        "absolute_paths_recorded": False,
        "files": records,
        "unresolved_filenames": unresolved,
    }


def _included_files(root: Path, include_paths: list[str]) -> list[Path]:
    root_resolved = root.resolve()
    found: dict[str, Path] = {}
    for include_path in include_paths:
        candidate = (root / include_path).resolve()
        try:
            candidate.relative_to(root_resolved)
        except ValueError as exc:
            raise ValueError(f"Included path escapes the artifact root: {include_path}") from exc
        if not candidate.exists():
            raise ValueError(f"Included path does not exist: {include_path}")
        if candidate.is_file():
            found[candidate.relative_to(root_resolved).as_posix()] = candidate
        elif candidate.is_dir():
            for child in candidate.rglob("*"):
                if child.is_file():
                    resolved = child.resolve()
                    try:
                        resolved.relative_to(root_resolved)
                    except ValueError as exc:
                        raise ValueError(
                            f"File symlink escapes the artifact root: {child}"
                        ) from exc
                    found[resolved.relative_to(root_resolved).as_posix()] = resolved
        else:
            raise ValueError(f"Included path is not a regular file or directory: {include_path}")
    return [found[key] for key in sorted(found)]


def create_manifest(
    *,
    root: Path,
    include_paths: list[str],
    app_version: str,
    source_commit: str | None = None,
    workflow_run_id: str | None = None,
    include_environment: bool = True,
) -> dict[str, Any]:
    artifact_root = root.resolve()
    if not artifact_root.is_dir():
        raise ValueError(f"Artifact root does not exist: {artifact_root}")

    files: list[dict[str, Any]] = []
    for path in _included_files(artifact_root, include_paths):
        relative = path.relative_to(artifact_root).as_posix()
        suffix = path.suffix.lower()
        entry: dict[str, Any] = {
            "path": relative,
            "size_bytes": path.stat().st_size,
            "sha256": _sha256(path),
            "kind": "pe-image" if suffix in {".dll", ".exe", ".pyd"} else "data",
        }
        if entry["kind"] == "pe-image":
            entry["pe"] = _pe_metadata(path)
        files.append(entry)

    environment: dict[str, Any] = {
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "architecture": platform.machine(),
    }
    installed_distributions = (
        list(importlib.metadata.distributions()) if include_environment else []
    )
    if include_environment:
        environment["distributions"] = _distribution_inventory(installed_distributions)

    manifest = {
        "schema": "hookstorm.windows-build-manifest.v1",
        "application": {"name": "HookStorm", "version": app_version},
        "source": {
            "commit": source_commit or os.getenv("GITHUB_SHA"),
            "ref": os.getenv("GITHUB_REF"),
            "workflow_run_id": workflow_run_id or os.getenv("GITHUB_RUN_ID"),
        },
        "build_environment": environment,
        "native_dependency_sources": _native_dependency_source_inventory(
            files, _native_dependency_search_roots()
        ),
        "included_paths": sorted(include_paths),
        "files": files,
    }
    if include_environment:
        manifest["distribution_file_provenance"] = _distribution_file_provenance(
            files, installed_distributions
        )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Artifact staging root")
    parser.add_argument(
        "--include",
        action="append",
        required=True,
        help="File or directory below the artifact root to inventory; may be repeated",
    )
    parser.add_argument("--app-version", required=True, help="HookStorm package version")
    parser.add_argument("--source-commit", default=None, help="Git commit SHA; defaults to GITHUB_SHA")
    parser.add_argument("--workflow-run-id", default=None, help="GitHub Actions run ID")
    parser.add_argument("--output", type=Path, required=True, help="Output JSON path")
    args = parser.parse_args(argv)

    try:
        manifest = create_manifest(
            root=args.root,
            include_paths=args.include,
            app_version=args.app_version,
            source_commit=args.source_commit,
            workflow_run_id=args.workflow_run_id,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        f"Wrote {len(manifest['files'])} file records to {args.output}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
