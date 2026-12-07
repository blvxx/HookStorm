from __future__ import annotations

from hookstorm.investigation_analysis import build_unified_investigation_report


def _base_inputs():
    receiver = {
        "root_cause": {
            "confirmed": True,
            "code": "signature_invalid",
            "stage": "authentication",
        }
    }
    history = {
        "matching_runs": 1,
        "lookback_may_be_incomplete": False,
        "warnings": [],
        "runs": [],
    }
    consistency = {
        "status": "consistent",
        "receiver_sources": [
            {
                "source": "jsonl",
                "status": "queried",
                "complete": True,
                "matching_record_count": 1,
            }
        ],
        "observations": [],
        "contradictions": [],
        "divergences": [],
        "limitations": [],
        "local_history": {"matching_event_deliveries": 1},
    }
    root = {
        "status": "confirmed",
        "headline": "Receiver-side failure confirmed: signature_invalid.",
        "explanation": "The receiver recorded an invalid signature.",
        "cause": {
            "code": "signature_invalid",
            "stage": "authentication",
            "explanation": "Signature verification failed.",
        },
        "confirmed_facts": [{"id": "receiver_failure_code"}],
        "conflicts": [],
        "limitations": [],
        "recommended_next_steps": ["Inspect signature verification configuration."],
        "scope": "Only structured receiver evidence can confirm a receiver cause.",
    }
    replay = {
        "status": "ready_for_review",
        "eligible_for_guarded_replay": True,
        "execution_started": False,
        "reason_codes": ["failed_local_delivery"],
    }
    return receiver, history, consistency, root, replay


def _build(*, status_override=None, timeline_truncated=False, attempt=None, provider=None):
    receiver, history, consistency, root, replay = _base_inputs()
    if status_override == "conflicted":
        consistency["status"] = "conflicting"
        consistency["contradictions"] = [
            {"id": "receiver_sources_disagree", "detail": "Receiver sources disagree."}
        ]
        root.update(
            status="conflicted",
            headline="Receiver evidence conflicts.",
            explanation="Receiver sources disagree.",
            cause=None,
        )
    elif status_override == "incomplete":
        consistency["status"] = "incomplete"
        consistency["receiver_sources"][0]["complete"] = False
        root.update(
            status="incomplete",
            headline="Evidence is incomplete.",
            explanation="The selected source is incomplete.",
            cause=None,
        )
    elif status_override == "insufficient_evidence":
        consistency["status"] = "insufficient_evidence"
        consistency["receiver_sources"] = []
        root.update(
            status="unconfirmed",
            headline="No receiver root cause is confirmed.",
            explanation="No comparable evidence was found.",
            cause=None,
        )
    if attempt is not None:
        history["replay_attempt"] = attempt
    return build_unified_investigation_report(
        event_id="evt_123",
        receiver_evidence=receiver,
        provider_evidence=provider,
        local_history=history,
        consistency_report=consistency,
        root_cause_explanation=root,
        replay_recommendation=replay,
        timeline=[{"kind": "receiver_log"}],
        timeline_truncated=timeline_truncated,
        query_window={
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T11:00:00Z",
            "max_hours": 24,
            "limit_per_source": 100,
        },
        proof_boundaries={"provider_evidence": "Provider observations are separate."},
    )


def test_unified_report_has_versioned_confirmed_root_cause_and_safe_replay_boundary():
    report = _build()

    assert report["schema_version"] == 1
    assert report["status"] == "confirmed"
    assert "confidence" not in report["root_cause"]
    assert report["root_cause"]["cause"]["code"] == "signature_invalid"
    assert report["timeline"] == {
        "entry_count": 1,
        "truncated": False,
        "query_window": {
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T11:00:00Z",
            "max_hours": 24,
            "limit_per_source": 100,
        },
    }
    assert report["replay"]["execution_started"] is False
    assert report["replay"]["eligible_for_guarded_replay"] is True
    assert report["actions"]["blocked"][0]["id"] == "automatic_replay"
    assert report["read_only"] is True


def test_unified_report_preserves_conflicts_without_inventing_a_cause():
    report = _build(status_override="conflicted")

    assert report["status"] == "conflicted"
    assert report["root_cause"]["cause"] is None
    assert any(item["status"] == "conflicted" for item in report["findings"])
    assert report["root_cause"]["conflicts"][0]["id"] == "receiver_sources_disagree"


def test_unified_report_surfaces_incomplete_sources_and_timeline_truncation():
    report = _build(status_override="incomplete", timeline_truncated=True)

    assert report["status"] == "incomplete"
    assert "confidence" not in report["root_cause"]
    assert report["timeline"]["truncated"] is True
    assert any("timeline was capped" in item for item in report["limitations"])
    assert any(item["category"] == "evidence_gap" for item in report["findings"])


def test_unified_report_surfaces_durable_replay_state_and_never_claims_execution():
    report = _build(
        attempt={
            "state": "outcome_unknown",
            "replay_run_id": None,
            "detail_code": "send_outcome_unknown",
        }
    )

    assert report["replay"]["attempt_state"] == "outcome_unknown"
    assert report["replay"]["execution_started"] is False
    assert report["replay"]["provider_redelivery"] is False


def test_unified_report_does_not_promote_insufficient_evidence_to_confirmation():
    report = _build(status_override="insufficient_evidence")

    assert report["status"] == "insufficient_evidence"
    assert report["root_cause"]["cause"] is None
    assert "confidence" not in report["root_cause"]

def test_unified_report_lists_unknowns_separately_from_contradictions():
    report = _build(status_override="incomplete", timeline_truncated=True)

    unknown_ids = {item["id"] for item in report["unknowns"]}

    assert "receiver_cause" in unknown_ids
    assert "provider_delivery" in unknown_ids
    assert "timeline_completeness" in unknown_ids
    assert report["root_cause"]["conflicts"] == []
    assert all(item["evidence_refs"] for item in report["unknowns"])


def test_confirmed_receiver_cause_is_not_relabelled_as_unknown():
    report = _build()

    assert all(item["id"] != "receiver_cause" for item in report["unknowns"])
    assert "provider_delivery" in {item["id"] for item in report["unknowns"]}


def test_unified_report_marks_unverified_provider_identity_as_unknown():
    report = _build(
        provider={
            "source": "github_repository_webhook_delivery_api",
            "provider": "github",
            "status": "observed",
            "complete": True,
            "identity_match": False,
            "count": 1,
            "records": [{}],
        }
    )

    unknown = next(item for item in report["unknowns"] if item["id"] == "provider_delivery")

    assert "incomplete or do not establish" in unknown["detail"]
    assert unknown["evidence_refs"] == ["provider_evidence"]

