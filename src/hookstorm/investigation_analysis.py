"""Deterministic consistency checks and evidence-bounded incident explanations."""


_CORRELATION_CONFLICT_FIELDS = {
    "provider_guid_matches_request_header": "GitHub delivery GUID and X-GitHub-Delivery header disagree.",
    "provider_event_guid_matches_local_event_id": "GitHub delivery GUID does not match the linked local event ID.",
    "stripe_event_id_matches_local_event_id": "Stripe Event ID does not match the linked local event ID.",
    "shopify_event_id_matches_local_event_id": "Shopify event ID does not match the linked local event ID.",
    "payload_fingerprint_matches": "Provider payload fingerprint does not match the selected scenario event.",
    "event_type_matches": "Provider event type does not match the selected scenario event type.",
    "topic_matches": "Shopify topic does not match the selected scenario event type.",
    "target_matches": "Provider destination and local test destination do not match.",
    "scenario_matches_recorded_fingerprint": "The supplied scenario does not match the fingerprint saved with the local run.",
}

_STATUS_NAMES = {
    "consistent": "No contradictions were found in the available comparable evidence.",
    "conflicting": "One or more sources make incompatible identity or receiver-cause claims.",
    "incomplete": "The evidence set is incomplete, so consistency cannot be fully established.",
    "insufficient_evidence": "There is not enough comparable evidence to assess consistency.",
}


def _dict(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


def _list(value: object) -> list[object]:
    return value if isinstance(value, list) else []


def _safe_bool(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _source_summaries(
    receiver_evidence: dict[str, object],
) -> tuple[list[dict[str, object]], set[str], bool]:
    source_evidence = _list(receiver_evidence.get("source_evidence"))
    summaries: list[dict[str, object]] = []
    confirmed_codes: set[str] = set()
    incomplete = False

    for item in source_evidence:
        source = _dict(item)
        root = _dict(source.get("root_cause"))
        status = source.get("status")
        complete = source.get("complete") is True
        if status != "queried" or not complete:
            incomplete = True
        code = root.get("code") if root.get("confirmed") is True else None
        if isinstance(code, str) and code:
            confirmed_codes.add(code)
        summaries.append(
            {
                "source": source.get("name"),
                "status": status,
                "complete": complete,
                "matching_record_count": source.get("matching_record_count", 0),
                "ignored_records": source.get("ignored_records", 0),
                "truncated": source.get("truncated", False),
                "confirmed_receiver_code": code,
                "observed_error_codes": list(source.get("observed_error_codes", [])),
                "outcome_counts": dict(source.get("outcome_counts", {})),
            }
        )
    return summaries, confirmed_codes, incomplete


def build_evidence_consistency_report(
    *,
    event_id: str,
    receiver_evidence: dict[str, object],
    provider_evidence: dict[str, object] | None,
    local_history: dict[str, object],
    idempotency_state_checks: list[dict[str, object]],
) -> dict[str, object]:
    """Compare only evidence with an explicit identity or proof relationship.

    HTTP responses from different attempts are observations, not contradictions.
    Stripe Event creation is never treated as endpoint-delivery evidence.
    """
    receiver = _dict(receiver_evidence)
    receiver_integrity = _dict(receiver.get("evidence_integrity"))
    provider = _dict(provider_evidence)
    history = _dict(local_history)
    source_summaries, confirmed_codes, source_incomplete = _source_summaries(receiver)

    contradictions: list[dict[str, object]] = []
    divergences: list[dict[str, object]] = []
    observations: list[dict[str, object]] = []
    limitations: list[str] = []

    if len(confirmed_codes) > 1:
        contradictions.append(
            {
                "id": "receiver_sources_disagree_on_cause",
                "scope": "receiver_root_cause",
                "sources": [item["source"] for item in source_summaries if item["confirmed_receiver_code"]],
                "detail": "Complete receiver sources confirmed different allowlisted failure codes for the same investigation identity.",
                "codes": sorted(confirmed_codes),
                "blocks_receiver_root_cause": True,
            }
        )

    receiver_root = _dict(receiver.get("root_cause"))
    if receiver_root.get("confirmed") is True:
        code = receiver_root.get("code")
        stage = receiver_root.get("stage")
        observations.append(
            {
                "id": "receiver_root_cause_recorded",
                "kind": "receiver_failure",
                "source": "combined_receiver_evidence_sources",
                "code": code,
                "stage": stage,
                "detail": receiver_root.get("explanation"),
            }
        )
    for summary in source_summaries:
        if summary["status"] == "error":
            limitations.append(f"{summary['source']}: source query failed.")
        elif summary["complete"] is not True:
            limitations.append(f"{summary['source']}: source evidence is incomplete.")
        if summary["matching_record_count"]:
            observations.append(
                {
                    "id": "receiver_source_observed",
                    "kind": "receiver_source",
                    "source": summary["source"],
                    "matching_record_count": summary["matching_record_count"],
                    "observed_error_codes": summary["observed_error_codes"],
                    "outcome_counts": summary["outcome_counts"],
                }
            )

    receiver_integrity = _dict(receiver.get("evidence_integrity"))
    if receiver_integrity.get("complete") is not True:
        if source_summaries:
            source_incomplete = True
            limitations.append("Combined receiver evidence is incomplete, ignored, or truncated.")
        else:
            limitations.append("No receiver evidence source was selected or available for this investigation.")

    provider_status = provider.get("status")
    provider_complete = provider.get("complete")
    if provider:
        if provider_status in {"error"} or provider_complete is False:
            limitations.append("Provider evidence query failed or returned an incomplete result.")
        if provider_status == "identity_mismatch" or provider.get("identity_match") is False:
            contradictions.append(
                {
                    "id": "provider_identity_mismatch",
                    "scope": "provider_event_link",
                    "sources": [provider.get("source")],
                    "detail": "The fetched provider record does not match the requested delivery/Event identity.",
                    "blocks_receiver_root_cause": False,
                }
            )
        elif provider_status == "no_match":
            observations.append(
                {
                    "id": "provider_record_not_found",
                    "kind": "provider_lookup",
                    "source": provider.get("source"),
                    "detail": "The bounded provider query returned no record matching the requested event and supplied identifiers.",
                }
            )
        elif provider_status == "observed":
            observations.append(
                {
                    "id": "provider_record_observed",
                    "kind": "provider_observation",
                    "source": provider.get("source"),
                    "provider": provider.get("provider"),
                    "record_count": provider.get("count", 0),
                    "identity_match": provider.get("identity_match"),
                    "delivery_attempt_history_available": provider.get("delivery_attempt_history_available"),
                }
            )
            if provider.get("provider") in {"github", "shopify"}:
                provider_status_codes = sorted(
                    {
                        record.get("status_code")
                        for record in _list(provider.get("records"))
                        if isinstance(_dict(record).get("status_code"), int)
                        and not isinstance(_dict(record).get("status_code"), bool)
                    }
                )
                if provider_status_codes:
                    observations.append(
                        {
                            "id": "provider_http_status_observed",
                            "kind": "provider_http_response",
                            "source": provider.get("source"),
                            "status_codes": provider_status_codes,
                            "detail": "Provider delivery records contain these observed HTTP response status codes.",
                        }
                    )

        if provider.get("provider") == "stripe":
            if provider.get("delivery_attempt_history_available") is False:
                limitations.append(
                    "Stripe Events API proves canonical Event creation only; it does not provide endpoint delivery-attempt history."
                )

        correlations: list[tuple[str, dict[str, object]]] = []
        direct = _dict(provider.get("correlation"))
        if direct:
            correlations.append(("provider_local_correlation", direct))
        for index, record_value in enumerate(_list(provider.get("records"))):
            record = _dict(record_value)
            correlation = _dict(record.get("correlation"))
            if correlation:
                correlations.append((f"provider_record_{index + 1}_correlation", correlation))

        for correlation_name, correlation in correlations:
            for field, detail in _CORRELATION_CONFLICT_FIELDS.items():
                if correlation.get(field) is False:
                    contradictions.append(
                        {
                            "id": f"correlation_{field}",
                            "scope": "provider_local_link",
                            "sources": [provider.get("source"), "hookstorm_local_history"],
                            "detail": detail,
                            "blocks_receiver_root_cause": False,
                        }
                    )
            if correlation.get("status") in {"partial", "unmatched"}:
                observations.append(
                    {
                        "id": "provider_local_link_not_confirmed",
                        "kind": "correlation",
                        "source": correlation_name,
                        "status": correlation.get("status"),
                        "detail": "Provider-to-local-run correlation is not confirmed; this is missing corroboration, not proof of a contradictory event.",
                    }
                )
            if correlation.get("status") == "confirmed":
                observations.append(
                    {
                        "id": "provider_local_link_confirmed",
                        "kind": "correlation",
                        "source": correlation_name,
                        "status": "confirmed",
                        "detail": "The provider record is linked to the local event using the adapter's stable identity, payload/type, destination, and scenario checks.",
                    }
                )
            status_codes_match = _safe_bool(correlation.get("status_codes_match"))
            if status_codes_match is False:
                divergences.append(
                    {
                        "id": "provider_local_http_status_divergence",
                        "kind": "http_status",
                        "detail": "Provider and local run recorded different HTTP status codes. They are retained as separate observations because they may describe different attempts or environments.",
                    }
                )

    if provider.get("status") == "observed":
        for record_value in _list(provider.get("records")):
            record = _dict(record_value)
            if record.get("within_receiver_query_window") is False:
                limitations.append(
                    "At least one provider timestamp falls outside the receiver evidence query window."
                )
                break

    runs = [_dict(item) for item in _list(history.get("runs"))]
    run_event_count = sum(
        1
        for run in runs
        for delivery in _list(run.get("deliveries"))
        if _dict(delivery).get("event_id") == event_id
    )
    if history.get("lookback_may_be_incomplete") is True:
        limitations.append("Local history reached its configured lookback limit; older matching runs may exist.")
    if _list(history.get("warnings")):
        limitations.append("One or more local history records could not be inspected.")
    replay_attempt = _dict(history.get("replay_attempt"))
    if replay_attempt:
        observations.append(
            {
                "id": "guarded_replay_attempt_recorded",
                "kind": "guarded_replay_state",
                "source": "hookstorm_local_history",
                "state": replay_attempt.get("state"),
                "replay_run_id": replay_attempt.get("replay_run_id"),
                "detail_code": replay_attempt.get("detail_code"),
                "detail": (
                    "A durable single-attempt reservation exists for this source run and event. "
                    "Do not start another replay automatically."
                ),
            }
        )
    if history.get("replay_attempt_history_complete") is False:
        limitations.append("Durable guarded replay-attempt state could not be inspected.")
    for run in runs:
        matching_deliveries = [
            _dict(item)
            for item in _list(run.get("deliveries"))
            if _dict(item).get("event_id") == event_id
        ]
        for delivery in matching_deliveries:
            observations.append(
                {
                    "id": "local_delivery_observed",
                    "kind": "local_reproduction",
                    "source": "hookstorm_local_history",
                    "run_id": run.get("run_id"),
                    "run_kind": run.get("kind"),
                    "passed": delivery.get("passed"),
                    "attempt_count": len(_list(delivery.get("attempts"))),
                    "detail": "HookStorm recorded a local delivery result for this event; it is a reproduction observation, not proof of production behaviour.",
                }
            )
            local_status_codes = sorted(
                {
                    attempt.get("status_code")
                    for attempt in _list(delivery.get("attempts"))
                    if isinstance(_dict(attempt).get("status_code"), int)
                    and not isinstance(_dict(attempt).get("status_code"), bool)
                }
            )
            if local_status_codes:
                observations.append(
                    {
                        "id": "local_http_status_observed",
                        "kind": "local_reproduction_http_response",
                        "source": "hookstorm_local_history",
                        "run_id": run.get("run_id"),
                        "status_codes": local_status_codes,
                        "detail": "These HTTP status codes were recorded by the local HookStorm reproduction.",
                    }
                )

    state_checks = [_dict(item) for item in idempotency_state_checks]
    failed_state_checks = [
        item for item in state_checks
        if item.get("passed") is False
    ]
    if failed_state_checks:
        observations.append(
            {
                "id": "idempotency_probe_failed",
                "kind": "business_state",
                "source": "hookstorm_idempotency_state_probe",
                "count": len(failed_state_checks),
                "stages": sorted(
                    {
                        str(item.get("stage"))
                        for item in failed_state_checks
                        if item.get("stage") is not None
                    }
                ),
                "detail": "A saved read-only business-state assertion failed. This proves the assertion did not match; it does not identify which component caused the mismatch.",
            }
        )
    passed_state_checks = [
        item for item in state_checks
        if item.get("passed") is True
    ]
    if passed_state_checks:
        observations.append(
            {
                "id": "idempotency_probe_passed",
                "kind": "business_state",
                "source": "hookstorm_idempotency_state_probe",
                "count": len(passed_state_checks),
                "detail": "Saved read-only business-state assertions passed at their recorded stages.",
            }
        )

    if contradictions:
        status = "conflicting"
    elif source_incomplete or (provider and (provider_status == "error" or provider_complete is False)):
        status = "incomplete"
    elif (
        not any(item.get("matching_record_count", 0) for item in source_summaries)
        and run_event_count == 0
        and not (
            provider.get("provider") in {"github", "shopify"}
            and provider_status == "observed"
            and provider.get("count", 0)
        )
    ):
        status = "insufficient_evidence"
        limitations.append(
            "No receiver delivery record, GitHub/Shopify delivery attempt, or matching local delivery supplied comparable delivery-level evidence. A Stripe Event alone is not delivery history."
        )
    elif not observations:
        status = "insufficient_evidence"
    else:
        status = "consistent"

    return {
        "event_id": event_id,
        "status": status,
        "summary": _STATUS_NAMES[status],
        "receiver_sources": source_summaries,
        "observations": observations[:100],
        "contradictions": contradictions[:50],
        "divergences": divergences[:50],
        "limitations": list(dict.fromkeys(limitations))[:50],
        "local_history": {
            "matching_runs": len(runs),
            "matching_event_deliveries": run_event_count,
            "lookback_may_be_incomplete": history.get("lookback_may_be_incomplete") is True,
        },
        "read_only": True,
    }


def build_root_cause_explanation(
    *,
    event_id: str,
    receiver_evidence: dict[str, object],
    provider_evidence: dict[str, object] | None,
    local_history: dict[str, object],
    consistency_report: dict[str, object],
) -> dict[str, object]:
    """Produce a deterministic explanation without promoting correlations into causes."""
    receiver = _dict(receiver_evidence)
    root = _dict(receiver.get("root_cause"))
    provider = _dict(provider_evidence)
    history = _dict(local_history)
    consistency = _dict(consistency_report)

    receiver_conflicts = [
        item for item in _list(consistency.get("contradictions"))
        if _dict(item).get("blocks_receiver_root_cause") is True
    ]
    provider_link_conflicts = [
        item for item in _list(consistency.get("contradictions"))
        if _dict(item).get("blocks_receiver_root_cause") is not True
    ]
    consistency_observations = _list(consistency.get("observations"))

    receiver_source_reports = _list(receiver.get("source_evidence"))
    receiver_integrity = _dict(receiver.get("evidence_integrity"))
    receiver_evidence_incomplete = bool(receiver_source_reports) and (
        receiver_integrity.get("complete") is not True
        or any(
            _dict(item).get("status") != "queried"
            or _dict(item).get("complete") is not True
            for item in receiver_source_reports
        )
    )

    if receiver_conflicts:
        status = "conflicted"
        headline = "Receiver sources disagree; no single root cause can be asserted."
        explanation = (
            "Complete receiver sources report different allowlisted failure codes for this event. "
            "The records must be reconciled before selecting one cause."
        )
        cause = None
    elif receiver_evidence_incomplete:
        status = "incomplete"
        headline = "Receiver evidence is incomplete; the root cause remains unconfirmed."
        explanation = (
            root.get("reason_unconfirmed")
            or "One or more selected receiver sources are incomplete, so a receiver cause cannot be confirmed safely."
        )
        cause = None
    elif root.get("confirmed") is True:
        status = "confirmed"
        code = root.get("code")
        stage = root.get("stage")
        headline = f"Receiver-side failure confirmed: {code}."
        explanation = (
            f"The structured receiver evidence explicitly records {code} at the {stage} stage. "
            "This confirms what the receiver logged for the matched event; it does not independently "
            "prove the log producer is correct or establish a wider infrastructure cause."
        )
        cause = {
            "code": code,
            "stage": stage,
            "explanation": root.get("explanation"),
            "source": root.get("source"),
            "scope": root.get("scope", "receiver_handler"),
        }
        if provider_link_conflicts:
            explanation += (
                " Provider-to-local correlation also contains an identity or fingerprint conflict, "
                "so the receiver finding is not promoted into a confirmed provider-delivery linkage."
            )
    elif consistency.get("status") == "incomplete":
        status = "incomplete"
        headline = "Evidence is incomplete; the root cause remains unconfirmed."
        explanation = (
            root.get("reason_unconfirmed")
            or "At least one selected evidence source or local history query was incomplete."
        )
        cause = None
    else:
        status = "unconfirmed"
        headline = "No receiver root cause is confirmed."
        explanation = (
            root.get("reason_unconfirmed")
            or "The available records do not meet the receiver root-cause confirmation rules."
        )
        cause = None

    confirmed_facts: list[dict[str, object]] = []
    if root.get("confirmed") is True and cause is not None:
        confirmed_facts.append(
            {
                "id": "receiver_failure_code",
                "source": cause.get("source") or "receiver_structured_log",
                "fact": f"Receiver logged allowlisted failure code {cause['code']} at stage {cause['stage']}.",
                "evidence_refs": ["receiver_evidence.root_cause"],
            }
        )

    for observation_index, observation_value in enumerate(consistency_observations):
        observation = _dict(observation_value)
        observation_ref = f"evidence_consistency.observations[{observation_index}]"
        if observation.get("id") == "provider_record_observed":
            confirmed_facts.append(
                {
                    "id": "provider_observation",
                    "source": observation.get("source"),
                    "fact": (
                        "Provider-side record was retrieved."
                        if observation.get("delivery_attempt_history_available") is not False
                        else "Stripe canonical Event was retrieved; endpoint delivery attempts are not represented."
                    ),
                    "record_count": observation.get("record_count"),
                    "provider": observation.get("provider"),
                    "evidence_refs": [observation_ref],
                }
            )
        elif observation.get("id") in {"provider_local_link_confirmed", "receiver_source_observed"}:
            confirmed_facts.append(
                {
                    "id": observation.get("id"),
                    "source": observation.get("source"),
                    "fact": observation.get("detail")
                    or f"Receiver source {observation.get('source')} returned matching records.",
                    "evidence_refs": [observation_ref],
                }
            )
        elif observation.get("id") in {"provider_http_status_observed", "local_http_status_observed"}:
            confirmed_facts.append(
                {
                    "id": observation.get("id"),
                    "source": observation.get("source"),
                    "fact": observation.get("detail"),
                    "status_codes": observation.get("status_codes"),
                    "run_id": observation.get("run_id"),
                    "evidence_refs": [observation_ref],
                }
            )
        elif observation.get("id") == "guarded_replay_attempt_recorded":
            confirmed_facts.append(
                {
                    "id": "guarded_replay_attempt_recorded",
                    "source": observation.get("source"),
                    "fact": observation.get("detail"),
                    "state": observation.get("state"),
                    "replay_run_id": observation.get("replay_run_id"),
                    "detail_code": observation.get("detail_code"),
                    "evidence_refs": [observation_ref],
                }
            )
        elif observation.get("id") in {"idempotency_probe_passed", "idempotency_probe_failed"}:
            confirmed_facts.append(
                {
                    "id": observation.get("id"),
                    "source": observation.get("source"),
                    "fact": observation.get("detail"),
                    "count": observation.get("count"),
                    "stages": observation.get("stages"),
                    "evidence_refs": [observation_ref],
                }
            )

    recommendations: list[str] = []
    if receiver_conflicts:
        recommendations.append(
            "Compare the per-source receiver records for the same event and reconcile timestamps, deployment, and failure codes."
        )
    elif status == "confirmed":
        recommendations.append(
            "Inspect the receiver component at the confirmed stage and use the recorded error code as the starting point."
        )
    elif status in {"incomplete", "unconfirmed"}:
        recommendations.append(
            "Collect a complete structured receiver record with event_id, provider, provider_delivery_id or request_id, outcome, severity, and an allowlisted error_code."
        )

    if provider_link_conflicts:
        recommendations.append(
            "Resolve provider/local identity or fingerprint mismatches before treating the provider attempt and local reproduction as the same delivery."
        )
    if _dict(history.get("replay_attempt")):
        recommendations.append(
            "Do not retry this source-run/event pair automatically. Inspect the durable replay-attempt state, saved replay run if available, receiver logs, and business state before deciding on manual recovery."
        )
    if provider.get("provider") == "stripe":
        recommendations.append(
            "Use receiver logs or a provider endpoint-specific delivery source to investigate endpoint attempts; a Stripe Event alone is not delivery history."
        )
    if any(
        _dict(delivery).get("passed") is False
        for run in _list(history.get("runs"))
        for delivery in _list(_dict(run).get("deliveries"))
        if _dict(delivery).get("event_id") == event_id
    ):
        recommendations.append(
            "Review failed local reproduction attempts separately from production-side receiver evidence."
        )
    if not recommendations:
        recommendations.append(
            "Keep the current finding scoped to the evidence boundary; do not replay until a separate guarded-replay review is completed."
        )

    return {
        "event_id": event_id,
        "status": status,
        "headline": headline,
        "explanation": explanation,
        "cause": cause,
        "confirmed_facts": confirmed_facts[:100],
        "conflicts": provider_link_conflicts + receiver_conflicts,
        "evidence_consistency": consistency.get("status"),
        "limitations": list(_list(consistency.get("limitations")))[:50],
        "recommended_next_steps": list(dict.fromkeys(recommendations))[:10],
        "scope": (
            "Receiver-handler cause is confirmed only by complete, consistent structured receiver evidence. "
            "Provider responses, Stripe Event creation, local test failures, and business-state probe results "
            "remain separate observations unless an explicit correlation contract confirms their relationship."
        ),
        "read_only": True,
    }



def build_replay_recommendation(
    *,
    event_id: str,
    local_history: dict[str, object],
    selected_run_id: str | None,
    scenario_path: str | None,
    scenario_has_idempotency_guard: bool,
    target_validation: str,
    replay_enabled: bool,
    idempotency_state_checks: list[dict[str, object]],
) -> dict[str, object]:
    """Recommend a guarded local replay only when history and safety prerequisites agree.

    This function never executes replay and never supplies business-state assertions.
    """
    history = _dict(local_history)
    runs = [_dict(item) for item in _list(history.get("runs"))]
    requirements = [
        "Supply the expected unprocessed business-state JSON.",
        "Supply a different expected processed business-state JSON.",
        "Review the preview and require the read-only pre-replay assertion to pass.",
        "Set confirm=true only after explicitly approving the event and loopback target.",
    ]
    base: dict[str, object] = {
        "event_id": event_id,
        "recommended": False,
        "eligible_for_guarded_replay": False,
        "execution_started": False,
        "requires_confirmation": True,
        "replay_enabled": replay_enabled,
        "provider_redelivery": False,
        "tool": "hookstorm_replay_with_idempotency_guard",
        "requirements": requirements,
        "boundaries": [
            "This is a recommendation only; no webhook request was sent.",
            "The guarded tool replays the selected local scenario event to its explicit loopback target; it does not ask the provider to redeliver.",
            "Pre- and post-replay business-state assertions must be supplied explicitly and must be different.",
            "The guarded replay tool still requires an explicit confirm=true after review.",
        ],
    }

    if selected_run_id is None or scenario_path is None:
        matching_sources = [
            run for run in runs
            if run.get("kind") == "source_run"
            and any(
                _dict(delivery).get("event_id") == event_id
                for delivery in _list(run.get("deliveries"))
            )
        ]
        reason = (
            "A matching local source run exists, but its saved scenario fingerprint and event link were not verified for this investigation. Supply run_id and scenario_path together."
            if matching_sources
            else "Select a specific failed source run and its scenario path before considering a replay."
        )
        return {
            **base,
            "status": "needs_context",
            "headline": "A replay candidate cannot be verified yet.",
            "summary": reason,
            "reason_codes": ["run_and_scenario_required"],
            "matching_source_runs": [run.get("run_id") for run in matching_sources[:20]],
        }

    selected = [run for run in runs if run.get("run_id") == selected_run_id]
    if len(selected) != 1:
        return {
            **base,
            "status": "blocked",
            "headline": "The selected source run is not present in the investigation history.",
            "summary": "The selected run could not be verified as part of this event investigation.",
            "reason_codes": ["selected_run_not_found"],
            "source_run_id": selected_run_id,
        }

    run = selected[0]
    if history.get("replay_attempt_history_complete") is False:
        return {
            **base,
            "status": "blocked",
            "headline": "Durable replay-attempt state could not be inspected.",
            "summary": "HookStorm cannot rule out an earlier or uncertain replay attempt for this event. Restore access to local history before considering another replay.",
            "reason_codes": ["replay_attempt_history_unavailable"],
            "source_run_id": selected_run_id,
        }
    existing_attempt = _dict(history.get("replay_attempt"))
    if existing_attempt:
        return {
            **base,
            "status": "blocked",
            "headline": "A durable replay attempt already exists for this source run and event.",
            "summary": "The earlier attempt may have completed, failed verification, or ended ambiguously. Inspect its state and the receiver's business state; HookStorm will not recommend an automatic retry.",
            "reason_codes": ["replay_attempt_already_reserved"],
            "source_run_id": selected_run_id,
            "replay_attempt": existing_attempt,
        }
    if history.get("lookback_may_be_incomplete") is True or _list(history.get("warnings")):
        return {
            **base,
            "status": "blocked",
            "headline": "Local history is incomplete; prior replay activity cannot be ruled out.",
            "summary": "Complete the local history investigation before considering another replay. A linked prior replay may be outside the current lookback or unavailable.",
            "reason_codes": ["local_history_incomplete"],
            "source_run_id": selected_run_id,
        }

    if run.get("kind") != "source_run" or run.get("correlation_run_id") is not None:
        return {
            **base,
            "status": "blocked",
            "headline": "A replay run cannot be used as the source for another replay.",
            "summary": "Select the original source run and investigate its linked replay history first.",
            "reason_codes": ["selected_run_is_replay"],
            "source_run_id": selected_run_id,
        }

    correlation = _dict(run.get("local_correlation"))
    if correlation.get("status") != "confirmed":
        return {
            **base,
            "status": "blocked",
            "headline": "The local scenario-to-delivery link is not confirmed.",
            "summary": "The saved scenario fingerprint, event identity, and local delivery link must all match before a replay can be recommended.",
            "reason_codes": ["local_correlation_not_confirmed"],
            "source_run_id": selected_run_id,
            "local_correlation": correlation.get("status", "not_verified"),
        }

    deliveries = [
        _dict(item)
        for item in _list(run.get("deliveries"))
        if _dict(item).get("event_id") == event_id
    ]
    if len(deliveries) != 1:
        return {
            **base,
            "status": "blocked",
            "headline": "The selected event does not map to one unique local delivery.",
            "summary": "Replay recommendation requires exactly one event-to-delivery match in the selected source run.",
            "reason_codes": ["local_delivery_not_unique"],
            "source_run_id": selected_run_id,
            "matching_deliveries": len(deliveries),
        }

    delivery = deliveries[0]
    if delivery.get("passed") is not False:
        return {
            **base,
            "status": "not_recommended",
            "headline": "The selected local delivery is not recorded as failed.",
            "summary": "HookStorm only recommends replay for an explicitly failed local delivery.",
            "reason_codes": ["delivery_not_failed"],
            "source_run_id": selected_run_id,
            "event_type": delivery.get("event_type"),
        }

    failed_attempt_count = sum(
        1
        for attempt in _list(delivery.get("attempts"))
        if _dict(attempt).get("passed") is False
        or _dict(attempt).get("status") == "failed"
    )
    if failed_attempt_count == 0:
        failed_attempt_count = len(_list(delivery.get("attempts")))

    linked_replays = [
        run_item
        for run_item in runs
        if run_item.get("kind") == "replay"
        and run_item.get("correlation_run_id") == selected_run_id
        and any(
            _dict(item).get("event_id") == event_id
            for item in _list(run_item.get("deliveries"))
        )
    ]
    if linked_replays:
        return {
            **base,
            "status": "blocked",
            "headline": "A replay for this event already exists in local history.",
            "summary": "Review the linked replay and its stored idempotency probes before considering any further attempt. Do not blindly replay again.",
            "reason_codes": ["prior_replay_requires_review"],
            "source_run_id": selected_run_id,
            "prior_replay_run_ids": [item.get("run_id") for item in linked_replays[:20]],
        }

    failed_post_checks = [
        _dict(item)
        for item in idempotency_state_checks
        if _dict(item).get("event_id") == event_id
        and _dict(item).get("stage") == "after_replay"
        and _dict(item).get("passed") is False
    ]
    if failed_post_checks:
        return {
            **base,
            "status": "blocked",
            "headline": "A previous post-replay business-state assertion failed.",
            "summary": "The business state after a prior replay did not match its expected result. Reconcile that state before considering another attempt.",
            "reason_codes": ["post_replay_state_unverified"],
            "source_run_id": selected_run_id,
        }

    if target_validation != "loopback":
        return {
            **base,
            "status": "blocked",
            "headline": "The historical target does not satisfy the loopback replay boundary.",
            "summary": "The current guarded MCP replay tool accepts loopback targets only. No remote or production destination will be recommended.",
            "reason_codes": ["target_not_loopback"],
            "source_run_id": selected_run_id,
            "target_validation": target_validation,
        }

    if not scenario_has_idempotency_guard:
        return {
            **base,
            "status": "blocked",
            "headline": "The selected scenario has no read-only idempotency verification.",
            "summary": "Add a safe verify endpoint with environment-backed authentication and explicit before/after state assertions before replay can be considered.",
            "reason_codes": ["idempotency_guard_missing"],
            "source_run_id": selected_run_id,
            "scenario_path": scenario_path,
        }

    context = {
        "source_run_id": selected_run_id,
        "scenario_path": scenario_path,
        "event_id": event_id,
        "event_type": delivery.get("event_type"),
        "target": run.get("target"),
        "failed_attempt_count": failed_attempt_count,
        "scenario_fingerprint_verified": True,
        "local_delivery_link_verified": True,
        "loopback_target_verified": True,
        "idempotency_guard_available": True,
    }
    if not replay_enabled:
        return {
            **base,
            "status": "preview_only",
            "headline": "A guarded replay candidate exists, but execution is disabled.",
            "summary": "You can review the guarded replay prerequisites, but the server will not send a webhook request while replay is disabled.",
            "recommended": True,
            "reason_codes": ["failed_local_delivery", "guarded_replay_disabled"],
            "context": context,
            "requirements": requirements,
        }

    return {
        **base,
        "status": "ready_for_review",
        "headline": "A guarded local replay is eligible for explicit review.",
        "summary": "The selected event is a uniquely linked failed local delivery, the scenario fingerprint matches, the target is loopback, and the scenario provides a read-only idempotency guard. This is not approval to execute.",
        "recommended": True,
        "eligible_for_guarded_replay": True,
        "reason_codes": ["failed_local_delivery", "verified_local_link", "loopback_target", "idempotency_guard_available"],
        "context": context,
    }


def build_unified_investigation_report(
    *,
    event_id: str,
    receiver_evidence: dict[str, object],
    provider_evidence: dict[str, object] | None,
    local_history: dict[str, object],
    consistency_report: dict[str, object],
    root_cause_explanation: dict[str, object],
    replay_recommendation: dict[str, object],
    timeline: list[dict[str, object]],
    timeline_truncated: bool,
    query_window: dict[str, object],
    proof_boundaries: dict[str, object],
    investigation_template: str | None = None,
) -> dict[str, object]:
    """Build a bounded, versioned incident summary from existing deterministic evidence.

    This is a presentation layer only: it does not infer new causes, alter source
    evidence, execute replay, or expose payloads, headers, response bodies, or secrets.
    """
    from hookstorm.investigation_playbooks import build_investigation_playbook

    receiver = _dict(receiver_evidence)
    receiver_integrity = _dict(receiver.get("evidence_integrity"))
    provider = _dict(provider_evidence)
    history = _dict(local_history)
    consistency = _dict(consistency_report)
    root = _dict(root_cause_explanation)
    replay = _dict(replay_recommendation)
    playbook = build_investigation_playbook(investigation_template)
    provider_attempts = _list(provider.get("records"))

    status = root.get("status")
    if status not in {"confirmed", "conflicted", "incomplete"}:
        if consistency.get("status") == "insufficient_evidence":
            status = "insufficient_evidence"
        elif consistency.get("status") == "conflicting":
            status = "conflicted"
        elif consistency.get("status") == "incomplete":
            status = "incomplete"
        else:
            status = "unconfirmed"

    source_summaries = [
        {
            "source": _dict(item).get("source"),
            "status": _dict(item).get("status"),
            "complete": _dict(item).get("complete") is True,
            "matching_record_count": (
                _dict(item).get("matching_record_count")
                if isinstance(_dict(item).get("matching_record_count"), int)
                and not isinstance(_dict(item).get("matching_record_count"), bool)
                else 0
            ),
        }
        for item in _list(consistency.get("receiver_sources"))
    ]
    provider_summary = None
    if provider:
        provider_summary = {
            "source": provider.get("source"),
            "provider": provider.get("provider"),
            "status": provider.get("status"),
            "record_count": (
                provider.get("count")
                if isinstance(provider.get("count"), int)
                and not isinstance(provider.get("count"), bool)
                else len(provider_attempts)
            ),
            "delivery_attempt_history_available": provider.get(
                "delivery_attempt_history_available"
            ),
        }

    contradictions = [
        _dict(item) for item in _list(consistency.get("contradictions"))
    ][:50]
    divergences = [
        _dict(item) for item in _list(consistency.get("divergences"))
    ][:50]
    limitations = list(dict.fromkeys(
        str(item)
        for item in (
            _list(consistency.get("limitations"))
            + _list(root.get("limitations"))
        )
        if isinstance(item, str) and item
    ))[:50]
    if timeline_truncated:
        limitations.append(
            "The combined timeline was capped at 400 entries; older or additional entries may be omitted."
        )

    # Keep unknowns separate from contradictions: an unavailable source is not
    # evidence that the corresponding event or delivery did not happen.
    unknowns: list[dict[str, object]] = []
    if status != "confirmed" or receiver_integrity.get("complete") is False:
        unknowns.append(
            {
                "id": "receiver_cause",
                "detail": "A receiver-side cause cannot be established from a complete receiver evidence set.",
                "evidence_refs": ["receiver_evidence.evidence_integrity"],
            }
        )
    if not provider:
        unknowns.append(
            {
                "id": "provider_delivery",
                "detail": "Provider-side delivery observations were not available in this investigation.",
                "evidence_refs": ["provider_evidence"],
            }
        )
    elif (
        provider.get("status") != "observed"
        or provider.get("complete") is not True
        or provider.get("identity_match") is not True
    ):
        unknowns.append(
            {
                "id": "provider_delivery",
                "detail": "Provider-side delivery observations are incomplete or do not establish the requested delivery.",
                "evidence_refs": ["provider_evidence"],
            }
        )
    elif provider.get("delivery_attempt_history_available") is False:
        unknowns.append(
            {
                "id": "provider_delivery_attempts",
                "detail": "The provider source confirms a record but does not expose delivery-attempt history.",
                "evidence_refs": ["provider_evidence"],
            }
        )
    if history.get("lookback_may_be_incomplete") is True:
        unknowns.append(
            {
                "id": "local_history",
                "detail": "The local history lookback may omit older matching runs.",
                "evidence_refs": ["local_history"],
            }
        )
    if timeline_truncated:
        unknowns.append(
            {
                "id": "timeline_completeness",
                "detail": "The timeline is capped; additional observations may be omitted.",
                "evidence_refs": ["timeline"],
            }
        )

    findings: list[dict[str, object]] = []
    cause = _dict(root.get("cause"))
    if status == "confirmed" and cause:
        findings.append(
            {
                "id": "receiver_root_cause",
                "category": "receiver_failure",
                "status": "confirmed",
                "title": "Receiver-side failure code confirmed",
                "detail": (
                    f"Structured receiver evidence records {cause.get('code')} "
                    f"at the {cause.get('stage')} stage."
                ),
                "evidence_refs": ["receiver_evidence.root_cause"],
            }
        )
    elif status == "conflicted":
        findings.append(
            {
                "id": "receiver_cause_conflicted",
                "category": "evidence_conflict",
                "status": "conflicted",
                "title": "Evidence does not support one unambiguous cause",
                "detail": root.get("explanation")
                or "Conflicting evidence prevents a single cause from being asserted.",
                "evidence_refs": (
                    ["evidence_consistency.contradictions[0]"]
                    if contradictions
                    else ["evidence_consistency"]
                ),
            }
        )
    elif status in {"incomplete", "insufficient_evidence", "unconfirmed"}:
        findings.append(
            {
                "id": "receiver_cause_unconfirmed",
                "category": "evidence_gap",
                "status": status,
                "title": "Receiver root cause is not confirmed",
                "detail": root.get("explanation")
                or "The available evidence does not meet the receiver-cause confirmation rules.",
                "evidence_refs": ["receiver_evidence.evidence_integrity"],
            }
        )

    for contradiction_index, item in enumerate(contradictions):
        item_id = item.get("id")
        findings.append(
            {
                "id": f"contradiction:{item_id}" if isinstance(item_id, str) else "evidence_contradiction",
                "category": "evidence_conflict",
                "status": "conflicted",
                "title": "Evidence relationship conflict",
                "detail": item.get("detail") or "Comparable evidence contains a contradiction.",
                "evidence_refs": [f"evidence_consistency.contradictions[{contradiction_index}]"],
            }
        )
    for divergence_index, item in enumerate(divergences):
        findings.append(
            {
                "id": f"divergence:{item.get('id', 'http_status')}",
                "category": "observation_divergence",
                "status": "observed",
                "title": "Separate attempts report different outcomes",
                "detail": item.get("detail")
                or "The observations differ and are retained separately.",
                "evidence_refs": [f"evidence_consistency.divergences[{divergence_index}]"],
            }
        )

    for observation_index, item in enumerate(_list(consistency.get("observations"))[:100]):
        observation = _dict(item)
        observation_id = observation.get("id")
        if observation_id in {
            "provider_record_observed",
            "provider_local_link_confirmed",
            "provider_local_link_not_confirmed",
            "guarded_replay_attempt_recorded",
            "idempotency_probe_passed",
            "idempotency_probe_failed",
            "local_delivery_observed",
        }:
            findings.append(
                {
                    "id": f"observation:{observation_id}",
                    "category": observation.get("kind") or "evidence_observation",
                    "status": "observed",
                    "title": {
                        "provider_record_observed": "Provider-side record retrieved",
                        "provider_local_link_confirmed": "Provider record linked to local evidence",
                        "provider_local_link_not_confirmed": "Provider-to-local link is not confirmed",
                        "guarded_replay_attempt_recorded": "Guarded replay attempt is recorded",
                        "idempotency_probe_passed": "Business-state assertion passed",
                        "idempotency_probe_failed": "Business-state assertion did not match",
                        "local_delivery_observed": "Local reproduction is recorded",
                    }.get(observation_id, "Evidence observation"),
                    "detail": observation.get("detail")
                    or "A structured observation is available in the detailed evidence sections.",
                    "evidence_refs": [f"evidence_consistency.observations[{observation_index}]"],
                }
            )

    for source_index, source in enumerate(source_summaries):
        if source["status"] != "queried" or source["complete"] is not True:
            findings.append(
                {
                    "id": f"source:{source.get('source', 'unknown')}:incomplete",
                    "category": "evidence_gap",
                    "status": "incomplete",
                    "title": "Receiver evidence source is incomplete",
                    "detail": (
                        f"{source.get('source') or 'A selected source'} did not return a complete, "
                        "successful evidence set."
                    ),
                    "evidence_refs": [f"receiver_evidence.source_evidence[{source_index}]"],
                }
            )

    if not findings:
        findings.append(
            {
                "id": "evidence_observed",
                "category": "evidence_summary",
                "status": "observed",
                "title": "Investigation evidence collected",
                "detail": "Review the source observations and limitations before drawing a conclusion.",
                "evidence_refs": ["receiver_evidence", "local_history", "timeline"],
            }
        )

    replay_attempt = _dict(history.get("replay_attempt"))
    replay_status = replay.get("status", "not_evaluated")
    replay_summary = {
        "status": replay_status,
        "eligible_for_guarded_replay": replay.get("eligible_for_guarded_replay") is True,
        "execution_started": False,
        "requires_confirmation": True,
        "provider_redelivery": False,
        "reason_codes": [
            item for item in _list(replay.get("reason_codes"))
            if isinstance(item, str)
        ][:20],
        "attempt_state": replay_attempt.get("state"),
    }

    recommended_steps = [
        item for item in _list(root.get("recommended_next_steps"))
        if isinstance(item, str) and item
    ][:10]
    if not recommended_steps:
        recommended_steps = [
            "Review the detailed receiver, provider, and local-history observations.",
            "Resolve the listed evidence gaps before treating this finding as a confirmed root cause.",
        ]

    return {
        "schema_version": 1,
        "event_id": event_id,
        "status": status,
        "headline": root.get("headline")
        or "Webhook investigation assembled from available evidence.",
        "summary": root.get("explanation")
        or "This report summarizes the selected evidence without inferring beyond its proof boundaries.",
        "root_cause": {
            "status": status,
            "cause": cause or None,
            "confirmed_facts": [
                _dict(item) for item in _list(root.get("confirmed_facts"))
            ][:50],
            "conflicts": contradictions,
        },
        "findings": findings[:100],
        "unknowns": unknowns[:50],
        "investigation_playbook": playbook,
        "evidence": {
            "consistency_status": consistency.get("status", "insufficient_evidence"),
            "receiver_integrity": {
                "complete": receiver_integrity.get("complete") is True,
                "source_count": len(_list(receiver.get("source_evidence"))),
            },
            "receiver_sources": source_summaries,
            "provider": provider_summary,
            "contradiction_count": len(contradictions),
            "divergence_count": len(divergences),
            "local_history": {
                "matching_runs": history.get("matching_runs", 0),
                "matching_event_deliveries": _dict(consistency.get("local_history")).get(
                    "matching_event_deliveries", 0
                ),
                "lookback_may_be_incomplete": history.get("lookback_may_be_incomplete") is True,
                "warnings_present": bool(_list(history.get("warnings"))),
            },
        },
        "timeline": {
            "entry_count": len(timeline),
            "truncated": timeline_truncated is True,
            "query_window": {
                key: query_window.get(key)
                for key in ("start", "end", "max_hours", "limit_per_source")
            },
        },
        "replay": replay_summary,
        "actions": {
            "recommended_next_steps": recommended_steps,
            "blocked": [
                {
                    "id": "automatic_replay",
                    "reason": (
                        "This report is read-only. A separate guarded replay call requires "
                        "its own preflight, explicit operator confirmation, and idempotency assertions."
                    ),
                },
                {
                    "id": "provider_redelivery",
                    "reason": "Provider adapters in this investigation are read-only and never request redelivery.",
                },
            ],
        },
        "proof_boundaries": {
            "receiver_root_cause": root.get("scope"),
            "provider_evidence": proof_boundaries.get("provider_evidence"),
            "local_run_link": proof_boundaries.get("local_run_link"),
            "provider_delivery_logs": proof_boundaries.get("provider_delivery_logs"),
            "state_checks": proof_boundaries.get("state_checks"),
        },
        "limitations": limitations,
        "read_only": True,
    }
