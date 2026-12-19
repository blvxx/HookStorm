from __future__ import annotations

import re
from pathlib import Path

import yaml


def test_demo_pages_workflow_uses_minimal_permissions_and_pinned_actions() -> None:
    root = Path(__file__).resolve().parents[1]
    path = root / ".github/workflows/demo-pages.yml"
    workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"push", "workflow_dispatch"}
    assert workflow["on"]["push"]["branches"] == ["main"]
    assert {
        ".github/workflows/demo-pages.yml",
        "docs/demo-site/**",
        "src/**",
        "pyproject.toml",
    } == set(workflow["on"]["push"]["paths"])
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["jobs"]["build"]["permissions"] == {"contents": "read"}
    assert workflow["jobs"]["deploy"]["permissions"] == {"pages": "write", "id-token": "write"}
    assert workflow["jobs"]["deploy"]["if"] == "github.event_name == 'workflow_dispatch'"
    for job in workflow["jobs"].values():
        for step in job["steps"]:
            action = step.get("uses")
            if action:
                assert re.fullmatch(r"[^@]+@[0-9a-f]{40}", action)
            if action and action.startswith("actions/checkout@"):
                assert step["with"]["persist-credentials"] == "false"
    assert "hookstorm demo --format html --output site/report.html" in str(workflow)


def test_demo_recording_tape_runs_only_the_local_cli_demo() -> None:
    root = Path(__file__).resolve().parents[1]
    tape = (root / "demo/recording.tape").read_text(encoding="utf-8")
    assert "Output demo.gif" in tape
    assert "hookstorm demo --format html --output demo-report.html" in tape
    assert "HOOKSTORM_TARGET_URL" not in tape
