"""Deterministic, bounded retry-delay calculation for webhook attempts."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from collections.abc import Mapping
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

ERROR_CATEGORIES = frozenset({
    "timeout", "connect_timeout", "read_timeout", "write_timeout", "pool_timeout",
    "connect_error", "read_error", "write_error", "protocol_error", "proxy_error",
    "transport_error", "http_status", "response_read", "response_validation",
    "retry_after_limit",
})
RETRY_DELAY_SOURCES = frozenset({"exponential_backoff", "full_jitter", "retry_after"})


@dataclass(frozen=True)
class RetryDelay:
    """A safe retry decision; raw response headers are never retained."""

    delay_ms: int | None
    source: str
    retry_after_ms: int | None = None
    exceeds_limit: bool = False


def parse_retry_after(value: str | None, *, now: datetime | None = None) -> int | None:
    """Parse RFC Retry-After delta-seconds or HTTP-date into integer milliseconds."""
    if not isinstance(value, str):
        return None
    header = value.strip()
    if not header or len(header) > 128 or not header.isascii():
        return None
    if re.fullmatch(r"[0-9]+", header):
        return int(header) * 1000
    try:
        retry_at = parsedate_to_datetime(header)
    except (TypeError, ValueError, OverflowError):
        return None
    if retry_at.tzinfo is None or retry_at.utcoffset() is None:
        return None
    current = now or datetime.now(UTC)
    if current.tzinfo is None or current.utcoffset() is None:
        return None
    delta_ms = (retry_at.astimezone(UTC) - current.astimezone(UTC)).total_seconds() * 1000
    return max(0, math.ceil(delta_ms))


def _full_jitter_ms(
    upper_bound_ms: int, *, seed: int, event_id: str, duplicate_index: int, attempt: int
) -> int:
    """Derive stable jitter from event identity, not task scheduling order."""
    material = f"{seed}\0{event_id}\0{duplicate_index}\0{attempt}".encode()
    value = int.from_bytes(hashlib.sha256(material).digest()[:8], "big")
    return (value * (upper_bound_ms + 1)) // (1 << 64)


def calculate_retry_delay(
    retry: Mapping[str, Any],
    *,
    attempt: int,
    event_id: str,
    duplicate_index: int = 0,
    retry_after_header: str | None = None,
) -> RetryDelay:
    """Calculate a bounded delay before the next attempt.

    Attempt is 1-based. If Retry-After exceeds the configured maximum, fail closed:
    the caller must skip the retry rather than retry earlier than the requested delay.
    """
    backoff_ms = int(retry.get("backoff_ms", 0))
    max_backoff_ms = int(retry.get("max_backoff_ms", 60_000))
    exponent = min(max(attempt - 1, 0), 30)
    exponential_ms = min(backoff_ms * (2**exponent), max_backoff_ms)

    if retry.get("jitter", "none") == "full" and exponential_ms:
        client_delay_ms = _full_jitter_ms(
            exponential_ms,
            seed=int(retry.get("jitter_seed", 0)),
            event_id=event_id,
            duplicate_index=duplicate_index,
            attempt=attempt,
        )
        source = "full_jitter"
    else:
        client_delay_ms = exponential_ms
        source = "exponential_backoff"

    retry_after_ms = None
    if retry.get("respect_retry_after", False):
        retry_after_ms = parse_retry_after(retry_after_header)
        maximum = int(retry.get("max_retry_after_ms", 60_000))
        if retry_after_ms is not None and retry_after_ms > maximum:
            return RetryDelay(None, "retry_after_limit", retry_after_ms, True)
        if retry_after_ms is not None and retry_after_ms > client_delay_ms:
            return RetryDelay(retry_after_ms, "retry_after", retry_after_ms)

    return RetryDelay(client_delay_ms, source, retry_after_ms)


def classify_request_error(error: BaseException) -> str:
    """Map HTTPX transport errors to stable, non-sensitive categories."""
    if isinstance(error, httpx.ConnectTimeout):
        return "connect_timeout"
    if isinstance(error, httpx.ReadTimeout):
        return "read_timeout"
    if isinstance(error, httpx.WriteTimeout):
        return "write_timeout"
    if isinstance(error, httpx.PoolTimeout):
        return "pool_timeout"
    if isinstance(error, TimeoutError):
        return "timeout"
    if isinstance(error, httpx.ConnectError):
        return "connect_error"
    if isinstance(error, httpx.ReadError):
        return "read_error"
    if isinstance(error, httpx.WriteError):
        return "write_error"
    if isinstance(error, httpx.RemoteProtocolError):
        return "protocol_error"
    if isinstance(error, httpx.ProxyError):
        return "proxy_error"
    return "transport_error"
