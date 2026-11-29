from __future__ import annotations

import json

import httpx
import pytest

from hookstorm.evidence_sources import (
    EvidenceQuery,
    JsonlEvidenceSource,
    LokiEvidenceSource,
    parse_rfc3339_timestamp_ns,
)
from hookstorm.receiver_evidence import ReceiverEvidenceError, inspect_receiver_evidence


def _record(**overrides: object) -> dict:
    record = {
        "schema_version": 1,
        "timestamp": "2026-11-29T10:15:00Z",
        "provider": "stripe",
        "provider_delivery_id": "evt_1A2B3C",
        "event_id": "evt_1A2B3C",
        "event_type": "payment_intent.succeeded",
        "request_id": "req_123",
        "trace_id": "trace_123",
        "component": "webhook-handler",
        "severity": "error",
        "outcome": "rejected",
        "error_code": "signature_invalid",
        "message": "private raw message must not be returned",
        "stacktrace": "private stack frame must not be returned",
    }
    record.update(overrides)
    return record


def _loki_response(record: dict, timestamp_ns: int | None = None) -> dict:
    timestamp = timestamp_ns or parse_rfc3339_timestamp_ns(
        record["timestamp"], "record.timestamp"
    )
    return {
        "status": "success",
        "data": {
            "resultType": "streams",
            "result": [
                {
                    "stream": {"app": "hookstorm-receiver", "env": "test"},
                    "values": [[str(timestamp), json.dumps(record)]],
                }
            ],
        },
    }


def test_jsonl_source_implements_shared_contract_and_preserves_file_inspection(
    tmp_path,
) -> None:
    source_file = tmp_path / "receiver.jsonl"
    source_file.write_text(
        "\n".join(
            json.dumps(item)
            for item in [
                _record(),
                _record(event_id="different-event"),
            ]
        ),
        encoding="utf-8",
    )
    query = EvidenceQuery(
        event_id="evt_1A2B3C",
        provider="stripe",
        provider_delivery_id="evt_1A2B3C",
        start_ns=parse_rfc3339_timestamp_ns("2026-11-29T10:00:00Z", "start"),
        end_ns=parse_rfc3339_timestamp_ns("2026-11-29T10:30:00Z", "end"),
    )
    batch = JsonlEvidenceSource("receiver.jsonl", root=tmp_path).search(query)

    assert batch.source == "local_receiver_structured_logs"
    assert batch.complete is True
    assert len(batch.records) == 1
    assert batch.records[0]["event_id"] == "evt_1A2B3C"

    inspected = inspect_receiver_evidence(
        "receiver.jsonl",
        root=tmp_path,
        event_id="evt_1A2B3C",
        provider="stripe",
        provider_delivery_id="evt_1A2B3C",
    )
    assert inspected["status"] == "confirmed"
    assert inspected["source"] == batch.source
    assert inspected["evidence_file"] == "receiver.jsonl"


def test_loki_source_queries_exact_event_and_sanitizes_records() -> None:
    record = _record()
    start = parse_rfc3339_timestamp_ns("2026-11-29T10:00:00Z", "start")
    end = parse_rfc3339_timestamp_ns("2026-11-29T10:30:00Z", "end")
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        assert request.method == "GET"
        assert request.url.path == "/loki/api/v1/query_range"
        assert request.url.params["start"] == str(start)
        assert request.url.params["end"] == str(end)
        assert request.url.params["limit"] == "20"
        assert request.url.params["direction"] == "backward"
        logql = request.url.params["query"]
        assert '{app="hookstorm-receiver"} | json' in logql
        assert 'event_id="evt_1A2B3C"' in logql
        assert 'provider="stripe"' in logql
        assert 'provider_delivery_id="evt_1A2B3C"' in logql
        assert request.headers["X-Scope-OrgID"] == "tenant-123"
        assert request.headers["Authorization"].startswith("Basic ")
        return httpx.Response(200, json=_loki_response(record))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    query = EvidenceQuery(
        event_id="evt_1A2B3C",
        provider="stripe",
        provider_delivery_id="evt_1A2B3C",
        start_ns=start,
        end_ns=end,
        limit=20,
    )
    with LokiEvidenceSource(
        base_url="https://logs.example.test",
        selector='{app="hookstorm-receiver"}',
        username="123456",
        api_token="loki-private-token",
        tenant_id="tenant-123",
        client=client,
    ) as source:
        batch = source.search(query)
    client.close()

    assert len(captured) == 1
    assert batch.source == "loki_http_api"
    assert batch.complete is True
    assert len(batch.records) == 1
    assert batch.metadata["result_count"] == 1
    assert batch.metadata["matching_record_count"] == 1
    serialized = json.dumps(batch.records)
    assert "private raw message" not in serialized
    assert "private stack frame" not in serialized
    assert "loki-private-token" not in serialized


def test_loki_source_uses_shared_cause_confirmation_and_marks_limit_as_incomplete() -> None:
    from hookstorm.receiver_evidence import _build_evidence_report

    record = _record()
    timestamp = parse_rfc3339_timestamp_ns(record["timestamp"], "timestamp")
    start = parse_rfc3339_timestamp_ns("2026-11-29T10:00:00Z", "start")
    end = parse_rfc3339_timestamp_ns("2026-11-29T10:30:00Z", "end")
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json=_loki_response(record, timestamp),
            )
        )
    )
    with LokiEvidenceSource(
        base_url="https://logs.example.test",
        selector='{app="hookstorm-receiver"}',
        client=client,
    ) as source:
        batch = source.search(
            EvidenceQuery(
                event_id="evt_1A2B3C",
                provider="stripe",
                start_ns=start,
                end_ns=end,
                limit=1,
            )
        )
    client.close()

    report = _build_evidence_report(
        records=list(batch.records),
        event_id="evt_1A2B3C",
        provider="stripe",
        provider_delivery_id=None,
        request_id=None,
        source=batch.source,
        matching_record_count=batch.metadata["matching_record_count"],
        ignored_records=batch.ignored_records,
        truncated=batch.truncated,
        complete=batch.complete,
        metadata=batch.metadata,
    )
    assert report["status"] == "incomplete"
    assert report["root_cause"]["confirmed"] is False
    assert report["matches_truncated"] is True


def test_loki_source_rejects_unsafe_urls_selectors_and_auth_configuration() -> None:
    with pytest.raises(ReceiverEvidenceError, match="HTTPS"):
        LokiEvidenceSource(
            base_url="http://logs.example.test",
            selector='{app="hookstorm-receiver"}',
        )
    with pytest.raises(ReceiverEvidenceError, match="credentials"):
        LokiEvidenceSource(
            base_url="https://user:secret@logs.example.test",
            selector='{app="hookstorm-receiver"}',
        )
    with pytest.raises(ReceiverEvidenceError, match="simple label selector"):
        LokiEvidenceSource(
            base_url="https://logs.example.test",
            selector='{app="hookstorm-receiver"} | json',
        )
    with pytest.raises(ReceiverEvidenceError, match="Basic authentication"):
        LokiEvidenceSource(
            base_url="https://logs.example.test",
            selector='{app="hookstorm-receiver"}',
            username="only-user",
        )
    with pytest.raises(ReceiverEvidenceError, match="not both"):
        LokiEvidenceSource(
            base_url="https://logs.example.test",
            selector='{app="hookstorm-receiver"}',
            username="user",
            api_token="basic-token",
            bearer_token="bearer-token",
        )


def test_loki_source_rejects_oversized_time_windows_and_redirects() -> None:
    start = parse_rfc3339_timestamp_ns("2026-11-29T00:00:00Z", "start")
    end = parse_rfc3339_timestamp_ns("2026-11-30T01:00:00Z", "end")
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200)))
    with LokiEvidenceSource(
        base_url="https://logs.example.test",
        selector='{app="hookstorm-receiver"}',
        client=client,
    ) as source:
        with pytest.raises(ReceiverEvidenceError, match="24 hours"):
            source.search(
                EvidenceQuery(
                    event_id="evt_1A2B3C",
                    start_ns=start,
                    end_ns=end,
                )
            )
    client.close()

    redirect_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(302, headers={"Location": "https://other.example.test"})
        ),
        follow_redirects=True,
    )
    with LokiEvidenceSource(
        base_url="https://logs.example.test",
        selector='{app="hookstorm-receiver"}',
        client=redirect_client,
    ) as source:
        with pytest.raises(ReceiverEvidenceError, match="HTTP 302"):
            source.search(
                EvidenceQuery(
                    event_id="evt_1A2B3C",
                    start_ns=parse_rfc3339_timestamp_ns("2026-11-29T10:00:00Z", "start"),
                    end_ns=parse_rfc3339_timestamp_ns("2026-11-29T10:30:00Z", "end"),
                )
            )
    redirect_client.close()


def test_loki_time_parser_requires_explicit_timezone_and_valid_range() -> None:
    with pytest.raises(ReceiverEvidenceError, match="timezone"):
        parse_rfc3339_timestamp_ns("2026-11-29T10:00:00", "start")
    with pytest.raises(ReceiverEvidenceError, match="end_ns"):
        LokiEvidenceSource(
            base_url="https://logs.example.test",
            selector='{app="hookstorm-receiver"}',
        ).search(
            EvidenceQuery(
                event_id="evt_1A2B3C",
                start_ns=100,
                end_ns=100,
            )
        )


def test_loki_response_warnings_or_malformed_log_lines_suppress_confirmation() -> None:
    record = _record()
    start = parse_rfc3339_timestamp_ns("2026-11-29T10:00:00Z", "start")
    end = parse_rfc3339_timestamp_ns("2026-11-29T10:30:00Z", "end")
    payload = _loki_response(record)
    payload["warnings"] = ["query was partially evaluated"]
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    )
    with LokiEvidenceSource(
        base_url="https://logs.example.test",
        selector='{app="hookstorm-receiver"}',
        client=client,
    ) as source:
        warned = source.search(
            EvidenceQuery(
                event_id="evt_1A2B3C",
                provider="stripe",
                start_ns=start,
                end_ns=end,
            )
        )
    client.close()
    assert warned.complete is False

    malformed_payload = {
        "status": "success",
        "data": {
            "resultType": "streams",
            "result": [
                {
                    "stream": {"app": "hookstorm-receiver"},
                    "values": [[str(start + 1_000_000), "not-json"]],
                }
            ],
        },
    }
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=malformed_payload)
        )
    )
    with LokiEvidenceSource(
        base_url="https://logs.example.test",
        selector='{app="hookstorm-receiver"}',
        client=client,
    ) as source:
        malformed = source.search(
            EvidenceQuery(
                event_id="evt_1A2B3C",
                provider="stripe",
                start_ns=start,
                end_ns=end,
            )
        )
    client.close()
    assert malformed.complete is False
    assert malformed.ignored_records == 1
    assert malformed.records == ()


def test_loki_source_rejects_oversized_api_response() -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                content=b" " * (2 * 1024 * 1024 + 1),
            )
        )
    )
    with LokiEvidenceSource(
        base_url="https://logs.example.test",
        selector='{app="hookstorm-receiver"}',
        client=client,
    ) as source:
        with pytest.raises(ReceiverEvidenceError, match="2 MiB"):
            source.search(
                EvidenceQuery(
                    event_id="evt_1A2B3C",
                    start_ns=parse_rfc3339_timestamp_ns("2026-11-29T10:00:00Z", "start"),
                    end_ns=parse_rfc3339_timestamp_ns("2026-11-29T10:30:00Z", "end"),
                )
            )
    client.close()


def test_loki_http_is_allowed_only_for_loopback_development() -> None:
    source = LokiEvidenceSource(
        base_url="http://127.0.0.1:3100",
        selector='{app="hookstorm-receiver"}',
        client=httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200))),
    )
    source.close()
