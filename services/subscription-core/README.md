# HookStorm Subscription Core (prototype)

This isolated package is the first implementation increment for future Pro, Team, and
Enterprise subscriptions. It contains a provider-neutral subscription domain, an entitlement
catalog, SQLite persistence, and idempotent provider-event processing.

## What is implemented

- Normalized subscription states: trialing, active, past due, paused, canceled, expired, unpaid.
- A proposed Pro / Team / Enterprise feature catalog. It contains no prices or provider product IDs.
- Server-side entitlement evaluation with fail-closed behavior for unknown plans, missing billing-period
  start/end boundaries, future-dated period starts, expired subscriptions, paused subscriptions,
  and unpaid subscriptions.
- Configurable grace-window support through an explicit grace-period end timestamp.
- SQLite snapshots and webhook-event deduplication by provider + event ID; conflicting duplicate metadata/payload fingerprints are marked ambiguous, retained as metadata-only conflict receipts, and cannot apply a second snapshot. A matching duplicate requires a non-null matching SHA-256 payload fingerprint; missing fingerprints fail closed as ambiguous. An ambiguous event ID stays ambiguous on every replay until an explicit upstream reconciliation process resolves it.
- Protection against stale provider snapshots overwriting newer subscription state.
- An explicit ambiguous result when two different snapshots share the same provider timestamp.
- Metadata-only event storage. The store does not accept or persist raw webhook bodies, card data,
  emails, authorization headers, access tokens, or customer payloads.
- Existing SQLite databases gain the metadata-only `event_conflicts` table when opened by this version;
  existing subscription snapshots and processed-event receipts are retained. The migration path is covered by a regression test.
- Owner-only database file permissions on POSIX systems.

## What is not implemented

- No checkout page, payment form, billing API, provider SDK, Paddle/Stripe connection, customer
  portal, recurring charge, invoice generation, account login, cloud storage, telemetry, or hosted
  service.
- No live or sandbox merchant credentials are needed.
- The package does not connect to the HookStorm CLI runner and does not change Community behavior.
- It is not production-ready and must not be used to provision real customers.

Provider adapters must verify the exact raw webhook bytes and signature before constructing a
ProviderEvent with signature_verified set to true. The provider adapter must map the provider's
event to a complete normalized subscription snapshot. The application must derive account_id from
an authenticated server-side identity mapping; never accept it from an untrusted request body or
client header.

## Run tests

From this directory:

    python -m pip install -e ".[dev]"
    python -m unittest discover -s tests -v

The prototype uses only the Python standard library at runtime. It is intentionally separate from
the main HookStorm package and does not alter its dependencies or CLI.
