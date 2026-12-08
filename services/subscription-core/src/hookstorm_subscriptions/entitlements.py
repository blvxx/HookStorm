"""Fail-closed feature entitlement evaluation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from .catalog import PLANS
from .models import Subscription, SubscriptionStatus


def enabled_features(
    subscription: Subscription | None,
    *,
    now: datetime | None = None,
) -> frozenset[str]:
    """Return paid features currently granted by a known and valid subscription.

    Community features are not represented here and must remain available independently of this
    function. Missing, unknown, incomplete, paused, unpaid, or expired subscriptions grant no
    paid features.
    """
    if subscription is None:
        return frozenset()

    current_time = now or datetime.now(UTC)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("now must be timezone-aware")

    plan = PLANS.get(subscription.plan_id)
    if plan is None:
        return frozenset()

    period_start = subscription.current_period_starts_at
    if period_start is not None and current_time < period_start:
        return frozenset()

    period_end = subscription.current_period_ends_at
    if period_end is None:
        return frozenset()

    if subscription.status in {SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING}:
        valid = current_time < period_end
    elif subscription.status is SubscriptionStatus.PAST_DUE:
        grace_end = subscription.grace_period_ends_at
        valid = grace_end is not None and current_time < grace_end
    elif subscription.status is SubscriptionStatus.CANCELED:
        valid = current_time < period_end
    else:
        valid = False

    return plan.features if valid else frozenset()


def has_feature(
    subscription: Subscription | None,
    feature: str,
    *,
    now: datetime | None = None,
) -> bool:
    """Check one server-side entitlement; unknown feature keys are denied."""
    return feature in enabled_features(subscription, now=now)


@dataclass(frozen=True, slots=True)
class SubscriptionFeatureChecker:
    """Bind one subscription snapshot to the workspace FeatureChecker protocol.

    The class is intentionally structural: subscription-core does not import the Team package.
    A workspace application can pass this checker to EntitledWorkspaceStore without making
    either package depend on the other's implementation.
    """

    subscription: Subscription | None

    def has_feature(self, feature: str, *, now: datetime | None = None) -> bool:
        return has_feature(self.subscription, feature, now=now)
