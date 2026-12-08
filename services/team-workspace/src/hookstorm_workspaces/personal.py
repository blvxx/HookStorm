"""Feature-gated private workspace facade for the proposed Pro tier.

This is local prototype composition only. It is not a production authentication,
authorization, tenant-isolation, or hosted-service boundary.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from .access import EntitlementDenied, FeatureChecker
from .models import (
    Project,
    RunStatus,
    RunSummary,
    Workspace,
    WorkspaceRole,
)
from .store import SQLiteWorkspaceStore


class PersonalWorkspaceDenied(PermissionError):
    """Raised when a workspace is not strictly private to its sole owner."""

    def __init__(self, workspace_id: str) -> None:
        self.workspace_id = workspace_id
        super().__init__(
            "Personal workspace access requires exactly one membership: its owner"
        )


class EntitledPersonalWorkspaceStore:
    """Expose only private workspace, project, and personal run-summary operations.

    Each operation requires the `personal_workspace` entitlement. Workspace-scoped
    operations additionally verify that the caller is the sole owner. Team member,
    invitation, role, seat-count, and administrative-audit operations are deliberately
    not exposed by this facade.

    The low-level SQLite repository remains directly callable by local Python code.
    This facade is therefore an application prototype, not a production security boundary.
    """

    def __init__(
        self,
        store: SQLiteWorkspaceStore,
        feature_checker: FeatureChecker,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not callable(getattr(feature_checker, "has_feature", None)):
            raise TypeError("feature_checker must provide has_feature(feature, *, now=None)")
        self._store = store
        self._feature_checker = feature_checker
        self._clock = clock or (lambda: datetime.now(UTC))

    def _require_feature(self, now: datetime | None = None) -> None:
        current_time = self._clock() if now is None else now
        if self._feature_checker.has_feature("personal_workspace", now=current_time) is not True:
            raise EntitlementDenied("personal_workspace")

    def _require_private_owner(self, workspace_id: str, actor_user_id: str) -> Workspace:
        workspace = self._store.get_workspace(workspace_id, actor_user_id)
        members = self._store.list_members(workspace_id, actor_user_id)
        if (
            len(members) != 1
            or members[0].user_id != actor_user_id
            or members[0].role is not WorkspaceRole.OWNER
        ):
            raise PersonalWorkspaceDenied(workspace_id)
        return workspace

    def create_workspace(
        self,
        owner_user_id: str,
        name: str,
        *,
        now: datetime | None = None,
    ) -> Workspace:
        self._require_feature(now)
        return self._store.create_workspace(owner_user_id, name, now=now)

    def get_workspace(self, workspace_id: str, actor_user_id: str) -> Workspace:
        self._require_feature()
        return self._require_private_owner(workspace_id, actor_user_id)

    def rename_workspace(
        self,
        workspace_id: str,
        actor_user_id: str,
        name: str,
        *,
        now: datetime | None = None,
    ) -> Workspace:
        self._require_feature(now)
        self._require_private_owner(workspace_id, actor_user_id)
        return self._store.rename_workspace(workspace_id, actor_user_id, name, now=now)

    def archive_workspace(
        self,
        workspace_id: str,
        actor_user_id: str,
        *,
        now: datetime | None = None,
    ) -> Workspace:
        self._require_feature(now)
        self._require_private_owner(workspace_id, actor_user_id)
        return self._store.archive_workspace(workspace_id, actor_user_id, now=now)

    def register_project(
        self,
        workspace_id: str,
        actor_user_id: str,
        name: str,
        *,
        now: datetime | None = None,
    ) -> Project:
        self._require_feature(now)
        self._require_private_owner(workspace_id, actor_user_id)
        return self._store.register_project(
            workspace_id, actor_user_id, name, now=now
        )

    def rename_project(
        self,
        workspace_id: str,
        project_id: str,
        actor_user_id: str,
        name: str,
        *,
        now: datetime | None = None,
    ) -> Project:
        self._require_feature(now)
        self._require_private_owner(workspace_id, actor_user_id)
        return self._store.rename_project(
            workspace_id, project_id, actor_user_id, name, now=now
        )

    def archive_project(
        self,
        workspace_id: str,
        project_id: str,
        actor_user_id: str,
        *,
        now: datetime | None = None,
    ) -> Project:
        self._require_feature(now)
        self._require_private_owner(workspace_id, actor_user_id)
        return self._store.archive_project(
            workspace_id, project_id, actor_user_id, now=now
        )

    def list_projects(
        self,
        workspace_id: str,
        actor_user_id: str,
        *,
        include_archived: bool = False,
    ) -> tuple[Project, ...]:
        self._require_feature()
        self._require_private_owner(workspace_id, actor_user_id)
        return self._store.list_projects(
            workspace_id, actor_user_id, include_archived=include_archived
        )

    def record_run_summary(
        self,
        workspace_id: str,
        project_id: str,
        actor_user_id: str,
        run_id: str,
        status: RunStatus | str,
        *,
        occurred_at: datetime,
        scenario_count: int,
        passed_count: int,
        failed_count: int,
        duration_ms: int,
        evidence_refs: Sequence[str] = (),
        recorded_at: datetime | None = None,
    ) -> RunSummary:
        self._require_feature()
        self._require_private_owner(workspace_id, actor_user_id)
        return self._store.record_run_summary(
            workspace_id,
            project_id,
            actor_user_id,
            run_id,
            status,
            occurred_at=occurred_at,
            scenario_count=scenario_count,
            passed_count=passed_count,
            failed_count=failed_count,
            duration_ms=duration_ms,
            evidence_refs=evidence_refs,
            recorded_at=recorded_at,
        )

    def list_run_summaries(
        self,
        workspace_id: str,
        actor_user_id: str,
        *,
        project_id: str | None = None,
        limit: int = 100,
    ) -> tuple[RunSummary, ...]:
        self._require_feature()
        self._require_private_owner(workspace_id, actor_user_id)
        return self._store.list_run_summaries(
            workspace_id, actor_user_id, project_id=project_id, limit=limit
        )

    def close(self) -> None:
        """Close the underlying local repository."""
        self._store.close()

    def __enter__(self) -> EntitledPersonalWorkspaceStore:
        self._store.__enter__()
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self._store.__exit__(exc_type, exc, traceback)
