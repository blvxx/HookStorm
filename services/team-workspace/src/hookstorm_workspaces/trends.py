"""Entitlement-gated, read-only analytics over sanitized workspace run summaries.

This module is a local product prototype. It aggregates only the bounded metadata already
stored by the workspace repository; it never loads webhook payloads, response bodies, headers,
credentials, or evidence contents.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

from .access import EntitlementDenied, FeatureChecker
from .models import RunStatus, RunSummary
from .personal import EntitledPersonalWorkspaceStore

TrendGranularity = Literal["day", "week"]
SUPPORTED_WINDOWS = frozenset({7, 30, 90})
MAX_TREND_RUNS = 500


@dataclass(frozen=True, slots=True)
class TrendMetrics:
    """Aggregated run and scenario metrics for one period or project."""

    run_count: int
    succeeded_runs: int
    failed_runs: int
    aborted_runs: int
    scenario_count: int
    passed_count: int
    failed_count: int
    average_duration_ms: float | None
    run_success_rate_percent: float | None
    scenario_pass_rate_percent: float | None


@dataclass(frozen=True, slots=True)
class TrendBucket:
    """One UTC day or ISO week in the requested reporting window."""

    period_start: date
    period_end: date
    metrics: TrendMetrics


@dataclass(frozen=True, slots=True)
class ProjectTrend:
    """Aggregated trend metrics for one project in a private workspace."""

    project_id: str
    project_name: str
    metrics: TrendMetrics


@dataclass(frozen=True, slots=True)
class WorkspaceTrendReport:
    """Immutable trend report; contains no run evidence references or payload data."""

    workspace_id: str
    generated_at: datetime
    window_start: datetime
    window_end: datetime
    window_days: int
    granularity: TrendGranularity
    metrics: TrendMetrics
    buckets: tuple[TrendBucket, ...]
    projects: tuple[ProjectTrend, ...]
    sampled_run_count: int
    truncated: bool


class EntitledWorkspaceTrendService:
    """Build read-only trends after checking the dedicated workspace_trends entitlement.

    The composed personal workspace facade independently enforces the personal_workspace
    entitlement and sole-owner workspace policy before returning project/run metadata.
    Both checks are required. The underlying SQLite repository remains a local primitive,
    so this service is not a production authorization boundary.
    """

    def __init__(
        self,
        personal_store: EntitledPersonalWorkspaceStore,
        feature_checker: FeatureChecker,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not callable(getattr(feature_checker, "has_feature", None)):
            raise TypeError("feature_checker must provide has_feature(feature, *, now=None)")
        self._personal_store = personal_store
        self._feature_checker = feature_checker
        self._clock = clock or (lambda: datetime.now(UTC))

    def get_workspace_trends(
        self,
        workspace_id: str,
        actor_user_id: str,
        *,
        window_days: int = 30,
        granularity: TrendGranularity = "day",
        as_of: datetime | None = None,
    ) -> WorkspaceTrendReport:
        """Return a bounded trend report for 7, 30, or 90 UTC calendar days.

        At most 500 recent run summaries are sampled. A report that reaches this cap
        sets `truncated=True`, warning callers that older records may be omitted.
        Daily buckets cover calendar dates in the window; weekly buckets begin on Monday.
        """
        if type(window_days) is not int or window_days not in SUPPORTED_WINDOWS:
            raise ValueError("window_days must be one of 7, 30, or 90")
        if not isinstance(granularity, str) or granularity not in {"day", "week"}:
            raise ValueError("granularity must be 'day' or 'week'")

        generated_at = self._clock() if as_of is None else as_of
        if (
            not isinstance(generated_at, datetime)
            or generated_at.tzinfo is None
            or generated_at.utcoffset() is None
        ):
            raise ValueError("as_of must be a timezone-aware datetime")
        generated_at = generated_at.astimezone(UTC)

        if self._feature_checker.has_feature(
            "workspace_trends", now=generated_at
        ) is not True:
            raise EntitlementDenied("workspace_trends")

        first_day = generated_at.date() - timedelta(days=window_days - 1)
        window_start = datetime.combine(first_day, time.min, tzinfo=UTC)
        recent = self._personal_store.list_run_summaries(
            workspace_id,
            actor_user_id,
            limit=MAX_TREND_RUNS,
        )
        projects = self._personal_store.list_projects(
            workspace_id,
            actor_user_id,
            include_archived=True,
        )
        in_window = tuple(
            summary
            for summary in recent
            if window_start <= summary.occurred_at.astimezone(UTC) <= generated_at
        )

        project_names = {project.project_id: project.name for project in projects}
        buckets = _build_buckets(in_window, window_start.date(), generated_at.date(), granularity)
        by_project: dict[str, list[RunSummary]] = defaultdict(list)
        for summary in in_window:
            by_project[summary.project_id].append(summary)

        project_trends = tuple(
            ProjectTrend(
                project_id=project.project_id,
                project_name=project.name,
                metrics=_calculate_metrics(by_project.get(project.project_id, ())),
            )
            for project in sorted(
                projects,
                key=lambda item: (item.name.casefold(), item.project_id),
            )
        )
        # A summary without a matching project should be impossible under the SQLite
        # composite foreign key. Keep the report robust if an imported database is damaged.
        unknown_project_ids = set(by_project) - set(project_names)
        project_trends += tuple(
            ProjectTrend(
                project_id=project_id,
                project_name="Unknown project",
                metrics=_calculate_metrics(by_project[project_id]),
            )
            for project_id in sorted(unknown_project_ids)
        )

        return WorkspaceTrendReport(
            workspace_id=workspace_id,
            generated_at=generated_at,
            window_start=window_start,
            window_end=generated_at,
            window_days=window_days,
            granularity=granularity,
            metrics=_calculate_metrics(in_window),
            buckets=buckets,
            projects=project_trends,
            sampled_run_count=len(recent),
            truncated=(
                len(recent) == MAX_TREND_RUNS
                and bool(recent)
                and window_start
                <= recent[-1].occurred_at.astimezone(UTC)
                <= generated_at
            ),
        )


def _calculate_metrics(summaries: Iterable[RunSummary]) -> TrendMetrics:
    rows = tuple(summaries)
    run_count = len(rows)
    succeeded = sum(row.status is RunStatus.SUCCEEDED for row in rows)
    failed = sum(row.status is RunStatus.FAILED for row in rows)
    aborted = sum(row.status is RunStatus.ABORTED for row in rows)
    scenario_count = sum(row.scenario_count for row in rows)
    passed_count = sum(row.passed_count for row in rows)
    failed_count = sum(row.failed_count for row in rows)
    average_duration = (
        round(sum(row.duration_ms for row in rows) / run_count, 2)
        if run_count
        else None
    )
    run_success_rate = round(succeeded / run_count * 100, 2) if run_count else None
    scenario_pass_rate = (
        round(passed_count / scenario_count * 100, 2) if scenario_count else None
    )
    return TrendMetrics(
        run_count=run_count,
        succeeded_runs=succeeded,
        failed_runs=failed,
        aborted_runs=aborted,
        scenario_count=scenario_count,
        passed_count=passed_count,
        failed_count=failed_count,
        average_duration_ms=average_duration,
        run_success_rate_percent=run_success_rate,
        scenario_pass_rate_percent=scenario_pass_rate,
    )


def _bucket_start(day: date, granularity: TrendGranularity) -> date:
    return day if granularity == "day" else day - timedelta(days=day.weekday())


def _build_buckets(
    summaries: Iterable[RunSummary],
    first_day: date,
    last_day: date,
    granularity: TrendGranularity,
) -> tuple[TrendBucket, ...]:
    grouped: dict[date, list[RunSummary]] = defaultdict(list)
    for summary in summaries:
        day = summary.occurred_at.astimezone(UTC).date()
        grouped[_bucket_start(day, granularity)].append(summary)

    first_bucket = _bucket_start(first_day, granularity)
    last_bucket = _bucket_start(last_day, granularity)
    increment = timedelta(days=1 if granularity == "day" else 7)
    period_length = timedelta(days=1 if granularity == "day" else 7)
    buckets: list[TrendBucket] = []
    current = first_bucket
    while current <= last_bucket:
        period_end = current + period_length - timedelta(days=1)
        buckets.append(
            TrendBucket(
                period_start=current,
                period_end=period_end,
                metrics=_calculate_metrics(grouped.get(current, ())),
            )
        )
        current += increment
    return tuple(buckets)
