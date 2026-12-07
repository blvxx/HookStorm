"""Pure helpers for constructing and ordering investigation timeline entries."""

from __future__ import annotations

from typing import Any

from hookstorm.evidence_sources import (
    ReceiverEvidenceError,
    parse_rfc3339_timestamp_ns,
)


def _within_receiver_window(
    timestamp: Any,
    *,
    start_ns: int,
    end_ns: int,
) -> bool | None:
    """Return whether a provider timestamp falls inside the receiver query window."""
    if not isinstance(timestamp, str):
        return None
    try:
        timestamp_ns = parse_rfc3339_timestamp_ns(
            timestamp,
            "provider timeline timestamp",
        )
    except ReceiverEvidenceError:
        return None
    return start_ns <= timestamp_ns < end_ns


def _receiver_timeline(
    source_records: list[tuple[str, dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Project receiver records onto the explicitly safe timeline field allowlist."""
    return [
        {
            "timestamp": record.get("timestamp"),
            "timestamp_basis": "receiver_log_timestamp",
            "kind": "receiver_log",
            "source": source,
            "provider": record.get("provider"),
            "provider_delivery_id": record.get("provider_delivery_id"),
            "event_id": record.get("event_id"),
            "event_type": record.get("event_type"),
            "request_id": record.get("request_id"),
            "trace_id": record.get("trace_id"),
            "span_id": record.get("span_id"),
            "component": record.get("component"),
            "severity": record.get("severity"),
            "outcome": record.get("outcome"),
            "error_code": record.get("error_code"),
        }
        for source, record in source_records
    ]


def _annotate_timeline_provenance(
    entries: list[dict[str, Any]],
    *,
    source_completeness: dict[str, bool | None],
    event_id: str,
    provider_identity_match: bool | None = None,
    local_history_complete: bool = True,
) -> list[dict[str, Any]]:
    """Attach bounded source, timestamp and identity provenance to timeline entries."""
    annotated: list[dict[str, Any]] = []
    for entry in entries:
        item = dict(entry)
        source = item.get("source")
        if source == "hookstorm_local_history":
            complete: bool | None = local_history_complete
        else:
            complete = source_completeness.get(source) if isinstance(source, str) else None

        observed_event_id = item.get("event_id")
        if observed_event_id == event_id:
            identity_match = "exact"
        elif isinstance(observed_event_id, str) and observed_event_id:
            identity_match = "mismatch"
        elif (
            source in {
                "github_repository_webhook_delivery_api",
                "stripe_events_api",
                "shopify_cli_app_logs",
            }
            and provider_identity_match is False
        ):
            identity_match = "mismatch"
        else:
            identity_match = "unverified"

        raw_timestamp = item.get("timestamp")
        if not isinstance(raw_timestamp, str) or not raw_timestamp:
            timestamp_status = "missing"
        else:
            try:
                parse_rfc3339_timestamp_ns(raw_timestamp, "timeline timestamp")
                timestamp_status = "valid"
            except ReceiverEvidenceError:
                timestamp_status = "invalid"

        item["source_complete"] = complete
        item["identity_match"] = identity_match
        item["timestamp_status"] = timestamp_status
        if not isinstance(item.get("timestamp_basis"), str) or not item["timestamp_basis"]:
            item["timestamp_basis"] = "unknown"
        if complete is False:
            limitations = item.get("limitations")
            safe_limitations = (
                [value for value in limitations[:10] if isinstance(value, str)][:10]
                if isinstance(limitations, list)
                else []
            )
            note = "The source query was incomplete, truncated, or bounded."
            if note not in safe_limitations:
                safe_limitations.append(note)
            item["limitations"] = safe_limitations
        annotated.append(item)
    return annotated


def _timeline_sort_key(item: dict[str, Any]) -> tuple[int, str, str]:
    """Sort valid timestamps first, with deterministic tie-breakers for all entries."""
    raw_timestamp = item.get("timestamp")
    try:
        timestamp_ns = (
            parse_rfc3339_timestamp_ns(raw_timestamp, "timeline timestamp")
            if isinstance(raw_timestamp, str)
            else 2**63
        )
    except ReceiverEvidenceError:
        timestamp_ns = 2**63
    return timestamp_ns, item["kind"], item.get("run_id", "")
