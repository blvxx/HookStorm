from __future__ import annotations

from hookstorm.investigation_analysis import (
    build_evidence_consistency_report,
    build_root_cause_explanation,
)


def _receiver(*, confirmed: bool = True, code: str | None = "signature_invalid") -> dict:
    return {
        "status": "confirmed" if confirmed else "conflicting",
        "evidence_integrity": {"complete": True, "ignored_records": 0},
        "root_cause": {
            "confirmed": confirmed,
            "code": code if confirmed else None,
            "stage": "authentication" if confirmed else None,
            "explanation": "Receiver signature verification failed." if confirmed else None,
            "source": "receiver_structured_log" if confirmed else None,
            "scope": "receiver_handler",
            "reason_unconfirmed": None if confirmed else "Receiver evidence disagrees.",
        },
        "source_evidence": [
            {
                "name": "jsonl",
                "status": "queried",
                "complete": True,
                "matching_record_count": 1,
                "ignored_records": 0,
                "truncated": False,
                "root_cause": {
                    "confirmed": confirmed,
                    "code": code if confirmed else None,
                    "stage": "authentication" if confirmed else None,
                },
                "observed_error_codes": [code] if confirmed and code else [],
                "outcome_counts": {"rejected": 1},
            }
        ],
    }


def _history() -> dict:
    return {
        "runs": [
            {
                "run_id": "run_123",
                "kind": "source_run",
                "deliveries": [
                    {
                        "event_id": "evt_123",
                        "passed": False,
                        "attempts": [{"status_code": 500}],
                    }
                ],
            }
        ],
        "matching_runs": 1,
        "lookback_may_be_incomplete": False,
        "warnings": [],
    }


def test_consistency_and_explanation_confirm_only_receiver_recorded_cause() -> None:
    receiver = _receiver()
    provider = {
        "provider": "github",
        "source": "github_repository_webhook_delivery_api",
        "status": "observed",
        "complete": True,
        "identity_match": True,
        "count": 1,
        "records": [
            {
                "correlation": {
                    "status": "confirmed",
                    "scenario_matches_recorded_fingerprint": True,
                    "provider_guid_matches_request_header": True,
                    "provider_event_guid_matches_local_event_id": True,
                    "payload_fingerprint_matches": True,
                    "event_type_matches": True,
                    "target_matches": True,
                    "status_codes_match": True,
                }
            }
        ],
    }

    consistency = build_evidence_consistency_report(
        event_id="evt_123",
        receiver_evidence=receiver,
        provider_evidence=provider,
        local_history=_history(),
        idempotency_state_checks=[],
    )
    explanation = build_root_cause_explanation(
        event_id="evt_123",
        receiver_evidence=receiver,
        provider_evidence=provider,
        local_history=_history(),
        consistency_report=consistency,
    )

    assert consistency["status"] == "consistent"
    assert consistency["contradictions"] == []
    assert explanation["status"] == "confirmed"
    assert explanation["cause"]["code"] == "signature_invalid"
    assert "Receiver-side failure confirmed" in explanation["headline"]
    assert explanation["read_only"] is True


def test_consistency_blocks_root_cause_when_receiver_sources_disagree() -> None:
    receiver = _receiver(confirmed=False, code=None)
    receiver["source_evidence"].append(
        {
            "name": "otel",
            "status": "queried",
            "complete": True,
            "matching_record_count": 1,
            "ignored_records": 0,
            "truncated": False,
            "root_cause": {
                "confirmed": True,
                "code": "database_unavailable",
                "stage": "database",
            },
            "observed_error_codes": ["database_unavailable"],
            "outcome_counts": {"failed": 1},
        }
    )
    receiver["source_evidence"][0]["root_cause"] = {
        "confirmed": True,
        "code": "signature_invalid",
        "stage": "authentication",
    }
    receiver["source_evidence"][0]["observed_error_codes"] = ["signature_invalid"]

    consistency = build_evidence_consistency_report(
        event_id="evt_123",
        receiver_evidence=receiver,
        provider_evidence=None,
        local_history={"runs": [], "warnings": [], "lookback_may_be_incomplete": False},
        idempotency_state_checks=[],
    )
    explanation = build_root_cause_explanation(
        event_id="evt_123",
        receiver_evidence=receiver,
        provider_evidence=None,
        local_history={"runs": [], "warnings": []},
        consistency_report=consistency,
    )

    assert consistency["status"] == "conflicting"
    assert consistency["contradictions"][0]["id"] == "receiver_sources_disagree_on_cause"
    assert explanation["status"] == "conflicted"
    assert explanation["cause"] is None
    assert "disagree" in explanation["headline"].lower()


def test_provider_link_mismatch_does_not_erase_independently_confirmed_receiver_cause() -> None:
    receiver = _receiver()
    provider = {
        "provider": "github",
        "source": "github_repository_webhook_delivery_api",
        "status": "observed",
        "complete": True,
        "identity_match": True,
        "count": 1,
        "records": [
            {
                "status_code": 503,
                "correlation": {
                    "status": "partial",
                    "target_matches": False,
                    "status_codes_match": False,
                }
            }
        ],
    }

    consistency = build_evidence_consistency_report(
        event_id="evt_123",
        receiver_evidence=receiver,
        provider_evidence=provider,
        local_history=_history(),
        idempotency_state_checks=[],
    )
    explanation = build_root_cause_explanation(
        event_id="evt_123",
        receiver_evidence=receiver,
        provider_evidence=provider,
        local_history=_history(),
        consistency_report=consistency,
    )

    assert consistency["status"] == "conflicting"
    assert any(item["id"] == "correlation_target_matches" for item in consistency["contradictions"])
    assert consistency["divergences"][0]["id"] == "provider_local_http_status_divergence"
    assert any(item["id"] == "provider_http_status_observed" for item in consistency["observations"])
    assert any(item["id"] == "local_http_status_observed" for item in consistency["observations"])
    assert explanation["status"] == "confirmed"
    assert explanation["cause"]["code"] == "signature_invalid"
    assert explanation["conflicts"]


def test_stripe_event_creation_alone_is_insufficient_delivery_evidence() -> None:
    provider = {
        "provider": "stripe",
        "source": "stripe_events_api",
        "status": "observed",
        "complete": True,
        "identity_match": True,
        "count": 1,
        "delivery_attempt_history_available": False,
        "records": [],
    }
    receiver = {
        "status": "unmatched",
        "evidence_integrity": {"complete": False},
        "root_cause": {"confirmed": False, "reason_unconfirmed": "No receiver logs matched."},
        "source_evidence": [],
    }
    history = {"runs": [], "warnings": [], "lookback_may_be_incomplete": False}

    consistency = build_evidence_consistency_report(
        event_id="evt_123",
        receiver_evidence=receiver,
        provider_evidence=provider,
        local_history=history,
        idempotency_state_checks=[],
    )
    explanation = build_root_cause_explanation(
        event_id="evt_123",
        receiver_evidence=receiver,
        provider_evidence=provider,
        local_history=history,
        consistency_report=consistency,
    )

    assert consistency["status"] == "insufficient_evidence"
    assert explanation["status"] == "unconfirmed"
    assert explanation["cause"] is None
    assert any("Stripe Event alone" in item for item in consistency["limitations"])


def test_incomplete_receiver_source_prevents_confirmed_explanation() -> None:
    receiver = _receiver()
    receiver["evidence_integrity"]["complete"] = False
    receiver["source_evidence"][0]["complete"] = False
    history = {"runs": [], "warnings": [], "lookback_may_be_incomplete": False}

    consistency = build_evidence_consistency_report(
        event_id="evt_123",
        receiver_evidence=receiver,
        provider_evidence=None,
        local_history=history,
        idempotency_state_checks=[],
    )
    explanation = build_root_cause_explanation(
        event_id="evt_123",
        receiver_evidence=receiver,
        provider_evidence=None,
        local_history=history,
        consistency_report=consistency,
    )

    assert consistency["status"] == "incomplete"
    assert explanation["status"] == "incomplete"
    assert explanation["cause"] is None


def test_failed_idempotency_probe_is_reported_as_fact_not_receiver_root_cause() -> None:
    receiver = {
        "status": "unconfirmed",
        "evidence_integrity": {"complete": True},
        "root_cause": {
            "confirmed": False,
            "reason_unconfirmed": "No allowlisted receiver failure code was recorded.",
        },
        "source_evidence": [],
    }
    history = {"runs": [], "warnings": [], "lookback_may_be_incomplete": False}
    checks = [{"stage": "after_replay", "passed": False, "status_code": 409}]

    consistency = build_evidence_consistency_report(
        event_id="evt_123",
        receiver_evidence=receiver,
        provider_evidence=None,
        local_history=history,
        idempotency_state_checks=checks,
    )

    failed = next(
        item for item in consistency["observations"]
        if item["id"] == "idempotency_probe_failed"
    )
    assert failed["count"] == 1
    assert consistency["status"] == "insufficient_evidence"


def test_provider_query_failure_does_not_erase_complete_receiver_cause() -> None:
    receiver = _receiver()
    provider = {
        "provider": "github",
        "source": "github_repository_webhook_delivery_api",
        "status": "error",
        "complete": False,
        "count": 0,
        "records": [],
    }
    history = {"runs": [], "warnings": [], "lookback_may_be_incomplete": False}

    consistency = build_evidence_consistency_report(
        event_id="evt_123",
        receiver_evidence=receiver,
        provider_evidence=provider,
        local_history=history,
        idempotency_state_checks=[],
    )
    explanation = build_root_cause_explanation(
        event_id="evt_123",
        receiver_evidence=receiver,
        provider_evidence=provider,
        local_history=history,
        consistency_report=consistency,
    )

    assert consistency["status"] == "incomplete"
    assert explanation["status"] == "confirmed"
    assert explanation["cause"]["code"] == "signature_invalid"
    assert explanation["limitations"]
