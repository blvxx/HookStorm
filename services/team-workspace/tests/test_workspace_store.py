from __future__ import annotations

import sqlite3
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from hookstorm_workspaces import (
    RunStatus,
    SQLiteWorkspaceStore,
    WorkspaceRole,
    WorkspaceStatus,
)

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


class WorkspaceStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = SQLiteWorkspaceStore()
        self.workspace = self.store.create_workspace("user_owner", "Payments team", now=NOW)

    def tearDown(self) -> None:
        self.store.close()

    def add_member(self, user_id: str, role: WorkspaceRole = WorkspaceRole.MEMBER) -> None:
        created = self.store.create_invitation(
            self.workspace.workspace_id,
            "user_owner",
            role,
            now=NOW,
        )
        self.store.accept_invitation(
            created.token,
            user_id,
            now=NOW + timedelta(minutes=1),
        )

    def add_project(self):
        return self.store.register_project(
            self.workspace.workspace_id,
            "user_owner",
            "Webhook receiver",
            now=NOW,
        )

    def test_workspace_creation_assigns_exactly_one_owner(self) -> None:
        members = self.store.list_members(self.workspace.workspace_id, "user_owner")
        self.assertEqual(len(members), 1)
        self.assertEqual(members[0].role, WorkspaceRole.OWNER)
        self.assertEqual(self.workspace.status, WorkspaceStatus.ACTIVE)
        self.assertEqual(self.store.seat_count(self.workspace.workspace_id, "user_owner"), 1)

    def test_identifiers_and_display_names_reject_contact_and_location_data(self) -> None:
        with self.assertRaises(ValueError):
            self.store.create_workspace("owner@example.com", "Another team", now=NOW)
        with self.assertRaises(ValueError):
            self.store.create_workspace("user/with/path", "Another team", now=NOW)
        with self.assertRaises(ValueError):
            self.store.rename_workspace(
                self.workspace.workspace_id,
                "user_owner",
                "https://example.invalid/project",
                now=NOW,
            )
        with self.assertRaises(ValueError):
            self.store.rename_workspace(
                self.workspace.workspace_id,
                "user_owner",
                "owner@example.com",
                now=NOW,
            )

    def test_non_member_cannot_discover_workspace(self) -> None:
        with self.assertRaises(PermissionError):
            self.store.get_workspace(self.workspace.workspace_id, "outsider")

    def test_workspace_name_is_validated_and_renamed_by_admin(self) -> None:
        self.add_member("user_admin", WorkspaceRole.ADMIN)
        renamed = self.store.rename_workspace(
            self.workspace.workspace_id,
            "user_admin",
            "Platform engineering",
            now=NOW + timedelta(minutes=2),
        )
        self.assertEqual(renamed.name, "Platform engineering")
        with self.assertRaises(ValueError):
            self.store.rename_workspace(
                self.workspace.workspace_id,
                "user_admin",
                "  ",
                now=NOW,
            )

    def test_only_owner_can_archive_workspace(self) -> None:
        self.add_member("user_admin", WorkspaceRole.ADMIN)
        with self.assertRaises(PermissionError):
            self.store.archive_workspace(self.workspace.workspace_id, "user_admin", now=NOW)
        archived = self.store.archive_workspace(
            self.workspace.workspace_id,
            "user_owner",
            now=NOW + timedelta(minutes=2),
        )
        self.assertEqual(archived.status, WorkspaceStatus.ARCHIVED)
        with self.assertRaises(ValueError):
            self.store.register_project(
                self.workspace.workspace_id,
                "user_owner",
                "Another project",
                now=NOW + timedelta(minutes=3),
            )

    def test_invitation_token_is_hashed_and_single_use(self) -> None:
        created = self.store.create_invitation(
            self.workspace.workspace_id,
            "user_owner",
            WorkspaceRole.MEMBER,
            now=NOW,
        )
        row = self.store._connection.execute(
            "SELECT token_sha256 FROM invitations WHERE invitation_id = ?",
            (created.invitation.invitation_id,),
        ).fetchone()
        self.assertNotEqual(row["token_sha256"], created.token)
        self.assertEqual(len(row["token_sha256"]), 64)

        member = self.store.accept_invitation(
            created.token,
            "user_member",
            now=NOW + timedelta(minutes=1),
        )
        self.assertEqual(member.role, WorkspaceRole.MEMBER)
        with self.assertRaisesRegex(ValueError, "invalid, expired, used, or revoked"):
            self.store.accept_invitation(
                created.token,
                "another_user",
                now=NOW + timedelta(minutes=2),
            )

    def test_url_safe_tokens_may_start_with_underscore_or_hyphen(self) -> None:
        for index, token in enumerate(("_starts_with_underscore", "-starts-with-hyphen")):
            with patch("hookstorm_workspaces.store.secrets.token_urlsafe", return_value=token):
                created = self.store.create_invitation(
                    self.workspace.workspace_id,
                    "user_owner",
                    WorkspaceRole.MEMBER,
                    now=NOW,
                )
            member = self.store.accept_invitation(
                created.token,
                f"user_token_{index}",
                now=NOW + timedelta(minutes=1),
            )
            self.assertEqual(member.role, WorkspaceRole.MEMBER)

    def test_expired_invitation_is_rejected(self) -> None:
        created = self.store.create_invitation(
            self.workspace.workspace_id,
            "user_owner",
            WorkspaceRole.VIEWER,
            ttl=timedelta(minutes=5),
            now=NOW,
        )
        with self.assertRaisesRegex(ValueError, "invalid, expired, used, or revoked"):
            self.store.accept_invitation(
                created.token,
                "late_user",
                now=NOW + timedelta(minutes=5),
            )

    def test_revoked_invitation_cannot_be_accepted(self) -> None:
        created = self.store.create_invitation(
            self.workspace.workspace_id,
            "user_owner",
            WorkspaceRole.MEMBER,
            now=NOW,
        )
        self.store.revoke_invitation(
            self.workspace.workspace_id,
            created.invitation.invitation_id,
            "user_owner",
            now=NOW + timedelta(minutes=1),
        )
        with self.assertRaisesRegex(ValueError, "invalid, expired, used, or revoked"):
            self.store.accept_invitation(
                created.token,
                "revoked_user",
                now=NOW + timedelta(minutes=2),
            )

    def test_role_matrix_prevents_privilege_escalation(self) -> None:
        self.add_member("user_admin", WorkspaceRole.ADMIN)
        self.add_member("user_member", WorkspaceRole.MEMBER)
        self.add_member("user_viewer", WorkspaceRole.VIEWER)

        with self.assertRaises(PermissionError):
            self.store.create_invitation(
                self.workspace.workspace_id,
                "user_member",
                WorkspaceRole.VIEWER,
                now=NOW,
            )
        with self.assertRaises(PermissionError):
            self.store.create_invitation(
                self.workspace.workspace_id,
                "user_admin",
                WorkspaceRole.ADMIN,
                now=NOW,
            )
        with self.assertRaises(PermissionError):
            self.store.change_member_role(
                self.workspace.workspace_id,
                "user_member",
                "user_admin",
                WorkspaceRole.ADMIN,
                now=NOW,
            )
        with self.assertRaises(ValueError):
            self.store.change_member_role(
                self.workspace.workspace_id,
                "user_owner",
                "user_owner",
                WorkspaceRole.MEMBER,
                now=NOW,
            )
        with self.assertRaises(ValueError):
            self.store.change_member_role(
                self.workspace.workspace_id,
                "user_member",
                "user_owner",
                WorkspaceRole.OWNER,
                now=NOW,
            )

    def test_owner_can_change_roles_and_admin_can_remove_only_lower_roles(self) -> None:
        self.add_member("user_admin", WorkspaceRole.ADMIN)
        self.add_member("user_member", WorkspaceRole.MEMBER)
        self.add_member("user_viewer", WorkspaceRole.VIEWER)

        changed = self.store.change_member_role(
            self.workspace.workspace_id,
            "user_member",
            "user_owner",
            WorkspaceRole.VIEWER,
            now=NOW,
        )
        self.assertEqual(changed.role, WorkspaceRole.VIEWER)
        with self.assertRaises(PermissionError):
            self.store.remove_member(
                self.workspace.workspace_id,
                "user_admin",
                "user_admin",
                now=NOW,
            )
        self.store.remove_member(
            self.workspace.workspace_id,
            "user_member",
            "user_admin",
            now=NOW,
        )
        with self.assertRaises(ValueError):
            self.store.remove_member(
                self.workspace.workspace_id,
                "user_owner",
                "user_owner",
                now=NOW,
            )

    def test_admin_cannot_revoke_admin_invitation(self) -> None:
        self.add_member("user_admin", WorkspaceRole.ADMIN)
        admin_invite = self.store.create_invitation(
            self.workspace.workspace_id,
            "user_owner",
            WorkspaceRole.ADMIN,
            now=NOW,
        )
        with self.assertRaises(PermissionError):
            self.store.revoke_invitation(
                self.workspace.workspace_id,
                admin_invite.invitation.invitation_id,
                "user_admin",
                now=NOW + timedelta(minutes=1),
            )

    def test_seat_count_is_visible_only_to_owner_or_admin(self) -> None:
        self.add_member("user_member")
        with self.assertRaises(PermissionError):
            self.store.seat_count(self.workspace.workspace_id, "user_member")
        self.assertEqual(self.store.seat_count(self.workspace.workspace_id, "user_owner"), 2)

    def test_project_and_run_metadata_are_workspace_scoped(self) -> None:
        project = self.add_project()
        self.add_member("user_member")
        summary = self.store.record_run_summary(
            self.workspace.workspace_id,
            project.project_id,
            "user_member",
            "run_001",
            RunStatus.SUCCEEDED,
            occurred_at=NOW,
            scenario_count=3,
            passed_count=3,
            failed_count=0,
            duration_ms=4200,
            evidence_refs=("ev_01", "ev_02"),
            recorded_at=NOW + timedelta(seconds=1),
        )
        self.assertEqual(summary.evidence_refs, ("ev_01", "ev_02"))
        listed = self.store.list_run_summaries(
            self.workspace.workspace_id,
            "user_member",
            project_id=project.project_id,
        )
        self.assertEqual([item.run_id for item in listed], ["run_001"])

        other = self.store.create_workspace("other_owner", "Other team", now=NOW)
        with self.assertRaises(PermissionError):
            self.store.list_run_summaries(other.workspace_id, "other_owner", project_id=project.project_id)
        with self.assertRaises(PermissionError):
            self.store.list_run_summaries(self.workspace.workspace_id, "outsider")

    def test_viewer_can_read_but_cannot_write_run_summaries(self) -> None:
        project = self.add_project()
        self.add_member("user_viewer", WorkspaceRole.VIEWER)
        self.assertEqual(
            len(self.store.list_projects(self.workspace.workspace_id, "user_viewer")),
            1,
        )
        with self.assertRaises(PermissionError):
            self.store.record_run_summary(
                self.workspace.workspace_id,
                project.project_id,
                "user_viewer",
                "run_viewer",
                RunStatus.SUCCEEDED,
                occurred_at=NOW,
                scenario_count=1,
                passed_count=1,
                failed_count=0,
                duration_ms=1,
            )

    def test_archived_project_cannot_receive_run_summaries(self) -> None:
        project = self.add_project()
        archived = self.store.archive_project(
            self.workspace.workspace_id,
            project.project_id,
            "user_owner",
            now=NOW + timedelta(minutes=1),
        )
        self.assertIsNotNone(archived.archived_at)
        with self.assertRaises(ValueError):
            self.store.record_run_summary(
                self.workspace.workspace_id,
                project.project_id,
                "user_owner",
                "run_archived",
                RunStatus.SUCCEEDED,
                occurred_at=NOW,
                scenario_count=0,
                passed_count=0,
                failed_count=0,
                duration_ms=0,
            )
        self.assertEqual(
            self.store.list_projects(
                self.workspace.workspace_id,
                "user_owner",
            ),
            (),
        )
        self.assertEqual(
            len(
                self.store.list_projects(
                    self.workspace.workspace_id,
                    "user_owner",
                    include_archived=True,
                )
            ),
            1,
        )

    def test_invalid_run_metrics_are_rejected(self) -> None:
        project = self.add_project()
        with self.assertRaises(ValueError):
            self.store.record_run_summary(
                self.workspace.workspace_id,
                project.project_id,
                "user_owner",
                "run_bad_success",
                RunStatus.SUCCEEDED,
                occurred_at=NOW,
                scenario_count=2,
                passed_count=1,
                failed_count=1,
                duration_ms=10,
            )
        with self.assertRaises(ValueError):
            self.store.record_run_summary(
                self.workspace.workspace_id,
                project.project_id,
                "user_owner",
                "run_bad_failure",
                RunStatus.FAILED,
                occurred_at=NOW,
                scenario_count=1,
                passed_count=1,
                failed_count=0,
                duration_ms=10,
            )
        with self.assertRaises(ValueError):
            self.store.record_run_summary(
                self.workspace.workspace_id,
                project.project_id,
                "user_owner",
                "run_bad_refs",
                RunStatus.ABORTED,
                occurred_at=NOW,
                scenario_count=1,
                passed_count=0,
                failed_count=0,
                duration_ms=10,
                evidence_refs=("same", "same"),
            )

    def test_audit_events_are_append_only_and_role_changes_are_recorded(self) -> None:
        self.add_member("user_member")
        self.store.change_member_role(
            self.workspace.workspace_id,
            "user_member",
            "user_owner",
            WorkspaceRole.VIEWER,
            now=NOW + timedelta(minutes=2),
        )
        events = self.store.list_audit_events(self.workspace.workspace_id, "user_owner")
        self.assertTrue(any(event.action == "membership.role_changed" for event in events))
        event_id = events[0].event_id
        with self.assertRaises(sqlite3.IntegrityError):
            self.store._connection.execute(
                "UPDATE audit_events SET action = 'tampered' WHERE event_id = ?",
                (event_id,),
            )
        with self.assertRaises(sqlite3.IntegrityError):
            self.store._connection.execute(
                "DELETE FROM audit_events WHERE event_id = ?",
                (event_id,),
            )

    def test_audit_log_is_not_visible_to_regular_members(self) -> None:
        self.add_member("user_member")
        with self.assertRaises(PermissionError):
            self.store.list_audit_events(self.workspace.workspace_id, "user_member")

    def test_storage_schema_has_no_payload_or_raw_header_columns(self) -> None:
        names = {
            row["name"]
            for row in self.store._connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        self.assertTrue(
            {"workspaces", "memberships", "invitations", "projects", "run_summaries", "audit_events"}
            <= names
        )
        for table in names:
            columns = {
                row["name"]
                for row in self.store._connection.execute(
                    f"PRAGMA table_info({table})"
                ).fetchall()
            }
            self.assertFalse(
                {"payload", "raw_body", "response_body", "authorization", "headers"} & columns
            )

    @unittest.skipUnless(__import__("os").name == "posix", "POSIX file permissions only")
    def test_database_file_permissions_are_owner_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "workspace.sqlite3"
            store = SQLiteWorkspaceStore(database)
            try:
                self.assertEqual(database.stat().st_mode & 0o777, 0o600)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
