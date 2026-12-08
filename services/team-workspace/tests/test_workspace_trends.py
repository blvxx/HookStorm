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
    EntitledWorkspaceTrendService,
    EntitlementDenied,
    PersonalWorkspaceDenied,
    RunStatus,
    SQLiteWorkspaceStore,
)

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


def make_subscription(
    plan_id: str = "pro",
    *,
    status: SubscriptionStatus = SubscriptionStatus.ACTIVE,
    period_end: datetime = NOW + timedelta(days=30),
) -> Subscription:
    return Subscription(
        account_id="acct_trends_01",
        product_id="hookstorm-control-plane",
        provider="test-provider",
        provider_subscription_id=f"sub_{plan_id}",
        plan_id=plan_id,
        status=status,
        provider_updated_at=NOW,
        current_period_starts_at=NOW - timedelta(days=1),
        current_period_ends_at=period_end,
    )


class WorkspaceTrendServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = SQLiteWorkspaceStore()
        self.checker = SubscriptionFeatureChecker(make_subscription("pro"))
        self.personal = EntitledPersonalWorkspaceStore(
            self.repository, self.checker, clock=lambda: NOW
        )
        self.workspace = self.personal.create_workspace("user_owner", "Private lab", now=NOW)
        self.project_a = self.personal.register_project(
            self.workspace.workspace_id, "user_owner", "Payments", now=NOW
        )
        self.project_b = self.personal.register_project(
            self.workspace.workspace_id, "user_owner", "Orders", now=NOW
        )
        self.service = EntitledWorkspaceTrendService(
            self.personal, self.checker, clock=lambda: NOW
        )

    def tearDown(self) -> None:
        self.repository.close()

    def add_run(
        self,
        run_id: str,
        project_id: str,
        status: RunStatus,
        occurred_at: datetime,
        *,
        scenarios: int,
        passed: int,
        failed: int,
        duration_ms: int,
    ) -> None:
        self.personal.record_run_summary(
            self.workspace.workspace_id,
            project_id,
            "user_owner",
            run_id,
            status,
            occurred_at=occurred_at,
            scenario_count=scenarios,
            passed_count=passed,
            failed_count=failed,
            duration_ms=duration_ms,
            recorded_at=occurred_at,
        )

    def test_pro_plan_has_workspace_trends_and_returns_cross_project_metrics(self) -> None:
        self.add_run(
            "run_success_today",
            self.project_a.project_id,
            RunStatus.SUCCEEDED,
            NOW - timedelta(hours=1),
            scenarios=10,
            passed=10,
            failed=0,
            duration_ms=100,
        )
        self.add_run(
            "run_failed_yesterday",
            self.project_a.project_id,
            RunStatus.FAILED,
            NOW - timedelta(days=1),
            scenarios=10,
            passed=8,
            failed=2,
            duration_ms=300,
        )
        self.add_run(
            "run_second_project",
            self.project_b.project_id,
            RunStatus.SUCCEEDED,
            NOW - timedelta(days=1, hours=2),
            scenarios=5,
            passed=5,
            failed=0,
            duration_ms=200,
        )

        report = self.service.get_workspace_trends(
            self.workspace.workspace_id,
            "user_owner",
            window_days=7,
            granularity="day",
            as_of=NOW,
        )

        self.assertEqual(report.metrics.run_count, 3)
        self.assertEqual(report.metrics.succeeded_runs, 2)
        self.assertEqual(report.metrics.failed_runs, 1)
        self.assertEqual(report.metrics.aborted_runs, 0)
        self.assertEqual(report.metrics.scenario_count, 25)
        self.assertEqual(report.metrics.passed_count, 23)
        self.assertEqual(report.metrics.failed_count, 2)
        self.assertEqual(report.metrics.average_duration_ms, 200.0)
        self.assertEqual(report.metrics.run_success_rate_percent, 66.67)
        self.assertEqual(report.metrics.scenario_pass_rate_percent, 92.0)
        self.assertEqual(len(report.buckets), 7)
        self.assertEqual(sum(bucket.metrics.run_count for bucket in report.buckets), 3)
        self.assertEqual(
            {item.project_name for item in report.projects},
            {"Payments", "Orders"},
        )
        self.assertEqual(report.sampled_run_count, 3)
        self.assertFalse(report.truncated)

    def test_weekly_buckets_are_monday_aligned_and_include_empty_weeks(self) -> None:
        self.add_run(
            "run_current_week",
            self.project_a.project_id,
            RunStatus.SUCCEEDED,
            NOW,
            scenarios=1,
            passed=1,
            failed=0,
            duration_ms=50,
        )

        report = self.service.get_workspace_trends(
            self.workspace.workspace_id,
            "user_owner",
            window_days=30,
            granularity="week",
            as_of=NOW,
        )

        self.assertEqual(report.buckets[0].period_start.weekday(), 0)
        self.assertEqual(report.buckets[-1].period_start.weekday(), 0)
        self.assertEqual(sum(bucket.metrics.run_count for bucket in report.buckets), 1)
        self.assertTrue(any(bucket.metrics.run_count == 0 for bucket in report.buckets))

    def test_only_runs_inside_calendar_window_are_included(self) -> None:
        self.add_run(
            "run_recent",
            self.project_a.project_id,
            RunStatus.SUCCEEDED,
            datetime(2026, 12, 2, 0, 0, tzinfo=UTC),
            scenarios=1,
            passed=1,
            failed=0,
            duration_ms=100,
        )
        self.add_run(
            "run_old",
            self.project_a.project_id,
            RunStatus.FAILED,
            datetime(2026, 12, 1, 23, 59, tzinfo=UTC),
            scenarios=4,
            passed=0,
            failed=4,
            duration_ms=900,
        )

        report = self.service.get_workspace_trends(
            self.workspace.workspace_id,
            "user_owner",
            window_days=7,
            as_of=NOW,
        )

        self.assertEqual(report.window_start, datetime(2026, 12, 2, 0, 0, tzinfo=UTC))
        self.assertEqual(report.metrics.run_count, 1)
        self.assertEqual(report.metrics.scenario_count, 1)

    def test_pro_without_workspace_trends_feature_is_denied(self) -> None:
        class PersonalOnlyChecker:
            def has_feature(self, feature: str, *, now: datetime | None = None) -> bool:
                return feature == "personal_workspace"

        personal_only = EntitledPersonalWorkspaceStore(
            self.repository, PersonalOnlyChecker(), clock=lambda: NOW
        )
        self.repository.create_workspace("user_owner", "Separate workspace", now=NOW)
        service = EntitledWorkspaceTrendService(
            personal_only, PersonalOnlyChecker(), clock=lambda: NOW
        )

        with self.assertRaises(EntitlementDenied) as raised:
            service.get_workspace_trends(
                self.workspace.workspace_id, "user_owner", as_of=NOW
            )

        self.assertEqual(raised.exception.feature, "workspace_trends")

    def test_expired_subscription_is_denied_before_analytics_read(self) -> None:
        expired_checker = SubscriptionFeatureChecker(
            make_subscription("pro", period_end=NOW - timedelta(seconds=1))
        )
        personal = EntitledPersonalWorkspaceStore(
            self.repository, expired_checker, clock=lambda: NOW
        )
        service = EntitledWorkspaceTrendService(
            personal, expired_checker, clock=lambda: NOW
        )

        with self.assertRaises(EntitlementDenied) as raised:
            service.get_workspace_trends(
                self.workspace.workspace_id, "user_owner", as_of=NOW
            )

        self.assertEqual(raised.exception.feature, "workspace_trends")

    def test_personal_workspace_entitlement_is_also_required(self) -> None:
        class TrendsOnlyChecker:
            def has_feature(self, feature: str, *, now: datetime | None = None) -> bool:
                return feature == "workspace_trends"

        personal = EntitledPersonalWorkspaceStore(
            self.repository, TrendsOnlyChecker(), clock=lambda: NOW
        )
        service = EntitledWorkspaceTrendService(
            personal, TrendsOnlyChecker(), clock=lambda: NOW
        )

        with self.assertRaises(EntitlementDenied) as raised:
            service.get_workspace_trends(
                self.workspace.workspace_id, "user_owner", as_of=NOW
            )

        self.assertEqual(raised.exception.feature, "personal_workspace")

    def test_personal_facade_rejects_a_shared_workspace_even_with_team_entitlements(self) -> None:
        self.repository._connection.execute(
            """
            INSERT INTO memberships (workspace_id, user_id, role, joined_at)
            VALUES (?, ?, 'member', ?)
            """,
            (
                self.workspace.workspace_id,
                "another_user",
                NOW.isoformat(),
            ),
        )

        with self.assertRaises(PersonalWorkspaceDenied):
            self.service.get_workspace_trends(
                self.workspace.workspace_id, "user_owner", as_of=NOW
            )

    def test_invalid_window_granularity_and_naive_time_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.service.get_workspace_trends(
                self.workspace.workspace_id, "user_owner", window_days=14, as_of=NOW
            )
        with self.assertRaises(ValueError):
            self.service.get_workspace_trends(
                self.workspace.workspace_id,
                "user_owner",
                granularity="hour",  # type: ignore[arg-type]
                as_of=NOW,
            )
        with self.assertRaises(ValueError):
            self.service.get_workspace_trends(
                self.workspace.workspace_id,
                "user_owner",
                as_of=datetime(2026, 12, 8, 12, 0),
            )

    def test_trend_sample_cap_is_reported_as_truncated(self) -> None:
        for index in range(501):
            self.add_run(
                f"run_cap_{index:04d}",
                self.project_a.project_id,
                RunStatus.SUCCEEDED,
                NOW - timedelta(minutes=index),
                scenarios=0,
                passed=0,
                failed=0,
                duration_ms=0,
            )

        report = self.service.get_workspace_trends(
            self.workspace.workspace_id,
            "user_owner",
            window_days=7,
            as_of=NOW,
        )

        self.assertEqual(report.sampled_run_count, 500)
        self.assertEqual(report.metrics.run_count, 500)
        self.assertTrue(report.truncated)

    def test_zero_run_report_has_zero_counts_and_undefined_rates(self) -> None:
        report = self.service.get_workspace_trends(
            self.workspace.workspace_id,
            "user_owner",
            window_days=7,
            as_of=NOW,
        )

        self.assertEqual(report.metrics.run_count, 0)
        self.assertIsNone(report.metrics.run_success_rate_percent)
        self.assertIsNone(report.metrics.scenario_pass_rate_percent)
        self.assertIsNone(report.metrics.average_duration_ms)
        self.assertEqual(len(report.buckets), 7)


if __name__ == "__main__":
    unittest.main()
