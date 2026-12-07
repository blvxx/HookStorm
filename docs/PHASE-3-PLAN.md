# Phase 3 — Investigation 2.0

**Status:** active  
**Source of truth:** [ROADMAP.md](ROADMAP.md)  
**Product boundary:** evidence-first, read-only by default; no inferred diagnosis or automatic replay.

This plan tracks implementation and acceptance evidence. A checkbox is marked complete only after code, tests, documentation and the relevant CI workflows have passed.

## Scope and status

### Evidence timeline and identity model
- [x] Unified timeline presents provider, receiver, local run and trace observations with source-specific timestamp basis.
- [x] Bounded correlation graph for event ID, provider delivery ID, request ID, trace ID and local run ID (PR #180).
- [x] Every evidence item exposes source, timestamp, completeness, identity match and limitations where those attributes are available.
- [x] Distinguish exact, mismatched and unverified identity links in the graph; no confidence score.

### Incident explanation and playbooks
- [ ] Incident report presents sourced facts, contradictions, confirmed receiver error, unknowns, evidence coverage and safe next steps.
- [x] Operator-selected playbooks for invalid signature, duplicate payment/order, missed acknowledgement, ordering, timeout and downstream failure (PR #181).
- [x] Playbook content remains a checklist; it does not assert a cause or alter evidence (PR #181).
- [x] Markdown and JSON exports preserve source references and proof boundaries for the playbook and existing report fields (PR #181; exact per-finding source links remain in the comparison increment).

### Investigation comparison
- [x] Compare investigations using stable finding IDs and exact evidence references (PR #182).
- [x] Recurring findings link back to the source investigation and evidence item (PR #182).
- [x] Missing or expired source records are shown as unavailable, never replaced with guessed references (PR #182).

## Safety and compatibility requirements

- Provider observations must not be presented as receiver-side root causes.
- Contradictions block definitive claims where the contradiction affects that claim.
- Missing logs are not proof that an event did not occur.
- Do not persist or export payloads, raw response bodies, authorization headers, signing material or secrets.
- Read-only investigation must never initiate replay or provider redelivery.
- No confidence score without a validated method.
- Preserve existing MCP tool names and defaults; additive optional arguments must be validated before network or filesystem queries.
- Keep output bounded and deterministic.

## Acceptance gates

1. Unit tests cover exact matches, mismatches, missing identity, incomplete sources, truncation and stable finding IDs.
2. MCP integration tests cover all six playbook IDs and reject unknown IDs before evidence queries.
3. UI tests cover selection, rendering, keyboard/screen-reader labels, bilingual copy and Markdown export.
4. Privacy tests prove sensitive values do not enter graph, playbook, history or report output.
5. Full supported CI matrix, MCP test job, package build/smoke tests and webhook integration pass.
6. Manual UI/browser checks are recorded separately; CI alone does not close manual acceptance.

## Execution log

### 7 December 2026 — correlation graph merged

- PR #180 merged at [016ea44d](https://github.com/blvxx/HookStorm/commit/016ea44da7dd889f7b7b78f74fc7fe7be4299321).
- All seven CI jobs and webhook integration passed on the PR head.
- The graph only links identifiers co-observed in a single evidence record; it does not infer causation.

### 7 December 2026 — operator-selected playbooks merged

- Added six static, operator-selected checklists.
- Added optional MCP/UI selection, report metadata and Markdown export.
- The selected playbook explicitly records `selection=operator_selected`, `diagnosis=not_inferred` and `read_only=true`.
- PR #181 merged at [9a1058a4](https://github.com/blvxx/HookStorm/commit/9a1058a45c7139d25e7ea5a0ce5ca9f85c91ae90).
- All seven CI jobs passed on final PR head `03cc7b86934f0e2fd2ab868cc0338effa3db365a`, including MCP, Linux/Python 3.11–3.14, Windows and macOS package smoke tests.
- Webhook integration run [47722193506](https://github.com/blvxx/HookStorm/actions/runs/47722193506) passed.
- Windows desktop workflow run [47722193468](https://github.com/blvxx/HookStorm/actions/runs/47722193468) had passed app build and executable verification; installer compilation was still running when PR #181 was merged. Track the installer result separately; it is not represented as a completed release artifact.


### 7 December 2026 — finding provenance and evidence links merged

- **CI-verified and merged:** [PR #182](https://github.com/blvxx/HookStorm/pull/182) adds structured source links to new, resolved and unchanged finding comparisons.
- Recurring findings now retain bounded source occurrences with the originating investigation ID, event ID and exact saved evidence path.
- Evidence paths are resolved only against the exact saved snapshot. Missing paths are explicitly `unavailable`; no replacement reference is inferred.
- Only allowlisted metadata (source, timestamp, timestamp basis, kind and status) is exposed. Payloads, authorization values and other sensitive fields remain excluded.
- UI comparison and recurring-finding views can open the originating saved investigation.
- All seven CI jobs passed on final PR head [523cdf02](https://github.com/blvxx/HookStorm/commit/523cdf02d6b8f771a95095a930970182f529240f); webhook integration passed.
- Merge commit: [d7aef13e](https://github.com/blvxx/HookStorm/commit/d7aef13e75d2634dcbe2b16665c6c10af3d3ba38).

### Next implementation slice — unified timeline provenance

- Audit provider, receiver, local-run and trace timeline construction as one schema.
- Preserve each source's timestamp basis; do not normalize away whether a timestamp came from a receiver log, provider API, or HookStorm local history.
- Add explicit source completeness and identity-match state where available; use `unknown`/null when the source cannot prove a value.
- Keep a strict field allowlist, deterministic ordering, and the existing 400-entry bound.
- Add tests for source provenance, incomplete sources, unknown identity, invalid timestamps, truncation and sensitive-field exclusion.

### 7 December 2026 — unified timeline provenance verified

- Timeline provenance is implemented on main at [5d857bbd](https://github.com/blvxx/HookStorm/commit/5d857bbd19f246fc67076640ebde14cd04615f4e).
- Provider, receiver, local-history and trace timeline entries retain source-specific timestamp basis, completeness, identity-match and timestamp-validity metadata where available; unknowns remain explicit.
- Incomplete sources add limitations; provider identity mismatch takes precedence over a matching Event ID when provider delivery identity disagrees.
- UI renders provenance metadata without exposing payloads, headers or secrets.
- All seven CI jobs passed on main in [run 47725714180](https://github.com/blvxx/HookStorm/actions/runs/47725714180), including MCP, Linux/Python 3.11–3.14, Windows and macOS package/test jobs.
- Manual real-browser and assistive-technology acceptance remains a separate outstanding gate; CI success does not claim that manual review is complete.

### 7 December 2026 — explicit unknowns and provider identity verification merged

- **Merged:** [PR #188](https://github.com/blvxx/HookStorm/pull/188) adds an explicit `unknowns` section to the unified incident report. Missing or incomplete provider observations, unconfirmed receiver cause, unavailable delivery-attempt history, bounded local-history lookback and truncated timeline are recorded as unknowns rather than silently treated as negative evidence. Each unknown carries bounded evidence references.
- **Merged:** [PR #189](https://github.com/blvxx/HookStorm/pull/189) requires an explicit `identity_match=true` before provider observations can be treated as verified delivery evidence. Complete observations with an unverified or mismatched provider identity remain unknown.
- PR #188 passed all eight required CI checks before squash merge. PR #189 was squash-merged after its CI matrix completed successfully.
- **In progress:** [PR #190](https://github.com/blvxx/HookStorm/pull/190) repairs the browser Markdown export and adds regression coverage for export structure. Its CI caught an outdated UI assertion; the export section marker was restored without removing graph content. The latest commit is awaiting a fresh full CI result, so the export acceptance gate remains open.
- The incident-report checklist remains open until the latest UI/export changes pass the full matrix and the remaining privacy and manual accessibility checks are recorded.

### 7 December 2026 — finding evidence references in browser report (PR #187; CI pending)

- Added bounded per-finding evidence-reference display to the local investigation result cards and Markdown export, preserving the exact saved evidence paths rather than asking operators to infer them from a summary.
- Added a Node-backed export regression test and a Russian translation assertion.
- This is a presentation and traceability increment only. It does not by itself complete the incident-report acceptance gate: source attribution, contradictions, confirmed receiver error, unknowns, evidence coverage and safe next steps still require a full report-level audit and acceptance tests.

