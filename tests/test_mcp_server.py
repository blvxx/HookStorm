from __future__ import annotations

import asyncio
import json
from importlib import import_module
from pathlib import Path

import httpx
import pytest

from hookstorm import mcp_server as mcp_server_module
from hookstorm.config import load_scenario, scenario_fingerprint
from hookstorm.history import HistoryError, get_replay_attempt, get_run, save_run, update_run
from hookstorm.mcp_server import (
    _auto_select_provider_source,
    _auto_select_receiver_sources,
    create_server,
    get_local_investigation_handler,
)

try:
    Client = import_module("mcp").Client
except ImportError:
    Client = None

pytestmark = pytest.mark.skipif(
    Client is None,
    reason="the optional MCP extra is not installed",
)


def _scenario_file(root: Path) -> Path:
    path = root / "scenarios" / "replay.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        """version: 1
name: Replay test
retry:
  max_attempts: 1
events:
  - id: ping
    event_id: evt_replay
    payload:
      private_value: payload-must-not-leak
    expect_status: [200]
    headers:
      X-Internal-Debug-Token: header-value-must-not-leak
    expect_json:
      ok: true
""",
        encoding="utf-8",
    )
    return path


def _multi_scenario_file(root: Path) -> Path:
    path = _scenario_file(root)
    path.write_text(
        """version: 1
name: Replay test
retry:
  max_attempts: 1
events:
  - id: ping
    event_id: evt_replay
    payload:
      private_value: first-payload
    expect_status: [200]
  - id: pong
    event_id: evt_replay_2
    payload:
      private_value: second-payload
    expect_status: [200]
""",
        encoding="utf-8",
    )
    return path


def _failed_run(
    path: Path,
    target: str,
    db: Path,
    event_ids: list[str] | None = None,
    injected_fault: str | None = None,
) -> str:
    scenario = load_scenario(path)
    run_id = "run_failed_replay_test"
    selected_ids = event_ids or ["evt_replay"]
    event_index = {event["event_id"]: event for event in scenario["events"]}
    deliveries = []
    for event_id in selected_ids:
        event = event_index[event_id]
        attempt = {
            "attempt": 1,
            "status_code": 503,
            "latency_ms": 5.0,
            "error": "HTTP 503",
            "expected_status": False,
            "expected_json": True,
            "passed": False,
        }
        if injected_fault is not None:
            attempt["injected_fault"] = injected_fault
        deliveries.append(
            {
                "event_type": event["id"],
                "event_id": event_id,
                "duplicate_index": 0,
                "passed": False,
                "attempts": [attempt],
            }
        )
    count = len(deliveries)
    result = {
        "run_id": run_id,
        "scenario": scenario["name"],
        "scenario_fingerprint": scenario_fingerprint(scenario),
        "started_at": "2026-11-28T10:00:00+00:00",
        "target": target,
        "duration_ms": 5.0 * count,
        "summary": {
            "success": False,
            "total_deliveries": count,
            "passed": 0,
            "failed": count,
            "attempts": count,
        },
        "deliveries": deliveries,
        "verification": None,
    }
    save_run(result, db)
    return run_id


def _call_tool(server, name: str, arguments: dict) -> dict:
    async def call() -> dict:
        async with Client(server) as client:
            response = await client.call_tool(name, arguments)
            assert not response.is_error
            assert response.structured_content is not None
            return response.structured_content

    return asyncio.run(call())


def test_inspect_scenario_does_not_expose_payload_values(tmp_path: Path) -> None:
    scenario_path = _scenario_file(tmp_path)
    server = create_server(scenario_root=tmp_path, enable_replay=False)

    result = _call_tool(
        server,
        "hookstorm_inspect_scenario",
        {"scenario_path": "scenarios/replay.yaml"},
    )

    assert result["name"] == "Replay test"
    assert result["event_count"] == 1
    assert result["events"][0]["event_id"] == "evt_replay"
    assert result["events"][0]["expected_json_top_level_keys"] == ["ok"]
    assert "payload-must-not-leak" not in json.dumps(result)
    assert "header-value-must-not-leak" not in json.dumps(result)
    assert scenario_path.is_file()


def test_scenario_paths_cannot_escape_configured_root(tmp_path: Path) -> None:
    outside = tmp_path.parent / f"{tmp_path.name}-outside.yaml"
    outside.write_text("version: 1\nname: Outside\nevents:\n  - id: ping\n    event_id: outside\n", encoding="utf-8")
    server = create_server(scenario_root=tmp_path, enable_replay=False)

    async def call() -> None:
        async with Client(server) as client:
            response = await client.call_tool(
                "hookstorm_inspect_scenario",
                {"scenario_path": str(outside)},
            )
            assert response.is_error

    asyncio.run(call())


def test_diagnose_run_uses_sanitized_history(tmp_path: Path) -> None:
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(scenario_path, "http://127.0.0.1:8000/webhook", db)
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=False,
    )

    result = _call_tool(server, "hookstorm_diagnose_run", {"run_id": run_id})

    assert result["success"] is False
    assert result["failed_deliveries"][0]["category"] == "receiver_server_error"
    assert "request payloads" in " ".join(result["limitations"])
    assert "payload-must-not-leak" not in json.dumps(result)


def test_replay_is_disabled_without_server_opt_in(receiver, tmp_path: Path) -> None:
    base, state = receiver
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    target = f"{base}/webhook"
    run_id = _failed_run(scenario_path, target, db)
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=False,
    )

    result = _call_tool(
        server,
        "hookstorm_replay_failed_delivery",
        {
            "run_id": run_id,
            "scenario_path": "scenarios/replay.yaml",
            "event_id": "evt_replay",
            "target": target,
            "confirm": True,
        },
    )

    assert result["executed"] is False
    assert result["replay_enabled"] is False
    assert state["requests"] == []


def test_replay_requires_confirmation_and_sends_only_selected_event(
    receiver, tmp_path: Path
) -> None:
    base, state = receiver
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    target = f"{base}/webhook"
    run_id = _failed_run(scenario_path, target, db)
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=True,
    )
    arguments = {
        "run_id": run_id,
        "scenario_path": "scenarios/replay.yaml",
        "event_id": "evt_replay",
        "target": target,
    }

    preview = _call_tool(
        server,
        "hookstorm_replay_failed_delivery",
        {**arguments, "confirm": False},
    )
    assert preview["executed"] is False
    assert state["requests"] == []

    result = _call_tool(
        server,
        "hookstorm_replay_failed_delivery",
        {**arguments, "confirm": True},
    )

    assert result["executed"] is True
    assert result["summary"]["success"] is True
    assert result["history_saved"] is True
    assert result["correlation_run_id"] == run_id
    assert len(state["requests"]) == 1
    assert state["requests"][0]["event_id"] == "evt_replay"


def test_replay_rejects_changed_scenario_without_explicit_override(
    receiver, tmp_path: Path
) -> None:
    base, state = receiver
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    target = f"{base}/webhook"
    run_id = _failed_run(scenario_path, target, db)
    scenario_path.write_text(
        scenario_path.read_text(encoding="utf-8").replace(
            "payload-must-not-leak", "changed-payload"
        ),
        encoding="utf-8",
    )
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=True,
    )

    async def call() -> None:
        async with Client(server) as client:
            response = await client.call_tool(
                "hookstorm_replay_failed_delivery",
                {
                    "run_id": run_id,
                    "scenario_path": "scenarios/replay.yaml",
                    "event_id": "evt_replay",
                    "target": target,
                    "confirm": True,
                },
            )
            assert response.is_error

    asyncio.run(call())
    assert state["requests"] == []


def test_analyze_run_joins_scenario_context_without_disclosing_payload_values(
    tmp_path: Path,
) -> None:
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(
        scenario_path,
        "http://127.0.0.1:8000/webhook",
        db,
    )
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=False,
    )

    result = _call_tool(
        server,
        "hookstorm_analyze_run",
        {
            "run_id": run_id,
            "scenario_path": "scenarios/replay.yaml",
        },
    )

    failure = result["failed_deliveries"][0]
    assert result["scenario_matches_recorded_fingerprint"] is True
    assert failure["category"] == "receiver_server_error"
    assert failure["scenario_context"]["event_id"] == "evt_replay"
    assert failure["scenario_context"]["payload_size_bytes"] > 0
    assert failure["scenario_context"]["custom_header_names"] == ["X-Internal-Debug-Token"]
    assert failure["scenario_context"]["expect_json_top_level_keys"] == ["ok"]
    assert failure["attempts_exhausted"] is True
    assert "payload-must-not-leak" not in json.dumps(result)
    assert "header-value-must-not-leak" not in json.dumps(result)


def test_batch_replay_requires_confirmation_and_replays_only_selected_failed_events(
    receiver,
    tmp_path: Path,
) -> None:
    base, state = receiver
    scenario_path = _multi_scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    target = f"{base}/webhook"
    event_ids = ["evt_replay_2", "evt_replay"]
    run_id = _failed_run(scenario_path, target, db, event_ids)
    # Simulate the first attempts committing their business effects before the ACK was lost.
    for event_id in event_ids:
        state["seen"].add((run_id, event_id))
        state["effects"].add((run_id, event_id))
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=True,
    )
    arguments = {
        "run_id": run_id,
        "scenario_path": "scenarios/replay.yaml",
        "event_ids": event_ids,
        "target": target,
    }

    preview = _call_tool(
        server,
        "hookstorm_replay_failed_deliveries",
        {**arguments, "confirm": False},
    )
    assert preview["executed"] is False
    assert preview["selected_event_count"] == 2
    assert state["requests"] == []

    result = _call_tool(
        server,
        "hookstorm_replay_failed_deliveries",
        {**arguments, "confirm": True},
    )

    assert result["executed"] is True
    assert result["summary"]["success"] is True
    assert result["selected_event_ids"] == ["evt_replay", "evt_replay_2"]
    assert result["history_saved"] is True
    assert result["correlation_run_id"] == run_id
    assert get_run(result["run_id"], db)["correlation_run_id"] == run_id
    assert sorted(request["event_id"] for request in state["requests"]) == sorted(event_ids)
    assert all(
        request["headers"]["X-HookStorm-Run"] == run_id
        for request in state["requests"]
    )
    # The receiver recognizes both deliveries as duplicates and applies no new effects.
    assert len(state["effects"]) == 2


def test_batch_replay_refuses_any_event_without_a_failed_delivery(
    receiver,
    tmp_path: Path,
) -> None:
    base, state = receiver
    scenario_path = _multi_scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    target = f"{base}/webhook"
    run_id = _failed_run(scenario_path, target, db, ["evt_replay"])
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=True,
    )

    async def call() -> None:
        async with Client(server) as client:
            response = await client.call_tool(
                "hookstorm_replay_failed_deliveries",
                {
                    "run_id": run_id,
                    "scenario_path": "scenarios/replay.yaml",
                    "event_ids": ["evt_replay", "evt_replay_2"],
                    "target": target,
                    "confirm": True,
                },
            )
            assert response.is_error

    asyncio.run(call())
    assert state["requests"] == []


def test_replay_refuses_remote_and_query_string_targets(receiver, tmp_path: Path) -> None:
    base, state = receiver
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(scenario_path, f"{base}/webhook", db)
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=True,
    )

    async def call(target: str) -> None:
        async with Client(server) as client:
            response = await client.call_tool(
                "hookstorm_replay_failed_delivery",
                {
                    "run_id": run_id,
                    "scenario_path": "scenarios/replay.yaml",
                    "event_id": "evt_replay",
                    "target": target,
                    "confirm": True,
                },
            )
            assert response.is_error

    asyncio.run(call("https://example.com/webhook"))
    asyncio.run(call(f"{base}/webhook?token=must-not-be-in-url"))
    assert state["requests"] == []


def test_find_deliveries_searches_sanitized_history_by_event_id(tmp_path: Path) -> None:
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(
        scenario_path,
        "http://127.0.0.1:8000/webhook",
        db,
    )
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=False,
    )

    result = _call_tool(
        server,
        "hookstorm_find_deliveries",
        {"event_id": "evt_replay"},
    )

    assert result["count"] == 1
    assert result["has_more"] is False
    assert result["searched_runs"] == 1
    delivery = result["deliveries"][0]
    assert delivery["run_id"] == run_id
    assert delivery["delivery"]["event_type"] == "ping"
    assert delivery["delivery"]["event_id"] == "evt_replay"
    assert delivery["delivery"]["passed"] is False
    assert delivery["delivery"]["diagnosis"]["category"] == "receiver_server_error"
    assert "payload-must-not-leak" not in json.dumps(result)
    assert "header-value-must-not-leak" not in json.dumps(result)


def test_find_deliveries_applies_status_and_lookback_limits(tmp_path: Path) -> None:
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    _failed_run(scenario_path, "http://127.0.0.1:8000/webhook", db)
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=False,
    )

    passed = _call_tool(
        server,
        "hookstorm_find_deliveries",
        {"event_type": "ping", "status": "passed", "lookback_runs": 1},
    )
    assert passed["count"] == 0
    assert passed["status_filter"] == "passed"

    async def invalid_limit() -> None:
        async with Client(server) as client:
            response = await client.call_tool(
                "hookstorm_find_deliveries",
                {"event_id": "evt_replay", "lookback_runs": 501},
            )
            assert response.is_error

    asyncio.run(invalid_limit())

def _github_delivery_detail(payload: dict) -> dict:
    return {
        "id": 12345678,
        "guid": "evt_replay",
        "delivered_at": "2026-11-28T10:00:00Z",
        "redelivery": False,
        "duration": 0.27,
        "status": "Failed",
        "status_code": 503,
        "event": "ping",
        "request": {
            "method": "POST",
            "url": "http://127.0.0.1:8000/webhook?private-query=must-not-leak",
            "headers": {
                "X-GitHub-Delivery": "evt_replay",
                "X-GitHub-Event": "ping",
                "Authorization": "api-header-secret",
                "X-Hub-Signature-256": "signature-secret",
            },
            "payload": payload,
        },
        "response": {
            "status_code": 503,
            "headers": {
                "Content-Type": "application/json",
                "Set-Cookie": "response-cookie-secret",
            },
            "payload": {
                "message": "internal-response-must-not-leak",
            },
        },
    }


def test_inspect_github_delivery_correlates_exact_local_event_without_leaking_data(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    target = "http://127.0.0.1:8000/webhook"
    run_id = _failed_run(
        scenario_path,
        target,
        db,
        injected_fault="response_loss",
    )
    payload = {"private_value": "payload-must-not-leak"}
    detail = _github_delivery_detail(payload)

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.host == "api.github.com"
        assert request.headers["Authorization"] == "Bearer github-token-secret"
        return httpx.Response(200, json=detail)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setenv("HOOKSTORM_GITHUB_TOKEN", "github-token-secret")
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=False,
        github_http_client=client,
    )
    result = _call_tool(
        server,
        "hookstorm_inspect_github_delivery",
        {
            "owner": "octocat",
            "repo": "hello-world",
            "hook_id": 42,
            "delivery_id": 12345678,
            "run_id": run_id,
            "scenario_path": "scenarios/replay.yaml",
        },
    )
    client.close()

    correlation = result["correlation"]
    assert correlation["status"] == "confirmed"
    assert correlation["match_basis"] == "provider_delivery_guid"
    assert correlation["scenario_matches_recorded_fingerprint"] is True
    assert correlation["provider_event_guid_matches_local_event_id"] is True
    assert correlation["payload_fingerprint_matches"] is True
    assert correlation["event_type_matches"] is True
    assert correlation["target_matches"] is True
    assert correlation["status_codes_match"] is True
    assert correlation["confirmed_facts"][0]["status_code"] == 503
    assert correlation["root_cause"]["confirmed"] is False
    assert correlation["root_cause"]["scope"] == "provider_receiver"
    assert correlation["local_fault_injection"]["confirmed"] is True
    assert correlation["local_fault_injection"]["scope"] == "local_hookstorm_reproduction"
    assert correlation["local_fault_injection"]["value"].endswith("response_loss.")
    assert correlation["replay_readiness"]["eligible_for_guarded_replay"] is True
    assert correlation["replay_readiness"]["idempotency_status"] == "requires_pre_and_post_state_probes"

    serialized = json.dumps(result)
    for secret in (
        "github-token-secret",
        "private-query",
        "must-not-leak",
        "api-header-secret",
        "signature-secret",
        "payload-must-not-leak",
        "response-cookie-secret",
        "internal-response-must-not-leak",
    ):
        assert secret not in serialized


def test_github_delivery_correlation_blocks_replay_candidate_when_payload_differs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(
        scenario_path,
        "http://127.0.0.1:8000/webhook",
        db,
    )
    detail = _github_delivery_detail({"private_value": "different-payload"})

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=detail)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setenv("HOOKSTORM_GITHUB_TOKEN", "github-token-secret")
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=False,
        github_http_client=client,
    )
    result = _call_tool(
        server,
        "hookstorm_inspect_github_delivery",
        {
            "owner": "octocat",
            "repo": "hello-world",
            "hook_id": 42,
            "delivery_id": 12345678,
            "run_id": run_id,
            "scenario_path": "scenarios/replay.yaml",
        },
    )
    client.close()

    correlation = result["correlation"]
    assert correlation["status"] == "partial"
    assert correlation["payload_fingerprint_matches"] is False
    assert correlation["replay_readiness"]["eligible_for_guarded_replay"] is False


def test_github_delivery_inspection_requires_run_and_scenario_together(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HOOKSTORM_GITHUB_TOKEN", "github-token-secret")
    server = create_server(scenario_root=tmp_path, enable_replay=False)

    async def call() -> None:
        async with Client(server) as client:
            response = await client.call_tool(
                "hookstorm_inspect_github_delivery",
                {
                    "owner": "octocat",
                    "repo": "hello-world",
                    "hook_id": 42,
                    "delivery_id": 12345678,
                    "run_id": "run-without-scenario",
                },
            )
            assert response.is_error

    asyncio.run(call())


def _stripe_scenario_file(root: Path, event: dict) -> Path:
    path = root / "scenarios" / "stripe-event.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    import yaml

    path.write_text(
        yaml.safe_dump(
            {
                "version": 1,
                "name": "Stripe event replay fixture",
                "retry": {"max_attempts": 1},
                "events": [
                    {
                        "id": event["type"],
                        "event_id": event["id"],
                        "payload": event,
                        "expect_status": [200],
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    return path


def test_retrieve_stripe_event_correlates_canonical_object_without_leaking_payload(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hookstorm.providers import canonical_json_fingerprint

    event = {
        "id": "evt_1A2B3C",
        "object": "event",
        "type": "payment_intent.succeeded",
        "created": 1795860000,
        "api_version": "2025-09-30.clover",
        "livemode": False,
        "pending_webhooks": 1,
        "request": {"id": "req_123"},
        "data": {
            "object": {
                "id": "pi_private",
                "metadata": {"secret": "payload-must-not-leak"},
            }
        },
    }
    scenario_path = _stripe_scenario_file(tmp_path, event)
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(
        scenario_path,
        "http://127.0.0.1:8000/webhook",
        db,
        ["evt_1A2B3C"],
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.host == "api.stripe.com"
        assert request.headers["Authorization"].startswith("Basic ")
        return httpx.Response(200, json=event)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setenv("HOOKSTORM_STRIPE_API_KEY", "sk_test_secret")
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=False,
        stripe_http_client=client,
    )
    result = _call_tool(
        server,
        "hookstorm_retrieve_stripe_event",
        {
            "event_id": "evt_1A2B3C",
            "run_id": run_id,
            "scenario_path": "scenarios/stripe-event.yaml",
        },
    )
    client.close()

    correlation = result["correlation"]
    assert correlation["status"] == "confirmed"
    assert correlation["stripe_event_id_matches_local_event_id"] is True
    assert correlation["payload_fingerprint_matches"] is True
    assert correlation["event_type_matches"] is True
    assert correlation["delivery_attempt_correlation"] == "not_available_from_stripe_events_api"
    assert correlation["root_cause"]["confirmed"] is False
    expected_hash, _ = canonical_json_fingerprint(event)
    assert result["payload"]["sha256"] == expected_hash
    serialized = json.dumps(result)
    assert "sk_test_secret" not in serialized
    assert "payload-must-not-leak" not in serialized
    assert "pi_private" not in serialized


def test_list_shopify_deliveries_uses_cli_and_returns_sanitized_metadata(
    tmp_path: Path,
) -> None:
    from types import SimpleNamespace

    calls: list[tuple[list[str], dict]] = []

    def fake_runner(command: list[str], **kwargs: object) -> SimpleNamespace:
        calls.append((command, kwargs))
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps(
                [
                    {
                        "id": "shopify-delivery-1",
                        "topic": "orders/create",
                        "status": "failure",
                        "statusCode": 502,
                        "shop": "store.myshopify.com",
                        "uri": "http://127.0.0.1:8000/webhook?private=secret",
                        "payload": {"private": "shopify-payload-secret"},
                        "responseBody": "shopify-response-secret",
                    }
                ]
            ),
            stderr="",
        )

    server = create_server(
        scenario_root=tmp_path,
        enable_replay=False,
        shopify_cli_runner=fake_runner,
    )
    result = _call_tool(
        server,
        "hookstorm_list_shopify_deliveries",
        {
            "since": "48h",
            "until": "24h",
            "limit": 10,
            "status": "failure",
            "store": "store.myshopify.com",
            "client_id": "client_123",
        },
    )

    assert result["provider"] == "shopify"
    assert result["count"] == 1
    assert result["query"]["since"] == "48h"
    assert result["query"]["until"] == "24h"
    delivery = result["deliveries"][0]
    assert delivery["status_code"] == 502
    assert delivery["target"] == "http://127.0.0.1:8000/webhook"
    assert "shopify-payload-secret" not in json.dumps(result)
    assert "shopify-response-secret" not in json.dumps(result)
    assert "private=secret" not in json.dumps(result)
    command, kwargs = calls[0]
    assert command[1:5] == ["app", "logs", "--type", "webhook"]
    assert "--json" in command
    assert "--until" in command
    assert command[command.index("--until") + 1] == "24h"
    assert kwargs["shell"] is False
    assert kwargs["cwd"] == str(tmp_path.resolve())


def test_shopify_log_correlation_requires_exact_payload_topic_target_and_scenario(
    tmp_path: Path,
) -> None:
    from types import SimpleNamespace

    scenario_path = _scenario_file(tmp_path)
    target = "http://127.0.0.1:8000/webhook"
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(scenario_path, target, db)
    record = {
        "id": "delivery-1",
        "eventId": "evt_replay",
        "topic": "ping",
        "status": "failure",
        "statusCode": 503,
        "uri": f"{target}?private=do-not-return",
        "payload": {"private_value": "payload-must-not-leak"},
    }

    def fake_runner(command: list[str], **kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(returncode=0, stdout=json.dumps([record]), stderr="")

    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=False,
        shopify_cli_runner=fake_runner,
    )
    result = _call_tool(
        server,
        "hookstorm_list_shopify_deliveries",
        {
            "run_id": run_id,
            "scenario_path": "scenarios/replay.yaml",
        },
    )

    correlation = result["deliveries"][0]["correlation"]
    assert correlation["status"] == "confirmed"
    assert correlation["shopify_event_id_matches_local_event_id"] is True
    assert correlation["payload_fingerprint_matches"] is True
    assert correlation["topic_matches"] is True
    assert correlation["target_matches"] is True
    assert correlation["root_cause"]["confirmed"] is False
    assert correlation["replay_readiness"]["eligible_for_guarded_replay"] is True
    assert correlation["replay_readiness"]["idempotency_status"] == "requires_pre_and_post_state_probes"
    serialized = json.dumps(result)
    assert "payload-must-not-leak" not in serialized
    assert "do-not-return" not in serialized

def _guarded_replay_scenario(root: Path, state_url: str) -> Path:
    path = root / "scenarios" / "guarded-replay.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"""version: 1
name: Guarded replay
retry:
  max_attempts: 1
events:
  - id: ping
    event_id: evt_replay
    payload:
      private_value: payload-must-not-leak
    expect_status: [200]
verify:
  url: {state_url}
  expect_status: [200]
  expect_json:
    processed_events: 1
""",
        encoding="utf-8",
    )
    return path


def test_guarded_replay_checks_state_before_and_after_and_preserves_idempotency(
    tmp_path: Path,
    receiver,
) -> None:
    base, state = receiver
    scenario_path = _guarded_replay_scenario(tmp_path, f"{base}/state")
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(
        scenario_path,
        base,
        db,
    )
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=True,
    )
    arguments = {
        "run_id": run_id,
        "scenario_path": "scenarios/guarded-replay.yaml",
        "event_id": "evt_replay",
        "target": base,
        "expected_unprocessed_json": {"processed_events": 0},
        "expected_processed_json": {"processed_events": 1},
        "confirm": False,
    }

    preview = _call_tool(
        server,
        "hookstorm_replay_with_idempotency_guard",
        arguments,
    )
    assert preview["executed"] is False
    assert preview["pre_replay_probe"]["passed"] is True
    assert state["requests"] == []

    arguments["confirm"] = True
    result = _call_tool(
        server,
        "hookstorm_replay_with_idempotency_guard",
        arguments,
    )
    assert result["executed"] is True
    assert result["pre_replay_probe"]["passed"] is True
    assert result["post_replay_probe"]["passed"] is True
    assert result["idempotency_verified"] is True
    assert result["correlation_run_id"] == run_id
    assert len(state["requests"]) == 1
    assert state["requests"][0]["event_id"] == "evt_replay"
    assert state["requests"][0]["run_id"] == run_id
    assert len(state["effects"]) == 1

    saved_replay = get_run(result["run_id"], db)
    assert saved_replay["correlation_run_id"] == run_id
    assert saved_replay["idempotency_guard"]["verified"] is True
    assert saved_replay["idempotency_guard"]["pre_replay_probe"]["passed"] is True
    assert saved_replay["idempotency_guard"]["post_replay_probe"]["passed"] is True

    receiver_log = {
        "schema_version": 1,
        "timestamp": "2026-11-28T10:15:00Z",
        "provider": "stripe",
        "provider_delivery_id": "evt_replay",
        "event_id": "evt_replay",
        "event_type": "ping",
        "request_id": "req_123",
        "severity": "error",
        "outcome": "rejected",
        "error_code": "signature_invalid",
        "message": "private message must not leak",
        "stacktrace": "private stacktrace must not leak",
    }
    (tmp_path / "receiver.jsonl").write_text(
        json.dumps(receiver_log),
        encoding="utf-8",
    )
    investigation = _call_tool(
        server,
        "hookstorm_investigate_delivery",
        {
            "event_id": "evt_replay",
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T11:00:00Z",
            "sources": ["jsonl"],
            "evidence_path": "receiver.jsonl",
            "provider": "stripe",
            "provider_delivery_id": "evt_replay",
            "request_id": "req_123",
            "run_id": run_id,
            "scenario_path": "scenarios/guarded-replay.yaml",
            "investigation_template": "invalid_signature",
        },
    )
    assert investigation["receiver_evidence"]["status"] == "confirmed"
    playbook = investigation["investigation_report"]["investigation_playbook"]
    assert playbook["id"] == "invalid_signature"
    assert playbook["diagnosis"] == "not_inferred"
    assert investigation["receiver_evidence"]["root_cause"]["code"] == "signature_invalid"
    assert investigation["local_history"]["matching_runs"] == 2
    assert {item["kind"] for item in investigation["local_history"]["runs"]} == {
        "source_run",
        "replay",
    }
    source_history_run = next(
        item for item in investigation["local_history"]["runs"]
        if item["run_id"] == run_id
    )
    assert source_history_run["local_correlation"]["status"] == "confirmed"
    assert {item["stage"] for item in investigation["idempotency_state_checks"]} == {
        "before_replay",
        "after_replay",
    }
    assert any(item["kind"] == "receiver_log" for item in investigation["timeline"])
    assert any(item["kind"] == "hookstorm_replay" for item in investigation["timeline"])
    serialized = json.dumps(investigation)
    assert "private message must not leak" not in serialized
    assert "private stacktrace must not leak" not in serialized


def test_guarded_replay_blocks_when_event_is_already_processed(
    tmp_path: Path,
    receiver,
) -> None:
    base, state = receiver
    scenario_path = _guarded_replay_scenario(tmp_path, f"{base}/state")
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(scenario_path, base, db)
    state["effects"].add((run_id, "evt_replay"))
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=True,
    )
    result = _call_tool(
        server,
        "hookstorm_replay_with_idempotency_guard",
        {
            "run_id": run_id,
            "scenario_path": "scenarios/guarded-replay.yaml",
            "event_id": "evt_replay",
            "target": base,
            "expected_unprocessed_json": {"processed_events": 0},
            "expected_processed_json": {"processed_events": 1},
            "confirm": True,
        },
    )
    assert result["executed"] is False
    assert result["blocked"] is True
    assert result["pre_replay_probe"]["passed"] is False
    assert state["requests"] == []

def test_github_correlation_rejects_conflicting_provider_delivery_identifiers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(
        scenario_path,
        "http://127.0.0.1:8000/webhook",
        db,
    )
    detail = _github_delivery_detail({"private_value": "payload-must-not-leak"})
    detail["request"]["headers"]["X-GitHub-Delivery"] = "different-provider-guid"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=detail)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setenv("HOOKSTORM_GITHUB_TOKEN", "github-token-secret")
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=False,
        github_http_client=client,
    )
    result = _call_tool(
        server,
        "hookstorm_inspect_github_delivery",
        {
            "owner": "octocat",
            "repo": "hello-world",
            "hook_id": 42,
            "delivery_id": 12345678,
            "run_id": run_id,
            "scenario_path": "scenarios/replay.yaml",
        },
    )
    client.close()

    correlation = result["correlation"]
    assert correlation["status"] == "partial"
    assert correlation["provider_guid_matches_request_header"] is False
    assert correlation["replay_readiness"]["eligible_for_guarded_replay"] is False


def test_list_stripe_events_mcp_tool_returns_sanitized_event_summaries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HOOKSTORM_STRIPE_API_KEY", "sk_test_mcp-tool")
    event = {
        "id": "evt_1A2B3C",
        "object": "event",
        "type": "payment_intent.succeeded",
        "created": 1795860000,
        "livemode": False,
        "pending_webhooks": 1,
        "data": {"object": {"id": "pi_private", "metadata": {"secret": "not-for-mcp"}}},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/events"
        assert request.url.params["delivery_success"] == "false"
        return httpx.Response(200, json={"data": [event], "has_more": False})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    server = create_server(
        scenario_root=tmp_path,
        stripe_http_client=client,
        enable_replay=False,
    )
    result = _call_tool(server, "hookstorm_list_stripe_events", {"limit": 5})
    client.close()

    assert result["provider"] == "stripe"
    assert result["count"] == 1
    assert result["events"][0]["event_id"] == "evt_1A2B3C"
    assert result["events"][0]["pending_webhooks"] == 1
    assert result["delivery_attempt_history_available"] is False
    assert result["read_only"] is True
    serialized = json.dumps(result)
    assert "pi_private" not in serialized
    assert "not-for-mcp" not in serialized


def test_inspect_receiver_evidence_tool_links_exact_local_run(
    tmp_path: Path,
) -> None:
    scenario_path = _scenario_file(tmp_path)
    run_id = _failed_run(
        scenario_path,
        "http://127.0.0.1:8000/webhook",
        tmp_path / "history.sqlite3",
    )
    evidence = {
        "schema_version": 1,
        "timestamp": "2026-11-28T10:15:00Z",
        "provider": "stripe",
        "provider_delivery_id": "evt_replay",
        "event_id": "evt_replay",
        "event_type": "ping",
        "request_id": "req_123",
        "severity": "error",
        "outcome": "rejected",
        "error_code": "signature_invalid",
        "message": "customer payload secret must never be returned",
        "stacktrace": "private stacktrace",
    }
    (tmp_path / "receiver.jsonl").write_text(json.dumps(evidence), encoding="utf-8")

    server = create_server(
        history_db=tmp_path / "history.sqlite3",
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=False,
    )
    result = _call_tool(
        server,
        "hookstorm_inspect_receiver_evidence",
        {
            "evidence_path": "receiver.jsonl",
            "event_id": "evt_replay",
            "provider": "stripe",
            "provider_delivery_id": "evt_replay",
            "run_id": run_id,
            "scenario_path": "scenarios/replay.yaml",
        },
    )

    assert result["status"] == "confirmed"
    assert result["root_cause"]["confirmed"] is True
    assert result["root_cause"]["code"] == "signature_invalid"
    assert result["local_correlation"]["status"] == "confirmed"
    assert result["local_correlation"]["local_event"]["passed"] is False
    serialized = json.dumps(result)
    assert "customer payload secret" not in serialized
    assert "private stacktrace" not in serialized


def test_loki_receiver_evidence_tool_confirms_and_links_exact_local_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HOOKSTORM_LOKI_URL", "https://logs.example.test")
    monkeypatch.setenv("HOOKSTORM_LOKI_SELECTOR", '{app="hookstorm-receiver"}')
    monkeypatch.setenv("HOOKSTORM_LOKI_TENANT", "tenant-123")
    monkeypatch.setenv("HOOKSTORM_LOKI_BEARER_TOKEN", "loki-private-token")

    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(
        scenario_path,
        "http://127.0.0.1:8000/webhook",
        db,
    )
    evidence = {
        "schema_version": 1,
        "timestamp": "2026-11-28T10:15:00Z",
        "provider": "stripe",
        "provider_delivery_id": "evt_replay",
        "event_id": "evt_replay",
        "event_type": "ping",
        "request_id": "req_123",
        "trace_id": "trace_123",
        "component": "webhook-handler",
        "severity": "error",
        "outcome": "rejected",
        "error_code": "signature_invalid",
        "message": "private receiver log message",
        "stacktrace": "private receiver stack trace",
    }
    timestamp_ns = 1795860900000000000

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/loki/api/v1/query_range"
        assert "event_id=" in request.url.params["query"]
        assert request.headers["X-Scope-OrgID"] == "tenant-123"
        assert request.headers["Authorization"] == "Bearer loki-private-token"
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "resultType": "streams",
                    "result": [
                        {
                            "stream": {"app": "hookstorm-receiver"},
                            "values": [[str(timestamp_ns), json.dumps(evidence)]],
                        }
                    ],
                },
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=False,
        loki_http_client=client,
    )
    result = _call_tool(
        server,
        "hookstorm_search_loki_receiver_evidence",
        {
            "event_id": "evt_replay",
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T10:30:00Z",
            "provider": "stripe",
            "provider_delivery_id": "evt_replay",
            "request_id": "req_123",
            "run_id": run_id,
            "scenario_path": "scenarios/replay.yaml",
        },
    )
    client.close()

    assert result["source"] == "loki_http_api"
    assert result["status"] == "confirmed"
    assert result["root_cause"]["confirmed"] is True
    assert result["root_cause"]["code"] == "signature_invalid"
    assert result["local_correlation"]["status"] == "confirmed"
    assert result["local_correlation"]["local_event"]["passed"] is False
    assert result["read_only"] is True
    serialized = json.dumps(result)
    assert "private receiver log message" not in serialized
    assert "private receiver stack trace" not in serialized
    assert "loki-private-token" not in serialized


def test_otel_evidence_tool_confirms_receiver_failure_and_links_local_run(
    tmp_path: Path,
) -> None:
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(
        scenario_path,
        "http://127.0.0.1:8000/webhook",
        db,
    )
    export = {
        "resourceLogs": [
            {
                "resource": {
                    "attributes": [
                        {"key": "service.name", "value": {"stringValue": "orders-api"}}
                    ]
                },
                "scopeLogs": [
                    {
                        "scope": {"name": "com.example.webhooks"},
                        "logRecords": [
                            {
                                "timeUnixNano": "1795860900123456789",
                                "severityNumber": 17,
                                "severityText": "ERROR",
                                "traceId": "0123456789abcdef0123456789abcdef",
                                "spanId": "0123456789abcdef",
                                "body": {
                                    "stringValue": (
                                        "private raw body and stack trace must not be returned"
                                    )
                                },
                                "attributes": [
                                    {"key": "hookstorm.event_id", "value": {"stringValue": "evt_replay"}},
                                    {"key": "hookstorm.provider", "value": {"stringValue": "stripe"}},
                                    {"key": "hookstorm.provider_delivery_id", "value": {"stringValue": "evt_replay"}},
                                    {"key": "hookstorm.event_type", "value": {"stringValue": "ping"}},
                                    {"key": "hookstorm.request_id", "value": {"stringValue": "req_otel"}},
                                    {"key": "hookstorm.outcome", "value": {"stringValue": "rejected"}},
                                    {"key": "hookstorm.error_code", "value": {"stringValue": "signature_invalid"}},
                                ],
                            }
                        ],
                    }
                ],
            }
        ]
    }
    (tmp_path / "otel-export.json").write_text(json.dumps(export), encoding="utf-8")

    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=False,
    )
    result = _call_tool(
        server,
        "hookstorm_inspect_otel_evidence",
        {
            "evidence_path": "otel-export.json",
            "event_id": "evt_replay",
            "provider": "stripe",
            "provider_delivery_id": "evt_replay",
            "request_id": "req_otel",
            "run_id": run_id,
            "scenario_path": "scenarios/replay.yaml",
        },
    )

    assert result["source"] == "opentelemetry_otlp_json_export"
    assert result["status"] == "confirmed"
    assert result["root_cause"]["confirmed"] is True
    assert result["root_cause"]["code"] == "signature_invalid"
    assert result["local_correlation"]["status"] == "confirmed"
    assert result["local_correlation"]["local_event"]["passed"] is False
    assert result["matches"][0]["trace_id"] == "0123456789abcdef0123456789abcdef"
    assert result["matches"][0]["span_id"] == "0123456789abcdef"
    assert result["matches"][0]["component"] == "orders-api"
    serialized = json.dumps(result)
    assert "private raw body" not in serialized
    assert "stack trace must not be returned" not in serialized


def test_datadog_receiver_evidence_tool_searches_exact_event_and_sanitizes_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HOOKSTORM_DATADOG_SITE", "datadoghq.com")
    monkeypatch.setenv("HOOKSTORM_DATADOG_API_KEY", "api-private")
    monkeypatch.setenv("HOOKSTORM_DATADOG_APP_KEY", "app-private")
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(
        scenario_path,
        "http://127.0.0.1:8000/webhook",
        db,
    )
    datadog_log = {
        "id": "log_123",
        "type": "log",
        "attributes": {
            "timestamp": "2026-11-28T10:15:00.123Z",
            "status": "error",
            "service": "orders-api",
            "message": "private datadog message",
            "attributes": {
                "hookstorm.event_id": "evt_replay",
                "hookstorm.provider": "stripe",
                "hookstorm.provider_delivery_id": "evt_replay",
                "hookstorm.outcome": "rejected",
                "hookstorm.error_code": "signature_invalid",
                "http.request.id": "req_datadog",
                "trace_id": "0123456789abcdef0123456789abcdef",
                "span_id": "0123456789abcdef",
            },
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.datadoghq.com"
        assert request.headers["DD-API-KEY"] == "api-private"
        body = json.loads(request.content)
        assert '@hookstorm.event_id:"evt_replay"' in body["filter"]["query"]
        assert body["filter"]["from"] == "2026-11-28T10:00:00.000000000Z"
        return httpx.Response(
            200,
            json={
                "data": [datadog_log],
                "meta": {"status": "done", "page": {}},
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=False,
        datadog_http_client=client,
    )
    result = _call_tool(
        server,
        "hookstorm_search_datadog_receiver_evidence",
        {
            "event_id": "evt_replay",
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T10:30:00Z",
            "provider": "stripe",
            "provider_delivery_id": "evt_replay",
            "request_id": "req_datadog",
            "run_id": run_id,
            "scenario_path": "scenarios/replay.yaml",
        },
    )
    client.close()

    assert result["source"] == "datadog_logs_search_api"
    assert result["status"] == "confirmed"
    assert result["root_cause"]["confirmed"] is True
    assert result["root_cause"]["code"] == "signature_invalid"
    assert result["local_correlation"]["status"] == "confirmed"
    assert result["read_only"] is True
    assert result["pagination"]["has_more"] is False
    serialized = json.dumps(result)
    assert "private datadog message" not in serialized
    assert "api-private" not in serialized
    assert "app-private" not in serialized


def test_unified_investigation_fails_closed_when_one_selected_source_is_unavailable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "HOOKSTORM_DATADOG_API_KEY",
        "HOOKSTORM_DATADOG_APP_KEY",
    ):
        monkeypatch.delenv(name, raising=False)

    receiver_log = {
        "schema_version": 1,
        "timestamp": "2026-11-28T10:15:00Z",
        "provider": "stripe",
        "provider_delivery_id": "evt_replay",
        "event_id": "evt_replay",
        "event_type": "ping",
        "request_id": "req_123",
        "severity": "error",
        "outcome": "rejected",
        "error_code": "signature_invalid",
    }
    (tmp_path / "receiver.jsonl").write_text(
        json.dumps(receiver_log),
        encoding="utf-8",
    )
    server = create_server(
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=False,
    )
    result = _call_tool(
        server,
        "hookstorm_investigate_delivery",
        {
            "event_id": "evt_replay",
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T11:00:00Z",
            "sources": ["jsonl", "datadog"],
            "evidence_path": "receiver.jsonl",
            "provider": "stripe",
            "provider_delivery_id": "evt_replay",
            "request_id": "req_123",
        },
    )

    assert result["receiver_evidence"]["source_reports"][0]["complete"] is True
    assert result["receiver_evidence"]["source_reports"][1]["status"] == "error"
    assert result["receiver_evidence"]["source_reports"][1]["complete"] is False
    assert result["receiver_evidence"]["evidence_integrity"]["complete"] is False
    assert result["receiver_evidence"]["status"] == "incomplete"
    assert result["receiver_evidence"]["root_cause"]["confirmed"] is False


def _investigation_receiver_evidence(
    tmp_path: Path,
    *,
    event_id: str,
    provider: str,
    provider_delivery_id: str,
    request_id: str,
) -> None:
    record = {
        "schema_version": 1,
        "timestamp": "2026-11-28T10:15:00Z",
        "provider": provider,
        "provider_delivery_id": provider_delivery_id,
        "event_id": event_id,
        "event_type": "ping",
        "request_id": request_id,
        "severity": "error",
        "outcome": "rejected",
        "error_code": "signature_invalid",
        "message": "private receiver message",
    }
    (tmp_path / "receiver.jsonl").write_text(json.dumps(record), encoding="utf-8")


def test_unified_investigation_adds_github_delivery_attempt_to_timeline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    target = "http://127.0.0.1:8000/webhook"
    run_id = _failed_run(scenario_path, target, db)
    _investigation_receiver_evidence(
        tmp_path,
        event_id="evt_replay",
        provider="github",
        provider_delivery_id="evt_replay",
        request_id="req_receiver",
    )
    detail = _github_delivery_detail({"private_value": "payload-must-not-leak"})

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == (
            "/repos/octocat/hello-world/hooks/42/deliveries/12345678"
        )
        assert request.headers["Authorization"] == "Bearer github-token-secret"
        return httpx.Response(200, json=detail)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setenv("HOOKSTORM_GITHUB_TOKEN", "github-token-secret")
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=False,
        github_http_client=client,
    )
    result = _call_tool(
        server,
        "hookstorm_investigate_delivery",
        {
            "event_id": "evt_replay",
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T11:00:00Z",
            "sources": ["jsonl"],
            "evidence_path": "receiver.jsonl",
            "provider": "github",
            "provider_delivery_id": "evt_replay",
            "request_id": "req_receiver",
            "run_id": run_id,
            "scenario_path": "scenarios/replay.yaml",
            "provider_source": "github",
            "github_owner": "octocat",
            "github_repo": "hello-world",
            "github_hook_id": 42,
            "github_delivery_id": 12345678,
        },
    )
    client.close()

    evidence = result["provider_evidence"]
    assert evidence["status"] == "observed"
    assert evidence["identity_match"] is True
    assert evidence["correlation"]["status"] == "confirmed"
    attempt = next(
        item for item in result["timeline"]
        if item["kind"] == "provider_delivery_attempt"
    )
    assert attempt["provider"] == "github"
    assert attempt["event_id"] == "evt_replay"
    assert attempt["provider_delivery_id"] == "evt_replay"
    assert attempt["status_code"] == 503
    assert attempt["duration_ms"] == 270.0
    assert attempt["source_complete"] is True
    assert attempt["identity_match"] == "exact"
    assert attempt["timestamp_status"] == "valid"
    assert result["receiver_evidence"]["root_cause"]["confirmed"] is True
    serialized = json.dumps(result)
    for secret in (
        "github-token-secret",
        "private-query",
        "payload-must-not-leak",
        "api-header-secret",
        "signature-secret",
        "internal-response-must-not-leak",
        "private receiver message",
    ):
        assert secret not in serialized


def test_unified_investigation_marks_stripe_event_as_creation_not_delivery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HOOKSTORM_STRIPE_API_KEY", "sk_test_private")
    _investigation_receiver_evidence(
        tmp_path,
        event_id="evt_1A2B3C",
        provider="stripe",
        provider_delivery_id="evt_1A2B3C",
        request_id="req_123",
    )
    event = {
        "id": "evt_1A2B3C",
        "object": "event",
        "type": "payment_intent.succeeded",
        "created": 1795860000,
        "livemode": False,
        "pending_webhooks": 2,
        "request": {"id": "req_123"},
        "data": {
            "object": {
                "id": "pi_private",
                "metadata": {"secret": "stripe-payload-secret"},
            }
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/v1/events/evt_1A2B3C"
        assert request.headers["Authorization"].startswith("Basic ")
        return httpx.Response(200, json=event)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    server = create_server(
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=False,
        stripe_http_client=client,
    )
    result = _call_tool(
        server,
        "hookstorm_investigate_delivery",
        {
            "event_id": "evt_1A2B3C",
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T11:00:00Z",
            "sources": ["jsonl"],
            "evidence_path": "receiver.jsonl",
            "provider": "stripe",
            "provider_delivery_id": "evt_1A2B3C",
            "request_id": "req_123",
            "provider_source": "stripe",
        },
    )
    client.close()

    evidence = result["provider_evidence"]
    assert evidence["status"] == "observed"
    assert evidence["identity_match"] is True
    assert evidence["delivery_attempt_history_available"] is False
    marker = next(
        item for item in result["timeline"]
        if item["source"] == "stripe_events_api"
    )
    assert marker["kind"] == "provider_event_created"
    assert marker["delivery_attempt_history_available"] is False
    assert marker["event_type"] == "payment_intent.succeeded"
    assert marker["source_complete"] is True
    assert marker["identity_match"] == "exact"
    assert marker["timestamp_status"] == "valid"
    assert "provider_delivery_attempt" not in {
        item["kind"] for item in result["timeline"]
        if item["source"] == "stripe_events_api"
    }
    assert result["receiver_evidence"]["root_cause"]["confirmed"] is True
    serialized = json.dumps(result)
    assert "sk_test_private" not in serialized
    assert "pi_private" not in serialized
    assert "stripe-payload-secret" not in serialized
    assert "private receiver message" not in serialized


def test_unified_investigation_filters_shopify_attempts_by_exact_identity(
    tmp_path: Path,
) -> None:
    from types import SimpleNamespace

    _investigation_receiver_evidence(
        tmp_path,
        event_id="evt_shopify_1",
        provider="shopify",
        provider_delivery_id="delivery-1",
        request_id="req-shopify-1",
    )
    records = [
        {
            "id": "delivery-1",
            "eventId": "evt_shopify_1",
            "createdAt": "2026-11-28T10:20:00Z",
            "topic": "orders/create",
            "status": "failure",
            "statusCode": 502,
            "durationMs": 150,
            "attempt": 2,
            "requestId": "req-shopify-1",
            "uri": "http://127.0.0.1:8000/webhook?private=must-not-leak",
            "payload": {"order_id": 1, "secret": "shopify-payload-secret"},
            "responseBody": "shopify-response-secret",
        },
        {
            "id": "delivery-2",
            "eventId": "evt_shopify_other",
            "createdAt": "2026-11-28T10:21:00Z",
            "topic": "orders/create",
            "status": "failure",
            "statusCode": 500,
            "requestId": "req-shopify-other",
            "payload": {"order_id": 2},
        },
    ]

    def fake_runner(command: list[str], **kwargs: object) -> SimpleNamespace:
        assert command[1:5] == ["app", "logs", "--type", "webhook"]
        assert kwargs["shell"] is False
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps(records),
            stderr="private Shopify CLI stderr",
        )

    server = create_server(
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=False,
        shopify_cli_runner=fake_runner,
    )
    result = _call_tool(
        server,
        "hookstorm_investigate_delivery",
        {
            "event_id": "evt_shopify_1",
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T11:00:00Z",
            "sources": ["jsonl"],
            "evidence_path": "receiver.jsonl",
            "provider": "shopify",
            "provider_delivery_id": "delivery-1",
            "request_id": "req-shopify-1",
            "provider_source": "shopify",
            "shopify_since": "1h",
            "shopify_status": "failure",
            "limit": 10,
        },
    )

    evidence = result["provider_evidence"]
    assert evidence["status"] == "observed"
    assert evidence["complete"] is True
    assert evidence["searched_count"] == 2
    assert evidence["count"] == 1
    assert evidence["records"][0]["delivery_id"] == "delivery-1"
    assert evidence["records"][0]["event_id"] == "evt_shopify_1"
    attempt = next(
        item for item in result["timeline"]
        if item["source"] == "shopify_cli_app_logs"
    )
    assert attempt["kind"] == "provider_delivery_attempt"
    assert attempt["event_id"] == "evt_shopify_1"
    assert attempt["request_id"] == "req-shopify-1"
    assert attempt["status_code"] == 502
    assert result["receiver_evidence"]["root_cause"]["confirmed"] is True
    serialized = json.dumps(result)
    for secret in (
        "private=must-not-leak",
        "shopify-payload-secret",
        "shopify-response-secret",
        "private Shopify CLI stderr",
    ):
        assert secret not in serialized


def test_unified_investigation_does_not_expose_saved_verification_error_text(
    tmp_path: Path,
) -> None:
    scenario_path = _scenario_file(tmp_path)
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(
        scenario_path,
        "http://127.0.0.1:8000/webhook",
        db,
    )
    stored = get_run(run_id, db)
    stored["verification"] = {
        "method": "GET",
        "target": "http://127.0.0.1:8000/state",
        "status_code": 409,
        "latency_ms": 2.0,
        "passed": False,
        "expected_status": False,
        "expected_json": False,
        "error": "private-verification-diagnostic-must-not-leak",
    }
    update_run(stored, db)
    _investigation_receiver_evidence(
        tmp_path,
        event_id="evt_replay",
        provider="github",
        provider_delivery_id="evt_replay",
        request_id="req_123",
    )
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=False,
    )

    result = _call_tool(
        server,
        "hookstorm_investigate_delivery",
        {
            "event_id": "evt_replay",
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T11:00:00Z",
            "sources": ["jsonl"],
            "evidence_path": "receiver.jsonl",
            "run_id": run_id,
            "scenario_path": "scenarios/replay.yaml",
        },
    )

    verification = next(
        item for item in result["idempotency_state_checks"]
        if item["stage"] == "scenario_post_run_verification"
    )
    assert "error" not in verification
    assert "private-verification-diagnostic-must-not-leak" not in json.dumps(result)


def test_auto_receiver_source_selection_requires_complete_configuration() -> None:
    selected, report = _auto_select_receiver_sources(
        ["auto"],
        evidence_path="receiver.jsonl",
        otel_evidence_path="otel.json",
        environment={
            "HOOKSTORM_LOKI_URL": "https://loki.example.test",
            "HOOKSTORM_DATADOG_API_KEY": "dd-api-key",
        },
    )

    assert selected == ["jsonl", "otel"]
    assert report["mode"] == "auto"
    assert report["selected"] == ["jsonl", "otel"]
    skipped = {item["source"]: item["reason"] for item in report["skipped"]}
    assert "HOOKSTORM_LOKI_SELECTOR" in skipped["loki"]
    assert "HOOKSTORM_DATADOG_APP_KEY" in skipped["datadog"]
    serialized = json.dumps(report)
    assert "dd-api-key" not in serialized
    assert "loki.example.test" not in serialized


def test_auto_provider_selection_skips_ambiguous_candidates() -> None:
    selected, report = _auto_select_provider_source(
        "auto",
        provider=None,
        event_id="evt_1A2B3C",
        github_owner=None,
        github_repo=None,
        github_hook_id=None,
        github_delivery_id=None,
        shopify_store="store.myshopify.com",
        shopify_cli_runner=lambda *args, **kwargs: None,
        environment={
            "HOOKSTORM_STRIPE_API_KEY": "sk_test_private",
            "HOOKSTORM_SHOPIFY_CLI": "shopify",
        },
    )

    assert selected is None
    assert report["status"] == "ambiguous"
    assert report["selected"] is None
    assert set(report["candidates"]) == {"stripe", "shopify"}
    assert "explicitly" in report["reason"]
    assert "sk_test_private" not in json.dumps(report)


def test_auto_provider_selection_uses_explicit_provider_hint() -> None:
    selected, report = _auto_select_provider_source(
        "auto",
        provider="shopify",
        event_id="evt_1A2B3C",
        github_owner=None,
        github_repo=None,
        github_hook_id=None,
        github_delivery_id=None,
        shopify_store="store.myshopify.com",
        shopify_cli_runner=lambda *args, **kwargs: None,
        environment={
            "HOOKSTORM_STRIPE_API_KEY": "sk_test_private",
            "HOOKSTORM_SHOPIFY_CLI": "shopify",
        },
    )

    assert selected == "shopify"
    assert report["status"] == "selected"
    assert report["candidates"] == ["shopify"]


def test_unified_investigation_auto_selects_configured_stripe_and_receiver_source(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "HOOKSTORM_GITHUB_TOKEN",
        "HOOKSTORM_LOKI_URL",
        "HOOKSTORM_LOKI_SELECTOR",
        "HOOKSTORM_DATADOG_API_KEY",
        "HOOKSTORM_DATADOG_APP_KEY",
        "HOOKSTORM_SHOPIFY_CLI",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOOKSTORM_STRIPE_API_KEY", "sk_test_private")
    _investigation_receiver_evidence(
        tmp_path,
        event_id="evt_1A2B3C",
        provider="stripe",
        provider_delivery_id="evt_1A2B3C",
        request_id="req_123",
    )
    event = {
        "id": "evt_1A2B3C",
        "object": "event",
        "type": "payment_intent.succeeded",
        "created": 1795860000,
        "livemode": False,
        "pending_webhooks": 1,
        "request": {"id": "req_123"},
        "data": {"object": {"id": "pi_private", "metadata": {"secret": "hidden"}}},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/v1/events/evt_1A2B3C"
        return httpx.Response(200, json=event)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    server = create_server(
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=False,
        stripe_http_client=client,
    )
    result = _call_tool(
        server,
        "hookstorm_investigate_delivery",
        {
            "event_id": "evt_1A2B3C",
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T11:00:00Z",
            "sources": ["auto"],
            "evidence_path": "receiver.jsonl",
            "provider": "stripe",
            "request_id": "req_123",
            "provider_delivery_id": "evt_1A2B3C",
            "provider_source": "auto",
        },
    )
    client.close()

    assert result["source_selection"]["mode"] == "auto"
    assert result["source_selection"]["selected"] == ["jsonl"]
    assert result["provider_selection"]["mode"] == "auto"
    assert result["provider_selection"]["selected"] == "stripe"
    assert result["provider_evidence"]["status"] == "observed"
    assert result["receiver_evidence"]["root_cause"]["confirmed"] is True
    serialized = json.dumps(result)
    assert "sk_test_private" not in serialized
    assert "pi_private" not in serialized
    assert "hidden" not in serialized


def test_unified_investigation_with_no_auto_sources_fails_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "HOOKSTORM_GITHUB_TOKEN",
        "HOOKSTORM_STRIPE_API_KEY",
        "HOOKSTORM_LOKI_URL",
        "HOOKSTORM_LOKI_SELECTOR",
        "HOOKSTORM_DATADOG_API_KEY",
        "HOOKSTORM_DATADOG_APP_KEY",
        "HOOKSTORM_SHOPIFY_CLI",
    ):
        monkeypatch.delenv(name, raising=False)
    server = create_server(
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=False,
    )
    result = _call_tool(
        server,
        "hookstorm_investigate_delivery",
        {
            "event_id": "evt_unconfigured",
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T11:00:00Z",
            "sources": ["auto"],
            "provider_source": "auto",
        },
    )

    assert result["source_selection"]["selected"] == []
    assert result["source_selection"]["status"] == "no_configured_sources"
    assert result["provider_selection"]["selected"] is None
    assert result["provider_selection"]["status"] == "not_configured"
    assert result["receiver_evidence"]["evidence_integrity"]["complete"] is False
    assert result["receiver_evidence"]["root_cause"]["confirmed"] is False


def test_auto_provider_selection_requires_complete_github_delivery_identity() -> None:
    selected, report = _auto_select_provider_source(
        "auto",
        provider="github",
        event_id="evt_replay",
        github_owner="octocat",
        github_repo="hello-world",
        github_hook_id=42,
        github_delivery_id=12345678,
        shopify_store=None,
        shopify_cli_runner=None,
        environment={"HOOKSTORM_GITHUB_TOKEN": "github-read-secret"},
    )

    assert selected == "github"
    assert report["status"] == "selected"
    assert report["candidates"] == ["github"]
    assert "github-read-secret" not in json.dumps(report)



def test_unified_investigation_exposes_evidence_consistency_and_root_cause_explanation(
    tmp_path: Path,
) -> None:
    _investigation_receiver_evidence(
        tmp_path,
        event_id="evt_reasoning_1",
        provider="github",
        provider_delivery_id="delivery-42",
        request_id="req-42",
    )
    server = create_server(
        history_db=tmp_path / "history.sqlite3",
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=False,
    )

    result = _call_tool(
        server,
        "hookstorm_investigate_delivery",
        {
            "event_id": "evt_reasoning_1",
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T11:00:00Z",
            "sources": ["jsonl"],
            "evidence_path": "receiver.jsonl",
            "provider": "github",
            "provider_delivery_id": "delivery-42",
            "request_id": "req-42",
        },
    )

    consistency = result["evidence_consistency"]
    explanation = result["root_cause_explanation"]
    assert consistency["status"] == "consistent"
    assert consistency["receiver_sources"][0]["source"] == "jsonl"
    assert consistency["receiver_sources"][0]["confirmed_receiver_code"] == "signature_invalid"
    assert explanation["status"] == "confirmed"
    assert explanation["cause"]["code"] == "signature_invalid"
    assert explanation["cause"]["stage"] == "authentication"
    assert explanation["confirmed_facts"]
    unified = result["investigation_report"]
    assert unified["schema_version"] == 1
    assert unified["status"] == "confirmed"
    assert unified["root_cause"]["cause"]["code"] == "signature_invalid"
    unified_receiver_fact = next(
        item for item in unified["root_cause"]["confirmed_facts"]
        if item["id"] == "receiver_failure_code"
    )
    assert unified_receiver_fact["source"] == "receiver_structured_logs"
    assert unified_receiver_fact["evidence_refs"] == ["receiver_evidence.root_cause"]
    assert unified["replay"]["execution_started"] is False
    serialized = json.dumps(result)
    assert "private receiver message" not in serialized


def test_unified_investigation_recommends_only_guarded_loopback_replay(
    tmp_path: Path,
) -> None:
    scenario_path = _guarded_replay_scenario(
        tmp_path,
        "http://127.0.0.1:8000/state",
    )
    db = tmp_path / "history.sqlite3"
    target = "http://127.0.0.1:8000/webhook"
    run_id = _failed_run(scenario_path, target, db)
    _investigation_receiver_evidence(
        tmp_path,
        event_id="evt_replay",
        provider="github",
        provider_delivery_id="delivery-42",
        request_id="req-42",
    )
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=True,
    )

    result = _call_tool(
        server,
        "hookstorm_investigate_delivery",
        {
            "event_id": "evt_replay",
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T11:00:00Z",
            "sources": ["jsonl"],
            "evidence_path": "receiver.jsonl",
            "provider": "github",
            "provider_delivery_id": "delivery-42",
            "request_id": "req-42",
            "run_id": run_id,
            "scenario_path": str(scenario_path),
        },
    )

    recommendation = result["replay_recommendation"]
    assert recommendation["status"] == "ready_for_review"
    assert recommendation["recommended"] is True
    assert recommendation["eligible_for_guarded_replay"] is True
    assert recommendation["execution_started"] is False
    assert recommendation["context"]["source_run_id"] == run_id
    assert recommendation["context"]["target"] == target
    assert recommendation["context"]["event_id"] == "evt_replay"
    assert recommendation["tool"] == "hookstorm_replay_with_idempotency_guard"
    serialized = json.dumps(recommendation)
    assert "payload-must-not-leak" not in serialized
    assert "header-value-must-not-leak" not in serialized


def test_guarded_replay_reservation_blocks_retry_after_ambiguous_send_error(
    tmp_path: Path,
    receiver,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base, state = receiver
    scenario_path = _guarded_replay_scenario(tmp_path, f"{base}/state")
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(scenario_path, base, db)
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=True,
    )
    calls = {"count": 0}

    async def ambiguous_send(*args, **kwargs):
        calls["count"] += 1
        raise httpx.ReadTimeout("simulated response lost after request dispatch")

    monkeypatch.setattr(mcp_server_module, "run_scenario", ambiguous_send)
    arguments = {
        "run_id": run_id,
        "scenario_path": "scenarios/guarded-replay.yaml",
        "event_id": "evt_replay",
        "target": base,
        "expected_unprocessed_json": {"processed_events": 0},
        "expected_processed_json": {"processed_events": 1},
        "confirm": True,
    }

    first = _call_tool(
        server,
        "hookstorm_replay_with_idempotency_guard",
        arguments,
    )
    assert first["execution_status"] == "outcome_unknown"
    assert first["request_may_have_been_sent"] is True
    assert first["retry_allowed"] is False
    assert first["error_type"] == "ReadTimeout"
    assert calls["count"] == 1
    assert get_replay_attempt(run_id, "evt_replay", db)["state"] == "outcome_unknown"

    second = _call_tool(
        server,
        "hookstorm_replay_with_idempotency_guard",
        arguments,
    )
    assert second["executed"] is False
    assert second["reason_code"] == "replay_already_reserved"
    assert second["existing_replay_attempt"]["state"] == "outcome_unknown"
    assert calls["count"] == 1
    assert state["requests"] == []

    investigation = _call_tool(
        server,
        "hookstorm_investigate_delivery",
        {
            "event_id": "evt_replay",
            "start": "2026-11-28T10:00:00Z",
            "end": "2026-11-28T11:00:00Z",
            "sources": ["auto"],
            "run_id": run_id,
            "scenario_path": "scenarios/guarded-replay.yaml",
        },
    )
    assert investigation["local_history"]["replay_attempt"]["state"] == "outcome_unknown"
    assert investigation["replay_recommendation"]["status"] == "blocked"
    assert investigation["replay_recommendation"]["reason_codes"] == [
        "replay_attempt_already_reserved"
    ]


def test_guarded_replay_persists_delivery_before_post_probe_failure(
    tmp_path: Path,
    receiver,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base, state = receiver
    scenario_path = _guarded_replay_scenario(tmp_path, f"{base}/state")
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(scenario_path, base, db)
    original_probe = mcp_server_module.probe_business_state
    original_run = mcp_server_module.run_scenario
    calls = {"count": 0}
    captured = {}

    async def capture_run(*args, **kwargs):
        result = await original_run(*args, **kwargs)
        captured["run_id"] = result["run_id"]
        return result

    async def fail_post_probe(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 2:
            saved = get_run(captured["run_id"], db)
            assert saved["summary"]["success"] is False
            assert saved["idempotency_guard"]["post_replay_probe"]["state"] == "pending"
            raise httpx.ReadTimeout("simulated state endpoint timeout")
        return await original_probe(*args, **kwargs)

    monkeypatch.setattr(mcp_server_module, "run_scenario", capture_run)
    monkeypatch.setattr(mcp_server_module, "probe_business_state", fail_post_probe)
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=True,
    )
    result = _call_tool(
        server,
        "hookstorm_replay_with_idempotency_guard",
        {
            "run_id": run_id,
            "scenario_path": "scenarios/guarded-replay.yaml",
            "event_id": "evt_replay",
            "target": base,
            "expected_unprocessed_json": {"processed_events": 0},
            "expected_processed_json": {"processed_events": 1},
            "confirm": True,
        },
    )

    assert result["executed"] is True
    assert result["execution_status"] == "verification_failed"
    assert result["post_replay_probe_error_type"] == "ReadTimeout"
    assert result["idempotency_verified"] is False
    assert len(state["requests"]) == 1
    stored = get_run(result["run_id"], db)
    assert stored["idempotency_guard"]["verified"] is False
    assert stored["idempotency_guard"]["post_replay_probe"]["state"] == "unavailable"
    assert get_replay_attempt(run_id, "evt_replay", db)["state"] == "verification_failed"


def test_guarded_replay_claim_survives_run_history_save_failure(
    tmp_path: Path,
    receiver,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base, state = receiver
    scenario_path = _guarded_replay_scenario(tmp_path, f"{base}/state")
    db = tmp_path / "history.sqlite3"
    run_id = _failed_run(scenario_path, base, db)
    server = create_server(
        history_db=db,
        scenario_root=tmp_path,
        enable_replay=True,
    )

    def fail_save(*args, **kwargs):
        raise HistoryError("simulated local history write failure")

    monkeypatch.setattr(mcp_server_module, "save_run", fail_save)
    arguments = {
        "run_id": run_id,
        "scenario_path": "scenarios/guarded-replay.yaml",
        "event_id": "evt_replay",
        "target": base,
        "expected_unprocessed_json": {"processed_events": 0},
        "expected_processed_json": {"processed_events": 1},
        "confirm": True,
    }

    first = _call_tool(
        server,
        "hookstorm_replay_with_idempotency_guard",
        arguments,
    )
    assert first["executed"] is True
    assert first["history_saved"] is False
    assert first["execution_status"] == "history_save_failed"
    assert len(state["requests"]) == 1
    assert get_replay_attempt(run_id, "evt_replay", db)["state"] == "history_save_failed"

    state["effects"].clear()
    second = _call_tool(
        server,
        "hookstorm_replay_with_idempotency_guard",
        arguments,
    )
    assert second["executed"] is False
    assert second["reason_code"] == "replay_already_reserved"
    assert len(state["requests"]) == 1


def test_create_server_exposes_the_same_read_only_investigation_handler_to_local_ui(
    tmp_path: Path,
) -> None:
    service = create_server(
        history_db=tmp_path / "history.sqlite3",
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=False,
    )
    handler = get_local_investigation_handler(service)
    assert callable(handler)


def test_local_ui_callback_uses_the_existing_unified_investigation_pipeline(
    tmp_path: Path,
) -> None:
    scenario_path = _scenario_file(tmp_path)
    database = tmp_path / "history.sqlite3"
    run_id = _failed_run(
        scenario_path,
        "http://127.0.0.1:8000/webhook",
        database,
    )
    service = create_server(
        history_db=database,
        scenario_root=tmp_path,
        evidence_root=tmp_path,
        enable_replay=False,
    )
    investigator = get_local_investigation_handler(service)

    report = investigator(
        event_id="evt_replay",
        start="2026-11-28T00:00:00Z",
        end="2026-11-29T00:00:00Z",
        sources=["auto"],
        run_id=run_id,
        scenario_path="scenarios/replay.yaml",
        provider_source=None,
    )

    assert report["read_only"] is True
    assert report["event_id"] == "evt_replay"
    assert report["local_history"]["matching_runs"] == 1
    assert report["local_history"]["runs"][0]["local_correlation"]["status"] == "confirmed"
    assert report["investigation_report"]["status"] == "unconfirmed"
    assert "confidence" not in report["investigation_report"]["root_cause"]
    assert report["receiver_evidence"]["root_cause"]["confirmed"] is False
    assert report["provider_evidence"] is None
