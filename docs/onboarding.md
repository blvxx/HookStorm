# HookStorm onboarding

Start with the local self-test. It needs no provider account, production endpoint, or signing secret.

## 1. Install and run the first test

Requirements: Python 3.11 or newer. Install from the repository because PyPI publication is not enabled.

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

## 2. Read the result

Quickstart runs a retry/duplicate self-test against a temporary receiver on 127.0.0.1, writes hookstorm-quickstart-report.html, and creates scenarios/webhook.yaml. It uses synthetic data and does not contact an external endpoint.

Open the HTML report, then review the generated YAML and replace the sample event and expected response with your receiver's contract. This self-test confirms HookStorm works locally; it does not validate your application.

On Windows, use .\.venv\Scripts\hookstorm.exe in the commands below. On macOS/Linux, the virtual environment is already active. If you prefer the short hookstorm command on Windows, activate it with .\.venv\Scripts\Activate.ps1.

## Guided browser demo for first-time users

On the HookStorm start page, click **Run safe demo**. The console starts a temporary receiver on `127.0.0.1` with an automatically selected local port, runs a synthetic retry/duplicate scenario, and stores the result in local history. No external endpoint or provider account is used. Open Runs, select the demo, and inspect its attempts and reports.

This demonstrates HookStorm itself; it does not test your application. To test your own integration, follow the steps below and use only a local receiver or a staging receiver you are authorized to test.

Open **Help → Beginner guide** for a five-step walkthrough, FAQ, and plain-language term explanations. The guide links directly to Tests, Runs, and Debug.

## Optional: test a local receiver

Start the demo receiver in a second terminal:

**Windows PowerShell:**

~~~powershell
.\.venv\Scripts\python.exe examples\receiver.py
~~~

**macOS / Linux:**

~~~bash
python examples/receiver.py
~~~

Then run the retry example from the repository root:

~~~bash
hookstorm validate examples/payment-retry.yaml
hookstorm run examples/payment-retry.yaml --target http://127.0.0.1:8000/webhook/flaky
~~~

On Windows, prefix each hookstorm command with .\.venv\Scripts\hookstorm.exe. The example receiver returns HTTP 503 once, then accepts the retry. HookStorm saves an HTML report. The [commit-then-drop demo](demo-walkthrough.md) shows how the included receiver handles a lost acknowledgement and checks that the business effect is applied once.

## Optional: use the browser console

~~~bash
hookstorm ui --scenarios-dir examples
~~~

Open http://127.0.0.1:8765/. Choose a scenario, check the local receiver connection, then run and inspect the result. The setup check validates configuration and opens a local TCP connection; it does not send an event. The UI uses the same Python core and local SQLite run history.

On Windows, run .\.venv\Scripts\hookstorm.exe ui --scenarios-dir examples.

## Advanced: investigate a delivery with MCP

Install the optional MCP extra in the same environment as HookStorm:

**Windows PowerShell:**

~~~powershell
.\.venv\Scripts\python.exe -m pip install -e '.[mcp]'
.\.venv\Scripts\hookstorm.exe ui --scenarios-dir examples --evidence-dir .
~~~

**macOS / Linux:**

~~~bash
python -m pip install -e '.[mcp]'
hookstorm ui --scenarios-dir examples --evidence-dir .
~~~

Run a scenario, open a delivery card, and choose Investigate this event. Select the matching scenario and configure only evidence sources you can access. For a first local-only session, turn provider lookup off and use receiver evidence if available.

A report can remain unconfirmed when evidence is missing. This is intentional: provider delivery observations and a local test run do not, by themselves, prove the receiver's internal root cause.

## Advanced: save and compare investigations

- Download JSON for structured processing or Markdown for a readable summary.
- Reopen a report later in Investigation history & recurring issues.
- Compare saved snapshots by status, evidence coverage, timeline size, and findings.
- Review recurring finding IDs across recent investigations.

Investigations are stored in the configured local SQLite history database. Keep that file private; it contains operational metadata such as event IDs, run IDs, source names, and timestamps.

## Troubleshooting

| Symptom | What to check |
|---|---|
| hookstorm command not found | Use the Windows executable path above, activate the virtual environment, or reinstall with python -m pip install . |
| No scenarios listed | Run from the repository root or pass --scenarios-dir examples |
| Receiver connection refused | Confirm the demo receiver is still running on 127.0.0.1:8000 |
| Investigation says MCP is missing | Install the MCP extra in the same environment that runs the UI |
| Root cause remains unconfirmed | Check evidence completeness, identity linkage, contradictions, and proof boundaries; missing evidence is not proof |

## Safe defaults

- Use local or isolated staging receivers you own or are authorized to test.
- Use synthetic events and non-production credentials.
- Keep the UI bound to 127.0.0.1; do not expose it through a tunnel, reverse proxy, or port forward.
- Provider adapters are read-only by default. Keep replay disabled unless using the separately guarded action.
- Do not interpret a successful HTTP response as proof of exactly-once business processing.
