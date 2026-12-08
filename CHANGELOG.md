# Changelog

## 0.1.0a5 — Safer guided workflow, investigation and CI integrations (2026-12-08)

- Refresh the English and Russian first-run guides around source installation and the one-command quickstart; make the local commit-then-drop example the primary demo.

- Use portable text status labels and separators in CLI summaries so legacy Windows console encodings do not break a successful run.

- Align the Windows installer fallback version with the Python package and test that they do not drift.

- Add conservative bilingual next-step guidance when read-only receiver-state verification fails.

- Require a fresh successful YAML preview for the exact current source and copy filename before enabling save; edits invalidate the preview, including edits made while validation is pending.

- Add concise English and Russian explanations to common scenario-builder fields, including event identity, expected status codes, sample payloads and response assertions.

- Add an end-to-end local UI API lifecycle regression test covering non-mutating preview, save, receiver preflight, execution, history and sanitized HTML report export.

- Add accessible inline validation feedback to the guided scenario builder, including field association, focus movement and assertive error announcements.

- Improve keyboard focus visibility, announce the selected UI language to assistive technology, and strengthen narrow-screen layout behavior.
- Add UI regression checks for language state, focus styling, live status regions and responsive breakpoints.


- Allow users to choose a safe filename when saving an edited YAML scenario copy; reject path traversal and filename collisions without overwriting existing files.

- Add live local run progress in the browser console, including per-attempt HTTP status, latency, elapsed time, retry classification and completed-delivery count.
- Add a privacy-conscious runner callback and loopback-only progress snapshot endpoint; preserve the existing synchronous run API contract.

- Add a compact delivery-attempt timeline to the local run detail view, showing elapsed offset, HTTP status, latency, retry/final state, error category, and retry delay/source while retaining investigation and report actions.

- Add a local YAML editor to load existing scenarios, validate and preview imports through the canonical schema, and save safe copies without overwriting source files. Preserve supported advanced options and reject unknown fields.

- Simplify the guided scenario builder with a beginner-first path and a collapsed Advanced options section for delivery behavior, retries, signatures and receiver verification.
- Keep all existing scenario controls and generated YAML fields available while reducing the initial visual complexity.


- Add built-in provider-backed starter templates for Generic, Stripe, GitHub, Shopify, Standard Webhooks, Slack, and Telegram to the local scenario builder, reusing the existing scaffold defaults.
- Add editable per-event headers and a non-mutating YAML preview that uses the canonical scenario validator before save.

- Extract the read-only JSONL, OpenTelemetry, Loki, and Datadog receiver-evidence MCP tools into `mcp_receiver_tools.py`, preserving tool schemas, evidence validation, pagination, privacy limits, and optional local-run correlation.

- Add opt-in bounded HTTP `Retry-After` handling for delta-seconds and HTTP-date, deterministic full jitter with a fixed seed, and retry-delay metadata.
- Classify timeout, connection, protocol, HTTP-status, response-read, and response-validation failures without recording raw response headers.
- Preserve legacy retry behavior and scenario fingerprints when new retry options are omitted.
- Move the local browser console HTML into the packaged `hookstorm/web/index.html` resource; verify it is present in installed wheel and source distributions.
- Version the SQLite history schema with `PRAGMA user_version`; upgrade legacy unversioned databases transactionally and reject databases created by newer schema versions without mutation.
- Extract bounded sanitized delivery-history search from the MCP server into a focused helper module, preserving the public tool name, arguments, result shape, and filtering behavior.
- Move read-only GitHub webhook delivery and Stripe Event MCP tool registration into `mcp_provider_tools.py`, keeping provider adapters, correlation callbacks, tool schemas, and result contracts unchanged.
- Move read-only Shopify app-log MCP tool registration into `mcp_shopify_tools.py`, preserving its filters, local-run correlation, result metadata, and CLI-backed read-only behavior.

- Retain the guided `hookstorm quickstart` first-run flow, which runs a local retry/duplicate self-test, saves an HTML report, and creates a starter scenario without contacting external endpoints.
- Preserve the bilingual onboarding updates and scenario catalog introduced in 0.1.0a4.
- Validate the release package with wheel/source-distribution smoke tests in the CI matrix.
- Add a reusable composite GitHub Action that installs an exact published HookStorm version and runs a scenario with HTML, JSON, or JUnit output.
- Add a pytest plugin with an auto-discovered `hookstorm` fixture, environment-backed target/secret configuration, and safe remote-target opt-ins.
- Add Slack v0 request signing and Telegram Bot API shared-secret header support; Telegram is explicitly a secret-token header, not an HMAC signature.
- Add GitHub Pages demo publishing that generates a real self-contained report against a temporary loopback receiver, plus a VHS terminal recording script.
- Expand provider signature examples, tests, and integration documentation.

- Make normal GitHub Release publication independent from PyPI; PyPI publishing now requires a separate manual workflow dispatch with an explicit opt-in.
## 0.1.0a4 — Guided first run (2026-12-01)

- Add `hookstorm quickstart` to run a local retry/duplicate self-test, save an HTML report, and create a starter scenario in one command without contacting external endpoints.
- Make the default generic starter unsigned (`signature: none`) so first-time users can validate their setup without configuring a signing secret; provider-specific templates remain signed.
- Add bilingual onboarding updates and a scenario catalog covering retries, duplicates, ordering, timeouts, idempotency, acknowledgement loss, fault injection, and provider signatures.
- Extend installed wheel/source-distribution smoke tests to exercise the quickstart flow.

## 0.1.0a3 — Local receiver preflight (2026-12-01)

- Add a receiver readiness check to the local UI. It verifies TCP reachability for loopback targets without sending a webhook event and provides actionable guidance when the receiver is not running.
- Add a three-step Quickstart panel to the local UI for first-time users.

## 0.1.0a2 — Local console and investigation history (2026-12-01)

- Add direct sanitized HTML, JSON, and JUnit XML report downloads to the local Web UI run details.

- Add a local-only browser console via `hookstorm ui` for selecting YAML scenarios, running them through the existing core, and inspecting sanitized local run history. Keep the UI loopback-bound and remote targets disabled.
- Add a unified investigation panel that reuses the MCP delivery-investigation engine to correlate receiver JSONL/OTLP/Loki/Datadog evidence, read-only GitHub/Stripe/Shopify provider observations, local run history, evidence consistency, root-cause findings, and the bounded timeline. Keep provider records read-only and the browser response free of raw payloads and headers.
- Add browser-side JSON and Markdown exports for sanitized unified investigation reports, including findings, evidence coverage, proof boundaries, next steps, and the bounded timeline.

- Persist sanitized UI investigation snapshots in local SQLite history and expose bounded list/reopen APIs.
- Add snapshot comparison for report status, evidence consistency, receiver completeness, record counts, timeline size, and new/resolved finding identifiers.
- Add retrospective recurring-finding summaries across a bounded window of saved investigations; this is not live monitoring or alerting.
- Add an investigation-history workspace to the local UI and first-time user onboarding guides in English and Russian.

## 0.1.0a1 — First public alpha preview (2026-11-29)

### Generated workflow pin

- Refresh the HookStorm commit pinned by generated and copy-ready GitHub Actions workflows to the reviewed `90454183f795194c190b4d52bab578fd75e52427` main commit, so new integrations receive the current PR/staging trust boundary and scenario-input safeguards.

### Scenario validation and safety

- Bound scenario YAML files to 16 MiB and 16 aliases, cap aggregate encoded payloads at 16 MiB while retaining the 1 MiB per-event limit, and reject injected fault attempts beyond `retry.max_attempts`.

### MCP investigation

- Add a versioned Unified Investigation Report that summarizes evidence status, confirmed cause, findings, timeline completeness, replay state, manual next steps, and proof boundaries without executing actions or exposing payloads.


### MCP provider integrations

- Add `hookstorm_investigate_delivery` to combine selected JSONL, OTLP, Loki, and Datadog receiver evidence with bounded local run/replay history into one exact-event timeline.
- Extend `hookstorm_investigate_delivery` with an explicit optional GitHub, Stripe, or Shopify source; place provider-side records on the same timeline while keeping Stripe Event creation distinct from delivery attempts and provider observations separate from receiver root-cause evidence.
- Add conservative MCP auto-selection for receiver evidence and provider integrations, with explicit selection reports, ambiguity handling, and incomplete/no-source fail-closed behavior.
- Add a deterministic Evidence Consistency Engine that distinguishes receiver-source conflicts, provider/local linkage conflicts, HTTP status divergences, incomplete evidence, and insufficient evidence.
- Add a bounded Root Cause Explanation report with supporting facts, explicit proof boundaries, and recommendations; only complete, consistent structured receiver evidence can confirm a receiver cause.
- Add a conservative guarded-replay recommendation that requires a verified failed local event, matching scenario fingerprint, loopback target, read-only idempotency guard, complete local history, and no unresolved prior replay; recommendations never execute requests.
- Persist sanitized pre- and post-replay idempotency probe outcomes in local history; expose the known before/after order without storing expected business values or response bodies.
- Treat a failed post-replay idempotency assertion as an unsuccessful guarded run even if the webhook HTTP request itself succeeded.
- Add atomic, durable per-source-run/event replay reservations to prevent concurrent or automatic duplicate replays across MCP processes sharing local history.
- Persist the sanitized replay result and pending postcondition before post-replay verification; preserve ambiguous-send, failed-verification, and history-write states without releasing the reservation.
- Surface durable replay-attempt state in investigation reports and block replay recommendations when an earlier attempt exists or reservation history is unavailable.
- Detect legacy linked replay runs before enabling new reservations, failing closed when the bounded history scan is incomplete.
- Add read-only GitHub repository webhook delivery listing and detail retrieval with a bounded, sanitized API response.
- Add Stripe Event retrieval with canonical payload fingerprints while explicitly distinguishing Event objects from per-endpoint delivery attempt history.
- Add Shopify webhook delivery log retrieval through the authenticated Shopify CLI 5.1+ JSON interface.
- Extend Shopify webhook history inspection to the supported seven-day lookback using strictly bounded windows no longer than 24 hours per query.
- Correlate provider records with local HookStorm runs only when stable event identity, payload fingerprint, event type/topic, target where available, and the saved scenario fingerprint agree.
- Report observed provider outcomes separately from local fault-injection metadata; a local injected fault never masquerades as a confirmed root cause inside the provider's receiver.
- Add a guarded local replay tool that requires explicit read-only pre- and post-replay business-state assertions, while preserving same-event identity and source-run correlation.
- Add bounded Stripe Event listing with event-type/time filters, pagination, and the account-wide `delivery_success` filter; explicitly distinguish Event discovery from endpoint-specific delivery-attempt history.
- Add a privacy-preserving structured receiver JSONL/NDJSON evidence reader that joins exact provider/event/request identifiers with local HookStorm runs and confirms only one consistent allowlisted receiver failure code from a complete source.
- Keep receiver-side root-cause confirmation separate from provider HTTP observations and local HookStorm fault injection; unknown, mixed, conflicting, malformed, or truncated evidence remains unconfirmed.
- Introduce a shared `EvidenceSource` contract for local JSONL/NDJSON and a read-only Loki HTTP range-query adapter.
- Add bounded, exact-event Loki receiver-log search with a fixed operator-configured label selector, TLS/auth/tenant controls, a 24-hour query window, response/record limits, and incomplete-result safeguards.
- Expose `hookstorm_search_loki_receiver_evidence` with optional exact local-run correlation; arbitrary LogQL and caller-supplied Loki URLs are not accepted.
- Add an OpenTelemetry OTLP JSON export reader that normalizes resource/scope/log records into the shared receiver evidence contract, preserving trace ID, span ID, service, event name, and severity.
- Expose `hookstorm_inspect_otel_evidence` with strict `hookstorm.*` identity/outcome/error-code attributes; free-form LogRecord Body and arbitrary attributes are not used to infer causes.
- Add a read-only Datadog Logs Search API v2 evidence source with exact `hookstorm.*` filters, bounded 24-hour windows, site/index configuration, and cursor pagination.
- Expose `hookstorm_search_datadog_receiver_evidence` with local-run correlation; incomplete, timed-out, warned, limited, or continuation-page results never confirm root cause.
- Add nanosecond-precise OTLP timestamp parsing, severity-range normalization, and incomplete-source safeguards for malformed identity-bearing records.
- Require structurally valid, bounded OTLP identity attributes; malformed attribute arrays/key-value pairs and all-zero trace/span identifiers suppress evidence confirmation.
- Preserve bounded custom OTLP severity text only as context, use severity-number ranges as the canonical level, and reject conflicting standard severity text.
- Analyze all matching records within the requested OTLP source limit while returning at most 100 sanitized record details.
- Keep provider adapters read-only; retain explicit opt-in and loopback-only replay, and document the remaining receiver-side atomic-deduplication requirement.

### Security

- Pin webhook and verification connections to the exact DNS address set resolved before the run, preventing connection-time re-resolution from bypassing target validation while preserving the original hostname for HTTP Host and TLS SNI.

### MCP integration

- Add an optional local MCP server for sanitized run inspection, scenario introspection, and failure diagnosis.
- Add an explicitly opt-in, loopback-only replay tool that checks the failed run, scenario fingerprint, and target before sending one selected event.
- Add a dedicated Python 3.12 CI job for MCP server tools and replay safeguards.
- Add scenario-aware MCP run analysis with privacy-preserving payload/header metadata and evidence-bounded recommendations.
- Add atomic batch replay for up to 50 explicitly selected failed events, retaining loopback-only and per-call confirmation safeguards.
- Expand HTTP failure classification for conflicts, payload limits, media types, and redirects.
- Preserve the source request correlation ID during MCP replay while storing the replay as a separate history run.

### Audit fixes

- Use provider-shaped GitHub delivery GUIDs and keep Shopify delivery IDs distinct from merchant-action event IDs in generated fixtures.
- Refresh generated GitHub Actions and GitLab CI install pins to the latest reviewed main revision.

### UX and automation

- Add a self-contained `hookstorm demo` that exercises retries and duplicate delivery against a temporary loopback-only receiver.
- Allow `hookstorm run` and `watch` to use `HOOKSTORM_TARGET_URL` when `--target` is omitted.
- Add provider-oriented starter scenario templates for generic HMAC, Stripe, GitHub, Shopify, and Standard Webhooks, including typical GitHub and Shopify request headers.
- Add `hookstorm watch` to validate and rerun scenarios when their files change.
- Add `hookstorm update-workflow` to refresh only the pinned HookStorm install SHA in generated CI workflows.
- Generate an optional default-branch-only GitLab CI pipeline with serialized baseline comparison and JUnit artifacts.
- Add actionable hints for common delivery failures and document the new CLI workflows.


### Reliability and safety hardening

- Require setuptools 84.1.0 or newer for package builds, avoiding the affected range in the Windows legacy wheel-installation advisory (GHSA-xmj3-9gf7-h52w).
- Require PyYAML 6.0.4 or newer to avoid exponential YAML merge-key expansion when loading scenarios.
- Limit JSON object/array nesting to 128 levels and convert excessively nested YAML, response, and history input into controlled validation or assertion errors.

- Reject case-insensitive duplicate event request headers to avoid ambiguous HTTP field values.

- Keep the `:memory:` SQLite history database alive across save/list/show operations within one process.

- Cancel and await sibling delivery workers if one concurrent worker exits with an unexpected exception, preventing requests from outliving the run's HTTP client.

- Enforce absolute per-attempt and verification request deadlines so slow-drip responses cannot evade `timeout_ms`.
- Request identity-encoded responses and reject unexpected compression before decompression, preventing compressed responses from bypassing the 2 MiB memory limit.
- Preserve source scenario order in reports when deliveries are intentionally executed in reverse.
- Validate consistency between final delivery attempts, delivery outcomes, verification outcomes, and the overall history success flag; verify all duplicated SQLite identifiers, status flags, and metric columns against the stored JSON record.

### Delivery, diagnostics, and integration improvements

- Add a shared-clock waterfall view to the interactive HTML report, reusing search, result/fault filters, and sort controls across both timeline layouts.
- Show deterministic transport fault markers in terminal run summaries and `history show`, including the affected attempt and event.
- Expand `hookstorm init` into an interactive scenario wizard for event identity, signature provider, retries, and duplicate deliveries; expose the same options as non-interactive flags.
- Add deterministic per-attempt client-side fault injection for pre-send connection errors and post-processing acknowledgement loss; preserve markers in history and add fault-aware filtering and sorting to the interactive HTML timeline.
- Validate history run metrics and delivery identities before storage or baseline comparison; reject non-finite JSON numbers in imported baselines.
- Pin repository and generated GitHub Actions workflows to reviewed full commit SHAs, and refresh the scaffolded HookStorm installer reference to the latest reviewed revision.
- Add Python 3.14 to the CI compatibility matrix and package classifiers.
- Restrict local history databases and exported baseline files to owner-only POSIX permissions.
- Smoke-test installed wheel and source distributions using only the generated scenario and the installed CLI.
- Keep `hookstorm init` working when Windows reports the current directory through an 8.3 short-path alias.

### Release hardening

- Attach the validated wheel and source distribution to the published GitHub Release from a separate least-privilege job.

- Reject malformed, zero, and out-of-range target URL ports before opening a connection.
- Reject duplicate YAML mapping keys instead of silently accepting the last value.
- Add a configurable scenario-wide runtime budget with worst-case preflight estimation and hard cancellation; preserve existing baseline fingerprints for the default budget.
- Require published release commits to be reachable from main before building distributions.
- Pin GitHub Actions used in CI and release workflows to reviewed full commit SHAs.
- Require a separate explicit `--allow-insecure-http` opt-in for non-loopback HTTP targets, including generated pytest and staging workflow integrations.
- Stream webhook and verification responses with a 2 MiB decoded-body cap to bound memory use on untrusted endpoints.
- Refresh generated and copy-ready staging workflow pins to the revision containing the scenario runtime deadline and URL validation hardening.

### Core alpha capabilities

- Add bounded concurrent delivery for independent events (1–50 workers; sequential by default).
- Preserve scenario order in reports when concurrent requests finish out of order.
- Add nested JSON subset assertions with strict boolean-versus-number matching.
- Validate signature configuration before sending any scenario traffic.
- Add `hookstorm export-pytest` to generate pytest integration tests from YAML scenarios.
- Add provider-compatible Stripe, GitHub, and Shopify HMAC signature headers while preserving the generic format.
- Add Stripe timestamp offsets for receiver replay-window tests.
- Add a searchable HTML delivery timeline with result filters and expandable attempt details.
- Extend the local demo receiver and add provider-specific example scenarios.
- Add JUnit XML reports with per-delivery testcases and distinct assertion-failure / transport-error elements.
- Publish pytest JUnit results from every OS / Python CI matrix job.
- Add a GitHub Actions workflow that runs local provider-signature, retry, duplicate, and out-of-order scenarios and uploads JUnit artifacts.
- Add opt-out local SQLite run history with sanitized per-delivery outcomes.
- Add `history list`, `history show`, and `history compare` CLI commands.
- Detect pass-rate, failed-delivery, delivery-coverage, per-delivery latency, and p95 latency regressions; return a CI-friendly nonzero exit code when regressions are found.
- Add versioned, sanitized JSON baseline export and `history compare-file` for comparing runs across ephemeral CI runners.
- Gate the built-in GitHub Actions webhook scenarios against cached main-branch baselines; refresh baselines only after successful main runs.
- Add a copy-ready GitHub Actions regression workflow and staging scenario for application repositories, with fork-PR secret isolation and trusted-main baseline refreshes.
- Document environment setup, remote-target safety, scenario adaptation, and baseline cache behavior for external projects.
- Add `hookstorm init` to generate a starter webhook scenario and a pinned GitHub Actions staging workflow with safe no-overwrite defaults.
- Add tests for generated workflow YAML / Bash syntax, scenario validation, custom providers, path safety, and overwrite behavior.
- Add `hookstorm doctor` to validate integration scenarios, endpoint configuration, and required signing secrets before webhook delivery.
- Add optional DNS/TCP and HTTPS TLS preflight checks that send no HTTP request or webhook event, and run them before staging CI tests.
- Add `hookstorm doctor --verbose` with DNS IPv4 / IPv6 results, per-address connection timings, TLS protocol and cipher details, and certificate expiry diagnostics.
- Add `hookstorm doctor --format json` with versioned machine-readable check results, readiness status, summaries, and CI-friendly exit codes.

- Add an optional read-only post-delivery business-state probe with run-scoped verification, report output, and history regression checks.
- Add environment-backed Bearer and API-key authentication for verification probes with preflight checks and secret-safe reporting.
- Extend `hookstorm doctor` to validate verification credentials and enforce HTTPS for authenticated remote probes without sending credentials.
- Add Standard Webhooks v1 HMAC signing with `whsec_` key validation, stable message IDs, and fresh timestamped signatures per retry.
- Add a deterministic commit-then-drop receiver failure and a scenario that verifies idempotent processing after an ambiguous acknowledgement.
- Extend `hookstorm init` and CI scenarios with Standard Webhooks support.
- Add per-event run-relative scheduling offsets without blocking available concurrency slots.
- Attach an opaque SHA-256 fingerprint of behavior-defining scenario settings to each run and portable baseline.
- Treat changed scenario configuration as a regression unless the comparison explicitly opts into `--allow-config-change`.
- Warn when comparing legacy baselines that predate scenario fingerprints.
- Reject duplicate delivery identities in history comparisons instead of silently overwriting a delivery result.
- Document how to refresh baselines after intentional scenario contract changes.
- Reject non-ASCII and control characters in webhook header values before any network request.
- Require unique event IDs within a scenario to protect idempotency and history comparisons.
- Use full UUID run identifiers to reduce the risk of history key collisions.
- Refresh the generated GitHub Actions installer pin and add a regression assertion for the pinned revision.
- Build and install-test the wheel in an isolated environment on every CI matrix job.
- Add a public release checklist covering artifact validation, GitHub Releases, and optional PyPI trusted publishing.

### Initial implementation

- Add YAML scenario validation and CLI commands (run, validate).
- Add retries, duplicate delivery, reverse event ordering, delays, timeouts, and HMAC modes.
- Add HTTP status and JSON response assertions.
- Add JSON and self-contained HTML reports.
- Block non-loopback targets by default.
- Add local demo receiver, sample scenarios, tests, and GitHub Actions CI.
