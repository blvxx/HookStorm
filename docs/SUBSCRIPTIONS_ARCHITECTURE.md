# HookStorm Subscriptions and Billing Architecture

**Status:** Design plus isolated subscription and Team workspace domain prototypes; no payment provider connected.  
**Last checked:** 8 December 2026  
**Subscription prototype:** [services/subscription-core/](../services/subscription-core/README.md)  
**Team workspace prototype:** [services/team-workspace/](../services/team-workspace/README.md) and [domain architecture](TEAM_WORKSPACE_ARCHITECTURE.md)  
**Product scope:** [PAID_PRODUCT_SPEC.md](PAID_PRODUCT_SPEC.md)  
**Account / tenant design:** [ACCOUNT_IDENTITY_ARCHITECTURE.md](ACCOUNT_IDENTITY_ARCHITECTURE.md)  
**Analytics UX design:** [WORKSPACE_ANALYTICS_UX_SPEC.md](WORKSPACE_ANALYTICS_UX_SPEC.md)

## 1. Boundaries

Subscriptions belong to a future paid control plane, not the Community execution core.

- The Community CLI and local UI do not require accounts, online activation, billing checks or a network connection to function.
- The control plane does not execute webhook scenarios. It may grant access to collaboration/reporting services; it must call the same HookStorm execution core for any test execution.
- Payment provider adapters are isolated behind a provider-neutral domain interface.
- Entitlements are evaluated server-side against authenticated internal account IDs.
- The browser/client must never be trusted to assert its own plan, role, paid status or account_id.
- The billing service must not receive webhook test payloads, response bodies, authorization headers or signing secrets.

The subscription-core package is MIT-licensed along with this public repository. It is an open domain component, not a protected commercial codebase and not a production billing service.

## 2. Current prototype

The first domain increment is intentionally local-only and provider-neutral:

- Normalized lifecycle states: trialing, active, past_due, paused, canceled, expired and unpaid.
- Proposed Pro / Team / Enterprise plan-to-feature map, with no prices or provider IDs.
- Server-side entitlement evaluation; unknown plans/features, missing billing-period start/end boundaries and future-dated period starts fail closed.
- SQLite subscription snapshots and provider event receipts.
- Deduplication key: provider + event ID. A repeat with matching event type and a non-null, matching payload fingerprint is a duplicate; a conflicting event type/fingerprint or missing fingerprint is ambiguous.
- Conflicting duplicate deliveries are retained in a separate metadata-only `event_conflicts` receipt table; raw webhook bodies are never stored, and the conflicting snapshot is not applied. A duplicate cannot be confirmed without a non-null fingerprint. Once an event ID is ambiguous, every replay remains ambiguous until a separate upstream reconciliation workflow resolves the conflict.
- Stale provider snapshots cannot overwrite newer subscription state.
- Different snapshots with the same provider timestamp are marked ambiguous rather than guessed.
- Only allowlisted identifiers and event metadata are persisted; raw webhook bodies are not accepted.
- POSIX database files are set to owner-only permissions (0600).

The prototypes do not implement a public endpoint, customer authentication, checkout, invoices, provider API calls, live/sandbox credentials, hosted storage, telemetry or production paid-feature enforcement. A local-only feature-gated Team workspace facade is described below.

## 2.1 Local Team workspace domain prototype

A separate local-only package now prototypes the proposed collaboration domain. It is not part
of subscription-core and does not change the Community runner or loopback UI server.

- Workspace create/rename/archive and single-owner creation.
- Owner/admin/member/read-only viewer roles, with explicit privilege boundaries.
- High-entropy invitations whose SHA-256 digests are stored; tokens expire and can be accepted once.
- Project registry and workspace-scoped queries.
- Run summaries restricted to status, timestamps, bounded metrics and opaque evidence references.
- Append-only membership/administrative audit events.
- Basic membership count for future seat accounting; no plan quota or seat limit is assumed.

The local store receives opaque user IDs from a trusted caller but does not authenticate those
identities. It does not deliver invitations, expose a network endpoint, synchronize data, or provide
production tenant isolation. Do not connect it to the existing loopback UI server or use it for
real customer provisioning. See [TEAM_WORKSPACE_ARCHITECTURE.md](TEAM_WORKSPACE_ARCHITECTURE.md).

This prototype is a technical foundation only. It does not pass Gate 1 or Gate 3 and does not
authorize hosted storage, identity services, production paid access enforcement, or a customer pilot.

## 2.2 Local subscription-to-workspace entitlement bridge

The workspace package exposes an `EntitledWorkspaceStore` facade that accepts a structural
`FeatureChecker`. The subscription package exposes `SubscriptionFeatureChecker`, which binds
the current normalized subscription snapshot to the existing plan catalog and fail-closed
lifecycle evaluator.

- `personal_workspace` gates the local Pro facade for sole-owner workspace lifecycle,
  project registry and personal metadata-only run-summary operations. The facade deliberately
  omits Team membership, invitation, role, seat and administrative-audit operations.
- `workspace_trends` separately gates the read-only cross-project trend service. Trend reads
  require both `personal_workspace` and `workspace_trends`.
- Pro includes `personal_workspace` and `workspace_trends` in the proposed catalog.
- `team_workspaces` gates shared workspace lifecycle, members, invitations, roles, project
  registry and administrative audit reads.
- `shared_run_history` separately gates creation and reading of shared run summaries. Team
  and Enterprise include the Pro features plus their respective collaboration/enterprise features.
  Community capabilities are not represented in this gate and remain independent.
- Expired, paused, unpaid, unknown or missing subscriptions deny access. Past-due access follows
  only the configured grace-period end; cancellation retains access only through the paid-through
  period.
- The facade fails closed unless the checker returns the literal boolean `True`.

The packages communicate through a small structural protocol; neither imports the other's
implementation. The workspace CI installs both local packages and runs integration tests across
Python 3.11–3.14. This is local prototype composition only: the low-level repository can still
be called directly, and there is no authenticated account service or hosted enforcement boundary.
Do not use it to provision real customers.


## 3. Canonical subscription state

A normalized snapshot contains:

- opaque internal account ID and product ID;
- provider name and provider subscription ID;
- HookStorm plan ID;
- normalized status;
- provider-updated timestamp;
- billing period start/end;
- cancellation-at-period-end flag;
- optional server-configured grace-period end.

The local account ID must come from an authenticated identity mapping on the server. It must never be accepted from a request body or a client-controlled header.

### Access policy

- a future billing-period start denies every paid entitlement until that start boundary is reached.
- active and trialing: grant plan features only after the known billing period has started and before it ends.
- past_due: grant access only until a server-configured grace-period end.
- canceled: preserve access only until the paid-through period end.
- paused, unpaid, expired, unknown plan, unknown feature or missing billing-period start/end: deny paid entitlements.
- Community capabilities remain available regardless of this decision.

Grace period length, trial length, prices, seat minimums and refunds/dispute behavior remain product decisions. None are hard-coded as commercial commitments in the prototype.

## 4. Provider event processing

The integration sequence must be:

1. Receive the provider webhook over HTTPS at a dedicated billing endpoint.
2. Preserve the exact raw request bytes before any JSON parsing or re-serialization.
3. Verify the provider signature and timestamp using the provider's recommended SDK or a reviewed implementation.
4. Extract a provider event ID and a normalized subscription snapshot; do not persist the raw event body.
5. Authenticate/map the provider customer or checkout reference to an existing internal account. Do not trust a client-supplied account ID.
6. Store the event ID and normalized snapshot atomically. Matching duplicates are no-ops; an event ID previously marked ambiguous must remain ambiguous on replay until explicit upstream reconciliation.
7. Ignore provably stale snapshots. If equal timestamps contain conflicting states, fetch/reconcile the provider's latest state rather than guessing.
8. Return an acknowledgement promptly after durable acceptance; perform any expensive downstream work asynchronously.
9. Reconcile subscriptions periodically against the provider API once a real adapter and operational process exist.

A checkout success redirect is only user-interface feedback. It does not grant paid access. The entitlement changes only after a trusted provider event or a reconciled provider snapshot.

## 5. Provider assessment

### Paddle — candidate for sandbox evaluation

Paddle's current subscription webhook guide identifies the key provisioning events: transaction.completed, subscription.created and subscription.updated. The latter covers changes such as renewals, upgrades, downgrades, pauses, resumes and cancellations. Official docs: [Paddle subscription lifecycle webhooks](https://developer.paddle.com/webhooks/).

Paddle's signature guidance requires the exact raw body and the Paddle-Signature header. It describes HMAC-SHA256 verification over timestamp + raw body, a timestamp tolerance, and using the SDK helper where possible. It also recommends recording event IDs, accepting quickly and processing asynchronously. Official docs: [Paddle signature verification](https://developer.paddle.com/webhooks/about/signature-verification/).

Paddle is a candidate, not a decision. Seller eligibility, supported country, product classification, payout, settlement currency and contractual terms must be checked against the actual legal seller entity before integration.

### Stripe — candidate subject to seller eligibility

Stripe Managed Payments is presented for digital goods and software subscriptions and acts as merchant of record for supported transactions, handling indirect tax, fraud, disputes and transaction-level customer support. It also supports subscription flows through Stripe Checkout/Billing and a customer subscription-management experience. Official overview: [Stripe Managed Payments](https://stripe.com/managed-payments).

Eligibility and feature coverage depend on the seller's country, product and account approval. Do not assume availability from the developer's current physical location.

### Lemon Squeezy — do not select for a new integration

Lemon Squeezy's official migration notice says it stopped accepting new sign-ups on 16 November 2026 and will stop processing transactions, including subscription renewals, on 31 March 2027. That makes it unsuitable as the foundation for a new long-lived subscription integration. Official notice: [Lemon Squeezy migration and shutdown](https://docs.lemonsqueezy.com/migration).

### Provider decision gate

Before selecting a provider, document:

- legal seller entity and country of incorporation/registration;
- eligibility for the provider's merchant-of-record or payment product;
- supported customer countries, currencies and payment methods;
- fees, payout timing, refund/dispute handling and renewal behavior;
- tax/VAT obligations and who is the merchant of record;
- cancellation, invoice, customer portal and subscription-migration support;
- data processing, retention and customer support responsibilities.

No provider has been selected and no account has been created.

## 6. Future service API (not implemented)

The eventual service may expose endpoints with authenticated access:

- GET /v1/plans — public plan metadata, excluding unpublished prices.
- POST /v1/checkout-sessions — create a provider-hosted checkout for an authenticated account.
- POST /v1/webhooks/{provider} — verify, deduplicate and normalize provider events.
- GET /v1/me/subscription — return the authenticated account's subscription state.
- GET /v1/me/entitlements — return server-calculated entitlements.
- POST /v1/customer-portal-sessions — create a provider-hosted customer portal session.
- GET /v1/workspaces/{workspace_id} — only after workspace authorization is implemented.

These endpoints must not be added to the existing loopback-only HookStorm UI server. The local UI and future hosted control plane have different authentication, network and threat-model requirements.

## 7. Account identity and workspace analytics designs (design-only)

Two proposal documents now describe the future account/tenant boundary and the proposed Pro
analytics experience:

- [ACCOUNT_IDENTITY_ARCHITECTURE.md](ACCOUNT_IDENTITY_ARCHITECTURE.md) defines OIDC identity mapping,
  server-side sessions, tenant isolation, role checks, entitlement checks, billing trust boundaries,
  data minimization and the minimum threat model.
- [WORKSPACE_ANALYTICS_UX_SPEC.md](WORKSPACE_ANALYTICS_UX_SPEC.md) defines the dashboard information
  architecture, metric definitions, empty/truncated/error states and a proposed authenticated API
  contract.

These are review artifacts only. They do not select an identity or payment provider, approve
hosting, permit customer onboarding, or pass Gate 0–3. The current trends implementation remains a
local read-only prototype without a dashboard UI or hosted account service. Do not implement the
proposed public API, OIDC, checkout, or hosted data store until the commercial and security gates
are explicitly approved.

## 8. Required production controls

Before a sandbox or production provider adapter can be released:

- dedicated webhook secret storage and rotation;
- signature verification against raw bytes and timestamp/replay protection;
- request-size and content-type limits;
- idempotent event inbox with durable acceptance; same-ID deliveries with conflicting event type or payload fingerprints must be marked ambiguous and must not apply a second snapshot;
- stale-event and ambiguous-event reconciliation;
- provider API timeouts, retry/backoff and rate limits;
- secret redaction, no payment-card data storage, no raw webhook retention by default;
- account/customer mapping protected against cross-account access;
- server-side entitlement and workspace authorization tests;
- deletion/export/retention policies and backup/recovery tests;
- sandbox end-to-end testing and documented operational runbooks;
- approved legal/tax/data-processing terms before live transactions.

Do not use the local subscription-core prototype as a production webhook endpoint or as the sole control that protects paid resources.
