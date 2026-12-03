from __future__ import annotations

from pathlib import Path

import yaml


def test_composite_action_installs_a_pinned_pypi_version_and_runs_cli() -> None:
    root = Path(__file__).resolve().parents[1]
    action = yaml.load((root / "action.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert action["runs"]["using"] == "composite"
    assert action["inputs"]["version"]["required"] == "true"
    assert action["inputs"]["target-url"]["required"] == "true"
    assert action["inputs"]["allow-remote"]["default"] == "false"
    assert action["inputs"]["allow-insecure-http"]["default"] == "false"
    steps = action["runs"]["steps"]
    install = steps[0]
    assert install["env"]["HOOKSTORM_VERSION"] == "${{ inputs.version }}"
    assert 'python -m pip install "hookstorm==${HOOKSTORM_VERSION}"' in install["run"]
    run = steps[1]
    assert run["env"]["HOOKSTORM_SECRET"] == "${{ inputs.secret }}"
    assert "hookstorm run \"$HOOKSTORM_SCENARIO\"" in run["run"]
    assert "--allow-remote" in run["run"]
    assert "--allow-insecure-http" in run["run"]
    assert "set -euo pipefail" in run["run"]


def test_github_action_guide_covers_pypi_and_report_upload() -> None:
    root = Path(__file__).resolve().parents[1]
    guide = (root / "docs/github-action.md").read_text(encoding="utf-8")
    assert "<published-version>" in guide
    assert "actions/upload-artifact" in guide
    assert "full commit SHA" in guide
