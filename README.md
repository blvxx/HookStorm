# HookStorm

[English](README.md) | [Русский](README.ru.md)

**Test webhook reliability before production does.**

HookStorm is a local-first CLI for testing webhook receivers under controlled failure conditions. It sends real HTTP requests to an endpoint you choose, exercises retries and delivery edge cases, and checks the receiver's responses and (optionally) its resulting business state. Read the [HookStorm engineering case study](https://blvxx.github.io/portfolio/case-studies.html#hookstorm) for architecture, implementation links, CI evidence and explicit boundaries.

<!-- PROFILE_CARD_START -->
<!-- Approved original 400x400 visual card. Add at assets/profile-card.webp without cropping or resizing. -->
<!-- PROFILE_CARD_END -->

[![CI](https://github.com/blvxx/HookStorm/actions/workflows/ci.yml/badge.svg)](https://github.com/blvxx/HookStorm/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

> **Alpha · source version 0.1.0a5.** The latest published GitHub pre-release is [v0.1.0a4](https://github.com/blvxx/HookStorm/releases/tag/v0.1.0a4). PyPI installation is not enabled yet.

## Quick start

**Requirements:** Python 3.11 or newer. PyPI installation is not enabled, so install from the source checkout.

**Windows PowerShell:**

~~~powershell
git clone https://github.com/blvxx/HookStorm.git
cd HookStorm
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\hookstorm.exe quickstart
~~~

**macOS / Linux:**

~~~bash
git clone https://github.com/blvxx/HookStorm.git
cd HookStorm
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
hookstorm quickstart
~~~

The quickstart runs a retry/duplicate self-test against a temporary receiver on 127.0.0.1, writes hookstorm-quickstart-report.html, and creates scenarios/webhook.yaml. It uses synthetic data, needs no signing secret, and does not contact an external endpoint. Open the HTML report, then review the YAML before adapting it to your receiver.

For the short hookstorm command in later examples, activate the virtual environment with .\.venv\Scripts\Activate.ps1 on Windows or source .venv/bin/activate on macOS/Linux. If PowerShell blocks activation, keep using .\.venv\Scripts\hookstorm.exe.

## What HookStorm does

HookStorm is a local-first CLI and browser console for testing webhook receivers under controlled failure conditions. It sends HTTP requests only to a target you choose, exercises retries and delivery edge cases, and checks the receiver's responses and, optionally, its resulting business state. It is a **test tool**, not a webhook relay, inbox, queue, or production delivery service.

A happy-path test can miss duplicate or out-of-order events, invalid signature handling, slow responses, and the case where a receiver commits a change but its HTTP acknowledgement is lost. HookStorm reproduces these cases with repeatable YAML scenarios.

| Area | Capabilities |
|---|---|
| Delivery behavior | Retries, exponential backoff, duplicate events, reverse ordering, bounded concurrency (up to 50 events), scheduled event offsets |
| Failure simulation | Per-attempt connection errors before send; simulated acknowledgement loss after the receiver has processed a request |
| Signature formats | Generic HMAC, Stripe, GitHub, Shopify, Slack v0, Telegram shared-secret header, and Standard Webhooks v1 |
| Assertions | Expected HTTP status, nested JSON subset matching, separate expectations for duplicate deliveries |
| Business state | Optional read-only GET probe after all deliveries, with optional environment-backed Bearer or API-key authentication |
| Reports and history | Self-contained HTML, JSON, and JUnit XML; local SQLite history and sanitized regression comparisons |
| Investigation | Saved local reports, snapshot comparison, recurring finding summaries, and sanitized JSON/Markdown exports |

Each retry and duplicate delivery reuses the event ID and request body. Timestamped signatures are regenerated for each attempt. JSON and JUnit reports preserve scenario order even when the network execution order is reversed or concurrent.

## Try a local receiver

For a real HTTP exchange without leaving your computer, open a second terminal in the repository and run:

~~~bash
python examples/receiver.py
~~~

Then validate and run the retry example from the first terminal:

~~~bash
hookstorm validate examples/payment-retry.yaml
hookstorm run examples/payment-retry.yaml --target http://127.0.0.1:8000/webhook/flaky
~~~

The example receiver returns HTTP 503 once and accepts the retry. The report is saved as hookstorm-report.html. For the idempotency edge case, see the [commit-then-drop demo](docs/demo-walkthrough.md): the receiver processes the event, drops its first acknowledgement, and checks that a retry does not apply the business effect twice.

## Next steps

- [First-run guide](docs/onboarding.md) — quickstart, local receiver, and optional browser console.
- [Scenario catalog](docs/scenario-catalog.md) — ready-made retries, duplicates, ordering, timeouts, fault injection, and signatures.
- [Local browser console](docs/local-web-ui.md) — guided scenario creation and local run history; targets stay on loopback.
- [End-to-end demo](docs/demo-walkthrough.md) — local idempotency demo plus the optional MCP investigation flow.
- [GitHub Action](docs/github-action.md), [pytest integration](docs/pytest-integration.md), and [GitHub Pages demo](docs/demo-pages.md).
- [Product roadmap](docs/ROADMAP.md) — Phase 2, Guided local workflow, is active.
- [Project audit](docs/PROJECT_AUDIT.md) and [development plan](docs/DEVELOPMENT_PLAN.md) — current evidence, gaps and next engineering checks.

For the optional investigation panel, install the MCP extra with python -m pip install 'hookstorm[mcp]'; see [MCP source configuration](docs/mcp-server.md). A Windows desktop prototype and unsigned per-user installer are built in CI for review and demos. Clean-machine install, upgrade, and uninstall checks are still open, so this is not a public desktop release; see the [desktop app roadmap](docs/desktop-app-roadmap.md).

## Test lifecycle

![HookStorm webhook test lifecycle](./docs/webhook-test-lifecycle.svg)

The lifecycle is executed against controlled test receivers and deterministic fault scenarios.

For development and tests, install the optional tools with python -m pip install -e ".[dev]", then run ruff check . and pytest. To use HookStorm directly from pytest, install python -m pip install "hookstorm[pytest]" and use the automatically discovered hookstorm fixture; see the [pytest integration guide](docs/pytest-integration.md).
## A scenario is just YAML

This small example sends an order event, retries selected HTTP statuses, and checks the response:

```yaml
version: 1
name: Order webhook
retry:
  max_attempts: 3
  backoff_ms: 200
  retry_on: [408, 429, 500, 502, 503, 504]
events:
  - id: order.created
    event_id: evt_order_1001
    payload:
      order_id: order_1001
      total: 12500
    expect_status: [200]
    expect_json:
      accepted: true
```

Validate it without sending traffic, then run it:

```bash
hookstorm validate scenarios/order.yaml
hookstorm run scenarios/order.yaml --target http://127.0.0.1:8000/webhook
```

Scenario files support one to 500 events and are limited to 16 MiB and 16 YAML aliases. Each payload is limited to 1 MiB, with a 16 MiB aggregate payload limit across the scenario. Fault-injection attempts cannot exceed `retry.max_attempts`. Unknown fields and duplicate YAML keys are rejected so configuration mistakes fail early.

See [Scenario format](docs/scenario-format.md) for every supported field and limit.

## Important capabilities

### Retries, duplicates, and order

- `retry.max_attempts` is the total number of attempts, including the first request (1–10).
- `retry.retry_on` controls which HTTP status codes trigger another attempt. Timeouts and transport errors are retried independently while attempts remain.
- `delivery.duplicate_count` adds repeat deliveries with the same event ID and body (0–100).
- `delivery.order: reverse` reverses event execution order.
- `delivery.concurrency` runs independent events concurrently (1–50); retries and duplicates for one event remain sequential.
- `events[].schedule_after_ms` schedules an event relative to the start of the run.

### Deterministic failure injection

`delivery.fault_injection` can select attempts for two client-side simulations:

- `connect_error_attempts`: fail before the request reaches the receiver;
- `response_loss_attempts`: let the receiver process the request, then discard its response before HookStorm observes the acknowledgement.

These are controlled test simulations, not a network proxy. To test a real receiver-side TCP close after a database commit, run `examples/commit-then-drop.yaml` against the demo receiver's `/webhook/commit-then-drop` endpoint.

See [Ambiguous webhook acknowledgements](docs/ambiguous-acknowledgements.md).

### Signature testing

Supported providers:

| Provider | Signature header |
|---|---|
| Generic | `X-HookStorm-Signature` |
| Stripe | `Stripe-Signature` |
| GitHub | `X-Hub-Signature-256` |
| Shopify | `X-Shopify-Hmac-Sha256` |
| Standard Webhooks v1 | `webhook-id`, `webhook-timestamp`, `webhook-signature` |

For `signature: valid` or `signature: invalid`, set `HOOKSTORM_SECRET` in the shell. Standard Webhooks secrets must use the `whsec_` prefix. Do not put signing secrets in YAML or commit them to source control.

The Standard Webhooks implementation supports v1 HMAC signing; asymmetric signing and key rotation are not currently implemented.

### Verify business state after delivery

An HTTP 200 response does not prove that an order or payment was written only once. Add an optional `verify` section to call a read-only GET endpoint after all deliveries:

```yaml
verify:
  url: http://127.0.0.1:8000/__hookstorm/state
  expect_status: [200]
  expect_json:
    processed_events: 1
```

HookStorm sends an `X-HookStorm-Run` header so the receiver can return state for the current run. Verification can use environment-backed Bearer or API-key authentication. The probe is read-only from HookStorm's perspective; your endpoint is responsible for exposing state without mutating it. This is an assertion about the state your endpoint exposes, not a universal exactly-once guarantee.

## Useful commands

| Command | Purpose |
|---|---|
| `hookstorm demo` | Run a local retry and duplicate demo; no external endpoint required |
| `hookstorm init --template stripe` | Generate a provider-oriented starter scenario and GitHub Actions workflow |
| `hookstorm init --ci-provider gitlab` | Generate a GitLab CI pipeline instead of GitHub Actions |
| `hookstorm update-workflow` | Refresh the HookStorm commit pin in a generated workflow after upgrading |
| `hookstorm watch FILE.yaml` | Rerun a scenario whenever its YAML file changes |
| `hookstorm init` | Generate a starter scenario and a GitHub Actions workflow |
| `hookstorm init --no-workflow` | Generate only a scenario |
| `hookstorm validate FILE.yaml` | Validate YAML without sending requests |
| `hookstorm doctor FILE.yaml` | Check configuration and required environment variables |
| `hookstorm doctor FILE.yaml --connect` | Also check DNS/TCP and TLS connectivity; sends no HTTP request |
| `hookstorm run FILE.yaml` | Execute using `HOOKSTORM_TARGET_URL` (or override with `--target URL`) |
| `hookstorm export-pytest FILE.yaml` | Generate a pytest integration test |
| `hookstorm history list` | List recent local runs |
| `hookstorm history show RUN_ID` | Inspect one stored run |
| `hookstorm history compare BASELINE_RUN_ID` | Compare the latest run with a baseline |
| `hookstorm history export latest --output baseline.json` | Export a portable sanitized baseline |

Run exit codes: `0` means assertions passed, `1` means the run completed but an assertion failed, and `2` means a configuration or execution error occurred.

Set `HOOKSTORM_TARGET_URL` once for local development and omit `--target` on subsequent
`run` or `watch` commands. An explicit `--target` takes precedence. HookStorm does not
automatically read `.env` files; load environment variables through your shell or secret manager.

`hookstorm watch scenarios/webhook.yaml` runs immediately, then watches the scenario file
using a configurable polling interval (`--interval`, 0.2–60 seconds). Invalid edits are
reported without terminating watch mode; the next file change triggers another validation
and run. Press Ctrl+C to stop. Interactive terminals also show live per-delivery progress; redirected and CI output stays concise.

`hookstorm init --template` supports `generic`, `stripe`, `github`, `shopify`, and
`standard-webhooks`. These templates provide representative sample payloads and signature
providers; they are starting points, not complete provider schemas. The GitHub template
uses a GUID-shaped delivery ID. Shopify distinguishes the per-delivery webhook ID from the
merchant-action event ID and includes representative shop domain, API version, and timestamp
headers. Adapt payloads and assertions to your receiver.

After intentionally upgrading HookStorm, run `hookstorm update-workflow` in the application
repository. It updates only the pinned HookStorm commit in the generated workflow; it does
not overwrite other workflow customizations. For GitLab CI, pass `--path .gitlab-ci.yml`.
The installed HookStorm version determines the new pin.

To generate GitLab CI rather than GitHub Actions, run `hookstorm init --ci-provider gitlab`.
The generated `.gitlab-ci.yml` intentionally runs only on the default branch. Configure
`HOOKSTORM_TARGET_URL` and (for signed scenarios) `HOOKSTORM_SECRET` as GitLab CI/CD variables;
use masked and protected settings for secrets and protect the default branch. The pipeline
runs preflight, executes the scenario, compares and advances a cached baseline only after a
successful run, and publishes a JUnit report. It does not run against feature branches or
merge requests by default.

## MCP server (optional)

Install the optional MCP integration with `python -m pip install -e ".[mcp]"`, then run `hookstorm-mcp`. It exposes local tools to search recent delivery history, inspect runs and scenarios without revealing payload values, analyze failures with scenario context, inspect structured receiver evidence from JSONL/NDJSON or OpenTelemetry OTLP JSON exports, and (when explicitly enabled) replay one or several selected failed events.

The server uses the local stdio transport and does not open a listening network port. In addition to local history, it can read GitHub repository webhook deliveries, search and retrieve canonical Stripe Events, and query Shopify webhook logs through Shopify CLI 5.1+. Receiver evidence uses one shared source contract for local JSONL/NDJSON files, trusted OpenTelemetry OTLP JSON exports, and configured Grafana Loki and Datadog Logs Search APIs. OTLP exports preserve trace/span IDs and severity context while requiring explicit webhook identity/outcome/error-code attributes; free-form log bodies are never used to infer a cause. Loki and Datadog searches use exact event identity, bounded 24-hour windows, and operator-configured endpoints/credentials; they never accept arbitrary LogQL, Datadog queries, or model-supplied hosts. Provider and receiver records are sanitized and correlated with local runs only when their provider-specific stable identifiers, event identity, available destination data, and saved scenario fingerprint agree. Root-cause confirmation requires complete receiver-side evidence with a consistent allowlisted error code; provider HTTP statuses alone do not establish internal causes. Stripe's Events API search is account-wide and is not a per-endpoint delivery-attempt log. Replay is disabled by default, requires `HOOKSTORM_MCP_ENABLE_REPLAY=1` and per-call `confirm=true`, and is restricted to loopback targets. The guarded replay tool checks a read-only idempotency precondition before sending and a business-state postcondition afterwards; provider adapters themselves are read-only and never trigger provider redelivery. The unified `hookstorm_investigate_delivery` tool combines selected receiver logs, local runs, correlated replays, and saved pre/post idempotency checks into one exact-event timeline. Its `sources=["auto"]` and `provider_source="auto"` modes select only fully configured sources with sufficient identifiers, report skipped or ambiguous integrations, and fail closed when no receiver evidence is available. It can also add one explicitly selected GitHub or Shopify delivery record, or a Stripe Event-creation marker; provider observations remain separate from receiver-side root-cause evidence. The report also includes a deterministic evidence-consistency assessment and a root-cause explanation that only confirms causes recorded in complete, consistent structured receiver evidence. A guarded replay recommendation is also returned only when a failed local event, verified scenario link, loopback target, idempotency guard, and complete local history all qualify; it is advisory and never executes replay. Confirmed replay calls use an atomic, durable per-event reservation and persist the replay result before post-replay verification, so ambiguous outcomes and history failures block automatic retries.

See [HookStorm MCP server](docs/mcp-server.md) for setup, tool details, and safety controls. The investigation response also includes a versioned `investigation_report` summary; see the [promotion and launch plan](docs/launch-plan.md) for a practical, no-paid-ads community rollout.

## Reports and history

Choose a report format with `--format html|json|junit`. HTML is the default. JUnit produces a testcase for each delivery, including duplicates, so it can be consumed by CI systems.

Run history is stored locally in SQLite by default:

- Linux / macOS: `~/.hookstorm/history.sqlite3`
- Windows: `%USERPROFILE%\\.hookstorm\\history.sqlite3`

History and exported baselines omit payloads, request headers, response bodies, and secret values. They retain operational identifiers such as event IDs and the target URL without its query string; review these files before sharing them. On POSIX systems, the default history directory and files are restricted to the current user.

Portable JSON baselines let separate CI jobs compare runs without sharing a SQLite database. See [CI integration](docs/ci-integration.md).

## Safety by default

- **Loopback only by default.** `hookstorm run` blocks remote targets unless explicitly opted in.
- Remote HTTPS requires `--allow-remote`.
- Non-loopback HTTP requires both `--allow-remote --allow-insecure-http`. Prefer HTTPS.
- Redirects are not followed, embedded URL credentials are rejected, and HTTPX environment proxy settings are not trusted.
- Response bodies are streamed with a 2 MiB limit. HookStorm requests identity encoding and rejects unexpected compression before decompression.
- Reports do not include payloads, request headers, response bodies, or secrets, but they do contain target information and event identifiers.
- Use isolated development or staging data. Do not run chaos scenarios against production payment or critical infrastructure endpoints.

See [Security policy](SECURITY.md) and [Architecture](docs/architecture.md).

## Integrate with GitHub Actions

Run `hookstorm init` inside your application repository to generate:

- `scenarios/webhook.yaml` — the scenario to adapt to your receiver;
- `.github/workflows/webhook-regression.yml` — a copy-ready staging workflow.

Configure the GitHub `staging` Environment with `HOOKSTORM_TARGET_URL` as a variable and `HOOKSTORM_SECRET` as a secret when signatures are used. The generated workflow skips fork-originated pull requests, runs a preflight check before sending events, and refreshes its baseline only on successful trusted runs on `main`.

See [CI integration for application repositories](docs/ci-integration.md) for setup details, baseline behavior, and environment protection.

## Limits and known boundaries

- Maximum 500 events per scenario; payload limit 1 MiB per event.
- Maximum 50 concurrent independent events; up to 100 additional duplicates per event.
- Per-request timeout: up to 5 minutes. Whole-run budget: 60 minutes by default, configurable up to 24 hours.
- Response body limit: 2 MiB; compressed responses are rejected. JSON scenario values, response bodies decoded for assertions, and imported history documents are limited to 128 object/array nesting levels.
- Client-side response-loss injection is not a real network drop. Use the receiver-side commit-then-drop fixture when you need to test a real TCP close.
- Standard Webhooks support is v1 HMAC only.

## Documentation

- [Scenario format](docs/scenario-format.md)
- [Architecture](docs/architecture.md)
- [Ambiguous acknowledgements and idempotency](docs/ambiguous-acknowledgements.md)
- [Commit-then-drop technical walkthrough](docs/articles/webhook-acknowledgement-loss.md)
- [GitHub Actions integration](docs/ci-integration.md)
- [Changelog](CHANGELOG.md)
- [Security policy](SECURITY.md)
- [Contributing](CONTRIBUTING.md)
- [Release checklist](docs/release-checklist.md)
- [Launch and promotion plan](docs/launch-plan.md)
- [User validation experiment](docs/user-validation.md)

## Development

```bash
python -m pip install -e ".[dev]"
ruff check .
pytest
python -m build --sdist --wheel --outdir dist
python scripts/smoke_wheel.py --all
```

For real-browser UI interaction tests, install the isolated optional extra and Chromium:

```bash
python -m pip install -e ".[browser-test]"
python -m playwright install chromium
pytest browser_tests -q
```

The Chromium suite starts HookStorm's local UI on an ephemeral loopback port and uses only temporary scenario/history data. It covers keyboard navigation, command-palette recovery, scenario preview/save and narrow viewport overflow. It does not replace manual screen-reader, real-touch-device or cross-OS report-download acceptance.

CI tests Python 3.11–3.14 on Ubuntu, plus Python 3.12 on Windows and macOS. Each matrix job runs lint and tests, builds a wheel and source distribution, and smoke-tests both installed artifacts. A separate Chromium workflow runs the browser interaction suite on pushes to `main`.

## License

MIT. See [LICENSE](LICENSE).

## Development checks

Install the development dependencies and run the complete local quality gate:

```bash
python -m pip install -e ".[dev]"
python dev_check.py
```

The check command mirrors the repository CI sequence: Ruff, pytest, wheel/source build, Twine metadata validation, and smoke tests against both built distributions. It stops on the first failure and removes only stale HookStorm build artifacts before rebuilding.
