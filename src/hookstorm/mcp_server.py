"""Local MCP tools for inspecting and safely replaying HookStorm deliveries."""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from hookstorm import __version__
from hookstorm.config import load_scenario, scenario_fingerprint
from hookstorm.evidence_sources import (
    DatadogEvidenceSource,
    EvidenceQuery,
    JsonlEvidenceSource,
    LokiEvidenceSource,
    OtlpJsonEvidenceSource,
    parse_rfc3339_timestamp_ns,
    validate_evidence_query,
)
from hookstorm.history import (
    HistoryError,
    claim_replay_attempt,
    find_linked_replay_runs,
    get_replay_attempt,
    get_run,
    list_runs,
    save_run,
    update_replay_attempt,
)
from hookstorm.investigation_analysis import (
    build_evidence_consistency_report,
    build_replay_recommendation,
    build_root_cause_explanation,
    build_unified_investigation_report,
)
from hookstorm.providers import (
    GitHubWebhookAdapter,
    ProviderSourceError,
    ShopifyAppLogsAdapter,
    StripeEventAdapter,
    canonical_json_fingerprint,
)
from hookstorm.receiver_evidence import (
    ReceiverEvidenceError,
    _build_evidence_report,
    inspect_receiver_evidence,
)
from hookstorm.runner import probe_business_state, run_scenario
from hookstorm.safety import validate_target

_MAX_SCENARIO_FILE_BYTES = 2 * 1024 * 1024
_MAX_SCENARIO_LIST_ITEMS = 100

_LOCAL_INVESTIGATION_HANDLERS: dict[int, Any] = {}


def get_local_investigation_handler(server: Any) -> Any:
    """Return the read-only investigation callback registered on a local MCP server."""
    handler = _LOCAL_INVESTIGATION_HANDLERS.get(id(server))
    if handler is None:
        raise RuntimeError("The local MCP server did not register its investigation handler")
    return handler



def _enabled(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def _auto_select_receiver_sources(
    requested: list[str],
    *,
    evidence_path: str | None,
    otel_evidence_path: str | None,
    environment: dict[str, str] | None = None,
) -> tuple[list[str], dict[str, Any]]:
    """Select only receiver sources whose paths or complete configuration were supplied."""
    env = os.environ if environment is None else environment
    if requested != ["auto"]:
        return list(requested), {
            "mode": "explicit",
            "requested": list(requested),
            "selected": list(requested),
            "skipped": [],
        }

    selected: list[str] = []
    skipped: list[dict[str, str]] = []

    if evidence_path:
        selected.append("jsonl")
    else:
        skipped.append({"source": "jsonl", "reason": "No evidence_path was supplied."})

    if otel_evidence_path:
        selected.append("otel")
    else:
        skipped.append({"source": "otel", "reason": "No otel_evidence_path was supplied."})

    loki_url = bool(env.get("HOOKSTORM_LOKI_URL", "").strip())
    loki_selector = bool(env.get("HOOKSTORM_LOKI_SELECTOR", "").strip())
    if loki_url and loki_selector:
        selected.append("loki")
    else:
        missing = []
        if not loki_url:
            missing.append("HOOKSTORM_LOKI_URL")
        if not loki_selector:
            missing.append("HOOKSTORM_LOKI_SELECTOR")
        skipped.append({
            "source": "loki",
            "reason": "Missing required configuration: " + ", ".join(missing) + ".",
        })

    datadog_api_key = bool(env.get("HOOKSTORM_DATADOG_API_KEY", "").strip())
    datadog_app_key = bool(env.get("HOOKSTORM_DATADOG_APP_KEY", "").strip())
    if datadog_api_key and datadog_app_key:
        selected.append("datadog")
    else:
        missing = []
        if not datadog_api_key:
            missing.append("HOOKSTORM_DATADOG_API_KEY")
        if not datadog_app_key:
            missing.append("HOOKSTORM_DATADOG_APP_KEY")
        skipped.append({
            "source": "datadog",
            "reason": "Missing required configuration: " + ", ".join(missing) + ".",
        })

    return selected, {
        "mode": "auto",
        "requested": ["auto"],
        "selected": selected,
        "skipped": skipped,
        "status": "selected" if selected else "no_configured_sources",
    }


def _auto_select_provider_source(
    requested: str | None,
    *,
    provider: str | None,
    event_id: str,
    github_owner: str | None,
    github_repo: str | None,
    github_hook_id: int | None,
    github_delivery_id: int | None,
    shopify_store: str | None,
    shopify_cli_runner: Any | None,
    environment: dict[str, str] | None = None,
) -> tuple[str | None, dict[str, Any]]:
    """Resolve auto provider selection only when one source is fully actionable."""
    if requested is None:
        return None, {
            "mode": "disabled",
            "requested": None,
            "selected": None,
            "candidates": [],
            "status": "not_requested",
        }
    if requested != "auto":
        return requested, {
            "mode": "explicit",
            "requested": requested,
            "selected": requested,
            "candidates": [requested],
            "status": "selected",
        }

    env = os.environ if environment is None else environment
    candidates: list[str] = []

    github_ready = (
        bool(env.get("HOOKSTORM_GITHUB_TOKEN", "").strip())
        and isinstance(github_owner, str)
        and bool(github_owner.strip())
        and isinstance(github_repo, str)
        and bool(github_repo.strip())
        and isinstance(github_hook_id, int)
        and not isinstance(github_hook_id, bool)
        and github_hook_id > 0
        and isinstance(github_delivery_id, int)
        and not isinstance(github_delivery_id, bool)
        and github_delivery_id > 0
    )
    stripe_ready = (
        bool(env.get("HOOKSTORM_STRIPE_API_KEY", "").strip())
        and isinstance(event_id, str)
        and re.fullmatch(r"evt_[A-Za-z0-9]+", event_id) is not None
    )
    configured_shopify_cli = env.get("HOOKSTORM_SHOPIFY_CLI", "shopify").strip()
    shopify_cli_ready = bool(
        configured_shopify_cli
        and (
            shopify_cli_runner is not None
            or shutil.which(configured_shopify_cli) is not None
        )
    )
    shopify_ready = bool(shopify_store and shopify_cli_ready)

    readiness = {
        "github": github_ready,
        "stripe": stripe_ready,
        "shopify": shopify_ready,
    }
    if provider is not None:
        if provider not in readiness:
            candidates = []
        elif readiness[provider]:
            candidates = [provider]
    else:
        candidates = [name for name, ready in readiness.items() if ready]

    if len(candidates) == 1:
        selected = candidates[0]
        return selected, {
            "mode": "auto",
            "requested": "auto",
            "selected": selected,
            "candidates": candidates,
            "status": "selected",
            "reason": "Exactly one provider has both usable configuration and sufficient lookup identifiers.",
        }
    if len(candidates) > 1:
        return None, {
            "mode": "auto",
            "requested": "auto",
            "selected": None,
            "candidates": candidates,
            "status": "ambiguous",
            "reason": "More than one provider is actionable. Select provider_source explicitly to avoid an unintended external query.",
        }

    return None, {
        "mode": "auto",
        "requested": "auto",
        "selected": None,
        "candidates": [],
        "status": "not_configured",
        "reason": (
            "No provider has both usable configuration and sufficient lookup identifiers. "
            "For GitHub, supply the repository, hook, delivery IDs, and read token; "
            "for Stripe, supply a Stripe Event ID and read key; for Shopify, supply a store and an available CLI."
        ),
    }


def _scenario_root(value: str | Path | None) -> Path:
    raw = value if value is not None else os.getenv(
        "HOOKSTORM_MCP_SCENARIO_ROOT", os.getcwd()
    )
    root = Path(raw).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"Scenario root is not an existing directory: {root}")
    return root


def _resolve_scenario_path(value: str, root: Path) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("scenario_path must be a non-empty path")
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        resolved = candidate.resolve(strict=True)
    except FileNotFoundError as exc:
        raise ValueError(f"Scenario file does not exist: {value}") from exc
    except OSError as exc:
        raise ValueError(f"Cannot resolve scenario file: {exc}") from exc

    if not resolved.is_relative_to(root):
        raise ValueError("Scenario path must stay inside HOOKSTORM_MCP_SCENARIO_ROOT")
    if not resolved.is_file() or resolved.suffix.lower() not in {".yaml", ".yml"}:
        raise ValueError("Scenario path must reference a YAML file")
    try:
        size = resolved.stat().st_size
    except OSError as exc:
        raise ValueError(f"Cannot inspect scenario file: {exc}") from exc
    if size > _MAX_SCENARIO_FILE_BYTES:
        raise ValueError(
            f"Scenario file exceeds the MCP safety limit of "
            f"{_MAX_SCENARIO_FILE_BYTES // (1024 * 1024)} MiB"
        )
    return resolved


def _load_scenario(value: str, root: Path) -> tuple[Path, dict[str, Any]]:
    path = _resolve_scenario_path(value, root)
    return path, load_scenario(path)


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


def _prepare_replay_batch(
    *,
    run: dict[str, Any],
    scenario: dict[str, Any],
    event_ids: list[str],
    target: str,
    allow_scenario_change: bool,
    allow_target_change: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Validate a bounded batch of failed event IDs against one stored run."""
    if not isinstance(event_ids, list) or not event_ids:
        raise ValueError("event_ids must be a non-empty list")
    if len(event_ids) > 50:
        raise ValueError("A replay batch may contain at most 50 event IDs")
    if any(not isinstance(item, str) or not item.strip() for item in event_ids):
        raise ValueError("Every event_id must be a non-empty string")
    if len(set(event_ids)) != len(event_ids):
        raise ValueError("event_ids must not contain duplicates")

    failed_by_id: dict[str, list[dict[str, Any]]] = {}
    for delivery in run.get("deliveries", []):
        if not delivery.get("passed"):
            failed_by_id.setdefault(delivery.get("event_id", ""), []).append(delivery)

    scenario_events: dict[str, dict[str, Any]] = {}
    for event in scenario["events"]:
        event_id = event["event_id"]
        if event_id in scenario_events:
            raise ValueError("The scenario contains duplicate event IDs")
        scenario_events[event_id] = event

    for event_id in event_ids:
        if not failed_by_id.get(event_id):
            raise ValueError(
                f"Run '{run['run_id']}' has no failed delivery for event_id '{event_id}'"
            )
        event = scenario_events.get(event_id)
        if event is None:
            raise ValueError(
                f"Scenario does not contain an event with event_id '{event_id}'"
            )
        if any(item.get("event_type") != event["id"] for item in failed_by_id[event_id]):
            raise ValueError(
                f"Event type for '{event_id}' differs from the failed run; replay is blocked"
            )

    selected_ids = set(event_ids)
    selected = [
        event
        for event in scenario["events"]
        if event["event_id"] in selected_ids
    ]
    scenario_changed = (
        run.get("scenario") != scenario["name"]
        or not isinstance(run.get("scenario_fingerprint"), str)
        or run["scenario_fingerprint"] != scenario_fingerprint(scenario)
    )
    target_changed = not _target_matches_history(target, run.get("target", ""))
    warnings = []
    if scenario_changed:
        warnings.append(
            "The current YAML scenario differs from the configuration recorded for the failed run."
        )
    if target_changed:
        warnings.append(
            "The supplied target differs from the exact target recorded in the failed run."
        )
    if scenario_changed and not allow_scenario_change:
        raise ValueError(
            "Scenario mismatch: review the current YAML, then set "
            "allow_scenario_change=true only when the changed scenario is intentional."
        )
    if target_changed and not allow_target_change:
        raise ValueError(
            "Target mismatch: use the exact historical target or explicitly set "
            "allow_target_change=true after checking the destination."
        )
    return selected, {
        "scenario_changed": scenario_changed,
        "target_changed": target_changed,
        "failed_deliveries_found": sum(len(failed_by_id[item]) for item in event_ids),
        "selected_event_count": len(selected),
        "warnings": warnings,
    }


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


def _prepare_replay(
    *,
    run: dict[str, Any],
    scenario: dict[str, Any],
    event_id: str,
    target: str,
    allow_scenario_change: bool,
    allow_target_change: bool,
) -> tuple[dict[str, Any], dict[str, Any]]:
    failed = [
        item
        for item in run.get("deliveries", [])
        if item.get("event_id") == event_id and not item.get("passed")
    ]
    if not failed:
        raise ValueError(
            f"Run '{run['run_id']}' has no failed delivery for event_id '{event_id}'"
        )

    candidates = [
        event
        for event in scenario["events"]
        if event["event_id"] == event_id
    ]
    if len(candidates) != 1:
        raise ValueError(
            "The scenario must contain exactly one event with the requested event_id"
        )
    event = candidates[0]

    if any(item.get("event_type") != event["id"] for item in failed):
        scenario_changed = True
    else:
        stored_fingerprint = run.get("scenario_fingerprint")
        scenario_changed = (
            not isinstance(stored_fingerprint, str)
            or stored_fingerprint != scenario_fingerprint(scenario)
        )

    if run.get("scenario") != scenario["name"]:
        scenario_changed = True

    target_changed = not _target_matches_history(target, run.get("target", ""))
    warnings = []
    if scenario_changed:
        warnings.append(
            "The current YAML scenario does not match the configuration recorded "
            "for the failed run."
        )
    if target_changed:
        warnings.append(
            "The supplied target differs from the target recorded in the failed run."
        )

    if scenario_changed and not allow_scenario_change:
        raise ValueError(
            "Scenario mismatch: inspect the current YAML before replay, then set "
            "allow_scenario_change=true only when the changed payload/configuration is intended."
        )
    if target_changed and not allow_target_change:
        raise ValueError(
            "Target mismatch: pass the exact historical target or set "
            "allow_target_change=true after checking the destination."
        )

    return event, {
        "failed_deliveries_found": len(failed),
        "scenario_changed": scenario_changed,
        "target_changed": target_changed,
        "warnings": warnings,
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


def create_server(
    *,
    history_db: str | Path | None = None,
    scenario_root: str | Path | None = None,
    enable_replay: bool | None = None,
    github_http_client: Any | None = None,
    stripe_http_client: Any | None = None,
    shopify_cli_runner: Any | None = None,
    evidence_root: str | Path | None = None,
    loki_http_client: Any | None = None,
    datadog_http_client: Any | None = None,
):
    """Create the local MCP server; injected paths make its tools testable."""
    try:
        from mcp.server import MCPServer
    except ImportError as exc:
        raise RuntimeError(
            "The HookStorm MCP server requires the optional dependency. "
            "Install HookStorm with: python -m pip install 'hookstorm[mcp]'"
        ) from exc

    root = _scenario_root(scenario_root)
    configured_evidence_root = (
        evidence_root
        if evidence_root is not None
        else os.getenv("HOOKSTORM_MCP_EVIDENCE_ROOT", str(root))
    )
    evidence_directory = Path(configured_evidence_root).expanduser().resolve()
    if not evidence_directory.exists() or not evidence_directory.is_dir():
        raise ValueError("HOOKSTORM_MCP_EVIDENCE_ROOT must be an existing directory")
    replay_allowed = (
        _enabled(os.getenv("HOOKSTORM_MCP_ENABLE_REPLAY"))
        if enable_replay is None
        else enable_replay
    )
    server = MCPServer(
        "HookStorm",
        version=__version__,
        instructions=(
            "Inspect local HookStorm run history and YAML scenarios, analyze failed runs with privacy-preserving scenario context, "
            "History contains sanitized metadata, not request payloads or response bodies. "
            "Webhook replay is disabled unless explicitly enabled in the server environment, "
            "requires failed events, an explicit target, and per-call confirmation. "
            "Replay targets are loopback-only. If HOOKSTORM_GITHUB_TOKEN is configured, "
            "read-only tools can inspect repository webhook delivery records from GitHub. "
            "Provider HTTP statuses are evidence of observed responses, not automatic proof "
            "of an internal root cause. Structured receiver JSONL and OpenTelemetry OTLP JSON exports "
            "can confirm only an explicit, allowlisted receiver error code for an exact event identity. "
            "OTLP inspection uses hookstorm.* attributes and never derives causes from LogRecord Body. "
            "If Loki or Datadog is configured, "
            "read-only receiver log searches require an exact event ID and a bounded 24-hour time window; "
            "Loki uses a fixed operator-configured label selector and Datadog queries are constructed from exact "
            "hookstorm identity fields. Neither tool accepts caller-supplied query language or a host. "
            "Stripe Events API search is not a per-endpoint delivery-attempt log. Use hookstorm_investigate_delivery to combine selected receiver evidence with local run/replay history and recorded idempotency probes, then inspect evidence_consistency, root_cause_explanation, and replay_recommendation. A replay recommendation is advisory only and never executes a request. Use hookstorm_replay_with_idempotency_guard only after reviewing the exact local source run and loopback target, supplying distinct expected unprocessed/processed business-state JSON assertions, passing the read-only pre-replay probe, and explicitly setting confirm=true. Never use this local replay tool as a provider redelivery mechanism. Treat the explanation as deterministic evidence analysis: only complete, consistent structured receiver logs can confirm a receiver cause; provider status, Stripe Event creation, local test failures, and business-state probes remain separate observations unless the correlation checks establish their relationship. Use the guarded replay tool when a scenario has a read-only "
            "verify endpoint; it requires pre- and post-replay state assertions and keeps the same "
            "event ID and source-run correlation value."
        ),
    )

    @server.tool()
    def hookstorm_list_runs(
        limit: int = 20,
        scenario: str | None = None,
    ) -> dict[str, Any]:
        """List recent sanitized HookStorm runs; this tool does not send webhook requests."""
        runs = list_runs(history_db, limit=limit, scenario=scenario)
        return {"count": len(runs), "runs": runs}

    @server.tool()
    def hookstorm_inspect_run(run_id: str) -> dict[str, Any]:
        """Inspect one stored run, including attempt statuses and safe error details."""
        run = get_run(run_id, history_db)
        return {
            "run": run,
            "diagnostics": [
                _diagnose_delivery(item)
                for item in run.get("deliveries", [])
                if not item.get("passed")
            ],
        }

    @server.tool()
    def hookstorm_list_scenarios() -> dict[str, Any]:
        """List YAML scenarios in the configured root and its scenarios directory."""
        candidates = set(root.glob("*.yaml")) | set(root.glob("*.yml"))
        scenario_dir = root / "scenarios"
        if scenario_dir.is_dir():
            candidates.update(scenario_dir.glob("*.yaml"))
            candidates.update(scenario_dir.glob("*.yml"))
        paths = []
        for candidate in sorted(candidates):
            try:
                resolved = candidate.resolve(strict=True)
                if (
                    resolved.is_relative_to(root)
                    and resolved.is_file()
                    and resolved.suffix.lower() in {".yaml", ".yml"}
                ):
                    paths.append(resolved.relative_to(root).as_posix())
            except OSError:
                continue
            if len(paths) >= _MAX_SCENARIO_LIST_ITEMS:
                break
        return {"root": str(root), "count": len(paths), "scenarios": paths}

    @server.tool()
    def hookstorm_inspect_scenario(scenario_path: str) -> dict[str, Any]:
        """Validate a YAML scenario and describe event contracts without exposing payload values."""
        path, scenario = _load_scenario(scenario_path, root)
        return _scenario_summary(path, scenario)

    @server.tool()
    def hookstorm_diagnose_run(run_id: str) -> dict[str, Any]:
        """Explain failed deliveries using stored statuses, timings, and assertion outcomes."""
        run = get_run(run_id, history_db)
        failures = [
            _diagnose_delivery(item)
            for item in run.get("deliveries", [])
            if not item.get("passed")
        ]
        verification = run.get("verification")
        verification_diagnosis = None
        if verification is not None and not verification.get("passed"):
            verification_diagnosis = {
                "category": "business_state_verification",
                "status_code": verification.get("status_code"),
                "error": verification.get("error"),
                "explanation": (
                    "The post-delivery state probe did not satisfy its assertion. "
                    "Check the read-only verification endpoint and the expected business state."
                ),
            }
        return {
            "run_id": run["run_id"],
            "scenario": run["scenario"],
            "target": run["target"],
            "success": run["summary"]["success"],
            "summary": run["summary"],
            "failed_deliveries": failures,
            "verification": verification_diagnosis,
            "limitations": [
                "History does not contain request payloads, request headers, or response bodies.",
                "JSON assertion failures include the mismatch path, not the actual response value.",
                "Use the original YAML scenario to inspect or replay an event.",
            ],
        }

    @server.tool()
    def hookstorm_analyze_run(
        run_id: str,
        scenario_path: str | None = None,
    ) -> dict[str, Any]:
        """Combine sanitized run outcomes with scenario settings and actionable failure checks."""
        run = get_run(run_id, history_db)
        scenario = None
        scenario_match = None
        scenario_file = None
        if scenario_path is not None:
            path, scenario = _load_scenario(scenario_path, root)
            scenario_file = path.name
            scenario_match = (
                run.get("scenario") == scenario["name"]
                and run.get("scenario_fingerprint") == scenario_fingerprint(scenario)
            )

        event_index = (
            {event["event_id"]: event for event in scenario["events"]}
            if scenario is not None
            else {}
        )
        failures = []
        for delivery in run.get("deliveries", []):
            if delivery.get("passed"):
                continue
            diagnosis = _diagnose_delivery(delivery)
            event = event_index.get(delivery.get("event_id"))
            attempts = delivery.get("attempts", [])
            diagnosis["attempt_count"] = len(attempts)
            if event is not None and scenario is not None:
                context = _scenario_event_context(event, scenario)
                diagnosis["scenario_context"] = context
                if scenario_match is False:
                    diagnosis["remaining_configured_attempts"] = None
                    diagnosis["attempts_exhausted"] = None
                    diagnosis["scenario_warning"] = (
                        "The supplied scenario fingerprint differs from the stored run; "
                        "scenario settings below are current-file context, not proof of the original request."
                    )
                else:
                    last_attempt = attempts[-1] if attempts else {}
                    last_status = last_attempt.get("status_code")
                    retryable = (
                        last_status is None
                        or last_status in context["delivery"]["retry_on"]
                    )
                    remaining = (
                        max(0, context["delivery"]["max_attempts"] - len(attempts))
                        if retryable
                        else 0
                    )
                    diagnosis["remaining_configured_attempts"] = remaining
                    diagnosis["attempts_exhausted"] = remaining == 0
            elif scenario is not None:
                diagnosis["scenario_context"] = None
                diagnosis["scenario_warning"] = (
                    "No event with this ID was found in the supplied scenario."
                )
            diagnosis["recommendations"] = _failure_recommendations(diagnosis)
            failures.append(diagnosis)

        verification = run.get("verification")
        verification_analysis = None
        if verification is not None:
            verification_analysis = {
                "passed": verification.get("passed"),
                "status_code": verification.get("status_code"),
                "latency_ms": verification.get("latency_ms"),
                "error": verification.get("error"),
                "recommendation": (
                    "Check the test-only state endpoint and its run-scoped query. "
                    "A failed state probe does not by itself identify which delivery caused the mismatch."
                    if not verification.get("passed")
                    else "The configured post-delivery state assertion passed."
                ),
            }

        return {
            "run_id": run["run_id"],
            "scenario": run["scenario"],
            "scenario_file": scenario_file,
            "scenario_matches_recorded_fingerprint": scenario_match,
            "target": run["target"],
            "success": run["summary"]["success"],
            "summary": run["summary"],
            "failed_deliveries": failures,
            "verification": verification_analysis,
            "privacy": (
                "Payload values, header values, credentials, and response bodies are not returned. "
                "Scenario context contains only payload byte counts, header names, and assertion key names."
            ),
        }

    @server.tool()
    async def hookstorm_replay_failed_delivery(
        run_id: str,
        scenario_path: str,
        event_id: str,
        target: str,
        confirm: bool = False,
        allow_scenario_change: bool = False,
        allow_target_change: bool = False,
    ) -> dict[str, Any]:
        """Replay one failed event from its original YAML; sends a real POST only after explicit opt-ins."""
        run = get_run(run_id, history_db)
        path, scenario = _load_scenario(scenario_path, root)
        safe_target = _validate_replay_target(target)
        event, checks = _prepare_replay(
            run=run,
            scenario=scenario,
            event_id=event_id,
            target=safe_target,
            allow_scenario_change=allow_scenario_change,
            allow_target_change=allow_target_change,
        )
        preview = {
            "executed": False,
            "replay_enabled": replay_allowed,
            "requires_confirmation": True,
            "source_run_id": run_id,
            "scenario": path.name,
            "event_type": event["id"],
            "event_id": event_id,
            "target": safe_target,
            "failed_deliveries_found": checks["failed_deliveries_found"],
            "scenario_changed": checks["scenario_changed"],
            "target_changed": checks["target_changed"],
            "warnings": checks["warnings"],
        }
        if not replay_allowed:
            preview["message"] = (
                "No request was sent. Replay is disabled. Set "
                "HOOKSTORM_MCP_ENABLE_REPLAY=1 in the MCP server environment "
                "after reviewing the local test boundary."
            )
            return preview
        if not confirm:
            preview["message"] = (
                "No request was sent. Set confirm=true only after approving this "
                "specific replay and verifying the target."
            )
            return preview

        selected_event = {**event, "schedule_after_ms": 0}
        selected_scenario = {
            **scenario,
            "events": [selected_event],
            # A full-scenario state assertion may not be valid for a one-event replay.
            "verify": None,
        }
        result = await run_scenario(selected_scenario, safe_target, correlation_run_id=run_id)
        history_saved = True
        history_warning = None
        try:
            save_run(result, history_db)
        except HistoryError as exc:
            history_saved = False
            history_warning = str(exc)

        return {
            "executed": True,
            "replay_enabled": True,
            "source_run_id": run_id,
            "run_id": result["run_id"],
            "correlation_run_id": result["correlation_run_id"],
            "scenario": result["scenario"],
            "target": result["target"],
            "summary": result["summary"],
            "deliveries": [
                {
                    "event_type": item["event_type"],
                    "event_id": item["event_id"],
                    "duplicate_index": item["duplicate_index"],
                    "passed": item["passed"],
                    "attempts": [_attempt_summary(attempt) for attempt in item["attempts"]],
                }
                for item in result["deliveries"]
            ],
            "history_saved": history_saved,
            "history_warning": history_warning,
            "verification": {
                "performed": False,
                "reason": "The original scenario's whole-run verification probe was not repeated.",
            },
        }

    @server.tool()
    async def hookstorm_replay_failed_deliveries(
        run_id: str,
        scenario_path: str,
        event_ids: list[str],
        target: str,
        confirm: bool = False,
        allow_scenario_change: bool = False,
        allow_target_change: bool = False,
    ) -> dict[str, Any]:
        """Preview or replay up to 50 failed events from one run after explicit confirmation."""
        run = get_run(run_id, history_db)
        path, scenario = _load_scenario(scenario_path, root)
        safe_target = _validate_replay_target(target)
        selected_events, checks = _prepare_replay_batch(
            run=run,
            scenario=scenario,
            event_ids=event_ids,
            target=safe_target,
            allow_scenario_change=allow_scenario_change,
            allow_target_change=allow_target_change,
        )
        preview = {
            "executed": False,
            "replay_enabled": replay_allowed,
            "requires_confirmation": True,
            "source_run_id": run_id,
            "scenario": path.name,
            "target": safe_target,
            "event_ids": [event["event_id"] for event in selected_events],
            **checks,
        }
        if not replay_allowed:
            preview["message"] = (
                "No request was sent. Replay is disabled. Set "
                "HOOKSTORM_MCP_ENABLE_REPLAY=1 in the MCP server environment "
                "after reviewing the local test boundary."
            )
            return preview
        if not confirm:
            preview["message"] = (
                "No request was sent. Set confirm=true only after reviewing all selected "
                "event IDs, the destination, and the warnings."
            )
            return preview

        selected_scenario = {
            **scenario,
            "events": [
                {**event, "schedule_after_ms": 0}
                for event in scenario["events"]
                if event["event_id"] in set(event_ids)
            ],
            "verify": None,
        }
        result = await run_scenario(selected_scenario, safe_target, correlation_run_id=run_id)
        try:
            save_run(result, history_db)
            history_saved = True
            history_warning = None
        except HistoryError as exc:
            history_saved = False
            history_warning = str(exc)
        return {
            "executed": True,
            "replay_enabled": True,
            "source_run_id": run_id,
            "run_id": result["run_id"],
            "correlation_run_id": result["correlation_run_id"],
            "scenario": result["scenario"],
            "target": result["target"],
            "selected_event_ids": [event["event_id"] for event in selected_events],
            "summary": result["summary"],
            "deliveries": [
                {
                    "event_type": item["event_type"],
                    "event_id": item["event_id"],
                    "duplicate_index": item["duplicate_index"],
                    "passed": item["passed"],
                    "attempts": [_attempt_summary(attempt) for attempt in item["attempts"]],
                }
                for item in result["deliveries"]
            ],
            "history_saved": history_saved,
            "history_warning": history_warning,
            "verification": {
                "performed": False,
                "reason": "The original whole-scenario verification probe was not repeated.",
            },
        }

    @server.tool()
    def hookstorm_find_deliveries(
        event_id: str | None = None,
        event_type: str | None = None,
        scenario: str | None = None,
        status: str = "failed",
        limit: int = 20,
        lookback_runs: int = 100,
    ) -> dict[str, Any]:
        """Search a bounded number of recent sanitized runs for matching deliveries."""
        if status not in {"failed", "passed", "all"}:
            raise ValueError("status must be one of: failed, passed, all")
        normalized_filters: dict[str, str | None] = {}
        for field, value in (
            ("event_id", event_id),
            ("event_type", event_type),
            ("scenario", scenario),
        ):
            if value is not None:
                if not isinstance(value, str) or not value.strip() or len(value.strip()) > 256:
                    raise ValueError(f"{field} must be a non-empty string of at most 256 characters")
                normalized_filters[field] = value.strip()
            else:
                normalized_filters[field] = None
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100")
        if (
            isinstance(lookback_runs, bool)
            or not isinstance(lookback_runs, int)
            or not 1 <= lookback_runs <= 500
        ):
            raise ValueError("lookback_runs must be an integer between 1 and 500")

        run_summaries = list_runs(
            history_db,
            limit=lookback_runs,
            scenario=normalized_filters["scenario"],
        )
        matches: list[dict[str, Any]] = []
        searched_runs = 0
        has_more = False
        for run_summary in run_summaries:
            run = get_run(run_summary["run_id"], history_db)
            searched_runs += 1
            for delivery in run.get("deliveries", []):
                if (
                    normalized_filters["event_id"] is not None
                    and delivery.get("event_id") != normalized_filters["event_id"]
                ):
                    continue
                if (
                    normalized_filters["event_type"] is not None
                    and delivery.get("event_type") != normalized_filters["event_type"]
                ):
                    continue
                passed = bool(delivery.get("passed"))
                if status == "failed" and passed:
                    continue
                if status == "passed" and not passed:
                    continue
                if len(matches) >= limit:
                    has_more = True
                    break
                matches.append(
                    {
                        "run_id": run["run_id"],
                        "scenario": run["scenario"],
                        "started_at": run["started_at"],
                        "target": run["target"],
                        "run_success": run["summary"]["success"],
                        "delivery": {
                            "event_type": delivery.get("event_type"),
                            "event_id": delivery.get("event_id"),
                            "duplicate_index": delivery.get("duplicate_index", 0),
                            "passed": passed,
                            "attempts": [
                                _attempt_summary(attempt)
                                for attempt in delivery.get("attempts", [])
                            ],
                            "diagnosis": (
                                _diagnose_delivery(delivery) if not passed else None
                            ),
                        },
                    }
                )
            if has_more:
                break

        return {
            "count": len(matches),
            "has_more": has_more,
            "searched_runs": searched_runs,
            "lookback_runs": lookback_runs,
            "status_filter": status,
            "filters": normalized_filters,
            "deliveries": matches,
            "limitations": [
                "Search is limited to the newest lookback_runs records in local HookStorm history.",
                "History contains sanitized attempt metadata, not request payloads, header values, or response bodies.",
            ],
        }


    @server.tool()
    def hookstorm_list_github_deliveries(
        owner: str,
        repo: str,
        hook_id: int,
        limit: int = 20,
        status: str | None = None,
    ) -> dict[str, Any]:
        """List external GitHub repository webhook deliveries; performs read-only API calls."""
        with GitHubWebhookAdapter(client=github_http_client) as adapter:
            deliveries = adapter.list_deliveries(
                owner,
                repo,
                hook_id,
                limit=limit,
                status=status,
            )
        return {
            "provider": "github",
            "source": "github_repository_webhook_delivery_api",
            "count": len(deliveries),
            "deliveries": deliveries,
            "read_only": True,
            "limitations": [
                "The tool reads delivery metadata only; it does not redeliver provider events.",
                "Use hookstorm_inspect_github_delivery for one delivery's request/response metadata.",
            ],
        }

    @server.tool()
    def hookstorm_inspect_github_delivery(
        owner: str,
        repo: str,
        hook_id: int,
        delivery_id: int,
        run_id: str | None = None,
        scenario_path: str | None = None,
    ) -> dict[str, Any]:
        """Inspect one GitHub delivery and optionally correlate it with a local HookStorm run."""
        if (run_id is None) != (scenario_path is None):
            raise ValueError("run_id and scenario_path must be supplied together")

        with GitHubWebhookAdapter(client=github_http_client) as adapter:
            external = adapter.get_delivery(
                owner,
                repo,
                hook_id,
                delivery_id,
            )

        result: dict[str, Any] = {
            "provider": "github",
            "source": "github_repository_webhook_delivery_api",
            "delivery": external,
            "read_only": True,
        }
        if run_id is not None and scenario_path is not None:
            run = get_run(run_id, history_db)
            _, scenario = _load_scenario(scenario_path, root)
            result["correlation"] = _correlate_github_delivery(
                external,
                run,
                scenario,
            )
        else:
            result["correlation"] = {
                "status": "not_requested",
                "instruction": "Pass both run_id and scenario_path to attempt evidence-based correlation.",
            }
        return result


    @server.tool()
    def hookstorm_retrieve_stripe_event(
        event_id: str,
        run_id: str | None = None,
        scenario_path: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve one Stripe Event object; it does not retrieve endpoint delivery attempts."""
        if (run_id is None) != (scenario_path is None):
            raise ValueError("run_id and scenario_path must be supplied together")
        with StripeEventAdapter(client=stripe_http_client) as adapter:
            external = adapter.get_event(event_id)
        result: dict[str, Any] = {
            **external,
            "read_only": True,
        }
        if run_id is not None and scenario_path is not None:
            run = get_run(run_id, history_db)
            _, scenario = _load_scenario(scenario_path, root)
            result["correlation"] = _correlate_stripe_event(
                external,
                run,
                scenario,
            )
        else:
            result["correlation"] = {
                "status": "not_requested",
                "instruction": "Pass both run_id and scenario_path to compare the event with one local HookStorm run.",
            }
        return result


    @server.tool()
    def hookstorm_list_stripe_events(
        limit: int = 20,
        event_type: str | None = None,
        event_types: list[str] | None = None,
        delivery_success: bool | None = False,
        created_after: int | None = None,
        created_before: int | None = None,
        starting_after: str | None = None,
        ending_before: str | None = None,
        run_id: str | None = None,
        scenario_path: str | None = None,
    ) -> dict[str, Any]:
        """List Stripe Events with bounded filters; this is not an endpoint attempt-log API."""
        if (run_id is None) != (scenario_path is None):
            raise ValueError("run_id and scenario_path must be supplied together")
        with StripeEventAdapter(client=stripe_http_client) as adapter:
            result = adapter.list_events(
                limit=limit,
                event_type=event_type,
                event_types=event_types,
                delivery_success=delivery_success,
                created_after=created_after,
                created_before=created_before,
                starting_after=starting_after,
                ending_before=ending_before,
            )
        if run_id is not None and scenario_path is not None:
            run = get_run(run_id, history_db)
            _, scenario = _load_scenario(scenario_path, root)
            for item in result["events"]:
                item["correlation"] = _correlate_stripe_event(item, run, scenario)
            result["correlation_requested"] = True
        else:
            result["correlation_requested"] = False
        result["read_only"] = True
        return result


    @server.tool()
    def hookstorm_inspect_receiver_evidence(
        evidence_path: str,
        event_id: str,
        provider: str | None = None,
        provider_delivery_id: str | None = None,
        request_id: str | None = None,
        run_id: str | None = None,
        scenario_path: str | None = None,
    ) -> dict[str, Any]:
        """Inspect structured receiver logs; confirm only exact, explicit, consistent error evidence."""
        if (run_id is None) != (scenario_path is None):
            raise ValueError("run_id and scenario_path must be supplied together")
        result = inspect_receiver_evidence(
            evidence_path,
            root=evidence_directory,
            event_id=event_id,
            provider=provider,
            provider_delivery_id=provider_delivery_id,
            request_id=request_id,
        )
        if run_id is not None and scenario_path is not None:
            run = get_run(run_id, history_db)
            _, scenario = _load_scenario(scenario_path, root)
            result["local_correlation"] = _receiver_evidence_local_correlation(
                result["event_id"],
                run,
                scenario,
            )
        return result





    @server.tool()
    def hookstorm_search_datadog_receiver_evidence(
        event_id: str,
        start: str,
        end: str,
        provider: str | None = None,
        provider_delivery_id: str | None = None,
        request_id: str | None = None,
        limit: int = 100,
        cursor: str | None = None,
        run_id: str | None = None,
        scenario_path: str | None = None,
    ) -> dict[str, Any]:
        """Search Datadog receiver logs for one exact event in a bounded time window."""
        if (run_id is None) != (scenario_path is None):
            raise ValueError("run_id and scenario_path must be supplied together")
        start_ns = parse_rfc3339_timestamp_ns(start, "start")
        end_ns = parse_rfc3339_timestamp_ns(end, "end")
        query = validate_evidence_query(
            EvidenceQuery(
                event_id=event_id,
                provider=provider,
                provider_delivery_id=provider_delivery_id,
                request_id=request_id,
                start_ns=start_ns,
                end_ns=end_ns,
                limit=limit,
                cursor=cursor,
            ),
            require_window=True,
        )
        with DatadogEvidenceSource(client=datadog_http_client) as source:
            batch = source.search(query)
        result = _build_evidence_report(
            records=list(batch.records),
            event_id=query.event_id,
            provider=query.provider,
            provider_delivery_id=query.provider_delivery_id,
            request_id=query.request_id,
            source=batch.source,
            matching_record_count=int(
                batch.metadata.get("matching_record_count", len(batch.records))
            ),
            ignored_records=batch.ignored_records,
            truncated=batch.truncated,
            complete=batch.complete,
            metadata=batch.metadata,
        )
        result["pagination"] = {
            "next_cursor": batch.metadata.get("next_cursor"),
            "has_more": batch.metadata.get("next_cursor") is not None,
            "page_limit": query.limit,
        }
        if run_id is not None and scenario_path is not None:
            run = get_run(run_id, history_db)
            _, scenario = _load_scenario(scenario_path, root)
            result["local_correlation"] = _receiver_evidence_local_correlation(
                query.event_id,
                run,
                scenario,
            )
        result["read_only"] = True
        result["limitations"].append(
            "Datadog messages and arbitrary log attributes are never returned; the API request is built "
            "only from exact hookstorm identity filters and the configured site/index."
        )
        return result


    @server.tool()
    def hookstorm_inspect_otel_evidence(
        evidence_path: str,
        event_id: str,
        provider: str | None = None,
        provider_delivery_id: str | None = None,
        request_id: str | None = None,
        limit: int = 100,
        run_id: str | None = None,
        scenario_path: str | None = None,
    ) -> dict[str, Any]:
        """Inspect a trusted OpenTelemetry OTLP JSON export using exact webhook identity attributes."""
        if (run_id is None) != (scenario_path is None):
            raise ValueError("run_id and scenario_path must be supplied together")
        query = validate_evidence_query(
            EvidenceQuery(
                event_id=event_id,
                provider=provider,
                provider_delivery_id=provider_delivery_id,
                request_id=request_id,
                limit=limit,
            )
        )
        batch = OtlpJsonEvidenceSource(
            evidence_path,
            root=evidence_directory,
        ).search(query)
        result = _build_evidence_report(
            records=list(batch.records),
            event_id=query.event_id,
            provider=query.provider,
            provider_delivery_id=query.provider_delivery_id,
            request_id=query.request_id,
            source=batch.source,
            matching_record_count=int(
                batch.metadata.get("matching_record_count", len(batch.records))
            ),
            ignored_records=batch.ignored_records,
            truncated=batch.truncated,
            complete=batch.complete,
            metadata=batch.metadata,
        )
        if run_id is not None and scenario_path is not None:
            run = get_run(run_id, history_db)
            _, scenario = _load_scenario(scenario_path, root)
            result["local_correlation"] = _receiver_evidence_local_correlation(
                query.event_id,
                run,
                scenario,
            )
        result["read_only"] = True
        result["limitations"].append(
            "OpenTelemetry Body, arbitrary attributes, and stack traces are not used to infer a cause; "
            "only explicit hookstorm.* identity, outcome, and error-code attributes are considered."
        )
        return result


    @server.tool()
    def hookstorm_search_loki_receiver_evidence(
        event_id: str,
        start: str,
        end: str,
        provider: str | None = None,
        provider_delivery_id: str | None = None,
        request_id: str | None = None,
        limit: int = 100,
        run_id: str | None = None,
        scenario_path: str | None = None,
    ) -> dict[str, Any]:
        """Search a configured Loki receiver-log stream for one exact event in a bounded time window."""
        if (run_id is None) != (scenario_path is None):
            raise ValueError("run_id and scenario_path must be supplied together")
        start_ns = parse_rfc3339_timestamp_ns(start, "start")
        end_ns = parse_rfc3339_timestamp_ns(end, "end")
        query = validate_evidence_query(
            EvidenceQuery(
                event_id=event_id,
                provider=provider,
                provider_delivery_id=provider_delivery_id,
                request_id=request_id,
                start_ns=start_ns,
                end_ns=end_ns,
                limit=limit,
            ),
            require_window=True,
        )
        with LokiEvidenceSource(client=loki_http_client) as source:
            batch = source.search(query)
        result = _build_evidence_report(
            records=list(batch.records),
            event_id=query.event_id,
            provider=query.provider,
            provider_delivery_id=query.provider_delivery_id,
            request_id=query.request_id,
            source=batch.source,
            matching_record_count=int(
                batch.metadata.get("matching_record_count", len(batch.records))
            ),
            ignored_records=batch.ignored_records,
            truncated=batch.truncated,
            complete=batch.complete,
            metadata=batch.metadata,
        )
        result["read_only"] = True
        if run_id is not None and scenario_path is not None:
            run = get_run(run_id, history_db)
            _, scenario = _load_scenario(scenario_path, root)
            result["local_correlation"] = _receiver_evidence_local_correlation(
                query.event_id,
                run,
                scenario,
            )
        result["limitations"].append(
            "A Loki range query that reaches its configured result limit is treated as incomplete; "
            "narrow the time window or increase the limit before relying on root-cause confirmation."
        )
        return result


    @server.tool()
    def hookstorm_list_shopify_deliveries(
        since: str = "1h",
        until: str | None = None,
        limit: int = 20,
        status: str | None = "failure",
        store: str | None = None,
        client_id: str | None = None,
        run_id: str | None = None,
        scenario_path: str | None = None,
    ) -> dict[str, Any]:
        """Read Shopify webhook logs and optionally correlate them with one local HookStorm run."""
        if (run_id is None) != (scenario_path is None):
            raise ValueError("run_id and scenario_path must be supplied together")
        adapter = ShopifyAppLogsAdapter(runner=shopify_cli_runner)
        deliveries = adapter.list_webhook_deliveries(
            since=since,
            until=until,
            limit=limit,
            status=status,
            store=store,
            client_id=client_id,
            cwd=str(root),
        )
        if run_id is not None and scenario_path is not None:
            run = get_run(run_id, history_db)
            _, scenario = _load_scenario(scenario_path, root)
            for item in deliveries:
                item["correlation"] = _correlate_shopify_delivery(
                    item,
                    run,
                    scenario,
                )
        return {
            "provider": "shopify",
            "source": "shopify_cli_app_logs",
            "query": {
                "since": since,
                "until": until,
                "limit": limit,
                "status": status,
                "store": store,
                "client_id": client_id,
            },
            "count": len(deliveries),
            "deliveries": deliveries,
            "read_only": True,
            "correlation_requested": run_id is not None,
            "limitations": [
                "Requires Shopify CLI 5.1+ and an existing authenticated Shopify account session.",
                "The CLI supports a lookback of up to 7 days in windows no longer than 24 hours, with at most 1,000 records per call.",
                "CI automation tokens are not supported by this CLI log command.",
                "Shopify CLI log records can omit or truncate bodies; missing payload fingerprints prevent payload-based correlation.",
                "Correlation is confirmed only when the local scenario fingerprint, event identity, payload, topic, and target agree.",
                "This tool reads logs only and does not request Shopify to redeliver an event.",
            ],
        }



    @server.tool()
    def hookstorm_investigate_delivery(
        event_id: str,
        start: str,
        end: str,
        sources: list[str],
        provider: str | None = None,
        provider_delivery_id: str | None = None,
        request_id: str | None = None,
        evidence_path: str | None = None,
        otel_evidence_path: str | None = None,
        limit: int = 100,
        run_id: str | None = None,
        scenario_path: str | None = None,
        lookback_runs: int = 100,
        provider_source: str | None = None,
        github_owner: str | None = None,
        github_repo: str | None = None,
        github_hook_id: int | None = None,
        github_delivery_id: int | None = None,
        shopify_since: str = "1h",
        shopify_until: str | None = None,
        shopify_status: str | None = "failure",
        shopify_store: str | None = None,
        shopify_client_id: str | None = None,
    ) -> dict[str, Any]:
        """Build one evidence-bounded receiver, provider, and local-run timeline."""
        if (run_id is None) != (scenario_path is None):
            raise ValueError("run_id and scenario_path must be supplied together")
        if (
            not isinstance(sources, list)
            or not sources
            or len(sources) > 4
            or any(not isinstance(item, str) for item in sources)
            or len(set(sources)) != len(sources)
            or (
                sources != ["auto"]
                and any(item not in {"jsonl", "otel", "loki", "datadog"} for item in sources)
            )
            or ("auto" in sources and sources != ["auto"])
        ):
            raise ValueError(
                "sources must contain unique values from jsonl, otel, loki, datadog, or only auto"
            )
        if isinstance(lookback_runs, bool) or not isinstance(lookback_runs, int) or not 1 <= lookback_runs <= 500:
            raise ValueError("lookback_runs must be an integer between 1 and 500")
        if provider_source not in {None, "github", "stripe", "shopify", "auto"}:
            raise ValueError("provider_source must be github, stripe, shopify, auto, or omitted")
        if provider_source not in {None, "auto"} and provider is not None and provider != provider_source:
            raise ValueError("provider must match provider_source when both are supplied")
        github_arguments = (github_owner, github_repo, github_hook_id, github_delivery_id)
        if provider_source == "github" and any(value is None for value in github_arguments):
            raise ValueError(
                "github_owner, github_repo, github_hook_id, and github_delivery_id are required "
                "when provider_source is github"
            )
        if provider_source not in {"github", "auto"} and any(value is not None for value in github_arguments):
            raise ValueError("GitHub delivery parameters require provider_source=github")

        selected_sources, source_selection = _auto_select_receiver_sources(
            sources,
            evidence_path=evidence_path,
            otel_evidence_path=otel_evidence_path,
        )
        selected_provider_source, provider_selection = _auto_select_provider_source(
            provider_source,
            provider=provider,
            event_id=event_id,
            github_owner=github_owner,
            github_repo=github_repo,
            github_hook_id=github_hook_id,
            github_delivery_id=github_delivery_id,
            shopify_store=shopify_store,
            shopify_cli_runner=shopify_cli_runner,
        )
        if (
            selected_provider_source is not None
            and provider is not None
            and provider != selected_provider_source
        ):
            raise ValueError("provider must match the selected provider_source")
        provider_source = selected_provider_source
        sources = selected_sources

        start_ns = parse_rfc3339_timestamp_ns(start, "start")
        end_ns = parse_rfc3339_timestamp_ns(end, "end")
        query = validate_evidence_query(
            EvidenceQuery(
                event_id=event_id,
                provider=provider,
                provider_delivery_id=provider_delivery_id,
                request_id=request_id,
                start_ns=start_ns,
                end_ns=end_ns,
                limit=limit,
            ),
            require_window=True,
        )

        batches: list[tuple[str, Any]] = []
        source_reports: list[dict[str, Any]] = []
        source_evidence_summaries: list[dict[str, Any]] = []
        source_records: list[tuple[str, dict[str, Any]]] = []
        for source_name in sources:
            try:
                if source_name == "jsonl":
                    if evidence_path is None:
                        raise ReceiverEvidenceError(
                            "evidence_path is required when sources includes jsonl"
                        )
                    batch = JsonlEvidenceSource(
                        evidence_path,
                        root=evidence_directory,
                    ).search(query)
                elif source_name == "otel":
                    if otel_evidence_path is None:
                        raise ReceiverEvidenceError(
                            "otel_evidence_path is required when sources includes otel"
                        )
                    batch = OtlpJsonEvidenceSource(
                        otel_evidence_path,
                        root=evidence_directory,
                    ).search(query)
                elif source_name == "loki":
                    with LokiEvidenceSource(client=loki_http_client) as adapter:
                        batch = adapter.search(query)
                else:
                    with DatadogEvidenceSource(client=datadog_http_client) as adapter:
                        batch = adapter.search(query)
                batches.append((source_name, batch))
                source_records.extend(
                    (batch.source, record) for record in batch.records
                )
                source_report = _build_evidence_report(
                    records=list(batch.records),
                    event_id=query.event_id,
                    provider=query.provider,
                    provider_delivery_id=query.provider_delivery_id,
                    request_id=query.request_id,
                    source=batch.source,
                    matching_record_count=int(
                        batch.metadata.get("matching_record_count", len(batch.records))
                    ),
                    ignored_records=batch.ignored_records,
                    truncated=batch.truncated,
                    complete=batch.complete,
                    metadata=batch.metadata,
                )
                outcomes: dict[str, int] = {}
                for record in batch.records:
                    outcome = record.get("outcome")
                    if isinstance(outcome, str):
                        outcomes[outcome] = outcomes.get(outcome, 0) + 1
                source_evidence_summaries.append(
                    {
                        "name": source_name,
                        "status": "queried",
                        "complete": (
                            batch.complete
                            and batch.ignored_records == 0
                            and not batch.truncated
                        ),
                        "matching_record_count": int(
                            batch.metadata.get("matching_record_count", len(batch.records))
                        ),
                        "ignored_records": batch.ignored_records,
                        "truncated": batch.truncated,
                        "root_cause": {
                            "confirmed": source_report["root_cause"]["confirmed"],
                            "code": source_report["root_cause"]["code"],
                            "stage": source_report["root_cause"]["stage"],
                        },
                        "observed_error_codes": (
                            [source_report["root_cause"]["code"]]
                            if source_report["root_cause"]["confirmed"]
                            else []
                        ),
                        "outcome_counts": outcomes,
                    }
                )
                source_reports.append(
                    {
                        "name": source_name,
                        "status": "queried",
                        "source": batch.source,
                        "matching_record_count": int(
                            batch.metadata.get("matching_record_count", len(batch.records))
                        ),
                        "returned_record_count": len(batch.records),
                        "ignored_records": batch.ignored_records,
                        "truncated": batch.truncated,
                        "complete": batch.complete,
                        "has_warnings": bool(batch.metadata.get("has_warnings", False)),
                        "pagination_cursor_available": bool(
                            batch.metadata.get("next_cursor")
                        ),
                    }
                )
            except ReceiverEvidenceError as exc:
                source_evidence_summaries.append(
                    {
                        "name": source_name,
                        "status": "error",
                        "complete": False,
                        "matching_record_count": 0,
                        "ignored_records": 0,
                        "truncated": False,
                        "root_cause": {"confirmed": False, "code": None, "stage": None},
                        "observed_error_codes": [],
                        "outcome_counts": {},
                    }
                )
                source_reports.append(
                    {
                        "name": source_name,
                        "status": "error",
                        "complete": False,
                        "error": str(exc),
                    }
                )

        ignored_records = sum(batch.ignored_records for _, batch in batches)
        truncated = any(batch.truncated for _, batch in batches)
        all_sources_complete = bool(sources) and (
            len(batches) == len(sources)
            and all(batch.complete for _, batch in batches)
            and len(source_reports) == len(sources)
        )
        matching_record_count = sum(
            int(batch.metadata.get("matching_record_count", len(batch.records)))
            for _, batch in batches
        )
        evidence_report = _build_evidence_report(
            records=[record for _, record in source_records],
            event_id=query.event_id,
            provider=query.provider,
            provider_delivery_id=query.provider_delivery_id,
            request_id=query.request_id,
            source="combined_receiver_evidence_sources",
            matching_record_count=matching_record_count,
            ignored_records=ignored_records,
            truncated=truncated,
            complete=all_sources_complete,
            metadata={
                "start_ns": query.start_ns,
                "end_ns": query.end_ns,
                "limit": query.limit,
            },
        )
        evidence_report["source_reports"] = source_reports
        evidence_report["source_evidence"] = source_evidence_summaries

        summaries = list_runs(history_db, limit=lookback_runs)
        run_records: dict[str, dict[str, Any]] = {}
        history_warnings: list[str] = []
        for summary in summaries:
            try:
                stored = get_run(summary["run_id"], history_db)
            except HistoryError as exc:
                history_warnings.append(str(exc))
                continue
            run_records[stored["run_id"]] = stored

        requested_run: dict[str, Any] | None = None
        scenario: dict[str, Any] | None = None
        if run_id is not None and scenario_path is not None:
            requested_run = get_run(run_id, history_db)
            run_records[requested_run["run_id"]] = requested_run
            _, scenario = _load_scenario(scenario_path, root)

        matching_runs = {
            key: stored
            for key, stored in run_records.items()
            if any(
                item.get("event_id") == query.event_id
                for item in stored.get("deliveries", [])
            )
        }
        source_run_ids = (
            {
                key
                for key, stored in matching_runs.items()
                if stored.get("correlation_run_id") is None
            }
            if requested_run is None
            else {requested_run["run_id"]}
        )
        if requested_run is not None:
            parent_id = requested_run.get("correlation_run_id")
            if parent_id:
                source_run_ids.add(parent_id)
                if parent_id not in run_records:
                    try:
                        parent = get_run(parent_id, history_db)
                        run_records[parent_id] = parent
                        if any(item.get("event_id") == query.event_id for item in parent.get("deliveries", [])):
                            matching_runs[parent_id] = parent
                    except HistoryError as exc:
                        history_warnings.append(str(exc))

        matching_runs = {
            key: stored
            for key, stored in matching_runs.items()
            if key in source_run_ids or stored.get("correlation_run_id") in source_run_ids
        }
        local_runs: list[dict[str, Any]] = []
        timeline: list[dict[str, Any]] = []
        state_checks: list[dict[str, Any]] = []
        for key, stored in matching_runs.items():
            is_replay = stored.get("correlation_run_id") is not None
            deliveries = [
                item for item in stored.get("deliveries", [])
                if item.get("event_id") == query.event_id
            ]
            if not deliveries:
                continue
            correlation = None
            if requested_run is not None and key == requested_run["run_id"] and scenario is not None:
                correlation = _receiver_evidence_local_correlation(
                    query.event_id,
                    stored,
                    scenario,
                )
            local_runs.append(
                {
                    "run_id": key,
                    "correlation_run_id": stored.get("correlation_run_id"),
                    "kind": "replay" if is_replay else "source_run",
                    "scenario": stored.get("scenario"),
                    "scenario_fingerprint": stored.get("scenario_fingerprint"),
                    "started_at": stored.get("started_at"),
                    "target": _normalized_target(stored.get("target")),
                    "summary": stored.get("summary"),
                    "local_correlation": (
                        correlation
                        if correlation is not None
                        else {
                            "status": "not_verified",
                            "reason": (
                                "Supply run_id and scenario_path together to verify the stored "
                                "scenario fingerprint and event-to-delivery link."
                            ),
                        }
                    ),
                    "deliveries": [
                        {
                            "event_type": item.get("event_type"),
                            "event_id": item.get("event_id"),
                            "duplicate_index": item.get("duplicate_index", 0),
                            "passed": bool(item.get("passed")),
                            "attempts": [
                                _attempt_summary(attempt)
                                for attempt in item.get("attempts", [])
                            ],
                            "diagnosis": (
                                _diagnose_delivery(item)
                                if not item.get("passed")
                                else None
                            ),
                        }
                        for item in deliveries
                    ],
                }
            )
            for item in deliveries:
                timeline.append(
                    {
                        "timestamp": stored.get("started_at"),
                        "timestamp_basis": "hookstorm_run_started_at",
                        "kind": "hookstorm_replay" if is_replay else "hookstorm_run",
                        "source": "hookstorm_local_history",
                        "run_id": key,
                        "correlation_run_id": stored.get("correlation_run_id"),
                        "event_id": query.event_id,
                        "event_type": item.get("event_type"),
                        "duplicate_index": item.get("duplicate_index", 0),
                        "passed": bool(item.get("passed")),
                        "attempt_count": len(item.get("attempts", [])),
                        "diagnosis": (
                            _diagnose_delivery(item)
                            if not item.get("passed")
                            else None
                        ),
                    }
                )

            guard = stored.get("idempotency_guard")
            if isinstance(guard, dict) and guard.get("event_id") == query.event_id:
                for phase, label in (
                    ("pre_replay_probe", "before_replay"),
                    ("post_replay_probe", "after_replay"),
                ):
                    probe = guard.get(phase, {})
                    state_checks.append(
                        {
                            "run_id": key,
                            "source_run_id": guard.get("source_run_id"),
                            "event_id": query.event_id,
                            "event_type": guard.get("event_type"),
                            "stage": label,
                            "performed": probe.get("performed"),
                            "method": probe.get("method"),
                            "target": probe.get("target"),
                            "status_code": probe.get("status_code"),
                            "latency_ms": probe.get("latency_ms"),
                            "passed": probe.get("passed"),
                            "expected_status": probe.get("expected_status"),
                            "expected_json": probe.get("expected_json"),
                            "guard_verified": guard.get("verified"),
                        }
                    )
            verification = stored.get("verification")
            if isinstance(verification, dict):
                state_checks.append(
                    {
                        "run_id": key,
                        "event_id": query.event_id,
                        "stage": "scenario_post_run_verification",
                        "method": verification.get("method"),
                        "target": verification.get("target"),
                        "status_code": verification.get("status_code"),
                        "latency_ms": verification.get("latency_ms"),
                        "passed": verification.get("passed"),
                    }
                )

        def _within_receiver_window(timestamp: Any) -> bool | None:
            if not isinstance(timestamp, str):
                return None
            try:
                timestamp_ns = parse_rfc3339_timestamp_ns(
                    timestamp,
                    "provider timeline timestamp",
                )
            except ReceiverEvidenceError:
                return None
            return start_ns <= timestamp_ns < end_ns

        provider_evidence: dict[str, Any] | None = None
        provider_timeline: list[dict[str, Any]] = []
        if provider_source is not None:
            try:
                if provider_source == "github":
                    with GitHubWebhookAdapter(client=github_http_client) as adapter:
                        external = adapter.get_delivery(
                            github_owner,
                            github_repo,
                            github_hook_id,
                            github_delivery_id,
                        )
                    request_headers = external.get("request", {}).get("headers", {})
                    requested_delivery_id_matches = (
                        (
                            external.get("guid") == provider_delivery_id
                            and request_headers.get("x-github-delivery") == provider_delivery_id
                        )
                        if provider_delivery_id is not None
                        else None
                    )
                    correlation = (
                        _correlate_github_delivery(external, requested_run, scenario)
                        if requested_run is not None and scenario is not None
                        else None
                    )
                    if correlation is not None and requested_delivery_id_matches is False:
                        correlation = {
                            **correlation,
                            "status": "partial",
                            "provider_delivery_id_matches_requested": False,
                        }
                    elif correlation is not None:
                        correlation = {
                            **correlation,
                            "provider_delivery_id_matches_requested": requested_delivery_id_matches,
                        }
                    provider_evidence = {
                        "provider": "github",
                        "source": "github_repository_webhook_delivery_api",
                        "status": (
                            "identity_mismatch"
                            if requested_delivery_id_matches is False
                            else "observed"
                        ),
                        "complete": True,
                        "count": 1,
                        "identity_match": requested_delivery_id_matches,
                        "records": [external],
                        "correlation": correlation,
                        "limitations": [
                            "This is one repository webhook delivery attempt, not receiver-side application evidence.",
                            "The GUID and allowlisted request header are checked against provider_delivery_id when supplied.",
                            "A provider HTTP status records the observed response; it does not prove an internal receiver root cause.",
                        ],
                    }
                    provider_timeline.append(
                        {
                            "timestamp": external.get("delivered_at"),
                            "timestamp_basis": "github_delivered_at",
                            "within_receiver_query_window": _within_receiver_window(
                                external.get("delivered_at")
                            ),
                            "kind": "provider_delivery_attempt",
                            "source": "github_repository_webhook_delivery_api",
                            "provider": "github",
                            "provider_delivery_id": external.get("guid"),
                            "provider_record_id": external.get("delivery_id"),
                            "event_id": (
                                query.event_id
                                if correlation is not None and correlation.get("status") == "confirmed"
                                else None
                            ),
                            "event_type": (
                                ".".join(
                                    value for value in (external.get("event"), external.get("action"))
                                    if isinstance(value, str) and value
                                )
                                or external.get("event")
                            ),
                            "status": external.get("status"),
                            "status_code": external.get("status_code"),
                            "duration_ms": (
                                round(float(external["duration_seconds"]) * 1000, 2)
                                if isinstance(external.get("duration_seconds"), (int, float))
                                and not isinstance(external.get("duration_seconds"), bool)
                                and 0 <= external["duration_seconds"] <= 86_400
                                else None
                            ),
                            "redelivery": external.get("redelivery"),
                            "correlation_status": (
                                correlation.get("status") if correlation is not None else "not_requested"
                            ),
                        }
                    )

                elif provider_source == "stripe":
                    with StripeEventAdapter(client=stripe_http_client) as adapter:
                        external = adapter.get_event(query.event_id)
                    request_id_matches = (
                        request_id is None or external.get("request_id") == request_id
                    )
                    delivery_id_matches = (
                        provider_delivery_id is None
                        or external.get("event_id") == provider_delivery_id
                    )
                    correlation = (
                        _correlate_stripe_event(external, requested_run, scenario)
                        if requested_run is not None and scenario is not None
                        else None
                    )
                    identity_match = request_id_matches and delivery_id_matches
                    if correlation is not None and not identity_match:
                        correlation = {
                            **correlation,
                            "status": "partial",
                            "requested_identity_matches": False,
                        }
                    elif correlation is not None:
                        correlation = {
                            **correlation,
                            "requested_identity_matches": True,
                        }
                    created = external.get("created")
                    try:
                        created_at = (
                            datetime.fromtimestamp(created, tz=UTC).isoformat().replace("+00:00", "Z")
                            if isinstance(created, int) and not isinstance(created, bool)
                            else None
                        )
                    except (OverflowError, OSError, ValueError):
                        created_at = None
                    provider_evidence = {
                        "provider": "stripe",
                        "source": "stripe_events_api",
                        "status": "identity_mismatch" if not identity_match else "observed",
                        "complete": True,
                        "count": 1,
                        "identity_match": identity_match,
                        "records": [external],
                        "correlation": correlation,
                        "delivery_attempt_history_available": False,
                        "limitations": [
                            "The Stripe Events API returns a canonical Event object, not an endpoint delivery attempt.",
                            "pending_webhooks is account-wide and is not evidence that a particular endpoint failed.",
                            "This event-created marker must not be interpreted as a provider delivery or receiver response.",
                        ],
                    }
                    provider_timeline.append(
                        {
                            "timestamp": created_at,
                            "timestamp_basis": "stripe_event_created_epoch_seconds",
                            "within_receiver_query_window": _within_receiver_window(created_at),
                            "kind": "provider_event_created",
                            "source": "stripe_events_api",
                            "provider": "stripe",
                            "event_id": external.get("event_id"),
                            "event_type": external.get("event_type"),
                            "pending_webhooks": external.get("pending_webhooks"),
                            "livemode": external.get("livemode"),
                            "delivery_attempt_history_available": False,
                            "correlation_status": (
                                correlation.get("status") if correlation is not None else "not_requested"
                            ),
                        }
                    )

                else:
                    adapter = ShopifyAppLogsAdapter(runner=shopify_cli_runner)
                    external_records = adapter.list_webhook_deliveries(
                            since=shopify_since,
                            until=shopify_until,
                            limit=query.limit,
                            status=shopify_status,
                            store=shopify_store,
                            client_id=shopify_client_id,
                            cwd=str(root),
                        )
                    matched_records = [
                        record
                        for record in external_records
                        if record.get("event_id") == query.event_id
                        and (request_id is None or record.get("request_id") == request_id)
                        and (
                            provider_delivery_id is None
                            or record.get("delivery_id") == provider_delivery_id
                        )
                    ]
                    if requested_run is not None and scenario is not None:
                        matched_records = [
                            {
                                **record,
                                "correlation": _correlate_shopify_delivery(
                                    record,
                                    requested_run,
                                    scenario,
                                ),
                            }
                            for record in matched_records
                        ]
                    shopify_complete = len(external_records) < query.limit
                    provider_evidence = {
                        "provider": "shopify",
                        "source": "shopify_cli_app_logs",
                        "status": "observed" if matched_records else "no_match",
                        "complete": shopify_complete,
                        "count": len(matched_records),
                        "searched_count": len(external_records),
                        "records": matched_records,
                        "query": {
                            "since": shopify_since,
                            "until": shopify_until,
                            "status": shopify_status,
                            "store": shopify_store,
                            "client_id": shopify_client_id,
                            "event_id": query.event_id,
                            "request_id": request_id,
                            "provider_delivery_id": provider_delivery_id,
                        },
                        "limitations": [
                            "Shopify CLI logs are provider-side webhook delivery records; the bounded CLI query may omit older attempts.",
                            "A result count equal to the requested limit is treated as incomplete because additional records may exist.",
                            "Provider status codes describe the HTTP boundary and do not establish a receiver-side root cause.",
                        ],
                    }
                    for record in matched_records:
                        correlation = record.get("correlation")
                        provider_timeline.append(
                            {
                                "timestamp": record.get("timestamp"),
                                "timestamp_basis": "shopify_delivery_timestamp",
                                "within_receiver_query_window": _within_receiver_window(
                                    record.get("timestamp")
                                ),
                                "kind": "provider_delivery_attempt",
                                "source": "shopify_cli_app_logs",
                                "provider": "shopify",
                                "provider_delivery_id": record.get("delivery_id"),
                                "event_id": record.get("event_id"),
                                "event_type": record.get("topic"),
                                "request_id": record.get("request_id"),
                                "status": record.get("status"),
                                "status_code": record.get("status_code"),
                                "duration_ms": record.get("duration_ms"),
                                "attempt": record.get("attempt"),
                                "correlation_status": (
                                    correlation.get("status")
                                    if isinstance(correlation, dict)
                                    else "not_requested"
                                ),
                            }
                        )
            except ProviderSourceError as exc:
                provider_evidence = {
                    "provider": provider_source,
                    "status": "error",
                    "complete": False,
                    "count": 0,
                    "error": str(exc),
                    "records": [],
                }

        receiver_timeline = [
            {
                "timestamp": record.get("timestamp"),
                "timestamp_basis": "receiver_log_timestamp",
                "kind": "receiver_log",
                "source": source,
                "provider": record.get("provider"),
                "provider_delivery_id": record.get("provider_delivery_id"),
                "event_id": record.get("event_id"),
                "event_type": record.get("event_type"),
                "request_id": record.get("request_id"),
                "trace_id": record.get("trace_id"),
                "span_id": record.get("span_id"),
                "component": record.get("component"),
                "severity": record.get("severity"),
                "outcome": record.get("outcome"),
                "error_code": record.get("error_code"),
            }
            for source, record in source_records
        ]
        timeline = receiver_timeline + timeline + provider_timeline

        def _timeline_sort_key(item: dict[str, Any]) -> tuple[int, str, str]:
            raw_timestamp = item.get("timestamp")
            try:
                timestamp_ns = (
                    parse_rfc3339_timestamp_ns(raw_timestamp, "timeline timestamp")
                    if isinstance(raw_timestamp, str)
                    else 2**63
                )
            except ReceiverEvidenceError:
                timestamp_ns = 2**63
            return timestamp_ns, item["kind"], item.get("run_id", "")

        timeline.sort(key=_timeline_sort_key)
        timeline_truncated = len(timeline) > 400
        timeline = timeline[:400]

        replay_attempt_report = None
        replay_attempt_history_complete = True
        if run_id is not None:
            try:
                replay_attempt_report = get_replay_attempt(
                    run_id,
                    query.event_id,
                    history_db,
                )
            except HistoryError:
                replay_attempt_history_complete = False
                history_warnings.append(
                    "Guarded replay-attempt state could not be read from local history."
                )

        local_history_report = {
            "lookback_runs": lookback_runs,
            "searched_runs": len(summaries),
            "matching_runs": len(local_runs),
            "runs": local_runs,
            "warnings": history_warnings[:20],
            "lookback_may_be_incomplete": len(summaries) == lookback_runs,
            "replay_attempt": replay_attempt_report,
            "replay_attempt_history_complete": replay_attempt_history_complete,
        }
        consistency_report = build_evidence_consistency_report(
            event_id=query.event_id,
            receiver_evidence=evidence_report,
            provider_evidence=provider_evidence,
            local_history=local_history_report,
            idempotency_state_checks=state_checks,
        )
        root_cause_explanation = build_root_cause_explanation(
            event_id=query.event_id,
            receiver_evidence=evidence_report,
            provider_evidence=provider_evidence,
            local_history=local_history_report,
            consistency_report=consistency_report,
        )
        replay_target_validation = "not_checked"
        if requested_run is not None:
            try:
                _validate_replay_target(requested_run.get("target"))
                replay_target_validation = "loopback"
            except (TypeError, ValueError):
                replay_target_validation = "blocked"
        scenario_verify = scenario.get("verify") if scenario is not None else None
        scenario_has_idempotency_guard = bool(
            isinstance(scenario_verify, dict)
            and isinstance(scenario_verify.get("url"), str)
            and scenario_verify.get("url")
        )
        replay_recommendation = build_replay_recommendation(
            event_id=query.event_id,
            local_history=local_history_report,
            selected_run_id=run_id,
            scenario_path=scenario_path,
            scenario_has_idempotency_guard=scenario_has_idempotency_guard,
            target_validation=replay_target_validation,
            replay_enabled=replay_allowed,
            idempotency_state_checks=state_checks,
        )

        proof_boundaries = {
            "receiver_root_cause": evidence_report["root_cause"],
            "provider_evidence": (
                "Provider records are shown as separate observations. GitHub and Shopify records represent "
                "provider delivery attempts; Stripe Events represent canonical event creation only and never "
                "stand in for endpoint delivery-attempt history."
            ),
            "local_run_link": (
                "confirmed_only_with_run_id_and_matching_scenario_fingerprint"
                if run_id is not None
                else "observed_event_id_match_only"
            ),
            "provider_delivery_logs": (
                "Provider-side GitHub/Shopify records are included only when provider_source is explicitly "
                "selected. Stripe contributes a canonical Event-created marker, not an endpoint delivery attempt."
            ),
            "state_checks": (
                "Pre/post idempotency probe results are shown only when the guarded replay "
                "stored them in local history. Probe assertions and response bodies are never persisted."
            ),
        }
        unified_report = build_unified_investigation_report(
            event_id=query.event_id,
            receiver_evidence=evidence_report,
            provider_evidence=provider_evidence,
            local_history=local_history_report,
            consistency_report=consistency_report,
            root_cause_explanation=root_cause_explanation,
            replay_recommendation=replay_recommendation,
            timeline=timeline,
            timeline_truncated=timeline_truncated,
            query_window={
                "start": start,
                "end": end,
                "max_hours": 24,
                "limit_per_source": query.limit,
            },
            proof_boundaries=proof_boundaries,
        )
        return {
            "event_id": query.event_id,
            "query_window": {
                "start": start,
                "end": end,
                "max_hours": 24,
                "limit_per_source": query.limit,
            },
            "identity_filters": {
                "provider": query.provider,
                "provider_delivery_id": query.provider_delivery_id,
                "request_id": query.request_id,
            },
            "receiver_evidence": evidence_report,
            "source_selection": source_selection,
            "provider_selection": provider_selection,
            "local_history": local_history_report,
            "timeline": timeline,
            "timeline_truncated": timeline_truncated,
            "idempotency_state_checks": state_checks,
            "provider_evidence": provider_evidence,
            "evidence_consistency": consistency_report,
            "root_cause_explanation": root_cause_explanation,
            "replay_recommendation": replay_recommendation,
            "investigation_report": unified_report,
            "proof_boundaries": proof_boundaries,
            "read_only": True,
        }


    # Expose the exact same registered, read-only MCP tool to the optional local
    # browser console. This avoids a second provider/evidence correlation engine.
    _LOCAL_INVESTIGATION_HANDLERS[id(server)] = hookstorm_investigate_delivery


    @server.tool()
    async def hookstorm_replay_with_idempotency_guard(
        run_id: str,
        scenario_path: str,
        event_id: str,
        target: str,
        expected_unprocessed_json: dict[str, Any],
        expected_processed_json: dict[str, Any],
        confirm: bool = False,
    ) -> dict[str, Any]:
        """Preview or replay one failed event with a durable single-attempt guard."""
        run = get_run(run_id, history_db)
        path, scenario = _load_scenario(scenario_path, root)
        safe_target = _validate_replay_target(target)
        event, checks = _prepare_replay(
            run=run,
            scenario=scenario,
            event_id=event_id,
            target=safe_target,
            allow_scenario_change=False,
            allow_target_change=False,
        )
        verify_config = scenario.get("verify")
        if verify_config is None:
            raise ValueError(
                "The scenario must define a read-only verify.url and environment-backed auth, "
                "so idempotency can be checked before and after replay."
            )
        if verify_config.get("url", "").find("?") >= 0:
            raise ValueError("The idempotency probe URL must not contain a query string")
        for label, expected in (
            ("expected_unprocessed_json", expected_unprocessed_json),
            ("expected_processed_json", expected_processed_json),
        ):
            if not isinstance(expected, dict):
                raise ValueError(f"{label} must be a JSON object")
            canonical_json_fingerprint(expected)
        before_fingerprint, _ = canonical_json_fingerprint(expected_unprocessed_json)
        after_fingerprint, _ = canonical_json_fingerprint(expected_processed_json)
        if before_fingerprint == after_fingerprint:
            raise ValueError(
                "The expected unprocessed and processed states must be different"
            )

        probe_fields = (
            "performed",
            "method",
            "target",
            "status_code",
            "latency_ms",
            "expected_status",
            "expected_json",
            "passed",
            "error",
            "state",
            "event_id",
            "event_type",
            "correlation_run_id",
        )

        def _probe_summary(value: dict[str, Any]) -> dict[str, Any]:
            return {key: value[key] for key in probe_fields if key in value}

        preview = {
            "executed": False,
            "execution_started": False,
            "request_may_have_been_sent": False,
            "retry_allowed": True,
            "replay_enabled": replay_allowed,
            "requires_confirmation": True,
            "source_run_id": run_id,
            "scenario": path.name,
            "event_type": event["id"],
            "event_id": event_id,
            "target": safe_target,
            "failed_deliveries_found": checks["failed_deliveries_found"],
            "scenario_changed": checks["scenario_changed"],
            "target_changed": checks["target_changed"],
            "idempotency_guard": {
                "enabled": True,
                "probe_target": verify_config["url"].split("?", 1)[0],
                "expected_unprocessed_state": expected_unprocessed_json,
                "expected_processed_state": expected_processed_json,
                "receiver_must_deduplicate_by_event_id": True,
            },
        }
        before = await probe_business_state(
            verify_config,
            run_id,
            event_id=event_id,
            event_type=event["id"],
            expected_json=expected_unprocessed_json,
        )
        preview["pre_replay_probe"] = before
        if not before["passed"]:
            preview["blocked"] = True
            preview["reason_code"] = "pre_replay_state_mismatch"
            preview["retry_allowed"] = False
            preview["message"] = (
                "No webhook request was sent. The read-only pre-replay probe did not match "
                "the expected unprocessed state. Investigate the state endpoint; do not retry blindly."
            )
            return preview
        preview["blocked"] = False
        if not replay_allowed:
            preview["message"] = (
                "The pre-replay idempotency check passed, but replay is disabled. Set "
                "HOOKSTORM_MCP_ENABLE_REPLAY=1 in the MCP server environment after reviewing "
                "the loopback test boundary."
            )
            return preview
        if not confirm:
            preview["message"] = (
                "The read-only pre-replay state matches. No webhook request was sent. "
                "Set confirm=true only after reviewing the event, destination, and both state assertions."
            )
            return preview

        # Check legacy replay history before creating the new permanent reservation.
        # If the bounded scan cannot prove completeness, fail closed.
        try:
            legacy_replays = find_linked_replay_runs(run_id, event_id, history_db)
        except HistoryError as exc:
            return {
                **preview,
                "blocked": True,
                "reason_code": "replay_history_unavailable",
                "retry_allowed": False,
                "message": (
                    "No webhook request was sent. HookStorm could not verify whether this event "
                    "was replayed previously; inspect and repair local history before retrying."
                ),
                "history_error_type": type(exc).__name__,
            }
        if legacy_replays["matching_run_ids"]:
            return {
                **preview,
                "blocked": True,
                "reason_code": "prior_replay_exists",
                "retry_allowed": False,
                "prior_replay_run_ids": legacy_replays["matching_run_ids"][:20],
                "message": (
                    "No webhook request was sent. A linked replay already exists in local history. "
                    "Inspect its result and idempotency checks before considering another attempt."
                ),
            }
        if not legacy_replays["complete"]:
            return {
                **preview,
                "blocked": True,
                "reason_code": "replay_history_incomplete",
                "retry_allowed": False,
                "message": (
                    "No webhook request was sent. The bounded local-history scan could not prove "
                    "that no earlier replay exists. Review or archive history before retrying."
                ),
                "inspected_history_runs": legacy_replays["inspected_runs"],
            }

        attempt_id = uuid.uuid4().hex
        claimed, reservation = claim_replay_attempt(
            run_id,
            event_id,
            attempt_id,
            history_db,
        )
        if not claimed:
            return {
                **preview,
                "blocked": True,
                "reason_code": "replay_already_reserved",
                "retry_allowed": False,
                "existing_replay_attempt": reservation,
                "message": (
                    "No webhook request was sent by this call. A replay attempt for this source "
                    "run and event is already reserved or has already run. Its outcome may be "
                    "uncertain; inspect the durable replay-attempt record and receiver business state. "
                    "HookStorm will not release the reservation automatically."
                ),
            }

        selected_scenario = {
            **scenario,
            "events": [{**event, "schedule_after_ms": 0}],
            "verify": None,
        }
        try:
            result = await run_scenario(
                selected_scenario,
                safe_target,
                correlation_run_id=run_id,
            )
        except Exception as exc:
            # A transport exception may happen after the receiver processed the request.
            # Never release the reservation or suggest an automatic retry.
            try:
                reservation = update_replay_attempt(
                    run_id,
                    event_id,
                    attempt_id,
                    state="outcome_unknown",
                    detail_code="send_outcome_unknown",
                    path=history_db,
                )
                reservation_warning = None
            except HistoryError as history_exc:
                reservation_warning = type(history_exc).__name__
            return {
                "executed": False,
                "execution_started": True,
                "execution_status": "outcome_unknown",
                "request_may_have_been_sent": True,
                "retry_allowed": False,
                "replay_enabled": True,
                "requires_confirmation": True,
                "blocked": True,
                "reason_code": "send_outcome_unknown",
                "source_run_id": run_id,
                "event_id": event_id,
                "event_type": event["id"],
                "target": safe_target,
                "error_type": type(exc).__name__,
                "replay_attempt": reservation,
                "reservation_update_error_type": reservation_warning,
                "message": (
                    "The replay call ended with an exception after the durable reservation was "
                    "created. The request may have reached the receiver. Do not retry. Inspect "
                    "receiver logs and business state before any manual recovery."
                ),
            }

        # Persist the replay result before performing the post-replay state probe.
        # If the process stops during verification, the run and reservation remain visible.
        preview_probe = _probe_summary(before)
        delivery_success = bool(result["summary"]["success"])
        result["summary"]["success"] = False
        result["idempotency_guard"] = {
            "schema_version": 1,
            "event_id": event_id,
            "event_type": event["id"],
            "source_run_id": run_id,
            "verified": False,
            "pre_replay_probe": preview_probe,
            "post_replay_probe": {
                "performed": False,
                "passed": False,
                "state": "pending",
            },
        }
        try:
            reservation = update_replay_attempt(
                run_id,
                event_id,
                attempt_id,
                state="verification_pending",
                replay_run_id=result["run_id"],
                detail_code="post_probe_pending",
                path=history_db,
            )
            reservation_warning = None
        except HistoryError as exc:
            reservation_warning = type(exc).__name__

        history_saved = False
        history_warning = None
        try:
            save_run(result, history_db)
            history_saved = True
        except HistoryError as exc:
            history_warning = type(exc).__name__

        post_probe_error_type = None
        try:
            after = await probe_business_state(
                verify_config,
                run_id,
                event_id=event_id,
                event_type=event["id"],
                expected_json=expected_processed_json,
            )
        except Exception as exc:
            # The request has already run. A failed verification transport is not a reason to
            # issue another delivery; preserve an explicit unverified state.
            post_probe_error_type = type(exc).__name__
            after = {"performed": False, "passed": False, "state": "unavailable"}

        verified = after.get("passed") is True
        result["summary"]["success"] = bool(delivery_success and verified)
        result["idempotency_guard"] = {
            "schema_version": 1,
            "event_id": event_id,
            "event_type": event["id"],
            "source_run_id": run_id,
            "verified": bool(verified),
            "pre_replay_probe": preview_probe,
            "post_replay_probe": _probe_summary(after),
        }

        try:
            save_run(result, history_db)
            history_saved = True
            history_warning = None
        except HistoryError as exc:
            history_saved = False
            history_warning = type(exc).__name__

        if not history_saved:
            final_state = "history_save_failed"
            detail_code = "run_history_unavailable"
        elif post_probe_error_type is not None:
            final_state = "verification_failed"
            detail_code = "post_probe_transport_error"
        elif verified:
            final_state = "verified"
            detail_code = "post_probe_passed"
        else:
            final_state = "unverified"
            detail_code = "post_probe_mismatch"

        try:
            reservation = update_replay_attempt(
                run_id,
                event_id,
                attempt_id,
                state=final_state,
                replay_run_id=result["run_id"],
                detail_code=detail_code,
                path=history_db,
            )
            reservation_warning = None
        except HistoryError as exc:
            reservation_warning = type(exc).__name__

        return {
            "executed": True,
            "execution_started": True,
            "execution_status": final_state,
            "request_may_have_been_sent": True,
            "retry_allowed": False,
            "replay_enabled": True,
            "requires_confirmation": True,
            "source_run_id": run_id,
            "run_id": result["run_id"],
            "correlation_run_id": result["correlation_run_id"],
            "scenario": result["scenario"],
            "target": result["target"],
            "summary": result["summary"],
            "delivery": [
                {
                    "event_type": item["event_type"],
                    "event_id": item["event_id"],
                    "duplicate_index": item["duplicate_index"],
                    "passed": item["passed"],
                    "attempts": [_attempt_summary(attempt) for attempt in item["attempts"]],
                }
                for item in result["deliveries"]
            ],
            "history_saved": history_saved,
            "history_warning": history_warning,
            "pre_replay_probe": before,
            "post_replay_probe": after,
            "post_replay_probe_error_type": post_probe_error_type,
            "idempotency_verified": bool(verified),
            "replay_attempt": reservation,
            "reservation_update_error_type": reservation_warning,
            "idempotency_boundary": (
                "A durable single-attempt reservation prevents HookStorm from submitting the same "
                "source-run/event pair twice. The business-state assertion verifies the observed "
                "postcondition; the receiver must still enforce atomic deduplication by event ID "
                "against concurrent requests outside this HookStorm process."
            ),
        }


    return server


try:
    # Expose a module-level server object for the MCP Inspector and MCP CLI.
    mcp = create_server()
except RuntimeError:
    # Keep the base HookStorm install importable without the optional MCP extra.
    mcp = None


def main() -> None:
    """Run HookStorm MCP over the local stdio transport."""
    if mcp is None:
        create_server()  # raises the actionable optional-dependency error
        return
    mcp.run()


if __name__ == "__main__":
    main()
