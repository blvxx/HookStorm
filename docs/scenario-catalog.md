# Scenario catalog

HookStorm ships ready-made YAML examples for common webhook failure modes and provider signature formats. Start with `hookstorm quickstart` for the safe first run, then choose a scenario below.

> **Safety:** scenario files send real HTTP requests when you run them. Retries, duplicates, and fault-injection tests can cause repeated requests or business side effects. Use a receiver you own, synthetic data, and an isolated test/staging environment. Read the YAML before running it.

## Delivery and reliability

| File | What it checks | Notes |
|---|---|---|
| [payment-retry.yaml](../examples/payment-retry.yaml) | Receiver returns a retryable HTTP error (the included demo receiver returns 503 once), then accepts a retry | Good first end-to-end scenario |
| [duplicate-delivery.yaml](../examples/duplicate-delivery.yaml) | Sends the same event ID again and checks the receiver's duplicate response | Use to verify idempotency |
| [out-of-order.yaml](../examples/out-of-order.yaml) | Delivers created/paid/fulfilled events in reverse order | Checks whether consumers tolerate reordering |
| [timeout.yaml](../examples/timeout.yaml) | Uses a short timeout and retries a slow receiver | Tune the timeout for your own provider contract |
| [scheduled-events.yaml](../examples/scheduled-events.yaml) | Starts three events at 0, 250, and 500 ms offsets with bounded concurrency | Useful for rollout and timing behavior |

## Ambiguous acknowledgements and idempotency

| File | What it checks | Notes |
|---|---|---|
| [commit-then-drop.yaml](../examples/commit-then-drop.yaml) | Receiver commits the effect but drops the HTTP acknowledgement; the retry must not apply it twice | Includes a read-only state verification probe |
| [idempotency-verification.yaml](../examples/idempotency-verification.yaml) | Re-delivers the same event and verifies the receiver's processed-event count | Uses the included demo receiver's local state endpoint |
| [deterministic-fault-injection.yaml](../examples/deterministic-fault-injection.yaml) | Injects a pre-send connection error, then acknowledgement loss after processing | Requires receiver support for the included local state probe |

## Signatures and authentication

| File | What it checks |
|---|---|
| [invalid-signature.yaml](../examples/invalid-signature.yaml) | Receiver rejects an invalid HMAC signature (expected HTTP 401) |
| [github-signature.yaml](../examples/github-signature.yaml) | GitHub-compatible `X-Hub-Signature-256` |
| [stripe-signature.yaml](../examples/stripe-signature.yaml) | Stripe-style timestamped HMAC signature |
| [shopify-signature.yaml](../examples/shopify-signature.yaml) | Shopify-compatible Base64 HMAC signature |
| [standard-webhooks.yaml](../examples/standard-webhooks.yaml) | Standard Webhooks v1 signature over event ID, timestamp, and raw body |
| [standard-webhooks-stale-timestamp.yaml](../examples/standard-webhooks-stale-timestamp.yaml) | Correctly signed event with a timestamp outside the five-minute tolerance |

Signed scenarios read their secret from the configured environment variable (by default `HOOKSTORM_SECRET`). Use a test secret; never put a real secret in a scenario file, commit, or terminal transcript.

## Run one locally

From the repository checkout, start the included standard-library receiver in a second terminal:

```bash
python examples/receiver.py
```

Then run a scenario against its loopback endpoint:

```bash
hookstorm validate examples/payment-retry.yaml
hookstorm run examples/payment-retry.yaml --target http://127.0.0.1:8000/webhook/flaky
```

Scenarios containing a `verify:` section may call the included receiver's local state endpoint at `127.0.0.1:8000`. Review or change those URLs before using a different receiver.

For the generated GitHub Actions/GitLab CI setup, see [project onboarding](onboarding.md) and [CI integration](ci-integration.md).