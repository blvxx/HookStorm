from __future__ import annotations

from pathlib import Path

import yaml


def test_published_github_release_does_not_automatically_publish_to_pypi() -> None:
    workflow_path = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "release.yml"
    workflow = yaml.load(workflow_path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)

    dispatch_inputs = workflow["on"]["workflow_dispatch"]["inputs"]
    assert workflow["on"]["release"]["types"] == ["published"]
    assert dispatch_inputs["release_tag"]["required"] == "true"
    assert dispatch_inputs["prerelease"]["type"] == "boolean"
    assert dispatch_inputs["publish_to_pypi"]["type"] == "boolean"
    assert dispatch_inputs["publish_to_pypi"]["required"] == "true"
    assert dispatch_inputs["publish_to_pypi"]["default"] == "false"
    assert "if" not in workflow["jobs"]["build"]["steps"][4]

    publish = workflow["jobs"]["publish"]
    assert publish["needs"] == "build"
    assert publish["if"] == (
        "github.event_name == 'workflow_dispatch' && inputs.publish_to_pypi == true"
    )
    # A normal GitHub Release publication must never trigger PyPI publication.
    assert "github.event_name == 'release'" not in publish["if"]
    assert "vars.PUBLISH_TO_PYPI" not in publish["if"]
    assert workflow["jobs"]["attach"]["if"] == (
        "(github.event_name == 'release' && github.event.action == 'published') "
        "|| github.event_name == 'workflow_dispatch'"
    )


def test_only_pypi_publish_job_has_oidc_permission() -> None:
    workflow_path = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "release.yml"
    workflow = yaml.load(workflow_path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)

    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["jobs"]["build"]["permissions"] == {"contents": "read"}
    assert workflow["jobs"]["publish"]["permissions"] == {"id-token": "write"}


def test_release_workflow_actions_are_pinned_to_full_commit_shas() -> None:
    workflow_path = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "release.yml"
    workflow_text = workflow_path.read_text(encoding="utf-8")
    workflow = yaml.load(workflow_text, Loader=yaml.BaseLoader)

    action_uses = [
        step["uses"]
        for job in workflow["jobs"].values()
        for step in job["steps"]
        if "uses" in step
    ]
    assert action_uses
    for action in action_uses:
        reference = action.rsplit("@", 1)[1].split()[0]
        assert len(reference) == 40
        assert all(character in "0123456789abcdef" for character in reference)



def test_release_commit_must_be_reachable_from_main() -> None:
    workflow_path = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "release.yml"
    workflow = yaml.load(workflow_path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    steps = workflow["jobs"]["build"]["steps"]

    checkout = steps[0]
    assert checkout["with"]["fetch-depth"] == "0"
    assert checkout["with"]["ref"] == (
        "${{ github.event_name == 'release' && github.event.release.tag_name || inputs.release_tag || github.ref }}"
    )

    ancestry_check = next(
        step for step in steps
        if step.get("name") == "Verify release commit is reachable from main"
    )
    assert "if" not in ancestry_check
    assert "git merge-base --is-ancestor" in ancestry_check["run"]
    assert "refs/tags/$RELEASE_TAG" in ancestry_check["run"]
    assert "FETCH_HEAD" in ancestry_check["run"]



def test_release_workflow_smoke_tests_wheel_and_source_distribution() -> None:
    workflow_path = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "release.yml"
    workflow = yaml.load(workflow_path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    steps = workflow["jobs"]["build"]["steps"]

    smoke_test = next(
        step for step in steps
        if step.get("name") == "Smoke-test wheel and source distribution"
    )
    script = smoke_test["run"]
    assert script == "python scripts/smoke_wheel.py --all"
    assert "examples/" not in script

    package_smoke = (
        Path(__file__).resolve().parents[1] / "scripts" / "smoke_wheel.py"
    ).read_text(encoding="utf-8")
    assert '"init"' in package_smoke
    assert '"--no-workflow"' in package_smoke
    assert '"quickstart"' in package_smoke
    assert '"quickstart-scenario.yaml"' in package_smoke
    assert '"quickstart-report.html"' in package_smoke
    assert '"validate"' in package_smoke
    assert '"--all"' in package_smoke
    assert "smoke-scenario.yaml" in package_smoke
    assert '"demo"' in package_smoke
    assert '"--format"' in package_smoke
    assert '"json"' in package_smoke
    assert "demo-report.json" in package_smoke
    assert "summary['success'] is True" in package_smoke
    assert "summary['total_deliveries'] == 2" in package_smoke
    assert "summary['attempts'] == 4" in package_smoke
    assert "examples/" not in package_smoke

    smoke_test_index = steps.index(smoke_test)
    upload_index = next(
        index for index, step in enumerate(steps)
        if step.get("name") == "Upload release distributions"
    )
    assert smoke_test_index < upload_index



def test_ci_builds_and_smoke_tests_wheel_and_source_distribution() -> None:
    workflow_path = (
        Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"
    )
    workflow = yaml.load(workflow_path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    steps = workflow["jobs"]["test"]["steps"]

    build = next(step for step in steps if step.get("name") == "Build wheel and source distribution")
    smoke = next(
        step
        for step in steps
        if step.get("name") == "Smoke-test installed wheel and source distribution"
    )

    assert build["run"] == "python -m build --sdist --wheel --outdir dist"
    assert smoke["run"] == "python scripts/smoke_wheel.py --all"
    assert steps.index(build) < steps.index(smoke)


def test_all_repository_workflow_actions_are_pinned_to_full_commit_shas() -> None:
    import re

    workflow_dir = Path(__file__).resolve().parents[1] / ".github" / "workflows"
    workflow_paths = sorted((*workflow_dir.glob("*.yml"), *workflow_dir.glob("*.yaml")))
    assert workflow_paths

    for workflow_path in workflow_paths:
        workflow = yaml.load(workflow_path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        for job_name, job in workflow.get("jobs", {}).items():
            for step in job.get("steps", []):
                action = step.get("uses")
                if action is None or action.startswith("./"):
                    continue
                reference = action.rsplit("@", 1)[-1].split()[0]
                assert re.fullmatch(r"[0-9a-f]{40}", reference), (
                    f"{workflow_path.relative_to(workflow_dir.parent.parent)} "
                    f"job {job_name!r} uses an unpinned action: {action}"
                )


def test_repository_workflows_do_not_persist_checkout_credentials() -> None:
    workflow_dir = Path(__file__).resolve().parents[1] / ".github" / "workflows"
    workflow_paths = sorted((*workflow_dir.glob("*.yml"), *workflow_dir.glob("*.yaml")))

    checkouts = []
    for workflow_path in workflow_paths:
        workflow = yaml.load(
            workflow_path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader
        )
        for job in workflow.get("jobs", {}).values():
            checkouts.extend(
                step
                for step in job.get("steps", [])
                if step.get("uses", "").startswith("actions/checkout@")
            )

    assert checkouts
    for checkout in checkouts:
        assert checkout.get("with", {}).get("persist-credentials") == "false"



def test_published_release_attaches_validated_distributions_with_limited_permissions() -> None:
    workflow_path = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "release.yml"
    workflow = yaml.load(workflow_path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)

    attach = workflow["jobs"]["attach"]
    assert attach["if"] == (
        "(github.event_name == 'release' && github.event.action == 'published') "
        "|| github.event_name == 'workflow_dispatch'"
    )
    assert attach["needs"] == "build"
    assert attach["permissions"] == {"contents": "write"}

    download = next(step for step in attach["steps"] if step.get("name") == "Download validated distributions")
    assert download["uses"] == "actions/download-artifact@37930b1c2abaa49bbe596cd826c3c89aef350131"
    assert download["with"] == {"name": "python-distributions", "path": "dist/"}

    upload = next(step for step in attach["steps"] if step.get("name") == "Attach wheel and source archive")
    assert upload["env"]["GH_TOKEN"] == "${{ github.token }}"
    assert upload["env"]["RELEASE_TAG"] == "${{ github.event_name == 'release' && github.event.release.tag_name || inputs.release_tag }}"
    assert upload["run"] == (
        'gh release upload "$RELEASE_TAG" dist/* --repo "$GITHUB_REPOSITORY" --clobber'
    )
    assert "--clobber" in upload["run"]

    assert workflow["jobs"]["publish"]["permissions"] == {"id-token": "write"}



def test_ci_validates_distribution_metadata_before_clean_install_smoke() -> None:
    workflow_path = (
        Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"
    )
    workflow = yaml.load(workflow_path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    steps = workflow["jobs"]["test"]["steps"]

    install = next(step for step in steps if step.get("name") == "Install")
    assert '"twine>=6,<7"' in install["run"]

    build = next(
        step for step in steps
        if step.get("name") == "Build wheel and source distribution"
    )
    metadata = next(
        step for step in steps
        if step.get("name") == "Validate distribution metadata"
    )
    smoke = next(
        step for step in steps
        if step.get("name") == "Smoke-test installed wheel and source distribution"
    )
    assert metadata["run"] == "python -m twine check dist/*"
    assert steps.index(build) < steps.index(metadata) < steps.index(smoke)


def test_changelog_has_single_current_alpha_section_and_versioned_history() -> None:
    import tomllib

    project_path = Path(__file__).resolve().parents[1] / "pyproject.toml"
    changelog_path = Path(__file__).resolve().parents[1] / "CHANGELOG.md"
    project = tomllib.loads(project_path.read_text(encoding="utf-8"))
    changelog = changelog_path.read_text(encoding="utf-8")

    version = project["project"]["version"]
    sections = [line for line in changelog.splitlines() if line.startswith("## ")]
    assert "## Unreleased" not in sections
    versioned_sections = [section for section in sections if section.startswith(f"## {version} — ")]
    assert len(versioned_sections) == 1
    release_heading = versioned_sections[0]
    assert changelog.index(release_heading) < changelog.index("## 0.1.0a4 — ")
    release_section = changelog.split(release_heading, 1)[1].split("\n## ", 1)[0]
    assert "`hookstorm quickstart`" in release_section
    assert "bilingual onboarding updates" in release_section
    assert "wheel/source-distribution smoke tests" in release_section
    assert "Require a fresh successful YAML preview" in release_section
    assert "Add live local run progress" in release_section

    a3_section = changelog.split("## 0.1.0a3 — ", 1)[1].split("\n## ", 1)[0]
    assert "receiver readiness check" in a3_section
    assert "three-step Quickstart panel" in a3_section

def test_dependency_floors_include_patched_build_and_yaml_versions() -> None:
    import tomllib

    project_path = Path(__file__).resolve().parents[1] / "pyproject.toml"
    project = tomllib.loads(project_path.read_text(encoding="utf-8"))

    assert "setuptools>=84.1.0" in project["build-system"]["requires"]
    assert "PyYAML>=6.0.4,<7" in project["project"]["dependencies"]
