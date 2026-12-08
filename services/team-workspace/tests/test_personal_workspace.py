from __future__ import annotations

import unittest
from datetime import UTC, datetime, timedelta

from hookstorm_subscriptions import (
    Subscription,
    SubscriptionFeatureChecker,
    SubscriptionStatus,
)

from hookstorm_workspaces import (
    EntitledPersonalWorkspaceStore,
    EntitledWorkspaceStore,
    EntitlementDenied,
    PersonalWorkspaceDenied,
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
        account_id="acct_personal_01",
        product_id="hookstorm-control-plane",
        provider="test-provider",
        provider_subscription_id=f"sub_{plan_id}",
        plan_id=plan_id,
        status=status,
        provider_updated_at=NOW,
        current_period_starts_at=NOW - timedelta(days=1),
        current_period_ends_at=period_end,
    )


class PersonalWorkspaceEntitlementTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = SQLiteWorkspaceStore()
        self.checker = SubscriptionFeatureChecker(make_subscription("pro"))
        self.personal = EntitledPersonalWorkspaceStore(
            self.repository, self.checker, clock=lambda: NOW
        )

    def tearDown(self) -> None:
        self.repository.close()

    def test_pro_can_create_private_workspace_projects_and_personal_run_summaries(self) -> None:
        workspace = self.personal.create_workspace("user_owner", "My workspace", now=NOW)
        project = self.personal.register_project(
            workspace.workspace_id, "user_owner", "Payments", now=NOW
        )
        self.personal.record_run_summary(
            workspace.workspace_id,
            project.project_id,
            "user_owner",
            "run_personal_001",
            RunStatus.SUCCEEDED,
            occurred_at=NOW,
            scenario_count=3,
            passed_count=3,
            failed_count=0,
            duration_ms=850,
            evidence_refs=("ev_01",),
            recorded_at=NOW,
        )

        self.assertEqual(self.personal.get_workspace(workspace.workspace_id, "user_owner"), workspace)
        self.assertEqual(
            [item.name for item in self.personal.list_projects(
                workspace.workspace_id, "user_owner"
            )],
            ["Payments"],
        )
        self.assertEqual(
            [item.run_id for item in self.personal.list_run_summaries(
                workspace.workspace_id, "user_owner"
            )],
            ["run_personal_001"],
        )

    def test_pro_personal_feature_does_not_unlock_team_workspace(self) -> None:
        team = EntitledWorkspaceStore(
            self.repository, self.checker, clock=lambda: NOW
        )

        with self.assertRaises(EntitlementDenied) as raised:
            team.create_workspace("user_owner", "Should not be created", now=NOW)

        self.assertEqual(raised.exception.feature, "team_workspaces")
        count = self.repository._connection.execute(
            "SELECT COUNT(*) FROM workspaces"
        ).fetchone()[0]
        self.assertEqual(count, 0)

    def test_expired_pro_is_denied_before_reads_or_writes_and_data_is_retained(self) -> None:
        created = self.personal.create_workspace("user_owner", "Retained personal data", now=NOW)
        expired = EntitledPersonalWorkspaceStore(
            self.repository,
            SubscriptionFeatureChecker(
                make_subscription("pro", period_end=NOW - timedelta(seconds=1))
            ),
            clock=lambda: NOW,
        )

        with self.assertRaises(EntitlementDenied) as raised:
            expired.get_workspace(created.workspace_id, "user_owner")
        self.assertEqual(raised.exception.feature, "personal_workspace")

        count = self.repository._connection.execute(
            "SELECT COUNT(*) FROM workspaces"
        ).fetchone()[0]
        self.assertEqual(count, 1)

        renewed = EntitledPersonalWorkspaceStore(
            self.repository,
            SubscriptionFeatureChecker(make_subscription("pro")),
            clock=lambda: NOW,
        )
        self.assertEqual(
            renewed.get_workspace(created.workspace_id, "user_owner").name,
            "Retained personal data",
        )

    def test_paused_subscription_denies_workspace_creation(self) -> None:
        paused = EntitledPersonalWorkspaceStore(
            self.repository,
            SubscriptionFeatureChecker(
                make_subscription("pro", status=SubscriptionStatus.PAUSED)
            ),
            clock=lambda: NOW,
        )

        with self.assertRaises(EntitlementDenied):
            paused.create_workspace("user_owner", "Paused", now=NOW)

        count = self.repository._connection.execute(
            "SELECT COUNT(*) FROM workspaces"
        ).fetchone()[0]
        self.assertEqual(count, 0)

    def test_personal_facade_rejects_workspace_with_another_member(self) -> None:
        created = self.repository.create_workspace("user_owner", "Shared by mistake", now=NOW)
        self.repository._connection.execute(
            """
            INSERT INTO memberships (workspace_id, user_id, role, joined_at)
            VALUES (?, ?, 'member', ?)
            """,
            (created.workspace_id, "another_user", NOW.isoformat()),
        )

        with self.assertRaises(PersonalWorkspaceDenied):
            self.personal.get_workspace(created.workspace_id, "user_owner")

    def test_personal_facade_does_not_expose_team_membership_operations(self) -> None:
        self.assertFalse(hasattr(self.personal, "create_invitation"))
        self.assertFalse(hasattr(self.personal, "list_members"))
        self.assertFalse(hasattr(self.personal, "seat_count"))
        self.assertFalse(hasattr(self.personal, "list_audit_events"))

    def test_non_boolean_feature_checker_result_fails_closed(self) -> None:
        class MisconfiguredChecker:
            def has_feature(self, feature: str, *, now: datetime | None = None) -> bool:
                return "enabled"

        personal = EntitledPersonalWorkspaceStore(
            self.repository, MisconfiguredChecker(), clock=lambda: NOW
        )

        with self.assertRaises(EntitlementDenied):
            personal.create_workspace("user_owner", "Reject truthy result", now=NOW)

        count = self.repository._connection.execute(
            "SELECT COUNT(*) FROM workspaces"
        ).fetchone()[0]
        self.assertEqual(count, 0)

    def test_non_owner_cannot_read_private_workspace(self) -> None:
        created = self.personal.create_workspace("user_owner", "Owner only", now=NOW)

        with self.assertRaises(PermissionError):
            self.personal.get_workspace(created.workspace_id, "different_user")


if __name__ == "__main__":
    unittest.main()
