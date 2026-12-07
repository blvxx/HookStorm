from __future__ import annotations

from hookstorm.mcp_timeline import (
    _annotate_timeline_provenance,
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



def test_timeline_provenance_marks_source_completeness_identity_and_timestamp() -> None:
    entries = [
        {
            "timestamp": "2026-12-07T10:00:00Z",
            "timestamp_basis": "receiver_log_timestamp",
            "kind": "receiver_log",
            "source": "jsonl",
            "event_id": "evt_expected",
        },
        {
            "timestamp": "not-a-timestamp",
            "timestamp_basis": "provider_timestamp",
            "kind": "provider_delivery_attempt",
            "source": "github_repository_webhook_delivery_api",
            "event_id": "evt_other",
        },
        {
            "timestamp": None,
            "kind": "hookstorm_run",
            "source": "hookstorm_local_history",
        },
    ]

    result = _annotate_timeline_provenance(
        entries,
        source_completeness={
            "jsonl": False,
            "github_repository_webhook_delivery_api": False,
        },
        event_id="evt_expected",
        provider_identity_match=False,
        local_history_complete=False,
    )

    receiver, provider, local = result
    assert receiver["source_complete"] is False
    assert receiver["identity_match"] == "exact"
    assert receiver["timestamp_status"] == "valid"
    assert "bounded" in receiver["limitations"][-1]

    assert provider["source_complete"] is False
    assert provider["identity_match"] == "mismatch"
    assert provider["timestamp_status"] == "invalid"
    assert "bounded" in provider["limitations"][-1]

    assert local["source_complete"] is False
    assert local["identity_match"] == "unverified"
    assert local["timestamp_status"] == "missing"
    assert local["timestamp_basis"] == "unknown"


def test_provider_identity_mismatch_overrides_matching_event_id() -> None:
    result = _annotate_timeline_provenance(
        [
            {
                "kind": "provider_event_created",
                "source": "stripe_events_api",
                "event_id": "evt_expected",
            }
        ],
        source_completeness={"stripe_events_api": True},
        event_id="evt_expected",
        provider_identity_match=False,
    )

    assert result[0]["identity_match"] == "mismatch"


def test_timeline_provenance_does_not_infer_unknown_source_or_identity() -> None:
    result = _annotate_timeline_provenance(
        [{"kind": "receiver_log", "source": "unregistered_source"}],
        source_completeness={},
        event_id="evt_expected",
    )

    assert result[0]["source_complete"] is None
    assert result[0]["identity_match"] == "unverified"
    assert result[0]["timestamp_status"] == "missing"
    assert result[0]["timestamp_basis"] == "unknown"
