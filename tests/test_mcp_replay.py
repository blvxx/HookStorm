"""Focused tests for replay preparation policy."""

from __future__ import annotations

import pytest

from hookstorm.config import scenario_fingerprint
from hookstorm.mcp_replay import _prepare_replay, _prepare_replay_batch

TARGET = "http://127.0.0.1:8000/webhook"


def _scenario() -> dict:
    return {
        "name": "Replay test",
        "events": [
            {"id": "ping", "event_id": "evt-1", "payload": {"ok": True}},
            {"id": "pong", "event_id": "evt-2", "payload": {"ok": True}},
        ],
    }


def _run(scenario: dict | None = None) -> dict:
    current = scenario or _scenario()
    return {
        "run_id": "run-1",
        "scenario": current["name"],
        "scenario_fingerprint": scenario_fingerprint(current),
        "target": TARGET,
        "deliveries": [
            {"event_id": "evt-1", "event_type": "ping", "passed": False},
            {"event_id": "evt-2", "event_type": "pong", "passed": False},
        ],
    }


def test_prepare_single_replay_returns_matching_event_and_safe_summary() -> None:
    scenario = _scenario()
    event, summary = _prepare_replay(
        run=_run(scenario), scenario=scenario, event_id="evt-1", target=TARGET,
        allow_scenario_change=False, allow_target_change=False,
    )
    assert event == scenario["events"][0]
    assert summary == {
        "failed_deliveries_found": 1,
        "scenario_changed": False,
        "target_changed": False,
        "warnings": [],
    }


def test_prepare_single_replay_requires_failed_delivery() -> None:
    scenario = _scenario()
    run = _run(scenario)
    run["deliveries"][0]["passed"] = True
    with pytest.raises(ValueError, match="no failed delivery"):
        _prepare_replay(
            run=run, scenario=scenario, event_id="evt-1", target=TARGET,
            allow_scenario_change=False, allow_target_change=False,
        )


def test_prepare_single_replay_requires_unique_scenario_event() -> None:
    scenario = _scenario()
    scenario["events"].append(dict(scenario["events"][0]))
    with pytest.raises(ValueError, match="exactly one event"):
        _prepare_replay(
            run=_run(), scenario=scenario, event_id="evt-1", target=TARGET,
            allow_scenario_change=True, allow_target_change=False,
        )


def test_prepare_single_replay_requires_explicit_target_change() -> None:
    scenario = _scenario()
    with pytest.raises(ValueError, match="Target mismatch"):
        _prepare_replay(
            run=_run(scenario), scenario=scenario, event_id="evt-1",
            target="http://127.0.0.1:8001/webhook",
            allow_scenario_change=False, allow_target_change=False,
        )
    _, summary = _prepare_replay(
        run=_run(scenario), scenario=scenario, event_id="evt-1",
        target="http://127.0.0.1:8001/webhook",
        allow_scenario_change=False, allow_target_change=True,
    )
    assert summary["target_changed"] is True
    assert len(summary["warnings"]) == 1


def test_prepare_batch_rejects_empty_duplicate_and_oversized_ids() -> None:
    scenario = _scenario()
    cases = [
        ([], "non-empty"),
        (["evt-1", "evt-1"], "duplicates"),
        ([f"evt-{i}" for i in range(51)], "at most 50"),
    ]
    for event_ids, message in cases:
        with pytest.raises(ValueError, match=message):
            _prepare_replay_batch(
                run=_run(scenario), scenario=scenario, event_ids=event_ids,
                target=TARGET, allow_scenario_change=False, allow_target_change=False,
            )


def test_prepare_batch_rejects_duplicate_scenario_ids_and_missing_failures() -> None:
    scenario = _scenario()
    scenario["events"].append(dict(scenario["events"][0]))
    with pytest.raises(ValueError, match="duplicate event IDs"):
        _prepare_replay_batch(
            run=_run(), scenario=scenario, event_ids=["evt-1"], target=TARGET,
            allow_scenario_change=True, allow_target_change=False,
        )

    scenario = _scenario()
    run = _run(scenario)
    run["deliveries"] = run["deliveries"][:1]
    with pytest.raises(ValueError, match="no failed delivery"):
        _prepare_replay_batch(
            run=run, scenario=scenario, event_ids=["evt-1", "evt-2"], target=TARGET,
            allow_scenario_change=False, allow_target_change=False,
        )


def test_prepare_batch_returns_only_selected_failed_events_and_change_flags() -> None:
    scenario = _scenario()
    run = _run(scenario)
    selected, summary = _prepare_replay_batch(
        run=run, scenario=scenario, event_ids=["evt-2"], target=TARGET,
        allow_scenario_change=False, allow_target_change=False,
    )
    assert selected == [scenario["events"][1]]
    assert summary["failed_deliveries_found"] == 1
    assert summary["selected_event_count"] == 1
    assert summary["scenario_changed"] is False
    assert summary["target_changed"] is False


def test_prepare_batch_requires_explicit_scenario_and_target_changes() -> None:
    scenario = _scenario()
    run = _run(scenario)
    changed = dict(scenario)
    changed["name"] = "Changed scenario"
    with pytest.raises(ValueError, match="Scenario mismatch"):
        _prepare_replay_batch(
            run=run, scenario=changed, event_ids=["evt-1"], target=TARGET,
            allow_scenario_change=False, allow_target_change=False,
        )
    _, summary = _prepare_replay_batch(
        run=run, scenario=changed, event_ids=["evt-1"],
        target="http://127.0.0.1:8001/webhook",
        allow_scenario_change=True, allow_target_change=True,
    )
    assert summary["scenario_changed"] is True
    assert summary["target_changed"] is True
    assert len(summary["warnings"]) == 2


def test_probe_summary_uses_safe_field_allowlist() -> None:
    from hookstorm.mcp_replay import _probe_summary

    summary = _probe_summary(
        {
            "performed": True,
            "method": "GET",
            "target": "http://127.0.0.1:8000/state",
            "status_code": 200,
            "latency_ms": 12.5,
            "expected_json": {"processed": False},
            "passed": True,
            "event_id": "evt-1",
            "request_headers": {"Authorization": "Bearer secret"},
            "response_body": {"customer": "private"},
            "raw_error": "private diagnostic",
        }
    )

    assert summary == {
        "performed": True,
        "method": "GET",
        "target": "http://127.0.0.1:8000/state",
        "status_code": 200,
        "latency_ms": 12.5,
        "expected_json": {"processed": False},
        "passed": True,
        "event_id": "evt-1",
    }
    assert "request_headers" not in summary
    assert "response_body" not in summary
    assert "raw_error" not in summary
