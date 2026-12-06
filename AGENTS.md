# AI Agent Instructions — HookStorm

This file is the repository-level operating guide for every AI coding agent and assistant. Read it before proposing or changing code.

## Required first reads

1. `docs/ROADMAP.md` — the authoritative product vision, phase order, scope, acceptance criteria, non-goals, and execution log.
2. `docs/architecture.md` — current architecture and security boundaries.
3. The relevant module documentation and tests before changing behavior.
4. `CONTRIBUTING.md` for repository conventions.

The roadmap is the single source of truth for priorities. Do not invent a parallel roadmap or skip the active phase without explaining the reason and recording an agreed change.

## Current project direction

- Product: local-first webhook reliability testing and evidence-bounded incident investigation.
- Strategic model: **one Python execution core with CLI, browser UI, optional desktop, pytest, GitHub Action, and MCP interfaces**.
- Current phase: **Phase 2 — Guided local workflow**. Phase 1 — Core hardening — is complete; the roadmap is authoritative for the remaining Phase 2 acceptance gates and the transition to Phase 3.
- Do not start hosted SaaS, rewrite the engine, or add unrelated feature families while Phase 2 is active.

## Non-negotiable engineering rules

- Preserve loopback-only defaults. Remote HTTPS and remote plaintext HTTP require their existing explicit opt-ins. Never weaken SSRF, DNS pinning, Host/Origin, TLS, path-containment, timeout, or replay protections to make a test pass.
- Keep delivery, retry, scenario validation, signing, assertions, history, and security decisions in the Python core. UI, desktop and MCP must not implement parallel execution engines.
- Preserve deterministic behavior. New jitter or random behavior must be opt-in and reproducible with an explicit seed. Concurrent execution must not make seeded results depend on scheduler ordering.
- Keep retries bounded. Do not sleep after the last attempt. Account for worst-case retry delays in run-duration validation.
- Support HTTP `Retry-After` as delta-seconds and HTTP-date only with explicit documented limits and tests.
- Treat provider delivery records, receiver logs, telemetry and local runs as different evidence types. Never promote provider observations or missing logs into a confirmed receiver root cause.
- Replay is a side-effecting operation. Keep it separate from read-only investigation, explicit-confirmation gated, identity-checked, target-restricted, and protected by pre/post business-state checks where required.
- Do not persist request payloads, response bodies, authorization headers, secrets, or unbounded provider records in history or ordinary reports. Review every schema/result/history change for redaction.
- Preserve backwards compatibility for existing YAML scenarios, CLI commands, result/report JSON, SQLite history and generated workflows. If a change requires migration or a schema version bump, add it deliberately and document it.
- Never claim production readiness, live-provider success, independent adoption, or a released version without direct evidence.
- Never publish to PyPI, change repository security settings, or enable external side-effecting integrations without an explicit user request for that specific action.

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

For MCP changes, install `.[mcp]` and run the relevant MCP/provider tests. For desktop changes, install `.[desktop]` and follow the Windows desktop workflow. Record when a check could not be run.

## How to communicate status

Use exact labels: planned, implemented, locally tested, CI verified, released. Distinguish them clearly. If an operation could affect external systems, data, credentials, releases or deployments, inspect its blast radius first and preserve the repository's explicit safety gates.
