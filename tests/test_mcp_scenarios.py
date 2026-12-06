"""Focused tests for safe MCP scenario file resolution and loading."""

from __future__ import annotations

from pathlib import Path

import pytest

from hookstorm.mcp_scenarios import (
    _MAX_SCENARIO_FILE_BYTES,
    _load_scenario,
    _resolve_scenario_path,
    _scenario_root,
)


def _write_scenario(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "version: 1\nname: Safe scenario\nevents:\n"
        "  - id: ping\n    event_id: evt_safe\n",
        encoding="utf-8",
    )
    return path


def test_scenario_root_uses_explicit_path_and_resolves_it(tmp_path: Path) -> None:
    root = tmp_path / "scenarios"
    root.mkdir()

    assert _scenario_root(root) == root.resolve()


def test_scenario_root_uses_environment_override(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path / "from-env"
    root.mkdir()
    monkeypatch.setenv("HOOKSTORM_MCP_SCENARIO_ROOT", str(root))

    assert _scenario_root(None) == root.resolve()


@pytest.mark.parametrize("value", ["", "   ", None])
def test_scenario_path_rejects_empty_values(value: str | None, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="non-empty path"):
        _resolve_scenario_path(value, tmp_path)


def test_scenario_path_must_stay_inside_root(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    outside = _write_scenario(tmp_path / "outside.yaml")

    with pytest.raises(ValueError, match="stay inside"):
        _resolve_scenario_path(str(outside), root)


def test_scenario_path_requires_existing_yaml_file(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()

    with pytest.raises(ValueError, match="does not exist"):
        _resolve_scenario_path("missing.yaml", root)

    text_file = root / "scenario.txt"
    text_file.write_text("not yaml", encoding="utf-8")
    with pytest.raises(ValueError, match="YAML file"):
        _resolve_scenario_path(text_file.name, root)


def test_scenario_path_enforces_file_size_limit(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    oversized = root / "oversized.yaml"
    oversized.write_bytes(b"x" * (_MAX_SCENARIO_FILE_BYTES + 1))

    with pytest.raises(ValueError, match="safety limit"):
        _resolve_scenario_path(oversized.name, root)


def test_load_scenario_returns_resolved_path_and_validated_data(tmp_path: Path) -> None:
    root = tmp_path / "root"
    path = _write_scenario(root / "scenario.yaml")

    resolved, scenario = _load_scenario("scenario.yaml", root)

    assert resolved == path.resolve()
    assert scenario["name"] == "Safe scenario"
    assert scenario["events"][0]["event_id"] == "evt_safe"


def test_scenario_root_rejects_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="existing directory"):
        _scenario_root(tmp_path / "missing")
