"""Regression tests for privacy-safe MCP diagnostics and summaries."""

from __future__ import annotations

import json

from hookstorm.mcp_diagnostics import (
    _attempt_summary,
    _diagnose_delivery,
    _failure_recommendations,
    _scenario_event_context,
)


def test_attempt_summary_exposes_safe_retry_metadata_only() -> None:
    summary = _attempt_summary(
        {
            "attempt": 2,
            "status_code": 503,
            "error_category": "read_timeout",
            "retry_delay_ms": 750,
            "retry_delay_source": "retry_after",
            "authorization": "Bearer do-not-store",
            "response_body": "private response",
        }
    )

    assert summary == {
        "attempt": 2,
        "status_code": 503,
        "error_category": "read_timeout",
        "retry_delay_ms": 750,
        "retry_delay_source": "retry_after",
    }
    assert "authorization" not in summary
    assert "response_body" not in summary


def test_diagnose_delivery_keeps_response_loss_as_injected_fault() -> None:
    diagnosis = _diagnose_delivery(
        {
            "event_type": "invoice.paid",
            "event_id": "evt_test_1",
            "duplicate_index": 0,
            "attempts": [
                {
                    "attempt": 1,
                    "status_code": 200,
                    "injected_fault": "response_loss",
                }
            ],
        }
    )

    assert diagnosis["category"] == "injected_fault"
    assert "client-side simulation" in diagnosis["explanation"]
    recommendations = _failure_recommendations(diagnosis)
    assert any("verify receiver state before replaying" in item for item in recommendations)


def test_diagnose_delivery_does_not_overstate_http_409() -> None:
    diagnosis = _diagnose_delivery(
        {
            "event_type": "order.created",
            "event_id": "evt_test_2",
            "attempts": [{"status_code": 409}],
        }
    )

    assert diagnosis["category"] == "receiver_conflict"
    assert "does not prove" in diagnosis["explanation"]


def test_scenario_event_context_excludes_payload_and_header_values() -> None:
    event = {
        "id": "customer.created",
        "event_id": "evt_test_3",
        "payload": {"email": "private@example.invalid"},
        "headers": {
            "Authorization": "Bearer secret-value",
            "X-Tenant": "private-tenant",
        },
        "delivery": {
            "signature": "valid",
            "signature_provider": "stripe",
            "duplicate_count": 1,
        },
        "expect_status": [200],
        "expect_json": {"accepted": True},
        "expect_duplicate_json": {"duplicate": True},
        "schedule_after_ms": 0,
    }
    scenario = {
        "delivery": {"timeout_ms": 5_000},
        "retry": {"max_attempts": 3, "retry_on": [500], "backoff_ms": 100},
    }

    context = _scenario_event_context(event, scenario)
    serialized = json.dumps(context, ensure_ascii=False)

    assert context["payload_size_bytes"] == len(
        json.dumps(
            event["payload"],
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    )
    assert context["custom_header_names"] == ["Authorization", "X-Tenant"]
    assert context["signature"]["generated_header"] == "Stripe-Signature"
    assert "private@example.invalid" not in serialized
    assert "secret-value" not in serialized
    assert "private-tenant" not in serialized
