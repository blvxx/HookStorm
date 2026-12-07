# End-to-end HookStorm demo

This walkthrough has a short local path and an optional advanced investigation. First run the reliability self-test, then reproduce a commit-then-drop failure and verify the receiver's state. The remaining steps show how a signature rejection can be investigated with structured local evidence and MCP.

No provider credentials, production endpoint, paid service, or external delivery API is required.

## 1. Run the self-contained CLI demo

From the repository root:

~~~bash
python -m pip install .
hookstorm demo --format html --output hookstorm-demo-report.html
~~~

This starts a temporary loopback-only receiver, exercises a retry and duplicate delivery, and writes a self-contained HTML report. Open the report in a browser. No external endpoint is contacted by this command.

## 2. Primary demo: ambiguous acknowledgement and idempotency

Start the example receiver in one terminal.

**Windows PowerShell:**

~~~powershell
.\.venv\Scripts\python.exe examples\receiver.py
~~~

**macOS / Linux:**

~~~bash
python examples/receiver.py
~~~

From the repository root in a second terminal, validate and run the scenario:

**Windows PowerShell:**

~~~powershell
.\.venv\Scripts\hookstorm.exe validate examples\commit-then-drop.yaml
.\.venv\Scripts\hookstorm.exe run examples\commit-then-drop.yaml --target http://127.0.0.1:8000/webhook/commit-then-drop --format html --output commit-then-drop-report.html
~~~

**macOS / Linux:**

~~~bash
hookstorm validate examples/commit-then-drop.yaml
hookstorm run examples/commit-then-drop.yaml --target http://127.0.0.1:8000/webhook/commit-then-drop --format html --output commit-then-drop-report.html
~~~

The receiver commits the event, drops the first HTTP acknowledgement, then receives the same event on retry. The scenario expects the retry response and checks the receiver's read-only state probe. The report should show processed_events: 1, even though the receiver saw the event twice. This demonstrates the sample receiver's idempotency behavior; it does not guarantee that another application's database implements atomic idempotency.

Open commit-then-drop-report.html to inspect the two attempts and the passing business-state verification. To see the exact state count, copy the History ID printed by HookStorm and query the local receiver:

**Windows PowerShell:**

~~~powershell
$runId = "<History ID printed by HookStorm>"
Invoke-RestMethod -Uri http://127.0.0.1:8000/__hookstorm/state -Headers @{ "X-HookStorm-Run" = $runId }
~~~

**macOS / Linux:**

~~~bash
curl -H "X-HookStorm-Run: <History ID printed by HookStorm>" http://127.0.0.1:8000/__hookstorm/state
~~~

The response should contain processed_events: 1 after two deliveries. This demonstrates the sample receiver's idempotency behavior; it does not guarantee that another application's database implements atomic idempotency. No production service or provider account is involved.

## 3. Start the example receiver with structured evidence enabled

Install the optional MCP extra as well:

~~~bash
python -m pip install -e ".[mcp]"
~~~

Create a local output directory. The example receiver writes structured evidence only when HOOKSTORM_DEMO_EVIDENCE_PATH is set. Its evidence writer stores the timestamp, provider label, delivery/event identifiers, event type, component, severity, outcome, and allowlisted error code. It never stores payloads, request headers, response bodies, or signing secrets.

**macOS / Linux (Terminal 1):**

~~~bash
mkdir -p demo-output
export HOOKSTORM_SECRET="hookstorm-demo-secret"
export HOOKSTORM_DEMO_EVIDENCE_PATH="$PWD/demo-output/receiver-evidence.jsonl"
python examples/receiver.py
~~~

**Windows PowerShell (Terminal 1):**

~~~powershell
New-Item -ItemType Directory -Force demo-output | Out-Null
$env:HOOKSTORM_SECRET = "hookstorm-demo-secret"
$env:HOOKSTORM_DEMO_EVIDENCE_PATH = Join-Path $PWD "demo-output/receiver-evidence.jsonl"
python examples/receiver.py
~~~

The receiver listens only on 127.0.0.1:8000. The secret above is a throwaway local demo value; never reuse it in an application.

## 4. Trigger a signature rejection and save the local run

**macOS / Linux (Terminal 2):**

~~~bash
export HOOKSTORM_SECRET="hookstorm-demo-secret"
hookstorm validate examples/invalid-signature.yaml
hookstorm run examples/invalid-signature.yaml \
  --target http://127.0.0.1:8000/webhook/signature \
  --format html --output demo-output/invalid-signature-report.html
hookstorm history list --limit 5
~~~

**Windows PowerShell (Terminal 2):**

~~~powershell
$env:HOOKSTORM_SECRET = "hookstorm-demo-secret"
hookstorm validate examples/invalid-signature.yaml
hookstorm run examples/invalid-signature.yaml --target http://127.0.0.1:8000/webhook/signature --format html --output demo-output/invalid-signature-report.html
hookstorm history list --limit 5
~~~

The scenario intentionally sends an invalid HMAC. The receiver returns HTTP 401 and, when evidence output is enabled, appends a structured signature_invalid record. The scenario expects HTTP 401, so HookStorm reports that the test passed: the receiver correctly rejected the invalid signature.

The sample event identity is evt_invoice_007. Its receiver-side provider label is generic, and the demo receiver uses that event ID as the delivery ID when no provider-specific delivery header applies.

## 5. Open the MCP Inspector and investigate the event

**macOS / Linux (Terminal 3):**

~~~bash
export HOOKSTORM_MCP_SCENARIO_ROOT="$PWD"
export HOOKSTORM_MCP_EVIDENCE_ROOT="$PWD/demo-output"
mcp dev src/hookstorm/mcp_server.py
~~~

**Windows PowerShell (Terminal 3):**

~~~powershell
$env:HOOKSTORM_MCP_SCENARIO_ROOT = "$PWD"
$env:HOOKSTORM_MCP_EVIDENCE_ROOT = "$PWD/demo-output"
mcp dev src/hookstorm/mcp_server.py
~~~

In MCP Inspector, call hookstorm_investigate_delivery with:

~~~json
{
  "event_id": "evt_invoice_007",
  "provider": "generic",
  "provider_delivery_id": "evt_invoice_007",
  "sources": ["jsonl"],
  "evidence_path": "receiver-evidence.jsonl",
  "start": "<UTC time before the demo request>",
  "end": "<UTC time after the demo request>"
}
~~~

The start and end values must form a timezone-aware UTC window no longer than 24 hours that includes the generated evidence timestamp. To print a convenient one-hour window ending one minute from now, run this in a terminal:

~~~bash
python -c "from datetime import datetime, timedelta, timezone; end=datetime.now(timezone.utc)+timedelta(minutes=1); start=end-timedelta(hours=1); print('start:', start.isoformat().replace('+00:00','Z')); print('end:  ', end.isoformat().replace('+00:00','Z'))"
~~~

To add the precise local scenario link, take the run ID from hookstorm history list --limit 5 and also pass both optional arguments:

~~~json
{
  "run_id": "<run ID from local history>",
  "scenario_path": "examples/invalid-signature.yaml"
}
~~~

Do not pass only one of these two fields; HookStorm requires them together. Leave provider_source unset for this demo: the provider value filters the local receiver record and does not call GitHub, Stripe, or Shopify.

Expected result: the detailed receiver evidence confirms the allowlisted signature_invalid code for the exact event and delivery ID. The additive investigation_report returns schema_version: 1, a confirmed status, the receiver-side cause and proof boundary, evidence/source details, timeline completeness, and next steps. The report is read-only; it does not replay the event or contact a provider.

## 6. Suggested 60–90 second recording

| Time | Screen | Narration / proof |
|---|---|---|
| 0–10s | README quickstart and the local receiver | “Happy-path checks miss what happens after an acknowledgement is lost.” |
| 10–35s | commit-then-drop run | Show the first response being dropped and the retry using the same event. |
| 35–50s | HTML report and state verification | Show processed_events: 1 after two deliveries. |
| 50–70s | Optional MCP investigation | Show the evidence-backed report and save a Markdown export. |
| 70–85s | Reopen the saved investigation | Show the report and its proof boundary; no event is replayed. |
| 85–90s | Repository and quickstart link | “Run the demo locally against your own isolated receiver.” |

Use only local synthetic data. Close terminals or clear history panes before recording so no real paths, customer identifiers, tokens, or environment values appear.
