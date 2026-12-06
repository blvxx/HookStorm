from __future__ import annotations

import asyncio
import base64
import socket
import time

import httpcore
import pytest

from hookstorm.config import ScenarioError, load_scenario, validate_scenario
from hookstorm.report import render_html, render_json, render_junit
from hookstorm.runner import (
    MAX_RESPONSE_BODY_BYTES,
    _PinnedNetworkBackend,
    run_scenario,
)


def scenario(*, delivery=None, retry=None, event=None):
    return validate_scenario({
        "version": 1,
        "name": "test scenario",
        "delivery": delivery or {},
        "retry": retry or {},
        "events": [{
            "id": "order.created",
            "event_id": "evt_test_1",
            "payload": {"order_id": 1},
            **(event or {}),
        }],
    })


def test_retries_transient_server_error(receiver) -> None:
    base, state = receiver
    result = asyncio.run(run_scenario(
        scenario(retry={"max_attempts": 3, "backoff_ms": 1}), f"{base}/flaky"
    ))
    assert result["summary"]["success"] is True
    assert len(result["scenario_fingerprint"]) == 64
    assert result["summary"]["attempts"] == 2
    assert [x["status_code"] for x in result["deliveries"][0]["attempts"]] == [503, 200]
    run_id = state["requests"][0]["run_id"]
    assert state["attempts"][(run_id, "evt_test_1")] == 2


def test_retry_on_controls_http_status_retries(receiver) -> None:
    base, state = receiver
    result = asyncio.run(run_scenario(
        scenario(
            retry={"max_attempts": 3, "backoff_ms": 1, "retry_on": [429]},
        ),
        f"{base}/flaky",
    ))

    attempts = result["deliveries"][0]["attempts"]
    assert result["summary"]["success"] is False
    assert [attempt["status_code"] for attempt in attempts] == [503]
    assert state["attempts"][(state["requests"][0]["run_id"], "evt_test_1")] == 1


def test_request_timeouts_are_retried_even_when_retry_on_excludes_statuses(
    receiver,
) -> None:
    base, state = receiver
    data = scenario(
        delivery={"timeout_ms": 150},
        retry={"max_attempts": 2, "backoff_ms": 1, "retry_on": [429]},
    )
    data["run_timeout_ms"] = 2_000

    result = asyncio.run(run_scenario(data, f"{base}/slow-drip"))

    attempts = result["deliveries"][0]["attempts"]
    assert result["summary"]["success"] is False
    assert len(attempts) == 2
    assert [attempt["error"] for attempt in attempts] == [
        "request timed out",
        "request timed out",
    ]
    run_id = state["requests"][0]["run_id"]
    assert state["attempts"][(run_id, "evt_test_1")] == 2




def test_injected_connect_error_fails_before_request_reaches_receiver(receiver) -> None:
    base, state = receiver
    result = asyncio.run(run_scenario(
        scenario(
            delivery={
                "fault_injection": {"connect_error_attempts": [1]}
            },
            retry={"max_attempts": 2, "backoff_ms": 1},
        ),
        base,
    ))

    attempts = result["deliveries"][0]["attempts"]
    assert result["summary"]["success"] is True
    assert len(attempts) == 2
    assert attempts[0]["injected_fault"] == "connect_error"
    assert attempts[0]["status_code"] is None
    assert "before request reached the endpoint" in attempts[0]["error"]
    assert attempts[1]["status_code"] == 200
    assert len(state["requests"]) == 1


def test_injected_response_loss_retries_after_receiver_applies_effect(receiver) -> None:
    base, state = receiver
    result = asyncio.run(run_scenario(
        scenario(
            delivery={
                "fault_injection": {"response_loss_attempts": [1]}
            },
            retry={"max_attempts": 2, "backoff_ms": 1},
            event={
                "expect_json": {"duplicate": True},
            },
        ),
        base,
    ))

    attempts = result["deliveries"][0]["attempts"]
    assert result["summary"]["success"] is True
    assert len(attempts) == 2
    assert attempts[0]["injected_fault"] == "response_loss"
    assert attempts[0]["status_code"] is None
    assert "after the endpoint processed the request" in attempts[0]["error"]
    assert attempts[1]["status_code"] == 200
    assert len(state["requests"]) == 2
    assert state["requests"][0]["event_id"] == state["requests"][1]["event_id"]
    assert len(state["effects"]) == 1


def test_detects_duplicate_idempotency_response(receiver) -> None:
    base, state = receiver
    result = asyncio.run(run_scenario(
        scenario(
            delivery={"duplicate_count": 2},
            event={
                "expect_json": {"duplicate": False},
                "expect_duplicate_json": {"duplicate": True},
            },
        ),
        base,
    ))
    assert result["summary"]["success"] is True
    assert result["summary"]["total_deliveries"] == 3
    assert len(state["requests"]) == 3
    assert all(item["event_id"] == "evt_test_1" for item in state["requests"])


def test_reverse_order_is_applied(receiver) -> None:
    base, state = receiver
    data = {
        "version": 1,
        "name": "reverse",
        "delivery": {"order": "reverse"},
        "retry": {"max_attempts": 1},
        "events": [
            {"id": "first", "event_id": "evt_first", "payload": {}},
            {"id": "second", "event_id": "evt_second", "payload": {}},
        ],
    }
    result = asyncio.run(run_scenario(validate_scenario(data), base))
    assert result["summary"]["success"] is True
    # Delivery.order reverses network arrival but JSON/JUnit data stays in source order.
    assert [request["event_id"] for request in state["requests"]] == ["evt_second", "evt_first"]
    assert [delivery["event_id"] for delivery in result["deliveries"]] == [
        "evt_first",
        "evt_second",
    ]


def test_generates_and_sends_hmac_signature(receiver) -> None:
    base, _ = receiver
    result = asyncio.run(run_scenario(
        scenario(delivery={"signature": "valid"}), f"{base}/signature", secret="test-secret"
    ))
    assert result["summary"]["success"] is True


def test_expected_401_can_be_a_pass(receiver) -> None:
    base, _ = receiver
    result = asyncio.run(run_scenario(
        scenario(delivery={"signature": "invalid"}, event={"expect_status": [401]}),
        f"{base}/signature",
        secret="test-secret",
    ))
    assert result["summary"]["success"] is True
    assert result["deliveries"][0]["attempts"][0]["status_code"] == 401


def test_repeated_runs_get_distinct_run_ids_and_clean_idempotency_state(receiver) -> None:
    base, state = receiver
    test_scenario = scenario(event={"expect_json": {"duplicate": False}})
    first = asyncio.run(run_scenario(test_scenario, base))
    second = asyncio.run(run_scenario(test_scenario, base))
    assert first["summary"]["success"] is True
    assert second["summary"]["success"] is True
    assert len(first["run_id"]) == 32
    assert len(second["run_id"]) == 32
    assert first["run_id"] != second["run_id"]
    assert len({request["run_id"] for request in state["requests"]}) == 2


def test_missing_signature_is_sent_as_absence_and_can_be_expected(receiver) -> None:
    base, _ = receiver
    result = asyncio.run(run_scenario(
        scenario(delivery={"signature": "missing"}, event={"expect_status": [401]}),
        f"{base}/signature",
    ))
    assert result["summary"]["success"] is True


def test_oversized_webhook_response_fails_without_buffering_unbounded_body(receiver) -> None:
    base, _ = receiver
    result = asyncio.run(
        run_scenario(
            scenario(event={"expect_json": {"ok": True}}),
            f"{base}/large",
        )
    )

    attempt = result["deliveries"][0]["attempts"][0]
    assert result["summary"]["success"] is False
    assert attempt["status_code"] == 200
    assert attempt["expected_json"] is False
    assert attempt["error"] == (
        f"response body exceeds the {MAX_RESPONSE_BODY_BYTES // (1024 * 1024)} MiB safety limit"
    )


def test_oversized_business_verification_response_fails(receiver) -> None:
    base, _ = receiver
    data = {
        "version": 1,
        "name": "oversized verification response",
        "events": [{"id": "ping", "event_id": "evt_large_verify", "payload": {}}],
        "verify": {
            "url": f"{base}/state-large",
            "expect_json": {"processed_events": 1},
        },
    }
    result = asyncio.run(run_scenario(validate_scenario(data), base))

    assert result["summary"]["success"] is False
    assert result["verification"]["status_code"] == 200
    assert result["verification"]["expected_json"] is False
    assert result["verification"]["error"] == (
        f"verification response body exceeds the "
        f"{MAX_RESPONSE_BODY_BYTES // (1024 * 1024)} MiB safety limit"
    )


def test_rejects_compressed_webhook_response_before_decompression(receiver) -> None:
    base, state = receiver
    result = asyncio.run(
        run_scenario(
            scenario(event={"expect_json": {"ok": True}}),
            f"{base}/compressed",
        )
    )

    attempt = result["deliveries"][0]["attempts"][0]
    assert result["summary"]["success"] is False
    assert attempt["status_code"] == 200
    assert attempt["error"] == (
        "compressed response bodies are not supported; received Content-Encoding: gzip"
    )
    assert state["requests"][0]["headers"]["Accept-Encoding"] == "identity"


def test_rejects_compressed_verification_response_before_decompression(receiver) -> None:
    base, state = receiver
    data = validate_scenario({
        "version": 1,
        "name": "compressed verification response",
        "events": [{"id": "ping", "event_id": "evt_compressed_verify", "payload": {}}],
        "verify": {
            "url": f"{base}/state-compressed",
            "expect_json": {"processed_events": 1},
        },
    })

    result = asyncio.run(run_scenario(data, base))

    assert result["summary"]["success"] is False
    assert result["verification"]["status_code"] == 200
    assert result["verification"]["error"] == (
        "verification compressed response bodies are not supported; "
        "received Content-Encoding: gzip"
    )
    assert state["verification_requests"][0]["headers"]["Accept-Encoding"] == "identity"


def test_query_parameters_are_not_written_to_report_target(receiver) -> None:
    base, _ = receiver
    result = asyncio.run(run_scenario(
        scenario(),
        f"{base}/webhook?api_key=do-not-store-this",
    ))
    assert result["summary"]["success"] is True
    assert result["target"] == f"{base}/webhook"
    assert "do-not-store-this" not in result["target"]



def test_nested_json_expectations_match_subset(receiver) -> None:
    base, _ = receiver
    result = asyncio.run(run_scenario(
        scenario(event={"expect_json": {"metadata": {"delivery": {"accepted": True}}}}),
        f"{base}/nested",
    ))
    assert result["summary"]["success"] is True


def test_json_boolean_does_not_match_integer(receiver) -> None:
    base, _ = receiver
    result = asyncio.run(run_scenario(
        scenario(event={"expect_json": {"ok": 1}}),
        f"{base}/nested",
    ))
    assert result["summary"]["success"] is False
    assert result["deliveries"][0]["attempts"][0]["expected_json"] is False

def test_custom_content_type_replaces_default_without_duplicate_header(receiver) -> None:
    base, state = receiver
    result = asyncio.run(run_scenario(
        scenario(event={"headers": {"content-type": "application/custom+json"}}),
        base,
    ))

    assert result["summary"]["success"] is True
    content_types = [
        value
        for key, value in state["requests"][0]["headers"].items()
        if key.lower() == "content-type"
    ]
    assert content_types == ["application/custom+json"]




def test_concurrency_limit_runs_events_in_parallel_and_keeps_report_order(receiver) -> None:
    base, state = receiver
    data = {
        "version": 1,
        "name": "concurrent delivery",
        "delivery": {"concurrency": 2},
        "retry": {"max_attempts": 1},
        "events": [
            {"id": f"event.{index}", "event_id": f"evt_{index}", "payload": {}}
            for index in range(4)
        ],
    }
    result = asyncio.run(run_scenario(validate_scenario(data), f"{base}/slow"))
    assert result["summary"]["success"] is True
    assert state["max_active"] == 2
    assert [item["event_id"] for item in result["deliveries"]] == [
        "evt_0", "evt_1", "evt_2", "evt_3"
    ]



def test_unexpected_worker_failure_cancels_and_joins_sibling_deliveries(
    receiver, monkeypatch
) -> None:
    base, _state = receiver
    sibling_started = asyncio.Event()
    sibling_cancelled = asyncio.Event()

    async def fail_one_worker(response):
        event_id = response.request.headers["X-Event-ID"]
        if event_id == "evt_sibling":
            sibling_started.set()
            try:
                await asyncio.Event().wait()
            finally:
                sibling_cancelled.set()
        if event_id == "evt_boom":
            await sibling_started.wait()
            raise RuntimeError("unexpected response processing failure")
        return b'{"ok":true}', None

    monkeypatch.setattr(
        "hookstorm.runner._read_limited_response_body", fail_one_worker
    )
    data = validate_scenario({
        "version": 1,
        "name": "cancel sibling on worker error",
        "delivery": {"concurrency": 2},
        "events": [
            {"id": "boom", "event_id": "evt_boom", "payload": {}},
            {"id": "sibling", "event_id": "evt_sibling", "payload": {}},
        ],
    })

    async def exercise() -> None:
        with pytest.raises(
            RuntimeError, match="unexpected response processing failure"
        ):
            await run_scenario(data, f"{base}/slow")
        assert sibling_cancelled.is_set()

    asyncio.run(exercise())



def test_missing_hmac_secret_fails_before_sending_any_requests(receiver, monkeypatch) -> None:
    base, state = receiver
    monkeypatch.delenv("HOOKSTORM_SECRET", raising=False)
    data = {
        "version": 1,
        "name": "signature preflight",
        "events": [
            {"id": "first", "event_id": "evt_first", "payload": {}},
            {
                "id": "signed",
                "event_id": "evt_signed",
                "payload": {},
                "delivery": {"signature": "valid"},
            },
        ],
    }
    with pytest.raises(ValueError, match="requires HOOKSTORM_SECRET"):
        asyncio.run(run_scenario(validate_scenario(data), base, secret=None))
    assert state["requests"] == []



@pytest.mark.parametrize("provider", ["stripe", "github", "shopify"])
def test_provider_signature_headers_are_accepted(receiver, provider: str) -> None:
    base, state = receiver
    result = asyncio.run(run_scenario(
        scenario(
            delivery={"signature": "valid", "signature_provider": provider},
            event={
                "expect_status": [200],
                "expect_json": {"ok": True, "provider": provider},
            },
        ),
        f"{base}/signature/{provider}",
        secret="test-secret",
    ))
    assert result["summary"]["success"] is True
    headers = {key.lower(): value for key, value in state["requests"][0]["headers"].items()}
    if provider == "stripe":
        signature = headers["stripe-signature"]
        assert signature.startswith("t=")
        assert ",v1=" in signature
    elif provider == "github":
        assert headers["x-hub-signature-256"].startswith("sha256=")
    else:
        decoded = base64.b64decode(headers["x-shopify-hmac-sha256"], validate=True)
        assert len(decoded) == 32


@pytest.mark.parametrize("provider", ["stripe", "github", "shopify"])
def test_provider_invalid_signatures_are_rejected(receiver, provider: str) -> None:
    base, _ = receiver
    result = asyncio.run(run_scenario(
        scenario(
            delivery={"signature": "invalid", "signature_provider": provider},
            event={"expect_status": [401], "expect_json": {"ok": False}},
        ),
        f"{base}/signature/{provider}",
        secret="test-secret",
    ))
    assert result["summary"]["success"] is True
    assert result["deliveries"][0]["attempts"][0]["status_code"] == 401


def test_stripe_timestamp_offset_can_exercise_receiver_tolerance(receiver) -> None:
    base, state = receiver
    result = asyncio.run(run_scenario(
        scenario(
            delivery={
                "signature": "valid",
                "signature_provider": "stripe",
                "signature_timestamp_offset_seconds": -3600,
            },
            event={"expect_status": [401]},
        ),
        f"{base}/signature/stripe",
        secret="test-secret",
    ))
    assert result["summary"]["success"] is True
    header = {
        key.lower(): value for key, value in state["requests"][0]["headers"].items()
    }["stripe-signature"]
    timestamp = int(header.split(",", 1)[0].split("=", 1)[1])
    assert abs(time.time() - timestamp) >= 3599


def test_provider_signature_header_cannot_be_overridden() -> None:
    with pytest.raises(ScenarioError, match="may not override"):
        scenario(
            delivery={"signature": "valid", "signature_provider": "github"},
            event={"headers": {"X-Hub-Signature-256": "sha256=attacker-controlled"}},
        )

def test_missing_provider_signature_omits_provider_header(receiver) -> None:
    base, state = receiver
    result = asyncio.run(run_scenario(
        scenario(
            delivery={"signature": "missing", "signature_provider": "shopify"},
            event={"expect_status": [401]},
        ),
        f"{base}/signature/shopify",
    ))
    assert result["summary"]["success"] is True
    headers = {key.lower(): value for key, value in state["requests"][0]["headers"].items()}
    assert "x-shopify-hmac-sha256" not in headers



def test_standard_webhooks_signature_matches_the_standard(receiver) -> None:
    base, state = receiver
    key = b"hookstorm-test-standard-webhooks-secret"
    secret = "whsec_" + base64.b64encode(key).decode("ascii")
    result = asyncio.run(run_scenario(
        scenario(
            delivery={"signature": "valid", "signature_provider": "standard_webhooks"},
            event={
                "expect_status": [200],
                "expect_json": {"ok": True, "provider": "standard"},
            },
        ),
        f"{base}/signature/standard",
        secret=secret,
    ))

    assert result["summary"]["success"] is True
    headers = {key.lower(): value for key, value in state["requests"][0]["headers"].items()}
    assert headers["webhook-id"] == "evt_test_1"
    assert headers["webhook-timestamp"].isdigit()
    assert headers["webhook-signature"].startswith("v1,")


def test_standard_webhooks_invalid_signature_is_rejected(receiver) -> None:
    base, _ = receiver
    key = b"hookstorm-test-standard-webhooks-secret"
    secret = "whsec_" + base64.b64encode(key).decode("ascii")
    result = asyncio.run(run_scenario(
        scenario(
            delivery={"signature": "invalid", "signature_provider": "standard_webhooks"},
            event={"expect_status": [401], "expect_json": {"ok": False}},
        ),
        f"{base}/signature/standard",
        secret=secret,
    ))

    assert result["summary"]["success"] is True
    assert result["deliveries"][0]["attempts"][0]["status_code"] == 401


def test_standard_webhooks_stale_timestamp_is_rejected(receiver) -> None:
    base, _ = receiver
    key = b"hookstorm-test-standard-webhooks-secret"
    secret = "whsec_" + base64.b64encode(key).decode("ascii")
    result = asyncio.run(run_scenario(
        scenario(
            delivery={
                "signature": "valid",
                "signature_provider": "standard_webhooks",
                "signature_timestamp_offset_seconds": -3600,
            },
            event={"expect_status": [401], "expect_json": {"ok": False, "provider": "standard"}},
        ),
        f"{base}/signature/standard",
        secret=secret,
    ))

    assert result["summary"]["success"] is True
    assert result["deliveries"][0]["attempts"][0]["status_code"] == 401


def test_standard_webhooks_retry_reuses_id_and_refreshes_attempt_timestamp(receiver) -> None:
    base, state = receiver
    key = b"hookstorm-test-standard-webhooks-secret"
    secret = "whsec_" + base64.b64encode(key).decode("ascii")
    result = asyncio.run(run_scenario(
        scenario(
            delivery={"signature": "valid", "signature_provider": "standard_webhooks"},
            retry={"max_attempts": 2, "backoff_ms": 1_100},
            event={"expect_json": {"ok": True}},
        ),
        f"{base}/signature/standard-flaky",
        secret=secret,
    ))

    assert result["summary"]["success"] is True
    assert [attempt["status_code"] for attempt in result["deliveries"][0]["attempts"]] == [
        503, 200
    ]
    first, second = [
        {key.lower(): value for key, value in request["headers"].items()}
        for request in state["requests"]
    ]
    assert first["webhook-id"] == second["webhook-id"] == "evt_test_1"
    assert int(second["webhook-timestamp"]) > int(first["webhook-timestamp"])


@pytest.mark.parametrize("secret", ["not-a-whsec-secret", "whsec_!!!!", "whsec_YQ=="])
def test_standard_webhooks_invalid_secret_fails_before_sending(receiver, secret: str) -> None:
    base, state = receiver
    data = scenario(
        delivery={"signature": "valid", "signature_provider": "standard_webhooks"}
    )

    with pytest.raises(ValueError, match="Standard Webhooks"):
        asyncio.run(run_scenario(data, f"{base}/signature/standard", secret=secret))

    assert state["requests"] == []


def test_response_lost_after_business_commit_retries_without_duplicate_effect(receiver) -> None:
    base, state = receiver
    data = validate_scenario({
        "version": 1,
        "name": "commit succeeded but acknowledgement was lost",
        "retry": {"max_attempts": 2, "backoff_ms": 1},
        "events": [{
            "id": "order.created",
            "event_id": "evt_commit_ack_lost",
            "payload": {"order_id": 42},
            "expect_json": {"duplicate": True, "effect_applied": False},
        }],
        "verify": {
            "url": f"{base}/state",
            "expect_json": {"processed_events": 1},
        },
    })

    result = asyncio.run(run_scenario(data, f"{base}/commit-then-drop"))

    assert result["summary"]["success"] is True
    attempts = result["deliveries"][0]["attempts"]
    assert len(attempts) == 2
    assert attempts[0]["status_code"] is None
    assert attempts[0]["error"].startswith("request error:")
    assert attempts[1]["status_code"] == 200
    assert result["verification"]["passed"] is True
    run_id = result["run_id"]
    assert len([key for key in state["effects"] if key[0] == run_id]) == 1
    assert state["attempts"][(run_id, "evt_commit_ack_lost")] == 2


def test_business_state_verification_checks_unique_side_effects(receiver) -> None:
    base, state = receiver
    data = validate_scenario({
        "version": 1,
        "name": "real idempotency check",
        "delivery": {"duplicate_count": 2},
        "events": [{
            "id": "order.created",
            "event_id": "evt_order_42",
            "payload": {"order_id": 42},
            "expect_json": {"duplicate": False},
            "expect_duplicate_json": {"duplicate": True},
        }],
        "verify": {
            "url": f"{base}/state",
            "expect_json": {"processed_events": 1},
        },
    })

    result = asyncio.run(run_scenario(data, base))

    assert result["summary"]["success"] is True
    assert result["summary"]["total_deliveries"] == 3
    assert result["verification"]["method"] == "GET"
    assert result["verification"]["passed"] is True
    run_id = result["run_id"]
    assert len([key for key in state["effects"] if key[0] == run_id]) == 1


def test_failed_business_state_verification_fails_the_run(receiver) -> None:
    base, _ = receiver
    data = validate_scenario({
        "version": 1,
        "name": "business state mismatch",
        "events": [{
            "id": "order.created",
            "event_id": "evt_order_43",
            "payload": {"order_id": 43},
        }],
        "verify": {
            "url": f"{base}/state",
            "expect_json": {"processed_events": 2},
        },
    })

    result = asyncio.run(run_scenario(data, base))

    assert result["deliveries"][0]["passed"] is True
    assert result["verification"]["passed"] is False
    assert result["verification"]["expected_json"] is False
    assert result["summary"]["success"] is False


def test_verification_timeout_is_an_absolute_deadline_for_slow_drip_responses(receiver) -> None:
    base, _state = receiver
    data = validate_scenario({
        "version": 1,
        "name": "absolute verification timeout",
        "events": [{"id": "ping", "event_id": "evt_slow_verify", "payload": {}}],
        "verify": {
            "url": f"{base}/state-slow-drip",
            "timeout_ms": 150,
            "expect_json": {"processed_events": 1},
        },
    })

    result = asyncio.run(run_scenario(data, base))

    verification = result["verification"]
    assert result["summary"]["success"] is False
    assert verification["status_code"] == 200
    assert verification["error"] == "verification request timed out"
    assert verification["latency_ms"] < 300


def test_verification_url_obeys_local_only_safety_before_delivery(receiver) -> None:
    base, state = receiver
    data = validate_scenario({
        "version": 1,
        "name": "unsafe probe",
        "events": [{"id": "ping", "event_id": "evt_unsafe", "payload": {}}],
        "verify": {
            "url": "http://8.8.8.8/state",
            "expect_json": {},
        },
    })

    with pytest.raises(ValueError, match="Remote IP"):
        asyncio.run(run_scenario(data, base))

    assert state["requests"] == []


def test_verification_query_parameters_are_not_in_results(receiver) -> None:
    base, _ = receiver
    data = validate_scenario({
        "version": 1,
        "name": "redacted probe URL",
        "events": [{"id": "ping", "event_id": "evt_redacted", "payload": {}}],
        "verify": {
            "url": f"{base}/state?api_key=do-not-store-this",
            "expect_json": {"processed_events": 1},
        },
    })
    result = asyncio.run(run_scenario(data, base))

    assert result["verification"]["target"] == f"{base}/state"
    assert "do-not-store-this" not in str(result)


def test_verify_bearer_auth_is_sent_but_never_reported(receiver, monkeypatch) -> None:
    base, state = receiver
    token = "bearer-super-secret-token"
    monkeypatch.setenv("HOOKSTORM_VERIFY_TOKEN", token)
    data = validate_scenario({
        "version": 1,
        "name": "bearer verify auth",
        "events": [{"id": "ping", "event_id": "evt_bearer", "payload": {}}],
        "verify": {
            "url": f"{base}/state",
            "expect_json": {"processed_events": 1},
            "auth": {"type": "bearer", "token_env": "HOOKSTORM_VERIFY_TOKEN"},
        },
    })

    result = asyncio.run(run_scenario(data, base))

    assert result["summary"]["success"] is True
    headers = state["verification_requests"][0]["headers"]
    assert headers["Authorization"] == f"Bearer {token}"
    assert token not in render_json(result)
    assert token not in render_html(result)
    assert token not in render_junit(result)


def test_verify_api_key_auth_supports_custom_header(receiver, monkeypatch) -> None:
    base, state = receiver
    key = "api-key-super-secret"
    monkeypatch.setenv("HOOKSTORM_VERIFY_API_KEY", key)
    data = validate_scenario({
        "version": 1,
        "name": "api key verify auth",
        "events": [{"id": "ping", "event_id": "evt_api_key", "payload": {}}],
        "verify": {
            "url": f"{base}/state",
            "expect_json": {"processed_events": 1},
            "auth": {
                "type": "api_key",
                "key_env": "HOOKSTORM_VERIFY_API_KEY",
                "header": "X-Client-Key",
            },
        },
    })

    result = asyncio.run(run_scenario(data, base))

    assert result["summary"]["success"] is True
    headers = state["verification_requests"][0]["headers"]
    assert headers["X-Client-Key"] == key
    assert key not in str(result)


def test_missing_verify_auth_fails_before_sending_webhooks(receiver, monkeypatch) -> None:
    base, state = receiver
    monkeypatch.delenv("HOOKSTORM_VERIFY_TOKEN", raising=False)
    data = validate_scenario({
        "version": 1,
        "name": "missing verify auth",
        "events": [{"id": "ping", "event_id": "evt_missing_auth", "payload": {}}],
        "verify": {
            "url": f"{base}/state",
            "expect_json": {"processed_events": 1},
            "auth": {"type": "bearer", "token_env": "HOOKSTORM_VERIFY_TOKEN"},
        },
    })

    with pytest.raises(ValueError, match="HOOKSTORM_VERIFY_TOKEN"):
        asyncio.run(run_scenario(data, base))

    assert state["requests"] == []
    assert state["verification_requests"] == []


@pytest.mark.parametrize("credential", ["contains whitespace", "invalid\r\nX-Injected: yes"])
def test_invalid_verify_auth_value_fails_before_sending_webhooks(
    receiver, monkeypatch, credential: str
) -> None:
    base, state = receiver
    monkeypatch.setenv("HOOKSTORM_VERIFY_TOKEN", credential)
    data = validate_scenario({
        "version": 1,
        "name": "invalid verify auth",
        "events": [{"id": "ping", "event_id": "evt_invalid_auth", "payload": {}}],
        "verify": {
            "url": f"{base}/state",
            "expect_json": {"processed_events": 1},
            "auth": {"type": "bearer", "token_env": "HOOKSTORM_VERIFY_TOKEN"},
        },
    })

    with pytest.raises(ValueError, match="printable ASCII"):
        asyncio.run(run_scenario(data, base))

    assert state["requests"] == []
    assert state["verification_requests"] == []


def test_authenticated_remote_verification_requires_https(receiver, monkeypatch) -> None:
    base, state = receiver
    monkeypatch.setenv("HOOKSTORM_VERIFY_TOKEN", "test-token")
    data = validate_scenario({
        "version": 1,
        "name": "remote http verify auth",
        "events": [{"id": "ping", "event_id": "evt_remote_http", "payload": {}}],
        "verify": {
            "url": "http://example.com/state",
            "expect_json": {},
            "auth": {"type": "bearer", "token_env": "HOOKSTORM_VERIFY_TOKEN"},
        },
    })

    with pytest.raises(ValueError, match="require HTTPS"):
        asyncio.run(run_scenario(data, base, allow_remote=True))

    assert state["requests"] == []
    assert state["verification_requests"] == []




def test_scheduled_event_waits_before_acquiring_concurrency_slot(receiver) -> None:
    base, state = receiver
    data = validate_scenario({
        "version": 1,
        "name": "independent event schedule",
        "delivery": {"concurrency": 1},
        "events": [
            {
                "id": "delayed.event",
                "event_id": "evt_delayed",
                "schedule_after_ms": 150,
                "payload": {},
            },
            {
                "id": "immediate.event",
                "event_id": "evt_immediate",
                "schedule_after_ms": 0,
                "payload": {},
            },
        ],
    })

    result = asyncio.run(run_scenario(data, base))

    assert result["summary"]["success"] is True
    assert [item["event_id"] for item in state["requests"]] == [
        "evt_immediate",
        "evt_delayed",
    ]
    assert result["deliveries"][0]["schedule_after_ms"] == 150
    assert result["deliveries"][1]["schedule_after_ms"] == 0
    assert result["deliveries"][0]["attempts"][0]["elapsed_ms"] >= 0
    assert "scheduled +150 ms" in render_html(result)



def test_run_timeout_cancels_in_flight_response_processing(receiver, monkeypatch) -> None:
    base, _state = receiver

    async def slow_body(_response):
        await asyncio.sleep(2)
        return b"{}"

    monkeypatch.setattr("hookstorm.runner._read_limited_response_body", slow_body)
    data = validate_scenario({
        "version": 1,
        "name": "runtime deadline",
        "run_timeout_ms": 1_000,
        "delivery": {"timeout_ms": 1_000},
        "events": [{"id": "ping", "event_id": "evt_timeout", "payload": {}}],
    })
    # Bypass the schema budget check to isolate the runner-level hard deadline:
    # an individual request is deliberately allowed more time than the whole run.
    data["delivery"]["timeout_ms"] = 2_000

    with pytest.raises(ValueError, match="exceeded run_timeout_ms=1000"):
        asyncio.run(run_scenario(data, base))


def test_delivery_timeout_is_an_absolute_deadline_for_slow_drip_responses(receiver) -> None:
    base, _state = receiver
    data = validate_scenario({
        "version": 1,
        "name": "absolute delivery timeout",
        "run_timeout_ms": 1_000,
        "delivery": {"timeout_ms": 150},
        "events": [{"id": "ping", "event_id": "evt_slow_drip", "payload": {}}],
    })

    result = asyncio.run(run_scenario(data, f"{base}/slow-drip"))

    attempt = result["deliveries"][0]["attempts"][0]
    assert result["summary"]["success"] is False
    assert attempt["error"] == "request timed out"
    assert attempt["latency_ms"] < 300


def test_deterministic_fault_injection_example_proves_single_effect(receiver) -> None:
    from pathlib import Path

    base, state = receiver
    example_path = (
        Path(__file__).resolve().parents[1]
        / "examples"
        / "deterministic-fault-injection.yaml"
    )
    data = load_scenario(example_path)
    data["verify"]["url"] = base + "/state"

    result = asyncio.run(run_scenario(data, base))

    attempts = result["deliveries"][0]["attempts"]
    assert result["summary"]["success"] is True, {
        "summary": result["summary"],
        "attempts": attempts,
        "verification": result["verification"],
        "receiver_requests": state["requests"],
        "effects": state["effects"],
    }
    assert [attempt.get("injected_fault") for attempt in attempts] == [
        "connect_error",
        "response_loss",
        None,
    ]
    assert [request["event_id"] for request in state["requests"]] == [
        "evt_fault_injection_001",
        "evt_fault_injection_001",
    ]
    assert len(state["effects"]) == 1
    assert result["verification"]["passed"] is True


def test_deeply_nested_webhook_response_fails_cleanly(receiver, monkeypatch) -> None:
    base, _state = receiver
    nested_json = b"[" * 10_000 + b"0" + b"]" * 10_000

    async def read_deep_response(_response):
        return nested_json, None

    monkeypatch.setattr(
        "hookstorm.runner._read_limited_response_body", read_deep_response
    )
    result = asyncio.run(
        run_scenario(
            scenario(event={"expect_json": {"ok": True}}),
            base,
        )
    )

    attempt = result["deliveries"][0]["attempts"][0]
    assert result["summary"]["success"] is False
    assert attempt["status_code"] == 200
    assert attempt["error"] == (
        "response JSON nesting exceeds the maximum depth of 128"
    )



def test_deeply_nested_verification_response_fails_cleanly(
    receiver, monkeypatch
) -> None:
    base, _state = receiver
    nested_json = b"[" * 10_000 + b"0" + b"]" * 10_000

    async def read_deep_response(_response):
        return nested_json, None

    monkeypatch.setattr(
        "hookstorm.runner._read_limited_response_body", read_deep_response
    )
    data = validate_scenario({
        "version": 1,
        "name": "deeply nested verification response",
        "events": [{"id": "ping", "event_id": "evt_deep_verify", "payload": {}}],
        "verify": {
            "url": f"{base}/state",
            "expect_json": {"processed_events": 1},
        },
    })

    result = asyncio.run(run_scenario(data, base))

    assert result["summary"]["success"] is False
    assert result["verification"]["status_code"] == 200
    assert result["verification"]["error"] == (
        "verification response JSON nesting exceeds the maximum depth of 128"
    )


def test_runner_emits_sanitized_progress_for_each_attempt(receiver) -> None:
    base, _state = receiver
    progress = []

    result = asyncio.run(
        run_scenario(
            scenario(retry={"max_attempts": 2, "backoff_ms": 1}),
            f"{base}/flaky",
            on_attempt=progress.append,
        )
    )

    assert result["summary"]["success"] is True
    assert [item["attempt"] for item in progress] == [1, 2]
    assert [item["status_code"] for item in progress] == [503, 200]
    assert [item["state"] for item in progress] == ["retry", "pass"]
    assert progress[0]["retry_delay_ms"] is not None
    assert all(
        set(item) == {
            "event_id", "event_type", "duplicate_index", "attempt",
            "elapsed_ms", "status_code", "latency_ms", "passed", "state",
            "retry_delay_ms", "retry_delay_source", "error_category",
        }
        for item in progress
    )
    assert all("payload" not in item and "headers" not in item for item in progress)


def test_runner_calls_progress_callback_after_each_duplicate_delivery(receiver) -> None:
    base, _state = receiver
    completed = []
    data = scenario(delivery={"duplicate_count": 2})

    result = asyncio.run(run_scenario(data, base, on_delivery=completed.append))

    assert len(completed) == 3
    assert [item["duplicate_index"] for item in completed] == [0, 1, 2]
    assert [item["passed"] for item in completed] == [True, True, True]
    assert completed == result["deliveries"]



def test_runner_connects_only_to_prevalidated_dns_addresses(receiver, monkeypatch) -> None:
    base, state = receiver
    port = int(base.rsplit(":", 1)[1])
    original_getaddrinfo = socket.getaddrinfo
    hostname_lookups = 0

    def rebinding_getaddrinfo(host, service, *args, **kwargs):
        nonlocal hostname_lookups
        if host == "localhost":
            hostname_lookups += 1
            # Both preflight resolutions are loopback. Any additional
            # connection-time resolution would return a non-loopback address.
            address = "127.0.0.1" if hostname_lookups <= 2 else "192.0.2.1"
            return original_getaddrinfo(address, service, *args, **kwargs)
        return original_getaddrinfo(host, service, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", rebinding_getaddrinfo)

    result = asyncio.run(
        run_scenario(
            scenario(),
            f"http://localhost:{port}/webhook",
        )
    )

    assert result["summary"]["success"] is True
    assert hostname_lookups == 2
    assert len(state["requests"]) == 1
    assert state["requests"][0]["headers"]["Host"] == f"localhost:{port}"


def test_pinned_backend_refuses_unvalidated_host_without_dns_fallback() -> None:
    class Backend:
        async def connect_tcp(self, *args, **kwargs):
            raise AssertionError("unvalidated hosts must never reach the network backend")

    backend = _PinnedNetworkBackend(
        Backend(),
        {"approved.example": ("203.0.113.10",)},
    )

    with pytest.raises(httpcore.ConnectError, match="not prevalidated"):
        asyncio.run(backend.connect_tcp("unapproved.example", 443))


def test_pinned_backend_connects_to_approved_ip_not_hostname() -> None:
    class Stream:
        pass

    class Backend:
        calls: list[str] = []

        async def connect_tcp(self, host, port, **kwargs):
            self.calls.append(host)
            return Stream()

    backend_impl = Backend()
    backend = _PinnedNetworkBackend(
        backend_impl,
        {"xn--bcher-kva.de": ("203.0.113.10",)},
    )
    stream = asyncio.run(backend.connect_tcp("XN--BCHER-KVA.DE", 443))

    assert isinstance(stream, Stream)
    assert backend_impl.calls == ["203.0.113.10"]

@pytest.mark.parametrize("secret", ["bad token", "bad.token", "x" * 257])
def test_telegram_invalid_secret_token_is_rejected_before_network(receiver, secret: str) -> None:
    base, state = receiver
    data = scenario(delivery={"signature": "valid", "signature_provider": "telegram"})
    with pytest.raises(ValueError, match="Telegram secret tokens"):
        asyncio.run(run_scenario(data, base, secret=secret))
    assert state["requests"] == []



def test_retry_after_header_controls_retry_wait(receiver, monkeypatch) -> None:
    base, state = receiver
    sleep_calls: list[float] = []

    async def record_sleep(delay: float) -> None:
        sleep_calls.append(delay)

    monkeypatch.setattr("hookstorm.runner.asyncio.sleep", record_sleep)
    result = asyncio.run(
        run_scenario(
            scenario(
                retry={
                    "max_attempts": 2,
                    "backoff_ms": 10,
                    "respect_retry_after": True,
                    "max_retry_after_ms": 5_000,
                }
            ),
            f"{base}/retry-after",
        )
    )

    attempts = result["deliveries"][0]["attempts"]
    assert result["summary"]["success"] is True
    assert len(attempts) == 2
    assert attempts[0]["retry_delay_ms"] == 2_000
    assert attempts[0]["retry_delay_source"] == "retry_after"
    assert sleep_calls == [2.0]
    assert len(state["requests"]) == 2


def test_retry_after_above_limit_skips_retry(receiver) -> None:
    base, state = receiver
    result = asyncio.run(
        run_scenario(
            scenario(
                retry={
                    "max_attempts": 2,
                    "backoff_ms": 10,
                    "respect_retry_after": True,
                    "max_retry_after_ms": 1_000,
                }
            ),
            f"{base}/retry-after",
        )
    )
    attempts = result["deliveries"][0]["attempts"]
    assert result["summary"]["success"] is False
    assert len(attempts) == 1
    assert attempts[0]["error_category"] == "retry_after_limit"
    assert len(state["requests"]) == 1


def test_http_status_failure_is_classified(receiver) -> None:
    base, _state = receiver
    result = asyncio.run(run_scenario(scenario(retry={"max_attempts": 1}), f"{base}/flaky"))
    first = result["deliveries"][0]["attempts"][0]
    assert first["error_category"] == "http_status"


def test_timeout_failure_is_classified(receiver) -> None:
    base, _state = receiver
    result = asyncio.run(
        run_scenario(
            scenario(delivery={"timeout_ms": 20}, retry={"max_attempts": 1}),
            f"{base}/slow-drip",
        )
    )
    first = result["deliveries"][0]["attempts"][0]
    assert first["error_category"] in {"read_timeout", "timeout"}


def test_run_timeout_cancels_and_joins_all_concurrent_response_workers(
    receiver, monkeypatch
) -> None:
    base, _state = receiver
    started_event_ids: set[str] = set()
    cancelled_event_ids: list[str] = []
    all_workers_started = asyncio.Event()

    async def block_response_body(response):
        event_id = response.request.headers["X-Event-ID"]
        started_event_ids.add(event_id)
        if len(started_event_ids) == 2:
            all_workers_started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled_event_ids.append(event_id)
        return b"{}", None

    monkeypatch.setattr(
        "hookstorm.runner._read_limited_response_body", block_response_body
    )
    data = validate_scenario({
        "version": 1,
        "name": "concurrent workers cancelled by run deadline",
        "delivery": {"concurrency": 2, "timeout_ms": 2_000},
        "events": [
            {"id": "first", "event_id": "evt_first", "payload": {}},
            {"id": "second", "event_id": "evt_second", "payload": {}},
        ],
    })
    # Isolate the runner's hard deadline from the schema's conservative budget check.
    data["run_timeout_ms"] = 1_000

    with pytest.raises(ValueError, match="exceeded run_timeout_ms=1000"):
        asyncio.run(run_scenario(data, base))

    assert all_workers_started.is_set()
    assert started_event_ids == {"evt_first", "evt_second"}
    assert set(cancelled_event_ids) == started_event_ids
    assert len(cancelled_event_ids) == len(started_event_ids)

def test_external_cancellation_cancels_and_joins_all_concurrent_response_workers(
    receiver, monkeypatch
) -> None:
    base, _state = receiver
    started_event_ids: set[str] = set()
    cancelled_event_ids: list[str] = []
    all_workers_started = asyncio.Event()

    async def block_response_body(response):
        event_id = response.request.headers["X-Event-ID"]
        started_event_ids.add(event_id)
        if len(started_event_ids) == 2:
            all_workers_started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled_event_ids.append(event_id)
        return b"{}", None

    monkeypatch.setattr(
        "hookstorm.runner._read_limited_response_body", block_response_body
    )
    data = validate_scenario({
        "version": 1,
        "name": "concurrent workers cancelled by caller",
        "delivery": {"concurrency": 2, "timeout_ms": 5_000},
        "events": [
            {"id": "first", "event_id": "evt_first", "payload": {}},
            {"id": "second", "event_id": "evt_second", "payload": {}},
        ],
    })

    async def cancel_run() -> None:
        task = asyncio.create_task(run_scenario(data, base))
        await asyncio.wait_for(all_workers_started.wait(), timeout=5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(cancel_run())

    assert started_event_ids == {"evt_first", "evt_second"}
    assert set(cancelled_event_ids) == started_event_ids
    assert len(cancelled_event_ids) == len(started_event_ids)
