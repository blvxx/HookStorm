"""Immutable domain models for the local Team workspace prototype."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

_OPAQUE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\\Z")\n_EMAIL_RE = re.compile(r"\\b[^\\s@]+@[^\\s@]+\\.[^\\s@]+\\b")\n_URL_RE = re.compile(r"(?i)(?:https?://|www\\.)")\n_CONTROL_RE = re.compile(r"[\\x00-\\x1f\\x7f]")


class WorkspaceStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class WorkspaceRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"


class RunStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    ABORTED = "aborted"


@dataclass(frozen=True, slots=True)
class Workspace:
    workspace_id: str
    name: str
    status: WorkspaceStatus
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Membership:
    workspace_id: str
    user_id: str
    role: WorkspaceRole
    joined_at: datetime


@dataclass(frozen=True, slots=True)
class Invitation:
    invitation_id: str
    workspace_id: str
    role: WorkspaceRole
    created_by: str
    created_at: datetime
    expires_at: datetime
    accepted_by: str | None = None
    accepted_at: datetime | None = None
    revoked_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class CreatedInvitation:
    """The raw token is returned once and is never persisted by the store."""

    invitation: Invitation
    token: str


@dataclass(frozen=True, slots=True)
class Project:
    project_id: str
    workspace_id: str
    name: str
    created_by: str
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class RunSummary:
    """Allowlisted run metadata; deliberately has no payload, header, or response fields."""

    run_id: str
    workspace_id: str
    project_id: str
    status: RunStatus
    occurred_at: datetime
    recorded_at: datetime
    scenario_count: int
    passed_count: int
    failed_count: int
    duration_ms: int
    evidence_refs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AuditEvent:
    event_id: str
    workspace_id: str
    actor_user_id: str
    action: str
    subject_type: str
    subject_id: str
    occurred_at: datetime
    metadata: tuple[tuple[str, str], ...] = ()


def validate_identifier(name: str, value: str, *, max_length: int = 128) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty opaque identifier")
    if len(value) > max_length or not _OPAQUE_ID_RE.fullmatch(value):
        raise ValueError(f"{name} must use only letters, digits, dot, underscore or hyphen")
    return value


def validate_display_name(name: str, value: str, *, max_length: int = 100) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string")
    normalized = value.strip()
    if (
        not normalized
        or len(normalized) > max_length
        or _CONTROL_RE.search(normalized)
        or _EMAIL_RE.search(normalized)
        or _URL_RE.search(normalized)
    ):
        raise ValueError(
            f"{name} must contain 1 to {max_length} printable characters "
            "and must not contain an email address or URL"
        )
    return normalized


def validate_aware_datetime(name: str, value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value
