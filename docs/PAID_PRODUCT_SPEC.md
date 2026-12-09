# HookStorm Paid Product Specification

**Status:** Product hypotheses and implementation backlog; no paid edition is released.  
**Last reviewed:** 9 December 2026  
**Engineering source of truth:** [ROADMAP.md](ROADMAP.md)  
**Commercial gate sequence:** [COMMERCIAL_EXECUTION_PLAN.md](COMMERCIAL_EXECUTION_PLAN.md)  
**Design proposals:** [Workspace Analytics UX](WORKSPACE_ANALYTICS_UX_SPEC.md) · [Account and Identity Architecture](ACCOUNT_IDENTITY_ARCHITECTURE.md)

> This specification defines the first paid-product hypotheses. It does not set prices, announce availability, prove willingness to pay, or authorize hosted production infrastructure. Existing public MIT Community features remain available under their current terms.

## 1. Product model

HookStorm Community remains a complete local-first webhook testing tool. The paid product is a separate collaboration and operations layer for teams that want to share sanitized test evidence and manage their webhook quality workflow together.

The intended architecture is:

- Community CLI and local UI remain useful without an account or subscription.
- The Python execution core remains the only scenario validation, delivery, retry, signing and assertion engine.
- Paid workspaces and subscription entitlements live in a separate control-plane boundary.
- The control plane stores metadata and evidence references, not webhook payloads, response bodies, authorization headers or signing secrets.
- Local runs remain possible when the control plane is unavailable; paid team features may be unavailable, but the Community runner must not stop working.

## 2. Editions

Every item below is a proposal. Implementation/release status must be updated only from code, tests, CI and release evidence.

| Edition | Intended user | Candidate value | Status |
|---|---|---|---|
| Community | Individual developer | Local CLI, browser console, scenarios, reports, history, pytest/CI and current investigation tools | Existing public MIT product |
| Pro | Individual developer or technical lead | Private workspace, cross-project trend dashboards, longer-lived sanitized metadata history | Proposed |
| Team | Engineering team | Shared workspaces, membership/roles, shared run/investigation index, team policy profiles | Proposed |
| Enterprise | Organization with security/admin requirements | SSO, audit exports, custom retention, private deployment/upgrade channel, contractual support | Proposed |

### Community boundary

Do not move any existing MIT feature into a paid tier. In particular, CLI execution, YAML scenarios, retries, duplicates, signatures, assertions, local history, current report formats, pytest/CI integrations, the local UI and existing investigation workflows remain Community capabilities.

Community must not gain mandatory login, telemetry, payment checks, online activation or cloud dependencies.

### Pro — first paid hypothesis

- One private workspace for a developer or technical owner.
- Project grouping across multiple HookStorm installations.
- Trend views based on sanitized run summaries: pass rate, failure categories, retry patterns and latency changes.
- Retention controls for metadata-only records.
- Export/share links only after account, access-control and revocation design is approved.

Pro is not a second runner. It does not upload request payloads or secrets.

### Team — primary collaboration hypothesis

- Organization/team workspaces.
- Invitations and explicit roles: owner, admin, member and read-only viewer.
- Shared project registry and metadata-only run history.
- Investigation index with evidence provenance and access checks.
- Reusable policy profiles for authorized non-production test workflows.
- Optional scheduled staging tests only after endpoint ownership, allowlists, consent, rate limits and stop controls are designed and reviewed.

Team is the main candidate for recurring value because collaboration and shared visibility are difficult to deliver through a local-only tool. It remains unvalidated.

### Enterprise — controlled deployment hypothesis

- SSO and organization identity lifecycle.
- Administrative audit exports and access policies.
- Configurable retention and deletion controls.
- Private deployment and controlled update channels.
- Contractual support and explicit response commitments.
- Security review and deployment guidance for restricted environments.

Do not claim SSO, self-hosting, compliance certification, SLA or contractual support exists until implemented and independently checked.

## 3. Subscription model hypotheses

No prices are approved.

| Edition | Billing hypothesis | Notes |
|---|---|---|
| Community | Free, no subscription required | No account or payment dependency |
| Pro | Monthly or annual per account | Trial only after acquisition and conversion assumptions are validated |
| Team | Monthly or annual per seat | Seat count, invitations, seat removal and proration need explicit rules |
| Enterprise | Annual agreement / invoice | Scope, deployment, support and retention negotiated in writing |

Required lifecycle behavior:

- A successful browser redirect is not proof of payment; provider-verified server events determine entitlement.
- Subscription renewals, upgrades, downgrades, pauses, failed payments, cancellation and expiration must be handled.
- Cancellation at period end preserves access until the paid-through date.
- Past-due access follows a configurable grace period; no fixed grace period is approved yet.
- Plan changes and proration follow the selected provider's documented behavior and customer terms.
- Customers manage billing details and cancellation through a hosted provider portal where available.
- Refunds, disputes and chargebacks must lead to an explicit entitlement policy; never infer state from an email or client-side claim.

## 4. Initial release order

1. **Subscription domain prototype** — provider-neutral statuses, plan catalog, server-side entitlement evaluation, event deduplication and metadata-only SQLite store. Implemented as a local prototype in services/subscription-core/; not production billing. Duplicate provider events are confirmed only when event type and a non-null lowercase SHA-256 payload fingerprint match. Conflicting or unverifiable repeats become ambiguous, do not apply a second subscription snapshot, and retain only allowlisted conflict metadata; the additive SQLite migration preserves existing state.
2. **Local workspace domain prototypes and entitlement facades** — Team workspace lifecycle, role policy, hashed one-time invitations, project registry, sanitized shared run summaries and append-only audit events; plus a separate Pro personal-workspace facade for sole-owner workspace/project/run-summary operations. These remain local prototypes and do not include authentication, invitation delivery, hosting or production authorization.
3. **Provider sandbox adapter** — only after seller-country eligibility and a merchant/provider decision. It must verify exact raw webhook bytes, deduplicate provider event IDs and normalize subscription snapshots.
4. **Account and workspace service** — identity mapping, workspace ownership, role enforcement, invitation delivery and deletion/export design. This is gated by the product/security architecture review.
5. **Hosted Team Workspace MVP** — authenticated invitations, roles, project registry and metadata-only shared run index, only after Gate 1 and Gate 3.
6. **Pro trend views** — a local read-only aggregation prototype now exists behind the `workspace_trends` entitlement; hosted dashboards and bounded retention controls remain gated on repeated buyer demand and data-handling approval.
7. **Billing activation** — hosted checkout, subscription management and customer portal only after provider selection, security review, legal/tax readiness and an approved pilot.
8. **Enterprise controls** — only when a specific buyer demonstrates the need and the support/operations model is sustainable.

Do not build the checkout UI before the account, entitlement, webhook and data-flow boundaries are settled.

## 5. Data and security rules

The paid control plane may store only the minimum metadata required for the selected feature:

- opaque internal account and workspace IDs;
- provider customer/subscription/product/price identifiers;
- plan, subscription status, billing period and entitlement timestamps;
- run IDs, scenario IDs, timestamps, status, bounded metrics and evidence references;
- workspace membership, role assignments and administrative audit events.

Never upload by default:

- webhook payloads or business data;
- request/response bodies or raw HTTP headers;
- authorization values, API keys, HMAC secrets or provider credentials;
- full investigation source records when a safe metadata projection is sufficient.

No hidden analytics or telemetry. Any future telemetry requires explicit opt-in, a documented schema, retention/deletion rules and a privacy review.

## 6. Success measures

Before pricing or broad launch, measure:

- clean install to first successful local run;
- independent users who complete an application-level test;
- repeat runs and CI adoption;
- teams using shared project/report workflows;
- time saved during investigation and collaboration;
- pilot activation, retention, support hours and renewal intent.

Stars, downloads and positive comments do not establish willingness to pay.

## 7. Current implementation status

| Component | State |
|---|---|
| Edition/feature hypothesis | Documented proposal |
| Subscription domain models | Prototype in services/subscription-core/ |
| Plan/feature catalog | Prototype; no prices or provider product IDs |
| Entitlement evaluation | Prototype; no production enforcement |
| Subscription-to-Team feature bridge | Local facade prototype; no production authorization |
| Pro personal workspace facade | Local sole-owner facade prototype; no hosted identity or production tenant isolation |
| Cross-project workspace trends | Local read-only aggregation prototype gated by `workspace_trends`; no hosted dashboard or production authorization |
| Workspace analytics UX | Design-only proposal; no dashboard UI implemented or approved |
| Account and identity architecture | Design-only proposal; no identity service or hosted tenant isolation implemented |
| SQLite subscription snapshot store | Prototype; metadata-only |
| Provider signature verification | Not implemented |
| Paddle / Stripe adapter | Not implemented; no provider selected |
| Checkout / customer portal | Not implemented |
| Local Team workspace domain | Local-only prototype in services/team-workspace/; not production |
| Invitations, role checks, projects and run index | Local prototype only; no identity service, email delivery or hosted sync |
| User accounts / workspace service | Not implemented |
| Hosted control plane | Not implemented |
| Production subscriptions | Not available |

See [Subscriptions Architecture](SUBSCRIPTIONS_ARCHITECTURE.md) for provider and webhook design constraints.
