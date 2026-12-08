from __future__ import annotations

import unittest
from datetime import UTC, datetime, timedelta

from hookstorm_subscriptions import (
    Subscription,
    SubscriptionFeatureChecker,
    SubscriptionStatus,
)

from hookstorm_workspaces import (
    EntitledWorkspaceStore,
    EntitlementDenied,
    RunStatus,
    SQLiteWorkspaceStore,
)

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


def make_subscription(
    plan_id: str,
    *,
    status: SubscriptionStatus = SubscriptionStatus.ACTIVE,
    period_end: datetime = NOW + timedelta(days=30),
) -> Subscription:
    return Subscription(
        account_id="acct_01",
        product_id="hookstorm-control-plane",
        provider="test-provider",
        provider_subscription_id="sub_01",
        plan_id=plan_id,
        status=status,
        provider_updated_at=NOW,
        current_period_starts_at=NOW - timedelta(days=1),
        current_period_ends_at=period_end,
    )


class EntitledWorkspaceIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = SQLiteWorkspaceStore()

    def tearDown(self) -> None:
        self.repository.close()

    def test_team_plan_allows_workspace_project_and_shared_run_history(self) -> None:
        checker = SubscriptionFeatureChecker(make_subscription("team"))
        workspace = EntitledWorkspaceStore(self.repository, checker, clock=lambda: NOW)

        created = workspace.create_workspace("user_owner", "Payments team", now=NOW)
        project = workspace.register_project(
            created.workspace_id,
            "user_owner",
            "Webhook receiver",
            now=NOW,
        )
        summary = workspace.record_run_summary(
            created.workspace_id,
            project.project_id,
            "user_owner",
            "run_001",
            RunStatus.SUCCEEDED,
            occurred_at=NOW,
            scenario_count=2,
            passed_count=2,
            failed_count=0,
            duration_ms=1200,
            recorded_at=NOW,
        )

        self.assertEqual(summary.run_id, "run_001")
        self.assertEqual(
            [item.run_id for item in workspace.list_run_summaries(
                created.workspace_id, "user_owner"
            )],
            ["run_001"],
        )

    def test_pro_plan_cannot_create_team_workspace(self) -> None:
        workspace = EntitledWorkspaceStore(
            self.repository,
            SubscriptionFeatureChecker(make_subscription("pro")),
            clock=lambda: NOW,
        )

        with self.assertRaises(EntitlementDenied) as raised:
            workspace.create_workspace("user_owner", "Personal space", now=NOW)

        self.assertEqual(raised.exception.feature, "team_workspaces")
        self.assertEqual(
            self.repository._connection.execute("SELECT COUNT(*) FROM workspaces").fetchone()[0],
            0,
        )

    def test_expired_team_subscription_is_denied_before_mutation(self) -> None:
        checker = SubscriptionFeatureChecker(
            make_subscription("team", period_end=NOW - timedelta(seconds=1))
        )
        workspace = EntitledWorkspaceStore(self.repository, checker, clock=lambda: NOW)

        with self.assertRaises(EntitlementDenied):
            workspace.create_workspace("user_owner", "Expired team", now=NOW)

        with self.assertRaises(PermissionError):
            self.repository.get_workspace("ws_does_not_exist", "user_owner")

    def test_expiry_hides_but_does_not_delete_local_workspace_data(self) -> None:
        active = EntitledWorkspaceStore(
            self.repository,
            SubscriptionFeatureChecker(make_subscription("team")),
            clock=lambda: NOW,
        )
        created = active.create_workspace("user_owner", "Retained workspace", now=NOW)

        expired = EntitledWorkspaceStore(
            self.repository,
            SubscriptionFeatureChecker(
                make_subscription("team", period_end=NOW - timedelta(seconds=1))
            ),
            clock=lambda: NOW,
        )
        with self.assertRaises(EntitlementDenied):
            expired.get_workspace(created.workspace_id, "user_owner")

        self.assertEqual(
            self.repository._connection.execute("SELECT COUNT(*) FROM workspaces").fetchone()[0],
            1,
        )
        restored = EntitledWorkspaceStore(
            self.repository,
            SubscriptionFeatureChecker(make_subscription("team")),
            clock=lambda: NOW,
        )
        self.assertEqual(
            restored.get_workspace(created.workspace_id, "user_owner").name,
            "Retained workspace",
        )

    def test_paused_subscription_denies_workspace_reads_and_writes(self) -> None:
        checker = SubscriptionFeatureChecker(
            make_subscription("team", status=SubscriptionStatus.PAUSED)
        )
        workspace = EntitledWorkspaceStore(self.repository, checker, clock=lambda: NOW)

        with self.assertRaises(EntitlementDenied):
            workspace.create_workspace("user_owner", "Paused team", now=NOW)

        with self.assertRaises(EntitlementDenied):
            workspace.list_projects("ws_unknown", "user_owner")

    def test_shared_run_history_is_a_separate_entitlement(self) -> None:
        class TeamWithoutHistory:
            def has_feature(self, feature: str, *, now: datetime | None = None) -> bool:
                return feature == "team_workspaces"

        workspace = EntitledWorkspaceStore(self.repository, TeamWithoutHistory(), clock=lambda: NOW)
        created = workspace.create_workspace("user_owner", "Metadata limited team", now=NOW)
        project = workspace.register_project(
            created.workspace_id, "user_owner", "Project", now=NOW
        )

        with self.assertRaises(EntitlementDenied) as raised:
            workspace.record_run_summary(
                created.workspace_id,
                project.project_id,
                "user_owner",
                "run_denied",
                RunStatus.SUCCEEDED,
                occurred_at=NOW,
                scenario_count=0,
                passed_count=0,
                failed_count=0,
                duration_ms=0,
                recorded_at=NOW,
            )

        self.assertEqual(raised.exception.feature, "shared_run_history")

    def test_non_boolean_feature_checker_result_fails_closed(self) -> None:
        class MisconfiguredChecker:
            def has_feature(self, feature: str, *, now: datetime | None = None) -> bool:
                return 1

        workspace = EntitledWorkspaceStore(
            self.repository, MisconfiguredChecker(), clock=lambda: NOW
        )

        with self.assertRaises(EntitlementDenied):
            workspace.create_workspace("user_owner", "Reject truthy result", now=NOW)

    def test_subscription_grace_period_keeps_team_features_temporarily_enabled(self) -> None:
        current = Subscription(
            account_id="acct_01",
            product_id="hookstorm-control-plane",
            provider="test-provider",
            provider_subscription_id="sub_01",
            plan_id="team",
            status=SubscriptionStatus.PAST_DUE,
            provider_updated_at=NOW,
            current_period_starts_at=NOW - timedelta(days=31),
            current_period_ends_at=NOW - timedelta(days=1),
            grace_period_ends_at=NOW + timedelta(hours=4),
        )
        workspace = EntitledWorkspaceStore(
            self.repository, SubscriptionFeatureChecker(current), clock=lambda: NOW
        )

        created = workspace.create_workspace("user_owner", "Grace period team", now=NOW)

        self.assertEqual(created.name, "Grace period team")


if __name__ == "__main__":
    unittest.main()
