from __future__ import annotations

import pytest

from hookstorm.mcp_search import find_deliveries


def _dependencies(runs):
    def list_runs_fn(_db, *, limit, scenario):
        selected = [run for run in runs if scenario is None or run["scenario"] == scenario]
        return [{"run_id": run["run_id"]} for run in selected[:limit]]

    def get_run_fn(run_id, _db):
        return next(run for run in runs if run["run_id"] == run_id)

    return {
        "list_runs_fn": list_runs_fn,
        "get_run_fn": get_run_fn,
        "diagnose_delivery_fn": lambda delivery: {"event_id": delivery["event_id"]},
        "attempt_summary_fn": lambda attempt: {"attempt": attempt["attempt"]},
    }


def _run(run_id, deliveries, *, scenario="Example"):
    return {
        "run_id": run_id,
        "scenario": scenario,
        "started_at": "2026-12-01T10:00:00Z",
        "target": "http://127.0.0.1:8000/webhook",
        "summary": {"success": False},
        "deliveries": deliveries,
    }


def test_find_deliveries_filters_and_projects_safe_fields():
    runs = [
        _run(
            "run-1",
            [
                {
                    "event_type": "invoice.created",
                    "event_id": "evt-1",
                    "passed": False,
                    "attempts": [{"attempt": 1, "private": "must-not-leak"}],
                    "payload": {"secret": "must-not-leak"},
                },
                {
                    "event_type": "invoice.paid",
                    "event_id": "evt-2",
                    "passed": True,
                    "attempts": [],
                },
            ],
        )
    ]

    result = find_deliveries(
        event_id=" evt-1 ",
        status="failed",
        **_dependencies(runs),
    )

    assert result["count"] == 1
    assert result["has_more"] is False
    assert result["searched_runs"] == 1
    assert result["filters"]["event_id"] == "evt-1"
    assert result["deliveries"][0]["delivery"]["diagnosis"] == {"event_id": "evt-1"}
    # The result may mention payloads in its safety explanation, but must never
    # include private payload contents or unapproved attempt metadata.
    assert "secret" not in str(result)
    assert "must-not-leak" not in str(result)


def test_find_deliveries_sets_has_more_only_after_an_extra_match():
    runs = [
        _run("run-1", [{"event_type": "ping", "event_id": "evt-1", "passed": False}]),
        _run("run-2", [{"event_type": "ping", "event_id": "evt-2", "passed": False}]),
    ]

    result = find_deliveries(limit=1, **_dependencies(runs))

    assert result["count"] == 1
    assert result["has_more"] is True
    assert result["searched_runs"] == 2


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"status": "unknown"}, "status must be one of"),
        ({"event_id": " "}, "event_id must be a non-empty string"),
        ({"event_type": "x" * 257}, "event_type must be a non-empty string"),
        ({"limit": True}, "limit must be an integer"),
        ({"limit": 101}, "limit must be an integer"),
        ({"lookback_runs": 0}, "lookback_runs must be an integer"),
        ({"lookback_runs": 501}, "lookback_runs must be an integer"),
    ],
)
def test_find_deliveries_rejects_invalid_filters_and_bounds(kwargs, message):
    with pytest.raises(ValueError, match=message):
        find_deliveries(**kwargs, **_dependencies([]))
