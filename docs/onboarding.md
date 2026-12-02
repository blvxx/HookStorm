# HookStorm onboarding

This is the shortest path from a fresh checkout to a useful webhook reliability test. Use a local receiver and synthetic data; do not begin with production credentials or production endpoints.

## 1. Install

Requirements: Python 3.11 or newer.

~~~bash
git clone https://github.com/blvxx/HookStorm.git
cd HookStorm
python -m venv .venv
source .venv/bin/activate
python -m pip install .
~~~

On Windows PowerShell:

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
~~~

## 2. Run the one-command quickstart

~~~bash
hookstorm quickstart
~~~

This does three things locally: runs the retry/duplicate self-test against a temporary receiver on
`127.0.0.1`, writes `hookstorm-quickstart-report.html`, and creates
`scenarios/webhook.yaml`. The generic starter uses `signature: none`, so no signing secret is
required. It does not contact an external endpoint or create CI credentials.

Open the HTML report, then review the generated YAML and replace the sample event and expected
response with the contract your receiver implements. Use `--with-ci` only when you are ready to
create a GitHub Actions staging workflow. The command never overwrites an existing report. An existing starter scenario is also
preserved unless you explicitly pass `--force`.

For a ready-made test case, start with the [scenario catalog](scenario-catalog.md). To run only
the built-in self-test without creating a starter scenario, use `hookstorm demo`.

## 3. Try a receiver scenario

Open a second terminal and start the included receiver:

~~~bash
python examples/receiver.py
~~~

Then run a scenario:

~~~bash
hookstorm validate examples/payment-retry.yaml
hookstorm run examples/payment-retry.yaml --target http://127.0.0.1:8000/webhook/flaky
~~~

The example receiver is local and intended for synthetic test data. Review the generated HTML report.

## 4. Use the browser console

~~~bash
hookstorm ui --scenarios-dir examples
~~~

Open http://127.0.0.1:8765/ and keep the target on loopback. In **Scenario library**, search by scenario name or file and filter valid / invalid YAML files. Select a valid scenario to run it. Use **Edit YAML** to load the full file into the browser editor; HookStorm validates the complete document before atomically saving it. The editor uses a file-version token, so it refuses to overwrite a file that changed on disk after it was opened. Use **Duplicate** to create a separate copy; the original is not changed, and the copy keeps the original event IDs and delivery behavior. Review those IDs before using the copy with a receiver that keeps global deduplication state. Before running, use **Check receiver connection**: it verifies that a local process is accepting TCP connections at the selected host and port without sending a webhook event. If the check reports that no receiver is accepting connections, start `python examples/receiver.py` in another terminal and check again. A successful connection check confirms reachability only; it does not validate the route, payload, or expected response. Then run the scenario. The console uses the same HookStorm core and local SQLite run history.

## 5. Investigate a delivery

The unified investigation panel requires the optional MCP dependencies:

~~~bash
python -m pip install 'hookstorm[mcp]'
hookstorm ui --scenarios-dir examples --evidence-dir .
~~~

Run a scenario, open a delivery card, and choose Investigate this event. Select the matching scenario file and configure only evidence sources you can actually access. For a first local-only session, turn provider lookup off and use receiver evidence if available.

A report can remain unconfirmed when evidence is missing. This is intentional: provider delivery observations and a local test run do not, by themselves, prove the receiver's internal root cause.

## 6. Save, reopen, compare

After a successful investigation:
- Download JSON for structured processing.
- Download Markdown for a human-readable summary.
- Reopen it later in Investigation history & recurring issues.
- Compare two saved snapshots to see changes in status, evidence coverage, timeline size, and findings.
- Review recurring finding IDs across recent saved investigations.

Saved investigations are stored locally in the configured HookStorm SQLite history database. Keep that file private; it contains operational metadata such as event IDs, run IDs, source names, and timestamps.

## Troubleshooting

| Symptom | What to check |
|---|---|
| hookstorm command not found | Activate the virtual environment or reinstall with python -m pip install . |
| No scenarios listed | Run from the repository root or pass --scenarios-dir examples |
| Receiver connection refused | Confirm python examples/receiver.py is still running on 127.0.0.1:8000 |
| Investigation says MCP is missing | Install hookstorm[mcp] in the same environment that runs the UI |
| No receiver evidence found | Configure JSONL/OTLP paths or read-only Loki/Datadog environment settings |
| Provider source skipped | Check required identifiers and environment credentials; do not paste secrets into the browser |
| Root cause remains unconfirmed | Check evidence completeness, identity linkage, contradictions, and proof boundaries; do not treat missing evidence as proof |

## Safety checklist

- Use local or isolated staging receivers you own or are authorized to test.
- Use synthetic events and non-production credentials.
- Keep the UI bound to 127.0.0.1; do not expose it through a tunnel, reverse proxy, or port forward.
- Keep provider adapters read-only unless using a separate explicitly guarded MCP action.
- Do not interpret a successful HTTP response as proof of exactly-once business processing.
