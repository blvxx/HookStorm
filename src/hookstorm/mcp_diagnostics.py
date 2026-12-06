"""Presentation-safe diagnostics and summaries for local MCP investigations."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from hookstorm.config import scenario_fingerprint


def _attempt_summary(attempt: dict[str, Any]) -> dict[str, Any]:
    return {
        key: attempt.get(key)
        for key in (
            "attempt",
            "status_code",
            "latency_ms",
            "elapsed_ms",
            "error",
            "expected_status",
            "expected_json",
            "passed",
            "injected_fault",
            "error_category",
            "retry_delay_ms",
            "retry_delay_source",
        )
        if key in attempt
    }


def _diagnose_delivery(delivery: dict[str, Any]) -> dict[str, Any]:
    attempts = delivery.get("attempts", [])
    latest = attempts[-1] if attempts else {}
    status = latest.get("status_code")
    error = str(latest.get("error") or "")
    message = error.lower()

    if latest.get("injected_fault") == "connect_error":
        category = "injected_fault"
        explanation = (
            "HookStorm intentionally failed before sending this attempt. This is a configured "
            "client-side test fault, not evidence that the receiver rejected the request."
        )
    elif latest.get("injected_fault") == "response_loss":
        category = "injected_fault"
        explanation = (
            "HookStorm intentionally discarded the receiver acknowledgement after the "
            "request was processed. This is a configured client-side simulation."
        )
    elif status in {401, 403}:
        category = "authentication_or_signature"
        explanation = (
            "The receiver rejected the request. Check the signature provider, "
            "secret value, signing format, and any endpoint authentication."
        )
    elif "timed out" in message or "timeout" in message:
        category = "timeout"
        explanation = (
            "The receiver did not complete the response within the configured "
            "deadline. Check receiver latency, dependencies, and timeout settings."
        )
    elif status is None and error:
        category = "transport"
        explanation = (
            "The request did not complete at the HTTP transport layer. Check the "
            "target URL, DNS/TCP/TLS reachability, firewall, and staging allowlist."
        )
    elif status in {408, 429}:
        category = "transient_http_status"
        explanation = (
            "The receiver or an upstream service returned a retryable HTTP status. "
            "Check rate limits, queue saturation, and whether the retry policy is appropriate."
        )
    elif status in {400, 422}:
        category = "receiver_validation"
        explanation = (
            "The receiver rejected the request as invalid. Compare its expected payload "
            "schema and required headers with the selected YAML scenario."
        )
    elif status == 404:
        category = "endpoint_route"
        explanation = (
            "The target returned 404. Check the path, HTTP method, router, and "
            "whether the selected environment exposes this webhook endpoint."
        )
    elif status == 409:
        category = "receiver_conflict"
        explanation = (
            "The receiver returned 409 Conflict. This may be an idempotency or state conflict, "
            "but the status alone does not prove whether a business effect was committed."
        )
    elif status == 413:
        category = "payload_too_large"
        explanation = (
            "The receiver or an upstream proxy rejected the request size. Check request-body "
            "limits and reduce the synthetic payload if the receiver contract permits it."
        )
    elif status == 415:
        category = "unsupported_media_type"
        explanation = (
            "The receiver rejected the Content-Type. Confirm the endpoint expects JSON and "
            "whether it requires a specific content type or vendor media type."
        )
    elif isinstance(status, int) and 300 <= status < 400:
        category = "redirect_not_followed"
        explanation = (
            "The endpoint returned a redirect. HookStorm intentionally does not follow redirects; "
            "configure the final webhook URL directly and verify the destination."
        )
    elif isinstance(status, int) and status >= 500:
        category = "receiver_server_error"
        explanation = (
            "The receiver or an upstream service returned a server error. Inspect "
            "application and dependency logs around the recorded attempt time."
        )
    elif latest.get("expected_json") is False:
        category = "response_assertion"
        explanation = (
            "The response JSON did not satisfy the scenario assertion. Compare "
            "the receiver response contract with the scenario's expect_json value."
        )
    elif latest.get("expected_status") is False:
        category = "status_assertion"
        explanation = (
            "The final HTTP status is not in the scenario's expect_status list. "
            "Check the receiver response and the expected status codes."
        )
    elif not attempts:
        category = "missing_attempt"
        explanation = "The stored delivery has no attempt details; inspect the run record."
    else:
        category = "unknown"
        explanation = (
            "The stored fields do not identify a common failure category. "
            "Inspect the receiver logs and scenario assertions."
        )

    return {
        "event_type": delivery.get("event_type"),
        "event_id": delivery.get("event_id"),
        "duplicate_index": delivery.get("duplicate_index", 0),
        "category": category,
        "explanation": explanation,
        "attempts": [_attempt_summary(item) for item in attempts],
    }


def _scenario_summary(path: Path, scenario: dict[str, Any]) -> dict[str, Any]:
    events = []
    for event in scenario["events"]:
        effective_delivery = {
            **scenario["delivery"],
            **event["delivery"],
        }
        expected = event.get("expect_json")
        events.append(
            {
                "event_type": event["id"],
                "event_id": event["event_id"],
                "signature": effective_delivery.get("signature", "none"),
                "signature_provider": effective_delivery.get(
                    "signature_provider", "generic"
                ),
                "max_attempts": scenario["retry"]["max_attempts"],
                "duplicate_count": effective_delivery.get("duplicate_count", 0),
                "schedule_after_ms": event.get("schedule_after_ms", 0),
                "expected_statuses": event["expect_status"],
                "expected_json_top_level_keys": sorted(expected) if expected else [],
            }
        )
    return {
        "path": path.name,
        "name": scenario["name"],
        "description": scenario.get("description", ""),
        "fingerprint": scenario_fingerprint(scenario),
        "event_count": len(events),
        "retry": {
            "max_attempts": scenario["retry"]["max_attempts"],
            "backoff_ms": scenario["retry"]["backoff_ms"],
            "retry_on": scenario["retry"]["retry_on"],
        },
        "delivery": {
            "concurrency": scenario["delivery"].get("concurrency", 1),
            "order": scenario["delivery"].get("order", "in_order"),
        },
        "verification_configured": scenario.get("verify") is not None,
        "events": events,
    }


def _scenario_event_context(
    event: dict[str, Any],
    scenario: dict[str, Any],
) -> dict[str, Any]:
    """Return useful event configuration without revealing payload or header values."""
    delivery = {
        **scenario["delivery"],
        **event["delivery"],
    }
    payload_bytes = len(
        json.dumps(
            event["payload"],
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    )
    signature = delivery.get("signature", "none")
    provider = delivery.get("signature_provider", "generic")
    generated_signature_header = {
        "generic": "X-HookStorm-Signature",
        "stripe": "Stripe-Signature",
        "github": "X-Hub-Signature-256",
        "shopify": "X-Shopify-Hmac-Sha256",
        "standard_webhooks": "webhook-signature",
    }.get(provider)
    return {
        "event_type": event["id"],
        "event_id": event["event_id"],
        "payload_size_bytes": payload_bytes,
        "custom_header_names": sorted(event["headers"]),
        "signature": {
            "mode": signature,
            "provider": provider,
            "generated_header": generated_signature_header if signature in {"valid", "invalid"} else None,
            "requires_secret": signature in {"valid", "invalid"},
        },
        "delivery": {
            "max_attempts": scenario["retry"]["max_attempts"],
            "retry_on": scenario["retry"]["retry_on"],
            "backoff_ms": scenario["retry"]["backoff_ms"],
            "duplicate_count": delivery.get("duplicate_count", 0),
            "timeout_ms": delivery.get("timeout_ms", scenario["delivery"].get("timeout_ms", 5_000)),
            "delay_ms": delivery.get("delay_ms", scenario["delivery"].get("delay_ms", 0)),
            "concurrency": scenario["delivery"].get("concurrency", 1),
            "schedule_after_ms": event.get("schedule_after_ms", 0),
        },
        "expect_status": event["expect_status"],
        "expect_json_top_level_keys": sorted(event["expect_json"]) if event.get("expect_json") else [],
        "expect_duplicate_json_top_level_keys": (
            sorted(event["expect_duplicate_json"])
            if event.get("expect_duplicate_json")
            else []
        ),
        "fault_injection": delivery.get(
            "fault_injection",
            {"connect_error_attempts": [], "response_loss_attempts": []},
        ),
    }


def _failure_recommendations(diagnosis: dict[str, Any]) -> list[str]:
    """Suggest bounded next checks; never claim a cause that history cannot prove."""
    category = diagnosis["category"]
    recommendations = {
        "authentication_or_signature": [
            "Compare the scenario's signature provider with the receiver's expected signing format.",
            "Confirm the secret is configured in the receiver and HookStorm environment; do not share secret values.",
            "Check timestamp tolerance and raw-body handling where the provider uses timestamped signatures.",
        ],
        "receiver_validation": [
            "Compare the event payload schema and required fields with the receiver contract.",
            "Check validation logs for the event ID and attempt timestamp.",
        ],
        "endpoint_route": [
            "Check the HTTP method and path mounted by the receiver.",
            "Confirm the request reached the intended application and environment.",
        ],
        "receiver_server_error": [
            "Inspect application and upstream dependency logs for the event ID and attempt time.",
            "Check database, queue, and downstream service health before replaying.",
        ],
        "timeout": [
            "Compare receiver processing time with the configured request timeout.",
            "Inspect downstream calls and queue wait time for the event ID.",
        ],
        "transport": [
            "Check DNS, TCP/TLS connectivity, firewall rules, and the configured target path.",
            "Correlate the attempt time with reverse-proxy and receiver access logs.",
        ],
        "transient_http_status": [
            "Check rate limits, queue saturation, and upstream retry guidance.",
            "Confirm that retry_on and exponential backoff match the receiver's throttling policy.",
        ],
        "response_assertion": [
            "Compare the receiver's documented JSON response with the scenario's expected key paths.",
            "Treat the mismatch path as evidence; HookStorm history does not retain the actual response body.",
        ],
        "status_assertion": [
            "Compare the final HTTP status with the scenario's expect_status list.",
            "Check whether the receiver intentionally returns a different status for duplicate deliveries.",
        ],
        "injected_fault": [
            "This attempt was deliberately altered by HookStorm; do not attribute it to a receiver outage.",
            "Use the next real attempt and an independent state probe to evaluate idempotency.",
        ],
        "receiver_conflict": [
            "Check whether the receiver treats this event ID as already processed or rejects a state transition.",
            "Verify the business effect independently before retrying or replaying the event.",
        ],
        "payload_too_large": [
            "Check receiver, reverse-proxy, and API gateway body-size limits.",
            "Compare the scenario payload size with the integration's documented maximum.",
        ],
        "unsupported_media_type": [
            "Check the endpoint's accepted Content-Type values.",
            "Inspect whether a vendor-specific JSON media type is required.",
        ],
        "redirect_not_followed": [
            "Update the scenario target to the final webhook endpoint rather than relying on redirects.",
            "Check the intended scheme, host, and path before sending another test request.",
        ],
    }.get(category, [
        "Inspect the receiver logs using the event ID and recorded attempt time.",
        "Compare the original scenario with the receiver's current webhook contract.",
    ])
    if category in {"transport", "timeout"} or any(
        attempt.get("injected_fault") == "response_loss"
        for attempt in diagnosis.get("attempts", [])
    ):
        recommendations.append(
            "The business operation may have committed even though HookStorm did not observe an acknowledgement; "
            "verify receiver state before replaying to avoid repeating a side effect."
        )
    return recommendations
