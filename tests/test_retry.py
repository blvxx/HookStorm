from __future__ import annotations

from datetime import UTC, datetime
from email.utils import format_datetime

import httpx

from hookstorm.retry import calculate_retry_delay, classify_request_error, parse_retry_after


def test_parse_retry_after_delta_seconds() -> None:
    assert parse_retry_after("12") == 12_000
    assert parse_retry_after("99999999999") == 99_999_999_999_000


def test_parse_retry_after_http_date() -> None:
    now = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)
    value = format_datetime(datetime(2026, 12, 6, 12, 0, 5, tzinfo=UTC), usegmt=True)
    assert parse_retry_after(value, now=now) == 5_000


def test_parse_retry_after_past_http_date_returns_zero() -> None:
    now = datetime(2026, 12, 6, 12, 0, 5, tzinfo=UTC)
    value = format_datetime(datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC), usegmt=True)
    assert parse_retry_after(value, now=now) == 0


def test_parse_retry_after_rejects_malformed_or_unsafe_values() -> None:
    assert parse_retry_after(None) is None
    assert parse_retry_after("") is None
    assert parse_retry_after("not-a-date") is None
    assert parse_retry_after("1\nX-Injected: yes") is None
    assert parse_retry_after("9" * 129) is None


def test_exponential_backoff_keeps_configured_cap() -> None:
    result = calculate_retry_delay(
        {"backoff_ms": 2_000, "max_backoff_ms": 5_000},
        attempt=3,
        event_id="evt_1",
    )
    assert result.delay_ms == 5_000
    assert result.source == "exponential_backoff"


def test_full_jitter_is_bounded_and_reproducible() -> None:
    retry = {
        "backoff_ms": 1_000,
        "max_backoff_ms": 10_000,
        "jitter": "full",
        "jitter_seed": 42,
    }
    first = calculate_retry_delay(retry, attempt=3, event_id="evt_1")
    second = calculate_retry_delay(retry, attempt=3, event_id="evt_1")
    other_event = calculate_retry_delay(retry, attempt=3, event_id="evt_2")
    assert first == second
    assert 0 <= first.delay_ms <= 4_000
    assert first.source == "full_jitter"
    assert first.delay_ms != other_event.delay_ms


def test_retry_after_overrides_shorter_client_backoff() -> None:
    result = calculate_retry_delay(
        {"backoff_ms": 100, "respect_retry_after": True, "max_retry_after_ms": 5_000},
        attempt=1,
        event_id="evt_1",
        retry_after_header="2",
    )
    assert result.delay_ms == 2_000
    assert result.retry_after_ms == 2_000
    assert result.source == "retry_after"
    assert result.exceeds_limit is False


def test_retry_after_above_limit_fails_closed() -> None:
    result = calculate_retry_delay(
        {"backoff_ms": 100, "respect_retry_after": True, "max_retry_after_ms": 1_000},
        attempt=1,
        event_id="evt_1",
        retry_after_header="2",
    )
    assert result.delay_ms is None
    assert result.exceeds_limit is True
    assert result.source == "retry_after_limit"


def test_retry_after_does_not_override_longer_client_backoff() -> None:
    result = calculate_retry_delay(
        {"backoff_ms": 3_000, "respect_retry_after": True, "max_retry_after_ms": 5_000},
        attempt=1,
        event_id="evt_1",
        retry_after_header="1",
    )
    assert result.delay_ms == 3_000
    assert result.source == "exponential_backoff"


def test_transport_errors_have_stable_categories() -> None:
    assert classify_request_error(httpx.ConnectTimeout("timeout")) == "connect_timeout"
    assert classify_request_error(httpx.ConnectError("failed")) == "connect_error"
    assert classify_request_error(httpx.RemoteProtocolError("bad response")) == "protocol_error"
