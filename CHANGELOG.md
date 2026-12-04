# Changelog

## Unreleased

_No changes yet._

## 0.1.0a5 — CI integrations and provider signatures (2026-12-04)

- Retain the guided `hookstorm quickstart` first-run flow, which runs a local retry/duplicate self-test, saves an HTML report, and creates a starter scenario without contacting external endpoints.
- Preserve the bilingual onboarding updates and scenario catalog introduced in 0.1.0a4.
- Add a reusable composite GitHub Action that installs an exact published HookStorm version and runs a scenario with HTML, JSON, or JUnit output.
- Add a pytest plugin with an auto-discovered `hookstorm` fixture, environment-backed target/secret configuration, and safe remote-target opt-ins.
- Add Slack v0 request signing and Telegram Bot API shared-secret header support; Telegram is explicitly a secret-token header, not an HMAC signature.
- Add GitHub Pages demo publishing that generates a real self-contained report against a temporary loopback receiver, plus a VHS terminal recording script.
- Expand provider signature examples, tests, and integration documentation.

## 0.1.0a4 — Guided first run (2026-12-01)

- Add `hookstorm quickstart` to run a local retry/duplicate self-test, save an HTML report, and create a starter scenario in one command without contacting external endpoints.
- Make the default generic starter unsigned (`signature: none`) so first-time users can validate their setup without configuring a signing secret; provider-specific templates remain signed.
- Add bilingual onboarding updates and a scenario catalog covering retries, duplicates, ordering, timeouts, idempotency, acknowledgement loss, fault injection, and provider signatures.
- Extend installed wheel/source-distribution smoke tests to exercise the quickstart flow.

## 0.1.0a3 — Local receiver preflight (2026-12-01)

- Add a receiver readiness check to the local UI. It verifies TCP reachability for loopback targets without sending a webhook event and provides actionable guidance when the receiver is not running.
- Add a three-step Quickstart panel to the local UI for first-time users.
