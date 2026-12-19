# AI Agent Instructions — HookStorm

This file is the repository-level operating guide for every AI coding agent and assistant. Read it before proposing or changing code.

## Required first reads

1. `docs/ROADMAP.md` — the authoritative product vision, phase order, scope, acceptance criteria, non-goals, and execution log.
2. `docs/PROJECT_AUDIT.md` — latest repository-level findings, verification evidence and known gaps.
3. `docs/DEVELOPMENT_PLAN.md` — execution checklist derived from the roadmap; do not treat it as a replacement for the roadmap.
4. `docs/COMMERCIAL_STRATEGY.md` — the proposed open-core direction, target segments, commercial boundaries, and product hypotheses.
5. `docs/COMMERCIAL_EXECUTION_PLAN.md` — the ordered commercial gates, current gate status, evidence rules, and instructions for all AI agents. Use `docs/COMMERCIAL_EXECUTION_PLAN.ru.md` as the Russian companion.
6. `docs/PAID_PRODUCT_SPEC.md`, `docs/SUBSCRIPTIONS_ARCHITECTURE.md` and `docs/TEAM_WORKSPACE_ARCHITECTURE.md` — proposed paid scope and the local-only subscription/workspace prototype boundaries.
7. `docs/WORKSPACE_ANALYTICS_UX_SPEC.md` and `docs/ACCOUNT_IDENTITY_ARCHITECTURE.md` — design-only UX and tenant-security proposals; they do not authorize implementation or change commercial gate status.
8. `docs/LICENSING.md` — current MIT position, contributor-rights limits, and rules for any future proprietary work.
9. `docs/LICENSING_AUDIT.md` — dated preliminary repository audit, its evidence, desktop licensing concerns, and unresolved checks.
10. `docs/architecture.md` — current architecture and security boundaries.
11. The relevant module documentation and tests before changing behavior.
12. `CONTRIBUTING.md` for repository conventions.

The roadmap is the single source of truth for engineering priorities and phase order. Commercial strategy does not authorize skipping roadmap gates or starting a hosted service. The licensing document does not itself grant ownership or relicense any code.

## Current project direction

- Product: local-first webhook reliability testing and evidence-bounded incident investigation.
- Strategic model: **one Python execution core with CLI, browser UI, optional desktop, pytest, GitHub Action, and MCP interfaces**.
- Current phase and acceptance criteria: always read `docs/ROADMAP.md`; do not duplicate a phase status here because it can become stale.
- Commercial direction: open-core is a proposal. Existing public Community code remains under its published MIT license. Pro and Enterprise features are hypotheses, not current releases.
- Do not start hosted SaaS, cloud synchronization, centralized paid infrastructure, telemetry, or a second execution engine until the roadmap and user-validation gates explicitly permit the work.
- The Workspace Analytics UX and Account/Identity architecture documents are design proposals only. They do not pass Gate 0–3 and must not be interpreted as permission to build a dashboard, OIDC login, account service, cloud storage, checkout, or a billing integration.
- The product owner has explicitly authorized a local-only, provider-neutral subscription-domain prototype under `services/subscription-core/` and an isolated local-only Team workspace domain prototype under `services/team-workspace/`. The workspace prototype may model opaque local identities, roles, one-time invitations, sanitized project/run metadata and append-only audit events in a local SQLite database. This narrow exception does not pass any commercial gate and must not add provider SDKs, checkout, public HTTP endpoints, real or sandbox credentials, customer PII, an identity service, invitation email delivery, hosted storage, telemetry, cross-device sync, or production entitlement/authorization enforcement.
- Keep the public Community product useful; do not move existing MIT features behind a paywall.

## Non-negotiable engineering rules

- Preserve loopback-only defaults. Remote HTTPS and remote plaintext HTTP require their existing explicit opt-ins. Never weaken SSRF, DNS pinning, Host/Origin, TLS, path-containment, timeout, or replay protections to make a test pass.
- Keep delivery, retry, scenario validation, signing, assertions, history, reports, and security decisions in the Python core. UI, desktop and MCP must not implement parallel execution engines.
- Preserve deterministic behavior. New jitter or random behavior must be opt-in and reproducible with an explicit seed. Concurrent execution must not make seeded results depend on scheduler ordering.
- Keep retries bounded. Do not sleep after the last attempt. Account for worst-case retry delays in run-duration validation.
- Support HTTP `Retry-After` as delta-seconds and HTTP-date only with explicit documented limits and tests.
- Treat provider delivery records, receiver logs, telemetry and local runs as different evidence types. Never promote provider observations or missing logs into a confirmed receiver root cause.
- Replay is a side-effecting operation. Keep it separate from read-only investigation, explicit-confirmation gated, identity-checked, target-restricted, and protected by pre/post business-state checks where required.
- Do not persist request payloads, response bodies, authorization headers, secrets, or unbounded provider records in history or ordinary reports. Review every schema/result/history change for redaction.
- Preserve backwards compatibility for existing YAML scenarios, CLI commands, result/report JSON, SQLite history and generated workflows. If a change requires migration or a schema version bump, add it deliberately and document it.
- Never claim production readiness, live-provider success, independent adoption, paid customers, revenue, or a released version without direct evidence.
- Never publish to PyPI, change repository security settings, or enable external side-effecting integrations without an explicit user request for that specific action.
- Do not change licenses, copyright notices, author metadata, or contribution terms without an explicit, reviewed task and the checks in `docs/LICENSING.md`.
- Do not copy Community or third-party code into a proprietary module without verified rights and a dependency/license review.
- Before a proprietary desktop build, resolve the Qt/PySide6 module/license checks and the Inno Setup commercial-use check recorded in `docs/LICENSING_AUDIT.md`.

## Commercial execution rules

- Follow `docs/COMMERCIAL_EXECUTION_PLAN.md` in gate order. The engineering phase order in `docs/ROADMAP.md` remains authoritative and cannot be bypassed by commercial ideas.
- Keep existing Community functionality and notices under the published MIT terms. Do not retroactively move features behind a paywall or imply that MIT prevents commercial forks.
- Gate 1 evidence is required before paid-value validation. Gate 0 rights/distribution evidence is required before proprietary code or paid distribution. Paid infrastructure additionally requires the applicable product/security design gate.
- UX and account/identity architecture proposals are non-binding until the required gates pass. Do not convert a diagram, API sketch or design checklist into production code without a separate approved scope.
- The isolated subscription-domain prototype is allowed only within the narrow owner-authorized limits in `docs/SUBSCRIPTIONS_ARCHITECTURE.md`; it is not live billing, a checkout integration, or a released paid feature.
- Do not connect a payment provider, use sandbox/live credentials, create customer accounts, expose public billing endpoints, or provision paid customer access until the applicable commercial, seller-eligibility, security and legal gates are approved.
- Do not invent prices, customers, testimonials, adoption, revenue, legal clearance, or completion of a gate.
- Do not create hosted storage, telemetry, production billing, a proprietary code copy, or dual-licensing workflow before the required gates pass.
- Do not perform external outreach, send marketing messages, buy licenses, or publish releases without explicit authorization for that specific side effect.
- Update the commercial plan only from verifiable repository, CI, release, rights-review, or recorded user-validation evidence.

## Required implementation workflow

1. Inspect the active branch and latest commit before editing.
2. Identify the relevant current code, tests, schema contracts, docs, and downstream consumers.
3. Write a short implementation plan for non-trivial changes.
4. Make small, reviewable changes. Avoid unrelated formatting churn and giant rewrites.
5. Add tests for success, failure, boundaries, concurrency/cancellation where relevant, and backward compatibility.
6. Run targeted tests first, then the full suite and lint/build gates available in the environment.
7. Inspect diffs and generated artifacts; do not infer test success from code inspection.
8. Update the roadmap execution log and user documentation with exact implemented/verified status.
9. Report commit/PR links, CI links, and unresolved limitations.

## Phase 1 checklist

- Audit retry, timeout, cancellation, concurrency, response handling and fault injection.
- Implement bounded exponential retry, HTTP `Retry-After`, deterministic opt-in jitter and observable retry metadata.
- Classify network/application failures without exposing sensitive data.
- Audit scenario fingerprints and backwards compatibility for new retry options.
- Audit SQLite history schema/versioning, old-database compatibility, atomicity and file permissions.
- Modularize large UI/MCP modules incrementally without changing their public behavior.
- Keep tests, lint, wheel/sdist build, clean-install smoke tests and supported OS/Python matrix green.

Phase 1 is not complete until the acceptance criteria in `docs/ROADMAP.md` are met. Do not mark the phase complete based on partial implementation.

## Useful commands

```bash
python -m pip install -e '.[dev]'
ruff check .
pytest
python -m build --sdist --wheel
python scripts/smoke_wheel.py --all
```

For MCP changes, install `.[mcp]` and run the relevant MCP/provider tests. For desktop changes, install `.[desktop]` and follow the Windows desktop workflow. For real-browser UI checks, install `.[browser-test]`, run `python -m playwright install chromium`, then `pytest browser_tests -q`. This Chromium suite is automated interaction coverage only; it does not complete the manual screen-reader, physical touch-device or cross-OS download checks. Record when a check could not be run.

## How to communicate status

Use exact labels: planned, implemented, locally tested, CI verified, released. Distinguish them clearly. If an operation could affect external systems, data, credentials, releases or deployments, inspect its blast radius first and preserve the repository's explicit safety gates.
