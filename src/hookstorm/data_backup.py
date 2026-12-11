"""Portable, integrity-checked backups for HookStorm's local application data."""

from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

_BACKUP_FORMAT = "hookstorm-data-backup"
_BACKUP_VERSION = 1
_MANIFEST_NAME = "manifest.json"
_MAX_FILES = 10_000
_MAX_TOTAL_BYTES = 2 * 1024 * 1024 * 1024
_MAX_FILE_BYTES = 512 * 1024 * 1024
_MAX_MANIFEST_BYTES = 2 * 1024 * 1024
_COPY_CHUNK = 1024 * 1024


class BackupError(RuntimeError):
    """Raised when a HookStorm backup cannot safely be created or restored."""


def default_data_directory() -> Path:
    """Return the same per-user data directory used by the desktop application."""
    if sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return root / "HookStorm"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(_COPY_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _snapshot_sqlite(source: Path, destination: Path) -> None:
    """Use SQLite's online backup API so WAL-backed history is captured consistently."""
    source_connection: sqlite3.Connection | None = None
    target_connection: sqlite3.Connection | None = None
    try:
        source_connection = sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True, timeout=10)
        target_connection = sqlite3.connect(destination)
        source_connection.backup(target_connection)
        result = target_connection.execute("PRAGMA integrity_check").fetchone()
        if result is None or result[0] != "ok":
            raise BackupError("The history database snapshot failed SQLite integrity_check.")
    except (OSError, sqlite3.Error) as exc:
        raise BackupError(f"Could not snapshot the HookStorm history database: {exc}") from exc
    finally:
        if target_connection is not None:
            target_connection.close()
        if source_connection is not None:
            source_connection.close()


def create_backup(
    data_directory: str | Path,
    destination: str | Path,
) -> dict[str, Any]:
    """Create an atomic ZIP backup of scenarios, history, and local evidence."""
    source = Path(data_directory).expanduser().resolve()
    target = Path(destination).expanduser().resolve()
    if not source.is_dir():
        raise BackupError(f"HookStorm data directory does not exist: {source}")
    if _is_within(target, source):
        raise BackupError("Choose a backup destination outside the HookStorm data directory.")
    if target == source:
        raise BackupError("The backup destination cannot be the data directory.")

    target.parent.mkdir(parents=True, exist_ok=True)
    temporary_root = Path(tempfile.mkdtemp(prefix="hookstorm-backup-"))
    temporary_archive = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    entries: list[dict[str, Any]] = []
    directories: list[str] = []
    total_bytes = 0

    try:
        snapshot_root = temporary_root / "snapshot"
        snapshot_root.mkdir()
        for current, dirnames, filenames in os.walk(source, followlinks=False):
            current_path = Path(current)
            relative_dir = current_path.relative_to(source)
            for name in list(dirnames):
                directory = current_path / name
                if directory.is_symlink():
                    raise BackupError(f"Symbolic links are not supported in backups: {directory}")
                directories.append((relative_dir / name).as_posix())
            for name in filenames:
                original = current_path / name
                if original.is_symlink() or not original.is_file():
                    raise BackupError(f"Unsupported file in HookStorm data: {original}")
                relative = original.relative_to(source)
                archive_name = relative.as_posix()
                if archive_name.endswith(("-wal", "-shm")) and relative.name.startswith("history.sqlite3"):
                    continue
                size = original.stat().st_size
                if size > _MAX_FILE_BYTES:
                    raise BackupError(f"File exceeds the backup limit ({_MAX_FILE_BYTES} bytes): {archive_name}")
                total_bytes += size
                if total_bytes > _MAX_TOTAL_BYTES or len(entries) >= _MAX_FILES:
                    raise BackupError("HookStorm data exceeds the supported backup size or file-count limit.")

                copied = snapshot_root / relative
                copied.parent.mkdir(parents=True, exist_ok=True)
                if relative.as_posix() == "history.sqlite3":
                    _snapshot_sqlite(original, copied)
                else:
                    shutil.copy2(original, copied)
                copied_size = copied.stat().st_size
                if copied_size > _MAX_FILE_BYTES:
                    raise BackupError(f"Snapshot exceeds the per-file backup limit: {archive_name}")
                total_bytes += copied_size - size
                if total_bytes > _MAX_TOTAL_BYTES:
                    raise BackupError("HookStorm data exceeds the supported backup size or file-count limit.")
                entries.append({
                    "path": archive_name,
                    "size": copied_size,
                    "sha256": _sha256(copied),
                })

        manifest = {
            "format": _BACKUP_FORMAT,
            "version": _BACKUP_VERSION,
            "created_at": datetime.now(UTC).isoformat(),
            "files": sorted(entries, key=lambda item: item["path"]),
            "directories": sorted(set(directories)),
        }
        manifest_bytes = json.dumps(
            manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        if len(manifest_bytes) > _MAX_MANIFEST_BYTES:
            raise BackupError("The backup manifest is unexpectedly large.")

        try:
            temporary_archive.unlink()
        except FileNotFoundError:
            pass
        with zipfile.ZipFile(temporary_archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            archive.writestr(_MANIFEST_NAME, manifest_bytes)
            for entry in manifest["files"]:
                archive.write(snapshot_root / Path(entry["path"]), f"data/{entry['path']}")

        if os.name == "posix":
            os.chmod(temporary_archive, 0o600)
        os.replace(temporary_archive, target)
        return {
            "path": str(target),
            "files": len(entries),
            "bytes": target.stat().st_size,
            "created_at": manifest["created_at"],
        }
    except (OSError, zipfile.BadZipFile) as exc:
        raise BackupError(f"Could not create HookStorm backup: {exc}") from exc
    finally:
        shutil.rmtree(temporary_root, ignore_errors=True)
        try:
            temporary_archive.unlink()
        except FileNotFoundError:
            pass


def _safe_archive_path(value: str) -> PurePosixPath:
    if not isinstance(value, str) or not value or chr(92) in value:
        raise BackupError("Backup contains an invalid file path.")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise BackupError("Backup contains an unsafe file path.")
    if path.parts and ":" in path.parts[0]:
        raise BackupError("Backup contains a drive-qualified file path.")
    return path


def _read_manifest(archive: zipfile.ZipFile) -> tuple[dict[str, Any], dict[str, zipfile.ZipInfo]]:
    infos = archive.infolist()
    if len(infos) > _MAX_FILES + 1:
        raise BackupError("Backup contains too many archive entries.")
    by_name: dict[str, zipfile.ZipInfo] = {}
    for info in infos:
        if info.filename in by_name:
            raise BackupError("Backup contains duplicate archive entries.")
        by_name[info.filename] = info
        mode = (info.external_attr >> 16) & 0xFFFF
        if stat.S_ISLNK(mode):
            raise BackupError("Symbolic links are not allowed in HookStorm backups.")
    manifest_info = by_name.get(_MANIFEST_NAME)
    if manifest_info is None or manifest_info.file_size > _MAX_MANIFEST_BYTES:
        raise BackupError("Backup manifest is missing or too large.")
    try:
        manifest = json.loads(archive.read(manifest_info))
    except (UnicodeDecodeError, json.JSONDecodeError, zipfile.BadZipFile) as exc:
        raise BackupError("Backup manifest is invalid.") from exc
    if (
        not isinstance(manifest, dict)
        or manifest.get("format") != _BACKUP_FORMAT
        or manifest.get("version") != _BACKUP_VERSION
        or not isinstance(manifest.get("files"), list)
        or not isinstance(manifest.get("directories"), list)
    ):
        raise BackupError("Unsupported or invalid HookStorm backup format.")

    expected: set[str] = {_MANIFEST_NAME}
    total = 0
    seen_paths: set[str] = set()
    for entry in manifest["files"]:
        if not isinstance(entry, dict):
            raise BackupError("Backup manifest contains an invalid file entry.")
        relative = _safe_archive_path(entry.get("path"))
        name = relative.as_posix()
        if name in seen_paths:
            raise BackupError("Backup manifest contains duplicate file paths.")
        seen_paths.add(name)
        size = entry.get("size")
        digest = entry.get("sha256")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0 or size > _MAX_FILE_BYTES:
            raise BackupError("Backup manifest contains an invalid file size.")
        if not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise BackupError("Backup manifest contains an invalid checksum.")
        total += size
        if total > _MAX_TOTAL_BYTES:
            raise BackupError("Backup exceeds the supported uncompressed size.")
        archive_name = f"data/{name}"
        info = by_name.get(archive_name)
        if info is None or info.file_size != size:
            raise BackupError(f"Backup file is missing or has an invalid size: {name}")
        if info.file_size and info.compress_size == 0:
            raise BackupError("Backup contains an invalid compressed entry.")
        if info.compress_size and info.file_size / info.compress_size > 10000:
            raise BackupError("Backup contains an excessive compression ratio.")
        expected.add(archive_name)

    if any(not isinstance(item, str) for item in manifest["directories"]):
        raise BackupError("Backup manifest contains an invalid directory entry.")
    directory_names: set[str] = set()
    for directory in manifest["directories"]:
        relative = _safe_archive_path(directory)
        name = relative.as_posix()
        if name in directory_names:
            raise BackupError("Backup manifest contains duplicate directory paths.")
        directory_names.add(name)
    if set(by_name) != expected:
        raise BackupError("Backup contains unexpected or unlisted archive entries.")
    return manifest, by_name


def verify_backup(archive_path: str | Path) -> dict[str, Any]:
    """Validate backup structure, file hashes, and any bundled SQLite history."""
    path = Path(archive_path).expanduser().resolve()
    try:
        with zipfile.ZipFile(path, "r") as archive:
            manifest, _ = _read_manifest(archive)
            for entry in manifest["files"]:
                name = f"data/{entry['path']}"
                digest = hashlib.sha256()
                verified_size = 0
                with archive.open(name) as stream:
                    while chunk := stream.read(_COPY_CHUNK):
                        verified_size += len(chunk)
                        if verified_size > entry["size"]:
                            raise BackupError(f"Backup file expanded beyond its declared size: {entry['path']}")
                        digest.update(chunk)
                if verified_size != entry["size"] or digest.hexdigest() != entry["sha256"]:
                    raise BackupError(f"Backup checksum mismatch: {entry['path']}")
            history = next((item for item in manifest["files"] if item["path"] == "history.sqlite3"), None)
            if history is not None:
                with tempfile.TemporaryDirectory(prefix="hookstorm-verify-") as directory:
                    database = Path(directory) / "history.sqlite3"
                    with archive.open("data/history.sqlite3") as source, database.open("wb") as target:
                        shutil.copyfileobj(source, target, _COPY_CHUNK)
                    try:
                        with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
                            result = connection.execute("PRAGMA integrity_check").fetchone()
                    except sqlite3.Error as exc:
                        raise BackupError("Backup history database is not a valid SQLite database.") from exc
                    if result is None or result[0] != "ok":
                        raise BackupError("Backup history database failed SQLite integrity_check.")
            return {
                "valid": True,
                "created_at": manifest.get("created_at"),
                "files": len(manifest["files"]),
                "uncompressed_bytes": sum(item["size"] for item in manifest["files"]),
            }
    except (OSError, zipfile.BadZipFile, KeyError) as exc:
        raise BackupError(f"Could not read HookStorm backup: {exc}") from exc


def restore_backup(
    archive_path: str | Path,
    data_directory: str | Path,
) -> dict[str, Any]:
    """Verify, stage, then atomically replace the data directory with rollback on failure.

    Close HookStorm Desktop before calling this function. Existing data is retained
    in a sibling rollback directory until the replacement has been installed.
    """
    archive_path = Path(archive_path).expanduser().resolve()
    data_dir = Path(data_directory).expanduser().resolve()
    if _is_within(archive_path, data_dir):
        raise BackupError("Choose a backup archive outside the HookStorm data directory.")
    if data_dir.is_symlink() or (data_dir.exists() and not data_dir.is_dir()):
        raise BackupError("The HookStorm data path must be a real directory.")
    verification = verify_backup(archive_path)
    parent = data_dir.parent
    parent.mkdir(parents=True, exist_ok=True)
    staging_root = Path(tempfile.mkdtemp(prefix=".hookstorm-restore-", dir=parent))
    staged_data = staging_root / "data"
    staged_data.mkdir()
    if os.name == "posix":
        os.chmod(staged_data, 0o700)
    previous = parent / f".{data_dir.name}.before-restore-{os.getpid()}"
    moved_current = False

    try:
        with zipfile.ZipFile(archive_path, "r") as archive:
            manifest, _ = _read_manifest(archive)
            for directory in manifest["directories"]:
                relative = _safe_archive_path(directory)
                directory_path = staged_data / Path(*relative.parts)
                directory_path.mkdir(parents=True, exist_ok=True)
                if os.name == "posix":
                    os.chmod(directory_path, 0o700)
            for entry in manifest["files"]:
                relative = _safe_archive_path(entry["path"])
                destination = staged_data / Path(*relative.parts)
                destination.parent.mkdir(parents=True, exist_ok=True)
                if os.name == "posix":
                    os.chmod(destination.parent, 0o700)
                digest = hashlib.sha256()
                written = 0
                with archive.open(f"data/{relative.as_posix()}") as source, destination.open("xb") as target:
                    while chunk := source.read(_COPY_CHUNK):
                        written += len(chunk)
                        if written > entry["size"]:
                            raise BackupError(f"Backup file expanded beyond its declared size: {entry['path']}")
                        digest.update(chunk)
                        target.write(chunk)
                if written != entry["size"] or digest.hexdigest() != entry["sha256"]:
                    raise BackupError(f"Backup checksum mismatch while restoring: {entry['path']}")
                if os.name == "posix":
                    os.chmod(destination, 0o600 if relative.name == "history.sqlite3" else 0o600)

        if (staged_data / "history.sqlite3").is_file():
            history_snapshot = staged_data / "history.sqlite3"
            with closing(sqlite3.connect(f"{history_snapshot.as_uri()}?mode=ro", uri=True)) as connection:
                result = connection.execute("PRAGMA integrity_check").fetchone()
            if result is None or result[0] != "ok":
                raise BackupError("Restored history database failed SQLite integrity_check.")

        if data_dir.exists():
            if previous.exists():
                raise BackupError(f"Cannot safely restore because rollback path already exists: {previous}")
            os.replace(data_dir, previous)
            moved_current = True
        try:
            os.replace(staged_data, data_dir)
        except OSError:
            if moved_current and previous.exists():
                os.replace(previous, data_dir)
                moved_current = False
            raise

        if moved_current:
            shutil.rmtree(previous, ignore_errors=True)
            moved_current = False
        return {
            "restored": True,
            "path": str(data_dir),
            "files": verification["files"],
            "created_at": verification["created_at"],
        }
    except (OSError, zipfile.BadZipFile, sqlite3.Error) as exc:
        if moved_current and previous.exists() and not data_dir.exists():
            os.replace(previous, data_dir)
            moved_current = False
        raise BackupError(f"Could not restore HookStorm data: {exc}") from exc
    finally:
        shutil.rmtree(staging_root, ignore_errors=True)


def main() -> int:
    """CLI entry point for creating, verifying, and restoring local data backups."""
    parser = argparse.ArgumentParser(
        prog="hookstorm-data",
        description="Back up and restore HookStorm scenarios, history, and local evidence.",
    )
    parser.add_argument("--data-dir", type=Path, default=default_data_directory())
    commands = parser.add_subparsers(dest="command", required=True)
    backup_parser = commands.add_parser("backup", help="Create a verified local data archive.")
    backup_parser.add_argument("destination", type=Path)
    verify_parser = commands.add_parser("verify", help="Verify an existing backup archive.")
    verify_parser.add_argument("archive", type=Path)
    restore_parser = commands.add_parser("restore", help="Restore data from a verified archive.")
    restore_parser.add_argument("archive", type=Path)
    restore_parser.add_argument("--yes", action="store_true", help="Confirm replacing the current data directory.")
    args = parser.parse_args()

    try:
        if args.command == "backup":
            result = create_backup(args.data_dir, args.destination)
        elif args.command == "verify":
            result = verify_backup(args.archive)
        else:
            if not args.yes:
                parser.error("restore replaces the current data directory; pass --yes after closing HookStorm.")
            result = restore_backup(args.archive, args.data_dir)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except BackupError as exc:
        print(f"hookstorm-data: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
