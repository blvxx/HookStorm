from __future__ import annotations

from hookstorm.investigation_analysis import (
    build_evidence_consistency_report,
    build_replay_recommendation,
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
    receiver_fact = next(
        item for item in explanation["confirmed_facts"]
        if item["id"] == "receiver_failure_code"
    )
    assert receiver_fact["source"] == "receiver_structured_logs"
    assert receiver_fact["evidence_refs"] == ["receiver_evidence.root_cause"]
    assert all(item["evidence_refs"] for item in explanation["confirmed_facts"])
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


def _replay_candidate_history(
    *,
    passed: bool = False,
    correlation: str = "confirmed",
    target: str = "http://127.0.0.1:8000/webhook",
) -> dict:
    return {
        "runs": [
            {
                "run_id": "run_source_1",
                "kind": "source_run",
                "correlation_run_id": None,
                "target": target,
                "local_correlation": {"status": correlation},
                "deliveries": [
                    {
                        "event_id": "evt_123",
                        "event_type": "orders/created",
                        "passed": passed,
                        "attempts": [{"passed": not passed, "status_code": 503}],
                    }
                ],
            }
        ],
        "warnings": [],
        "lookback_may_be_incomplete": False,
    }


def _recommend_replay(
    history: dict,
    *,
    replay_enabled: bool = True,
    scenario_has_idempotency_guard: bool = True,
    target_validation: str = "loopback",
    selected_run_id: str | None = "run_source_1",
    scenario_path: str | None = "scenarios/orders.yaml",
    state_checks: list[dict] | None = None,
) -> dict:
    return build_replay_recommendation(
        event_id="evt_123",
        local_history=history,
        selected_run_id=selected_run_id,
        scenario_path=scenario_path,
        scenario_has_idempotency_guard=scenario_has_idempotency_guard,
        target_validation=target_validation,
        replay_enabled=replay_enabled,
        idempotency_state_checks=state_checks or [],
    )


def test_replay_recommendation_requires_verified_failed_loopback_event_and_guard() -> None:
    recommendation = _recommend_replay(_replay_candidate_history())

    assert recommendation["status"] == "ready_for_review"
    assert recommendation["recommended"] is True
    assert recommendation["eligible_for_guarded_replay"] is True
    assert recommendation["execution_started"] is False
    assert recommendation["context"]["source_run_id"] == "run_source_1"
    assert recommendation["context"]["scenario_fingerprint_verified"] is True
    assert recommendation["context"]["loopback_target_verified"] is True
    assert recommendation["tool"] == "hookstorm_replay_with_idempotency_guard"
    assert len(recommendation["requirements"]) >= 3


def test_replay_recommendation_only_offers_preview_when_server_replay_is_disabled() -> None:
    recommendation = _recommend_replay(
        _replay_candidate_history(),
        replay_enabled=False,
    )

    assert recommendation["status"] == "preview_only"
    assert recommendation["recommended"] is True
    assert recommendation["eligible_for_guarded_replay"] is False
    assert recommendation["replay_enabled"] is False
    assert recommendation["execution_started"] is False


def test_replay_recommendation_requires_explicit_run_and_scenario_context() -> None:
    recommendation = _recommend_replay(
        _replay_candidate_history(correlation="not_verified"),
        selected_run_id=None,
        scenario_path=None,
    )

    assert recommendation["status"] == "needs_context"
    assert recommendation["recommended"] is False
    assert recommendation["matching_source_runs"] == ["run_source_1"]


def test_replay_recommendation_blocks_unverified_local_correlation() -> None:
    recommendation = _recommend_replay(
        _replay_candidate_history(correlation="partial"),
    )

    assert recommendation["status"] == "blocked"
    assert recommendation["reason_codes"] == ["local_correlation_not_confirmed"]


def test_replay_recommendation_blocks_remote_targets_and_missing_guard() -> None:
    remote = _recommend_replay(
        _replay_candidate_history(target="https://receiver.example/webhook"),
        target_validation="blocked",
    )
    missing_guard = _recommend_replay(
        _replay_candidate_history(),
        scenario_has_idempotency_guard=False,
    )

    assert remote["status"] == "blocked"
    assert remote["reason_codes"] == ["target_not_loopback"]
    assert missing_guard["status"] == "blocked"
    assert missing_guard["reason_codes"] == ["idempotency_guard_missing"]


def test_replay_recommendation_does_not_suggest_replaying_passed_delivery() -> None:
    recommendation = _recommend_replay(_replay_candidate_history(passed=True))

    assert recommendation["status"] == "not_recommended"
    assert recommendation["reason_codes"] == ["delivery_not_failed"]


def test_replay_recommendation_blocks_when_linked_replay_already_exists() -> None:
    history = _replay_candidate_history()
    history["runs"].append(
        {
            "run_id": "run_replay_1",
            "kind": "replay",
            "correlation_run_id": "run_source_1",
            "deliveries": [
                {
                    "event_id": "evt_123",
                    "event_type": "orders/created",
                    "passed": False,
                    "attempts": [{"passed": False, "status_code": 500}],
                }
            ],
        }
    )
    recommendation = _recommend_replay(history)

    assert recommendation["status"] == "blocked"
    assert recommendation["reason_codes"] == ["prior_replay_requires_review"]
    assert recommendation["prior_replay_run_ids"] == ["run_replay_1"]


def test_replay_recommendation_blocks_failed_post_replay_state_assertion() -> None:
    recommendation = _recommend_replay(
        _replay_candidate_history(),
        state_checks=[
            {"event_id": "evt_123", "stage": "after_replay", "passed": False}
        ],
    )

    assert recommendation["status"] == "blocked"
    assert recommendation["reason_codes"] == ["post_replay_state_unverified"]


def test_replay_recommendation_blocks_replay_run_as_new_source() -> None:
    history = _replay_candidate_history()
    history["runs"][0]["kind"] = "replay"
    history["runs"][0]["correlation_run_id"] = "run_parent"
    recommendation = _recommend_replay(history)

    assert recommendation["status"] == "blocked"
    assert recommendation["reason_codes"] == ["selected_run_is_replay"]


def test_replay_recommendation_blocks_when_local_history_is_incomplete() -> None:
    history = _replay_candidate_history()
    history["lookback_may_be_incomplete"] = True
    recommendation = _recommend_replay(history)

    assert recommendation["status"] == "blocked"
    assert recommendation["reason_codes"] == ["local_history_incomplete"]


def test_replay_recommendation_blocks_when_durable_attempt_is_present() -> None:
    history = _replay_candidate_history()
    history["replay_attempt"] = {
        "source_run_id": "run_source_1",
        "event_id": "evt_123",
        "attempt_id": "attempt_1",
        "state": "outcome_unknown",
        "replay_run_id": None,
        "detail_code": "send_outcome_unknown",
    }
    recommendation = _recommend_replay(history)

    assert recommendation["status"] == "blocked"
    assert recommendation["reason_codes"] == ["replay_attempt_already_reserved"]
    assert recommendation["replay_attempt"]["state"] == "outcome_unknown"


def test_replay_recommendation_blocks_when_reservation_history_cannot_be_read() -> None:
    history = _replay_candidate_history()
    history["replay_attempt_history_complete"] = False

    recommendation = _recommend_replay(history)

    assert recommendation["status"] == "blocked"
    assert recommendation["reason_codes"] == ["replay_attempt_history_unavailable"]
