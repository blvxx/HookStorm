"""Safe scenario-root resolution and bounded MCP scenario loading."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from hookstorm.config import load_scenario

_MAX_SCENARIO_FILE_BYTES = 2 * 1024 * 1024


def _scenario_root(value: str | Path | None) -> Path:
    raw = value if value is not None else os.getenv(
        "HOOKSTORM_MCP_SCENARIO_ROOT", os.getcwd()
    )
    root = Path(raw).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"Scenario root is not an existing directory: {root}")
    return root


def _resolve_scenario_path(value: str, root: Path) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("scenario_path must be a non-empty path")
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        resolved = candidate.resolve(strict=True)
    except FileNotFoundError as exc:
        raise ValueError(f"Scenario file does not exist: {value}") from exc
    except OSError as exc:
        raise ValueError(f"Cannot resolve scenario file: {exc}") from exc

    if not resolved.is_relative_to(root):
        raise ValueError("Scenario path must stay inside HOOKSTORM_MCP_SCENARIO_ROOT")
    if not resolved.is_file() or resolved.suffix.lower() not in {".yaml", ".yml"}:
        raise ValueError("Scenario path must reference a YAML file")
    try:
        size = resolved.stat().st_size
    except OSError as exc:
        raise ValueError(f"Cannot inspect scenario file: {exc}") from exc
    if size > _MAX_SCENARIO_FILE_BYTES:
        raise ValueError(
            f"Scenario file exceeds the MCP safety limit of "
            f"{_MAX_SCENARIO_FILE_BYTES // (1024 * 1024)} MiB"
        )
    return resolved


def _load_scenario(value: str, root: Path) -> tuple[Path, dict[str, Any]]:
    path = _resolve_scenario_path(value, root)
    return path, load_scenario(path)
