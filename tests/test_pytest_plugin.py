from __future__ import annotations

import pytest

from hookstorm import pytest_plugin
from hookstorm.config import validate_scenario


def sample_scenario() -> dict:
    return {
        "version": 1,
        "name": "pytest fixture test",
        "events": [{"id": "test.ping", "event_id": "evt_pytest_1", "payload": {"ok": True}}],
    }


def test_fixture_skips_without_target(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HOOKSTORM_TARGET", raising=False)
    monkeypatch.delenv("HOOKSTORM_TARGET_URL", raising=False)
    with pytest.raises(pytest.skip.Exception):
        pytest_plugin.HookStormPytest().run(sample_scenario())


def test_fixture_runs_mapping_with_safe_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOOKSTORM_TARGET", "http://127.0.0.1:8000/webhook")
    monkeypatch.delenv("HOOKSTORM_ALLOW_REMOTE", raising=False)
    monkeypatch.delenv("HOOKSTORM_ALLOW_INSECURE_HTTP", raising=False)
    monkeypatch.setenv("HOOKSTORM_SECRET", "test-secret")
    captured: dict = {}

    async def fake_run(scenario, target, **kwargs):
        captured.update(scenario=scenario, target=target, kwargs=kwargs)
        return {"summary": {"success": True}}

    monkeypatch.setattr(pytest_plugin, "run_scenario", fake_run)
    result = pytest_plugin.HookStormPytest().run(sample_scenario())

    assert result["summary"]["success"] is True
    assert captured["scenario"] == validate_scenario(sample_scenario())
    assert captured["target"] == "http://127.0.0.1:8000/webhook"
    assert captured["kwargs"] == {
        "allow_remote": False,
        "allow_insecure_http": False,
        "secret": "test-secret",
    }


def test_fixture_can_explicitly_allow_remote_target(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOOKSTORM_TARGET_URL", "https://hooks.example.test/webhook")
    captured: dict = {}

    async def fake_run(scenario, target, **kwargs):
        captured.update(target=target, kwargs=kwargs)
        return {"summary": {"success": True}}

    monkeypatch.setattr(pytest_plugin, "run_scenario", fake_run)
    pytest_plugin.HookStormPytest().run(
        sample_scenario(), allow_remote=True, secret="explicit-secret"
    )

    assert captured["target"] == "https://hooks.example.test/webhook"
    assert captured["kwargs"]["allow_remote"] is True
    assert captured["kwargs"]["secret"] == "explicit-secret"
