# HookStorm Project Context

## Product in one paragraph

HookStorm is a local-first Python platform for testing webhook receiver reliability under controlled failure conditions and investigating delivery incidents using bounded, source-attributed evidence. It has a shared Python execution core exposed through CLI, local browser UI, optional desktop, pytest, GitHub Action and MCP interfaces.

## Core architecture

- Core validation and safety: config.py, safety.py, doctor.py.
- Delivery and fault injection: runner.py, retry.py, provider/signature modules.
- Results and persistence: report.py, history.py.
- Interfaces: cli.py, ui.py, desktop.py, pytest plugin, GitHub Action and MCP adapters.
- Investigation: provider/receiver evidence adapters, correlation, timeline, diagnostics and investigation reports.

Read docs/architecture.md for the maintained architecture map. The list above is an orientation aid, not a substitute.

## Non-negotiable invariants

- Loopback-only defaults; remote targets require existing explicit opt-ins.
- Never weaken SSRF protection, DNS pinning, Host/Origin checks, TLS validation, path containment, timeouts or replay safeguards.
- Keep one Python execution core. UI, desktop and MCP are adapters, not alternate execution engines.
- Keep retries bounded and deterministic; do not sleep after the final attempt.
- Keep investigation read-only by default. Replay remains a separately confirmed, restricted side effect.
- Preserve evidence provenance. Provider observations, receiver evidence and local runs are distinct evidence types.
- Do not persist payloads, response bodies, authorization headers, secrets or unbounded provider records in ordinary history/reports.
- Preserve compatibility for YAML scenarios, CLI commands, result/report JSON, SQLite history, generated workflows and public interfaces.
- Do not claim production readiness, adoption, revenue, legal clearance or release status without direct evidence.

## Product and commercial boundaries

The active phase must always be read from docs/ROADMAP.md. Open-core is a strategy proposal, not permission to move MIT Community features behind a paywall. Do not start hosted SaaS, telemetry, cloud sync, production billing, identity services or proprietary code paths unless the roadmap and applicable commercial/legal gates explicitly permit them.

## Repository shape

- src/hookstorm/: Python package and shared execution core.
- tests/: unit, integration, interface, packaging and platform tests.
- docs/: roadmap, architecture, phase plans, commercial and release evidence.
- .github/workflows/: CI, scenario integration, release and platform workflows.
- scripts/: packaging, artifact and platform verification utilities.

Use the live repository tree for exact paths; do not assume this summary is exhaustive.
