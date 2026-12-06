from __future__ import annotations

from hookstorm.mcp_timeline import (
    _receiver_timeline,
    _timeline_sort_key,
    _within_receiver_window,
)


def test_within_receiver_window_uses_inclusive_start_and_exclusive_end() -> None:
    start_ns = 1_000_000_000
    end_ns = 3_000_000_000

    assert _within_receiver_window(
        "1970-01-01T00:00:01Z",
        start_ns=start_ns,
        end_ns=end_ns,
    ) is True
    assert _within_receiver_window(
        "1970-01-01T00:00:02Z",
        start_ns=start_ns,
        end_ns=end_ns,
    ) is True
    assert _within_receiver_window(
        "1970-01-01T00:00:03Z",
        start_ns=start_ns,
        end_ns=end_ns,
    ) is False


def test_within_receiver_window_returns_none_for_invalid_timestamps() -> None:
    assert _within_receiver_window(
        None,
        start_ns=0,
        end_ns=10,
    ) is None
    assert _within_receiver_window(
        "not-a-timestamp",
        start_ns=0,
        end_ns=10,
    ) is None


def test_receiver_timeline_uses_safe_field_allowlist() -> None:
    result = _receiver_timeline(
        [
            (
                "jsonl",
                {
                    "timestamp": "2026-12-06T10:00:00Z",
                    "provider": "stripe",
                    "provider_delivery_id": "evt_123",
                    "event_id": "evt_local",
                    "event_type": "invoice.created",
                    "request_id": "req_123",
                    "trace_id": "trace_123",
                    "span_id": "span_123",
                    "component": "receiver",
                    "severity": "error",
                    "outcome": "rejected",
                    "error_code": "signature_invalid",
                    "message": "must not be copied",
                    "stacktrace": "must not be copied",
                    "headers": {"Authorization": "must not be copied"},
                    "payload": {"secret": "must not be copied"},
                },
            )
        ]
    )

    assert result == [
        {
            "timestamp": "2026-12-06T10:00:00Z",
            "timestamp_basis": "receiver_log_timestamp",
            "kind": "receiver_log",
            "source": "jsonl",
            "provider": "stripe",
            "provider_delivery_id": "evt_123",
            "event_id": "evt_local",
            "event_type": "invoice.created",
            "request_id": "req_123",
            "trace_id": "trace_123",
            "span_id": "span_123",
            "component": "receiver",
            "severity": "error",
            "outcome": "rejected",
            "error_code": "signature_invalid",
        }
    ]


def test_timeline_sort_key_orders_by_timestamp_then_stable_identity() -> None:
    earlier = {
        "timestamp": "2026-12-06T10:00:00Z",
        "kind": "receiver_log",
        "run_id": "run_b",
    }
    later = {
        "timestamp": "2026-12-06T10:00:01Z",
        "kind": "hookstorm_run",
        "run_id": "run_a",
    }
    same_time = {
        "timestamp": "2026-12-06T10:00:00Z",
        "kind": "hookstorm_run",
        "run_id": "run_a",
    }
    invalid = {"timestamp": "invalid", "kind": "provider_delivery_attempt"}

    assert sorted([later, earlier, same_time, invalid], key=_timeline_sort_key) == [
        same_time,
        earlier,
        later,
        invalid,
    ]
