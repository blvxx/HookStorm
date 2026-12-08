"""Proposed paid feature catalog.

No prices, provider product IDs, seat prices, or release promises are defined here. Existing
Community capabilities are not included in this catalog and must never be gated by it.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Plan:
    plan_id: str
    display_name: str
    features: frozenset[str]
    commercial_status: str = "proposed"


FEATURE_DESCRIPTIONS: dict[str, str] = {
    "personal_workspace": "A private hosted workspace for projects and metadata-only run summaries.",
    "workspace_trends": "Cross-project trend dashboards built from sanitized run metadata.",
    "team_workspaces": "Shared workspaces with member invitations and project-level roles.",
    "shared_run_history": "A shared index of sanitized run summaries and investigation metadata.",
    "team_policy_profiles": "Reusable team policies for approved test and staging workflows.",
    "scheduled_staging_runs": "Scheduled runs against explicitly approved non-production endpoints.",
    "sso": "Organization single sign-on through an approved identity provider.",
    "audit_exports": "Organization-level administrative audit exports.",
    "custom_retention": "Contractual retention controls for metadata-only records.",
    "self_hosted_control_plane": "Controlled private deployment and upgrade channel.",
    "priority_support": "Contracted support scope and response commitments.",
}

PLANS: dict[str, Plan] = {
    "pro": Plan(
        plan_id="pro",
        display_name="Pro",
        features=frozenset({"personal_workspace", "workspace_trends"}),
    ),
    "team": Plan(
        plan_id="team",
        display_name="Team",
        features=frozenset(
            {
                "personal_workspace",
                "workspace_trends",
                "team_workspaces",
                "shared_run_history",
                "team_policy_profiles",
            }
        ),
    ),
    "enterprise": Plan(
        plan_id="enterprise",
        display_name="Enterprise",
        features=frozenset(
            {
                "personal_workspace",
                "workspace_trends",
                "team_workspaces",
                "shared_run_history",
                "team_policy_profiles",
                "scheduled_staging_runs",
                "sso",
                "audit_exports",
                "custom_retention",
                "self_hosted_control_plane",
                "priority_support",
            }
        ),
    ),
}


def get_plan(plan_id: str) -> Plan | None:
    """Return a known proposed plan, or None for unknown/provider-mapped products."""
    return PLANS.get(plan_id)
