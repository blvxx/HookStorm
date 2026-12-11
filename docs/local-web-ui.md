# Local Web UI

HookStorm includes an optional local browser console for engineers who prefer a visual view of scenarios and run history. It is a thin interface over the existing HookStorm core, not a second execution engine or a hosted service.

The console's static HTML is shipped as the package resource `hookstorm/web/index.html`; wheel and source-distribution smoke tests verify that it is present after installation. The Python `ui.py` module owns the local HTTP server and API routes, while the HTML presentation remains a separate resource. The visual design stays lightweight and airy, with minimal controls.
## Start the console

Create a starter scenario if your project does not already have one:

~~~bash
hookstorm init --no-workflow
~~~

Start the UI from the project directory:

~~~bash
hookstorm ui
~~~

The server prints a URL similar to **http://127.0.0.1:8765/**. Open that address in your browser. The UI reads top-level YAML files from the **scenarios** directory.

To use the repository's examples instead:

~~~bash
hookstorm ui --scenarios-dir examples
~~~

To select a different local port or open the browser automatically:

~~~bash
hookstorm ui --scenarios-dir examples --port 9000 --open-browser
~~~

Stop the server with Ctrl+C.

## Built-in safe demo and help

The start page's **Run safe demo** control does not use the receiver URL from the form. It runs a fixed synthetic scenario against a short-lived receiver bound to `127.0.0.1` on an ephemeral port. The demo receiver deliberately returns HTTP 503 on the first attempt for each delivery, then accepts the retry. It is stopped in a `finally` cleanup path after the scenario finishes. The saved result appears in the ordinary local run history and uses the same HTML, JSON, and JUnit report downloads as other runs.

The demo API accepts an empty JSON object only. It does not accept a caller-supplied target, payload, provider, or secret. The existing loopback Host/Origin checks and request marker remain required. This is a product walkthrough, not evidence that a user's receiver or business logic is correct.

The **Help** page includes a five-step beginner guide and FAQ. The guide separates the no-setup demo from testing a user's own receiver, explains the meaning of retries and duplicates, and calls out that MCP is optional for ordinary scenario execution.

## What the first version includes

- A list of valid YAML scenarios from one configured directory.
- A local receiver target field and a button to run the selected scenario.
- Recent sanitized run history from the same SQLite database used by the CLI.
- Delivery-level outcomes, HTTP status codes, attempt counts, and business-state verification status.

The run detail panel provides direct downloads for sanitized HTML, JSON, and JUnit XML reports. Use the CLI to compare baselines or access advanced options that are not exposed in the UI.

## Edit and save a scenario copy

The **Edit an existing scenario** workspace loads a YAML file from the configured scenario directory. You can edit the source, validate and preview its normalized form, then choose a filename for a separate copy. Filenames may contain ASCII letters, numbers, dots, dashes, and underscores and must end in `.yaml` or `.yml`. The UI rejects path components and refuses to overwrite an existing file; choose another name if the destination already exists. The original scenario remains unchanged.

Validation uses HookStorm's canonical scenario validator. Unknown fields, duplicate YAML keys, unsupported options, and non-loopback verification URLs are rejected rather than silently removed. Imported YAML is limited to 256 KiB. Preview does not write a file; saving is a separate, explicit action.

## Unified delivery investigation

The investigation panel reuses HookStorm's existing MCP `hookstorm_investigate_delivery` tool. The ordinary scenario runner and run-history panel work without MCP; the unified investigation panel requires the optional MCP extra:

~~~bash
python -m pip install 'hookstorm[mcp]'
~~~

Start the UI with the directory that contains your YAML scenarios and the trusted evidence-file root:

~~~bash
hookstorm ui --scenarios-dir examples --evidence-dir .
~~~

From a run's delivery card, choose **Investigate this event**. The panel pre-fills the event ID and local run. Select the YAML file that was used for that run; MCP verifies the saved scenario fingerprint before marking the local event link as confirmed. Choose an evidence time window of no more than 24 hours.

The receiver source selector supports:

- **Auto-select configured sources** — reads JSONL/NDJSON or OTLP files only when their paths are supplied, and queries Loki/Datadog only when the corresponding environment configuration is complete. Auto-select must be used by itself.
- **Multiple explicit sources** — select JSONL, OTLP, Loki, and/or Datadog together to compare their evidence on one timeline.
- **JSONL / NDJSON** and **OTLP JSON export** — enter a path relative to `--evidence-dir`.
- **Loki** and **Datadog** — configure their URLs, selectors, site, and read credentials in the HookStorm process environment. See the [MCP server configuration](mcp-server.md).

Provider lookup is separately selectable. Automatic selection queries a provider only when exactly one configured provider has sufficient identifiers. GitHub needs owner/repository/hook/delivery IDs and `HOOKSTORM_GITHUB_TOKEN`; Stripe needs a Stripe Event ID and `HOOKSTORM_STRIPE_API_KEY`; Shopify needs a store and an authenticated Shopify CLI 5.1+ session. More detail is in the [provider integration guide](mcp-server.md).
For Shopify, choose a relative `since` window (up to 24 hours), optionally an `until` offset for an earlier window within 24 hours, and whether to retrieve failures, successes, or all statuses.

The result shows one timeline plus separate receiver, provider, and local-history summaries; evidence consistency, findings, proof boundaries, and advisory replay status are also shown. Only complete, consistent structured receiver evidence can confirm a receiver-side root cause. GitHub/Shopify provider records are delivery observations; Stripe Events are Event-created markers, not endpoint delivery attempts.

The browser endpoint returns bounded summaries and timeline fields, not raw request payloads, response bodies, headers, or credentials. The panel is read-only: it does not replay events or ask providers to redeliver. Guarded replay, when needed, remains a separate MCP operation with its own checks and explicit confirmation.

Use **Download JSON** to save the bounded, sanitized investigation response, or **Download Markdown** to create a human-readable report with the summary, findings, evidence coverage, limitations, next steps, and bounded timeline. Exports are generated in the browser from the same whitelisted response shown in the UI; raw provider records, request payloads, response bodies, headers, and credentials are not included.

## Saved investigation history

Every successful UI investigation is saved in the same local SQLite history database used by HookStorm. The **Investigation history & recurring issues** panel lets you:

- Reopen a saved report without querying provider APIs or receiver evidence again.
- Compare two saved snapshots by report status, evidence consistency, receiver completeness, matching-record count, timeline size, and finding identifiers.
- Review finding identifiers that appear in multiple saved reports.

Comparison is a snapshot comparison, not a live re-investigation. A finding is considered new or resolved only by its stable report identifier (or its title when no identifier is supplied). Recurring findings are grouped by identifier/title across the latest 200 saved investigations by default. This is local retrospective analysis, not background monitoring or an alerting service.

Saved reports contain the same bounded, sanitized presentation model returned by the browser API. They may include event IDs, run IDs, source names, timestamps, status summaries, and selected diagnostic metadata. Keep the local history database private and inspect exports before sharing them.

## First-time user path

1. Start the included receiver: \`python examples/receiver.py\`.
2. Start the console: \`hookstorm ui --scenarios-dir examples\`.
3. Run a small scenario against the receiver, such as \`payment-retry.yaml\`.
4. Open a delivery card and choose **Investigate this event**.
5. For a first investigation without external credentials, select receiver JSONL/OTLP evidence if available and set provider source to **Do not query a provider**.
6. Review source coverage and proof boundaries before interpreting a root-cause statement.
7. Save the JSON or Markdown report, or reopen it later from local investigation history.

The UI does not create evidence on its own. If no receiver evidence or provider source is configured, the report should remain unconfirmed or incomplete rather than infer a cause from missing data.

## Security boundary

The console is deliberately local-only:

- The server binds to **127.0.0.1**; there is no host or network-interface option.
- Unexpected Host and Origin headers are rejected. The API does not enable CORS.
- Scenario selection is restricted to regular YAML files directly inside the configured directory; path traversal and symlink scenarios are rejected.
- The UI can run only loopback targets. Remote targets and remote verification URLs remain blocked by HookStorm's existing target-safety checks.
- Runs are serialized so the browser cannot start overlapping UI runs.
- Ordinary UI API request bodies are limited to 16 KiB; YAML import and preview requests are limited to 256 KiB. Standard browser security headers and a restrictive Content Security Policy are sent.
- The UI never accepts or displays secrets. Signing and verification credentials continue to come from environment variables, such as **HOOKSTORM_SECRET**.
- Run results are read back from HookStorm's sanitized local history store.

Do not expose the port through a reverse proxy, tunnel, firewall rule, or port forward. Use a development receiver or an isolated staging receiver that you are authorized to test. Remote-target support, shared workspaces, authentication, and cloud hosting are intentionally outside this first version.
