"""Read-only inspection of versioned, structured receiver evidence logs."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

_MAX_EVIDENCE_FILE_BYTES = 4 * 1024 * 1024
_MAX_EVIDENCE_LINE_BYTES = 16 * 1024
_MAX_EVIDENCE_LINES = 10_000
_MAX_RETURNED_MATCHES = 100

_ALLOWED_PROVIDERS = {"github", "stripe", "shopify", "generic"}
_ALLOWED_SEVERITIES = {"debug", "info", "warning", "error", "critical"}
_ALLOWED_OUTCOMES = {"accepted", "processed", "duplicate", "failed", "rejected"}

# These are explicit receiver-reported error codes, not model-generated diagnoses.
_CAUSES: dict[str, tuple[str, str]] = {
    "signature_invalid": (
        "authentication",
        "The receiver's structured log records a failed webhook signature check.",
    ),
    "signature_missing": (
        "authentication",
        "The receiver's structured log records a missing webhook signature.",
    ),
    "timestamp_expired": (
        "authentication",
        "The receiver's structured log records a webhook timestamp outside its accepted tolerance.",
    ),
    "payload_validation_failed": (
        "validation",
        "The receiver's structured log records payload validation failure.",
    ),
    "unsupported_event_type": (
        "routing",
        "The receiver's structured log records an unsupported event type.",
    ),
    "route_not_found": (
        "routing",
        "The receiver's structured log records that no handler route matched the request.",
    ),
    "database_unavailable": (
        "database",
        "The receiver's structured log records an unavailable database dependency.",
    ),
    "database_constraint_violation": (
        "database",
        "The receiver's structured log records a database constraint violation.",
    ),
    "queue_unavailable": (
        "queue",
        "The receiver's structured log records an unavailable queue dependency.",
    ),
    "downstream_timeout": (
        "downstream",
        "The receiver's structured log records a downstream dependency timeout.",
    ),
    "downstream_rejected": (
        "downstream",
        "The receiver's structured log records a downstream dependency rejection.",
    ),
    "idempotency_conflict": (
        "idempotency",
        "The receiver's structured log records an idempotency-key conflict.",
    ),
    "rate_limited": (
        "throttling",
        "The receiver's structured log records application-level rate limiting.",
    ),
    "internal_error": (
        "processing",
        "The receiver's structured log records an internal processing error.",
    ),
}


class ReceiverEvidenceError(ValueError):
    """Raised when a receiver evidence source cannot be inspected safely."""


def _safe_text(value: Any, maximum: int = 256) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or len(value) > maximum or any(ord(char) < 32 for char in value):
        return None
    return value


def _required_text(value: Any, name: str, maximum: int = 256) -> str:
    text = _safe_text(value, maximum)
    if text is None:
        raise ReceiverEvidenceError(f"{name} must be a non-empty string of at most {maximum} characters")
    return text


def _timestamp(value: Any) -> str | None:
    text = _safe_text(value, 64)
    if text is None:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return text


def _resolve_evidence_path(value: str, root: str | Path) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ReceiverEvidenceError("evidence_path must be a non-empty path")
    root_path = Path(root).expanduser().resolve()
    if not root_path.exists() or not root_path.is_dir():
        raise ReceiverEvidenceError("Receiver evidence root is not an existing directory")
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = root_path / candidate
    try:
        resolved = candidate.resolve(strict=True)
    except (FileNotFoundError, OSError) as exc:
        raise ReceiverEvidenceError("Receiver evidence file could not be resolved") from exc
    if not resolved.is_relative_to(root_path):
        raise ReceiverEvidenceError("Evidence path must stay inside HOOKSTORM_MCP_EVIDENCE_ROOT")
    if not resolved.is_file() or resolved.suffix.lower() not in {".jsonl", ".ndjson"}:
        raise ReceiverEvidenceError("Evidence path must reference a JSONL or NDJSON file")
    try:
        size = resolved.stat().st_size
    except OSError as exc:
        raise ReceiverEvidenceError("Receiver evidence file could not be inspected") from exc
    if size > _MAX_EVIDENCE_FILE_BYTES:
        raise ReceiverEvidenceError("Receiver evidence file exceeds the 4 MiB inspection limit")
    return resolved


def _parse_record(value: Any) -> dict[str, Any] | None:
    schema_version = value.get("schema_version") if isinstance(value, dict) else None
    if (
        not isinstance(value, dict)
        or isinstance(schema_version, bool)
        or schema_version != 1
    ):
        return None
    timestamp = _timestamp(value.get("timestamp"))
    event_id = _safe_text(value.get("event_id"), 256)
    severity = _safe_text(value.get("severity"), 16)
    outcome = _safe_text(value.get("outcome"), 16)
    if timestamp is None or event_id is None or severity is None or outcome is None:
        return None
    provider = value.get("provider")
    if provider is not None and (
        not isinstance(provider, str) or provider not in _ALLOWED_PROVIDERS
    ):
        return None
    provider_delivery_id = _safe_text(value.get("provider_delivery_id"), 256)
    event_type = _safe_text(value.get("event_type"), 256)
    request_id = _safe_text(value.get("request_id"), 256)
    trace_id = _safe_text(value.get("trace_id"), 256)
    error_code = _safe_text(value.get("error_code"), 100)
    component = _safe_text(value.get("component"), 100)
    span_id = _safe_text(value.get("span_id"), 16)
    event_name = _safe_text(value.get("event_name"), 256)
    severity_text = _safe_text(value.get("severity_text"), 16)
    severity_number = value.get("severity_number")
    if severity_number is not None and (
        isinstance(severity_number, bool)
        or not isinstance(severity_number, int)
        or not 1 <= severity_number <= 24
    ):
        return None
    if severity_text is not None:
        severity_text = severity_text.upper()
        if severity_text not in {
            "TRACE",
            "DEBUG",
            "INFO",
            "WARN",
            "WARNING",
            "ERROR",
            "FATAL",
            "CRITICAL",
        }:
            return None
    severity = severity.lower()
    outcome = outcome.lower()
    if severity not in _ALLOWED_SEVERITIES or outcome not in _ALLOWED_OUTCOMES:
        return None
    return {
        "timestamp": timestamp,
        "provider": provider,
        "provider_delivery_id": provider_delivery_id,
        "event_id": event_id,
        "event_type": event_type,
        "event_name": event_name,
        "request_id": request_id,
        "trace_id": trace_id,
        "span_id": span_id,
        "component": component,
        "severity": severity,
        "severity_text": severity_text,
        "severity_number": severity_number,
        "outcome": outcome,
        "error_code": error_code,
    }


def _build_evidence_report(
    *,
    records: list[dict[str, Any]],
    event_id: str,
    provider: str | None,
    provider_delivery_id: str | None,
    request_id: str | None,
    source: str,
    matching_record_count: int,
    ignored_records: int,
    truncated: bool,
    complete: bool,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply the same strict proof rules to every normalized evidence source."""
    matches = sorted(records, key=lambda item: item["timestamp"])
    returned = matches[-_MAX_RETURNED_MATCHES:]
    codes = {
        record["error_code"]
        for record in matches
        if record["error_code"] in _CAUSES
        and record["outcome"] in {"failed", "rejected"}
        and record["severity"] in {"error", "critical"}
    }
    all_failures = bool(matches) and all(
        record["outcome"] in {"failed", "rejected"}
        and record["severity"] in {"error", "critical"}
        and record["error_code"] in _CAUSES
        for record in matches
    )
    identity_scope_specific = (
        provider is not None
        or provider_delivery_id is not None
        or request_id is not None
    )
    confirmed = (
        identity_scope_specific
        and all_failures
        and len(codes) == 1
        and complete
        and ignored_records == 0
        and not truncated
    )
    if confirmed:
        code = next(iter(codes))
        stage, explanation = _CAUSES[code]
        status = "confirmed"
        reason = None
    else:
        code = None
        stage = None
        explanation = None
        if ignored_records or truncated or not complete:
            status = "incomplete"
            reason = "Some records were skipped or the source query was incomplete/truncated; a root cause cannot be confirmed safely."
        elif not matches:
            status = "unmatched"
            reason = "No structured receiver log record matched the exact event and supplied filters."
        elif len(codes) > 1:
            status = "conflicting"
            reason = "Matching receiver records report different failure codes."
        elif any(record["outcome"] not in {"failed", "rejected"} for record in matches):
            status = "mixed_outcomes"
            reason = "Matching records include a non-failure outcome, so the event may have been processed on another attempt."
        else:
            status = "unconfirmed"
            reason = (
                "A provider, provider_delivery_id, or request_id filter is required to scope "
                "root-cause confirmation beyond event_id alone."
                if not identity_scope_specific
                else "Matching records do not contain one consistent, allowlisted receiver failure code."
            )

    details = metadata or {}
    result = {
        "provider": provider,
        "source": source,
        "event_id": event_id,
        "provider_delivery_id_filter": provider_delivery_id,
        "request_id_filter": request_id,
        "identity_scope_specific": identity_scope_specific,
        "status": status,
        "matching_record_count": matching_record_count,
        "returned_record_count": len(returned),
        "matches_truncated": truncated or matching_record_count > len(returned),
        "evidence_integrity": {
            "complete": complete and ignored_records == 0 and not truncated,
            "ignored_records": ignored_records,
            "schema": "hookstorm.receiver-evidence.v1",
        },
        "matches": [
            {
                **record,
                "cause": _CAUSES.get(record["error_code"], (None, None))[1],
            }
            for record in returned
        ],
        "root_cause": {
            "confirmed": confirmed,
            "code": code,
            "stage": stage,
            "explanation": explanation,
            "source": "receiver_structured_log" if confirmed else None,
            "scope": "receiver_handler",
            "confirmation_basis": (
                "Exact event identity, matching optional provider delivery/request identifiers, "
                "explicit failed/rejected outcome, error severity, one allowlisted error code, "
                "and a complete, untruncated evidence source."
                if confirmed
                else None
            ),
            "reason_unconfirmed": reason,
        },
        "read_only": True,
        "limitations": [
            "Confirmation means the receiver's own structured log explicitly recorded this failure code for the matched event; HookStorm does not independently prove the log producer is correct.",
            "Raw messages, stack traces, request/response bodies, headers, and arbitrary fields are never returned.",
            "A provider delivery status alone does not establish an internal receiver root cause.",
        ],
    }
    if "evidence_file" in details:
        result["evidence_file"] = details["evidence_file"]
    if "start_ns" in details:
        result["query_window"] = {
            "start_ns": details["start_ns"],
            "end_ns": details["end_ns"],
            "limit": details["limit"],
        }
    return result


def inspect_receiver_evidence(
    evidence_path: str,
    *,
    root: str | Path,
    event_id: str,
    provider: str | None = None,
    provider_delivery_id: str | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    """Read local JSONL receiver evidence through the shared evidence-source contract."""
    from hookstorm.evidence_sources import (
        EvidenceQuery,
        JsonlEvidenceSource,
        validate_evidence_query,
    )

    query = validate_evidence_query(
        EvidenceQuery(
            event_id=event_id,
            provider=provider,
            provider_delivery_id=provider_delivery_id,
            request_id=request_id,
            limit=_MAX_RETURNED_MATCHES,
        )
    )
    batch = JsonlEvidenceSource(evidence_path, root=root).search(query)
    return _build_evidence_report(
        records=list(batch.records),
        event_id=query.event_id,
        provider=query.provider,
        provider_delivery_id=query.provider_delivery_id,
        request_id=query.request_id,
        source=batch.source,
        matching_record_count=int(batch.metadata.get("matching_record_count", len(batch.records))),
        ignored_records=batch.ignored_records,
        truncated=batch.truncated,
        complete=batch.complete,
        metadata=batch.metadata,
    )
