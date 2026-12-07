# Phase 3 — Investigation 2.0

**Status:** active  
**Source of truth:** [ROADMAP.md](ROADMAP.md)  
**Product boundary:** evidence-first, read-only by default; no inferred diagnosis or automatic replay.

This plan tracks implementation and acceptance evidence. A checkbox is marked complete only after code, tests, documentation and the relevant CI workflows have passed.

## Scope and status

### Evidence timeline and identity model
- [ ] Unified timeline presents provider, receiver, local run and trace observations with source-specific timestamp basis.
- [x] Bounded correlation graph for event ID, provider delivery ID, request ID, trace ID and local run ID (PR #180).
- [ ] Every evidence item exposes source, timestamp, completeness, identity match and limitations where those attributes are available.
- [x] Distinguish exact, mismatched and unverified identity links in the graph; no confidence score.

### Incident explanation and playbooks
- [ ] Incident report presents sourced facts, contradictions, confirmed receiver error, unknowns, evidence coverage and safe next steps.
- [ ] Operator-selected playbooks for invalid signature, duplicate payment/order, missed acknowledgement, ordering, timeout and downstream failure.
- [ ] Playbook content remains a checklist; it does not assert a cause or alter evidence.
- [ ] Markdown and JSON exports preserve source references and proof boundaries.

### Investigation comparison
- [ ] Compare investigations using stable finding IDs and exact evidence references.
- [ ] Recurring findings link back to the source investigation and evidence item.
- [ ] Missing or expired source records are shown as unavailable, never replaced with guessed references.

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

### 7 December 2026 — operator-selected playbooks (PR in progress)

- Added six static, operator-selected checklists.
- Added optional MCP/UI selection, report metadata and Markdown export.
- The selected playbook explicitly records `selection=operator_selected`, `diagnosis=not_inferred` and `read_only=true`.
- CI validation pending; do not mark this slice complete until the full acceptance gate passes.
