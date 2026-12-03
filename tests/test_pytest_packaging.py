from __future__ import annotations

import tomllib
from pathlib import Path


def test_pytest_plugin_is_optional_and_registered() -> None:
    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["optional-dependencies"]["pytest"] == ["pytest>=8.0,<10"]
    assert project["project"]["entry-points"]["pytest11"]["hookstorm"] == "hookstorm.pytest_plugin"
    assert "Framework :: Pytest" in project["project"]["classifiers"]
    assert (root / "src/hookstorm/pytest_plugin.py").is_file()
