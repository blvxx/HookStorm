from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

_MODULE_PATH = Path(__file__).resolve().parents[1] / "dev_check.py"
_SPEC = importlib.util.spec_from_file_location("hookstorm_dev_check", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
dev_check = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(dev_check)


def test_run_pipeline_executes_all_stages_in_order(monkeypatch, tmp_path: Path) -> None:
    calls: list[list[str]] = []

    def fake_run(command, *, cwd, check):
        calls.append(command)
        if "-m" in command and "build" in command:
            dist = Path(cwd) / "dist"
            dist.mkdir(exist_ok=True)
            (dist / "hookstorm-0.1.0-py3-none-any.whl").write_bytes(b"wheel")
            (dist / "hookstorm-0.1.0.tar.gz").write_bytes(b"sdist")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(dev_check, "ROOT", tmp_path)
    assert dev_check.run_pipeline(runner=fake_run) == 0
    assert ["-m", "ruff", "check", "."] == calls[0][1:5]
    assert ["-m", "pytest"] == calls[1][1:3]
    assert any("twine" in command for command in calls)
    assert calls[-1][-2:] == ["scripts/smoke_wheel.py", "--all"]


def test_run_pipeline_stops_after_first_failed_stage(monkeypatch, tmp_path: Path) -> None:
    calls: list[list[str]] = []

    def fake_run(command, *, cwd, check):
        calls.append(command)
        return SimpleNamespace(returncode=2)

    monkeypatch.setattr(dev_check, "ROOT", tmp_path)
    assert dev_check.run_pipeline(runner=fake_run) == 1
    assert len(calls) == 1


def test_run_pipeline_removes_only_stale_hookstorm_artifacts(monkeypatch, tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    stale_wheel = dist / "hookstorm-old.whl"
    stale_sdist = dist / "hookstorm-old.tar.gz"
    unrelated = dist / "another-project.whl"
    for artifact in (stale_wheel, stale_sdist, unrelated):
        artifact.write_bytes(b"old")

    def fake_run(command, *, cwd, check):
        if "-m" in command and "build" in command:
            output = Path(cwd) / "dist"
            (output / "hookstorm-0.1.0-py3-none-any.whl").write_bytes(b"wheel")
            (output / "hookstorm-0.1.0.tar.gz").write_bytes(b"sdist")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(dev_check, "ROOT", tmp_path)
    assert dev_check.run_pipeline(runner=fake_run) == 0
    assert not stale_wheel.exists()
    assert not stale_sdist.exists()
    assert unrelated.read_bytes() == b"old"
