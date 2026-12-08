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
- [x] Incident report presents sourced facts, contradictions, confirmed receiver error, unknowns, evidence coverage and safe next steps (confirmed facts now expose explicit source/evidence references in browser and Markdown views; manual accessibility/browser acceptance remains tracked separately).
- [x] Operator-selected playbooks for invalid signature, duplicate payment/order, missed acknowledgement, ordering, timeout and downstream failure (PR #181).
- [x] Playbook content remains a checklist; it does not assert a cause or alter evidence (PR #181).
- [x] Markdown and JSON exports preserve source references and proof boundaries for playbooks, report fields and per-finding evidence links (PR #181, PR #187).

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

### 8 December 2026 — confirmed facts now expose source provenance

- Added bounded evidence references to each deterministic confirmed fact: receiver root-cause facts point to the structured receiver root-cause record, and facts derived from consistency observations point to their exact observation index.
- Added a dedicated browser report section for confirmed facts with semantic list semantics, source labels and evidence references; facts are not conflated with findings, unknowns or contradictions.
- Added the same confirmed-facts section to Markdown exports so the downloaded report preserves source provenance.
- Extended Python analysis, JavaScript export and Russian localization regression coverage.
- Root-cause confirmation rules, provider/receiver proof boundaries, report schema version and read-only behavior are unchanged. Manual browser, screen-reader and download acceptance remains open and is not closed by CI.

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
- [PR #190](https://github.com/blvxx/HookStorm/pull/190) was closed as superseded; its Markdown-export repair and regression coverage were carried into PR #187.
 
### 7 December 2026 — guided workflow and investigation export hardening merged

- **Merged:** [PR #187](https://github.com/blvxx/HookStorm/pull/187) was squash-merged into `main` at [37f859e1](https://github.com/blvxx/HookStorm/commit/37f859e16a57c43ee2f5ce951b02bc8c48ae1f31).
- The change set consolidates guided workflow UX, first-run onboarding, the local browser console, desktop packaging updates, CLI encoding compatibility, documentation and release-readiness work.
- Investigation result cards preserve per-finding evidence references; the rendered report retains the identity-correlation graph and operator-selected playbook.
- The Markdown exporter is a pure formatter, separate from DOM rendering. It exports sourced unknowns, contradictions, receiver-side proof boundaries, provider identity match, graph relationships, playbook steps and timeline provenance.
- Added regression coverage for JavaScript syntax, export structure, localization and exclusion of unapproved raw payloads, response bodies, headers and local-history secrets.
- All **9 check runs** on PR head `931a5662a8ffde37eac8b375f62e19cdf86adba4` succeeded: seven CI matrix/MCP jobs, the local webhook integration job and the Windows desktop build/installer job. This includes Linux Python 3.11–3.14, Windows, macOS and MCP.
- The Windows desktop CI build succeeded. Its artifact remains for review; a successful CI build is not a substitute for clean-machine install, upgrade and uninstall acceptance.
- After merge, `main` points to `37f859e16a57c43ee2f5ce951b02bc8c48ae1f31`. The post-merge push CI and webhook workflows were started and were still running/queued when this log was updated (runs [47855781602](https://github.com/blvxx/HookStorm/actions/runs/47855781602) and [47855781652](https://github.com/blvxx/HookStorm/actions/runs/47855781652)).
- Phase 3 remains **active**. Manual browser, keyboard-navigation, screen-reader, narrow-screen and bilingual acceptance has not been recorded; the incident-report acceptance checkbox remains open until those checks and the remaining report-level review are documented.
- No GitHub Release, PyPI publication or Pages deployment was performed.

### 7 December 2026 — browser investigation report now shows unknowns and contradictions

- **Merged:** [PR #193](https://github.com/blvxx/HookStorm/pull/193) at [978523fe](https://github.com/blvxx/HookStorm/commit/978523fe3acc58a28672d75045b444bfcd282853).
- The browser report now renders report-level unknowns and contradictions as separate, labelled semantic lists. Each item shows its identifier, explanation and bounded evidence references; contradictions also show scope and source names when available.
- Added explicit empty states, Russian localization, and a Node-backed regression test for populated and empty report states. The renderer inserts untrusted report values as text nodes, not HTML.
- All **9 check runs** passed on exact PR head `e864f1c000d25079bae92158ceec68c3097aee5f`: Linux Python 3.11–3.14, Windows, macOS, MCP, webhook integration and Windows Desktop Build.
- The Windows Desktop Build completed lifecycle/package smoke tests, self-contained application build, packaged executable verification and per-user Inno Setup installer compilation. CI artifact [HookStorm-Windows-Desktop](https://github.com/blvxx/HookStorm/actions/runs/47857027243) was uploaded (artifact ID `16077377858`, 461,553,582 bytes; 14-day retention). This remains an unsigned review artifact, not a public release or clean-machine installation acceptance.
- Phase 3 remains **active**. The incident-report checklist stays open until manual UI/browser and report-level acceptance is recorded. In particular, CI does not prove actual keyboard-only use, screen-reader announcements or layout behavior on real devices.
- After merge, `main` points to `978523fe3acc58a28672d75045b444bfcd282853`. Post-merge CI and webhook workflows were started (runs [47858680670](https://github.com/blvxx/HookStorm/actions/runs/47858680670) and [47858680597](https://github.com/blvxx/HookStorm/actions/runs/47858680597)); their latest status must be checked before calling post-merge validation complete.
- The documentation journal from [PR #192](https://github.com/blvxx/HookStorm/pull/192) was merged immediately before this UI change at [806718f1](https://github.com/blvxx/HookStorm/commit/806718f19a2ee3efb6909c0142e12bf235d0a38b).

## Manual acceptance checklist — still pending

Record the OS, browser and version, viewport, keyboard, and screen reader used. Do not mark an item complete from source inspection alone.

- [ ] Keyboard-only: navigate to Debug and the investigation form, enter event/run/scenario, submit, reach report sections and use JSON/Markdown download controls without a pointer.
- [ ] Focus behavior: confirm visible focus indicators, sensible tab order, no keyboard trap in menus/dialogs, and usable focus after the investigation finishes or a saved report is opened.
- [ ] Screen reader: verify form labels, live progress/success/error messages, report headline, Unknowns and Contradictions list labels/counts, list items, scope, source names and evidence references with NVDA or VoiceOver.
- [ ] Narrow viewports: check 320 px, 375 px, 560 px, 620 px and 900 px widths; confirm navigation, evidence cards, graph, timeline and export controls do not overlap or require unintended horizontal scrolling.
- [ ] Bilingual content: switch EN/RU and inspect populated and empty report states, including status labels, source/identity text, unknown details, contradiction details, scope and export actions.
- [ ] Reduced motion and zoom: enable reduced-motion preference and test browser zoom up to 200%; confirm transitions, scrolling and content remain usable.
- [ ] Report correctness: compare visible unknowns/conflicts against the exported Markdown and JSON; confirm evidence references stay attached to the right finding and no raw payload, response body, authorization header or secret is exposed.

