# HookStorm MCP server

HookStorm includes an optional local Model Context Protocol (MCP) server. It lets an MCP host inspect local webhook test history, validate scenarios, and diagnose failed deliveries. The server is local-first and uses the same HookStorm engine and SQLite history as the CLI.

## Install

Install HookStorm with the optional MCP extra from the repository checkout:

~~~bash
python -m pip install -e ".[mcp]"
~~~

The extra installs the official MCP Python SDK and its development CLI. The server command is:

~~~bash
hookstorm-mcp
~~~

The default transport is stdio. The MCP process does not open a listening network port.

For development, the MCP Inspector can launch the module directly:

~~~bash
mcp dev src/hookstorm/mcp_server.py
~~~

## Configure the local workspace

The server reads these environment variables:

| Variable | Default | Purpose |
|---|---|---|
| HOOKSTORM_MCP_SCENARIO_ROOT | Current working directory | Root directory in which MCP may inspect YAML scenarios |
| HOOKSTORM_HISTORY_DB | HookStorm's normal local history database | Select the same run history used by the CLI |
| HOOKSTORM_MCP_ENABLE_REPLAY | Disabled | Set to 1 to enable the local loopback replay tools |
| HOOKSTORM_MCP_EVIDENCE_ROOT | HOOKSTORM_MCP_SCENARIO_ROOT | Directory containing trusted receiver-side JSON, JSONL, or NDJSON evidence exports |
| HOOKSTORM_LOKI_URL | Unset | Optional HTTPS Loki base URL (HTTP is allowed only for loopback) |
| HOOKSTORM_LOKI_SELECTOR | Unset | Fixed simple Loki stream selector, e.g. `{app="hookstorm-receiver"}` |
| HOOKSTORM_LOKI_USERNAME | Unset | Optional username for Loki Basic authentication |
| HOOKSTORM_LOKI_API_TOKEN | Unset | Optional API token/password paired with the Loki username |
| HOOKSTORM_LOKI_BEARER_TOKEN | Unset | Optional bearer token; use instead of Basic authentication |
| HOOKSTORM_LOKI_TENANT | Unset | Optional single Loki tenant sent as `X-Scope-OrgID` |
| HOOKSTORM_DATADOG_SITE | datadoghq.com | Datadog site hostname; must be one of the supported official Datadog sites |
| HOOKSTORM_DATADOG_API_KEY | Unset | Datadog API key for Logs Search |
| HOOKSTORM_DATADOG_APP_KEY | Unset | Datadog application key with `logs_read_data` permission |
| HOOKSTORM_DATADOG_INDEX | Default indexes | Optional single Datadog log index to narrow searches |
| HOOKSTORM_GITHUB_TOKEN | Unset | Optional GitHub token with repository Webhooks: read permission |
| HOOKSTORM_STRIPE_API_KEY | Unset | Optional restricted/test Stripe key with Events read access |
| HOOKSTORM_SHOPIFY_CLI | shopify | Optional path to Shopify CLI 5.1+ executable |

Scenario paths must resolve inside HOOKSTORM_MCP_SCENARIO_ROOT. The server accepts YAML files in the root or its scenarios directory for listing, and limits individual scenario files to 2 MiB. Symlinks that resolve outside the configured root are rejected.

## Available tools

| Tool | Behavior |
|---|---|
| hookstorm_list_runs | List recent sanitized runs, optionally filtered by scenario |
| hookstorm_find_deliveries | Search a bounded recent history window by event ID, event type, scenario, and pass/fail status |
| hookstorm_inspect_run | Retrieve one run with attempt details and failure categories |
| hookstorm_list_scenarios | List YAML scenarios in the root and scenarios/ |
| hookstorm_inspect_scenario | Validate a scenario and inspect event identities, retry settings, expected statuses, and assertion keys |
| hookstorm_diagnose_run | Explain recorded failures from stored history |
| hookstorm_analyze_run | Combine failed attempts with scenario settings and privacy-preserving context |
| hookstorm_replay_failed_delivery | Replay one failed event after the replay safeguards pass |
| hookstorm_replay_failed_deliveries | Replay up to 50 selected failed event IDs in one confirmed run |
| hookstorm_replay_with_idempotency_guard | Replay one failed event only after matching explicit pre- and post-replay business-state assertions |
| hookstorm_list_github_deliveries | List repository webhook delivery metadata from GitHub's read-only REST API |
| hookstorm_inspect_github_delivery | Inspect one GitHub delivery and optionally correlate it with a local run |
| hookstorm_retrieve_stripe_event | Retrieve one canonical Stripe Event; optionally compare it with a local run |
| hookstorm_list_stripe_events | Search a bounded page of Stripe Events by type, creation time, pagination cursor, and account-wide delivery_success |
| hookstorm_list_shopify_deliveries | Read Shopify webhook delivery logs through an authenticated Shopify CLI session; optionally correlate them with a local run |
| hookstorm_inspect_receiver_evidence | Match trusted structured receiver JSONL/NDJSON logs to an exact event and confirm only a consistent allowlisted failure code |
| hookstorm_inspect_otel_evidence | Normalize a trusted OpenTelemetry OTLP JSON export and inspect exact webhook identity attributes, trace/span context, and receiver errors |
| hookstorm_search_loki_receiver_evidence | Search a configured Loki stream for an exact event in a bounded time window; optionally link evidence to a local run |
| hookstorm_search_datadog_receiver_evidence | Search Datadog receiver logs for an exact event in a bounded time window with optional local-run correlation |

Run and delivery attempt summaries include safe retry metadata when available: `error_category`, `retry_delay_ms`, and `retry_delay_source`. The raw `Retry-After` response header, request/response bodies, authorization values, and payload contents are not returned.
| hookstorm_investigate_delivery | Combine selected receiver evidence sources, optional provider records, local HookStorm runs, correlated replays, and saved idempotency checks into one event timeline |

### Unified delivery investigation

Use `hookstorm_investigate_delivery(event_id, start, end, sources, ...)` when an agent should assemble one event investigation rather than call the receiver-source tools separately.

For automatic source selection, pass `sources=["auto"]`. HookStorm selects JSONL/OTLP only when their file paths are explicitly supplied, Loki only when both `HOOKSTORM_LOKI_URL` and `HOOKSTORM_LOKI_SELECTOR` are configured, and Datadog only when both read credentials are configured. An omitted path or incomplete integration is reported under `source_selection.skipped`; HookStorm does not scan arbitrary directories looking for logs.

Set `provider_source="auto"` to select a provider only when the provider credentials and lookup identity are sufficient. Stripe requires an `evt_...` Event ID and `HOOKSTORM_STRIPE_API_KEY`; GitHub requires a read token plus explicit owner/repository/hook/delivery IDs; Shopify requires an explicit store and an available Shopify CLI. If more than one provider is actionable and no `provider` hint narrows the choice, HookStorm skips the provider query and reports `provider_selection.status="ambiguous"`. This prevents an agent from making an arbitrary external API call. Pass an explicit `provider_source` to override automatic choice.

When no receiver sources are configured, the report remains incomplete and cannot confirm a root cause. The selection report contains source names and reasons only; credential values are never included. Auto selection is read-only: it never initiates replay.

Example for a Stripe Event with a local receiver export:

~~~python
result = hookstorm_investigate_delivery(
    event_id="evt_123",
    start="2026-11-28T10:00:00Z",
    end="2026-11-28T11:00:00Z",
    sources=["auto"],
    evidence_path="receiver.jsonl",
    provider="stripe",
    provider_source="auto",
)
~~~

The returned `source_selection` and `provider_selection` explain which integrations were used and why others were skipped.

The required `sources` list selects one or more of `jsonl`, `otel`, `loki`, and `datadog`. Local JSONL uses `evidence_path`; an OpenTelemetry export uses `otel_evidence_path`; Loki and Datadog use the MCP server's existing credentials and fixed query configuration. The `start` and `end` values must include a timezone and define a half-open window no longer than 24 hours. Each selected source receives the same exact event/provider/delivery/request filters and result limit.

The tool returns:

- A combined receiver-evidence result. A source error, query warning, truncated result, malformed record, or incomplete page suppresses overall root-cause confirmation, even when another source contains a plausible failure.
- Per-source completeness and result counts, so the agent can distinguish "no match" from "source could not be queried".
- Local HookStorm runs that contain the event, with retries, outcomes, deterministic local diagnoses, and correlation IDs. Set both `run_id` and `scenario_path` to verify the selected run against its saved scenario fingerprint; without them, history matches are observations, not confirmed joins.
- Replay runs linked through the source run's `correlation_run_id`, when they remain inside the configured history lookback.
- A timeline combining receiver-log timestamps with local run start times, plus a separate `idempotency_state_checks` section for ordered pre/post probes.

### Evidence consistency and root-cause explanation

The unified report also includes two deterministic analysis sections:

- `evidence_consistency` compares each receiver source independently, provider identity/correlation checks, local reproduction observations, and saved business-state probes. It reports `consistent`, `conflicting`, `incomplete`, or `insufficient_evidence`.
- `root_cause_explanation` provides a bounded narrative with a status of `confirmed`, `conflicted`, `incomplete`, or `unconfirmed`, the cause (when confirmed), supporting facts, limitations, and recommended next steps.

A receiver-source disagreement on confirmed allowlisted failure codes blocks a single root-cause conclusion. A provider/local identity or fingerprint mismatch is reported as a linkage conflict, but does not erase an independently confirmed receiver-side cause. Different provider and local HTTP status codes are shown as divergent observations, not automatically as a contradiction, because they may describe separate attempts or environments. A failed idempotency probe is an observed business-state mismatch, not proof of which component caused it.

The explanation is rule-based and deterministic; it does not parse free-form log messages, payloads, stack traces, or arbitrary provider response text. Provider responses and Stripe Event creation are not promoted into receiver root-cause claims.

### Unified Investigation Report

Every `hookstorm_investigate_delivery` response now includes an additive, versioned `investigation_report` object (`schema_version: 1`). It is a compact incident summary built only from the existing receiver-evidence, evidence-consistency, root-cause, replay-recommendation, local-history, and timeline results; the detailed sections remain available unchanged for inspection.

The report groups its output into:

- `status`, `headline`, and `summary`: whether the receiver cause is confirmed, conflicted, incomplete, unconfirmed, or supported by insufficient evidence.
- `root_cause`: the cause only when the existing receiver-side confirmation rules passed, plus supporting facts and conflicts. Qualitative confidence is `high` only for a confirmed structured receiver cause; otherwise it is `not_assigned`. No numeric confidence or severity is invented.
- `evidence` and `findings`: bounded source completeness, provider observations, local-history context, contradictions, and divergent observations.
- `timeline`: entry count, truncation flag, and bounded query window. The detailed timeline remains in the existing top-level `timeline` field.
- `replay` and `actions`: eligibility and reason codes, any durable attempt state, recommended manual next steps, and actions that this report explicitly does not perform.
- `proof_boundaries` and `limitations`: what each source can and cannot establish.

The report is additive and does not replace the existing response fields. It is strictly read-only: `execution_started` is always false, it never requests provider redelivery, and a `ready_for_review` replay candidate still requires the separate guarded replay tool, its preflight, explicit confirmation, and before/after idempotency assertions. Payloads, request headers, response bodies, secret values, and raw provider messages are not copied into the summary.

### Guarded replay recommendation

The same investigation response includes `replay_recommendation`. It is advisory only: it never sends a webhook request and does not call the replay tool.

HookStorm recommends a guarded local replay only when all of these are true:

- `run_id` and `scenario_path` were supplied together, and the saved scenario fingerprint plus event-to-delivery link are confirmed.
- Exactly one matching local delivery exists and it is recorded as failed.
- The original target passes the existing loopback-only replay validation.
- The selected scenario contains a read-only `verify` endpoint for pre/post business-state assertions.
- The local history lookback completed without unreadable records; no linked replay already exists for this event, and no failed post-replay state assertion is unresolved.

Possible statuses are `ready_for_review`, `preview_only`, `needs_context`, `blocked`, and `not_recommended`. An incomplete local-history lookback or unreadable history entry blocks the recommendation because an earlier replay cannot be ruled out. The response explicitly returns `requires_confirmation=true` and `provider_redelivery=false`. `ready_for_review` means the candidate passed these static checks; it is not approval to execute. The output contains the source run, scenario path, event, loopback target, failed-attempt count, reason codes, and required operator inputs. It deliberately does not invent expected business-state JSON.

For a candidate, use `hookstorm_replay_with_idempotency_guard` as a separate step. First call it with `confirm=false` to review the read-only pre-replay probe. Supply different expected unprocessed and processed JSON states. Only after the preview and state assertion have been reviewed should an operator explicitly call with `confirm=true`. If replay is disabled, the recommendation is `preview_only`; no configuration is changed and no request is sent.

The replay recommendation concerns HookStorm's local loopback reproduction only. It is not a provider redelivery recommendation, does not ask GitHub/Stripe/Shopify to resend anything, and never suggests using a remote or production target.

### Guarded replay hardening and recovery

A confirmed replay call first creates a durable SQLite reservation keyed by `(source_run_id, event_id)` using an atomic write transaction. Concurrent MCP calls and separate server processes sharing the same history database cannot both reserve the same source-run/event pair. The reservation is permanent; HookStorm never silently releases it after a timeout, process interruption, failed verification, or history-write failure.

After the webhook request returns, HookStorm saves the sanitized replay result and an explicit pending post-replay probe state **before** calling the read-only postcondition endpoint. The record is then updated with the final probe outcome. This preserves evidence if the MCP process stops during verification.

Reservation states include `in_progress`, `verification_pending`, `verified`, `unverified`, `outcome_unknown`, `verification_failed`, and `history_save_failed`. When `run_scenario` raises after reservation, the request may already have reached the receiver; the tool returns `execution_status=outcome_unknown`, marks `retry_allowed=false`, and exposes only the exception type, not raw exception text. A failed post-probe transport or history write is also recorded as an unresolved state and does not unlock another attempt.

The investigation response exposes `local_history.replay_attempt` when `run_id` is supplied. The replay recommendation blocks when a reservation exists or when the reservation table cannot be read. This remains true after an MCP process restart. Before creating a first reservation, HookStorm also scans bounded legacy run history for replay records created before reservations existed; if that scan is incomplete or cannot be validated, the new replay is blocked.

Recovery is deliberately manual: inspect the durable attempt record, the saved replay run (if available), receiver logs, and the business-state endpoint. Do not retry merely because a client timed out or a postcondition could not be read. The reservation also protects only HookStorm calls sharing this local history database; the receiver must independently enforce atomic idempotency by event ID against provider retries and external concurrent requests.

The tool reads only the receiver sources listed in `sources` and local HookStorm history by default. Use `sources=["auto"]` to select configured sources and inspect the returned `source_selection` report. It does not silently contact provider APIs. To add one explicit provider source, set `provider_source` to `github`, `stripe`, or `shopify`:

| Provider source | Required / relevant arguments | Timeline meaning |
|---|---|---|
| GitHub | `github_owner`, `github_repo`, `github_hook_id`, and numeric `github_delivery_id`; configure `HOOKSTORM_GITHUB_TOKEN` | One repository webhook delivery attempt. When supplied, `provider_delivery_id` must match both the provider GUID and `X-GitHub-Delivery`. |
| Stripe | No extra lookup arguments; configure `HOOKSTORM_STRIPE_API_KEY`; `event_id` identifies the Event. If `provider_delivery_id` is supplied, it must equal this Event ID; `request_id` is checked when supplied. | A `provider_event_created` marker only. Stripe's Events API is not endpoint delivery-attempt history; `pending_webhooks` is account-wide. |
| Shopify | Optional `shopify_since`, `shopify_until`, `shopify_status`, `shopify_store`, and `shopify_client_id`; configure an authenticated Shopify CLI 5.1+ session | Matching provider-side delivery records filtered by exact `event_id`, and by `request_id` / `provider_delivery_id` (`delivery_id`) when supplied. |

The result keeps `provider_evidence` separate from `receiver_evidence`. Provider records are observations at the provider/API or HTTP-delivery boundary; they never establish an internal receiver root cause and do not change the receiver-source completeness calculation. A Shopify query returning exactly the requested record limit is marked incomplete because further records may exist. Stripe records are deliberately labelled as Event creation, never as a delivery attempt. If the provider query cannot be completed, `provider_evidence.status` is `error` and receiver evidence retains its own independent completeness and root-cause result. The `start`/`end` interval is applied to receiver evidence sources; provider adapters use their own exact identity lookup or bounded Shopify relative-time query. Provider timeline entries include `within_receiver_query_window` when their timestamp can be parsed, so an event outside the receiver query window is not silently presented as an in-window observation.

Example GitHub investigation:

~~~json
{
  "event_id": "evt_123",
  "start": "2026-11-28T10:00:00Z",
  "end": "2026-11-28T11:00:00Z",
  "sources": ["jsonl", "otel"],
  "provider": "github",
  "provider_delivery_id": "0b989ba4-242f-11e5-81e1-c7b6966d2516",
  "provider_source": "github",
  "github_owner": "octocat",
  "github_repo": "hello-world",
  "github_hook_id": 42,
  "github_delivery_id": 12345678,
  "run_id": "run_123",
  "scenario_path": "scenarios/payment.yaml"
}
~~~

Use the dedicated provider tools when you need to discover a GitHub delivery ID or inspect a broader set of Shopify/Stripe events before running an exact investigation.

### Persisted idempotency evidence

New guarded replays now save only the safe outcome of their read-only pre- and post-replay state probes in the replay run's history. The stored record includes the event identity, source-run correlation ID, query-free probe target, HTTP status, latency, and assertion pass/fail flags. Raw error text, expected business values, response bodies, credentials, and request headers are not persisted.

The investigation tool exposes these as ordered `before_replay` and `after_replay` checks. These probes do not have independent wall-clock timestamps in the current schema, so they are shown by known order rather than assigned invented times. Historical guarded replays created before this change do not contain persisted probe outcomes.

A replay run is now marked unsuccessful in overall run history when its post-replay idempotency assertion fails, even when the webhook POST itself received an expected HTTP acknowledgement. This keeps transport success distinct from business-state success.

### Search recent deliveries

Use `hookstorm_find_deliveries` to locate delivery attempts without opening run records one by one. It supports exact filters for `event_id`, `event_type`, and `scenario`, plus `status=failed|passed|all`. By default it returns failed deliveries from the newest 100 runs. Set `lookback_runs` from 1 to 500 and `limit` from 1 to 100 to control the search cost and result size.

The response includes run identifiers, event identity, attempt statuses and timings, bounded diagnostic categories, and the sanitized target. It does not return payload values, custom header values, or response bodies. When more matches exist than the requested result limit, `has_more` is true. The search never sends webhook requests.

Scenario inspection never returns payload values. Run inspection uses the existing sanitized history record; it does not retrieve or reconstruct request bodies, headers, or receiver response bodies.

## Provider event and delivery sources

Provider tools are read-only. They never ask a provider to redeliver an event, and they do not persist provider payloads or raw provider responses in HookStorm history.

### GitHub repository webhook deliveries

Set `HOOKSTORM_GITHUB_TOKEN` to a fine-grained personal access token or GitHub App token with **Webhooks: read** access to the repository. Then call:

- `hookstorm_list_github_deliveries(owner, repo, hook_id, limit, status)` to list recent deliveries.
- `hookstorm_inspect_github_delivery(owner, repo, hook_id, delivery_id)` to inspect one delivery's request and response metadata.

The detail tool returns the provider delivery GUID, event name/action, delivery timestamp, HTTP status, duration, a query-free destination URL, payload byte counts and SHA-256 fingerprints. It returns only allowlisted request/response header names and values; signature headers, authorization, arbitrary headers, request payload values, and response bodies are not returned. GitHub API responses are capped at 2 MiB and payload fingerprints at 1 MiB.

To compare a delivery with a local run, pass both `run_id` and `scenario_path` to `hookstorm_inspect_github_delivery`. A correlation is `confirmed` only if the GitHub GUID/header agree, the local scenario fingerprint still matches the saved run, the canonical JSON payload fingerprint and event type match, and the destination matches. A payload-only match is not enough to authorize replay. Status-code agreement is reported separately; a 4xx/5xx response confirms what the receiver returned, not the internal reason it returned it.

### Stripe Events

Set `HOOKSTORM_STRIPE_API_KEY` to a restricted or test-mode secret key with Events read access.

- `hookstorm_retrieve_stripe_event(event_id)` retrieves one canonical Event using `GET /v1/events/{id}`.
- `hookstorm_list_stripe_events(limit, event_type, event_types, delivery_success, created_after, created_before, starting_after, ending_before)` searches up to 100 Events per page and returns a cursor when more results exist. Optional `run_id` and `scenario_path` let the tool compare each Event with one local run.

Both tools return allowlisted Event metadata and canonical payload fingerprints, not nested object values. The list tool supports Stripe's `delivery_success` filter. This flag describes whether **all webhook endpoints** have successfully received the Event: `false` also includes Events still pending delivery and Events whose attempts have failed. It is account-wide; it does not identify which endpoint failed or return that endpoint's response. The Events API only exposes Events from the last 30 days. Use pagination cursors to inspect additional pages.

This is an **event source**, not a per-endpoint delivery-attempt log source. Stripe's Events API retrieves and filters Event objects, while per-endpoint attempt status, response details, and retry timelines must be inspected through Stripe's Dashboard webhook delivery view. `delivery_attempt_history_available` is therefore always `false`. A matching Event ID and payload can confirm which event a local scenario represents, but it cannot confirm that a particular endpoint attempt failed.

### Shopify webhook delivery logs

Shopify CLI 5.1+ exposes historical app logs, including webhook deliveries, in JSON. Authenticate a user on the machine that runs MCP with `shopify auth login`, then call `hookstorm_list_shopify_deliveries`. The MCP process runs `shopify app logs --type webhook --json --no-input` from `HOOKSTORM_MCP_SCENARIO_ROOT`. Optional `store` and `client_id` filters narrow the app/store. `since` accepts whole-hour or whole-day relative offsets up to `168h`/`7d`; when `until` is supplied, it must describe a later boundary and the interval must be no longer than 24 hours. For example, `since="168h", until="144h"` inspects the window from seven to six days ago. Without `until`, the window may be at most 24 hours. `limit` accepts 1–1,000.

The command needs an existing interactive Shopify account session; Shopify's changelog states that CI automation tokens are not supported for this log command. Set `HOOKSTORM_SHOPIFY_CLI` if the executable is not named `shopify` on `PATH`. The adapter disables optional Shopify CLI usage telemetry, does not pass through `--verbose`, does not invoke a shell, does not expose CLI stderr, and sanitizes JSON records before returning them. The CLI's 2 MiB JSON output limit and command timeout are enforced. Some records may omit or truncate body data; those records cannot be joined by payload fingerprint.

Pass both `run_id` and `scenario_path` to `hookstorm_list_shopify_deliveries` to attach a per-record correlation result. A `confirmed` join requires the saved scenario fingerprint, Shopify event identity, payload fingerprint, topic, and target to agree. Missing or conflicting fields result in `partial` or `unmatched`, never a nearest-run guess.

### Structured receiver-side evidence

Provider delivery records show what the provider observed at the HTTP boundary. They do not expose the receiver's internal signature verifier, handler, database, or queue logs. To make a receiver-side cause confirmable without asking the model to infer it, export structured application logs as UTF-8 JSONL/NDJSON and call `hookstorm_inspect_receiver_evidence(evidence_path, event_id, provider, provider_delivery_id, request_id)`.

The file must be inside `HOOKSTORM_MCP_EVIDENCE_ROOT` (default: the configured scenario root), use a `.jsonl` or `.ndjson` extension, and contain records with this versioned schema:

~~~json
{
  "schema_version": 1,
  "timestamp": "2026-11-28T10:15:00Z",
  "provider": "stripe",
  "provider_delivery_id": "evt_1A2B3C",
  "event_id": "evt_1A2B3C",
  "event_type": "payment_intent.succeeded",
  "request_id": "req_123",
  "trace_id": "trace_123",
  "component": "webhook-handler",
  "severity": "error",
  "outcome": "rejected",
  "error_code": "signature_invalid"
}
~~~

The tool accepts only exact event ID matches and requires at least one additional identity scope (`provider`, `provider_delivery_id`, or `request_id`) before it can confirm a cause. Confirmation requires every matching record to be an ERROR/CRITICAL failed or rejected outcome, all records to report the same explicit allowlisted `error_code`, and the source file to be complete and valid. Event ID alone can produce matching records for inspection, but never a confirmed root cause. Supported codes include signature failures, timestamp expiry, payload validation, unsupported event types/routes, database and queue failures, downstream timeouts/rejections, idempotency conflicts, rate limiting, and internal processing errors.

Malformed or skipped records, conflicting failure codes, successful/duplicate outcomes mixed with failures, or unknown error codes suppress confirmation. The tool returns structured metadata and a deterministic explanation; raw messages, stack traces, payloads, arbitrary fields, and headers are not returned. It caps files at 4 MiB, lines at 16 KiB, records at 10,000, and returned matches at 100. When optional `run_id` and `scenario_path` are supplied, the tool separately confirms the link to the local HookStorm run using the saved scenario fingerprint and exact event ID/type. A receiver log match and a local-run match are distinct claims.

A confirmed cause means the trusted receiver log explicitly recorded the allowlisted failure code for that event. HookStorm does not independently attest that the log producer is correct; export logs from a trusted source and preserve the event/request identifiers across your provider and receiver instrumentation.

### OpenTelemetry OTLP JSON exports

Use `hookstorm_inspect_otel_evidence(evidence_path, event_id, provider, provider_delivery_id, request_id)` when receiver logs are exported in the standard OTLP/JSON Protobuf format. The source accepts a single `.json` ExportLogsServiceRequest document, or `.jsonl`/`.ndjson` where each non-empty line is one complete ExportLogsServiceRequest JSON envelope. Files must be inside `HOOKSTORM_MCP_EVIDENCE_ROOT`. Files are capped at 4 MiB and 10,000 LogRecords are inspected per export. The `limit` argument defaults to 100 and accepts 1–500; the response returns at most 100 sanitized matches, while completeness and root-cause checks are computed across all records within the requested source limit.

The adapter walks `resourceLogs[].scopeLogs[].logRecords[]`. It maps OTLP `timeUnixNano` (falling back to `observedTimeUnixNano`), `severityNumber`/`severityText`, `traceId`, `spanId`, `eventName`, resource `service.name`, and scope name into the shared evidence contract. OTLP severity-number ranges map to HookStorm's `debug`, `info`, `warning`, `error`, and `critical` levels. Known standard severity text that conflicts with a supplied number marks the record malformed; a short custom `severityText` token is preserved as context while the numeric range determines the normalized level. Free-form severity strings are rejected. If the number is unspecified, a recognized standard severity text is required. Hex trace/span identifiers are validated and retained for diagnostics; all-zero IDs are rejected.

Webhook identity and diagnosis must be explicit string attributes; the adapter never guesses from `Body`, exception text, or arbitrary attributes:

| OTLP attribute | Normalized field |
|---|---|
| `hookstorm.event_id` | Required event ID |
| `hookstorm.provider` | Provider name |
| `hookstorm.provider_delivery_id` | Provider delivery ID |
| `hookstorm.event_type` | Provider event type/topic |
| `hookstorm.request_id` or `http.request.id` | Receiver request ID |
| `hookstorm.outcome` | Required outcome: accepted, processed, duplicate, failed, or rejected |
| `hookstorm.error_code` | Explicit allowlisted receiver error code |
| `hookstorm.component` | Optional handler/component name |
| `event.name` | Optional event name |

`service.name` from Resource attributes and the instrumentation scope name provide a component fallback. `traceId` and `spanId` are preserved as lowercase hexadecimal metadata. Raw `Body`, exception messages, stack traces, arbitrary attributes, and resource values are never returned. Structurally valid log records without `hookstorm.event_id` are ignored as unrelated application logs. Malformed attribute arrays or key/value pairs make the source incomplete because the event identity cannot be assessed reliably, and suppress root-cause confirmation.

A root cause is confirmed only under the same evidence rules as JSONL and Loki: exact event ID plus at least one additional provider/delivery/request identity filter, complete evidence, failed/rejected outcome, error severity, and one consistent allowlisted `hookstorm.error_code`. Supplying a `run_id` and `scenario_path` separately links the record to a local HookStorm run using the saved scenario fingerprint.

This tool reads exported files; it does not call an OTLP Collector's `/v1/logs` endpoint. OTLP/HTTP `/v1/logs` is an ingest endpoint that receives telemetry via POST, not a search API. Export or retrieve the trusted JSON data from your observability pipeline first, then point HookStorm at that file.

### Datadog receiver logs

Configure Datadog access on the MCP server, not in tool arguments:

- `HOOKSTORM_DATADOG_SITE`: one of `datadoghq.com`, `us3.datadoghq.com`, `us5.datadoghq.com`, `datadoghq.eu`, `ap1.datadoghq.com`, `ap2.datadoghq.com`, `uk1.datadoghq.com`, `ddog-gov.com`, or `us2.ddog-gov.com`. The default is `datadoghq.com`.
- `HOOKSTORM_DATADOG_API_KEY` and `HOOKSTORM_DATADOG_APP_KEY`: required read credentials. The application key must have the `logs_read_data` permission. Keys are sent only in Datadog's authentication headers and never returned by HookStorm.
- `HOOKSTORM_DATADOG_INDEX`: optional single index name. When omitted, Datadog applies its normal index selection.

Call `hookstorm_search_datadog_receiver_evidence(event_id, start, end, provider, provider_delivery_id, request_id, limit, cursor)`. The server builds the Logs Search API v2 query itself using only exact `@hookstorm.*` identity attributes and a timezone-aware time interval of at most 24 hours. The tool does not accept a Datadog query string, index list, site URL, or credentials from the caller. The page limit is 100 by default and 500 maximum (HookStorm deliberately uses a lower ceiling than Datadog's API). Use the returned `pagination.next_cursor` to inspect the next page; a continuation page is always marked incomplete because it does not contain the preceding evidence needed to prove that all matching attempts agree. To obtain a confirmable root cause, narrow the event/time filters until the complete set fits into one response.

Datadog log records are normalized only from explicit `hookstorm.event_id`, provider, delivery, request, outcome, and error-code attributes. The adapter also maps Datadog status/severity and retains safe service/trace/span metadata. It never returns log messages, stack traces, payloads, arbitrary attributes, or tags. Because the Datadog API query is already filtered to one exact event, any returned record that lacks that identity or disagrees with the supplied filters is treated as an incomplete source; malformed identity-bearing records, warnings, query timeouts, result-limit hits, and continuation pages also suppress root-cause confirmation.

The adapter calls the read-only Logs Search API v2 endpoint `POST /api/v2/logs/events/search`. Although the HTTP method is POST, this endpoint searches logs and does not mutate Datadog data. Requests have a 10-second timeout, disable environment proxy inheritance and redirects, and cap responses at 2 MiB. HTTP 401/403/429 and other provider failures are surfaced as bounded error messages without credentials or response bodies.

### Loki receiver logs

The shared `EvidenceSource` contract normalizes local JSONL/NDJSON and remote Loki results into the same versioned receiver-evidence records. Both sources use the same allowlisted error codes and confirmation rules; a source adapter never invents a diagnosis.

Configure Loki on the MCP server, not in tool arguments:

- `HOOKSTORM_LOKI_URL`: the base URL of your Loki query frontend or gateway. Remote endpoints must use HTTPS. Plain HTTP is accepted only for loopback development instances. Do not include credentials, query parameters, or fragments in the URL.
- `HOOKSTORM_LOKI_SELECTOR`: a fixed stream selector such as `{app="hookstorm-receiver"}`. Only simple equality matchers are accepted; arbitrary LogQL pipelines and user-supplied selectors are rejected.
- Authentication: either `HOOKSTORM_LOKI_USERNAME` plus `HOOKSTORM_LOKI_API_TOKEN` (Basic authentication), or `HOOKSTORM_LOKI_BEARER_TOKEN`. Do not configure both methods.
- `HOOKSTORM_LOKI_TENANT`: optional single tenant ID. It is sent using `X-Scope-OrgID`; never pass a multi-tenant list through MCP.

Call `hookstorm_search_loki_receiver_evidence(event_id, start, end, provider, provider_delivery_id, request_id, limit)`. `start` and `end` must be timezone-aware ISO-8601 timestamps; the query interval is half-open (`start` inclusive, `end` exclusive) and cannot exceed 24 hours. The default result limit is 100 and the maximum is 500. The MCP tool constructs the LogQL query itself from the fixed selector and exact event identifiers; it does not accept arbitrary LogQL or a caller-supplied Loki URL.

The adapter calls `GET /loki/api/v1/query_range`, uses no redirects, disables environment proxy inheritance, applies a 10-second request timeout, and caps the response at 2 MiB. It verifies each returned JSONL line against the requested event and optional provider/delivery/request identifiers. Malformed records, query warnings, and a result count that reaches the requested limit mark the source incomplete and suppress root-cause confirmation. Narrow the time window or raise `limit` when the limit is reached.

The query reads only. It does not push logs, delete streams, or modify Loki. Loki's HTTP API does not provide built-in authentication itself; use a properly configured authenticating gateway, TLS, tenant isolation, and a read-only credential. HookStorm never returns credentials, raw log messages, stack traces, or arbitrary labels.

### What a confirmed cause means

A provider record can confirm an observed delivery time, endpoint, attempt number, and HTTP status. It cannot by itself prove a database failure, signature bug, queue problem, or business-logic exception inside the receiver. The correlation result therefore keeps `root_cause.confirmed=false` for the provider receiver unless receiver-side evidence is available. An explicit deterministic client-side fault marker (for example, a configured connection error or acknowledgement loss) is exposed separately as `local_fault_injection.confirmed`, with scope `local_hookstorm_reproduction`; it proves only what HookStorm injected into its own test request, not why the provider's real delivery failed. Otherwise the tool returns observed facts, a bounded diagnosis, and the remaining evidence needed.

### Replay and idempotency boundary

Provider adapters are intentionally read-only. They do not invoke GitHub redelivery, Stripe retries, or Shopify redelivery. A confirmed provider-to-local correlation may mark a failed event as eligible for the existing local loopback replay tool, but `idempotency_status` remains `not_proven_by_correlation`. Correlation is not an idempotency check.

Before any replay, inspect a read-only business-state endpoint or the receiver's persisted idempotency record. Existing replay remains disabled unless `HOOKSTORM_MCP_ENABLE_REPLAY=1`, requires `confirm=true`, uses the same event ID and source-run correlation ID, and is restricted to loopback targets. It is a local reproduction flow, not a production provider-redelivery action. Never replay a payment/order event against production merely because the provider log shows a 4xx/5xx response.

Official provider references:

- [OpenTelemetry OTLP/HTTP JSON Protobuf encoding](https://opentelemetry.io/docs/specs/otlp/#json-protobuf-encoding)
- [OpenTelemetry Logs Data Model](https://opentelemetry.io/docs/specs/otel/logs/data-model/)
- [OpenTelemetry OTLP JSON example](https://github.com/open-telemetry/opentelemetry-proto/blob/main/examples/logs.json)
- [Datadog Logs Search API v2 (POST)](https://docs.datadoghq.com/api/latest/logs/search-logs-post/)
- [Datadog programmatic access to log data and pagination](https://docs.datadoghq.com/logs/guide/access-your-log-data-programmatically/)
- [Loki HTTP API — range queries](https://grafana.com/docs/loki/latest/reference/loki-http-api/)
- [Loki authentication](https://grafana.com/docs/loki/latest/operations/authentication/)
- [Loki multi-tenancy](https://grafana.com/docs/loki/latest/operations/multi-tenancy/)
- [GitHub repository webhook delivery REST API](https://docs.github.com/en/rest/repos/webhooks)
- [Stripe retrieve an Event](https://docs.stripe.com/api/events/retrieve)
- [Stripe list Events](https://docs.stripe.com/api/events/list)
- [Shopify CLI app logs, added in Shopify CLI 5.1](https://shopify.dev/changelog/posts/query-your-app-s-logs-in-shopify-app-logs)
- [Shopify app logs command reference](https://shopify.dev/docs/api/shopify-cli/app/app-logs)

## Replay safety

The replay tool sends real HTTP requests and is disabled by default. To enable it, set HOOKSTORM_MCP_ENABLE_REPLAY=1 in the MCP server process environment. This is a server-side opt-in, separate from the per-call confirm=true argument.

Every replay call must provide:

- The ID of a stored run that contains a failed delivery for the requested event ID.
- The original YAML scenario, located inside the configured scenario root.
- An explicit target URL.
- confirm=true after checking the preview and destination.

The replay tool only permits loopback targets (localhost, 127.0.0.1, or ::1). Query strings, embedded URL credentials, and fragments are rejected. The target must match the target recorded in the failed run unless allow_target_change=true is explicitly supplied.

The current scenario must match the fingerprint recorded in the failed run. If it does not, the replay is rejected unless allow_scenario_change=true is explicitly supplied. Use that override only after reviewing the changed payload and delivery settings.

A replay selects the requested event and sends its configured retries and duplicates. It resets its scheduled start offset to zero. The original whole-scenario business-state verification probe is not repeated because its expectations may describe more events than the selected one. The replay result is saved to HookStorm history when possible. A replay receives a new `run_id` for its own history record but preserves the source run's `X-HookStorm-Run` correlation value on the HTTP request; the sanitized history stores this separately as `correlation_run_id`. This lets test receivers that scope idempotency by `(X-HookStorm-Run, event_id)` recognize the replay as the same original delivery without overwriting the original HookStorm run record.

The tool is intentionally loopback-only in this first version. Do not use it to test production systems. For staging or remote-target replay, a later iteration must add a stronger target allowlist and DNS-rebinding protection rather than simply exposing --allow-remote to the model.


## AI-assisted diagnosis

Use `hookstorm_analyze_run` when an agent needs more context than the sanitized history contains. Pass the stored run ID and, when available, the original scenario path. The tool joins each failed event to the current YAML by stable event ID and reports:

- The recorded HTTP status, attempt timing, transport error, and assertion outcome.
- Effective retry, timeout, duplicate, concurrency, and signature-provider settings.
- Payload byte size, custom header names, generated signature-header name, and expected JSON key names.
- Failure-specific checks, including authentication/signature rejection, receiver validation, route errors, throttling, server errors, timeouts, transport failures, redirects, oversized payloads, unsupported media types, and possible idempotency conflicts.

The tool never returns payload values, header values, credentials, or response bodies. When the scenario fingerprint differs from the stored run, current-file settings are explicitly marked as context rather than a record of what was sent. A transport timeout or lost acknowledgement is treated as potentially ambiguous: inspect receiver state before replaying because the business operation may already have committed.

The analysis is deterministic and evidence-bounded. It provides structured evidence and next checks for the connected AI agent; it does not claim to have seen receiver logs or to know the exact business outcome.

### Guarded replay with idempotency assertions

For an event with a possible business side effect, prefer `hookstorm_replay_with_idempotency_guard` over the basic local replay tools. The source scenario must include a read-only `verify.url` endpoint, and the tool requires two distinct JSON subset assertions:

- `expected_unprocessed_json`: the state that must be observed before the request is sent (for example, `{"processed_events": 0}`).
- `expected_processed_json`: the state that must be observed after the request (for example, `{"processed_events": 1}`).

The tool sends a bounded GET to the scenario's verify URL before replay. It includes `X-HookStorm-Run`, `X-Event-ID`, and `X-Event-Type`, uses the scenario's environment-backed verification authentication, pins the resolved loopback address, rejects redirects, and applies the existing 2 MiB response limit. If the precondition does not match, the tool blocks the POST even when `confirm=true`.

The first call should use `confirm=false` to review the read-only preflight result. A second call with `confirm=true` sends exactly the selected event to the same loopback target while preserving the source event ID and correlation run ID. It then runs the same read-only state probe against `expected_processed_json`. The result reports `idempotency_verified=true` only when the postcondition matches.

These assertions are supplied by the operator and must reflect a receiver endpoint that checks the actual idempotency key/effect for this event. Prefer a postcondition that proves one business effect, not merely an HTTP acknowledgement. The preflight and POST are not an atomic transaction: the receiver must still enforce atomic deduplication by event ID to protect against concurrent requests between the GET and POST. A timeout or failed postcondition is inconclusive; inspect the business state before another attempt.

Example scenario probe:

~~~yaml
verify:
  url: http://127.0.0.1:8000/__hookstorm/state
  expect_status: [200]
  expect_json:
    processed_events: 1
~~~

Example guarded tool arguments:

~~~json
{
  "run_id": "the-failed-run-id",
  "scenario_path": "scenarios/webhook.yaml",
  "event_id": "evt_order_1001",
  "target": "http://127.0.0.1:8000/webhook",
  "expected_unprocessed_json": {"processed_events": 0},
  "expected_processed_json": {"processed_events": 1},
  "confirm": false
}
~~~

Change `confirm` to `true` only after reviewing the target and assertions. This tool is local-loopback-only and does not ask GitHub, Stripe, or Shopify to redeliver the provider event. The other replay tools remain available for isolated fixtures, but they do not perform this explicit pre/post-state guard.

## Batch replay

`hookstorm_replay_failed_deliveries` accepts one stored run, one YAML scenario, a list of up to 50 event IDs, and an explicit target. Every selected event must have at least one failed delivery in that run and must exist exactly once in the scenario. The tool validates all selected events before sending any request; one invalid ID blocks the entire batch.

The replay uses each selected event's configured retry and duplicate behavior and preserves scenario order. It disables the original whole-scenario verification probe because the original expectation may describe events outside the selected batch. Replay remains disabled by default, requires the server-side opt-in and `confirm=true`, and permits loopback targets only. It does not replay only the failed duplicate index: it replays the selected event using its full configured duplicate policy, so review the preview before confirming.

## Example MCP client configuration

For an MCP client that supports local stdio servers, register the command with the absolute path to the installed executable when needed:

~~~json
{
  "mcpServers": {
    "hookstorm": {
      "command": "hookstorm-mcp",
      "args": [],
      "env": {
        "HOOKSTORM_MCP_SCENARIO_ROOT": "/absolute/path/to/application",
        "HOOKSTORM_HISTORY_DB": "/absolute/path/to/.hookstorm/history.sqlite3",
        "HOOKSTORM_GITHUB_TOKEN": "read-only-github-token",
        "HOOKSTORM_STRIPE_API_KEY": "restricted-stripe-test-key"
      }
    }
  }
}
~~~

To enable replay, add HOOKSTORM_MCP_ENABLE_REPLAY=1 to env. Keep it unset for read-only diagnosis.

## Test

Install the development and MCP extras, then run the focused server tests:

~~~bash
python -m pip install -e ".[dev,mcp]"
pytest tests/test_providers.py tests/test_mcp_server.py -q
~~~

The dedicated MCP CI job runs Ruff and both provider-adapter and MCP tool tests on Python 3.12. Provider integration tests use mocked HTTP/CLI transports; they do not contact GitHub, Stripe, or Shopify.
