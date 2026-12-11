"""Tests for portable HookStorm data backups and safe restoration."""

import hashlib
import json
import sqlite3
import zipfile
from pathlib import Path

import pytest

from hookstorm.data_backup import (
    BackupError,
    create_backup,
    restore_backup,
    verify_backup,
)


def _sample_data(root: Path) -> None:
    (root / "scenarios").mkdir(parents=True)
    (root / "scenarios" / "sample.yaml").write_text("name: sample\n", encoding="utf-8")
    (root / "evidence").mkdir()
    (root / "evidence" / "response.json").write_text('{"status": 200}\n', encoding="utf-8")
    connection = sqlite3.connect(root / "history.sqlite3")
    try:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("CREATE TABLE runs (run_id TEXT PRIMARY KEY, scenario TEXT)")
        connection.execute("INSERT INTO runs VALUES ('run-1', 'sample')")
        connection.commit()
    finally:
        connection.close()


def test_create_and_verify_backup_includes_scenarios_history_and_evidence(tmp_path: Path) -> None:
    data = tmp_path / "HookStorm"
    data.mkdir()
    _sample_data(data)
    archive = tmp_path / "backups" / "hookstorm.zip"

    result = create_backup(data, archive)
    verified = verify_backup(archive)

    assert result["files"] == 3
    assert verified["valid"] is True
    assert verified["files"] == 3
    assert verified["uncompressed_bytes"] > 0

    with zipfile.ZipFile(archive) as zipped:
        names = set(zipped.namelist())
        assert "data/scenarios/sample.yaml" in names
        assert "data/evidence/response.json" in names
        assert "data/history.sqlite3" in names
        assert "manifest.json" in names
        assert not any(name.endswith(("-wal", "-shm")) for name in names)


def test_restore_replaces_data_after_full_validation(tmp_path: Path) -> None:
    original = tmp_path / "original"
    original.mkdir()
    _sample_data(original)
    archive = tmp_path / "hookstorm.zip"
    create_backup(original, archive)

    current = tmp_path / "HookStorm"
    current.mkdir()
    (current / "obsolete.txt").write_text("old", encoding="utf-8")
    result = restore_backup(archive, current)

    assert result["restored"] is True
    assert not (current / "obsolete.txt").exists()
    assert (current / "scenarios" / "sample.yaml").read_text(encoding="utf-8") == "name: sample\n"
    assert (current / "evidence" / "response.json").is_file()
    with sqlite3.connect(current / "history.sqlite3") as connection:
        row = connection.execute("SELECT run_id, scenario FROM runs").fetchone()
    assert row == ("run-1", "sample")


def test_verify_rejects_changed_archive_content(tmp_path: Path) -> None:
    data = tmp_path / "data"
    data.mkdir()
    (data / "scenario.yaml").write_text("name: original\n", encoding="utf-8")
    archive = tmp_path / "hookstorm.zip"
    create_backup(data, archive)

    changed = tmp_path / "changed.zip"
    with zipfile.ZipFile(archive) as source, zipfile.ZipFile(changed, "w") as target:
        for name in source.namelist():
            payload = source.read(name)
            if name == "data/scenario.yaml":
                payload = payload.replace(b"original", b"modified")
            target.writestr(name, payload)

    with pytest.raises(BackupError, match="checksum mismatch"):
        verify_backup(changed)


def test_verify_rejects_path_traversal_manifest(tmp_path: Path) -> None:
    archive = tmp_path / "unsafe.zip"
    manifest = {
        "format": "hookstorm-data-backup",
        "version": 1,
        "created_at": "2026-12-11T00:00:00+00:00",
        "files": [{
            "path": "../outside.txt",
            "size": 1,
            "sha256": hashlib.sha256(b"x").hexdigest(),
        }],
        "directories": [],
    }
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("manifest.json", json.dumps(manifest))
        zipped.writestr("data/../outside.txt", b"x")

    with pytest.raises(BackupError, match="unsafe file path"):
        verify_backup(archive)


def test_backup_destination_must_be_outside_data_directory(tmp_path: Path) -> None:
    data = tmp_path / "HookStorm"
    data.mkdir()

    with pytest.raises(BackupError, match="outside"):
        create_backup(data, data / "backup.zip")


def test_restore_rejects_invalid_archive_without_touching_existing_data(tmp_path: Path) -> None:
    current = tmp_path / "HookStorm"
    current.mkdir()
    sentinel = current / "keep.txt"
    sentinel.write_text("keep", encoding="utf-8")
    invalid = tmp_path / "invalid.zip"
    invalid.write_bytes(b"not a zip file")

    with pytest.raises(BackupError):
        restore_backup(invalid, current)

    assert sentinel.read_text(encoding="utf-8") == "keep"



def test_backup_captures_committed_wal_data_while_database_is_open(tmp_path: Path) -> None:
    data = tmp_path / "HookStorm"
    data.mkdir()
    database = data / "history.sqlite3"
    connection = sqlite3.connect(database)
    try:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("CREATE TABLE runs (run_id TEXT PRIMARY KEY)")
        connection.execute("INSERT INTO runs VALUES ('committed-in-wal')")
        connection.commit()

        archive = tmp_path / "wal-backup.zip"
        create_backup(data, archive)

        with zipfile.ZipFile(archive) as zipped:
            snapshot = tmp_path / "snapshot.sqlite3"
            snapshot.write_bytes(zipped.read("data/history.sqlite3"))
        with sqlite3.connect(snapshot) as restored:
            row = restored.execute("SELECT run_id FROM runs").fetchone()
        assert row == ("committed-in-wal",)
    finally:
        connection.close()


def test_restore_rolls_back_if_directory_swap_fails(tmp_path: Path, monkeypatch) -> None:
    import hookstorm.data_backup as data_backup

    original = tmp_path / "original"
    original.mkdir()
    (original / "new.txt").write_text("new", encoding="utf-8")
    archive = tmp_path / "hookstorm.zip"
    create_backup(original, archive)

    current = tmp_path / "HookStorm"
    current.mkdir()
    sentinel = current / "keep.txt"
    sentinel.write_text("keep", encoding="utf-8")
    real_replace = data_backup.os.replace
    calls = 0

    def fail_second_replace(source, destination):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("simulated directory swap failure")
        return real_replace(source, destination)

    monkeypatch.setattr(data_backup.os, "replace", fail_second_replace)

    with pytest.raises(BackupError, match="Could not restore"):
        restore_backup(archive, current)

    assert sentinel.read_text(encoding="utf-8") == "keep"
    assert not (current / "new.txt").exists()
