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
