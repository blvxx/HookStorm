"""Provider and receiver evidence correlation for local MCP investigations."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit, urlunsplit

from hookstorm.config import scenario_fingerprint
from hookstorm.mcp_diagnostics import _diagnose_delivery
from hookstorm.providers import canonical_json_fingerprint
from hookstorm.safety import validate_target


def _validate_replay_target(target: str) -> str:
    if not isinstance(target, str) or not target.strip():
        raise ValueError("target must be supplied explicitly for every replay")
    parsed = urlsplit(target.strip())
    if parsed.query:
        raise ValueError(
            "MCP replay targets must not contain query strings; use environment-backed "
            "credentials in the receiver instead"
        )
    if parsed.username or parsed.password or parsed.fragment:
        raise ValueError(
            "MCP replay targets must not contain embedded credentials or URL fragments"
        )
    # The MCP replay tool intentionally keeps the same loopback-only default as HookStorm.
    return validate_target(target)


def _target_matches_history(target: str, historical_target: str) -> bool:
    return target == historical_target


def _normalized_target(value: str | None) -> str | None:
    """Normalize a target for comparison without retaining query strings."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = urlsplit(value)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            return None
        if parsed.username or parsed.password:
            return None
        hostname = parsed.hostname.encode("idna").decode("ascii").lower()
        port = parsed.port
    except (UnicodeError, ValueError):
        return None
    netloc = f"[{hostname}]" if ":" in hostname else hostname
    if port is not None and not (
        (parsed.scheme.lower() == "http" and port == 80)
        or (parsed.scheme.lower() == "https" and port == 443)
    ):
        netloc = f"{netloc}:{port}"
    return urlunsplit((parsed.scheme.lower(), netloc, parsed.path, "", ""))


def _correlate_github_delivery(
    external: dict[str, Any],
    run: dict[str, Any],
    scenario: dict[str, Any],
) -> dict[str, Any]:
    """Join provider evidence to one local run only when stable evidence agrees."""
    request = external.get("request", {})
    request_headers = request.get("headers", {})
    provider_guid = external.get("guid")
    header_guid = request_headers.get("x-github-delivery")
    provider_identifiers_match = (
        provider_guid is None
        or header_guid is None
        or provider_guid == header_guid
    )
    payload_fingerprint = request.get("payload_sha256")
    provider_event = request_headers.get("x-github-event")
    provider_action = external.get("action")
    provider_event_type = (
        f"{provider_event}.{provider_action}"
        if provider_event and provider_action
        else provider_event
    )

    exact_id_events = [
        event
        for event in scenario.get("events", [])
        if provider_identifiers_match
        and provider_guid is not None
        and event.get("event_id") == provider_guid
    ]
    payload_events = []
    if isinstance(payload_fingerprint, str):
        for event in scenario.get("events", []):
            try:
                event_fingerprint, _ = canonical_json_fingerprint(event.get("payload", {}))
            except ValueError:
                continue
            type_matches = (
                provider_event_type is None
                or event.get("id") == provider_event_type
                or event.get("id") == provider_event
            )
            if event_fingerprint == payload_fingerprint and type_matches:
                payload_events.append(event)

    candidates = exact_id_events if exact_id_events else payload_events
    event = candidates[0] if len(candidates) == 1 else None
    scenario_matches = (
        run.get("scenario") == scenario.get("name")
        and isinstance(run.get("scenario_fingerprint"), str)
        and run.get("scenario_fingerprint") == scenario_fingerprint(scenario)
    )
    event_id_matches_provider = bool(
        event is not None
        and provider_identifiers_match
        and provider_guid is not None
        and event.get("event_id") == provider_guid
    )
    payload_matches = None
    event_type_matches = None
    local_delivery = None
    if event is not None:
        try:
            event_fingerprint, _ = canonical_json_fingerprint(event.get("payload", {}))
            payload_matches = (
                isinstance(payload_fingerprint, str)
                and event_fingerprint == payload_fingerprint
            )
        except ValueError:
            payload_matches = False
        event_type_matches = (
            provider_event_type is None
            or event.get("id") == provider_event_type
            or event.get("id") == provider_event
        )
        local_matches = [
            item
            for item in run.get("deliveries", [])
            if item.get("event_id") == event.get("event_id")
            and item.get("event_type") == event.get("id")
        ]
        if len(local_matches) == 1:
            local_delivery = local_matches[0]

    provider_target = _normalized_target(request.get("target"))
    local_target = _normalized_target(run.get("target"))
    target_matches = (
        provider_target == local_target
        if provider_target is not None and local_target is not None
        else None
    )
    local_attempts = local_delivery.get("attempts", []) if local_delivery else []
    latest_attempt = local_attempts[-1] if local_attempts else {}
    local_status = latest_attempt.get("status_code")
    provider_status = external.get("status_code")
    status_codes_match = (
        local_status == provider_status
        if isinstance(local_status, int) and isinstance(provider_status, int)
        else None
    )

    confirmed_correlation = bool(
        event is not None
        and local_delivery is not None
        and scenario_matches
        and event_id_matches_provider
        and payload_matches is True
        and event_type_matches is True
        and target_matches is True
        and provider_identifiers_match
    )
    if confirmed_correlation:
        correlation_status = "confirmed"
    elif event is not None or local_delivery is not None or payload_events:
        correlation_status = "partial"
    else:
        correlation_status = "unmatched"

    confirmed_facts = []
    if isinstance(provider_status, int):
        confirmed_facts.append(
            {
                "source": "github_webhook_delivery_api",
                "fact": "GitHub recorded an HTTP response status for this delivery",
                "status_code": provider_status,
                "delivered_at": external.get("delivered_at"),
            }
        )
    if isinstance(local_status, int):
        confirmed_facts.append(
            {
                "source": "hookstorm_local_history",
                "fact": "HookStorm recorded this HTTP status for the matched local event",
                "status_code": local_status,
                "run_id": run.get("run_id"),
                "event_id": event.get("event_id") if event else None,
            }
        )

    injected_fault = latest_attempt.get("injected_fault")
    local_fault_injection = {
        "confirmed": bool(injected_fault),
        "value": (
            "HookStorm recorded an explicitly configured client-side fault: "
            f"{injected_fault}."
            if injected_fault
            else None
        ),
        "source": "hookstorm_local_history" if injected_fault else None,
        "scope": "local_hookstorm_reproduction",
    }

    replay_target = run.get("target", "")
    try:
        _validate_replay_target(replay_target)
        loopback_target = True
    except (TypeError, ValueError):
        loopback_target = False

    replay_candidate = bool(
        confirmed_correlation
        and event_id_matches_provider
        and local_delivery is not None
        and not local_delivery.get("passed")
        and loopback_target
    )
    return {
        "status": correlation_status,
        "match_basis": (
            "provider_delivery_guid"
            if event_id_matches_provider
            else "canonical_payload_sha256_and_event_type"
            if event is not None and payload_matches is True
            else None
        ),
        "scenario_matches_recorded_fingerprint": scenario_matches,
        "provider_event_guid_matches_local_event_id": event_id_matches_provider,
        "provider_guid_matches_request_header": provider_identifiers_match,
        "payload_fingerprint_matches": payload_matches,
        "event_type_matches": event_type_matches,
        "provider_event_type": provider_event_type,
        "local_event": (
            {
                "event_id": event.get("event_id"),
                "event_type": event.get("id"),
                "passed": bool(local_delivery.get("passed")),
                "attempt_count": len(local_attempts),
                "last_status_code": local_status,
                "diagnosis": (
                    _diagnose_delivery(local_delivery)
                    if not local_delivery.get("passed")
                    else None
                ),
            }
            if event is not None and local_delivery is not None
            else None
        ),
        "target_matches": target_matches,
        "status_codes_match": status_codes_match,
        "confirmed_facts": confirmed_facts,
        "root_cause": {
            "confirmed": False,
            "value": None,
            "source": None,
            "scope": "provider_receiver",
            "boundary": (
                "The provider delivery record and local reproduction establish observed outcomes, "
                "not the receiver's internal failure. A provider HTTP status, even when it matches "
                "a local test status, does not prove a signature, database, queue, or business-logic defect."
            ),
        },
        "local_fault_injection": local_fault_injection,
        "replay_readiness": {
            "eligible_for_guarded_replay": replay_candidate,
            "target_is_loopback": loopback_target,
            "requires_server_opt_in": "HOOKSTORM_MCP_ENABLE_REPLAY=1",
            "requires_per_call_confirmation": True,
            "preserves_event_id_and_run_correlation": True,
            "idempotency_status": "requires_pre_and_post_state_probes",
            "guarded_tool": "hookstorm_replay_with_idempotency_guard",
            "note": (
                "Correlation does not prove receiver-side idempotency. The guarded replay tool "
                "requires a read-only precondition and postcondition from the scenario's verify endpoint. "
                "Provider redelivery is not triggered by this read-only adapter."
            ),
        },
        "limitations": [
            "A confirmed match requires the original scenario fingerprint and canonical payload fingerprint to match.",
            "Payload fingerprints are used for comparison; payload values are never returned.",
            "Provider delivery metadata does not expose the receiver's internal logs or prove its root cause.",
        ],
    }


def _correlate_stripe_event(
    external: dict[str, Any],
    run: dict[str, Any],
    scenario: dict[str, Any],
) -> dict[str, Any]:
    """Match a canonical Stripe event to local test data without calling it a delivery match."""
    scenario_matches = (
        run.get("scenario") == scenario.get("name")
        and isinstance(run.get("scenario_fingerprint"), str)
        and run.get("scenario_fingerprint") == scenario_fingerprint(scenario)
    )
    event_id = external.get("event_id")
    event_type = external.get("event_type")
    event_hash = external.get("payload", {}).get("sha256")
    event_candidates = [
        item
        for item in scenario.get("events", [])
        if item.get("event_id") == event_id
    ]
    if len(event_candidates) == 1:
        event = event_candidates[0]
    elif not event_candidates and isinstance(event_hash, str):
        matches = []
        for item in scenario.get("events", []):
            try:
                fingerprint, _ = canonical_json_fingerprint(item.get("payload", {}))
            except ValueError:
                continue
            if fingerprint == event_hash and item.get("id") == event_type:
                matches.append(item)
        event = matches[0] if len(matches) == 1 else None
    else:
        event = None

    payload_matches = None
    event_type_matches = None
    local_delivery = None
    if event is not None:
        try:
            fingerprint, _ = canonical_json_fingerprint(event.get("payload", {}))
            payload_matches = fingerprint == event_hash
        except ValueError:
            payload_matches = False
        event_type_matches = event.get("id") == event_type
        local_matches = [
            item
            for item in run.get("deliveries", [])
            if item.get("event_id") == event.get("event_id")
            and item.get("event_type") == event.get("id")
        ]
        if len(local_matches) == 1:
            local_delivery = local_matches[0]

    id_matches = bool(event is not None and event.get("event_id") == event_id)
    confirmed = bool(
        scenario_matches
        and event is not None
        and local_delivery is not None
        and id_matches
        and payload_matches is True
        and event_type_matches is True
    )
    return {
        "status": "confirmed" if confirmed else "partial" if event is not None else "unmatched",
        "match_basis": (
            "stripe_event_id_and_payload_sha256"
            if id_matches and payload_matches is True
            else "payload_sha256_and_event_type"
            if payload_matches is True and event_type_matches is True
            else None
        ),
        "scenario_matches_recorded_fingerprint": scenario_matches,
        "stripe_event_id_matches_local_event_id": id_matches,
        "payload_fingerprint_matches": payload_matches,
        "event_type_matches": event_type_matches,
        "local_event": (
            {
                "event_id": event.get("event_id"),
                "event_type": event.get("id"),
                "passed": bool(local_delivery.get("passed")),
                "attempt_count": len(local_delivery.get("attempts", [])),
                "diagnosis": (
                    _diagnose_delivery(local_delivery)
                    if not local_delivery.get("passed")
                    else None
                ),
            }
            if event is not None and local_delivery is not None
            else None
        ),
        "delivery_attempt_correlation": "not_available_from_stripe_events_api",
        "root_cause": {
            "confirmed": False,
            "value": None,
            "boundary": (
                "The Stripe Events API confirms event identity and content, not whether a "
                "specific endpoint delivery failed or why the receiver behaved as it did."
            ),
        },
    }


def _correlate_shopify_delivery(
    external: dict[str, Any],
    run: dict[str, Any],
    scenario: dict[str, Any],
) -> dict[str, Any]:
    """Match one Shopify CLI log entry to one local run using only stable evidence."""
    scenario_matches = (
        run.get("scenario") == scenario.get("name")
        and isinstance(run.get("scenario_fingerprint"), str)
        and run.get("scenario_fingerprint") == scenario_fingerprint(scenario)
    )
    external_event_id = external.get("event_id")
    external_hash = external.get("payload_sha256")
    external_topic = external.get("topic")
    external_target = _normalized_target(external.get("target"))
    candidates = [
        item
        for item in scenario.get("events", [])
        if external_event_id is not None and item.get("event_id") == external_event_id
    ]
    match_basis = "shopify_event_id" if len(candidates) == 1 else None
    if len(candidates) != 1 and isinstance(external_hash, str):
        payload_matches = []
        for item in scenario.get("events", []):
            try:
                fingerprint, _ = canonical_json_fingerprint(item.get("payload", {}))
            except ValueError:
                continue
            topic_matches = (
                external_topic is None
                or item.get("id") == external_topic
            )
            if fingerprint == external_hash and topic_matches:
                payload_matches.append(item)
        candidates = payload_matches
        if len(candidates) == 1:
            match_basis = "payload_sha256_and_topic"

    event = candidates[0] if len(candidates) == 1 else None
    local_delivery = None
    payload_matches = None
    topic_matches = None
    id_matches = False
    target_matches = None
    if event is not None:
        id_matches = (
            external_event_id is not None
            and event.get("event_id") == external_event_id
        )
        try:
            fingerprint, _ = canonical_json_fingerprint(event.get("payload", {}))
            payload_matches = isinstance(external_hash, str) and fingerprint == external_hash
        except ValueError:
            payload_matches = False
        topic_matches = external_topic is None or event.get("id") == external_topic
        matches = [
            item
            for item in run.get("deliveries", [])
            if item.get("event_id") == event.get("event_id")
            and item.get("event_type") == event.get("id")
        ]
        if len(matches) == 1:
            local_delivery = matches[0]
        local_target = _normalized_target(run.get("target"))
        target_matches = (
            external_target == local_target
            if external_target is not None and local_target is not None
            else None
        )

    confirmed = bool(
        scenario_matches
        and event is not None
        and local_delivery is not None
        and id_matches
        and payload_matches is True
        and topic_matches is True
        and target_matches is True
    )
    if confirmed:
        status = "confirmed"
    elif event is not None:
        status = "partial"
    else:
        status = "unmatched"
    provider_status = external.get("status_code")
    local_attempts = local_delivery.get("attempts", []) if local_delivery is not None else []
    local_latest_status = (
        local_attempts[-1].get("status_code")
        if local_attempts
        else None
    )
    status_codes_match = (
        provider_status == local_latest_status
        if isinstance(provider_status, int)
        and not isinstance(provider_status, bool)
        and isinstance(local_latest_status, int)
        and not isinstance(local_latest_status, bool)
        else None
    )
    return {
        "status": status,
        "match_basis": match_basis,
        "scenario_matches_recorded_fingerprint": scenario_matches,
        "shopify_event_id_matches_local_event_id": id_matches,
        "payload_fingerprint_matches": payload_matches,
        "topic_matches": topic_matches,
        "target_matches": target_matches,
        "provider_status_code": provider_status,
        "local_status_code": local_latest_status,
        "status_codes_match": status_codes_match,
        "local_event": (
            {
                "event_id": event.get("event_id"),
                "event_type": event.get("id"),
                "passed": bool(local_delivery.get("passed")),
                "attempt_count": len(local_delivery.get("attempts", [])),
                "diagnosis": (
                    _diagnose_delivery(local_delivery)
                    if not local_delivery.get("passed")
                    else None
                ),
            }
            if event is not None and local_delivery is not None
            else None
        ),
        "root_cause": {
            "confirmed": False,
            "value": None,
            "boundary": (
                "A Shopify webhook log status is an observed delivery outcome. It does not "
                "establish the internal application failure or whether a business effect committed."
            ),
        },
        "replay_readiness": {
            "eligible_for_guarded_replay": bool(
                confirmed
                and local_delivery is not None
                and not local_delivery.get("passed")
            ),
            "idempotency_status": "requires_pre_and_post_state_probes",
            "guarded_tool": "hookstorm_replay_with_idempotency_guard",
            "provider_redelivery_performed": False,
        },
    }


def _receiver_evidence_local_correlation(
    event_id: str,
    run: dict[str, Any],
    scenario: dict[str, Any],
) -> dict[str, Any]:
    """Confirm only the local run link, independently from receiver root-cause evidence."""
    scenario_matches = (
        run.get("scenario") == scenario.get("name")
        and isinstance(run.get("scenario_fingerprint"), str)
        and run.get("scenario_fingerprint") == scenario_fingerprint(scenario)
    )
    events = [
        item for item in scenario.get("events", [])
        if item.get("event_id") == event_id
    ]
    deliveries = [
        item for item in run.get("deliveries", [])
        if item.get("event_id") == event_id
    ]
    unique_link = (
        scenario_matches
        and len(events) == 1
        and len(deliveries) == 1
        and deliveries[0].get("event_type") == events[0].get("id")
    )
    return {
        "status": (
            "confirmed"
            if unique_link
            else "partial"
            if events or deliveries
            else "unmatched"
        ),
        "scenario_matches_recorded_fingerprint": scenario_matches,
        "scenario_event_found": len(events) == 1,
        "local_delivery_found": len(deliveries) == 1,
        "run_id": run.get("run_id"),
        "event_id": event_id,
        "local_event": (
            {
                "event_type": events[0].get("id"),
                "passed": bool(deliveries[0].get("passed")),
                "attempt_count": len(deliveries[0].get("attempts", [])),
                "diagnosis": (
                    _diagnose_delivery(deliveries[0])
                    if not deliveries[0].get("passed")
                    else None
                ),
            }
            if unique_link
            else None
        ),
        "note": (
            "The local run link is confirmed only when the saved scenario fingerprint, "
            "event identity, and local delivery type all agree."
        ),
    }
