# When a webhook handler commits the event but the acknowledgement is lost

A webhook endpoint can return a timeout to its sender even after the business operation has committed.

That distinction matters. A sender cannot infer from a missing HTTP acknowledgement that the receiver did nothing. It may retry the same event, and the receiver must recognize the duplicate without applying the business effect twice.

This is the failure mode behind HookStorm's **commit-then-drop** example. It is a small, reproducible way to test an invariant that a happy-path request test does not cover.

## The failure sequence

Consider an `order.created` event:

1. The receiver accepts the event and writes the order/event record.
2. The database transaction commits.
3. The receiver closes the connection before the HTTP response reaches the sender.
4. The sender sees a transport failure and retries the same event.
5. The receiver recognizes the already-processed event ID and acknowledges the duplicate without repeating the side effect.

The sender knows only that it did not receive an acknowledgement. It does not know whether the receiver committed the operation. The receiver's idempotency behavior is what makes the retry safe.

## Reproduce it locally

HookStorm is a local-first CLI. This walkthrough uses the repository's in-memory demo receiver; it does not contact a payment provider or an external endpoint.

Requirements: Python 3.11 or newer.

Install HookStorm from the repository:

```bash
git clone https://github.com/blvxx/HookStorm.git
cd HookStorm
python -m venv .venv
source .venv/bin/activate
python -m pip install .
```

On Windows PowerShell, create and activate the environment with:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
```

### Terminal 1: start the example receiver

```bash
python examples/receiver.py
```

It listens on `127.0.0.1:8000`. The example receiver keeps its demonstration business state in an in-memory SQLite database and exposes a read-only state probe at `/__hookstorm/state`.

### Terminal 2: validate and run the scenario

```bash
hookstorm validate examples/commit-then-drop.yaml

hookstorm run examples/commit-then-drop.yaml \
  --target http://127.0.0.1:8000/webhook/commit-then-drop \
  --format html \
  --output commit-then-drop-report.html
```

Open `commit-then-drop-report.html` in a browser.

The scenario uses a stable event ID, allows up to three total attempts, expects the retry to be acknowledged as a duplicate, and probes the receiver's resulting state after delivery.

## What a successful result proves

For this fixture, a successful run should demonstrate all of the following:

- The receiver committed the first delivery before dropping the acknowledgement.
- HookStorm observed the transport failure and retried the same event.
- The receiver returned a successful response for the duplicate.
- The duplicate response reported `duplicate: true` and `effect_applied: false`.
- The read-only post-run probe returned `processed_events: 1`.

The state assertion is important. A sequence of HTTP 200 responses alone does not establish that the business side effect happened once. The receiver's state probe makes the business invariant observable.

## Adapt the scenario to your own receiver

Only use an endpoint you own or are explicitly authorized to test. Start with a local development instance or an isolated staging tenant and synthetic data.

For an application-level test:

1. Choose one event that has a stable provider event ID.
2. Make the receiver's idempotency behavior observable in test state.
3. Ensure the idempotency record and the business side effect are committed atomically in your application's transaction boundary.
4. Add a read-only verification endpoint or test fixture that can assert the final state without changing it.
5. Adapt the YAML payload, target path, and expected response fields to your receiver.
6. Run the scenario before relying on the integration in production.

A unique constraint on the provider event ID is a common building block, but it is not sufficient if the idempotency record and the business side effect can commit independently. Test the actual transaction boundary and any concurrent duplicate behavior that matters to your application.

## What this test does not prove

This demonstration is deliberately bounded:

- The included receiver is a test fixture, not your application's database or transaction code.
- A successful local run is not a universal exactly-once delivery guarantee.
- The example does not test every provider's retry schedule or delivery semantics.
- It does not contact GitHub, Stripe, Shopify, or any production delivery API.
- It does not prove that a receiver is safe under arbitrary concurrent writes or failures outside the tested path.

HookStorm is a test runner, not a webhook relay, inbox, production queue, or provider redelivery service. Its goal is to make failure scenarios repeatable and the receiver's assertions visible.

## Try it

Start with the [HookStorm README](https://github.com/blvxx/HookStorm) and the [scenario format reference](../scenario-format.md). The [end-to-end MCP walkthrough](../demo-walkthrough.md) shows a separate, local investigation flow using sanitized receiver evidence.

Feedback is especially useful from engineers who own webhook consumers: which delivery failure is hardest to reproduce in your current test suite, and what business-state assertion would convince you that a retry was safe?
