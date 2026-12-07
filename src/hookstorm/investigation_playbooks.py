"""Operator-selected, evidence-first investigation playbooks."""

from __future__ import annotations

from typing import Any

_TEMPLATES: dict[str, dict[str, Any]] = {
    "invalid_signature": {
        "title": "Invalid signature",
        "summary": (
            "Investigate signature verification without exposing signing material "
            "or raw payloads."
        ),
        "questions": [
            "Did the receiver identify the expected signature scheme and header?",
            (
                "Was the exact received body used for verification before any "
                "parsing or transformation?"
            ),
            "Were timestamp tolerance, key rotation and environment selection checked?",
            (
                "Does receiver-side structured evidence identify the failure "
                "at the authentication stage?"
            ),
        ],
        "evidence_to_collect": [
            "Allowlisted receiver error code and authentication stage",
            (
                "Signature scheme and header-presence metadata only; never the "
                "signature or secret value"
            ),
            "Timestamp/clock-skew result and key-version identifier where safely available",
            "Provider delivery identity and receiver request/trace identity",
        ],
        "safe_next_steps": [
            (
                "Compare receiver configuration and provider signing scheme "
                "using secret-free metadata."
            ),
            "Verify raw-body handling and timestamp tolerance in an isolated local reproduction.",
            (
                "Rotate or replace credentials only through the owning secret "
                "manager and an approved change process."
            ),
        ],
    },
    "duplicate_payment_order": {
        "title": "Duplicate payment or order",
        "summary": (
            "Determine whether repeated deliveries produced repeated business "
            "effects; delivery count alone is not proof of duplicate processing."
        ),
        "questions": [
            "Do multiple provider attempts share the same stable event or delivery identity?",
            "Does receiver evidence show repeated handler execution or only repeated ingress?",
            "What business-state record proves whether one or multiple effects were committed?",
            "Was idempotency checked at the business transaction boundary?",
        ],
        "evidence_to_collect": [
            "Provider attempt identifiers and timestamps",
            "Receiver ingress, handler and transaction outcome records",
            "Secret-free idempotency-key fingerprint or stable business reference",
            "Read-only before/after business-state assertion with explicit completeness",
        ],
        "safe_next_steps": [
            (
                "Compare delivery attempts with receiver transaction records "
                "before asserting duplicate effects."
            ),
            (
                "Run an isolated local duplicate-delivery scenario with a "
                "deterministic idempotency assertion."
            ),
            (
                "Do not replay a real payment/order event without an "
                "independently approved, guarded procedure."
            ),
        ],
    },
    "missed_acknowledgement": {
        "title": "Missed acknowledgement",
        "summary": (
            "Trace whether an acknowledgement was generated, transmitted, "
            "received and interpreted across the provider/receiver boundary."
        ),
        "questions": [
            "Is there provider-side evidence of an attempt and its observed response status?",
            "Does receiver ingress evidence contain the same delivery identity?",
            "Was an acknowledgement produced by the handler and did the server finish writing it?",
            "Are proxy, gateway or network observations available for the same request/trace?",
        ],
        "evidence_to_collect": [
            "Provider delivery attempt and response status metadata",
            "Receiver ingress and handler completion records",
            "Request/trace identifiers and gateway access-log status",
            "Source query windows and completeness for every queried system",
        ],
        "safe_next_steps": [
            (
                "Compare provider and receiver timestamps while retaining "
                "their clock and timestamp basis."
            ),
            (
                "Inspect gateway/server completion metadata before attributing "
                "the missing acknowledgement."
            ),
            (
                "Treat absent receiver logs as an evidence gap unless source "
                "coverage is proven complete."
            ),
        ],
    },
    "ordering": {
        "title": "Event ordering",
        "summary": (
            "Compare observed event order across provider, receiver and local "
            "traces without assuming timestamps alone establish causal order."
        ),
        "questions": [
            "Is there a provider sequence/version or explicit predecessor relation?",
            "Are timestamps generated by comparable clocks and systems?",
            "Did queue, worker or retry processing reorder events after ingress?",
            "Does the business state enforce monotonic version or sequence checks?",
        ],
        "evidence_to_collect": [
            "Provider event sequence/version and creation timestamps",
            "Receiver ingress, enqueue, dequeue and handler timestamps",
            "Trace/span links and worker/partition identifiers",
            "Business-state version or sequence assertion",
        ],
        "safe_next_steps": [
            "Build a per-event timeline and annotate each timestamp's source and basis.",
            (
                "Compare explicit sequence/version values before concluding "
                "that delivery order was violated."
            ),
            (
                "Reproduce out-of-order delivery locally with a deterministic "
                "scenario and state assertion."
            ),
        ],
    },
    "timeout": {
        "title": "Timeout",
        "summary": (
            "Locate the timed-out stage and distinguish provider wait limits "
            "from receiver, network and downstream timeouts."
        ),
        "questions": [
            (
                "Which stage timed out: connect, TLS, request read, handler, "
                "downstream call or response write?"
            ),
            "Do provider and receiver timeout windows overlap?",
            "Are retry attempts and backoff delays visible with a common event identity?",
            "Did the receiver continue processing after the caller timed out?",
        ],
        "evidence_to_collect": [
            "Structured timeout category and stage",
            "Provider attempt timestamps, response status and configured timeout metadata",
            "Receiver request/handler duration and downstream span duration",
            "Retry attempt number, delay source and final deadline metadata",
        ],
        "safe_next_steps": [
            "Compare stage durations against the configured deadlines for each system.",
            "Inspect downstream spans and server-side completion after client timeout.",
            (
                "Reproduce slow and delayed responses locally with bounded "
                "timeouts and fixed test inputs."
            ),
        ],
    },
    "downstream_failure": {
        "title": "Downstream failure",
        "summary": (
            "Follow the receiver trace into dependencies; a provider delivery "
            "failure does not by itself identify a downstream root cause."
        ),
        "questions": [
            "Does a receiver trace identify the downstream dependency and failing span?",
            (
                "Is the dependency error confirmed by its own source, or "
                "only inferred from the caller?"
            ),
            "Did the receiver acknowledge the webhook before or after the downstream operation?",
            "Were retries, circuit breakers or fallback paths activated?",
        ],
        "evidence_to_collect": [
            "Receiver error code and stage",
            "Trace/span identifiers and downstream dependency name",
            "Dependency-side status/latency metadata with source completeness",
            "Queue, retry, circuit-breaker and handler completion observations",
        ],
        "safe_next_steps": [
            (
                "Follow the trace/span chain and query the dependency's own "
                "logs for the same time window."
            ),
            "Keep provider delivery outcome and downstream dependency outcome as separate facts.",
            "Use a local stub or isolated dependency environment to reproduce the failure path.",
        ],
    },
}


def available_investigation_templates() -> list[dict[str, str]]:
    """Return stable identifiers and labels for the operator-facing template selector."""
    return [
        {"id": template_id, "title": str(template["title"])}
        for template_id, template in _TEMPLATES.items()
    ]


def build_investigation_playbook(template_id: str | None) -> dict[str, Any] | None:
    """Return a static checklist selected by the operator, never an inferred diagnosis."""
    if template_id is None or template_id == "":
        return None
    if not isinstance(template_id, str) or template_id not in _TEMPLATES:
        allowed = ", ".join(_TEMPLATES)
        raise ValueError(f"investigation_template must be one of: {allowed}")
    template = _TEMPLATES[template_id]
    return {
        "id": template_id,
        "title": template["title"],
        "summary": template["summary"],
        "questions": list(template["questions"]),
        "evidence_to_collect": list(template["evidence_to_collect"]),
        "safe_next_steps": list(template["safe_next_steps"]),
        "selection": "operator_selected",
        "diagnosis": "not_inferred",
        "read_only": True,
    }
