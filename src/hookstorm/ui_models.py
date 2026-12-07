"""Privacy-safe presentation models for the local HookStorm UI."""

from __future__ import annotations

from typing import Any

from hookstorm.mcp_correlation_graph import build_correlation_graph


def _investigation_view(result: dict[str, Any]) -> dict[str, Any]:
    """Return only the bounded, privacy-safe investigation presentation model."""
    provider = result.get("provider_evidence")
    provider_view = None
    if isinstance(provider, dict):
        provider_view = {
            key: provider.get(key)
            for key in (
                "provider",
                "source",
                "status",
                "complete",
                "count",
                "searched_count",
                "delivery_attempt_history_available",
                "identity_match",
                "limitations",
                "error",
                "query",
                "correlation",
            )
            if key in provider
        }

    receiver = result.get("receiver_evidence")
    receiver_view = None
    if isinstance(receiver, dict):
        integrity = receiver.get("evidence_integrity")
        receiver_view = {
            "root_cause": receiver.get("root_cause"),
            "evidence_integrity": integrity if isinstance(integrity, dict) else {},
            "source_reports": receiver.get("source_reports", []),
            "source_evidence": receiver.get("source_evidence", []),
            "matching_record_count": receiver.get("matching_record_count", 0),
        }

    history = result.get("local_history")
    history_view = None
    if isinstance(history, dict):
        safe_runs = []
        for item in history.get("runs", []):
            if not isinstance(item, dict):
                continue
            correlation = item.get("local_correlation")
            safe_correlation = None
            if isinstance(correlation, dict):
                local_event = correlation.get("local_event")
                safe_correlation = {
                    "status": correlation.get("status"),
                    "scenario_matches_recorded_fingerprint": correlation.get(
                        "scenario_matches_recorded_fingerprint"
                    ),
                    "scenario_event_found": correlation.get("scenario_event_found"),
                    "local_delivery_found": correlation.get("local_delivery_found"),
                    "local_event": (
                        {
                            "event_type": local_event.get("event_type"),
                            "passed": local_event.get("passed"),
                            "attempt_count": local_event.get("attempt_count"),
                        }
                        if isinstance(local_event, dict)
                        else None
                    ),
                }
            safe_runs.append(
                {
                    "run_id": item.get("run_id"),
                    "kind": item.get("kind"),
                    "scenario": item.get("scenario"),
                    "started_at": item.get("started_at"),
                    "local_correlation": safe_correlation,
                }
            )
        history_view = {
            "lookback_runs": history.get("lookback_runs"),
            "searched_runs": history.get("searched_runs"),
            "matching_runs": history.get("matching_runs"),
            "lookback_may_be_incomplete": history.get("lookback_may_be_incomplete"),
            "runs": safe_runs[:100],
        }

    timeline_keys = (
        "timestamp",
        "timestamp_basis",
        "kind",
        "source",
        "provider",
        "run_id",
        "correlation_run_id",
        "event_id",
        "event_type",
        "duplicate_index",
        "passed",
        "attempt_count",
        "provider_delivery_id",
        "provider_record_id",
        "request_id",
        "trace_id",
        "span_id",
        "component",
        "severity",
        "outcome",
        "error_code",
        "status",
        "status_code",
        "duration_ms",
        "attempt",
        "redelivery",
        "pending_webhooks",
        "livemode",
        "within_receiver_query_window",
        "correlation_status",
        "diagnosis",
    )
    timeline = [
        {key: item[key] for key in timeline_keys if key in item}
        for item in result.get("timeline", [])
        if isinstance(item, dict)
    ]

    identity_filters = result.get("identity_filters")
    safe_identity_filters = {
        key: value
        for key, value in (
            identity_filters.items() if isinstance(identity_filters, dict) else []
        )
        if key in {"provider_delivery_id", "request_id"}
        and isinstance(value, str)
        and 0 < len(value) <= 256
    }
    correlation_graph = build_correlation_graph(
        event_id=result.get("event_id", ""),
        timeline=timeline,
        identity_filters=safe_identity_filters,
        receiver_source_reports=(
            receiver_view.get("source_reports", [])
            if isinstance(receiver_view, dict)
            else []
        ),
        provider_evidence=provider_view,
        local_history=history_view,
        timeline_truncated=result.get("timeline_truncated") is True,
    )

    return {
        "event_id": result.get("event_id"),
        "identity_filters": safe_identity_filters,
        "correlation_graph": correlation_graph,
        "investigation_report": result.get("investigation_report"),
        "receiver_evidence": receiver_view,
        "provider_evidence": provider_view,
        "local_history": history_view,
        "source_selection": result.get("source_selection"),
        "provider_selection": result.get("provider_selection"),
        "evidence_consistency": result.get("evidence_consistency"),
        "root_cause_explanation": result.get("root_cause_explanation"),
        "replay_recommendation": result.get("replay_recommendation"),
        "proof_boundaries": result.get("proof_boundaries"),
        "timeline": timeline[:400],
        "timeline_truncated": result.get("timeline_truncated") is True,
        "read_only": result.get("read_only") is True,
    }
