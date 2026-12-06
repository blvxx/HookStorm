"""Validation helpers for safe single and batch MCP replay preparation."""

from __future__ import annotations

from typing import Any

from hookstorm.config import scenario_fingerprint
from hookstorm.mcp_correlations import _target_matches_history


def _prepare_replay_batch(
    *,
    run: dict[str, Any],
    scenario: dict[str, Any],
    event_ids: list[str],
    target: str,
    allow_scenario_change: bool,
    allow_target_change: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Validate a bounded batch of failed event IDs against one stored run."""
    if not isinstance(event_ids, list) or not event_ids:
        raise ValueError("event_ids must be a non-empty list")
    if len(event_ids) > 50:
        raise ValueError("A replay batch may contain at most 50 event IDs")
    if any(not isinstance(item, str) or not item.strip() for item in event_ids):
        raise ValueError("Every event_id must be a non-empty string")
    if len(set(event_ids)) != len(event_ids):
        raise ValueError("event_ids must not contain duplicates")

    failed_by_id: dict[str, list[dict[str, Any]]] = {}
    for delivery in run.get("deliveries", []):
        if not delivery.get("passed"):
            failed_by_id.setdefault(delivery.get("event_id", ""), []).append(delivery)

    scenario_events: dict[str, dict[str, Any]] = {}
    for event in scenario["events"]:
        event_id = event["event_id"]
        if event_id in scenario_events:
            raise ValueError("The scenario contains duplicate event IDs")
        scenario_events[event_id] = event

    for event_id in event_ids:
        if not failed_by_id.get(event_id):
            raise ValueError(
                f"Run '{run['run_id']}' has no failed delivery for event_id '{event_id}'"
            )
        event = scenario_events.get(event_id)
        if event is None:
            raise ValueError(
                f"Scenario does not contain an event with event_id '{event_id}'"
            )
        if any(item.get("event_type") != event["id"] for item in failed_by_id[event_id]):
            raise ValueError(
                f"Event type for '{event_id}' differs from the failed run; replay is blocked"
            )

    selected_ids = set(event_ids)
    selected = [
        event
        for event in scenario["events"]
        if event["event_id"] in selected_ids
    ]
    scenario_changed = (
        run.get("scenario") != scenario["name"]
        or not isinstance(run.get("scenario_fingerprint"), str)
        or run["scenario_fingerprint"] != scenario_fingerprint(scenario)
    )
    target_changed = not _target_matches_history(target, run.get("target", ""))
    warnings = []
    if scenario_changed:
        warnings.append(
            "The current YAML scenario differs from the configuration recorded for the failed run."
        )
    if target_changed:
        warnings.append(
            "The supplied target differs from the exact target recorded in the failed run."
        )
    if scenario_changed and not allow_scenario_change:
        raise ValueError(
            "Scenario mismatch: review the current YAML, then set "
            "allow_scenario_change=true only when the changed scenario is intentional."
        )
    if target_changed and not allow_target_change:
        raise ValueError(
            "Target mismatch: use the exact historical target or explicitly set "
            "allow_target_change=true after checking the destination."
        )
    return selected, {
        "scenario_changed": scenario_changed,
        "target_changed": target_changed,
        "failed_deliveries_found": sum(len(failed_by_id[item]) for item in event_ids),
        "selected_event_count": len(selected),
        "warnings": warnings,
    }


def _prepare_replay(
    *,
    run: dict[str, Any],
    scenario: dict[str, Any],
    event_id: str,
    target: str,
    allow_scenario_change: bool,
    allow_target_change: bool,
) -> tuple[dict[str, Any], dict[str, Any]]:
    failed = [
        item
        for item in run.get("deliveries", [])
        if item.get("event_id") == event_id and not item.get("passed")
    ]
    if not failed:
        raise ValueError(
            f"Run '{run['run_id']}' has no failed delivery for event_id '{event_id}'"
        )

    candidates = [
        event
        for event in scenario["events"]
        if event["event_id"] == event_id
    ]
    if len(candidates) != 1:
        raise ValueError(
            "The scenario must contain exactly one event with the requested event_id"
        )
    event = candidates[0]

    if any(item.get("event_type") != event["id"] for item in failed):
        scenario_changed = True
    else:
        stored_fingerprint = run.get("scenario_fingerprint")
        scenario_changed = (
            not isinstance(stored_fingerprint, str)
            or stored_fingerprint != scenario_fingerprint(scenario)
        )

    if run.get("scenario") != scenario["name"]:
        scenario_changed = True

    target_changed = not _target_matches_history(target, run.get("target", ""))
    warnings = []
    if scenario_changed:
        warnings.append(
            "The current YAML scenario does not match the configuration recorded "
            "for the failed run."
        )
    if target_changed:
        warnings.append(
            "The supplied target differs from the target recorded in the failed run."
        )

    if scenario_changed and not allow_scenario_change:
        raise ValueError(
            "Scenario mismatch: inspect the current YAML before replay, then set "
            "allow_scenario_change=true only when the changed payload/configuration is intended."
        )
    if target_changed and not allow_target_change:
        raise ValueError(
            "Target mismatch: pass the exact historical target or set "
            "allow_target_change=true after checking the destination."
        )

    return event, {
        "failed_deliveries_found": len(failed),
        "scenario_changed": scenario_changed,
        "target_changed": target_changed,
        "warnings": warnings,
    }


_PROBE_SUMMARY_FIELDS = (
    "performed",
    "method",
    "target",
    "status_code",
    "latency_ms",
    "expected_status",
    "expected_json",
    "passed",
    "error",
    "state",
    "event_id",
    "event_type",
    "correlation_run_id",
)


def _probe_summary(value: dict[str, Any]) -> dict[str, Any]:
    """Project a business-state probe onto the fields safe to persist and report."""
    return {key: value[key] for key in _PROBE_SUMMARY_FIELDS if key in value}
