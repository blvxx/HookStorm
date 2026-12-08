from __future__ import annotations

import sqlite3
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from hookstorm_subscriptions import (
    ApplyStatus,
    ProviderEvent,
    SQLiteSubscriptionStore,
    Subscription,
    SubscriptionFeatureChecker,
    SubscriptionStatus,
    enabled_features,
    has_feature,
)

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


def subscription(
    *,
    status: SubscriptionStatus = SubscriptionStatus.ACTIVE,
    updated_at: datetime = NOW,
    period_end: datetime = NOW + timedelta(days=30),
    period_start: datetime | None = NOW - timedelta(days=1),
    plan_id: str = "team",
    grace_end: datetime | None = None,
    provider: str = "test-provider",
) -> Subscription:
    return Subscription(
        account_id="acct_01",
        product_id="hookstorm-control-plane",
        provider=provider,
        provider_subscription_id="sub_01",
        plan_id=plan_id,
        status=status,
        provider_updated_at=updated_at,
        current_period_starts_at=period_start,
        current_period_ends_at=period_end,
        grace_period_ends_at=grace_end,
    )


def event(
    event_id: str,
    snapshot: Subscription,
    *,
    signature_verified: bool = True,
    event_type: str = "subscription.updated",
) -> ProviderEvent:
    return ProviderEvent(
        provider=snapshot.provider,
        event_id=event_id,
        event_type=event_type,
        subscription=snapshot,
        signature_verified=signature_verified,
        received_at=NOW,
        payload_sha256="a" * 64,
    )


class EntitlementTests(unittest.TestCase):
    def test_active_plan_grants_only_declared_features(self) -> None:
        current = subscription()
        features = enabled_features(current, now=NOW)
        self.assertIn("team_workspaces", features)
        self.assertIn("shared_run_history", features)
        self.assertNotIn("sso", features)
        self.assertFalse(has_feature(current, "feature-that-does-not-exist", now=NOW))

    def test_subscription_feature_checker_exposes_the_shared_feature_contract(self) -> None:
        current = subscription(plan_id="team")
        checker = SubscriptionFeatureChecker(current)

        self.assertTrue(checker.has_feature("team_workspaces", now=NOW))
        self.assertTrue(checker.has_feature("shared_run_history", now=NOW))
        self.assertFalse(checker.has_feature("sso", now=NOW))
        self.assertFalse(
            SubscriptionFeatureChecker(None).has_feature("team_workspaces", now=NOW)
        )

    def test_future_period_start_does_not_grant_active_or_trialing_features(self) -> None:
        for status in (SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING):
            with self.subTest(status=status):
                future = subscription(
                    status=status,
                    period_start=NOW + timedelta(seconds=1),
                )
                self.assertEqual(enabled_features(future, now=NOW), frozenset())

    def test_period_start_boundary_grants_features_at_exact_start(self) -> None:
        current = subscription(
            status=SubscriptionStatus.TRIALING,
            period_start=NOW,
        )
        self.assertIn("team_workspaces", enabled_features(current, now=NOW))

    def test_expired_active_subscription_fails_closed(self) -> None:
        current = subscription(period_end=NOW - timedelta(seconds=1))
        self.assertEqual(enabled_features(current, now=NOW), frozenset())

    def test_past_due_obeys_configured_grace_end(self) -> None:
        allowed = subscription(
            status=SubscriptionStatus.PAST_DUE,
            grace_end=NOW + timedelta(days=2),
        )
        denied = subscription(
            status=SubscriptionStatus.PAST_DUE,
            grace_end=NOW - timedelta(seconds=1),
        )
        self.assertTrue(has_feature(allowed, "team_workspaces", now=NOW))
        self.assertFalse(has_feature(denied, "team_workspaces", now=NOW))

    def test_canceled_subscription_remains_valid_only_until_period_end(self) -> None:
        current = subscription(
            status=SubscriptionStatus.CANCELED,
            period_end=NOW + timedelta(hours=1),
        )
        expired = subscription(
            status=SubscriptionStatus.CANCELED,
            period_end=NOW - timedelta(seconds=1),
        )
        self.assertTrue(has_feature(current, "team_workspaces", now=NOW))
        self.assertFalse(has_feature(expired, "team_workspaces", now=NOW))

    def test_paused_unpaid_expired_and_unknown_plans_grant_nothing(self) -> None:
        for status in (
            SubscriptionStatus.PAUSED,
            SubscriptionStatus.UNPAID,
            SubscriptionStatus.EXPIRED,
        ):
            self.assertEqual(
                enabled_features(subscription(status=status), now=NOW),
                frozenset(),
            )
        self.assertEqual(
            enabled_features(subscription(plan_id="unknown-plan"), now=NOW),
            frozenset(),
        )

    def test_missing_period_start_fails_closed_for_billable_lifecycle_states(self) -> None:
        for status in (
            SubscriptionStatus.ACTIVE,
            SubscriptionStatus.TRIALING,
            SubscriptionStatus.PAST_DUE,
            SubscriptionStatus.CANCELED,
        ):
            with self.subTest(status=status):
                incomplete = subscription(
                    status=status,
                    period_start=None,
                    grace_end=NOW + timedelta(days=2),
                )
                self.assertEqual(enabled_features(incomplete, now=NOW), frozenset())

    def test_missing_period_end_fails_closed(self) -> None:
        current = subscription()
        current = Subscription(
            account_id=current.account_id,
            product_id=current.product_id,
            provider=current.provider,
            provider_subscription_id=current.provider_subscription_id,
            plan_id=current.plan_id,
            status=current.status,
            provider_updated_at=current.provider_updated_at,
            current_period_starts_at=NOW - timedelta(days=1),
        )
        self.assertEqual(enabled_features(current, now=NOW), frozenset())


class SubscriptionStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = SQLiteSubscriptionStore()

    def tearDown(self) -> None:
        self.store.close()

    def test_applies_verified_event_and_reads_back_snapshot(self) -> None:
        result = self.store.apply_provider_event(event("evt_1", subscription()))
        self.assertEqual(result.status, ApplyStatus.APPLIED)
        self.assertEqual(
            self.store.get_subscription("acct_01", "hookstorm-control-plane"),
            subscription(),
        )

    def test_rejects_unverified_event(self) -> None:
        with self.assertRaisesRegex(ValueError, "signature-verified"):
            self.store.apply_provider_event(
                event("evt_unverified", subscription(), signature_verified=False)
            )
        self.assertIsNone(
            self.store.get_subscription("acct_01", "hookstorm-control-plane")
        )

    def test_provider_event_rejects_non_boolean_signature_flags(self) -> None:
        for index, flag in enumerate(("true", 1, None)):
            with self.subTest(flag=flag), self.assertRaisesRegex(
                TypeError, "signature_verified must be a bool"
            ):
                ProviderEvent(
                    provider="test-provider",
                    event_id=f"evt_invalid_flag_{index}",
                    event_type="subscription.updated",
                    subscription=subscription(),
                    signature_verified=flag,
                    received_at=NOW,
                    payload_sha256="a" * 64,
                )

    def test_existing_database_gains_conflict_table_without_losing_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "billing.sqlite3"
            original = subscription(status=SubscriptionStatus.ACTIVE, plan_id="team")

            with SQLiteSubscriptionStore(database) as existing:
                first = existing.apply_provider_event(
                    event("evt_existing_schema", original)
                )
                self.assertEqual(first.status, ApplyStatus.APPLIED)
                existing._connection.execute("DROP TABLE event_conflicts")

            with SQLiteSubscriptionStore(database) as upgraded:
                table = upgraded._connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
                    ("event_conflicts",),
                ).fetchone()
                self.assertIsNotNone(table)
                self.assertEqual(
                    upgraded.get_subscription("acct_01", "hookstorm-control-plane"),
                    original,
                )
                replay = ProviderEvent(
                    provider=original.provider,
                    event_id="evt_existing_schema",
                    event_type="subscription.updated",
                    subscription=subscription(status=SubscriptionStatus.ACTIVE, plan_id="pro"),
                    signature_verified=True,
                    received_at=NOW,
                    payload_sha256="b" * 64,
                )
                result = upgraded.apply_provider_event(replay)
                self.assertEqual(result.status, ApplyStatus.AMBIGUOUS)
                self.assertEqual(
                    upgraded.get_subscription("acct_01", "hookstorm-control-plane"),
                    original,
                )

    def test_conflicting_duplicate_event_payload_is_ambiguous_and_does_not_apply(self) -> None:
        original = subscription(status=SubscriptionStatus.ACTIVE, plan_id="team")
        first = self.store.apply_provider_event(event("evt_conflict", original))
        conflicting = ProviderEvent(
            provider=original.provider,
            event_id="evt_conflict",
            event_type="subscription.updated",
            subscription=subscription(status=SubscriptionStatus.ACTIVE, plan_id="pro"),
            signature_verified=True,
            received_at=NOW,
            payload_sha256="b" * 64,
        )

        result = self.store.apply_provider_event(conflicting)

        self.assertEqual(first.status, ApplyStatus.APPLIED)
        self.assertEqual(result.status, ApplyStatus.AMBIGUOUS)
        stored = self.store.get_subscription("acct_01", "hookstorm-control-plane")
        self.assertEqual(stored, original)
        outcome = self.store._connection.execute(
            "SELECT outcome FROM processed_events WHERE provider = ? AND event_id = ?",
            (original.provider, "evt_conflict"),
        ).fetchone()
        self.assertEqual(outcome["outcome"], "ambiguous")

        replayed_original = self.store.apply_provider_event(event("evt_conflict", original))
        self.assertEqual(replayed_original.status, ApplyStatus.AMBIGUOUS)
        replayed_outcome = self.store._connection.execute(
            "SELECT outcome FROM processed_events WHERE provider = ? AND event_id = ?",
            (original.provider, "evt_conflict"),
        ).fetchone()
        self.assertEqual(replayed_outcome["outcome"], "ambiguous")

        conflict = self.store._connection.execute(
            """
            SELECT event_type, payload_sha256
            FROM event_conflicts
            WHERE provider = ? AND event_id = ?
            """,
            (original.provider, "evt_conflict"),
        ).fetchone()
        self.assertEqual(conflict["event_type"], "subscription.updated")
        self.assertEqual(conflict["payload_sha256"], "b" * 64)

    def test_duplicate_without_payload_fingerprint_is_ambiguous(self) -> None:
        original = subscription(status=SubscriptionStatus.ACTIVE, plan_id="team")
        first = ProviderEvent(
            provider=original.provider,
            event_id="evt_missing_fingerprint",
            event_type="subscription.updated",
            subscription=original,
            signature_verified=True,
            received_at=NOW,
            payload_sha256=None,
        )
        self.assertEqual(self.store.apply_provider_event(first).status, ApplyStatus.APPLIED)

        replay = ProviderEvent(
            provider=original.provider,
            event_id="evt_missing_fingerprint",
            event_type="subscription.updated",
            subscription=subscription(status=SubscriptionStatus.ACTIVE, plan_id="pro"),
            signature_verified=True,
            received_at=NOW,
            payload_sha256=None,
        )
        result = self.store.apply_provider_event(replay)

        self.assertEqual(result.status, ApplyStatus.AMBIGUOUS)
        self.assertEqual(
            self.store.get_subscription("acct_01", "hookstorm-control-plane"),
            original,
        )
        outcome = self.store._connection.execute(
            "SELECT outcome FROM processed_events WHERE provider = ? AND event_id = ?",
            (original.provider, "evt_missing_fingerprint"),
        ).fetchone()
        self.assertEqual(outcome["outcome"], "ambiguous")
        conflict = self.store._connection.execute(
            """
            SELECT payload_sha256
            FROM event_conflicts
            WHERE provider = ? AND event_id = ?
            """,
            (original.provider, "evt_missing_fingerprint"),
        ).fetchone()
        self.assertIsNone(conflict["payload_sha256"])

    def test_later_conflicting_replays_are_retained_without_applying_snapshots(self) -> None:
        original = subscription(status=SubscriptionStatus.ACTIVE, plan_id="team")
        self.store.apply_provider_event(event("evt_multiple_conflicts", original))

        first_conflict = ProviderEvent(
            provider=original.provider,
            event_id="evt_multiple_conflicts",
            event_type="subscription.updated",
            subscription=subscription(status=SubscriptionStatus.ACTIVE, plan_id="pro"),
            signature_verified=True,
            received_at=NOW,
            payload_sha256="b" * 64,
        )
        second_conflict = ProviderEvent(
            provider=original.provider,
            event_id="evt_multiple_conflicts",
            event_type="subscription.deleted",
            subscription=subscription(status=SubscriptionStatus.CANCELED, plan_id="team"),
            signature_verified=True,
            received_at=NOW + timedelta(seconds=1),
            payload_sha256="c" * 64,
        )

        self.assertEqual(
            self.store.apply_provider_event(first_conflict).status,
            ApplyStatus.AMBIGUOUS,
        )
        self.assertEqual(
            self.store.apply_provider_event(second_conflict).status,
            ApplyStatus.AMBIGUOUS,
        )
        self.assertEqual(
            self.store.get_subscription("acct_01", "hookstorm-control-plane"),
            original,
        )
        conflict_count = self.store._connection.execute(
            """
            SELECT COUNT(*) AS count
            FROM event_conflicts
            WHERE provider = ? AND event_id = ?
            """,
            (original.provider, "evt_multiple_conflicts"),
        ).fetchone()
        self.assertEqual(conflict_count["count"], 2)

    def test_conflicting_duplicate_event_type_is_ambiguous(self) -> None:
        original = subscription()
        self.store.apply_provider_event(event("evt_type_conflict", original))
        conflicting = ProviderEvent(
            provider=original.provider,
            event_id="evt_type_conflict",
            event_type="subscription.deleted",
            subscription=subscription(status=SubscriptionStatus.CANCELED),
            signature_verified=True,
            received_at=NOW,
            payload_sha256="a" * 64,
        )

        result = self.store.apply_provider_event(conflicting)

        self.assertEqual(result.status, ApplyStatus.AMBIGUOUS)
        stored = self.store.get_subscription("acct_01", "hookstorm-control-plane")
        self.assertEqual(stored, original)
        conflict = self.store._connection.execute(
            """
            SELECT event_type, payload_sha256
            FROM event_conflicts
            WHERE provider = ? AND event_id = ?
            """,
            (original.provider, "evt_type_conflict"),
        ).fetchone()
        self.assertEqual(conflict["event_type"], "subscription.deleted")
        self.assertEqual(conflict["payload_sha256"], "a" * 64)

    def test_event_conflict_remains_ambiguous_after_reopening_store(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "billing.sqlite3"
            original = subscription()
            conflicting = ProviderEvent(
                provider=original.provider,
                event_id="evt_reopen_conflict",
                event_type="subscription.updated",
                subscription=subscription(plan_id="pro"),
                signature_verified=True,
                received_at=NOW,
                payload_sha256="b" * 64,
            )

            with SQLiteSubscriptionStore(database) as store:
                first = store.apply_provider_event(
                    event("evt_reopen_conflict", original)
                )
                conflict = store.apply_provider_event(conflicting)
                self.assertEqual(first.status, ApplyStatus.APPLIED)
                self.assertEqual(conflict.status, ApplyStatus.AMBIGUOUS)

            with SQLiteSubscriptionStore(database) as reopened:
                original_replay = reopened.apply_provider_event(
                    event("evt_reopen_conflict", original)
                )
                conflict_replay = reopened.apply_provider_event(conflicting)

                self.assertEqual(original_replay.status, ApplyStatus.AMBIGUOUS)
                self.assertEqual(conflict_replay.status, ApplyStatus.AMBIGUOUS)
                self.assertEqual(
                    reopened.get_subscription("acct_01", "hookstorm-control-plane"),
                    original,
                )
                conflict_count = reopened._connection.execute(
                    """
                    SELECT COUNT(*) AS count
                    FROM event_conflicts
                    WHERE provider = ? AND event_id = ?
                    """,
                    (original.provider, "evt_reopen_conflict"),
                ).fetchone()
                self.assertEqual(conflict_count["count"], 2)

    def test_duplicate_provider_event_is_idempotent(self) -> None:
        first = self.store.apply_provider_event(event("evt_duplicate", subscription()))
        second = self.store.apply_provider_event(event("evt_duplicate", subscription()))
        self.assertEqual(first.status, ApplyStatus.APPLIED)
        self.assertEqual(second.status, ApplyStatus.DUPLICATE)

    def test_older_snapshot_cannot_overwrite_newer_state(self) -> None:
        newer = subscription(
            status=SubscriptionStatus.ACTIVE,
            updated_at=NOW,
            plan_id="team",
        )
        older = subscription(
            status=SubscriptionStatus.PAST_DUE,
            updated_at=NOW - timedelta(minutes=5),
            plan_id="pro",
        )
        self.store.apply_provider_event(event("evt_newer", newer))
        result = self.store.apply_provider_event(event("evt_older", older))
        self.assertEqual(result.status, ApplyStatus.STALE)
        stored = self.store.get_subscription("acct_01", "hookstorm-control-plane")
        self.assertEqual(stored.status, SubscriptionStatus.ACTIVE)
        self.assertEqual(stored.plan_id, "team")

    def test_conflicting_equal_timestamp_is_not_guessed(self) -> None:
        active = subscription(status=SubscriptionStatus.ACTIVE, updated_at=NOW)
        paused = subscription(status=SubscriptionStatus.PAUSED, updated_at=NOW)
        self.store.apply_provider_event(event("evt_equal_a", active))
        result = self.store.apply_provider_event(event("evt_equal_b", paused))
        self.assertEqual(result.status, ApplyStatus.AMBIGUOUS)
        stored = self.store.get_subscription("acct_01", "hookstorm-control-plane")
        self.assertEqual(stored.status, SubscriptionStatus.ACTIVE)

    def test_matching_equal_timestamp_is_unchanged(self) -> None:
        current = subscription()
        self.store.apply_provider_event(event("evt_same_a", current))
        result = self.store.apply_provider_event(event("evt_same_b", current))
        self.assertEqual(result.status, ApplyStatus.UNCHANGED)

    def test_provider_change_requires_explicit_migration(self) -> None:
        current = subscription()
        self.store.apply_provider_event(event("evt_provider_a", current))
        changed_provider = subscription(provider="different-provider")
        with self.assertRaisesRegex(ValueError, "explicit migration"):
            self.store.apply_provider_event(event("evt_provider_b", changed_provider))
        stored = self.store.get_subscription("acct_01", "hookstorm-control-plane")
        self.assertEqual(stored.provider, "test-provider")

    def test_event_table_never_stores_raw_payload(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "billing.sqlite3"
            with SQLiteSubscriptionStore(database) as store:
                store.apply_provider_event(event("evt_metadata_only", subscription()))
            connection = sqlite3.connect(database)
            try:
                columns = {
                    row[1] for row in connection.execute("PRAGMA table_info(processed_events)")
                }
                self.assertNotIn("payload", columns)
                self.assertNotIn("raw_body", columns)
                self.assertIn("payload_sha256", columns)

                conflict_columns = {
                    row[1] for row in connection.execute("PRAGMA table_info(event_conflicts)")
                }
                self.assertIn("event_type", conflict_columns)
                self.assertIn("payload_sha256", conflict_columns)
                self.assertNotIn("payload", conflict_columns)
                self.assertNotIn("raw_body", conflict_columns)
            finally:
                connection.close()


if __name__ == "__main__":
    unittest.main()
