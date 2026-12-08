"""Feature-gated application facade for the local Team workspace prototype.

This facade composes a feature checker with the low-level SQLite repository. It is prototype
application behavior only; it is not a production authentication or authorization boundary.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from functools import wraps
from typing import Any, Protocol

from .store import SQLiteWorkspaceStore


class FeatureChecker(Protocol):
    """Structural contract implemented by the subscription-core feature checker."""

    def has_feature(self, feature: str, *, now: datetime | None = None) -> bool:
        """Return whether the requested paid feature is currently enabled."""


class EntitlementDenied(PermissionError):
    """Raised before a workspace operation when its paid feature is not enabled."""

    def __init__(self, feature: str) -> None:
        self.feature = feature
        super().__init__(f"Required feature is not enabled: {feature}")


_FEATURE_BY_OPERATION: dict[str, str] = {
    "create_workspace": "team_workspaces",
    "get_workspace": "team_workspaces",
    "rename_workspace": "team_workspaces",
    "archive_workspace": "team_workspaces",
    "create_invitation": "team_workspaces",
    "accept_invitation": "team_workspaces",
    "revoke_invitation": "team_workspaces",
    "change_member_role": "team_workspaces",
    "remove_member": "team_workspaces",
    "list_members": "team_workspaces",
    "seat_count": "team_workspaces",
    "register_project": "team_workspaces",
    "rename_project": "team_workspaces",
    "archive_project": "team_workspaces",
    "list_projects": "team_workspaces",
    "record_run_summary": "shared_run_history",
    "list_run_summaries": "shared_run_history",
    "list_audit_events": "team_workspaces",
}


class EntitledWorkspaceStore:
    """Apply subscription entitlements before forwarding workspace operations.

    Use this facade at the local application boundary instead of calling the raw repository.
    The raw SQLiteWorkspaceStore intentionally remains a domain/persistence primitive for tests
    and composition. Python callers can still access that primitive directly, so this is not a
    security boundary for real customers or an authenticated service.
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

    def __getattr__(self, name: str) -> Any:
        feature = _FEATURE_BY_OPERATION.get(name)
        if feature is None:
            raise AttributeError(f"{type(self).__name__!s} has no operation {name!r}")

        operation: Callable[..., Any] = getattr(self._store, name)

        @wraps(operation)
        def guarded(*args: Any, **kwargs: Any) -> Any:
            now = kwargs.get("now")
            if now is None:
                now = self._clock()
            if self._feature_checker.has_feature(feature, now=now) is not True:
                raise EntitlementDenied(feature)
            return operation(*args, **kwargs)

        return guarded

    def close(self) -> None:
        """Close the underlying local repository."""
        self._store.close()

    def __enter__(self) -> EntitledWorkspaceStore:
        self._store.__enter__()
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self._store.__exit__(exc_type, exc, traceback)
