"""Common, bounded evidence-source adapters for webhook receiver logs."""

from __future__ import annotations

import ipaddress
import json
import os
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx

from hookstorm.receiver_evidence import (
    ReceiverEvidenceError,
    _parse_record,
    _required_text,
    _resolve_evidence_path,
    _safe_text,
)

_MAX_LOKI_RESPONSE_BYTES = 2 * 1024 * 1024
_MAX_EVIDENCE_LINE_BYTES = 16 * 1024
_MAX_QUERY_RANGE_NS = 24 * 60 * 60 * 1_000_000_000
_MAX_QUERY_LIMIT = 500
_SELECTOR_LABEL_RE = re.compile(
    r'([A-Za-z_][A-Za-z0-9_]*)\s*=\s*"([A-Za-z0-9_.:/-]{1,128})"'
)


@dataclass(frozen=True)
class EvidenceQuery:
    """Exact identity filters and an optional bounded time window shared by evidence sources."""

    event_id: str
    provider: str | None = None
    provider_delivery_id: str | None = None
    request_id: str | None = None
    start_ns: int | None = None
    end_ns: int | None = None
    limit: int = 100


@dataclass(frozen=True)
class EvidenceBatch:
    """Normalized evidence records plus the completeness state of their source query."""

    source: str
    records: tuple[dict[str, Any], ...]
    complete: bool
    ignored_records: int = 0
    truncated: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


class EvidenceSource(Protocol):
    """A read-only source capable of returning normalized HookStorm receiver evidence."""

    def search(self, query: EvidenceQuery) -> EvidenceBatch:
        """Return exact matches without exposing untrusted raw log content."""
        ...


def validate_evidence_query(query: EvidenceQuery, *, require_window: bool = False) -> EvidenceQuery:
    event_id = _required_text(query.event_id, "event_id")
    provider = query.provider
    if provider is not None:
        provider = _required_text(provider, "provider", 16).lower()
        if provider not in {"github", "stripe", "shopify", "generic"}:
            raise ReceiverEvidenceError("provider must be github, stripe, shopify, or generic")
    delivery_id = (
        _required_text(query.provider_delivery_id, "provider_delivery_id")
        if query.provider_delivery_id is not None
        else None
    )
    request_id = (
        _required_text(query.request_id, "request_id")
        if query.request_id is not None
        else None
    )
    if isinstance(query.limit, bool) or not isinstance(query.limit, int) or not 1 <= query.limit <= _MAX_QUERY_LIMIT:
        raise ReceiverEvidenceError(f"limit must be an integer between 1 and {_MAX_QUERY_LIMIT}")

    start_ns = query.start_ns
    end_ns = query.end_ns
    if (start_ns is None) != (end_ns is None):
        raise ReceiverEvidenceError("start_ns and end_ns must be supplied together")
    if require_window and start_ns is None:
        raise ReceiverEvidenceError("A bounded start_ns/end_ns query window is required")
    if start_ns is not None and end_ns is not None:
        for name, value in (("start_ns", start_ns), ("end_ns", end_ns)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ReceiverEvidenceError(f"{name} must be a non-negative nanosecond timestamp")
        if end_ns <= start_ns:
            raise ReceiverEvidenceError("end_ns must be later than start_ns")
        if end_ns - start_ns > _MAX_QUERY_RANGE_NS:
            raise ReceiverEvidenceError("Evidence query windows may not exceed 24 hours")
    return EvidenceQuery(
        event_id=event_id,
        provider=provider,
        provider_delivery_id=delivery_id,
        request_id=request_id,
        start_ns=start_ns,
        end_ns=end_ns,
        limit=query.limit,
    )


def parse_rfc3339_timestamp_ns(value: str, name: str) -> int:
    """Parse an offset-aware ISO-8601 timestamp into exact Unix nanoseconds."""
    if not isinstance(value, str) or not value or len(value) > 64:
        raise ReceiverEvidenceError(f"{name} must be an ISO-8601 timestamp with a timezone")
    timestamp_ns = _timestamp_ns(value)
    if timestamp_ns is None:
        raise ReceiverEvidenceError(
            f"{name} must be a valid ISO-8601 timestamp with an explicit timezone"
        )
    return timestamp_ns


def _timestamp_ns(value: str | None) -> int | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    utc = parsed.astimezone(UTC)
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    delta = utc - epoch
    seconds = delta.days * 86_400 + delta.seconds
    fractional = re.search(r"[.,](\d+)(?:Z|[+-]\d{2}:?\d{2})?$", value)
    fractional_ns = (
        int((fractional.group(1) + "000000000")[:9])
        if fractional is not None
        else delta.microseconds * 1_000
    )
    return seconds * 1_000_000_000 + fractional_ns


def _matches_record(record: dict[str, Any], query: EvidenceQuery) -> bool:
    if record["event_id"] != query.event_id:
        return False
    if query.provider is not None and record["provider"] != query.provider:
        return False
    if (
        query.provider_delivery_id is not None
        and record["provider_delivery_id"] != query.provider_delivery_id
    ):
        return False
    if query.request_id is not None and record["request_id"] != query.request_id:
        return False
    timestamp = _timestamp_ns(record["timestamp"])
    if query.start_ns is not None and (timestamp is None or timestamp < query.start_ns):
        return False
    if query.end_ns is not None and (timestamp is None or timestamp >= query.end_ns):
        return False
    return True


class JsonlEvidenceSource:
    """Read a bounded JSONL/NDJSON file inside a configured evidence root."""

    def __init__(self, evidence_path: str, *, root: str | Path) -> None:
        self._path = _resolve_evidence_path(evidence_path, root)

    def search(self, query: EvidenceQuery) -> EvidenceBatch:
        query = validate_evidence_query(query)
        try:
            raw = self._path.read_bytes()
        except OSError as exc:
            raise ReceiverEvidenceError("Receiver evidence file could not be read") from exc
        # The resolver checks this too; recheck immediately before reading to fail closed on races.
        if len(raw) > 4 * 1024 * 1024:
            raise ReceiverEvidenceError("Receiver evidence file exceeds the 4 MiB inspection limit")
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ReceiverEvidenceError("Receiver evidence file must be UTF-8 JSONL") from exc

        lines = content.splitlines()
        if len(lines) > 10_000:
            raise ReceiverEvidenceError("Receiver evidence file exceeds the 10,000-line inspection limit")
        records: list[dict[str, Any]] = []
        ignored_records = 0
        for line in lines:
            if not line.strip():
                continue
            if len(line.encode("utf-8")) > _MAX_EVIDENCE_LINE_BYTES:
                ignored_records += 1
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                ignored_records += 1
                continue
            record = _parse_record(value)
            if record is None:
                ignored_records += 1
                continue
            if _matches_record(record, query):
                records.append(record)

        records.sort(key=lambda item: item["timestamp"])
        truncated = len(records) > query.limit
        selected = records[-query.limit :]
        return EvidenceBatch(
            source="local_receiver_structured_logs",
            records=tuple(selected),
            complete=ignored_records == 0 and not truncated,
            ignored_records=ignored_records,
            truncated=truncated,
            metadata={
                "evidence_file": self._path.name,
                "matching_record_count": len(records),
            },
        )


def _validate_loki_url(value: str) -> tuple[str, str]:
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 2048
        or any(ord(char) < 32 for char in value)
    ):
        raise ReceiverEvidenceError("HOOKSTORM_LOKI_URL must be a valid HTTP(S) base URL")
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ReceiverEvidenceError("HOOKSTORM_LOKI_URL is invalid") from exc
    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ReceiverEvidenceError(
            "HOOKSTORM_LOKI_URL must not contain credentials, query parameters, or fragments"
        )
    if parsed.scheme.lower() != "https":
        loopback = hostname.lower() == "localhost"
        try:
            loopback = loopback or ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            pass
        if not loopback:
            raise ReceiverEvidenceError("Remote Loki endpoints must use HTTPS")
    if port is not None and not 1 <= port <= 65535:
        raise ReceiverEvidenceError("HOOKSTORM_LOKI_URL port is invalid")
    path = parsed.path.rstrip("/")
    if path.endswith("/loki/api/v1/query_range"):
        raise ReceiverEvidenceError("HOOKSTORM_LOKI_URL must be a base URL, not a query API URL")
    return value.rstrip("/"), hostname


def _validate_stream_selector(value: str) -> str:
    if not isinstance(value, str) or len(value) > 2048:
        raise ReceiverEvidenceError("HOOKSTORM_LOKI_SELECTOR must be a bounded LogQL stream selector")
    selector = value.strip()
    if not selector.startswith("{") or not selector.endswith("}"):
        raise ReceiverEvidenceError("HOOKSTORM_LOKI_SELECTOR must be a simple label selector")
    inner = selector[1:-1]
    matches = list(_SELECTOR_LABEL_RE.finditer(inner))
    if not matches:
        raise ReceiverEvidenceError("HOOKSTORM_LOKI_SELECTOR must include at least one equality matcher")
    rebuilt = ",".join(match.group(0).replace(" ", "") for match in matches)
    compact = re.sub(r"\s+", "", inner)
    if rebuilt != compact:
        raise ReceiverEvidenceError(
            "HOOKSTORM_LOKI_SELECTOR permits only simple label=value matchers; LogQL pipelines are not allowed"
        )
    keys = [match.group(1) for match in matches]
    if len(keys) != len(set(keys)):
        raise ReceiverEvidenceError("HOOKSTORM_LOKI_SELECTOR contains duplicate label names")
    return selector


class LokiEvidenceSource:
    """Query Loki's range API using a fixed operator-configured stream selector."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        selector: str | None = None,
        username: str | None = None,
        api_token: str | None = None,
        bearer_token: str | None = None,
        tenant_id: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        configured_url = base_url if base_url is not None else os.getenv("HOOKSTORM_LOKI_URL")
        configured_selector = (
            selector if selector is not None else os.getenv("HOOKSTORM_LOKI_SELECTOR")
        )
        if not configured_url:
            raise ReceiverEvidenceError("Loki is not configured; set HOOKSTORM_LOKI_URL")
        if not configured_selector:
            raise ReceiverEvidenceError(
                "Loki stream selector is not configured; set HOOKSTORM_LOKI_SELECTOR"
            )
        self._base_url, _ = _validate_loki_url(configured_url)
        self._selector = _validate_stream_selector(configured_selector)

        self._username = username if username is not None else os.getenv("HOOKSTORM_LOKI_USERNAME")
        self._api_token = api_token if api_token is not None else os.getenv("HOOKSTORM_LOKI_API_TOKEN")
        self._bearer_token = (
            bearer_token if bearer_token is not None else os.getenv("HOOKSTORM_LOKI_BEARER_TOKEN")
        )
        self._tenant_id = tenant_id if tenant_id is not None else os.getenv("HOOKSTORM_LOKI_TENANT")

        if (self._username is None) != (self._api_token is None):
            raise ReceiverEvidenceError(
                "Configure both HOOKSTORM_LOKI_USERNAME and HOOKSTORM_LOKI_API_TOKEN for Basic authentication"
            )
        if self._bearer_token is not None and (self._username is not None or self._api_token is not None):
            raise ReceiverEvidenceError("Configure Loki Basic authentication or bearer authentication, not both")
        for name, value in (
            ("HOOKSTORM_LOKI_USERNAME", self._username),
            ("HOOKSTORM_LOKI_API_TOKEN", self._api_token),
            ("HOOKSTORM_LOKI_BEARER_TOKEN", self._bearer_token),
        ):
            if value is not None and (
                not isinstance(value, str)
                or not value
                or len(value) > 8192
                or any(char.isspace() or ord(char) < 32 for char in value)
            ):
                raise ReceiverEvidenceError(f"{name} contains invalid characters")
        if self._tenant_id is not None and (
            not isinstance(self._tenant_id, str)
            or not re.fullmatch(r"[A-Za-z0-9._-]{1,150}", self._tenant_id)
        ):
            raise ReceiverEvidenceError("HOOKSTORM_LOKI_TENANT contains invalid characters")

        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(10.0, connect=4.0),
            follow_redirects=False,
            trust_env=False,
        )

    def __enter__(self) -> LokiEvidenceSource:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _query_text(self, query: EvidenceQuery) -> str:
        stages = [self._selector, "| json", f'| event_id={json.dumps(query.event_id)}']
        if query.provider is not None:
            stages.append(f'| provider={json.dumps(query.provider)}')
        if query.provider_delivery_id is not None:
            stages.append(
                f'| provider_delivery_id={json.dumps(query.provider_delivery_id)}'
            )
        if query.request_id is not None:
            stages.append(f'| request_id={json.dumps(query.request_id)}')
        return " ".join(stages)

    def search(self, query: EvidenceQuery) -> EvidenceBatch:
        query = validate_evidence_query(query, require_window=True)
        headers = {"Accept": "application/json", "User-Agent": "HookStorm-MCP"}
        if self._tenant_id is not None:
            headers["X-Scope-OrgID"] = self._tenant_id
        if self._bearer_token is not None:
            headers["Authorization"] = f"Bearer {self._bearer_token}"
        auth = (
            (self._username, self._api_token)
            if self._username is not None and self._api_token is not None
            else None
        )
        params = {
            "query": self._query_text(query),
            "start": str(query.start_ns),
            "end": str(query.end_ns),
            "limit": str(query.limit),
            "direction": "backward",
        }
        url = f"{self._base_url}/loki/api/v1/query_range"
        try:
            with self._client.stream(
                "GET",
                url,
                params=params,
                headers=headers,
                auth=auth,
                follow_redirects=False,
            ) as response:
                body = bytearray()
                for chunk in response.iter_bytes():
                    if len(body) + len(chunk) > _MAX_LOKI_RESPONSE_BYTES:
                        raise ReceiverEvidenceError(
                            "Loki response exceeds the 2 MiB inspection limit"
                        )
                    body.extend(chunk)
                status_code = response.status_code
        except ReceiverEvidenceError:
            raise
        except httpx.TimeoutException as exc:
            raise ReceiverEvidenceError("Loki query timed out") from exc
        except httpx.HTTPError as exc:
            raise ReceiverEvidenceError("Loki query failed before a response was received") from exc

        if not 200 <= status_code < 300:
            if status_code in {401, 403}:
                raise ReceiverEvidenceError(
                    f"Loki denied the query (HTTP {status_code}); check credentials and tenant configuration"
                )
            if status_code == 429:
                raise ReceiverEvidenceError("Loki rate-limited the query (HTTP 429); narrow the time window")
            raise ReceiverEvidenceError(f"Loki query API returned HTTP {status_code}")

        try:
            payload = json.loads(body)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ReceiverEvidenceError("Loki returned invalid JSON") from exc
        if (
            not isinstance(payload, dict)
            or payload.get("status") != "success"
            or not isinstance(payload.get("data"), dict)
            or payload["data"].get("resultType") != "streams"
            or not isinstance(payload["data"].get("result"), list)
        ):
            raise ReceiverEvidenceError("Loki returned an unsupported range-query response")

        records: list[dict[str, Any]] = []
        ignored_records = 0
        raw_count = 0
        for stream in payload["data"]["result"]:
            if not isinstance(stream, dict) or not isinstance(stream.get("values"), list):
                ignored_records += 1
                continue
            for pair in stream["values"]:
                raw_count += 1
                if (
                    not isinstance(pair, list)
                    or len(pair) < 2
                    or not isinstance(pair[0], str)
                    or len(pair[0]) > 20
                    or not pair[0].isdigit()
                    or not isinstance(pair[1], str)
                ):
                    ignored_records += 1
                    continue
                source_timestamp = int(pair[0])
                if not query.start_ns <= source_timestamp < query.end_ns:
                    ignored_records += 1
                    continue
                line = pair[1]
                if len(line.encode("utf-8")) > _MAX_EVIDENCE_LINE_BYTES:
                    ignored_records += 1
                    continue
                try:
                    value = json.loads(line)
                except json.JSONDecodeError:
                    ignored_records += 1
                    continue
                record = _parse_record(value)
                if record is None or not _matches_record(record, query):
                    ignored_records += 1
                    continue
                records.append(record)

        records.sort(key=lambda item: item["timestamp"])
        truncated = raw_count >= query.limit
        response_warnings = payload.get("warnings", [])
        data_warnings = payload["data"].get("warnings", [])
        has_warnings = bool(response_warnings or data_warnings)
        selected = records[-query.limit :]
        return EvidenceBatch(
            source="loki_http_api",
            records=tuple(selected),
            complete=ignored_records == 0 and not truncated and not has_warnings,
            ignored_records=ignored_records,
            truncated=truncated,
            metadata={
                "result_count": raw_count,
                "matching_record_count": len(records),
                "start_ns": query.start_ns,
                "end_ns": query.end_ns,
                "limit": query.limit,
                "has_warnings": has_warnings,
            },
        )


_MAX_OTLP_LOG_RECORDS = 10_000
_OTEL_TIMESTAMP_RE = re.compile(r"^[0-9]{1,20}$")
_OTEL_TRACE_ID_RE = re.compile(r"^[0-9A-Fa-f]{32}$")
_OTEL_SPAN_ID_RE = re.compile(r"^[0-9A-Fa-f]{16}$")

_OTEL_EVIDENCE_ATTRIBUTES = {
    "hookstorm.event_id",
    "hookstorm.provider",
    "hookstorm.provider_delivery_id",
    "hookstorm.event_type",
    "hookstorm.outcome",
    "hookstorm.error_code",
    "hookstorm.request_id",
    "http.request.id",
    "event.name",
    "hookstorm.component",
    "service.name",
}


def _mapping_value(value: dict[str, Any], camel_name: str, snake_name: str) -> Any:
    """Read OTLP protobuf JSON's canonical lowerCamelCase field or snake_case exports."""
    if camel_name in value:
        return value[camel_name]
    return value.get(snake_name)


def _otlp_string_attributes(
    value: Any,
    *,
    allowed: set[str] = _OTEL_EVIDENCE_ATTRIBUTES,
) -> tuple[dict[str, str], bool]:
    """Extract only explicitly named string attributes; never inspect Body or arbitrary values."""
    if value is None:
        return {}, False
    if not isinstance(value, list):
        return {}, True
    result: dict[str, str] = {}
    malformed = False
    for item in value:
        if not isinstance(item, dict):
            malformed = True
            continue
        key = item.get("key")
        if not isinstance(key, str):
            malformed = True
            continue
        if key not in allowed:
            continue
        any_value = item.get("value")
        if not isinstance(any_value, dict) or not isinstance(any_value.get("stringValue"), str):
            malformed = True
            if key == "hookstorm.event_id":
                result[key] = ""
            continue
        candidate = _safe_text(any_value["stringValue"], 512)
        if candidate is None:
            malformed = True
            if key == "hookstorm.event_id":
                result[key] = ""
            continue
        if key in result and result[key] != candidate:
            malformed = True
            continue
        result[key] = candidate
    return result, malformed


def _otlp_timestamp(value: Any) -> str | None:
    """Convert an OTLP uint64 nanosecond timestamp to an RFC3339 UTC string."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        digits = str(value)
    elif isinstance(value, str):
        digits = value
    else:
        return None
    if not _OTEL_TIMESTAMP_RE.fullmatch(digits):
        return None
    timestamp_ns = int(digits)
    # OTLP time fields are uint64 nanoseconds since Unix epoch.
    if timestamp_ns <= 0 or timestamp_ns > 18_446_744_073_709_551_615:
        return None
    seconds, nanoseconds = divmod(timestamp_ns, 1_000_000_000)
    try:
        moment = datetime.fromtimestamp(seconds, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None
    return moment.strftime("%Y-%m-%dT%H:%M:%S") + f".{nanoseconds:09d}Z"


def _otlp_severity(log_record: dict[str, Any]) -> tuple[str, str | None, int | None] | None:
    """Map OpenTelemetry severity ranges into HookStorm's bounded severity vocabulary."""
    number = _mapping_value(log_record, "severityNumber", "severity_number")
    text = _mapping_value(log_record, "severityText", "severity_text")
    if number is not None and (
        isinstance(number, bool)
        or not isinstance(number, int)
        or not 0 <= number <= 24
    ):
        return None
    if text is not None and not isinstance(text, str):
        return None
    normalized_text = text.strip().upper() if isinstance(text, str) else None
    if normalized_text == "":
        normalized_text = None
    if normalized_text is not None and not re.fullmatch(
        r"[A-Z][A-Z0-9_-]{0,31}",
        normalized_text,
    ):
        return None
    text_map = {
        "TRACE": "debug",
        "DEBUG": "debug",
        "INFO": "info",
        "WARN": "warning",
        "WARNING": "warning",
        "ERROR": "error",
        "FATAL": "critical",
        "CRITICAL": "critical",
    }
    number_map = None
    if number is not None and number > 0:
        if number <= 8:
            number_map = "debug"
        elif number <= 12:
            number_map = "info"
        elif number <= 16:
            number_map = "warning"
        elif number <= 20:
            number_map = "error"
        else:
            number_map = "critical"
    if (
        number_map is not None
        and normalized_text in text_map
        and number_map != text_map[normalized_text]
    ):
        return None
    severity = number_map or text_map.get(normalized_text or "")
    if severity is None:
        return None
    return severity, normalized_text, number


def _normalize_otlp_log_record(
    log_record: Any,
    *,
    resource_attributes: dict[str, str],
    scope_name: str | None,
) -> tuple[dict[str, Any] | None, bool]:
    """Normalize one OTLP LogRecord using explicit attributes, never free-form body text."""
    if not isinstance(log_record, dict):
        return None, True
    attributes, malformed_attributes = _otlp_string_attributes(
        _mapping_value(log_record, "attributes", "attributes")
    )
    event_id = attributes.get("hookstorm.event_id")
    # Ordinary application logs without a HookStorm event identity are outside this source.
    # A malformed attribute collection is incomplete even when its event identity is unreadable.
    if event_id is None:
        return None, malformed_attributes
    if malformed_attributes:
        return None, True

    time_value = _mapping_value(log_record, "timeUnixNano", "time_unix_nano")
    if time_value in (None, "", "0", 0):
        time_value = _mapping_value(
            log_record,
            "observedTimeUnixNano",
            "observed_time_unix_nano",
        )
    timestamp = _otlp_timestamp(time_value)
    severity_result = _otlp_severity(log_record)
    outcome = attributes.get("hookstorm.outcome")
    if timestamp is None or severity_result is None or outcome is None:
        return None, True

    provider = attributes.get("hookstorm.provider")
    provider_delivery_id = attributes.get("hookstorm.provider_delivery_id")
    request_id = (
        attributes.get("hookstorm.request_id")
        or attributes.get("http.request.id")
    )
    event_type = attributes.get("hookstorm.event_type")
    event_name = (
        attributes.get("event.name")
        or _mapping_value(log_record, "eventName", "event_name")
    )
    if event_name is not None and not isinstance(event_name, str):
        return None, True
    component = (
        attributes.get("hookstorm.component")
        or resource_attributes.get("service.name")
        or scope_name
    )
    trace_id = _mapping_value(log_record, "traceId", "trace_id")
    span_id = _mapping_value(log_record, "spanId", "span_id")
    if trace_id is not None:
        if (
            not isinstance(trace_id, str)
            or not _OTEL_TRACE_ID_RE.fullmatch(trace_id)
            or set(trace_id) == {"0"}
        ):
            return None, True
        trace_id = trace_id.lower()
    if span_id is not None:
        if (
            not isinstance(span_id, str)
            or not _OTEL_SPAN_ID_RE.fullmatch(span_id)
            or set(span_id) == {"0"}
        ):
            return None, True
        span_id = span_id.lower()
    severity, severity_text, severity_number = severity_result
    normalized = {
        "schema_version": 1,
        "timestamp": timestamp,
        "provider": provider,
        "provider_delivery_id": provider_delivery_id,
        "event_id": event_id,
        "event_type": event_type,
        "event_name": event_name,
        "request_id": request_id,
        "trace_id": trace_id,
        "span_id": span_id,
        "component": component,
        "severity": severity,
        "severity_text": severity_text,
        "severity_number": severity_number,
        "outcome": outcome,
        "error_code": attributes.get("hookstorm.error_code"),
    }
    parsed = _parse_record(normalized)
    return parsed, parsed is None


def _iter_otlp_log_records(
    document: Any,
    *,
    max_records: int = _MAX_OTLP_LOG_RECORDS,
) -> tuple[list[tuple[dict[str, Any], dict[str, str], str | None]], int, bool]:
    """Flatten one OTLP ExportLogsServiceRequest while retaining resource/scope context."""
    if not isinstance(document, dict):
        return [], 1, False
    resource_logs = _mapping_value(document, "resourceLogs", "resource_logs")
    if not isinstance(resource_logs, list):
        return [], 1, False
    flattened: list[tuple[dict[str, Any], dict[str, str], str | None]] = []
    malformed = 0
    for resource_log in resource_logs:
        if not isinstance(resource_log, dict):
            malformed += 1
            continue
        resource = resource_log.get("resource")
        resource_attributes, resource_malformed = _otlp_string_attributes(
            _mapping_value(resource, "attributes", "attributes")
            if isinstance(resource, dict)
            else []
        )
        if resource_malformed:
            malformed += 1
        scope_logs = _mapping_value(resource_log, "scopeLogs", "scope_logs")
        if not isinstance(scope_logs, list):
            malformed += 1
            continue
        for scope_log in scope_logs:
            if not isinstance(scope_log, dict):
                malformed += 1
                continue
            scope = scope_log.get("scope", scope_log.get("instrumentationLibrary"))
            scope_name = (
                _safe_text(scope.get("name"), 100)
                if isinstance(scope, dict)
                else None
            )
            log_records = _mapping_value(scope_log, "logRecords", "log_records")
            if not isinstance(log_records, list):
                malformed += 1
                continue
            for record in log_records:
                if len(flattened) >= max_records:
                    return flattened, malformed, True
                if not isinstance(record, dict):
                    malformed += 1
                    flattened.append(({}, resource_attributes, scope_name))
                    continue
                flattened.append((record, resource_attributes, scope_name))
    return flattened, malformed, False


def _resolve_otlp_export_path(value: str, root: str | Path) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ReceiverEvidenceError("evidence_path must be a non-empty path")
    root_path = Path(root).expanduser().resolve()
    if not root_path.exists() or not root_path.is_dir():
        raise ReceiverEvidenceError("Receiver evidence root is not an existing directory")
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = root_path / candidate
    try:
        resolved = candidate.resolve(strict=True)
    except (FileNotFoundError, OSError) as exc:
        raise ReceiverEvidenceError("OTLP export file could not be resolved") from exc
    if not resolved.is_relative_to(root_path):
        raise ReceiverEvidenceError("OTLP export path must stay inside HOOKSTORM_MCP_EVIDENCE_ROOT")
    if not resolved.is_file() or resolved.suffix.lower() not in {".json", ".jsonl", ".ndjson"}:
        raise ReceiverEvidenceError("OTLP export path must reference a JSON, JSONL, or NDJSON file")
    try:
        size = resolved.stat().st_size
    except OSError as exc:
        raise ReceiverEvidenceError("OTLP export file could not be inspected") from exc
    if size > 4 * 1024 * 1024:
        raise ReceiverEvidenceError("OTLP export file exceeds the 4 MiB inspection limit")
    return resolved


class OtlpJsonEvidenceSource:
    """Read OTLP JSON export files and normalize explicitly attributed webhook log records."""

    def __init__(self, evidence_path: str, *, root: str | Path) -> None:
        self._path = _resolve_otlp_export_path(evidence_path, root)

    def search(self, query: EvidenceQuery) -> EvidenceBatch:
        query = validate_evidence_query(query)
        try:
            raw = self._path.read_bytes()
        except OSError as exc:
            raise ReceiverEvidenceError("OTLP export file could not be read") from exc
        if len(raw) > 4 * 1024 * 1024:
            raise ReceiverEvidenceError("OTLP export file exceeds the 4 MiB inspection limit")
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ReceiverEvidenceError("OTLP export file must be UTF-8 JSON") from exc
        documents: list[Any] = []
        malformed = 0
        if self._path.suffix.lower() == ".json":
            try:
                documents.append(json.loads(content))
            except (json.JSONDecodeError, RecursionError) as exc:
                raise ReceiverEvidenceError("OTLP export file does not contain valid bounded JSON") from exc
        else:
            lines = content.splitlines()
            if len(lines) > _MAX_OTLP_LOG_RECORDS:
                raise ReceiverEvidenceError("OTLP JSONL export exceeds the 10,000-line inspection limit")
            for line in lines:
                if not line.strip():
                    continue
                if len(line.encode("utf-8")) > 4 * 1024 * 1024:
                    malformed += 1
                    continue
                try:
                    documents.append(json.loads(line))
                except (json.JSONDecodeError, RecursionError):
                    malformed += 1

        records: list[dict[str, Any]] = []
        candidate_count = 0
        scanned_records = 0
        source_truncated = False
        for document in documents:
            remaining = _MAX_OTLP_LOG_RECORDS - scanned_records
            if remaining <= 0:
                source_truncated = True
                break
            flattened, flatten_errors, document_truncated = _iter_otlp_log_records(
                document,
                max_records=remaining,
            )
            malformed += flatten_errors
            scanned_records += len(flattened)
            source_truncated = source_truncated or document_truncated
            for log_record, resource_attributes, scope_name in flattened:
                normalized, invalid = _normalize_otlp_log_record(
                    log_record,
                    resource_attributes=resource_attributes,
                    scope_name=scope_name,
                )
                if invalid:
                    malformed += 1
                    continue
                if normalized is None:
                    continue
                if normalized["event_id"] != query.event_id:
                    continue
                candidate_count += 1
                if not _matches_record(normalized, query):
                    continue
                records.append(normalized)

        records.sort(key=lambda item: item["timestamp"])
        truncated = source_truncated or len(records) > query.limit
        selected = records[-query.limit :]
        return EvidenceBatch(
            source="opentelemetry_otlp_json_export",
            records=tuple(selected),
            complete=malformed == 0 and not truncated,
            ignored_records=malformed,
            truncated=truncated,
            metadata={
                "evidence_file": self._path.name,
                "matching_record_count": len(records),
                "candidate_record_count": candidate_count,
            },
        )
