# HookStorm Product Roadmap

**Product owner:** blvxx  
**Product status:** Alpha  
**Source version when this roadmap was recorded:** 0.1.0a5  
**Recorded:** 6 December 2026  
**Strategic direction:** one Python execution core with CLI and local UI, followed by a desktop application; evidence-bounded investigation and MCP remain professional capabilities.

> This is the source of truth for HookStorm priorities and phase order. It describes intended work and acceptance criteria, not features that are already implemented. Update the execution log only when code, tests, CI, or a published release provide evidence.

Russian version: [ROADMAP.ru.md](ROADMAP.ru.md). Commercial execution order: [COMMERCIAL_EXECUTION_PLAN.md](COMMERCIAL_EXECUTION_PLAN.md) (Russian: [COMMERCIAL_EXECUTION_PLAN.ru.md](COMMERCIAL_EXECUTION_PLAN.ru.md)). Paid product scope: [PAID_PRODUCT_SPEC.md](PAID_PRODUCT_SPEC.md); subscriptions architecture: [SUBSCRIPTIONS_ARCHITECTURE.md](SUBSCRIPTIONS_ARCHITECTURE.md); design-only analytics UX: [WORKSPACE_ANALYTICS_UX_SPEC.md](WORKSPACE_ANALYTICS_UX_SPEC.md); design-only account security: [ACCOUNT_IDENTITY_ARCHITECTURE.md](ACCOUNT_IDENTITY_ARCHITECTURE.md). Repository-wide AI instructions: [AGENTS.md](../AGENTS.md).

## 1. Product vision

**HookStorm is a local-first engineering platform for testing webhook reliability, reproducing delivery failures, verifying idempotency, and investigating delivery incidents.**

It must serve two workflows:

1. A developer can run a guided local test, understand the result, and get value without knowing YAML or HTTP internals.
2. An engineer can author exact YAML scenarios, integrate with pytest/CI, or use MCP to investigate a delivery with explicit evidence and proof boundaries.

The CLI, local browser UI, desktop shell, pytest plugin, GitHub Action, and MCP server must use the **same Python execution core**. Do not build a second delivery engine or duplicate retry, validation, or security logic in an interface.

## 2. Product principles and invariant boundaries

1. **Local-first:** loopback is the safe default. Remote targets require explicit opt-in. Never weaken SSRF or DNS-rebinding protections for convenience.
2. **One execution core:** scenario validation, delivery, retries, signing, assertions, history, reports, and security policy belong in the Python core.
3. **Determinism:** fault injection, ordering, timing and random variation must be reproducible. Jitter must be opt-in and support a fixed seed.
4. **Evidence before conclusions:** provider observations, receiver evidence and local runs are different evidence types. Missing logs do not prove that an action did not happen. Do not confirm a root cause without sufficient, consistent receiver-side evidence.
5. **Read-only by default:** investigation must not mutate remote state. Replay is a separate, explicitly confirmed operation with target restrictions and required business-state checks.
6. **Privacy by design:** do not persist payloads, raw response bodies, authorization headers or secrets in history or ordinary reports. Review every schema/result/history change for redaction.
7. **No claims without proof:** local demos, synthetic fixtures and CI do not prove production deployment or independent user adoption.
8. **Backward compatibility:** YAML, result JSON, SQLite history, CLI commands and public APIs require explicit compatibility analysis, migration/schema versioning and tests when changed.
9. **Human-readable UX:** safe defaults, clear help and actionable errors. Advanced YAML/CLI stays available.
10. **No feature inflation:** new feature families must not displace the active phase without an explicit decision recorded here.

## 3. Target architecture

- **Core:** configuration/schema validation, safety, runner, retry policy, signing, assertions, history and reports.
- **Interfaces:** CLI, local HTTP API/browser UI, optional desktop shell, pytest plugin and GitHub Action.
- **Investigation:** provider adapters, receiver evidence adapters, correlation, consistency analysis and investigation exports.
- **MCP:** adapters over existing domain operations; no hidden security bypasses and no duplicate execution logic.
- **Storage:** local scenarios, SQLite history and explicit import/export. Cloud sync is outside the current strategy.

Refactoring should preserve these boundaries: UI should use clear application/service operations; MCP tools should be thin adapters; domain logic must not depend on Qt or HTTP handlers.

## 4. Development phases

### Phase 1 — Core hardening (completed 6 December 2026)

**Goal:** strengthen the existing core and prepare the codebase for safe expansion.

Scope:

- [x] Audit retry, timeout, cancellation, concurrency, response handling and fault injection.
- [x] Add a bounded retry policy: exponential backoff, HTTP `Retry-After`, and configurable jitter with reproducible seed.
- [x] Record the computed retry delay, its source, and whether a configured limit capped it.
- [x] Classify transport and application errors without recording sensitive data.
- [x] Verify absolute deadlines for delivery, verification and the whole run.
- [x] Add tests for retries, concurrency, task cancellation, slow/dripping/oversized responses, malformed headers and edge cases.
- [x] Audit scenario fingerprints and backwards compatibility for new retry options.
- [x] Audit SQLite history schema/versioning, old database compatibility, atomic updates and file permissions.
- [x] Split large UI/MCP modules into logical modules incrementally, without changing public behavior.
- [x] Confirm CI covers tests, lint, wheel/sdist build and clean-install smoke tests.

Retry policy requirements:

- Existing YAML keeps its current behavior when new options are absent.
- Random behavior is disabled by default.
- Jitter must be deterministic with a fixed seed, including across concurrent events.
- `Retry-After` supports delta-seconds and HTTP-date.
- Enforce an explicit upper bound on retry waits. If a server delay is capped by configuration, expose this fact in attempt metadata and document it.
- Never wait after the final attempt.
- Include maximum retry waits in worst-case run-duration validation.
- Keep event ID, payload and idempotent identity unchanged across attempts.

**Phase 1 acceptance criteria:**

- all existing tests pass;
- new retry policy cases have unit and integration coverage;
- existing YAML scenarios still validate unchanged;
- new options are strictly validated and unknown keys rejected;
- supported CI matrix is green;
- history does not persist secrets, payloads or raw response data;
- refactors preserve external behavior and are guarded by regression tests;
- docs specify exact retry delay, deadline and error-category semantics.

### Phase 2 — Guided local workflow (active)

Implementation plan and baseline audit: [PHASE-2-PLAN.md](PHASE-2-PLAN.md).

**Goal:** make the first successful test understandable without YAML or command-line knowledge.

- [x] Scenario Builder forms for event, target, signature, retry, duplicate, ordering and verification.
- [x] Beginner-first builder with collapsed Advanced options; all existing controls remain available.
- [x] Built-in templates for generic, Stripe, GitHub, Shopify, Standard Webhooks, Slack and Telegram.
- [x] Local YAML editor: load existing scenario, edit source, validate/preview, and save a separate copy; unsupported fields are rejected, never silently dropped. Save requires a fresh preview of the exact current YAML and filename; edits invalidate the preview.
- [x] Clearly label the browser UI as loopback-only; authorized staging tests remain an explicit CLI workflow with opt-in.
- [x] Execution progress: event, attempt, HTTP status, latency and retry reason (live progress merged in PR #162).
- [x] Accessible inline field errors with field association, focus movement and screen-reader announcements (PR #165).
- [x] Plain-language guidance for common scenario name/event/ID/status/payload/response fields in English and Russian.
- [x] Bilingual guidance for advanced retry and verification settings, including attempts, Retry-After, concurrency, clock skew, read-only state checks and environment-based credentials.
- [x] Contextual bilingual next steps for preflight failures in scenario, target, URL query, signing secret, verification target/auth and network checks; guidance uses stable check labels/statuses and does not expose secret values or raw exceptions.
- [ ] Complete the remaining contextual next-step hints and manual first-run acceptance gate across startup, scenario selection, preflight, execution, history, downloads, accessibility and narrow-screen behavior. The loopback API integration test covers preview → save → preflight → run → history → HTML report; real-browser and assistive-technology checks remain outstanding.
- [x] Preserve all schema-supported advanced YAML fields through the source editor; reject unknown fields through the canonical validator.

**Acceptance:** a new user completes quickstart without manually editing YAML; advanced YAML remains available; UI has no second execution engine; local server remains loopback-only and validates Host/Origin; tests cover first-run and security behavior.

### Phase 3 — Investigation 2.0

Implementation plan and execution log: [PHASE-3-PLAN.md](PHASE-3-PLAN.md).

**Goal:** make event investigation visual, explainable and source-grounded.

- [x] Unified timeline for provider, receiver, local run and trace observations (timeline provenance verified on main in `5d857bbd`).
- [x] Correlation graph for event ID, provider delivery ID, request ID, trace ID and local run ID (PR #180; evidence-linked, bounded, and read-only).
- [x] Show source, timestamp, completeness, identity match and limitations for every evidence item (source-specific provenance implemented; unknown values remain explicit).
- [x] Distinguish consistent, conflicting, incomplete and insufficient-evidence states through the evidence consistency engine.
- [x] Do not invent a confidence score without a validated method; the unvalidated confidence field was removed in PR #183.
- [x] Incident report with sourced facts, contradictions, confirmed receiver error, unknowns, evidence coverage and safe next steps; confirmed facts include explicit source/evidence references in browser and Markdown views (manual accessibility/browser acceptance remains separate).
- [x] Operator-selected investigation templates for invalid signature, duplicate payment/order, missed acknowledgement, ordering, timeout and downstream failure (PR #181; checklist only, no inferred diagnosis).
- [x] Compare investigations and recurring finding IDs with exact source links (PR #182; exact saved evidence paths and unavailable-state handling).

**Acceptance:** every report fact has a source and identity relation; contradictions block definitive claims; provider observations are not presented as receiver root causes; exports exclude payloads/secrets/auth headers/raw response bodies; replay is never started by read-only investigation.

### Phase 4 — Desktop beta

**Goal:** deliver an installable application without a second execution engine.

- [ ] Stabilize the existing PySide6 + Qt WebEngine prototype lifecycle.
- [ ] Verify local engine startup/shutdown, ephemeral loopback binding, startup errors and graceful shutdown.
- [ ] Ensure closing the window cannot leave an unintended server process/listener.
- [ ] Provide visible scenario, evidence and history locations with explicit backup/export.
- [ ] Show local engine status/readiness.
- [ ] Build a self-contained Windows application and installer; test on a clean Windows VM without global Python.
- [ ] Test upgrade/uninstall without silently deleting user scenarios/history.
- [ ] Compare PySide6 with Tauri + Python sidecar only after measuring build size, lifecycle and maintenance cost.
- [ ] Evaluate macOS/Linux after Windows beta.

**Acceptance:** repeatable clean install/uninstall; application launches without preinstalled Python; owned processes stop on exit; core and CLI work independently of desktop; Qt remains optional for CLI users.

### Phase 5 — Developer ecosystem and release quality

**Goal:** make HookStorm easy to install and integrate into engineering workflows.

- [ ] Synchronize version, changelog, tag and release assets.
- [ ] Enable PyPI Trusted Publishing only after verifying project ownership, GitHub environment and OIDC setup.
- [ ] Strengthen GitHub Action: pinned versions, reports, examples and workflow security.
- [ ] Preserve pytest plugin and generated CI templates with compatibility tests.
- [ ] Add official MCP compatibility smoke tests.
- [ ] Consider PR annotations and extra CI formats only when justified.
- [ ] Consider SBOM/provenance and artifact signing after choosing a maintainable process.
- [ ] Align Linux/macOS/Windows package matrix.

**Acceptance:** clean install from the published package works; release assets match tag/version/commit; CI Action installs an exact pinned version; optional PyPI publishing uses Trusted Publishing/OIDC and protected environment; release notes and limitations are current.

### Phase 6 — Independent validation and expansion

**Goal:** validate usefulness with independent engineering teams before expanding product scope.

- [ ] Run hands-on tests with Python backend developers and teams that own webhook receivers.
- [ ] Record installation and first-run friction.
- [ ] Collect scenarios from isolated test or staging environments.
- [ ] Measure whether HookStorm finds gaps in existing tests.
- [ ] Check repeat use: whether a scenario is added to CI or a pre-release workflow.
- [ ] Prioritize from observed feedback, not idea volume.
- [ ] Only after repeated demand, evaluate proxy mode, multi-language SDKs, plugins, team collaboration or hosted service.

**Acceptance:** documented independent hands-on results; feedback separated from assumptions; known reasons for non-adoption; any platform expansion has evidence-based justification.

### Phase 7 — Commercial viability and productisation (conditional)

**Goal:** determine whether HookStorm should become a sustainable commercial product. This phase is exploratory and must not start merely because a monetisation idea exists.

Entry gate — begin only after Phase 6 provides evidence of recurring user value:
- [ ] Conduct structured interviews with teams that own webhook integrations and incident response.
- [ ] Identify a narrow buyer and high-value workflow; distinguish user, technical evaluator and budget owner.
- [ ] Validate repeated use in real development/CI workflows, not only positive feedback or downloads.
- [ ] Test willingness to pay with concrete offers or pilot proposals; record objections and alternatives.
- [ ] Compare commercial models: open-core paid capabilities, team/enterprise licensing, paid support, or hosted service.
- [ ] Estimate support, maintenance, infrastructure, security, compliance and acquisition costs before choosing a model.
- [ ] Define what remains open source and what, if anything, becomes paid; avoid artificial feature limits that undermine the core tool.
- [ ] If hosted functionality is considered, create a separate threat model and data-retention design. Customer payloads and secrets must not be collected by default.
- [ ] Prepare a small paid pilot only if a real buyer, clear scope and support capacity are confirmed.

**Decision gate:** proceed to commercial productisation only when there is repeat usage, a specific buyer/problem, credible willingness to pay and a sustainable delivery model. Otherwise keep HookStorm open-source, useful and independently maintainable; revisit later using new evidence.

**Acceptance:** a documented go/no-go decision, validated target segment and pricing hypothesis, explicit open-source/commercial boundary, cost and support model, and a security/privacy review for any hosted component. No commercial launch is implied by completing this research.

## 5. Research backlog (does not block active phases)

| Idea | Potential value | Entry condition |
|---|---|---|
| Local traffic replay proxy | More realistic TCP/TLS/connection faults | After Phase 1; separate threat model |
| OpenAPI / JSON Schema import | Contract assertions and scenario generation | After assertion fundamentals and Scenario Builder |
| PR annotations / SARIF | Better CI feedback | After result schema stabilizes |
| Plugin architecture | User-defined adapters/assertions | After extension API stabilizes |
| Distributed/load scenarios | High-volume event behavior | Requires bounded resource model and safety controls |
| Multi-language SDKs | Python, JS, Go, Java receivers | After independent demand validation |
| Team workspaces / hosted service | Shared reports and history | Separate security/operations model and validated demand; conditional commercial phase gate |

## 6. Out of scope for the current strategy

- Becoming a webhook relay, inbox, message broker or replacement for provider delivery infrastructure.
- Guaranteeing exactly-once delivery.
- Automatically modifying production systems.
- Automatic replay of production events.
- Hosted SaaS, cloud sync or customer-payload storage before the conditional commercial phase has passed its demand, security and operations gates.
- Rewriting the Python execution engine in JavaScript/Rust for desktop.
- AI-generated root cause without source-grounded, verifiable evidence.

## 7. Definition of Done

A task is done only when the applicable items are satisfied:

1. Implementation lives in the correct architecture layer.
2. Unit/integration/regression tests are added.
3. Existing behavior and backward compatibility are checked.
4. Failure, timeout and boundary behavior are defined.
5. Secrets, payloads and private metadata are protected.
6. Docs and examples are updated.
7. Lint, tests, package build and relevant CI checks pass.
8. Status is labelled accurately as implemented, tested, CI-verified, released or planned.

## 8. Execution log

### 6 December 2026 — roadmap recorded

- A six-phase product roadmap was added.
- Active focus is Phase 1 — Core hardening.
- Phase 1 scope includes retry policy, error classification, history compatibility, UI/MCP modularization and CI quality gates.
- This entry records the plan only; implementation must be recorded separately with commits and verification evidence.

### 6 December 2026 — Phase 1 first implementation increment (PR #123)

**Implemented on the PR branch; not yet released:**

- Added a dedicated retry policy module with bounded exponential backoff, opt-in `Retry-After` parsing (delta-seconds and HTTP-date), and deterministic full jitter keyed by seed/event/duplicate/attempt.
- Added a maximum accepted server-requested wait. If a valid `Retry-After` exceeds that limit, HookStorm skips the retry instead of retrying earlier than requested.
- Preserved old retry behavior and scenario fingerprints when all new options are omitted/defaulted.
- Added stable transport/HTTP/response error categories and retry timing metadata in HTML, JSON history and JUnit output.
- Extended history sanitization with a strict allowlist; raw retry headers are never persisted.
- Added unit, runner, configuration and history tests; documented the new YAML settings.
- Added AI entry-point files for AGENTS, Claude Code, Gemini CLI, GitHub Copilot, Cursor and Windsurf. All point to this roadmap and `AGENTS.md`; they do not maintain separate plans.

**Verification evidence:** the full CI matrix and webhook-scenario workflow passed on code commit [`5b9fe016`](https://github.com/blvxx/HookStorm/commit/5b9fe01605c632b4740fce27a988bfa64ffcc9eb): Linux/Python 3.11–3.14, Windows/Python 3.12, macOS/Python 3.12, package build/metadata/clean-install smoke tests, MCP tests and webhook scenarios. The subsequent PR head adds AI instruction entry-point documents only; its own CI run is linked from [PR #123](https://github.com/blvxx/HookStorm/pull/123).

**Phase 1 remains in progress.** The retry increment is implemented and CI-verified, but not released. Old SQLite history compatibility is now covered by a dedicated regression test. Remaining Phase 1 work includes the retry/concurrency/cancellation audit, further MCP server modularization and any additional edge cases revealed by review. Do not mark Phase 1 complete until all acceptance criteria above are met.

### 6 December 2026 — Phase 1 modularization and history review (PRs #125, #127, #129)

- **CI-verified and merged:** [PR #125](https://github.com/blvxx/HookStorm/pull/125) extracted the local UI HTML template and privacy-safe investigation view model. The full CI matrix, webhook scenario workflow and Windows desktop build passed before merge.
- **CI-verified and merged:** [PR #127](https://github.com/blvxx/HookStorm/pull/127) extracted MCP source-selection policy into `mcp_selection.py`. The MCP-specific job, Linux/Python 3.11–3.14, Windows/Python 3.12 and macOS/Python 3.12 jobs passed; webhook scenario tests passed.
- **CI-verified and merged:** [PR #129](https://github.com/blvxx/HookStorm/pull/129) extracts presentation-safe MCP diagnostics and scenario summaries into `mcp_diagnostics.py`, preserves helper imports through `mcp_server.py`, and adds regression tests for safe retry metadata, response-loss interpretation, HTTP 409 proof boundaries, and payload/header-value redaction. Its focused MCP job passed 66 tests; the full matrix passed Linux/Python 3.11–3.14, Windows/Python 3.12 and macOS/Python 3.12; webhook scenario workflow passed.
- **History compatibility review:** existing tests construct a pre-retry-metadata SQLite `runs` table and verify that `get_run` and `list_runs` preserve/read its records while initialization adds newer tables. Existing tests also cover owner-only default database permissions and atomic guarded-replay reservation under concurrent calls. No destructive migration or schema rewrite was introduced.
- **CI-verified and merged:** [PR #139](https://github.com/blvxx/HookStorm/pull/139) verifies that an overall runner timeout cancels and joins concurrent response-processing workers before returning. [PR #140](https://github.com/blvxx/HookStorm/pull/140) caps baseline JSON reads at 10 MiB plus one sentinel byte and tests both sides of the boundary. Full Linux/Windows/macOS and MCP CI, plus webhook integration, passed for both changes.
- **Under review:** additional SQLite regression coverage verifies that an existing database with permissive POSIX mode is tightened to `0600` and that a physically corrupt database is reported without modifying its bytes.

**Phase 1 remains active.** UI and MCP modularization increments through PRs #125, #127, #129, #131 and #132 are merged and CI-verified. Retry/concurrency/cancellation, history security and all remaining Phase 1 acceptance criteria still require a complete evidence-based audit.

- **CI-verified and merged:** [PR #131](https://github.com/blvxx/HookStorm/pull/131) extracted provider and receiver-evidence correlation into `mcp_correlations.py`, with focused URL/target safety tests and the full Linux/Windows/macOS CI matrix.
- **CI-verified and merged:** [PR #132](https://github.com/blvxx/HookStorm/pull/132) extracted safe scenario loading into `mcp_scenarios.py`: root resolution, path containment, YAML extension checks and the 2 MiB size bound. Focused security tests, full CI matrix and webhook integration workflow passed.
- **CI-verified and merged:** [PR #133](https://github.com/blvxx/HookStorm/pull/133) extracted single- and batch-replay preparation into `mcp_replay.py` while preserving compatibility imports from `mcp_server.py`. Tests cover failed-delivery eligibility, event uniqueness, bounded batches, scenario fingerprints, target changes and explicit override requirements.
- **CI-verified and merged:** [PR #135](https://github.com/blvxx/HookStorm/pull/135) serializes replay-attempt state validation and updates under SQLite `BEGIN IMMEDIATE`. Its regression test races `verified` against `outcome_unknown` and asserts exactly one transition succeeds. The full CI matrix passed on Linux/Python 3.11–3.14, Windows/Python 3.12, macOS/Python 3.12 and the MCP job; the webhook integration workflow also passed. Merge commit: [`d84ff828`](https://github.com/blvxx/HookStorm/commit/d84ff8285fbc8fe3b97ae54c603c156f00a49e56).
- [PR #134](https://github.com/blvxx/HookStorm/pull/134) was closed as a stale branch; its fix was recreated on a clean branch in PR #135 and merged only after CI passed.

- **CI-verified and merged:** [PR #137](https://github.com/blvxx/HookStorm/pull/137) extracted pure investigation timeline helpers into `mcp_timeline.py`: allowlisted receiver-record projection, provider timestamp window checks and deterministic timeline sorting. Focused tests cover window boundaries, invalid timestamps, payload/header exclusion and ordering. The public MCP tool and response shape remain unchanged.
- **CI-verified and merged:** [PR #138](https://github.com/blvxx/HookStorm/pull/138) moved the idempotency business-state probe summary and its explicit persistence/reporting allowlist from the nested replay handler into `mcp_replay.py`; a regression test proves request headers, response bodies and raw diagnostics are excluded. The full Linux/Windows/macOS matrix, MCP job, package smoke tests and webhook integration workflow passed.
- **CI-verified and merged:** [PR #139](https://github.com/blvxx/HookStorm/pull/139) added a runner-level regression test that starts two concurrent response-processing workers, triggers the overall run deadline, and asserts both workers are cancelled and joined before `run_scenario` returns. Linux/Python 3.11–3.14, Windows/Python 3.12, macOS/Python 3.12 and MCP CI jobs passed.
- **CI-verified and merged:** [PR #140](https://github.com/blvxx/HookStorm/pull/140) bounds baseline JSON imports to 10 MiB using a read capped at limit + 1 byte; tests cover rejection above the limit and acceptance exactly at the configured boundary.
- **CI-verified and merged:** [PR #141](https://github.com/blvxx/HookStorm/pull/141) verifies existing POSIX database files are tightened to `0600` and physically corrupt SQLite files are reported without changing their bytes.
- **CI-verified and merged:** [PR #142](https://github.com/blvxx/HookStorm/pull/142) caps newly saved sanitized run records and exported baselines at 10 MiB, matching the importer limit. Oversized records are rejected before the database is opened; oversized exports are rejected before the destination is written.
- **CI-verified and merged:** [PR #143](https://github.com/blvxx/HookStorm/pull/143) verifies that an oversized baseline export leaves an existing destination file byte-for-byte unchanged.
- **Under review in PR #144:** reject duplicate `run_id` values in `save_run`; introduce explicit `update_run` for verification enrichment only, requiring execution and delivery evidence to remain unchanged.

### 6 December 2026 — immutable run history (PR #144)

- **CI-verified and merged:** [PR #144](https://github.com/blvxx/HookStorm/pull/144) replaces destructive INSERT OR REPLACE with an insert that rejects duplicate run IDs, preserving the original execution record. A separate update_run operation permits verification metadata enrichment only when execution identity and delivery evidence are unchanged.
- The regression suite verifies duplicate-ID rejection, preservation of the original record, safe verification enrichment, and rejection of changed delivery evidence. The CI and webhook-scenario workflow runs passed on PR head [0a5c5b73](https://github.com/blvxx/HookStorm/commit/0a5c5b738e9ebc1db822867fc3bf914620f4eb46); merge commit: [1fb2fb36](https://github.com/blvxx/HookStorm/commit/1fb2fb364e0e7084228df3bc806db59087f80022).
- **Phase 1 remains active.** The next audit increment adds explicit caller-cancellation coverage for concurrent response workers; this complements the existing run-deadline cancellation test and does not change runtime behavior.

### 6 December 2026 — runner cancellation and packaged UI

- **CI-verified and merged:** [PR #145](https://github.com/blvxx/HookStorm/pull/145) adds explicit caller-cancellation coverage for two concurrent response workers. The test verifies both workers run cancellation cleanup before `run_scenario` propagates cancellation. All seven CI jobs passed; merge commit: [`1936a06a`](https://github.com/blvxx/HookStorm/commit/1936a06aa5bbbd7d4efbdb02a97f495776ecaa65).
- **CI-verified and merged:** [PR #146](https://github.com/blvxx/HookStorm/pull/146) moves the current console HTML into a package resource loaded with `importlib.resources`; wheel/sdist and installed-artifact smoke checks passed. This replaces stale PR #126 without reverting current UI or API changes. Merge commit: [`143b1666`](https://github.com/blvxx/HookStorm/commit/143b1666336fcf0ca5c7207c9a3d508e765e081d).

### 6 December 2026 — SQLite schema versioning (PR #147)

- **CI-verified and merged:** [PR #147](https://github.com/blvxx/HookStorm/pull/147) adds `PRAGMA user_version`, upgrades legacy unversioned databases transactionally, and rejects future schema versions before mutation. Tests verify legacy migration, preservation of existing run rows, and non-mutation for a future schema. All seven CI jobs and the webhook integration workflow passed; merge commit: [`809554ad`](https://github.com/blvxx/HookStorm/commit/809554ad69654d9b4530b9bcc292dbd0eebb2987).

### 6 December 2026 — MCP delivery search and provider tools

- **CI-verified and merged:** [PR #148](https://github.com/blvxx/HookStorm/pull/148) extracts bounded sanitized delivery-history search into `mcp_search.py`. The public MCP tool contract, filtering, limits, and privacy projection remain unchanged. The full CI matrix, package smoke tests, MCP tests, and webhook integration workflow passed; merge commit: [`30e1645f`](https://github.com/blvxx/HookStorm/commit/30e1645f610895626823663769cd850c485dead8).
- **CI-verified and merged:** [PR #149](https://github.com/blvxx/HookStorm/pull/149) extracts read-only GitHub webhook delivery and Stripe Event MCP tool registration into `mcp_provider_tools.py`. Provider adapters, correlation callbacks, tool names, argument schemas, result shapes, and read-only behavior are preserved. The full seven-job CI matrix, MCP job, and webhook integration workflow passed; merge commit: [`893d305c`](https://github.com/blvxx/HookStorm/commit/893d305ca6a6d48b6d0850d5e3d6b2abc8ca6787).
- **Under review in PR #150:** move the read-only Shopify app-log MCP tool into `mcp_shopify_tools.py`, retaining filters, local-run correlation, output metadata, and CLI-backed read-only behavior. CI must pass before merge.

**Phase 1 remains active.** The MCP server is being decomposed in small behavior-preserving increments. Continue the retry/concurrency/cancellation, SQLite, packaging, security, and interface audits; do not mark the phase complete until every acceptance criterion has evidence.

### 6 December 2026 — receiver evidence MCP extraction (PR pending)

- **Implemented on the PR branch; CI validation pending:** move the four read-only JSONL, OpenTelemetry OTLP JSON, Loki, and Datadog receiver-evidence MCP registrations into `mcp_receiver_tools.py`.
- Preserve the public tool names, argument defaults, bounded evidence queries, pagination metadata, privacy limitations, and optional correlation with a local run and scenario. The unified `hookstorm_investigate_delivery` flow remains in `mcp_server.py` and continues to use its existing evidence-source dependencies.
- Existing compatibility imports in `mcp_server.py` remain in place; this is a registration-boundary refactor, not a change to evidence semantics.
- Do not mark the extraction complete until MCP regression tests, the full CI matrix, package smoke tests, and webhook integration workflow pass.


### 6 December 2026 — Phase 1 complete; Phase 2 started

**Phase 1 is complete on commit [bedba3f4](https://github.com/blvxx/HookStorm/commit/bedba3f42954995408f2f11ac726f2f9e8a8bacd).**

- Completed the retry-policy, `Retry-After`, backoff/jitter, stable error-category, deadline, response-limit, fault-injection, event-identity and scenario-fingerprint audit. Coverage is in `tests/test_retry.py`, `tests/test_runner.py` and `tests/test_config.py`.
- Verified cancellation/concurrency boundaries: overall deadlines and external cancellation cancel and join concurrent response workers.
- Completed SQLite history review: legacy DB compatibility, `PRAGMA user_version`, non-mutating rejection of future schemas, atomic state transitions, immutable run records, safe verification enrichment, size bounds, sanitization, owner-only permissions and corruption diagnostics. Regression coverage is in `tests/test_history.py`.
- Completed incremental behavior-preserving UI/MCP modularization. PRs #148–#151 are merged; receiver-evidence tools now have their own module.
- PR #151 merged at [bedba3f4](https://github.com/blvxx/HookStorm/commit/bedba3f42954995408f2f11ac726f2f9e8a8bacd).
- Main CI run [47695341411](https://github.com/blvxx/HookStorm/actions/runs/47695341411) passed all seven jobs: MCP, Linux/Python 3.11–3.14, Windows/Python 3.12 and macOS/Python 3.12. Lint, tests, wheel/sdist builds, metadata validation and clean-install smoke tests passed.
- Webhook integration run [47695341473](https://github.com/blvxx/HookStorm/actions/runs/47695341473) passed.
- All Phase 1 acceptance criteria are met. Further changes now belong to Phase 2 rather than indefinite hardening/refactoring.

**Phase 2 — Guided local workflow is active.** The guided builder, seven starter templates, non-mutating preview, beginner/advanced authoring, safe YAML import/editor, completed-attempt timeline, first-run recovery states and category-based next-step guidance are implemented and merged in PRs #156–#161. Live per-attempt progress was merged in PR #162. Explicit YAML copy filenames were merged in PR #163 after all seven CI jobs, webhook integration and the Windows desktop installer passed. Plan: [docs/PHASE-2-PLAN.md](PHASE-2-PLAN.md).


### 7 December 2026 — live run progress

- PR #161 merged after all seven CI jobs and the webhook integration workflow passed. Merge commit: [74e78570](https://github.com/blvxx/HookStorm/commit/74e78570a9d7ab71853390663dd812fa588d0bcc).
- Branch `phase-2/live-run-progress` adds a per-attempt callback to the Python runner and a read-only loopback progress endpoint. The existing synchronous `POST /api/runs` contract and run lock remain unchanged.
- The browser console polls and renders recent attempt status, latency, elapsed time, retry classification and completed-delivery count. Progress snapshots exclude payloads, response bodies, headers, credentials and raw error text, and retain at most 100 attempts in memory.
- Runner and UI integration tests cover callback metadata and observing a retry before run completion. Do not mark the slice complete until CI and webhook integration pass.


### 7 December 2026 — live run progress merged

- PR #162 merged at [da557ceb](https://github.com/blvxx/HookStorm/commit/da557ceb2584634bb706187a7f082d44d9e3f918) after all seven CI matrix jobs, webhook integration tests and the Windows desktop build passed on the PR head.
- The merge adds an allowlisted per-attempt callback, a read-only loopback progress endpoint and a compact live browser timeline. Existing synchronous run API behavior and local-only security boundaries remain unchanged.
- Post-merge main CI and webhook scenario workflows are running; record their final results before marking the merge fully verified on main.


### 7 December 2026 — explicit YAML copy filenames verified

- PR #163 merged at [825b234e](https://github.com/blvxx/HookStorm/commit/825b234e96f519c251e55d7394407ca188793f28) after the full CI matrix, webhook scenario tests and Windows desktop installer build passed.
- The YAML editor now supports a user-selected safe filename for a separate copy; explicit collisions return HTTP 409 and never overwrite an existing scenario.
- Follow-up Phase 2 work adds keyboard focus visibility, language-toggle state and responsive layout regression coverage.

- [x] Add conservative next-step guidance for failed read-only receiver verification, covering authentication, missing route, rate limiting, server errors, timeout/connection, unexpected status and JSON mismatch.


### 7 December 2026 — Phase 3 correlation graph merged

- **CI-verified and merged:** [PR #180](https://github.com/blvxx/HookStorm/pull/180) adds the bounded evidence-linked identity graph for event, provider delivery, request, trace and local run IDs.
- Edges represent identifiers observed together in one evidence record, never causation. The graph retains source, timestamp, completeness and evidence references; missing identifiers are not synthesized.
- The UI model, accessible responsive browser presentation and Markdown export include the graph. Regression tests cover identity conflicts, exact local-run links, privacy boundaries and output bounds.
- All seven CI jobs passed on the final PR head, including Windows, macOS, Python 3.11–3.14 and MCP tools; webhook integration passed.
- Merge commit: [016ea44d](https://github.com/blvxx/HookStorm/commit/016ea44da7dd889f7b7b78f74fc7fe7be4299321).
- Main CI run [47721080986](https://github.com/blvxx/HookStorm/actions/runs/47721080986) is running; webhook scenario run [47721081000](https://github.com/blvxx/HookStorm/actions/runs/47721081000) passed.
- The manual first-run browser/accessibility gate in Phase 2 remains open until performed on a real browser and assistive technology.

**Next Phase 3 increment:** operator-selected incident playbooks for invalid signatures, duplicate payment/order, missed acknowledgements, event ordering, timeouts and downstream failures. A playbook is a checklist only; it must never infer a diagnosis or execute an action.


### 7 December 2026 — operator-selected investigation playbooks merged

- **CI-verified and merged:** [PR #181](https://github.com/blvxx/HookStorm/pull/181) adds six explicit operator-selected investigation checklists to the unified report, MCP tool and local browser UI, with Markdown export.
- Each playbook records `selection=operator_selected`, `diagnosis=not_inferred` and `read_only=true`; unknown IDs are rejected before evidence queries. No replay, provider writes, payload collection or secret handling is introduced.
- All seven PR CI jobs passed on final head [03cc7b86](https://github.com/blvxx/HookStorm/commit/03cc7b86934f0e2fd2ab868cc0338effa3db365a), including MCP tests, Linux/Python 3.11–3.14, Windows/macOS tests, lint, package builds and installed-artifact smoke tests.
- Webhook integration run [47722193506](https://github.com/blvxx/HookStorm/actions/runs/47722193506) passed.
- Merge commit: [9a1058a4](https://github.com/blvxx/HookStorm/commit/9a1058a45c7139d25e7ea5a0ce5ca9f85c91ae90).
- The separate Windows desktop workflow [47722193468](https://github.com/blvxx/HookStorm/actions/runs/47722193468) had completed the self-contained app build and executable verification; installer compilation was still running at merge time and is tracked separately.
- Next: compare investigations with stable finding IDs and exact evidence references; recurring findings must link to their source investigation and evidence item. Missing or expired evidence references must be reported as unavailable, never reconstructed by guesswork.


### 7 December 2026 — investigation finding provenance merged

- **CI-verified and merged:** [PR #182](https://github.com/blvxx/HookStorm/pull/182) links comparison findings to the exact saved investigation and evidence path, and recurring findings to bounded source occurrences.
- Missing evidence paths are explicitly marked unavailable; only allowlisted metadata is returned, never payloads, headers, authorization values or secrets.
- The local UI provides navigation from comparison and recurring findings to the source report.
- All seven CI jobs and webhook integration passed on PR head [523cdf02](https://github.com/blvxx/HookStorm/commit/523cdf02d6b8f771a95095a930970182f529240f); merge commit: [d7aef13e](https://github.com/blvxx/HookStorm/commit/d7aef13e75d2634dcbe2b16665c6c10af3d3ba38).

**Next Phase 3 increment:** unify timeline provenance across provider, receiver and local-run observations. Preserve source-specific timestamp basis, completeness and identity status without implying causation or inventing missing metadata.


### 8 December 2026 — local Team workspace domain prototype (PR #206)

- A focused prototype was added in `services/team-workspace/`: workspace lifecycle, owner/admin/member/viewer roles, hashed single-use invitations, project registry, sanitized run summaries, append-only audit events and basic seat counting.
- The package is isolated from the Community runner and local UI. It has no identity provider, invitation delivery, public endpoint, hosted storage, synchronization, payment integration or production authorization boundary.
- The role, privacy and threat boundaries are documented in [TEAM_WORKSPACE_ARCHITECTURE.md](TEAM_WORKSPACE_ARCHITECTURE.md). [PR #206](https://github.com/blvxx/HookStorm/pull/206) was CI-verified and merged as [b00408f1](https://github.com/blvxx/HookStorm/commit/b00408f14a431d88e10c09fa392190fbf66d46d2); the dedicated workflow passed separately from the main product CI.
- This is conditional commercial groundwork only. It does not reorder the engineering roadmap, complete Phase 2, demonstrate independent demand, or pass Gate 1 / Gate 3. Hosted Team remains blocked pending validation and security design.


### 8 December 2026 — local subscription-to-Team entitlement bridge (PR #208)

- A prototype application facade now checks the proposed subscription catalog before forwarding Team workspace operations: `team_workspaces` gates workspace/member/invitation/project operations; `shared_run_history` gates shared run-summary reads and writes.
- `SubscriptionFeatureChecker` binds the subscription-core lifecycle evaluator to the workspace package's structural feature-checker protocol. The packages do not import each other's implementation; no provider, account service, payment endpoint or hosted storage was added.
- Entitlement checks fail closed unless the checker returns the literal boolean `True`; deterministic clock injection and integration tests cover Team, Pro, expired, paused and past-due grace-period cases.
- [PR #208](https://github.com/blvxx/HookStorm/pull/208) was CI-verified and merged as [547e1e6f](https://github.com/blvxx/HookStorm/commit/547e1e6f5611a37240887678ef46e564229009de). It remains a local-only feature bridge and does not complete Phase 2, pass Gate 1 / Gate 3 or authorize a hosted service.

### 8 December 2026 — Pro workspace and analytics domain prototypes (PRs #209–#210)

- **CI-verified and merged:** [PR #209](https://github.com/blvxx/HookStorm/pull/209) adds the local Pro personal-workspace facade gated by `personal_workspace`. It allows sole-owner workspace/project/personal run-summary operations and deliberately exposes no Team member, invitation, role, seat or administrative-audit methods. Merge commit: [05c05ba6](https://github.com/blvxx/HookStorm/commit/05c05ba60fb5d002df9822d32d2cf984eafb9d5b).
- **CI-verified and merged:** [PR #210](https://github.com/blvxx/HookStorm/pull/210) adds read-only cross-project trend aggregation gated by `workspace_trends`, composed with the personal-workspace entitlement. It supports 7/30/90-day UTC windows, daily/weekly buckets, project aggregates, success/pass rates, average duration and a bounded 500-run sample with an explicit truncation signal. Merge commit: [18479898](https://github.com/blvxx/HookStorm/commit/18479898da6e3dab7997603134dd1b6868fb377a).
- Both remain local MIT prototypes. No dashboard UI, identity provider, account service, tenant isolation, hosted analytics, payment provider, checkout, telemetry or production entitlement enforcement was added.
- **Design-only follow-up:** [WORKSPACE_ANALYTICS_UX_SPEC.md](WORKSPACE_ANALYTICS_UX_SPEC.md) and [ACCOUNT_IDENTITY_ARCHITECTURE.md](ACCOUNT_IDENTITY_ARCHITECTURE.md) record future UX and account-security proposals. They do not pass Gate 0–3 and do not authorize implementation.
- Commercial gates remain unchanged: Gate 0 is open, Gate 1 is not passed, Gate 2 is blocked by Gate 1, and hosted Gate 3 / pilot Gate 4 remain blocked. Community remains independent and MIT-licensed.



### 9 December 2026 — Qt / Shiboken Windows component provenance map merged (PR #254)

- **Implemented and CI-verified:** [PR #254](https://github.com/blvxx/HookStorm/pull/254) adds exact installed-distribution file provenance to the Windows build manifest and a deterministic JSON/Markdown component map for files under the packaged `PySide6/` and `shiboken6/` directories. Merge commit: [47bd1d1](https://github.com/blvxx/HookStorm/commit/47bd1d1cafc0f0b58050b98e358c5949107a5ff1).
- PR CI passed all 7 jobs in [run 48329263896](https://github.com/blvxx/HookStorm/actions/runs/48329263896), and the PR Windows Desktop Build passed in [run 48329263980](https://github.com/blvxx/HookStorm/actions/runs/48329263980).
- The Windows Desktop Build on final main [run 48331922519](https://github.com/blvxx/HookStorm/actions/runs/48331922519) passed on exact main SHA `47bd1d1`. Artifact ID `16299566966`; ZIP SHA-256 `e589c99027d7ec635120204b532dfb0e61c6dfbc451a2f03a9a13788e506ae5e`. All 438 payload files matched their manifest byte size and SHA-256.
- The component map covers all 308 selected files (302 PySide6, 6 Shiboken6). 307 files have exact installed-distribution SHA-256 + byte-size matches (301 unique, 6 ambiguous, 1 unmatched generated `qt.conf`); all 308 file-level license statuses remain unresolved. Native dependency and license coverage are explicitly partial/incomplete.
- The CycloneDX 1.6 artifact SBOM contains 464 components and 107 dependency relationships, and remains coverage-limited. This does not resolve dynamic/plugin/OS dependencies or establish legal clearance.
- This is a material Phase 4 packaging/provenance increment, **not completion of Desktop Beta**. Clean-profile install, upgrade, uninstall, report downloads and lifecycle/ownership checks remain open. Gate 0 remains OPEN pending exact upstream Qt/WebEngine SBOM and notices, per-file license resolution, OpenSSL/CPython notices, Qt LGPL-versus-Commercial route and Inno Setup production-use decision.
- [PR #255](https://github.com/blvxx/HookStorm/pull/255) synced the licensing audit, English/Russian commercial runbook and a5 release checklist with this evidence; it merged as [e23c129](https://github.com/blvxx/HookStorm/commit/e23c12914b360bb706609e312681fd544ad2cce0). Its PR CI passed all 7 jobs in [run 48333922600](https://github.com/blvxx/HookStorm/actions/runs/48333922600).
- Post-merge main CI for `e23c129` is tracked in [run 48356770728](https://github.com/blvxx/HookStorm/actions/runs/48356770728); it must complete all seven jobs before the new main snapshot is called fully CI-verified.


### 9 December 2026 — installed wheel/sdist commit-then-drop smoke merged (PR #258)

- **CI-verified and merged:** [PR #258](https://github.com/blvxx/HookStorm/pull/258) extends `scripts/smoke_wheel.py` so both the installed wheel and installed source distribution run the documented synthetic `commit-then-drop` scenario through the installed `hookstorm` console script from a clean virtual environment, outside the source checkout. Merge commit: [`c7c6213`](https://github.com/blvxx/HookStorm/commit/c7c6213b046c8306444fcf3e7d954822014f650c).
- The test starts the bundled standard-library receiver on an ephemeral loopback port and verifies that the first acknowledgement is lost after the synthetic effect commits, the same event is retried, the next response is HTTP 200, receiver-side state verification passes, and exactly one business effect exists. Cleanup shuts down the server/thread and closes the in-memory database.
- PR CI [run 48358296762, attempt 3](https://github.com/blvxx/HookStorm/actions/runs/48358296762) passed all seven jobs: MCP, Linux/Python 3.11–3.14, Windows/Python 3.12 and macOS/Python 3.12. This is cross-platform installed-distribution smoke coverage, not an independent installation or user validation.
- Russian roadmap sync PR #259 merged as [`bd458797`](https://github.com/blvxx/HookStorm/commit/bd45879746a26ac4006dd93155dd7c32cba858dc), and roadmap evidence PR #256 merged as [`daf07e68`](https://github.com/blvxx/HookStorm/commit/daf07e689ed33e8baebdf460b812eccea75ab238).
- The post-merge main CI for the new head `c7c6213` is tracked in [run 48376232962](https://github.com/blvxx/HookStorm/actions/runs/48376232962). Do not label this exact main SHA fully CI-verified until all seven jobs, including macOS, finish successfully.
- Gate 1 remains **NOT PASSED**. The automated synthetic test does not change independent installation, hands-on, application-level validation or repeat-use counts; see [issue #202](https://github.com/blvxx/HookStorm/issues/202).


### 9 December 2026 — Windows installer lifecycle smoke merged; manual acceptance handoff

- **Merged:** PR [#263](https://github.com/blvxx/HookStorm/pull/263), merge commit [`7df7a5f7`](https://github.com/blvxx/HookStorm/commit/7df7a5f72ba609832dd543a676bb9574356bfe9d), adds a hosted Windows installer lifecycle smoke to `.github/workflows/windows-desktop.yml`.
- On PR head [`e6d0a75`](https://github.com/blvxx/HookStorm/commit/e6d0a752cc4672f992e68d56451ac6b8990d0344), CI [run 48387105045](https://github.com/blvxx/HookStorm/actions/runs/48387105045) passed all 7 jobs and Windows Desktop Build [run 48387104709](https://github.com/blvxx/HookStorm/actions/runs/48387104709) passed. The Windows log records successful first install, installed version/UI-download smoke, in-place upgrade, post-upgrade smoke, uninstall and retention of the isolated user-data marker.
- The exact-main Windows review artifact [ID 16334057313](https://github.com/blvxx/HookStorm/actions/runs/48400926458/artifacts/16334057313) is 331,607,589 bytes; ZIP SHA-256 `b322797d3fe787410a60eca7c4aecda73b3226e1c10072a4889d10732b39c88b`. Its manifest records version `0.1.0a5`, workflow run `48400926458`, source ref `refs/heads/main` and exact source commit `7df7a5f72ba609832dd543a676bb9574356bfe9d`. All 438 manifest payload files matched their archive byte size and SHA-256; no missing or mismatched payloads.
- The packaged installer `installer/HookStorm-Setup-0.1.0a5.exe` is 135,270,098 bytes with SHA-256 `78088e36260c9a884b894ded3ae85f16c117950bc9d49934f6a0b6878c28d897`. This is the current-main manual review artifact, not a public release or a frozen release tag.
- The current `main` CI matrix [run 48400926338](https://github.com/blvxx/HookStorm/actions/runs/48400926338) passed all 7 jobs. The exact-main Windows Desktop Build [run 48400926458](https://github.com/blvxx/HookStorm/actions/runs/48400926458) also passed the full packaging and installer lifecycle job.
- The archive also includes the 438-file build manifest, partial/incomplete CycloneDX 1.6 SBOM (464 components, 107 relationships) and 308-record Qt/PySide/Shiboken map. The SBOM and component map explicitly do not resolve all third-party dependencies or file-level license states.
- **Manual Windows beta acceptance is now the next owner action:** use a disposable Windows VM or test account, verify install/startup, guided local workflow, real report files on disk, keyboard/accessibility basics, in-place reinstall/upgrade, uninstall and expected user-data retention. Record Windows build, account type, screenshots/logs and exact reproduction steps in [`MANUAL_WINDOWS_ACCEPTANCE.md`](MANUAL_WINDOWS_ACCEPTANCE.md). Keep this separate from automated CI evidence.
- A new Windows Desktop Build from the exact merged `main` SHA `7df7a5f` is tracked in [run 48400926458](https://github.com/blvxx/HookStorm/actions/runs/48400926458); at this roadmap update it is still running. A release must use a freshly verified artifact from the exact frozen release SHA.
- Gate 0 remains OPEN (Qt/WebEngine/Chromium licenses/notices, native dependency inventory, OpenSSL/CPython notices, Qt LGPL-versus-Commercial route and Inno Setup production-use terms). Gate 1 remains NOT PASSED. No public release, PyPI publication, hosted SaaS, checkout, payment processing or paid distribution is authorized.
