# Team Workspace — local domain prototype architecture

**Status:** isolated local prototype; not a hosted or released paid feature.  
**Package:** [services/team-workspace/](../services/team-workspace/README.md)  
**Product direction:** [PAID_PRODUCT_SPEC.md](PAID_PRODUCT_SPEC.md)  
**Commercial gates:** [COMMERCIAL_EXECUTION_PLAN.md](COMMERCIAL_EXECUTION_PLAN.md)  
**Future UX:** [WORKSPACE_ANALYTICS_UX_SPEC.md](WORKSPACE_ANALYTICS_UX_SPEC.md)  
**Future account boundary:** [ACCOUNT_IDENTITY_ARCHITECTURE.md](ACCOUNT_IDENTITY_ARCHITECTURE.md)

## 1. Scope

This increment establishes local domain behavior for the proposed Team edition. The workspace
repository and subscription domain remain separate packages; a small application facade composes
them without importing the subscription package into the workspace repository. The Community
runner and existing local UI server remain independent.

Implemented domain operations:

- create, rename and archive a workspace;
- establish exactly one owner at creation;
- create expiring single-use invitations and accept/revoke them;
- assign owner, admin, member and read-only viewer roles;
- register, rename, archive and list projects;
- record and query sanitized run summaries;
- append audit events for workspace, invitation, membership, project and run-summary changes;
- count active memberships for future seat accounting, without enforcing a quota.

This is local domain groundwork only. It does not satisfy Gate 1 or Gate 3 and does not authorize
hosted storage, customer onboarding, or paid access.

## 2. Role policy implemented in the prototype

| Operation | Owner | Admin | Member | Viewer |
|---|---:|---:|---:|---:|
| Read workspace, members, projects and run summaries | Yes | Yes | Yes | Yes |
| Rename workspace | Yes | Yes | No | No |
| Archive workspace | Yes | No | No | No |
| Invite member/viewer | Yes | Yes | No | No |
| Invite admin | Yes | No | No | No |
| Change member roles | Yes | No | No | No |
| Remove admin | Yes | No | No | No |
| Remove member/viewer | Yes | Yes | No | No |
| Register project | Yes | Yes | Yes | No |
| Rename/archive project | Yes | Yes | No | No |
| Record a run summary | Yes | Yes | Yes | No |
| Read administrative audit events | Yes | Yes | No | No |

Owner transfer is deliberately not implemented. An owner cannot be removed through ordinary member
removal or role assignment. Admins cannot grant or revoke admin access.

These checks are prototype domain rules inside a local SQLite repository. They are not a substitute
for a future authenticated service enforcing authorization at every server boundary.

## 3. Invitation lifecycle

- Generate a high-entropy random token and return it once to the caller.
- Persist only the SHA-256 token digest; never persist the raw token.
- Enforce an expiry between five minutes and thirty days.
- Accept once; subsequent attempts fail.
- Revocation, expiry, acceptance and archived-workspace checks happen within a write transaction.
- No invitation email, user lookup, login or account recovery is performed.

A future service must deliver invitations through a verified channel and bind acceptance to an
authenticated identity. It must not trust an email address or user ID supplied by an anonymous
request.

## 4. Data minimization

The run index accepts only:

- opaque run, workspace and project identifiers;
- run status and timezone-aware timestamps;
- bounded scenario, pass/fail and duration counters;
- up to twenty unique opaque evidence references.

The schema contains no request payload, response body, raw HTTP header, authorization value,
signing secret, provider credential, email, repository URL, endpoint URL or filesystem path field.
Evidence references are identifiers only; the package does not resolve or fetch them.

SQLite transactions protect each multi-row domain operation. Project-to-workspace membership is
also represented by a composite foreign key. Audit rows are append-only and SQLite triggers reject
updates and deletes. POSIX database files are restricted to mode 0600.

## 5. Subscription entitlement bridge

The local application facade in `hookstorm_workspaces.access.EntitledWorkspaceStore` composes
the low-level SQLite repository with a structural `FeatureChecker` protocol.

| Operation group | Required catalog feature |
|---|---|
| Workspace lifecycle, members, invitations, roles, project registry and admin audit reads | `team_workspaces` |
| Recording and reading shared run summaries | `shared_run_history` |

The sibling `hookstorm_subscriptions.SubscriptionFeatureChecker` implements this protocol for a
normalized subscription snapshot. The subscription package does not import the workspace package,
and the workspace repository does not duplicate plan definitions. Unknown, expired, paused,
unpaid or missing subscriptions fail closed through the existing entitlement evaluator. Past-due
access follows only the explicit grace-period end stored in the normalized snapshot.

The facade checks the feature before forwarding the operation and requires the checker to return
the literal boolean `True`; truthy values are denied. A clock can be injected for deterministic
tests. The low-level SQLite repository remains directly callable by Python code, so this is not
a production security boundary. A future hosted service must enforce entitlements server-side
after authenticating the account and resolving the subscription from trusted storage.

No checkout, payment provider, customer identity service, network endpoint, telemetry or
entitlement enforcement of Community capabilities is introduced.

### Pro Personal Workspace facade

The local `hookstorm_workspaces.personal.EntitledPersonalWorkspaceStore` composes the same
SQLite domain repository with the `personal_workspace` entitlement. It exposes only private
workspace lifecycle, project registry and personal metadata-only run-summary operations.

| Operation group | Required catalog feature |
|---|---|
| Private workspace lifecycle, project registry and personal run-summary writes/reads | `personal_workspace` |

Before every workspace-scoped operation, the facade confirms that the caller is the sole member
and has the owner role. A workspace with any additional member is rejected. Team membership,
invitations, role changes, seat counts and administrative audit reads are deliberately absent
from this facade; use the Team facade for collaboration primitives.

Personal run summaries are not the same entitlement as shared Team run history. The separate
`workspace_trends` catalog feature is reserved for cross-project aggregation and dashboards;
those trend calculations and UI are not implemented by this increment.

This remains local prototype behavior. It is not production identity, tenant isolation or server
authorization, and the low-level SQLite repository can still be called directly by local Python
code.

### Read-only workspace trends

The local `hookstorm_workspaces.trends.EntitledWorkspaceTrendService` builds deterministic
aggregates from the allowlisted run-summary records. It checks `workspace_trends` before
requesting data, then uses the personal facade, which independently checks `personal_workspace`
and verifies sole-owner access. Both entitlements are required. The current proposed Pro, Team
and Enterprise catalog entries include both features.

Supported windows are 7, 30 and 90 UTC calendar days. Reports support daily or Monday-aligned
weekly buckets, project-level aggregates, total run/scenario counts, run success rate, scenario
pass rate and average run duration. Empty buckets are retained so trend charts do not silently
hide quiet periods. Rates are `None` when their denominator is zero.

The report samples at most 500 recent run summaries. `truncated` is set when the oldest sampled
record is still inside the requested window, warning that older in-window records may be omitted.
No raw payloads, headers, response bodies, secrets, or evidence references are returned. Failure
categories, percentile latency, long-term retention and a dashboard UI are not part of this
increment.

This is read-only local aggregation, not a hosted analytics service or production authorization
boundary. It does not add telemetry or remote execution.

## 6. Local threat boundary

The prototype assumes a trusted local caller that has already authenticated a user and passes an
opaque internal user ID. That assumption is not implemented or independently verified here.

Do not expose the package through the loopback UI server or any network endpoint. It has no
production tenant-isolation threat model, rate limiting, abuse controls, identity provider, secrets
management, encryption-at-rest design, backup/recovery process, retention/deletion workflow, audit
export, owner-transfer process, migration framework or operational monitoring.

Use synthetic data only. The package is not approved for real customer accounts or paid access.

## 7. Production prerequisites

Before a hosted or multi-user implementation:

1. Complete independent demand and paid-value validation.
2. Produce a service-specific PRD, trust boundaries, data-flow diagram and reviewed threat model.
3. Select an authentication/identity model and bind server-side identities to opaque account IDs.
4. Define invitation delivery, account recovery, owner transfer and session revocation.
5. Define tenant isolation, least-privilege authorization, rate limits and abuse detection.
6. Define export, deletion, retention, backups, restore, audit access and incident response.
7. Test cross-tenant denial, invitation replay/expiry/revocation, concurrent role changes and removal.
8. Review data protection, legal terms and operational readiness before any customer data is stored.

The Community CLI and local UI remain fully usable without any workspace account, subscription,
network call or cloud control plane.
