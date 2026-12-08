# Account, Identity and Tenant Security Architecture

**Status:** target architecture proposal only; no hosted identity or account service is implemented or approved.  
**Last reviewed:** 8 December 2026  
**Related design:** [Workspace Analytics UX Specification](WORKSPACE_ANALYTICS_UX_SPEC.md)  
**Subscription domain prototype:** [services/subscription-core/](../services/subscription-core/README.md)  
**Workspace domain prototype:** [services/team-workspace/](../services/team-workspace/README.md)  
**Commercial gates:** [Commercial Execution Plan](COMMERCIAL_EXECUTION_PLAN.md)

> This is a review artifact, not an implementation authorization. Gate 0 is open; Gate 1 has not passed; Gate 2 is blocked; hosted implementation under Gate 3 and a paid pilot under Gate 4 remain blocked. No identity provider, payment provider, hosting jurisdiction, account database or production deployment is selected.

## 1. Security objectives

A future paid control plane must:

1. Bind every request to an authenticated internal principal.
2. Resolve account and workspace access on the server, never from browser-supplied identity claims.
3. Enforce tenant and role boundaries for every read and write.
4. Evaluate paid entitlements from trusted subscription state.
5. Keep the existing Community execution path independent of online identity and billing.
6. Store only the minimum metadata required for workspace collaboration and analytics.
7. Keep webhook scenario execution in the existing Python execution core; the control plane is not a second runner.
8. Provide auditable session, membership, subscription and administrative state transitions.

## 2. Invariant boundaries

- Community CLI, local UI, scenario runner, local reports/history, pytest, CI and MCP remain usable without login, network, subscription, telemetry or cloud dependency.
- The public subscription-core and team-workspace packages are local MIT domain prototypes, not a production security boundary or protected commercial codebase.
- Low-level local SQLite stores remain bypassable by local Python callers; their entitlement facades do not provide server-side tenant isolation.
- A future paid control plane stores workspace and subscription metadata only. It does not receive webhook test payloads, HTTP response bodies, raw headers, signing secrets or provider credentials.
- No hidden telemetry or advertising/tracking infrastructure is introduced.
- No current design decision selects Stripe, Paddle, an identity provider, a cloud provider or a hosting region.

## 3. Trust boundaries and components

The proposed service boundary is:

~~~mermaid
flowchart TB
    Browser[Browser client]
    IdP[External OIDC identity provider]
    BFF[Authenticated application API / BFF]
    Session[Session validation]
    Identity[Identity mapping]
    Policy[Workspace authorization]
    Entitlement[Entitlement service]
    Workspace[Workspace application service]
    Trend[Read-only trend service]
    DB[(Tenant-scoped metadata store)]
    Billing[Provider webhook adapter]
    Provider[Future billing provider]

    Browser -->|Authorization redirect| IdP
    IdP -->|OIDC authorization response| BFF
    Browser -->|Opaque session cookie + CSRF token| BFF
    BFF --> Session
    Session --> Identity
    Identity --> Policy
    Policy --> Entitlement
    Policy --> Workspace
    Entitlement --> Trend
    Workspace --> DB
    Trend --> DB
    Provider -->|Signed raw webhook| Billing
    Billing --> DB
    Billing --> Entitlement
~~~

This is a logical diagram, not a deployment topology. The browser never connects directly to the billing provider's secret API or the metadata database.

### Component responsibilities

| Component | Responsibility | Must not do |
|---|---|---|
| Identity provider | Authenticate a human and issue validated OIDC identity assertions | Define HookStorm workspace roles or paid entitlements |
| BFF/API | Validate session, CSRF, request schema and rate limits | Trust client-supplied account ID, role, plan or entitlement |
| Identity mapping | Map a validated external subject to an immutable internal user/account reference | Use mutable email as the primary identity key |
| Workspace authorization | Resolve workspace membership and role for this request | Authorize by an untrusted workspace owner field or hidden UI control |
| Entitlement service | Evaluate current server-side subscription snapshot | Trust browser plan labels or checkout redirect parameters |
| Workspace service | Apply workspace/project/membership domain rules | Read or store raw webhook payloads |
| Trend service | Aggregate allowlisted run-summary metadata | Fetch evidence contents or execute scenarios |
| Billing adapter | Verify provider signature, deduplicate events and normalize subscription state | Treat a browser return URL or unsigned event as proof of payment |
| Metadata store | Persist minimal account, workspace, run-summary and billing metadata | Store payloads, raw request/response headers, secrets or card data |

## 4. Identity and account model

### Identity key

Use the verified OIDC pair (issuer, subject) as the external identity key. Email, display name and username are mutable profile attributes and must not be used as account primary keys or authorization subjects.

The service creates an opaque, random internal user_id and maps the verified issuer/subject pair to it. A separate opaque account_id represents the billing and ownership boundary. These IDs are generated server-side and are immutable.

Never accept user_id, account_id, issuer, subject, role, plan or membership claims as authoritative values from request bodies, URL query strings, local storage or custom client headers.

### Proposed domain records

| Record | Minimum fields | Notes |
|---|---|---|
| ExternalIdentity | internal user ID, issuer, subject, created/last-authenticated timestamps | Unique issuer + subject; no email-based joining |
| Account | internal account ID, status, created timestamp | Internal owner/billing boundary |
| AccountMembership | account ID, user ID, account role, timestamps | Account administration, separate from workspace roles |
| Workspace | workspace ID, account ID, display name, status, timestamps | Every query is scoped to account and workspace |
| WorkspaceMembership | workspace ID, user ID, workspace role, timestamps | Owner/admin/member/viewer policy |
| Invitation | invitation ID, workspace ID, token digest, role, inviter, expiry, accepted/revoked timestamps | Store only a one-time token digest; bind acceptance to an authenticated principal |
| ProviderCustomerMap | provider, provider customer ID, internal account ID | Created only by trusted server-side provisioning/reconciliation |
| SubscriptionSnapshot | internal account ID, provider IDs, product/price mapping, plan, status, billing periods, provider update time | No raw payment or card details |
| ProviderEventReceipt | provider + event ID, verified timestamp, normalized event type, processing result | Unique provider/event ID for idempotency |
| RunSummary | workspace/project/run IDs, status, timestamps, bounded counts and duration | Allowlisted metadata only |
| AuditEvent | workspace/account scope, actor ID, action, subject type/ID, timestamp, minimal metadata | Append-only; no secrets or payloads |

The current Pro personal-workspace model allows exactly one workspace member, the owner. Future account ownership and membership semantics must be resolved before supporting multiple identities inside a Pro account. Do not silently equate “user”, “account”, “billing customer” and “workspace”.

## 5. Authentication and session handling

Proposed first hosted web pattern, subject to identity-provider selection and security review:

1. Use OIDC Authorization Code flow with PKCE through a server-side BFF.
2. Validate issuer, audience, signature, nonce, state, expiry and redirect URI.
3. Resolve the validated issuer/subject pair to an internal user/account mapping.
4. Create an opaque server-side session; do not put account roles or entitlements in a client-editable token.
5. Set the session cookie as Secure, HttpOnly, and an appropriate SameSite policy. Rotate the session after authentication and privilege changes.
6. Require CSRF protection for state-changing requests. Validate Origin/Referer where appropriate as defense in depth.
7. Support session revocation and logout from the server side.
8. Keep tokens out of URLs, logs, analytics events and browser local storage.

MFA, enterprise SSO, SCIM, account recovery, device management and desktop OAuth are separate capabilities. They are not assumed to be available in the first version.

## 6. Authorization and tenant isolation

### Required request pipeline

~~~mermaid
sequenceDiagram
    participant C as Client
    participant API as BFF / API
    participant I as Identity & session
    participant W as Workspace policy
    participant E as Entitlement service
    participant S as Domain service
    participant D as Tenant-scoped store

    C->>API: Request + opaque session
    API->>I: Validate session and CSRF
    I-->>API: Internal principal
    API->>W: Resolve workspace for principal
    W-->>API: Authorized membership + role
    API->>E: Check required feature against trusted account state
    E-->>API: Allow / deny
    API->>S: Validated actor and scoped workspace
    S->>D: Query scoped by account_id + workspace_id
    D-->>S: Authorized metadata
    S-->>API: Allowlisted response
    API-->>C: Response + correlation ID
~~~

Every request must independently:
- authenticate the principal;
- resolve the target workspace through trusted server-side membership;
- verify the role for the requested operation;
- resolve the account associated with that workspace;
- evaluate the required entitlement from current trusted state;
- constrain database reads and writes to the authorized tenant.

A successful page load or prior API check does not authorize a later request. The API is the policy enforcement point; hiding a button in the browser is not access control.

### Tenant isolation requirements

- Every tenant-owned row has an immutable internal account/workspace scope.
- Repository methods require validated scope parameters and include them in SQL predicates/joins.
- Use database row-level security or a reviewed equivalent when supported by the selected database. If unavailable, use centralized scoped repositories, least-privilege database roles and negative cross-tenant tests.
- Avoid unscoped get_by_id methods for tenant-owned records.
- A request for another tenant's workspace should not disclose whether that identifier exists; a generic 404 is preferred for out-of-scope resources.
- Background jobs and exports must carry an immutable server-resolved tenant context, not a client-provided ID.
- Cache keys include account/workspace scope; entitlement and membership changes invalidate affected cache entries.
- Test direct object reference attacks across workspaces, projects, invitations, run summaries, exports and audit events.

### Proposed role split

Keep account administration roles distinct from workspace roles. Workspace roles remain:
- Owner — full workspace administration, ownership lifecycle.
- Admin — operational workspace administration within the existing policy.
- Member — authorized project/run operations.
- Viewer — read-only access.

Pro personal workspaces remain sole-owner only. Do not expose Team invitation, seat or member APIs through the Pro facade. Team invitations are accepted only after an authenticated identity is established and a single-use token is verified.

## 7. Entitlement and billing trust boundary

A future subscription flow must follow this order:

1. An authenticated account begins a checkout session through the server.
2. The server chooses provider product/price identifiers from an approved internal catalog; the browser cannot select an arbitrary price.
3. The provider returns a checkout result. The browser redirect is informational only and never grants features.
4. The provider sends a webhook to a dedicated adapter.
5. The adapter verifies the signature over the exact raw request bytes before JSON parsing or event construction.
6. The verified event ID is deduplicated by provider + event ID.
7. The adapter resolves the provider customer/subscription mapping to an internal account using trusted stored mapping.
8. The event is normalized to a complete subscription snapshot; stale or ambiguous provider updates cannot overwrite newer trusted state.
9. The entitlement service reads the normalized server-side snapshot and applies plan, status, paid-through date and explicit grace-period rules.
10. Access changes are audited; cache invalidation and reconciliation are performed.

No provider has been selected. Do not add a provider SDK, checkout endpoint, live/sandbox credentials, billing webhook, price, invoice or customer portal before the seller eligibility, legal, product and security decisions are recorded.

## 8. Data minimization and lifecycle

Default hosted control-plane allowlist:
- opaque internal account, user, workspace and project identifiers;
- membership role and timestamps;
- subscription plan/status/period and provider identifiers required for reconciliation;
- run ID, status, UTC timestamps, scenario/pass/fail counts, duration and bounded evidence references only if a validated feature requires them;
- append-only administrative audit metadata.

Do not ingest by default:
- webhook payloads, customer business data or production event bodies;
- raw HTTP request/response headers or bodies;
- authorization headers, cookies, API keys, HMAC secrets or endpoint credentials;
- full repository URLs, endpoint URLs, file paths or environment variables;
- payment card data or bank credentials.

Before production data is accepted, specify and test:
- retention period and deletion semantics for every record type;
- account export and deletion;
- workspace archive behavior and data ownership;
- backups, encryption, key management, restore drills and disaster recovery;
- incident response and customer notification responsibilities;
- least-privilege employee support access and audited break-glass procedures;
- log redaction, request correlation and operational alerting.

Never equate subscription expiry with data deletion. Expiry may deny access to paid features; retention/deletion follows a separately disclosed policy and lawful customer request.

## 9. Threat model and required controls

| Threat | Example | Required control / test |
|---|---|---|
| Broken object-level authorization | User changes workspace ID in a URL | Scope every query; cross-tenant negative tests for every endpoint |
| Role escalation | Member submits owner/admin role in request body | Roles resolved from server-side membership; reject client role fields |
| Account confusion | Two users share an email or email changes | OIDC issuer + subject mapping; never join accounts by email |
| Session theft / CSRF | Browser session abused for a write | Secure HttpOnly cookie, CSRF token, rotation, revocation, short session policy |
| Invitation replay | Same invite accepted twice or by wrong account | High-entropy one-time token, digest-only storage, expiry, authenticated accept, atomic consume |
| Webhook spoofing / replay | Attacker posts fake paid event | Raw-byte signature verification, provider/event deduplication, timestamp/replay rules |
| Entitlement staleness | Canceled subscription retains access | Server-side lifecycle, bounded cache TTL, provider reconciliation, status transition tests |
| Cross-tenant cache leak | Cached chart reused for another account | Tenant-scoped cache keys and invalidation on membership/entitlement changes |
| Sensitive-data exposure | Run summaries accidentally include payload/header | Schema allowlist, response schema tests, redaction tests, no evidence fetch in analytics |
| Insider/support misuse | Staff reads customer metadata without reason | Least privilege, time-bounded support access, append-only audit and periodic review |
| Backup leakage / deletion gap | Deleted account survives in backup forever | Documented backup retention, cryptographic/access controls and deletion lifecycle |

The table is a minimum design checklist, not evidence that these protections exist today.

## 10. Service and repository boundaries

Proposed modules, only after Gate 3 approval:
- identity-adapter: OIDC validation and external identity mapping.
- account-service: internal accounts and account memberships.
- workspace-service: workspace/project/member/invitation policies.
- entitlement-service: plan mapping and server-side access decisions.
- billing-adapter: provider-specific raw-webhook verification and event normalization.
- analytics-service: read-only aggregates over sanitized run summaries.
- audit-service: append-only security and administrative audit events.

The existing Python runner remains a separate package/process and the only scenario execution engine. The UI calls application APIs; it does not duplicate retry, signing, scenario validation, target safety or replay policy.

The MIT prototypes may inform domain behavior, but they are not production-ready libraries. If future proprietary control-plane code is approved, establish its repository and dependency boundary only after the rights/provenance work in Gate 0 is complete. Do not assume that writing a design document changes the license of any existing source.

## 11. Go/no-go checklist before implementation

No hosted code should start until all applicable items are explicitly approved:

### Product and legal
- [ ] Gate 0 rights, dependency, brand and distribution questions are resolved with evidence.
- [ ] Gate 1 independent hands-on validation passes and findings are recorded.
- [ ] Gate 2 identifies a budget owner, recurring value, procurement constraints and credible willingness-to-pay evidence.
- [ ] Seller jurisdiction/entity and provider eligibility are confirmed before selecting billing infrastructure.
- [ ] The data controller/processor roles, privacy notices, terms and retention commitments receive appropriate review.

### Security and operations
- [ ] A scoped PRD, data-flow diagram and service-specific threat model are reviewed.
- [ ] Identity provider, session strategy, account model and recovery process are selected.
- [ ] Tenant isolation and authorization are tested with cross-tenant negative tests.
- [ ] Secrets management, key rotation, backups, restore, monitoring and incident response are designed.
- [ ] Export/deletion/retention and support access are implemented and tested.
- [ ] Billing webhook verification, deduplication, reconciliation and entitlement lifecycle are tested in a controlled environment.
- [ ] Community offline behavior and security invariants pass regression tests.

### Pilot readiness
- [ ] A real pilot buyer, bounded scope, data-processing expectations and operational owner exist.
- [ ] Support process, escalation, rollback and success measures are agreed.
- [ ] No general availability or security/compliance claim is made from prototype or CI evidence.

## 12. Current state

| Capability | State |
|---|---|
| Local subscription domain and feature catalog | MIT prototype; no payment provider or production account mapping |
| Local workspace and role domain | MIT SQLite prototype; local caller trust only |
| Local Pro personal workspace facade | Implemented prototype; not production authorization |
| Local workspace trend aggregation | Implemented prototype; no dashboard UI or hosted service |
| OIDC identity / account service | Not implemented |
| Server-side tenant isolation | Not implemented |
| Billing provider adapter / checkout | Not implemented |
| Production entitlement enforcement | Not implemented |
| Hosted account or analytics service | Not implemented |
| Production retention, export and deletion workflows | Not implemented |

**Decision:** keep this architecture as a proposal. Continue Community product hardening and independent user validation. Revisit hosted identity only after Gate 0–2 decisions and a reviewed Gate 3 threat model.
