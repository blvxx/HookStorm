"""Provider-neutral subscription domain models.

This package deliberately contains no payment-provider SDK, HTTP endpoint, or user identity
implementation. Provider adapters must verify signatures before constructing verified events.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class SubscriptionStatus(StrEnum):
    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    PAUSED = "paused"
    CANCELED = "canceled"
    EXPIRED = "expired"
    UNPAID = "unpaid"


class ApplyStatus(StrEnum):
    APPLIED = "applied"
    DUPLICATE = "duplicate"
    STALE = "stale"
    UNCHANGED = "unchanged"
    AMBIGUOUS = "ambiguous"


@dataclass(frozen=True, slots=True)
class Subscription:
    """A normalized subscription snapshot; account_id is an opaque internal ID, not an email."""

    account_id: str
    product_id: str
    provider: str
    provider_subscription_id: str
    plan_id: str
    status: SubscriptionStatus
    provider_updated_at: datetime
    current_period_starts_at: datetime | None = None
    current_period_ends_at: datetime | None = None
    cancel_at_period_end: bool = False
    grace_period_ends_at: datetime | None = None

    def __post_init__(self) -> None:
        for name in (
            "account_id",
            "product_id",
            "provider",
            "provider_subscription_id",
            "plan_id",
        ):
            _validate_identifier(name, getattr(self, name))

        _require_aware("provider_updated_at", self.provider_updated_at)
        _require_aware("current_period_starts_at", self.current_period_starts_at)
        _require_aware("current_period_ends_at", self.current_period_ends_at)
        _require_aware("grace_period_ends_at", self.grace_period_ends_at)

        if (
            self.current_period_starts_at is not None
            and self.current_period_ends_at is not None
            and self.current_period_ends_at <= self.current_period_starts_at
        ):
            raise ValueError("current_period_ends_at must be after current_period_starts_at")


@dataclass(frozen=True, slots=True)
class ProviderEvent:
    """A normalized event after the provider adapter has verified its signature.

    The raw webhook body is intentionally not accepted or persisted. payload_sha256 is an
    optional correlation fingerprint computed from exact raw bytes. A duplicate cannot be
    confirmed without a fingerprint; same-ID replays without one must remain ambiguous.
    """

    provider: str
    event_id: str
    event_type: str
    subscription: Subscription
    signature_verified: bool
    received_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    payload_sha256: str | None = None

    def __post_init__(self) -> None:
        if type(self.signature_verified) is not bool:
            raise TypeError("signature_verified must be a bool")

        for name in ("provider", "event_id", "event_type"):
            _validate_identifier(name, getattr(self, name))

        _require_aware("received_at", self.received_at)

        if self.payload_sha256 is not None and not _SHA256_RE.fullmatch(self.payload_sha256):
            raise ValueError("payload_sha256 must be a lowercase SHA-256 hex digest")

        if self.provider != self.subscription.provider:
            raise ValueError("event provider must match subscription provider")


@dataclass(frozen=True, slots=True)
class ApplyResult:
    status: ApplyStatus
    account_id: str
    product_id: str
    event_id: str
    detail: str


def _validate_identifier(name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    if len(value) > 255:
        raise ValueError(f"{name} must be at most 255 characters")
    if any(ord(character) < 32 for character in value):
        raise ValueError(f"{name} must not contain control characters")


def _require_aware(name: str, value: datetime | None) -> None:
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        raise ValueError(f"{name} must be timezone-aware")
