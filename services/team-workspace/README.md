# HookStorm Team Workspace (local prototype)

This package is an isolated, local-only domain prototype for the proposed Team edition. It is
public MIT code and is not a released paid feature, hosted service, account system, or production
authorization boundary.

## Implemented in this prototype

- Workspace create, rename and archive operations.
- A single owner role plus admin, member and read-only viewer membership.
- Expiring, single-use invitations. Invitation tokens are returned once; only SHA-256 token
  digests are stored. No email address or invitation delivery channel is included.
- Role checks performed inside the repository methods, scoped to a workspace.
- A Team entitlement-gated facade that checks `team_workspaces` before workspace/project/member operations and `shared_run_history` before shared run history reads/writes.
- A Pro personal-workspace facade that checks `personal_workspace` before private workspace, project registry and personal metadata-only run-summary operations; it requires exactly one owner membership and exposes no team membership/invitation/role/seat/audit operations.
- A read-only cross-project trend service, gated separately by `workspace_trends`, with 7/30/90-day UTC calendar windows, daily/weekly buckets, project breakdowns, success rates and average run duration.
- Owner-controlled role changes; admins can manage only lower-privilege member/viewer access.
- Project registry with archive support.
- Shared run index containing only status, timestamps, bounded scenario counts/duration and opaque
  evidence references.
- Append-only audit events enforced by SQLite triggers.
- Basic seat counting; no seat quota, billing rule or price is assumed.
- POSIX database file permissions restricted to the current user (0600).

## Run tests

From this directory:

    python -m pip install -e ../subscription-core
    python -m pip install -e ".[dev]"
    ruff check src tests
    pytest

The workspace repository uses only the Python standard library and requires Python 3.11 or newer.
The feature-gated facades accept the structural `FeatureChecker` protocol; the reference
`SubscriptionFeatureChecker` implementation is provided by the sibling subscription-core package.
Use `EntitledWorkspaceStore` for Team collaboration primitives,
`EntitledPersonalWorkspaceStore` for private sole-owner workspaces and
`EntitledWorkspaceTrendService` for cross-project aggregation. Trend reads require both
`personal_workspace` and `workspace_trends`; the current proposed Pro, Team and Enterprise catalog
entries include both features. Reports sample at most 500 recent run summaries and expose a
`truncated` flag when the sample cap may omit in-window runs.

## Important boundaries

- The caller must supply an opaque user ID from a trusted identity layer. This package does not
  authenticate users, create accounts, recover accounts or resolve real-world identities.
- Invitation tokens must be delivered through a separately designed trusted channel. This package
  does not send email or expose an HTTP endpoint.
- The raw SQLite repository is a low-level persistence primitive. Use `EntitledWorkspaceStore` for Team operations and `EntitledPersonalWorkspaceStore` for Pro personal operations at the local application boundary. The personal facade rejects workspaces with more than one membership and deliberately omits Team-only methods. Python callers can still bypass these facades, so neither facade nor the role checks are production authorization boundaries.
- The package is not safe to expose over a network. Its role checks are prototype domain behavior,
  not a substitute for production authentication, tenant isolation, abuse protection or a security
  review.
- Use only local synthetic data. Do not put emails, names that identify people, repository URLs,
  endpoint URLs, payloads, response bodies, raw headers, signing secrets, access tokens or payment
  credentials in this store.
- Run summaries accept only an allowlisted set of bounded fields. Evidence references are opaque
  identifiers, not URLs or file paths.
- Audit events are append-only. Retention, export, erasure, backup, restore and owner-transfer
  workflows are not implemented.
- Trend reports aggregate only sanitized local metadata and do not include evidence references, payloads, response bodies, headers or secrets. Failure-category analytics, cloud dashboards and long-term retention controls are not implemented.
- No scheduled tests, remote execution, production replay, cloud sync, telemetry, provider SDK,
  checkout, billing API, identity service or production paid-entitlement enforcement exists here.
- The Community CLI, local UI, runner, reports and current integrations remain independent and
  usable without this package.

Do not connect this prototype to the existing loopback UI server or use it to provision real
customers. Hosted Team functionality remains blocked by the commercial and product/security gates
recorded in docs/COMMERCIAL_EXECUTION_PLAN.md and issue #205.
