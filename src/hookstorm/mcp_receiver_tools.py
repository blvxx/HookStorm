"""Read-only receiver evidence inspection tools for the local MCP server."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from hookstorm.evidence_sources import (
    DatadogEvidenceSource,
    EvidenceQuery,
    LokiEvidenceSource,
    OtlpJsonEvidenceSource,
    parse_rfc3339_timestamp_ns,
    validate_evidence_query,
)
from hookstorm.receiver_evidence import _build_evidence_report, inspect_receiver_evidence


def register_receiver_tools(
    *,
    server: Any,
    evidence_root: Path,
    history_db: str | Path | None,
    loki_http_client: Any | None,
    datadog_http_client: Any | None,
    get_run_fn: Callable[..., dict[str, Any]],
    load_scenario_fn: Callable[..., tuple[Any, dict[str, Any]]],
    correlate_local_fn: Callable[..., dict[str, Any]],
) -> None:
    """Register read-only JSONL, OTLP, Loki, and Datadog receiver evidence tools."""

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
            root=evidence_root,
            event_id=event_id,
            provider=provider,
            provider_delivery_id=provider_delivery_id,
            request_id=request_id,
        )
        if run_id is not None and scenario_path is not None:
            run = get_run_fn(run_id, history_db)
            _, scenario = load_scenario_fn(scenario_path)
            result["local_correlation"] = correlate_local_fn(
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
            run = get_run_fn(run_id, history_db)
            _, scenario = load_scenario_fn(scenario_path)
            result["local_correlation"] = correlate_local_fn(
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
            root=evidence_root,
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
            run = get_run_fn(run_id, history_db)
            _, scenario = load_scenario_fn(scenario_path)
            result["local_correlation"] = correlate_local_fn(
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
            run = get_run_fn(run_id, history_db)
            _, scenario = load_scenario_fn(scenario_path)
            result["local_correlation"] = correlate_local_fn(
                query.event_id,
                run,
                scenario,
            )
        result["limitations"].append(
            "A Loki range query that reaches its configured result limit is treated as incomplete; "
            "narrow the time window or increase the limit before relying on root-cause confirmation."
        )
        return result
