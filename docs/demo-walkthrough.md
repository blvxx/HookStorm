# End-to-end HookStorm demo

This walkthrough turns the existing local examples into a repeatable product demonstration: a real local receiver rejects an invalid signature, writes one sanitized structured evidence record, and the MCP investigation tool assembles a versioned report from that record and HookStorm's local run history.

No provider credentials, production endpoint, paid service, or external delivery API is required.

## 1. Run the self-contained CLI demo

From the repository root:

~~~bash
python -m pip install .
hookstorm demo --format html --output hookstorm-demo-report.html
~~~

This starts a temporary loopback-only receiver, exercises a retry and duplicate delivery, and writes a self-contained HTML report. Open the report in a browser. No external endpoint is contacted by this command.

## 2. Start the example receiver with structured evidence enabled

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

## 3. Trigger a signature rejection and save the local run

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

## 4. Open the MCP Inspector and investigate the event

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

## 5. Optional: show ambiguous acknowledgement and idempotency

In another clean run, start python examples/receiver.py without requiring signature configuration and execute:

~~~bash
hookstorm validate examples/commit-then-drop.yaml
hookstorm run examples/commit-then-drop.yaml \
  --target http://127.0.0.1:8000/webhook/commit-then-drop \
  --format html --output commit-then-drop-report.html
~~~

The receiver commits the event, drops the first HTTP acknowledgement, then receives the same event on retry. The scenario checks that the business effect was applied only once. This is a local reproduction, not a guarantee that every external receiver implements atomic idempotency.

## 6. Suggested 90-second recording

| Time | Screen | Narration / proof |
|---|---|---|
| 0–10s | README title and CLI command | “Webhook happy-path tests miss retries, duplicates, and ambiguous acknowledgements.” |
| 10–25s | hookstorm demo terminal and HTML report | Show one retry and one duplicate in a local run. |
| 25–45s | Example receiver terminal and invalid-signature report | Show the receiver rejecting an invalid HMAC and writing structured evidence. |
| 45–70s | MCP Inspector result | Show the exact event filter, confirmed receiver code, and versioned investigation_report. |
| 70–85s | Report proof boundary / replay status | Emphasize that provider observations are separate, replay is not automatic, and the tool is read-only. |
| 85–90s | Repository and quickstart link | “Run the demo locally and try it against your own receiver.” |

Use only local synthetic data. Close terminals or clear history panes before recording so no real paths, customer identifiers, tokens, or environment values appear.
