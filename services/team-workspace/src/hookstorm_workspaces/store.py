""""Local SQLite repository for the isolated Team workspace prototype.

This module is not a hosted API, identity provider, or production authorization boundary.
Callers must supply an already-authenticated opaque user ID. No customer payloads, response
bodies, HTTP headers, credentials, email addresses, or external URLs are accepted or stored.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import RLock
from typing import Any

from .models import (
    AuditEvent,
    CreatedInvitation,
    Invitation,
    Membership,
    Project,
    RunStatus,
    RunSummary,
    Workspace,
    WorkspaceRole,
    WorkspaceStatus,
    validate_aware_datetime,
    validate_display_name,
    validate_identifier,
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS workspaces (
    workspace_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'archived')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    archived_at TEXT
);

CREATE TABLE IF NOT EXISTS memberships (
    workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE RESTRICT,
    user_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('owner', 'admin', 'member', 'viewer')),
    joined_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, user_id)
);

CREATE TABLE IF NOT EXISTS invitations (
    invitation_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE RESTRICT,
    token_sha256 TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL CHECK (role IN ('admin', 'member', 'viewer')),
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    accepted_by TEXT,
    accepted_at TEXT,
    revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS projects (
    project_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    archived_at TEXT,
    UNIQUE (workspace_id, name),
    UNIQUE (project_id, workspace_id)
);

CREATE TABLE IF NOT EXISTS run_summaries (
    run_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE RESTRICT,
    project_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('succeeded', 'failed', 'aborted')),
    occurred_at TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    scenario_count INTEGER NOT NULL CHECK (scenario_count BETWEEN 0 AND 1000000),
    passed_count INTEGER NOT NULL CHECK (passed_count BETWEEN 0 AND scenario_count),
    failed_count INTEGER NOT NULL CHECK (failed_count BETWEEN 0 AND scenario_count),
    duration_ms INTEGER NOT NULL CHECK (duration_ms BETWEEN 0 AND 604800000),
    evidence_refs_json TEXT NOT NULL,
    FOREIGN KEY (project_id, workspace_id)
        REFERENCES projects(project_id, workspace_id) ON DELETE RESTRICT,
    CHECK (passed_count + failed_count <= scenario_count)
);

CREATE TABLE IF NOT EXISTS audit_events (
    event_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE RESTRICT,
    actor_user_id TEXT NOT NULL,
    action TEXT NOT NULL,
    subject_type TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    metadata_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_memberships_user ON memberships(user_id, workspace_id);
CREATE INDEX IF NOT EXISTS idx_invitations_workspace ON invitations(workspace_id, created_at);
CREATE INDEX IF NOT EXISTS idx_projects_workspace ON projects(workspace_id, archived_at);
CREATE INDEX IF NOT EXISTS idx_runs_workspace_time ON run_summaries(workspace_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_runs_project_time ON run_summaries(project_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_workspace_time ON audit_events(workspace_id, occurred_at DESC);

CREATE TRIGGER IF NOT EXISTS audit_events_no_update
BEFORE UPDATE ON audit_events
BEGIN
    SELECT RAISE(ABORT, 'audit events are append-only');
END;

CREATE TRIGGER IF NOT EXISTS audit_events_no_delete
BEFORE DELETE ON audit_events
BEGIN
    SELECT RAISE(ABORT, 'audit events are append-only');
END;
"""


class SQLiteWorkspaceStore:
    """A single-process local prototype with workspace-scoped authorization checks.

    The store is intentionally independent from HookStorm's Community history database and
    loopback UI server. It is not suitable for network exposure or multi-tenant production use.
    """

    MIN_INVITATION_TTL = timedelta(minutes=5)
    MAX_INVITATION_TTL = timedelta(days=30)
    MAX_RUN_DURATION_MS = 7 * 24 * 60 * 60 * 1000
    MAX_EVIDENCE_REFS = 20

    def __init__(self, database_path: str | Path = ":memory:") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        self._closed = False
        self._connection = sqlite3.connect(
            self.database_path,
            timeout=5.0,
            isolation_level=None,
            check_same_thread=False,
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA busy_timeout = 5000")
        self._connection.executescript(_SCHEMA)
        if os.name == "posix" and self.database_path != ":memory:":
            Path(self.database_path).chmod(0o600)

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._connection.close()
                self._closed = True

    def __enter__(self) -> SQLiteWorkspaceStore:
        self._ensure_open()
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._ensure_open()
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                yield self._connection
            except BaseException:
                self._connection.execute("ROLLBACK")
                raise
            else:
                self._connection.execute("COMMIT")

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("workspace store is closed")

    def create_workspace(
        self,
        owner_user_id: str,
        name: str,
        *,
        now: datetime | None = None,
    ) -> Workspace:
        owner_user_id = validate_identifier("owner_user_id", owner_user_id)
        name = validate_display_name("workspace name", name)
        instant = _utc_now(now)
        workspace_id = f"ws_{uuid.uuid4().hex}"
        with self._transaction() as connection:
            connection.execute(
                """
                INSERT INTO workspaces (
                    workspace_id, name, status, created_at, updated_at, archived_at
                ) VALUES (?, ?, 'active', ?, ?, NULL)
                """,
                (workspace_id, name, _dump_datetime(instant), _dump_datetime(instant)),
            )
            connection.execute(
                """
                INSERT INTO memberships (workspace_id, user_id, role, joined_at)
                VALUES (?, ?, 'owner', ?)
                """,
                (workspace_id, owner_user_id, _dump_datetime(instant)),
            )
            self._append_audit(
                connection,
                workspace_id,
                owner_user_id,
                "workspace.created",
                "workspace",
                workspace_id,
                instant,
            )
            row = connection.execute(
                "SELECT * FROM workspaces WHERE workspace_id = ?", (workspace_id,)
            ).fetchone()
        return _workspace_from_row(row)

    def get_workspace(self, workspace_id: str, actor_user_id: str) -> Workspace:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        with self._lock:
            self._ensure_open()
            row, _ = self._require_workspace(
                self._connection, workspace_id, actor_user_id
            )
            return _workspace_from_row(row)

    def rename_workspace(
        self,
        workspace_id: str,
        actor_user_id: str,
        name: str,
        *,
        now: datetime | None = None,
    ) -> Workspace:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        name = validate_display_name("workspace name", name)
        instant = _utc_now(now)
        with self._transaction() as connection:
            row, role = self._require_workspace(connection, workspace_id, actor_user_id)
            self._require_active(row)
            self._require_role(role, {WorkspaceRole.OWNER, WorkspaceRole.ADMIN})
            connection.execute(
                "UPDATE workspaces SET name = ?, updated_at = ? WHERE workspace_id = ?",
                (name, _dump_datetime(instant), workspace_id),
            )
            self._append_audit(
                connection,
                workspace_id,
                actor_user_id,
                "workspace.renamed",
                "workspace",
                workspace_id,
                instant,
                {"name": name},
            )
            updated = connection.execute(
                "SELECT * FROM workspaces WHERE workspace_id = ?", (workspace_id,)
            ).fetchone()
        return _workspace_from_row(updated)

    def archive_workspace(
        self,
        workspace_id: str,
        actor_user_id: str,
        *,
        now: datetime | None = None,
    ) -> Workspace:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        instant = _utc_now(now)
        with self._transaction() as connection:
            row, role = self._require_workspace(connection, workspace_id, actor_user_id)
            self._require_active(row)
            self._require_role(role, {WorkspaceRole.OWNER})
            connection.execute(
                """
                UPDATE workspaces
                SET status = 'archived', updated_at = ?, archived_at = ?
                WHERE workspace_id = ?
                """,
                (_dump_datetime(instant), _dump_datetime(instant), workspace_id),
            )
            self._append_audit(
                connection,
                workspace_id,
                actor_user_id,
                "workspace.archived",
                "workspace",
                workspace_id,
                instant,
            )
            archived = connection.execute(
                "SELECT * FROM workspaces WHERE workspace_id = ?", (workspace_id,)
            ).fetchone()
        return _workspace_from_row(archived)

    def create_invitation(
        self,
        workspace_id: str,
        actor_user_id: str,
        role: WorkspaceRole | str,
        *,
        ttl: timedelta = timedelta(days=7),
        now: datetime | None = None,
    ) -> CreatedInvitation:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        invited_role = _coerce_role(role)
        if invited_role is WorkspaceRole.OWNER:
            raise ValueError("owner role cannot be granted by invitation")
        if not isinstance(ttl, timedelta) or not (
            self.MIN_INVITATION_TTL <= ttl <= self.MAX_INVITATION_TTL
        ):
            raise ValueError("invitation ttl must be between 5 minutes and 30 days")
        instant = _utc_now(now)
        expires_at = instant + ttl
        invitation_id = f"inv_{uuid.uuid4().hex}"
        token = secrets.token_urlsafe(32)
        token_digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with self._transaction() as connection:
            workspace, actor_role = self._require_workspace(
                connection, workspace_id, actor_user_id
            )
            self._require_active(workspace)
            self._require_role(actor_role, {WorkspaceRole.OWNER, WorkspaceRole.ADMIN})
            if actor_role is WorkspaceRole.ADMIN and invited_role not in {
                WorkspaceRole.MEMBER,
                WorkspaceRole.VIEWER,
            }:
                raise PermissionError("admins may invite only members and viewers")
            connection.execute(
                """
                INSERT INTO invitations (
                    invitation_id, workspace_id, token_sha256, role, created_by,
                    created_at, expires_at, accepted_by, accepted_at, revoked_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL)
                """,
                (
                    invitation_id,
                    workspace_id,
                    token_digest,
                    invited_role.value,
                    actor_user_id,
                    _dump_datetime(instant),
                    _dump_datetime(expires_at),
                ),
            )
            self._append_audit(
                connection,
                workspace_id,
                actor_user_id,
                "invitation.created",
                "invitation",
                invitation_id,
                instant,
                {"role": invited_role.value},
            )
            row = connection.execute(
                "SELECT * FROM invitations WHERE invitation_id = ?", (invitation_id,)
            ).fetchone()
        return CreatedInvitation(_invitation_from_row(row), token)

    def accept_invitation(
        self,
        token: str,
        user_id: str,
        *,
        now: datetime | None = None,
    ) -> Membership:
        token = validate_identifier("invitation token", token, max_length=128)
        user_id = validate_identifier("user_id", user_id)
        instant = _utc_now(now)
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with self._transaction() as connection:
            invitation = connection.execute(
                "SELECT * FROM invitations WHERE token_sha256 = ?", (digest,)
            ).fetchone()
            if invitation is None:
                raise ValueError("invitation is invalid, expired, used, or revoked")
            if (
                invitation["accepted_at"] is not None
                or invitation["revoked_at"] is not None
                or instant >= _load_datetime(invitation["expires_at"])
            ):
                raise ValueError("invitation is invalid, expired, used, or revoked")
            workspace, _ = self._require_workspace_ownerless(
                connection, invitation["workspace_id"]
            )
            if workspace["status"] != WorkspaceStatus.ACTIVE.value:
                raise ValueError("invitation is invalid, expired, used, or revoked")
            existing = connection.execute(
                """
                SELECT 1 FROM memberships
                WHERE workspace_id = ? AND user_id = ?
                """,
                (invitation["workspace_id"], user_id),
            ).fetchone()
            if existing is not None:
                raise ValueError("user is already a workspace member")
            connection.execute(
                """
                INSERT INTO memberships (workspace_id, user_id, role, joined_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    invitation["workspace_id"],
                    user_id,
                    invitation["role"],
                    _dump_datetime(instant),
                ),
            )
            connection.execute(
                "UPDATE invitations SET accepted_by = ?, accepted_at = ? WHERE invitation_id = ?",
                (user_id, _dump_datetime(instant), invitation["invitation_id"]),
            )
            self._append_audit(
                connection,
                invitation["workspace_id"],
                user_id,
                "invitation.accepted",
                "invitation",
                invitation["invitation_id"],
                instant,
                {"role": invitation["role"]},
            )
            row = connection.execute(
                """
                SELECT * FROM memberships WHERE workspace_id = ? AND user_id = ?
                """,
                (invitation["workspace_id"], user_id),
            ).fetchone()
        return _membership_from_row(row)

    def revoke_invitation(
        self,
        workspace_id: str,
        invitation_id: str,
        actor_user_id: str,
        *,
        now: datetime | None = None,
    ) -> None:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        invitation_id = validate_identifier("invitation_id", invitation_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        instant = _utc_now(now)
        with self._transaction() as connection:
            workspace, actor_role = self._require_workspace(
                connection, workspace_id, actor_user_id
            )
            self._require_active(workspace)
            self._require_role(actor_role, {WorkspaceRole.OWNER, WorkspaceRole.ADMIN})
            invitation = connection.execute(
                """
                SELECT * FROM invitations
                WHERE workspace_id = ? AND invitation_id = ?
                """,
                (workspace_id, invitation_id),
            ).fetchone()
            if invitation is None:
                raise ValueError("invitation is unavailable")
            if (
                invitation["accepted_at"] is not None
                or invitation["revoked_at"] is not None
                or instant >= _load_datetime(invitation["expires_at"])
            ):
                raise ValueError("invitation is unavailable")
            if (
                actor_role is WorkspaceRole.ADMIN
                and invitation["role"] not in {WorkspaceRole.MEMBER.value, WorkspaceRole.VIEWER.value}
            ):
                raise PermissionError("admins may revoke only member and viewer invitations")
            connection.execute(
                "UPDATE invitations SET revoked_at = ? WHERE invitation_id = ?",
                (_dump_datetime(instant), invitation_id),
            )
            self._append_audit(
                connection,
                workspace_id,
                actor_user_id,
                "invitation.revoked",
                "invitation",
                invitation_id,
                instant,
            )

    def change_member_role(
        self,
        workspace_id: str,
        target_user_id: str,
        actor_user_id: str,
        role: WorkspaceRole | str,
        *,
        now: datetime | None = None,
    ) -> Membership:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        target_user_id = validate_identifier("target_user_id", target_user_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        new_role = _coerce_role(role)
        if new_role is WorkspaceRole.OWNER:
            raise ValueError("owner transfer is not part of this prototype")
        instant = _utc_now(now)
        with self._transaction() as connection:
            workspace, actor_role = self._require_workspace(
                connection, workspace_id, actor_user_id
            )
            self._require_active(workspace)
            self._require_role(actor_role, {WorkspaceRole.OWNER})
            target = connection.execute(
                """
                SELECT * FROM memberships WHERE workspace_id = ? AND user_id = ?
                """,
                (workspace_id, target_user_id),
            ).fetchone()
            if target is None:
                raise ValueError("target user is not a workspace member")
            old_role = WorkspaceRole(target["role"])
            if old_role is WorkspaceRole.OWNER:
                raise ValueError("the workspace owner cannot be changed through role assignment")
            if old_role is new_role:
                return _membership_from_row(target)
            connection.execute(
                """
                UPDATE memberships SET role = ?
                WHERE workspace_id = ? AND user_id = ?
                """,
                (new_role.value, workspace_id, target_user_id),
            )
            self._append_audit(
                connection,
                workspace_id,
                actor_user_id,
                "membership.role_changed",
                "membership",
                target_user_id,
                instant,
                {"from": old_role.value, "to": new_role.value},
            )
            updated = connection.execute(
                """
                SELECT * FROM memberships WHERE workspace_id = ? AND user_id = ?
                """,
                (workspace_id, target_user_id),
            ).fetchone()
        return _membership_from_row(updated)

    def remove_member(
        self,
        workspace_id: str,
        target_user_id: str,
        actor_user_id: str,
        *,
        now: datetime | None = None,
    ) -> None:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        target_user_id = validate_identifier("target_user_id", target_user_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        instant = _utc_now(now)
        with self._transaction() as connection:
            workspace, actor_role = self._require_workspace(
                connection, workspace_id, actor_user_id
            )
            self._require_active(workspace)
            self._require_role(actor_role, {WorkspaceRole.OWNER, WorkspaceRole.ADMIN})
            target = connection.execute(
                """
                SELECT role FROM memberships WHERE workspace_id = ? AND user_id = ?
                """,
                (workspace_id, target_user_id),
            ).fetchone()
            if target is None:
                raise ValueError("target user is not a workspace member")
            target_role = WorkspaceRole(target["role"])
            if target_role is WorkspaceRole.OWNER:
                raise ValueError("the workspace owner cannot be removed")
            if actor_role is WorkspaceRole.ADMIN and target_role not in {
                WorkspaceRole.MEMBER,
                WorkspaceRole.VIEWER,
            }:
                raise PermissionError("admins may remove only members and viewers")
            connection.execute(
                "DELETE FROM memberships WHERE workspace_id = ? AND user_id = ?",
                (workspace_id, target_user_id),
            )
            self._append_audit(
                connection,
                workspace_id,
                actor_user_id,
                "membership.removed",
                "membership",
                target_user_id,
                instant,
                {"role": target_role.value},
            )

    def list_members(self, workspace_id: str, actor_user_id: str) -> tuple[Membership, ...]:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        with self._lock:
            self._ensure_open()
            self._require_workspace(self._connection, workspace_id, actor_user_id)
            rows = self._connection.execute(
                """
                SELECT * FROM memberships
                WHERE workspace_id = ? ORDER BY joined_at, user_id
                """,
                (workspace_id,),
            ).fetchall()
        return tuple(_membership_from_row(row) for row in rows)

    def seat_count(self, workspace_id: str, actor_user_id: str) -> int:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        with self._lock:
            self._ensure_open()
            _, role = self._require_workspace(
                self._connection, workspace_id, actor_user_id
            )
            self._require_role(role, {WorkspaceRole.OWNER, WorkspaceRole.ADMIN})
            row = self._connection.execute(
                "SELECT COUNT(*) AS count FROM memberships WHERE workspace_id = ?",
                (workspace_id,),
            ).fetchone()
        return int(row["count"])

    def register_project(
        self,
        workspace_id: str,
        actor_user_id: str,
        name: str,
        *,
        now: datetime | None = None,
    ) -> Project:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        name = validate_display_name("project name", name)
        instant = _utc_now(now)
        project_id = f"prj_{uuid.uuid4().hex}"
        with self._transaction() as connection:
            workspace, role = self._require_workspace(
                connection, workspace_id, actor_user_id
            )
            self._require_active(workspace)
            self._require_role(
                role, {WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.MEMBER}
            )
            connection.execute(
                """
                INSERT INTO projects (
                    project_id, workspace_id, name, created_by,
                    created_at, updated_at, archived_at
                ) VALUES (?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    project_id,
                    workspace_id,
                    name,
                    actor_user_id,
                    _dump_datetime(instant),
                    _dump_datetime(instant),
                ),
            )
            self._append_audit(
                connection,
                workspace_id,
                actor_user_id,
                "project.registered",
                "project",
                project_id,
                instant,
                {"name": name},
            )
            row = connection.execute(
                "SELECT * FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
        return _project_from_row(row)

    def rename_project(
        self,
        workspace_id: str,
        project_id: str,
        actor_user_id: str,
        name: str,
        *,
        now: datetime | None = None,
    ) -> Project:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        project_id = validate_identifier("project_id", project_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        name = validate_display_name("project name", name)
        instant = _utc_now(now)
        with self._transaction() as connection:
            workspace, role = self._require_workspace(
                connection, workspace_id, actor_user_id
            )
            self._require_active(workspace)
            self._require_role(role, {WorkspaceRole.OWNER, WorkspaceRole.ADMIN})
            project = self._require_project(connection, workspace_id, project_id)
            if project["archived_at"] is not None:
                raise ValueError("archived projects cannot be renamed")
            connection.execute(
                """
                UPDATE projects SET name = ?, updated_at = ?
                WHERE workspace_id = ? AND project_id = ?
                """,
                (name, _dump_datetime(instant), workspace_id, project_id),
            )
            self._append_audit(
                connection,
                workspace_id,
                actor_user_id,
                "project.renamed",
                "project",
                project_id,
                instant,
                {"name": name},
            )
            updated = connection.execute(
                "SELECT * FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
        return _project_from_row(updated)

    def archive_project(
        self,
        workspace_id: str,
        project_id: str,
        actor_user_id: str,
        *,
        now: datetime | None = None,
    ) -> Project:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        project_id = validate_identifier("project_id", project_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        instant = _utc_now(now)
        with self._transaction() as connection:
            workspace, role = self._require_workspace(
                connection, workspace_id, actor_user_id
            )
            self._require_active(workspace)
            self._require_role(role, {WorkspaceRole.OWNER, WorkspaceRole.ADMIN})
            project = self._require_project(connection, workspace_id, project_id)
            if project["archived_at"] is None:
                connection.execute(
                    """
                    UPDATE projects SET archived_at = ?, updated_at = ?
                    WHERE project_id = ? AND workspace_id = ?
                    """,
                    (
                        _dump_datetime(instant),
                        _dump_datetime(instant),
                        project_id,
                        workspace_id,
                    ),
                )
                self._append_audit(
                    connection,
                    workspace_id,
                    actor_user_id,
                    "project.archived",
                    "project",
                    project_id,
                    instant,
                )
            archived = connection.execute(
                "SELECT * FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
        return _project_from_row(archived)

    def list_projects(
        self,
        workspace_id: str,
        actor_user_id: str,
        *,
        include_archived: bool = False,
    ) -> tuple[Project, ...]:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        with self._lock:
            self._ensure_open()
            self._require_workspace(self._connection, workspace_id, actor_user_id)
            if include_archived:
                rows = self._connection.execute(
                    "SELECT * FROM projects WHERE workspace_id = ? ORDER BY name",
                    (workspace_id,),
                ).fetchall()
            else:
                rows = self._connection.execute(
                    """
                    SELECT * FROM projects
                    WHERE workspace_id = ? AND archived_at IS NULL
                    ORDER BY name
                    """,
                    (workspace_id,),
                ).fetchall()
        return tuple(_project_from_row(row) for row in rows)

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
        workspace_id = validate_identifier("workspace_id", workspace_id)
        project_id = validate_identifier("project_id", project_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        run_id = validate_identifier("run_id", run_id)
        run_status = _coerce_run_status(status)
        occurred = _utc_now(occurred_at)
        recorded = _utc_now(recorded_at)
        _validate_metric("scenario_count", scenario_count, 0, 1_000_000)
        _validate_metric("passed_count", passed_count, 0, scenario_count)
        _validate_metric("failed_count", failed_count, 0, scenario_count)
        _validate_metric("duration_ms", duration_ms, 0, self.MAX_RUN_DURATION_MS)
        if passed_count + failed_count > scenario_count:
            raise ValueError("passed_count + failed_count cannot exceed scenario_count")
        if run_status is RunStatus.SUCCEEDED and (
            failed_count != 0 or passed_count != scenario_count
        ):
            raise ValueError("a succeeded run must have all scenarios passed")
        if run_status is RunStatus.FAILED and failed_count == 0:
            raise ValueError("a failed run must include at least one failed scenario")
        if not isinstance(evidence_refs, Sequence) or isinstance(evidence_refs, (str, bytes)):
            raise ValueError("evidence_refs must be a sequence of opaque identifiers")
        if len(evidence_refs) > self.MAX_EVIDENCE_REFS:
            raise ValueError("evidence_refs must contain at most 20 unique identifiers")
        refs = tuple(
            validate_identifier("evidence reference", item, max_length=128)
            for item in evidence_refs
        )
        if len(set(refs)) != len(refs):
            raise ValueError("evidence_refs must contain at most 20 unique identifiers")
        refs_json = json.dumps(refs, separators=(",", ":"))
        with self._transaction() as connection:
            workspace, role = self._require_workspace(
                connection, workspace_id, actor_user_id
            )
            self._require_active(workspace)
            self._require_role(
                role, {WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.MEMBER}
            )
            project = self._require_project(connection, workspace_id, project_id)
            if project["archived_at"] is not None:
                raise ValueError("cannot record a run for an archived project")
            connection.execute(
                """
                INSERT INTO run_summaries (
                    run_id, workspace_id, project_id, status, occurred_at, recorded_at,
                    scenario_count, passed_count, failed_count, duration_ms, evidence_refs_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    workspace_id,
                    project_id,
                    run_status.value,
                    _dump_datetime(occurred),
                    _dump_datetime(recorded),
                    scenario_count,
                    passed_count,
                    failed_count,
                    duration_ms,
                    refs_json,
                ),
            )
            self._append_audit(
                connection,
                workspace_id,
                actor_user_id,
                "run_summary.recorded",
                "run_summary",
                run_id,
                recorded,
                {"status": run_status.value},
            )
            row = connection.execute(
                "SELECT * FROM run_summaries WHERE run_id = ?", (run_id,)
            ).fetchone()
        return _run_summary_from_row(row)

    def list_run_summaries(
        self,
        workspace_id: str,
        actor_user_id: str,
        *,
        project_id: str | None = None,
        limit: int = 100,
    ) -> tuple[RunSummary, ...]:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer between 1 and 500")
        if project_id is not None:
            project_id = validate_identifier("project_id", project_id)
        with self._lock:
            self._ensure_open()
            self._require_workspace(self._connection, workspace_id, actor_user_id)
            if project_id is None:
                rows = self._connection.execute(
                    """
                    SELECT * FROM run_summaries
                    WHERE workspace_id = ?
                    ORDER BY occurred_at DESC, run_id DESC LIMIT ?
                    """,
                    (workspace_id, limit),
                ).fetchall()
            else:
                self._require_project(self._connection, workspace_id, project_id)
                rows = self._connection.execute(
                    """
                    SELECT * FROM run_summaries
                    WHERE workspace_id = ? AND project_id = ?
                    ORDER BY occurred_at DESC, run_id DESC LIMIT ?
                    """,
                    (workspace_id, project_id, limit),
                ).fetchall()
        return tuple(_run_summary_from_row(row) for row in rows)

    def list_audit_events(
        self,
        workspace_id: str,
        actor_user_id: str,
        *,
        limit: int = 100,
    ) -> tuple[AuditEvent, ...]:
        workspace_id = validate_identifier("workspace_id", workspace_id)
        actor_user_id = validate_identifier("actor_user_id", actor_user_id)
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer between 1 and 500")
        with self._lock:
            self._ensure_open()
            _, role = self._require_workspace(
                self._connection, workspace_id, actor_user_id
            )
            self._require_role(role, {WorkspaceRole.OWNER, WorkspaceRole.ADMIN})
            rows = self._connection.execute(
                """
                SELECT * FROM audit_events WHERE workspace_id = ?
                ORDER BY occurred_at DESC, event_id DESC LIMIT ?
                """,
                (workspace_id, limit),
            ).fetchall()
        return tuple(_audit_event_from_row(row) for row in rows)

    def _require_workspace(
        self,
        connection: sqlite3.Connection,
        workspace_id: str,
        user_id: str,
    ) -> tuple[sqlite3.Row, WorkspaceRole]:
        workspace = connection.execute(
            "SELECT * FROM workspaces WHERE workspace_id = ?", (workspace_id,)
        ).fetchone()
        if workspace is None:
            raise PermissionError("workspace not found or access denied")
        membership = connection.execute(
            """
            SELECT role FROM memberships WHERE workspace_id = ? AND user_id = ?
            """,
            (workspace_id, user_id),
        ).fetchone()
        if membership is None:
            raise PermissionError("workspace not found or access denied")
        return workspace, WorkspaceRole(membership["role"])

    def _require_workspace_ownerless(
        self,
        connection: sqlite3.Connection,
        workspace_id: str,
    ) -> tuple[sqlite3.Row, None]:
        workspace = connection.execute(
            "SELECT * FROM workspaces WHERE workspace_id = ?", (workspace_id,)
        ).fetchone()
        if workspace is None:
            raise ValueError("invitation is invalid, expired, used, or revoked")
        return workspace, None

    def _require_project(
        self,
        connection: sqlite3.Connection,
        workspace_id: str,
        project_id: str,
    ) -> sqlite3.Row:
        project = connection.execute(
            """
            SELECT * FROM projects WHERE workspace_id = ? AND project_id = ?
            """,
            (workspace_id, project_id),
        ).fetchone()
        if project is None:
            raise PermissionError("project not found in this workspace or access denied")
        return project

    @staticmethod
    def _require_active(workspace: sqlite3.Row) -> None:
        if workspace["status"] != WorkspaceStatus.ACTIVE.value:
            raise ValueError("workspace is archived")

    @staticmethod
    def _require_role(actual: WorkspaceRole, allowed: set[WorkspaceRole]) -> None:
        if actual not in allowed:
            raise PermissionError("role does not permit this operation")

    @staticmethod
    def _append_audit(
        connection: sqlite3.Connection,
        workspace_id: str,
        actor_user_id: str,
        action: str,
        subject_type: str,
        subject_id: str,
        occurred_at: datetime,
        metadata: dict[str, str] | None = None,
    ) -> None:
        safe_metadata = metadata or {}
        metadata_json = json.dumps(safe_metadata, sort_keys=True, separators=(",", ":"))
        connection.execute(
            """
            INSERT INTO audit_events (
                event_id, workspace_id, actor_user_id, action, subject_type,
                subject_id, occurred_at, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"aud_{uuid.uuid4().hex}",
                workspace_id,
                actor_user_id,
                action,
                subject_type,
                subject_id,
                _dump_datetime(occurred_at),
                metadata_json,
            ),
        )


def _validate_metric(name: str, value: int, minimum: int, maximum: int) -> None:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer between {minimum} and {maximum}")


def _coerce_role(value: WorkspaceRole | str) -> WorkspaceRole:
    try:
        return WorkspaceRole(value)
    except (TypeError, ValueError) as error:
        raise ValueError("unknown workspace role") from error


def _coerce_run_status(value: RunStatus | str) -> RunStatus:
    try:
        return RunStatus(value)
    except (TypeError, ValueError) as error:
        raise ValueError("unknown run status") from error


def _utc_now(value: datetime | None) -> datetime:
    instant = validate_aware_datetime("timestamp", value or datetime.now(UTC))
    return instant.astimezone(UTC)


def _dump_datetime(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def _load_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(UTC)


def _workspace_from_row(row: sqlite3.Row) -> Workspace:
    return Workspace(
        workspace_id=row["workspace_id"],
        name=row["name"],
        status=WorkspaceStatus(row["status"]),
        created_at=_load_datetime(row["created_at"]),
        updated_at=_load_datetime(row["updated_at"]),
        archived_at=_load_datetime(row["archived_at"]) if row["archived_at"] else None,
    )


def _membership_from_row(row: sqlite3.Row) -> Membership:
    return Membership(
        workspace_id=row["workspace_id"],
        user_id=row["user_id"],
        role=WorkspaceRole(row["role"]),
        joined_at=_load_datetime(row["joined_at"]),
    )


def _invitation_from_row(row: sqlite3.Row) -> Invitation:
    return Invitation(
        invitation_id=row["invitation_id"],
        workspace_id=row["workspace_id"],
        role=WorkspaceRole(row["role"]),
        created_by=row["created_by"],
        created_at=_load_datetime(row["created_at"]),
        expires_at=_load_datetime(row["expires_at"]),
        accepted_by=row["accepted_by"],
        accepted_at=_load_datetime(row["accepted_at"]) if row["accepted_at"] else None,
        revoked_at=_load_datetime(row["revoked_at"]) if row["revoked_at"] else None,
    )


def _project_from_row(row: sqlite3.Row) -> Project:
    return Project(
        project_id=row["project_id"],
        workspace_id=row["workspace_id"],
        name=row["name"],
        created_by=row["created_by"],
        created_at=_load_datetime(row["created_at"]),
        updated_at=_load_datetime(row["updated_at"]),
        archived_at=_load_datetime(row["archived_at"]) if row["archived_at"] else None,
    )


def _run_summary_from_row(row: sqlite3.Row) -> RunSummary:
    return RunSummary(
        run_id=row["run_id"],
        workspace_id=row["workspace_id"],
        project_id=row["project_id"],
        status=RunStatus(row["status"]),
        occurred_at=_load_datetime(row["occurred_at"]),
        recorded_at=_load_datetime(row["recorded_at"]),
        scenario_count=row["scenario_count"],
        passed_count=row["passed_count"],
        failed_count=row["failed_count"],
        duration_ms=row["duration_ms"],
        evidence_refs=tuple(json.loads(row["evidence_refs_json"])),
    )


def _audit_event_from_row(row: sqlite3.Row) -> AuditEvent:
    data: dict[str, Any] = json.loads(row["metadata_json"])
    metadata = tuple(sorted((str(key), str(value)) for key, value in data.items()))
    return AuditEvent(
        event_id=row["event_id"],
        workspace_id=row["workspace_id"],
        actor_user_id=row["actor_user_id"],
        action=row["action"],
        subject_type=row["subject_type"],
        subject_id=row["subject_id"],
        occurred_at=_load_datetime(row["occurred_at"]),
        metadata=metadata,
    )
