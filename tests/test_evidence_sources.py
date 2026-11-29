from __future__ import annotations

import json

import httpx
import pytest

from hookstorm.evidence_sources import (
    EvidenceQuery,
    JsonlEvidenceSource,
    LokiEvidenceSource,
    OtlpJsonEvidenceSource,
    TempoTraceEvidenceSource,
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


def test_rfc3339_query_timestamp_parser_preserves_nine_fractional_digits() -> None:
    start = parse_rfc3339_timestamp_ns("2026-11-29T12:00:00.123456789+02:00", "start")
    assert start == parse_rfc3339_timestamp_ns("2026-11-29T10:00:00.123456789Z", "start")
    assert start + 1 == parse_rfc3339_timestamp_ns(
        "2026-11-29T10:00:00.123456790Z",
        "end",
    )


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


def _otel_log_record(
    *,
    event_id: str = "evt_otel_1",
    outcome: str = "rejected",
    error_code: str = "signature_invalid",
    severity_number: int = 17,
    severity_text: str = "ERROR",
) -> dict:
    return {
        "timeUnixNano": "1795860900123456789",
        "observedTimeUnixNano": "1795860901123456789",
        "severityNumber": severity_number,
        "severityText": severity_text,
        "body": {"stringValue": "raw webhook payload and stack trace must not be surfaced"},
        "traceId": "0123456789abcdef0123456789abcdef",
        "spanId": "0123456789abcdef",
        "eventName": "webhook.delivery",
        "attributes": [
            {"key": "hookstorm.event_id", "value": {"stringValue": event_id}},
            {"key": "hookstorm.provider", "value": {"stringValue": "stripe"}},
            {"key": "hookstorm.provider_delivery_id", "value": {"stringValue": "evt_otel_1"}},
            {"key": "hookstorm.event_type", "value": {"stringValue": "payment_intent.succeeded"}},
            {"key": "hookstorm.outcome", "value": {"stringValue": outcome}},
            {"key": "hookstorm.error_code", "value": {"stringValue": error_code}},
            {"key": "hookstorm.request_id", "value": {"stringValue": "req_otel_1"}},
            {"key": "http.request.id", "value": {"stringValue": "req_otel_1"}},
        ],
    }


def _otel_export(record: dict) -> dict:
    return {
        "resourceLogs": [
            {
                "resource": {
                    "attributes": [
                        {"key": "service.name", "value": {"stringValue": "orders-api"}},
                        {"key": "deployment.environment.name", "value": {"stringValue": "staging"}},
                    ]
                },
                "scopeLogs": [
                    {
                        "scope": {"name": "com.example.webhooks", "version": "1.2.3"},
                        "logRecords": [record],
                    }
                ],
            }
        ]
    }


def test_otlp_json_source_normalizes_structured_log_records_without_body_leakage(
    tmp_path,
) -> None:
    from hookstorm.evidence_sources import OtlpJsonEvidenceSource
    from hookstorm.receiver_evidence import _build_evidence_report

    path = tmp_path / "otel-export.json"
    path.write_text(json.dumps(_otel_export(_otel_log_record())), encoding="utf-8")
    batch = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(
            event_id="evt_otel_1",
            provider="stripe",
            provider_delivery_id="evt_otel_1",
            request_id="req_otel_1",
        )
    )

    assert batch.source == "opentelemetry_otlp_json_export"
    assert batch.complete is True
    assert len(batch.records) == 1
    normalized = batch.records[0]
    assert normalized["event_id"] == "evt_otel_1"
    assert normalized["event_type"] == "payment_intent.succeeded"
    assert normalized["event_name"] == "webhook.delivery"
    assert normalized["component"] == "orders-api"
    assert normalized["severity"] == "error"
    assert normalized["severity_text"] == "ERROR"
    assert normalized["severity_number"] == 17
    assert normalized["trace_id"] == "0123456789abcdef0123456789abcdef"
    assert normalized["span_id"] == "0123456789abcdef"

    report = _build_evidence_report(
        records=list(batch.records),
        event_id="evt_otel_1",
        provider="stripe",
        provider_delivery_id="evt_otel_1",
        request_id="req_otel_1",
        source=batch.source,
        matching_record_count=batch.metadata["matching_record_count"],
        ignored_records=batch.ignored_records,
        truncated=batch.truncated,
        complete=batch.complete,
        metadata=batch.metadata,
    )
    assert report["status"] == "confirmed"
    assert report["root_cause"]["code"] == "signature_invalid"
    serialized = json.dumps(report)
    assert "raw webhook payload" not in serialized
    assert "stack trace must not be surfaced" not in serialized
    assert "deployment.environment.name" not in serialized


def test_otlp_jsonl_supports_multiple_export_envelopes_and_observed_timestamp_fallback(
    tmp_path,
) -> None:
    from hookstorm.evidence_sources import OtlpJsonEvidenceSource

    first = _otel_log_record(event_id="evt_other")
    second = _otel_log_record()
    second.pop("timeUnixNano")
    path = tmp_path / "otel-export.jsonl"
    path.write_text(
        "\n".join(
            json.dumps(item)
            for item in (_otel_export(first), _otel_export(second))
        ),
        encoding="utf-8",
    )
    batch = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(
            event_id="evt_otel_1",
            provider="stripe",
            request_id="req_otel_1",
        )
    )

    assert batch.complete is True
    assert len(batch.records) == 1
    assert batch.records[0]["timestamp"] == "2026-11-28T10:15:01.123456789Z"
    exact_start = 1795860901123456790
    too_early = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(
            event_id="evt_otel_1",
            provider="stripe",
            start_ns=exact_start,
            end_ns=exact_start + 10_000,
        )
    )
    assert too_early.records == ()
    assert too_early.complete is True
    assert batch.records[0]["event_id"] == "evt_otel_1"


def test_otlp_json_source_requires_explicit_identity_outcome_and_consistent_severity(
    tmp_path,
) -> None:
    from hookstorm.evidence_sources import OtlpJsonEvidenceSource

    record = _otel_log_record()
    record["severityText"] = "INFO"
    path = tmp_path / "otel-export.json"
    path.write_text(json.dumps(_otel_export(record)), encoding="utf-8")
    mismatch = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(event_id="evt_otel_1", provider="stripe")
    )
    assert mismatch.complete is False
    assert mismatch.ignored_records == 1
    assert mismatch.records == ()

    record = _otel_log_record()
    record["attributes"] = [
        item for item in record["attributes"]
        if item["key"] != "hookstorm.outcome"
    ]
    path.write_text(json.dumps(_otel_export(record)), encoding="utf-8")
    missing_outcome = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(event_id="evt_otel_1", provider="stripe")
    )
    assert missing_outcome.complete is False
    assert missing_outcome.ignored_records == 1
    assert missing_outcome.records == ()


def test_otlp_json_source_accepts_unspecified_severity_number_with_explicit_text(
    tmp_path,
) -> None:
    from hookstorm.evidence_sources import OtlpJsonEvidenceSource

    record = _otel_log_record(severity_number=0, severity_text="ERROR")
    path = tmp_path / "otel-export.json"
    path.write_text(json.dumps(_otel_export(record)), encoding="utf-8")
    batch = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(
            event_id="evt_otel_1",
            provider="stripe",
            provider_delivery_id="evt_otel_1",
        )
    )
    assert batch.complete is True
    assert len(batch.records) == 1
    assert batch.records[0]["severity"] == "error"
    assert batch.records[0]["severity_number"] == 0


def test_otlp_json_source_rejects_conflicting_identity_attributes_and_bad_trace_ids(
    tmp_path,
) -> None:
    from hookstorm.evidence_sources import OtlpJsonEvidenceSource

    record = _otel_log_record()
    record["attributes"].append(
        {"key": "hookstorm.event_id", "value": {"stringValue": "evt_someone_else"}}
    )
    path = tmp_path / "otel-export.json"
    path.write_text(json.dumps(_otel_export(record)), encoding="utf-8")
    conflicting = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(event_id="evt_otel_1", provider="stripe")
    )
    assert conflicting.complete is False
    assert conflicting.records == ()

    record = _otel_log_record()
    record["traceId"] = "not-a-trace-id"
    path.write_text(json.dumps(_otel_export(record)), encoding="utf-8")
    invalid_trace = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(event_id="evt_otel_1", provider="stripe")
    )
    assert invalid_trace.complete is False
    assert invalid_trace.records == ()


def test_otlp_json_source_rejects_paths_outside_root_and_result_truncation(
    tmp_path,
) -> None:
    from hookstorm.evidence_sources import OtlpJsonEvidenceSource
    from hookstorm.receiver_evidence import ReceiverEvidenceError

    export = _otel_export(_otel_log_record())
    outside = tmp_path / "external.json"
    outside.write_text(json.dumps(export), encoding="utf-8")
    root = tmp_path / "exports"
    root.mkdir()
    with pytest.raises(ReceiverEvidenceError, match="inside"):
        OtlpJsonEvidenceSource(str(outside), root=root)

    many = _otel_export(_otel_log_record())
    many["resourceLogs"][0]["scopeLogs"][0]["logRecords"] = [
        _otel_log_record() for _ in range(2)
    ]
    (root / "many.json").write_text(json.dumps(many), encoding="utf-8")
    batch = OtlpJsonEvidenceSource("many.json", root=root).search(
        EvidenceQuery(
            event_id="evt_otel_1",
            provider="stripe",
            limit=1,
        )
    )
    assert batch.truncated is True
    assert batch.complete is False
    assert len(batch.records) == 1


def test_otlp_export_record_count_cap_marks_evidence_incomplete(tmp_path) -> None:
    from hookstorm.evidence_sources import OtlpJsonEvidenceSource

    record = {
        "timeUnixNano": "1795860900123456789",
        "severityNumber": 17,
        "severityText": "ERROR",
        "attributes": [
            {"key": "hookstorm.event_id", "value": {"stringValue": "evt_otel_1"}},
            {"key": "hookstorm.provider", "value": {"stringValue": "stripe"}},
            {"key": "hookstorm.outcome", "value": {"stringValue": "rejected"}},
            {"key": "hookstorm.error_code", "value": {"stringValue": "signature_invalid"}},
        ],
    }
    export = {
        "resourceLogs": [
            {
                "scopeLogs": [
                    {
                        "logRecords": [record for _ in range(10_001)],
                    }
                ]
            }
        ]
    }
    path = tmp_path / "many-otel-records.json"
    path.write_text(json.dumps(export), encoding="utf-8")
    batch = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(
            event_id="evt_otel_1",
            provider="stripe",
            limit=25,
        )
    )
    assert batch.truncated is True
    assert batch.complete is False
    assert len(batch.records) == 25
    assert batch.metadata["candidate_record_count"] == 10_000


def _datadog_log(
    *,
    event_id: str = "evt_datadog_1",
    status: str = "error",
    request_id_key: str = "http.request.id",
) -> dict:
    return {
        "id": "log_123",
        "type": "log",
        "attributes": {
            "timestamp": "2026-11-28T10:15:00.123456789Z",
            "status": status,
            "service": "orders-api",
            "message": "private message and raw payload must not be returned",
            "attributes": {
                "hookstorm.event_id": event_id,
                "hookstorm.provider": "stripe",
                "hookstorm.provider_delivery_id": event_id,
                "hookstorm.outcome": "rejected",
                "hookstorm.error_code": "signature_invalid",
                request_id_key: "req_datadog_1",
                "trace_id": "0123456789abcdef0123456789abcdef",
                "span_id": "0123456789abcdef",
            },
        },
    }


def test_datadog_source_builds_exact_read_only_search_and_sanitizes_results() -> None:
    from hookstorm.evidence_sources import DatadogEvidenceSource

    start = parse_rfc3339_timestamp_ns("2026-11-28T10:00:00.000000000Z", "start")
    end = parse_rfc3339_timestamp_ns("2026-11-28T10:30:00.000000000Z", "end")
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        assert request.method == "POST"
        assert request.url == "https://api.datadoghq.com/api/v2/logs/events/search"
        assert request.headers["DD-API-KEY"] == "api-private"
        assert request.headers["DD-APPLICATION-KEY"] == "app-private"
        body = json.loads(request.content)
        query = body["filter"]["query"]
        assert '@hookstorm.event_id:"evt_datadog_1"' in query
        assert '@hookstorm.provider:"stripe"' in query
        assert '@hookstorm.provider_delivery_id:"evt_datadog_1"' in query
        assert '(@hookstorm.request_id:"req_datadog_1" OR @http.request.id:"req_datadog_1")' in query
        assert body["filter"]["from"] == "2026-11-28T10:00:00.000000000Z"
        assert body["filter"]["to"] == "2026-11-28T10:30:00.000000000Z"
        assert body["filter"]["indexes"] == ["webhooks"]
        assert body["page"] == {"limit": 20}
        assert body["sort"] == "timestamp"
        return httpx.Response(
            200,
            json={
                "data": [_datadog_log()],
                "meta": {"status": "done", "page": {}},
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with DatadogEvidenceSource(
        site="datadoghq.com",
        api_key="api-private",
        app_key="app-private",
        index="webhooks",
        client=client,
    ) as source:
        batch = source.search(
            EvidenceQuery(
                event_id="evt_datadog_1",
                provider="stripe",
                provider_delivery_id="evt_datadog_1",
                request_id="req_datadog_1",
                start_ns=start,
                end_ns=end,
                limit=20,
            )
        )
    client.close()

    assert len(captured) == 1
    assert batch.source == "datadog_logs_search_api"
    assert batch.complete is True
    assert len(batch.records) == 1
    record = batch.records[0]
    assert record["event_id"] == "evt_datadog_1"
    assert record["timestamp"] == "2026-11-28T10:15:00.123456789Z"
    assert record["component"] == "orders-api"
    assert record["trace_id"] == "0123456789abcdef0123456789abcdef"
    assert record["span_id"] == "0123456789abcdef"
    serialized = json.dumps(batch.records)
    assert "private message" not in serialized
    assert "raw payload" not in serialized
    assert "api-private" not in serialized


def test_datadog_source_marks_cursor_warnings_and_timeout_as_incomplete() -> None:
    from hookstorm.evidence_sources import DatadogEvidenceSource
    from hookstorm.receiver_evidence import _build_evidence_report

    start = parse_rfc3339_timestamp_ns("2026-11-28T10:00:00Z", "start")
    end = parse_rfc3339_timestamp_ns("2026-11-28T10:30:00Z", "end")
    responses = [
        {
            "data": [_datadog_log()],
            "meta": {"status": "done", "page": {"after": "cursor-next"}},
        },
        {
            "data": [_datadog_log()],
            "meta": {"status": "done", "page": {}, "warnings": [{"code": "partial", "detail": "partial"}]},
        },
        {
            "data": [_datadog_log()],
            "meta": {"status": "timeout", "page": {}},
        },
    ]
    for response in responses:
        client = httpx.Client(
            transport=httpx.MockTransport(
                lambda request, payload=response: httpx.Response(200, json=payload)
            )
        )
        with DatadogEvidenceSource(
            api_key="api-private",
            app_key="app-private",
            client=client,
        ) as source:
            batch = source.search(
                EvidenceQuery(
                    event_id="evt_datadog_1",
                    provider="stripe",
                    start_ns=start,
                    end_ns=end,
                    limit=20,
                )
            )
        client.close()
        assert batch.complete is False
        report = _build_evidence_report(
            records=list(batch.records),
            event_id="evt_datadog_1",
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
        assert report["root_cause"]["confirmed"] is False
        assert report["status"] == "incomplete"


def test_datadog_source_requires_supported_site_credentials_and_safe_identifiers() -> None:
    from hookstorm.evidence_sources import DatadogEvidenceSource
    from hookstorm.receiver_evidence import ReceiverEvidenceError

    with pytest.raises(ReceiverEvidenceError, match="site"):
        DatadogEvidenceSource(
            site="attacker.example",
            api_key="api",
            app_key="app",
        )
    with pytest.raises(ReceiverEvidenceError, match="read credential"):
        DatadogEvidenceSource(
            site="datadoghq.com",
            api_key="",
            app_key="app",
        )

    start = parse_rfc3339_timestamp_ns("2026-11-28T10:00:00Z", "start")
    end = parse_rfc3339_timestamp_ns("2026-11-28T10:30:00Z", "end")
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"data": []}))
    )
    with DatadogEvidenceSource(
        api_key="api",
        app_key="app",
        client=client,
    ) as source:
        with pytest.raises(ReceiverEvidenceError, match="event_id"):
            source.search(
                EvidenceQuery(
                    event_id='evt_1" OR *',
                    start_ns=start,
                    end_ns=end,
                )
            )
    client.close()


def test_datadog_source_uses_supported_regional_sites_and_pagination_cursor() -> None:
    from hookstorm.evidence_sources import DatadogEvidenceSource

    captured: list[httpx.Request] = []
    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        body = json.loads(request.content)
        assert body["page"] == {"limit": 10, "cursor": "opaque-cursor"}
        return httpx.Response(
            200,
            json={"data": [], "meta": {"status": "done", "page": {}}},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with DatadogEvidenceSource(
        site="us3.datadoghq.com",
        api_key="api",
        app_key="app",
        client=client,
    ) as source:
        batch = source.search(
            EvidenceQuery(
                event_id="evt_datadog_1",
                start_ns=parse_rfc3339_timestamp_ns("2026-11-28T10:00:00Z", "start"),
                end_ns=parse_rfc3339_timestamp_ns("2026-11-28T10:30:00Z", "end"),
                limit=10,
                cursor="opaque-cursor",
            )
        )
    client.close()
    assert captured[0].url.host == "api.us3.datadoghq.com"
    assert batch.complete is False
    assert batch.truncated is True


def test_datadog_source_does_not_confirm_from_a_continuation_page() -> None:
    from hookstorm.evidence_sources import DatadogEvidenceSource
    from hookstorm.receiver_evidence import _build_evidence_report

    start = parse_rfc3339_timestamp_ns("2026-11-28T10:00:00Z", "start")
    end = parse_rfc3339_timestamp_ns("2026-11-28T10:30:00Z", "end")
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        body = json.loads(request.content)
        assert body["page"] == {"limit": 20, "cursor": "cursor-from-first-page"}
        return httpx.Response(
            200,
            json={"data": [_datadog_log()], "meta": {"status": "done", "page": {}}},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with DatadogEvidenceSource(
        api_key="api-private",
        app_key="app-private",
        client=client,
    ) as source:
        batch = source.search(
            EvidenceQuery(
                event_id="evt_datadog_1",
                provider="stripe",
                start_ns=start,
                end_ns=end,
                limit=20,
                cursor="cursor-from-first-page",
            )
        )
    client.close()

    assert len(captured) == 1
    assert batch.truncated is True
    assert batch.complete is False
    report = _build_evidence_report(
        records=list(batch.records),
        event_id="evt_datadog_1",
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


def test_datadog_source_requires_pagination_metadata_and_caps_response_size() -> None:
    from hookstorm.evidence_sources import DatadogEvidenceSource
    from hookstorm.receiver_evidence import ReceiverEvidenceError

    start = parse_rfc3339_timestamp_ns("2026-11-28T10:00:00Z", "start")
    end = parse_rfc3339_timestamp_ns("2026-11-28T10:30:00Z", "end")
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={"data": [_datadog_log()], "meta": {"status": "done"}},
            )
        )
    )
    with DatadogEvidenceSource(
        api_key="api-private",
        app_key="app-private",
        client=client,
    ) as source:
        batch = source.search(
            EvidenceQuery(
                event_id="evt_datadog_1",
                provider="stripe",
                start_ns=start,
                end_ns=end,
                limit=20,
            )
        )
    client.close()
    assert batch.complete is False
    assert batch.metadata["pagination_metadata_complete"] is False

    large_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                content=b" " * (2 * 1024 * 1024 + 1),
            )
        )
    )
    with DatadogEvidenceSource(
        api_key="api-private",
        app_key="app-private",
        client=large_client,
    ) as source:
        with pytest.raises(ReceiverEvidenceError, match="2 MiB"):
            source.search(
                EvidenceQuery(
                    event_id="evt_datadog_1",
                    start_ns=start,
                    end_ns=end,
                    limit=20,
                )
            )
    large_client.close()


def test_datadog_source_sanitizes_provider_errors_without_echoing_response_body() -> None:
    from hookstorm.evidence_sources import DatadogEvidenceSource
    from hookstorm.receiver_evidence import ReceiverEvidenceError

    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                403,
                content=b"private api key rejected; do not echo this body",
            )
        )
    )
    with DatadogEvidenceSource(
        api_key="api-private",
        app_key="app-private",
        client=client,
    ) as source:
        with pytest.raises(ReceiverEvidenceError, match="logs_read_data"):
            source.search(
                EvidenceQuery(
                    event_id="evt_datadog_1",
                    start_ns=parse_rfc3339_timestamp_ns("2026-11-28T10:00:00Z", "start"),
                    end_ns=parse_rfc3339_timestamp_ns("2026-11-28T10:30:00Z", "end"),
                )
            )
    client.close()


def test_datadog_source_marks_returned_identity_mismatch_as_incomplete() -> None:
    from hookstorm.evidence_sources import DatadogEvidenceSource

    start = parse_rfc3339_timestamp_ns("2026-11-28T10:00:00Z", "start")
    end = parse_rfc3339_timestamp_ns("2026-11-28T10:30:00Z", "end")
    mismatched = _datadog_log(event_id="evt_another_delivery")
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={"data": [mismatched], "meta": {"status": "done", "page": {}}},
            )
        )
    )
    with DatadogEvidenceSource(
        api_key="api-private",
        app_key="app-private",
        client=client,
    ) as source:
        batch = source.search(
            EvidenceQuery(
                event_id="evt_datadog_1",
                provider="stripe",
                start_ns=start,
                end_ns=end,
            )
        )
    client.close()

    assert batch.records == ()
    assert batch.ignored_records == 1
    assert batch.complete is False


def test_otlp_json_source_uses_numeric_severity_with_custom_text_context(
    tmp_path,
) -> None:
    record = _otel_log_record(severity_number=17, severity_text="ERR")
    path = tmp_path / "otel-export.json"
    path.write_text(json.dumps(_otel_export(record)), encoding="utf-8")
    batch = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(
            event_id="evt_otel_1",
            provider="stripe",
            provider_delivery_id="evt_otel_1",
        )
    )
    assert batch.complete is True
    assert len(batch.records) == 1
    assert batch.records[0]["severity"] == "error"
    assert batch.records[0]["severity_text"] == "ERR"


@pytest.mark.parametrize("severity_text", [17, "ERROR customer-id=secret"])
def test_otlp_json_source_rejects_invalid_severity_text(
    tmp_path,
    severity_text: object,
) -> None:
    record = _otel_log_record()
    record["severityText"] = severity_text
    path = tmp_path / "otel-export.json"
    path.write_text(json.dumps(_otel_export(record)), encoding="utf-8")
    batch = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(event_id="evt_otel_1", provider="stripe")
    )
    assert batch.complete is False
    assert batch.records == ()
    assert batch.ignored_records == 1


def test_otlp_json_source_marks_malformed_candidate_identity_incomplete(
    tmp_path,
) -> None:
    valid = _otel_log_record()
    malformed = _otel_log_record()
    malformed["attributes"] = [
        item
        for item in malformed["attributes"]
        if item["key"] != "hookstorm.event_id"
    ]
    malformed["attributes"].append(
        {"key": "hookstorm.event_id", "value": {"boolValue": True}}
    )
    export = _otel_export(valid)
    export["resourceLogs"][0]["scopeLogs"][0]["logRecords"].append(malformed)
    path = tmp_path / "otel-export.json"
    path.write_text(json.dumps(export), encoding="utf-8")

    batch = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(
            event_id="evt_otel_1",
            provider="stripe",
            provider_delivery_id="evt_otel_1",
        )
    )
    assert len(batch.records) == 1
    assert batch.complete is False
    assert batch.ignored_records == 1


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("traceId", "00000000000000000000000000000000"),
        ("spanId", "0000000000000000"),
    ],
)
def test_otlp_json_source_rejects_all_zero_trace_context_ids(
    tmp_path,
    field: str,
    invalid_value: str,
) -> None:
    record = _otel_log_record()
    record[field] = invalid_value
    path = tmp_path / "otel-export.json"
    path.write_text(json.dumps(_otel_export(record)), encoding="utf-8")
    batch = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(
            event_id="evt_otel_1",
            provider="stripe",
            provider_delivery_id="evt_otel_1",
        )
    )
    assert batch.records == ()
    assert batch.complete is False
    assert batch.ignored_records == 1


def test_otlp_json_source_marks_non_list_identity_attributes_as_incomplete(
    tmp_path,
) -> None:
    record = _otel_log_record()
    record["attributes"] = {"hookstorm.event_id": "evt_otel_1"}
    path = tmp_path / "otel-export.json"
    path.write_text(json.dumps(_otel_export(record)), encoding="utf-8")
    batch = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(event_id="evt_otel_1", provider="stripe")
    )
    assert batch.records == ()
    assert batch.complete is False
    assert batch.ignored_records == 1


def test_otlp_json_source_marks_malformed_attribute_entries_incomplete(
    tmp_path,
) -> None:
    record = _otel_log_record()
    record["attributes"].append({"value": {"stringValue": "malformed-key-value"}})
    path = tmp_path / "otel-export.json"
    path.write_text(json.dumps(_otel_export(record)), encoding="utf-8")
    batch = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(
            event_id="evt_otel_1",
            provider="stripe",
            provider_delivery_id="evt_otel_1",
        )
    )
    assert batch.records == ()
    assert batch.complete is False
    assert batch.ignored_records == 1


def test_otlp_export_confirms_using_all_matches_when_report_caps_returned_records(
    tmp_path,
) -> None:
    from hookstorm.receiver_evidence import _build_evidence_report

    export = _otel_export(_otel_log_record())
    export["resourceLogs"][0]["scopeLogs"][0]["logRecords"] = [
        _otel_log_record() for _ in range(101)
    ]
    path = tmp_path / "many-matching-otel-records.json"
    path.write_text(json.dumps(export), encoding="utf-8")
    batch = OtlpJsonEvidenceSource(path.name, root=tmp_path).search(
        EvidenceQuery(
            event_id="evt_otel_1",
            provider="stripe",
            provider_delivery_id="evt_otel_1",
            limit=200,
        )
    )
    report = _build_evidence_report(
        records=list(batch.records),
        event_id="evt_otel_1",
        provider="stripe",
        provider_delivery_id="evt_otel_1",
        request_id=None,
        source=batch.source,
        matching_record_count=batch.metadata["matching_record_count"],
        ignored_records=batch.ignored_records,
        truncated=batch.truncated,
        complete=batch.complete,
        metadata=batch.metadata,
    )
    assert batch.complete is True
    assert report["status"] == "confirmed"
    assert report["matching_record_count"] == 101
    assert report["returned_record_count"] == 100
    assert report["matches_truncated"] is True
    assert report["evidence_integrity"]["complete"] is True


def _tempo_base64_id(hex_value: str) -> str:
    import base64

    return base64.b64encode(bytes.fromhex(hex_value)).decode("ascii")


def _tempo_trace_payload(
    *,
    status_code: str = "STATUS_CODE_ERROR",
    error_code: str = "database_unavailable",
    event_id: str = "evt_tempo_1",
    span_id: str = "0123456789abcdef",
) -> dict:
    trace_id = "0123456789abcdef0123456789abcdef"
    span = {
        "traceId": _tempo_base64_id(trace_id),
        "spanId": _tempo_base64_id(span_id),
        "name": "POST /webhook",
        "startTimeUnixNano": "1795860900123456789",
        "endTimeUnixNano": "1795860901123456789",
        "status": {
            "code": status_code,
            "message": "private status message must not be returned",
        },
        "attributes": [
            {"key": "hookstorm.event_id", "value": {"stringValue": event_id}},
            {"key": "hookstorm.provider", "value": {"stringValue": "stripe"}},
            {"key": "hookstorm.provider_delivery_id", "value": {"stringValue": event_id}},
            {"key": "hookstorm.event_type", "value": {"stringValue": "payment_intent.succeeded"}},
            {"key": "hookstorm.request_id", "value": {"stringValue": "req_tempo_1"}},
            {"key": "hookstorm.outcome", "value": {"stringValue": "rejected"}},
            {"key": "hookstorm.error_code", "value": {"stringValue": error_code}},
            {"key": "hookstorm.component", "value": {"stringValue": "webhook-handler"}},
        ],
        "events": [
            {
                "name": "exception",
                "attributes": [
                    {"key": "exception.message", "value": {"stringValue": "private payload exception"}},
                    {"key": "exception.stacktrace", "value": {"stringValue": "private stack frame"}},
                ],
            }
        ],
    }
    return {
        "trace": {
            "resourceSpans": [
                {
                    "resource": {
                        "attributes": [
                            {"key": "service.name", "value": {"stringValue": "payments-api"}}
                        ]
                    },
                    "scopeSpans": [
                        {
                            "scope": {"name": "com.example.webhooks", "version": "1.0"},
                            "spans": [span],
                        }
                    ],
                }
            ]
        }
    }


def test_tempo_source_reads_one_trace_by_hex_id_and_normalizes_base64_span_ids() -> None:
    trace_id = "0123456789abcdef0123456789abcdef"
    start = parse_rfc3339_timestamp_ns("2026-11-29T10:00:00Z", "start")
    end = parse_rfc3339_timestamp_ns("2026-11-29T10:30:00Z", "end")
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        assert request.method == "GET"
        assert request.url.path == f"/tempo/api/v2/traces/{trace_id}"
        assert request.headers["Accept"] == "application/json"
        assert request.headers["X-Scope-OrgID"] == "tenant-1"
        assert request.headers["Authorization"].startswith("Basic ")
        return httpx.Response(200, json=_tempo_trace_payload())

    client = httpx.Client(transport=httpx.MockTransport(handler))
    query = EvidenceQuery(
        event_id="evt_tempo_1",
        provider="stripe",
        provider_delivery_id="evt_tempo_1",
        request_id="req_tempo_1",
    )
    with TempoTraceEvidenceSource(
        base_url="https://tempo.example.test/tempo",
        username="tempo-user",
        api_token="tempo-private-token",
        tenant_id="tenant-1",
        client=client,
    ) as source:
        batch = source.search(trace_id, query)
    client.close()

    assert len(captured) == 1
    assert batch.source == "tempo_trace_by_id_api"
    assert batch.complete is True
    assert batch.metadata["trace_id"] == trace_id
    assert batch.metadata["span_count"] == 1
    assert batch.metadata["matching_record_count"] == 1
    record = batch.records[0]
    assert record["trace_id"] == trace_id
    assert record["span_id"] == "0123456789abcdef"
    assert record["event_name"] == "POST /webhook"
    assert record["component"] == "webhook-handler"
    assert record["severity"] == "error"
    assert record["severity_text"] == "STATUS_CODE_ERROR"
    assert record["error_code"] == "database_unavailable"
    serialized = json.dumps(batch.records)
    for secret in ("private status message", "private payload exception", "private stack frame", "tempo-private-token"):
        assert secret not in serialized


def test_tempo_trace_confirmation_requires_explicit_error_outcome_and_identity() -> None:
    from hookstorm.receiver_evidence import _build_evidence_report

    trace_id = "0123456789abcdef0123456789abcdef"
    query = EvidenceQuery(
        event_id="evt_tempo_1",
        provider="stripe",
        provider_delivery_id="evt_tempo_1",
    )
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=_tempo_trace_payload())
        )
    )
    with TempoTraceEvidenceSource(
        base_url="https://tempo.example.test",
        client=client,
    ) as source:
        batch = source.search(trace_id, query)
    client.close()

    report = _build_evidence_report(
        records=list(batch.records),
        event_id=query.event_id,
        provider=query.provider,
        provider_delivery_id=query.provider_delivery_id,
        request_id=query.request_id,
        source=batch.source,
        matching_record_count=batch.metadata["matching_record_count"],
        ignored_records=batch.ignored_records,
        truncated=batch.truncated,
        complete=batch.complete,
        metadata=batch.metadata,
    )
    assert report["status"] == "confirmed"
    assert report["root_cause"]["confirmed"] is True
    assert report["root_cause"]["code"] == "database_unavailable"

    non_error_payload = _tempo_trace_payload(status_code="STATUS_CODE_OK")
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=non_error_payload)
        )
    )
    with TempoTraceEvidenceSource(base_url="https://tempo.example.test", client=client) as source:
        non_error = source.search(trace_id, query)
    client.close()
    non_error_report = _build_evidence_report(
        records=list(non_error.records),
        event_id=query.event_id,
        provider=query.provider,
        provider_delivery_id=query.provider_delivery_id,
        request_id=query.request_id,
        source=non_error.source,
        matching_record_count=non_error.metadata["matching_record_count"],
        ignored_records=non_error.ignored_records,
        truncated=non_error.truncated,
        complete=non_error.complete,
        metadata=non_error.metadata,
    )
    assert non_error_report["status"] == "unconfirmed"
    assert non_error_report["root_cause"]["confirmed"] is False


def test_tempo_source_marks_partial_and_malformed_trace_responses_incomplete() -> None:
    trace_id = "0123456789abcdef0123456789abcdef"
    payload = _tempo_trace_payload()
    payload["status"] = "PARTIAL"
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    )
    with TempoTraceEvidenceSource(base_url="https://tempo.example.test", client=client) as source:
        partial = source.search(
            trace_id,
            EvidenceQuery(
                event_id="evt_tempo_1",
                provider="stripe",
                provider_delivery_id="evt_tempo_1",
            ),
        )
    client.close()
    assert partial.complete is False
    assert len(partial.records) == 1

    payload = _tempo_trace_payload()
    span = payload["trace"]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    span["spanId"] = "not-valid-base64"
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    )
    with TempoTraceEvidenceSource(base_url="https://tempo.example.test", client=client) as source:
        malformed = source.search(
            trace_id,
            EvidenceQuery(
                event_id="evt_tempo_1",
                provider="stripe",
                provider_delivery_id="evt_tempo_1",
            ),
        )
    client.close()
    assert malformed.complete is False
    assert malformed.ignored_records == 1
    assert malformed.records == ()


def test_tempo_source_rejects_unsafe_urls_and_invalid_trace_ids() -> None:
    from hookstorm.receiver_evidence import ReceiverEvidenceError

    with pytest.raises(ReceiverEvidenceError, match="HTTPS"):
        TempoTraceEvidenceSource(
            base_url="http://tempo.example.test",
        )
    with pytest.raises(ReceiverEvidenceError, match="credentials"):
        TempoTraceEvidenceSource(
            base_url="https://user:password@tempo.example.test",
        )
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=_tempo_trace_payload()))
    )
    with TempoTraceEvidenceSource(base_url="https://tempo.example.test", client=client) as source:
        with pytest.raises(ReceiverEvidenceError, match="trace_id"):
            source.search(
                "00000000000000000000000000000000",
                EvidenceQuery(event_id="evt_tempo_1", provider="stripe"),
            )
    client.close()


def test_tempo_source_does_not_follow_redirects_or_exceed_response_cap() -> None:
    from hookstorm.receiver_evidence import ReceiverEvidenceError

    trace_id = "0123456789abcdef0123456789abcdef"
    query = EvidenceQuery(event_id="evt_tempo_1", provider="stripe")
    redirect_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(302, headers={"Location": "https://other.example.test"})
        ),
        follow_redirects=True,
    )
    with TempoTraceEvidenceSource(base_url="https://tempo.example.test", client=redirect_client) as source:
        with pytest.raises(ReceiverEvidenceError, match="HTTP 302"):
            source.search(trace_id, query)
    redirect_client.close()

    huge_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                content=b" " * (2 * 1024 * 1024 + 1),
            )
        )
    )
    with TempoTraceEvidenceSource(base_url="https://tempo.example.test", client=huge_client) as source:
        with pytest.raises(ReceiverEvidenceError, match="2 MiB"):
            source.search(trace_id, query)
    huge_client.close()


def test_tempo_source_accepts_legacy_batches_and_returns_not_found_as_empty() -> None:
    trace_id = "0123456789abcdef0123456789abcdef"
    modern = _tempo_trace_payload()
    resource_span = modern["trace"]["resourceSpans"][0]
    scope_span = resource_span["scopeSpans"][0]
    legacy = {
        "batches": [
            {
                "resource": resource_span["resource"],
                "instrumentationLibrary": scope_span["scope"],
                "spans": scope_span["spans"],
            }
        ]
    }
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=legacy))
    )
    with TempoTraceEvidenceSource(base_url="https://tempo.example.test", client=client) as source:
        batch = source.search(
            trace_id,
            EvidenceQuery(
                event_id="evt_tempo_1",
                provider="stripe",
                provider_delivery_id="evt_tempo_1",
            ),
        )
    client.close()
    assert batch.complete is True
    assert len(batch.records) == 1
    assert batch.records[0]["component"] == "webhook-handler"

    not_found_client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(404))
    )
    with TempoTraceEvidenceSource(
        base_url="https://tempo.example.test",
        client=not_found_client,
    ) as source:
        missing = source.search(
            trace_id,
            EvidenceQuery(event_id="evt_tempo_1", provider="stripe"),
        )
    not_found_client.close()
    assert missing.complete is True
    assert missing.records == ()
    assert missing.metadata["trace_id"] == trace_id


def test_tempo_source_rejects_unknown_status_and_mismatched_trace_ids() -> None:
    from hookstorm.receiver_evidence import ReceiverEvidenceError

    trace_id = "0123456789abcdef0123456789abcdef"
    payload = _tempo_trace_payload()
    payload["trace"]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["status"]["code"] = "STATUS_CODE_FUTURE"
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    )
    with TempoTraceEvidenceSource(base_url="https://tempo.example.test", client=client) as source:
        malformed_status = source.search(
            trace_id,
            EvidenceQuery(event_id="evt_tempo_1", provider="stripe"),
        )
    client.close()
    assert malformed_status.complete is False
    assert malformed_status.records == ()

    payload = _tempo_trace_payload()
    wrong_id = "abcdef0123456789abcdef0123456789"
    payload["trace"]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["traceId"] = _tempo_base64_id(wrong_id)
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    )
    with TempoTraceEvidenceSource(base_url="https://tempo.example.test", client=client) as source:
        mismatched = source.search(
            trace_id,
            EvidenceQuery(event_id="evt_tempo_1", provider="stripe"),
        )
    client.close()
    assert mismatched.complete is False
    assert mismatched.records == ()
