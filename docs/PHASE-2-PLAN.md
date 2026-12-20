# Phase 2 — Guided local workflow implementation plan

**Status:** active — Phase 1 acceptance criteria and main-branch CI are complete.  
**Product boundary:** reuse the existing Python execution core. The browser UI is a local presentation and scenario-authoring layer, not a second runner.

## 1. Baseline found on `main`

The Phase 2 foundation is already partly implemented. Do not rebuild it.

- `src/hookstorm/ui.py` serves the loopback-only browser UI, scenario API, run API, preflight and history.
- `src/hookstorm/web/index.html` contains the local console, first-run setup, scenario form, event cards, retry/delivery controls, signature controls, optional read-only verification, run history, reports and investigation views.
- `POST /api/scenarios` already calls `validate_scenario` before writing YAML and prevents overwriting an existing file.
- `POST /api/preflight` already checks local setup/receiver readiness without sending a webhook.
- `src/hookstorm/scaffold.py` already owns provider starter payloads through `template_defaults()`; reuse this source rather than copying templates into the UI.
- `tests/test_ui.py`, `tests/test_config.py` and `tests/test_scaffold.py` provide existing regression coverage.

This is a partial Phase 2 foundation, not a claim that the phase is complete. Existing behavior and local-only security boundaries must remain intact.

## 2. Gaps to close

1. **Starter templates — implemented.** The browser builder now uses a read-only API backed by `template_defaults()` and exposes all seven supported providers.
2. **Safe preview-before-save — implemented.** The preview endpoint uses the same canonical validator and serializer as save; regression tests prove it does not create files.
3. **Beginner and advanced paths — implemented; polish remains.** Common event authoring stays visible, while delivery, retry, signature and verification controls are grouped under a collapsed Advanced disclosure. Keep all supported fields available and never silently discard unsupported YAML fields.
4. **Scenario authoring guidance — in progress.** The shortest template → event → preview → save path is present. Accessible field-level validation feedback for common builder errors is implemented and merged in PR #165 (field association, focus movement and screen-reader announcements). Common event fields and advanced retry/verification settings have bilingual explanations. PR #175 adds conservative, bilingual preflight next steps for scenario, target, URL query, signing secret, verification target/auth and network checks; broader first-run guidance and hands-on usability checks remain.
5. **Run progress and result clarity — implemented and merged in PR #162; PR #164 adds accessibility and responsive refinements.** Each delivery renders its completed attempt timeline. During execution, the local UI polls a loopback-only progress endpoint and shows per-attempt status, latency, elapsed time, retry classification and completed-delivery count. Failed deliveries receive conservative next-step guidance mapped only from stable error categories and HTTP status; unknown causes remain unclassified. Progress metadata excludes payloads, response bodies, headers, credentials and raw error text.
6. **Import/edit compatibility — safe YAML editor and explicit copy filename implemented and merged in PR #163.** Load existing YAML, validate and preview through the canonical schema, reject unknown fields, and save a separate copy without overwriting the source. The current slice requires a fresh successful preview before saving, invalidates it when source or filename changes, and binds it to the exact submitted snapshot. Further editor ergonomics and round-trip UX remain.

## 3. Implementation sequence

### Slice 2.1 — Template-backed scenario creation

- Add a small read-only template API that returns safe starter metadata and defaults from `template_defaults()`.
- Add all seven supported providers to the builder.
- Selecting a template fills event type, stable sample event ID, provider headers and synthetic payload; users can edit all generated values.
- Keep secrets out of templates and browser storage. Signature secrets remain environment-only.
- Add API/UI tests for all templates and provider selection; verify that templates are examples, not claims of live provider connectivity.

### Slice 2.2 — Validate and preview before save

- Add a non-mutating scenario preview endpoint.
- Build the candidate document once, validate it with `validate_scenario()`, and serialize normalized YAML using safe dumping.
- Return actionable validation errors without exposing stack traces or writing files.
- Keep save as a separate explicit action and use the same normalized validation path.
- Test invalid input, duplicate event IDs, unsupported keys, path traversal, oversized request bodies and the invariant that preview never writes a scenario file.

### Slice 2.3 — Beginner / advanced authoring

- Make the shortest successful path obvious: choose template, set event/target, check receiver, preview, save, run.
- Keep retries, duplicates, ordering, concurrency, signatures and verification available without overwhelming first-time users.
- Move rarely used fault-injection and detailed retry policy options into Advanced.
- Add a local YAML editor that loads existing scenario text, validates and previews it with `validate_scenario()`, and saves a distinct copy.
- Reject unknown fields through the canonical validator; never silently strip them.
- Follow-up work: improve editor ergonomics, syntax feedback and explicit filename selection.

### Slice 2.4 — Run progress and result clarity

- Reuse the runner progress callback and existing report data; do not create a UI execution engine.
- Present event progress, attempt number, HTTP status, elapsed time and retry classification in a readable timeline.
- Distinguish an unavailable receiver, invalid scenario, failed delivery, verification failure and incomplete evidence.
- Offer deterministic, category-based next-step hints for known transport/HTTP/response failures; do not infer a root cause or confidence score from an error label alone.
- Keep history and report downloads privacy-safe.

### Slice 2.5 — First-run and compatibility test gate

- Add UI tests for template selection, preview, validation errors, save, YAML import/edit, preflight, run, history and downloads.
- Add regression checks for keyboard focus visibility, language state, live status announcements and narrow-screen layout.
- Verify focus order and touch usability at mobile widths; retain all primary actions without horizontal scrolling.
- Verify English and Russian strings remain aligned.
- Run the full CI matrix, package smoke tests and webhook integration workflow.

## 4. Security and architecture invariants

- Bind only to loopback; reject unexpected Host/Origin; no CORS.
- Browser UI continues to reject remote delivery and remote verification targets. Do not add a remote-target toggle in this phase.
- All scenario input passes through the canonical schema validator.
- No secrets, raw payloads, response bodies or auth headers are written to history or preview output beyond the user's own editable scenario data.
- Preview is side-effect-free. Save writes only within the configured scenario directory and never overwrites an existing file without a separate explicit workflow.
- Runner, retry policy, signing, target safety and history remain in the Python core.
- No cloud sync, hosted service, telemetry or mandatory account.

## 5. Phase 2 acceptance criteria

- A first-time user can choose a built-in template, edit a sample event, validate/preview it, save it and run against a local receiver without hand-writing YAML.
- All seven core signature providers are represented in the guided flow.
- Preview and save use the same validator and have regression tests proving preview is non-mutating.
- Existing YAML scenarios continue to load and run; advanced fields are preserved or explicitly protected from lossy edits.
- The UI displays actionable field errors, a live per-attempt run timeline and a completed run timeline.
- Local-only security, privacy, history and packaging tests remain green.
- A separate Chromium CI gate exercises the real local UI for keyboard navigation, command-palette recovery, scenario preview/save and page-level horizontal overflow at narrow widths.
- The advanced YAML/CLI workflow remains available.

### Automated Chromium interaction gate

The dedicated `.github/workflows/ui-browser.yml` workflow installs the optional `browser-test`
extra and runs `browser_tests/` in headless Chromium against the actual loopback UI server.
It covers keyboard-only page navigation and command-palette recovery, accessible navigation /
form labels, empty-history recovery, template preview without file mutation, scenario save,
and page-level horizontal overflow at 320–900 CSS px. The browser test server uses an
ephemeral loopback port and temporary scenario, history and evidence directories.

This is an automated browser regression gate. It does not prove screen-reader announcement
quality, physical touch behavior, browser download handling on supported operating systems,
or a complete hands-on first-run session. Keep those manual checklist items open.

## 6. Manual first-run acceptance (partial; remaining checks open)

The automated loopback API integration test is a backend workflow gate, not a substitute for these hands-on checks. Keep each item open until it has been exercised against the actual browser UI and recorded with browser/OS, viewport or assistive technology, date, and outcome.

- [x] Complete the first-run flow in a real supported browser from startup through template selection, preflight, preview, save and run.
- [ ] Exercise empty, loading, success and failure states for scenario selection, run history, investigation views and report downloads; verify recovery actions.
- [ ] Complete the main workflow using keyboard only; verify logical tab order, visible focus, focus restoration and that no action requires a pointer.
- [ ] Inspect dynamic validation errors, run progress, completion and failure announcements with at least one screen reader; verify labels, roles, names and announcement timing.
- [ ] Check narrow viewport and touch behavior on a real browser/device; confirm primary actions remain reachable without unintended horizontal scrolling.
- [ ] Verify report downloads and saved-file behavior on supported operating systems, including useful feedback for blocked or failed downloads.

Do not mark this gate complete from source-level assertions or CI alone. Record any manual findings and fixes in the work log.

### Manual execution runbook

Run the checks against the installed package from a clean checkout, not a mocked page:

1. Install the project and development dependencies: `python -m pip install -e ".[dev,mcp]"`.
2. In terminal A, start the example receiver: `python examples/receiver.py`.
3. In terminal B, start the UI: `hookstorm ui --scenarios-dir examples --evidence-dir .`. Open the URL printed by HookStorm (normally `http://127.0.0.1:8765/`).
4. In the browser, complete the shortest path with a built-in template: edit the event, run preflight against `http://127.0.0.1:8000/webhook`, preview, save, then run. Confirm a run appears in history and open its HTML/JSON/JUnit downloads.
5. Repeat with no saved scenarios/history and with an invalid scenario or stopped receiver. Confirm the UI explains the failure and offers a usable recovery action rather than leaving a spinner or stale success state.
6. Keyboard-only pass: reload the page, keep hands off the pointer, and complete template selection, editing, preview, save, preflight, run, history navigation and report download. Record any skipped controls, focus loss, invisible focus, or unexpected tab-order jumps.
7. Screen-reader pass: use NVDA with Firefox/Chrome on Windows or VoiceOver with Safari on macOS. Check accessible names for every form control, validation error association, language toggle state, live run progress, completion/failure announcements, and report actions. Record the browser and screen-reader versions.
8. Responsive/touch pass: inspect at 390px and 320px CSS viewport widths, then on a real touch device if available. Confirm primary controls remain reachable and there is no unintended page-level horizontal scroll.
9. Download pass: save each report format and open the resulting file. Repeat with browser download restrictions enabled or a blocked download, and verify the UI gives a clear outcome.

Record each execution in the work log using: date; OS/version; browser/version; viewport; assistive technology/version (or `none`); exact workflow; pass/fail; issue link or concise reproduction. Keep an item unchecked if the environment or assistive technology was unavailable. A successful API test, static HTML assertion, or CI job is not a substitute for these user-facing checks.

## 7. Out of scope

- Remote production targets from the browser UI.
- A second execution/retry engine in JavaScript.
- Cloud accounts, sync, hosted SaaS or customer payload collection.
- Desktop packaging work (Phase 4).
- Unvalidated AI diagnosis or automatic replay.

## 8. Work log

### 8 December 2026 — investigation history recovery

- Separate an unavailable local investigation history from the legitimate empty-history state.
- Add a dedicated alert with a retry action and a matching unavailable state for recurring findings; do not render an empty list as though no reports exist when the storage request failed.
- Add Russian localization and UI regression assertions. The UI remains read-only and no history records, payloads or credentials are changed.
- This is a source/CI recovery improvement; manual screen-reader and browser acceptance remain open.

### 7 December 2026 — startup recovery guidance

- Replaced the generic startup-data failure banner with a bilingual recovery message and an explicit retry action when the local health or scenario-list request fails.
- Clear stale startup errors when the user retries or refreshes; expose error and status announcements through the appropriate live-region semantics.
- Kept history loading recovery separate, with its existing dedicated retry state.
- Added UI regression assertions for the startup recovery flow and Russian translation. This is a source/CI improvement, not a substitute for manual browser and assistive-technology acceptance.

### 7 December 2026 — investigation export and evidence references

- Corrected the browser Markdown export so the selected investigation playbook is appended only after the output buffer is initialized; the DOM playbook renderer remains in the interactive result view.
- Added finding-level evidence references to the browser investigation cards and Markdown export, bounded to 20 references per finding.
- Added Node-backed regression coverage for playbook questions/evidence/safe next steps, exported finding evidence references, and the Russian evidence-reference label.
- These changes improve investigation traceability but do not complete the manual browser, keyboard, screen-reader, touch, or saved-file acceptance gates.


### 7 December 2026 — investigation result clarity and Russian labels

- The investigation result now shows explicit empty states for findings, proof limitations, recommended next steps, and an empty unified timeline instead of silently omitting those sections.
- Localized investigation summary metrics, source-selection states, timeline metadata and the empty-state copy for Russian. Raw provider identifiers and evidence values remain intact.
- Added a Node-backed regression check for the actual Russian text-localization function and the rendered empty-state branches.
- This is a UI/code regression gate only. It does not complete the manual empty/loading/failure, screen-reader, keyboard-only, touch or report-download acceptance checks above.

### 7 December 2026 — browser report saves, recovery and narrow layout (partial)

- Environment: Windows 10 Pro build 19045; Google Chrome 158.0.8127.108; CSS viewports 390 × 844 and 320 × 700; assistive technology: none.
- In an isolated temporary scenarios/history/evidence workspace, saved a synthetic generic scenario. With its local receiver stopped, the UI reported that `127.0.0.1:52327` was not accepting connections and told the user to start the receiver and retry. After starting a local synthetic receiver, preflight reported it available and the run passed 1/1 with HTTP 200.
- From run `a887e52116f74e909ee14cdf9cb5f7ae`, the browser saved the HTML report (14,168 bytes) and JSON report (1,216 bytes); both files were inspected and parsed where applicable, then the exact temporary downloads were removed. The JUnit link did not produce a browser download event, and the browser download helper also timed out. Its endpoint returned HTTP 200 with `application/xml`, an attachment filename, and valid XML containing a `testsuite`; this does not prove Chrome saved the file. The report-download and keyboard-only acceptance items remain open.
- Measured Start, Tests and Runs at both viewport widths. Page scroll width matched the 305 px document width at 320 px and 375 px at 390 px; the expanded scenario form also fit at 320 px. The navigation row scrolls horizontally within its own container. Browser touch emulation and a real touch device were unavailable, so the responsive/touch item remains open.
- Fixed the mobile app grid's intrinsic minimum width with `minmax(0, 1fr)` and a zero minimum on the sidebar. Target UI tests passed (43 passed, 1 platform skip), Ruff passed, and `git diff --check` passed.
- Screen-reader announcements, broader empty/loading/investigation failure states, and touch interaction remain unverified. Keep all corresponding acceptance items unchecked.

### 7 December 2026 — keyboard first-run and command-palette pass (partial)

- Environment: Windows 10 Pro build 19045; Google Chrome 158.0.8127.108; HTML client viewport 2560 × 1313 CSS px; assistive technology: none.
- In a clean temporary scenarios/history/evidence workspace, used the keyboard to search the Russian command palette for `главная`, `создать сценарий` and `запуски`. Each search found the expected page/action; selecting a page moved focus to its heading.
- Created `HookStorm Keyboard Focus R5` from the generic template, previewed it, saved it and returned to the scenario selector. Preview moved focus to the YAML output. Preflight passed the scenario and local TCP checks without sending a webhook; focus returned to the preflight button. The first run completed 1/1 with HTTP 200, and focus returned to the Run button.
- History showed the run and delivery timeline. Keyboard navigation reached the HTML, JSON and JUnit report links. The JUnit link's browser download event did not complete in Chrome automation, so saved-file behavior is still unverified.
- For run `ae8bfb932a7e4d57a703b417f31079e7`, the three local report endpoints returned HTTP 200 with the expected MIME type, non-empty body and attachment filename; the JUnit response parsed as XML. Endpoint success does not confirm that Chrome saved a file.
- Also verified that adding an event by keyboard focuses its event-type field, and that dynamic event controls expose their labels and help text. Screen-reader announcements, failure/recovery, narrow/touch behavior and browser report saving remain open; the keyboard-only acceptance item stays unchecked because report saving was not confirmed.

### 7 December 2026 — Windows Chrome first-run workflow completed

- Environment: Windows 10 Pro build 19045; Google Chrome 158.0.8127.108; HTML client viewport 5120 × 2626 CSS px; assistive technology: none.
- Ran the UI from the release-readiness worktree with an empty temporary scenarios directory, a temporary SQLite history DB and evidence directory, plus the bundled loopback receiver on `127.0.0.1:8000`.
- Created a synthetic `invoice.created` scenario from the generic template, previewed the normalized YAML, saved it, and ran preflight. Scenario, local target, signature, verification and TCP checks passed; preflight confirmed it did not send a webhook.
- Ran the first test: 1/1 delivery succeeded with HTTP 200. The run appeared in history with its delivery timeline and HTML, JSON and JUnit report links. The three report endpoints returned HTTP 200 with matching MIME types and attachment filenames when fetched into the isolated temp directory.
- Chrome’s automated download event and direct-download helper both timed out, and no matching files appeared in the user Downloads folder. Browser saved-file behavior and blocked/failed-download feedback remain unverified; manual acceptance item 6 remains open. Keyboard-only, screen-reader, narrow-device/touch and investigation failure/recovery checks also remain open.

### 7 December 2026 — first-run browser smoke exposed a JavaScript parse error

- In the local Chromium first-run smoke, navigation and setup actions did not respond. The browser console reported `SyntaxError: Identifier 'playbook' has already been declared`, which stopped the inline application script before event handlers initialized.
- The investigation playbook and correlation graph DOM builders had been copied into `investigationMarkdown()` alongside the Markdown serializers. Moved the DOM builders into `renderInvestigation()` and kept Markdown export generation in its own function.
- Added a Node.js syntax check for the packaged inline browser script to the UI test suite (skipped where Node.js is unavailable).
- Repeated the first-run workflow after the fix; its environment and result are recorded above. The successful workflow completes only the first-run checklist item; report-file save behavior and the remaining hands-on checks stay open.

### 7 December 2026 — desktop report downloads

- Connected the Qt WebEngine download signal so desktop report links prompt for a save location, sanitize the suggested filename, and show completed, cancelled or interrupted status with retry guidance.
- Extended the Windows desktop smoke test to trigger a local download and require a non-empty saved file before it passes. The GitHub Windows desktop workflow must validate the Qt behavior; the current local Python environment does not include PySide6.


### 7 December 2026 — credential guidance localization regression

- CI exposed a mismatch between the English strings returned by the preflight guidance selector and the translation dictionary keys for signing-secret and verification-auth guidance.
- Updated the selector to return the revised guidance keys so Russian users receive the intended translated text rather than the English fallback.
- Strengthened the UI regression test to assert both selector keys and their bilingual guidance, including the updated Russian wording.
- The first CI attempt had 687 passing tests and one failing UI assertion across the Python matrix; webhook scenario tests passed. Re-run the full matrix on the corrected head before merging.


### 7 December 2026 — credential-specific preflight wording

- Refined signing-secret and verification-auth next steps so they cover both missing and malformed credentials/configuration without assuming that setting a variable or restarting the process is always the fix.
- Guidance remains generic and does not echo credential values or raw validation exceptions.
- Extended the UI regression test to assert the safer, more accurate English and Russian wording.


### 7 December 2026 — contextual preflight next steps

- Added check-specific next-step guidance to first-run preflight for invalid scenarios, receiver targets, URL query parameters, signing secrets, verification target/auth configuration and network reachability.
- Guidance is selected only from the stable preflight check label and status. It does not echo credential values, raw exceptions or infer an unverified root cause.
- Added matching Russian translations and responsive, visually grouped guidance within each preflight result.
- Added a UI regression test for supported check/status mappings, rendered guidance and bilingual safety wording.
- This is a focused preflight guidance increment, not completion of the broader first-run or manual accessibility acceptance gate.


### 6 December 2026 — baseline and implementation plan

- Inspected the current UI server, browser bundle, scenario schema, scaffold templates and UI/config/scaffold tests.
- Confirmed that scenario creation, multi-event editing, basic retry/signature/verification controls and local preflight already exist.
- Identified template integration, non-mutating preview, beginner/advanced progressive disclosure, YAML round-trip safety and first-run progress clarity as the next implementation gaps.
- Phase 1 is complete: all seven main-branch CI jobs and the webhook integration workflow passed on the merge commit. See [ROADMAP.md](ROADMAP.md) and [ROADMAP.ru.md](ROADMAP.ru.md).
- Phase 2 implementation is active. Individual slices will be marked complete only after implementation, tests and CI evidence.


### 6 December 2026 — beginner/advanced authoring pass

- Reduced the default builder path to the template, scenario name and event authoring controls.
- Grouped delivery ordering, duplicates, delay, timeout, concurrency, retries, signatures and receiver verification under a separate, collapsed Advanced options disclosure.
- Kept the controls in the same form and payload collection path; no scenario fields or execution behavior were removed.
- Added a UI regression assertion for the disclosure and retained controls.
- Next: raw YAML load/edit/validate/save-as with safe round-trip behavior, followed by progress timeline clarity.


### 6 December 2026 — safe YAML import/editor foundation

- Added bounded local YAML source loading for an existing scenario, rejecting symlinks and paths outside the configured directory through the existing scenario-path guard.
- Added non-mutating YAML import preview and copy-only save endpoints. Both use `yaml.safe_load()` and the canonical `validate_scenario()` validator; imports preserve supported advanced settings and reject unknown keys.
- Added a local browser editor with load, validate/preview and explicit confirmation before saving a new copy. Existing files are never overwritten.
- Added regression coverage for advanced-field preservation, non-mutating preview, unknown-key rejection, traversal attempts and request-size limits. Full CI evidence is pending.


### 7 December 2026 — live run progress

- Added an optional per-attempt callback to the Python runner. It emits only event identity, attempt number, elapsed time, HTTP status, latency, pass/retry/fail state, retry delay/source and stable error category.
- Added an in-memory progress snapshot to the loopback UI server and a read-only `GET /api/run-progress` endpoint. The existing synchronous `POST /api/runs` contract and run lock remain unchanged.
- The browser console polls progress while a run is active and renders the latest delivery attempts in a compact responsive timeline. Completed run details and history remain authoritative.
- Added runner tests for callback ordering and metadata allowlisting, plus an integration test that observes a retry attempt before the run completes. CI evidence is pending.


### 7 December 2026 — explicit YAML copy filename

- Added a filename field to the local YAML editor. Loading a source suggests a separate `-copy.yaml` name based on the selected file.
- The import endpoint accepts only a safe top-level filename with a `.yaml` or `.yml` suffix; path separators, invalid characters and unsupported suffixes are rejected.
- An explicitly chosen existing filename returns HTTP 409 and is never overwritten. Requests without a filename retain the previous automatic unique-name behavior for API compatibility.
- Added tests for custom names, collisions, and unsafe filename rejection. CI validation is pending.


### 7 December 2026 — accessibility, language state and responsive pass

- Added a consistent high-visibility \`:focus-visible\` treatment so keyboard users can identify the active control, including controls that previously suppressed their own outline.
- Exposed the active language on the language switch with \`aria-pressed\`; the existing language handler already updates the document language (\`html[lang]\`) and page title.
- Improved wrapping and spacing for header actions, panel headings, downloads and investigation controls at tablet/mobile widths, with a tighter small-screen layout.
- Added UI regression checks for document language updates, language-toggle state, focus styling, live status/alert regions and responsive breakpoints.
- This is a source-level accessibility regression gate; manual assistive-technology and real-device testing remains part of final acceptance.


### 7 December 2026 — accessibility and responsive acceptance pass

- PR #164 merged as `0684a10c2bcc97d90a49883b87b5fc56029b1b8d` after all seven CI jobs (including Windows/Python 3.12) and webhook integration passed on the PR head. A separate Windows desktop packaging workflow was not part of this PR's reported checks.
- Added visible keyboard focus, language-toggle state exposure, narrow-screen wrapping and source-level accessibility regression checks. Manual screen-reader and real-device checks remain outstanding.
- Main-branch CI and webhook integration were triggered after merge; their results are tracked before treating the merge as fully verified.

### 7 December 2026 — inline scenario validation feedback

- Added a field-error presentation layer for common builder validation failures (event status codes, JSON payload/headers/expectations, verification settings and scenario name).
- Inline errors set `aria-invalid`, extend `aria-describedby`, receive an assertive alert announcement and move focus to the relevant field. Editing the field clears its own error.
- The general scenario status region now switches between polite status and assertive alert semantics according to message type.
- Added UI source-contract regression coverage. Full behavior and CI validation are pending.


### 7 December 2026 — first-run lifecycle integration gate

- Added one end-to-end local API workflow test covering preview (and no file write), save, local receiver preflight, execution through the existing core runner, history lookup and sanitized HTML report export.
- The test uses the same loopback HTTP endpoints as the browser UI; it verifies the complete backend workflow without introducing a second runner or external browser dependency.
- The test also checks that a synthetic private payload marker does not appear in the exported report.
- This closes the missing *single-path integration* regression gap. It does not replace manual browser, keyboard, screen-reader or real-device acceptance.


### 7 December 2026 — inline validation feedback merged

- PR #165 merged to `main` as `6ab10ce3eb8b16a742681fcbae6910adf84727c9` after all seven CI jobs and webhook integration passed.
- Common scenario-builder validation failures now map to their relevant form fields, associate inline messages through `aria-describedby`, set `aria-invalid`, move focus to the field and announce errors assertively.
- Editing a field clears its inline error. Unmapped validation messages remain visible in the form-level error region rather than being assigned to a guessed field.


### 7 December 2026 — bilingual scenario authoring guidance

- Added short explanations for scenario names, event types, stable event IDs, expected HTTP responses, JSON payloads and optional response assertions.
- Applied the same guidance to the first event card and dynamically added event cards.
- Added matching Russian translations so the language toggle does not leave the new hints in English.
- Added a UI regression test for the six explanations, their translations and dynamically generated event cards.
- Advanced verification/retry guidance and manual usability review remain outstanding.


### 7 December 2026 — YAML preview freshness gate

- The YAML editor's save-as action is disabled until the current source and destination filename have passed the canonical preview endpoint.
- Editing either the YAML source or copy filename invalidates the previous preview and disables saving until validation is repeated.
- The preview snapshot is captured from the exact submitted request; edits made while a preview request is in flight cannot accidentally authorize a stale save.
- YAML editor errors are announced assertively, while informational and success messages remain polite. The freshness message is translated into Russian.
- Added a UI regression test for the save gate, snapshot comparison, invalidation and announcement contract.


### 7 December 2026 — advanced delivery and verification guidance

- Added plain-language explanations for retry attempts, retry delay, Retry-After behavior, concurrency and duplicate event identity.
- Explained timestamp offset as a way to test receiver clock-skew tolerance without exposing signing secrets.
- Clarified that receiver verification is a separate read-only GET, that expected JSON fields are evidence only for the test endpoint, and that credentials belong in process environment variables.
- Added matching Russian translations and UI regression coverage for the new guidance.


### 7 December 2026 — receiver verification failure guidance

- Added deterministic, conservative next-step guidance to completed run details when read-only receiver-state verification fails.
- Guidance distinguishes authentication rejection, missing route, rate limiting, server errors, timeout/connection errors, unexpected HTTP status and JSON state mismatch.
- Suggestions are derived only from the verification result's status and existing safe error classification; no root cause or delivery guarantee is inferred.
- Added matching Russian translations and UI regression coverage. No runner, network, schema or verification semantics changed.


### 7 December 2026 — first-run and release-readiness documentation

- Reordered both READMEs so source installation and the one-command quickstart appear before the feature inventory. Added Windows PowerShell and macOS/Linux command paths, described the report and starter YAML users receive, and clarified that PyPI is not enabled and the published GitHub pre-release trails the current source version.
- Reworked English and Russian onboarding around install → quickstart → inspect result. Kept receiver testing and the browser console optional, and moved MCP investigation and saved-report comparison into advanced steps.
- Made commit-then-drop the primary product demo; kept signature evidence and MCP investigation as an optional advanced walkthrough. Updated the launch asset plan to match.
- A Windows command-line smoke run exposed console encoding failures in the PASS/FAIL summary. Replaced Unicode status glyphs and decorative separators with portable text, then verified the commit-then-drop scenario from PowerShell with a temporary history database and report outside the repository: 1/1 delivery passed, 2 attempts, and receiver-state verification passed.
- Inspected the local console start page and expanded first-run guide in Chrome on Windows at the default desktop viewport. Confirmed the setup card is initially 0/3 and explicitly says preflight validates configuration and opens a local TCP connection without sending a webhook.
- This was a partial UI inspection only. The full template → preflight → preview → save → run workflow, keyboard-only use, screen-reader announcements, narrow-screen/touch behavior, and report download/reopen flow were not exercised. All manual first-run acceptance items above remain unchecked.

### 8 December 2026 — redact local history storage failures from browser API

- Run-history, investigation-history and recurring-findings reads now return stable, actionable storage-error messages instead of raw `HistoryError` strings.
- Applied the same boundary to investigation lookup, investigation persistence/comparison and run-history persistence failures; full exceptions stay in the local HookStorm terminal log.
- Added regression coverage for the three history GET routes, run-history save failure and investigation comparison failure. Tests assert that synthetic private database paths and SQLite diagnostics are not returned to the browser.
- When run-history persistence fails after delivery execution, the UI explicitly tells the user to inspect receiver state before retrying, because the receiver may already have processed the webhook.
- No database schema or execution semantics changed. CI validation is pending.

### 9 December 2026 — distinguish missing history records from storage failures

- Saved investigation and run detail endpoints now preserve a clear `404` for absent records while returning stable, actionable `500` responses for SQLite/read/corruption failures.
- Report downloads use the same distinction: a missing run remains `404`; an unavailable or unreadable local history database returns a safe report-generation error instead of masquerading as a missing report.
- Detailed storage exceptions remain in the local terminal log only. Invalid investigation IDs retain the existing not-found response, while genuine storage failures are distinguished and safely redacted.
- Added Russian translations for the new investigation/report recovery messages. Regression tests cover all three GET routes, both missing-record and storage-failure paths, invalid investigation IDs, and assert that synthetic private filesystem paths do not reach the browser.
- This improves deterministic recovery feedback but does not replace manual cross-browser download acceptance.


### 18 December 2026 — isolated Chromium interaction gate

- Added an optional `browser-test` dependency extra and a separate main-branch Chromium workflow. The normal runtime, development extra and cross-platform package matrix do not acquire a browser binary or Playwright dependency.
- Added real-browser tests for keyboard navigation, command-palette recovery, language toggle state, accessible navigation/form labels, empty scenario/history recovery, non-mutating template preview, scenario save, and horizontal overflow at 320, 375, 390, 560, 620 and 900 CSS px.
- Tests use the actual packaged local UI server on an ephemeral loopback port with temporary scenario, history and evidence directories. No external receiver, provider, credentials or hosted service is contacted.
- The automated suite is intentionally not recorded as manual acceptance: screen-reader quality, physical touch behavior and report-download behavior across operating systems remain open.
- CI status: **CI verified** on exact main SHA `2e1a173dd0248bf944aa344909be9afb881fba7e`: [full CI run 50207066731](https://github.com/blvxx/HookStorm/actions/runs/50207066731) and [Chromium browser run 50207066733](https://github.com/blvxx/HookStorm/actions/runs/50207066733) completed successfully; the browser gate passed all 4 tests. This remains automated coverage only. Manual screen-reader, physical touch and cross-OS download acceptance remain open.


### 18 December 2026 — native report-save browser coverage

- Added progressive enhancement for the File System Access API: Chromium-based browsers that support it can save HTML, JSON and JUnit reports through the native Save dialog; browsers and embedded desktop views without it retain the blob/object-URL fallback.
- The picker is requested synchronously from the original user click, before the report fetch. Cancellation stops the operation without an unnecessary request. The report is reported as saved only after the writable stream closes successfully; failed writes attempt an abort and display a sanitized error.
- Added deterministic Chromium interaction coverage for transient user activation, picker-before-fetch ordering, filename/MIME filters, complete report bytes, cancellation without fetch, failed-write abort/redaction, and the actual browser download fallback.
- The browser suite uses a test double for the File System Access API. It does not open a real operating-system Save dialog and does not close manual acceptance for real downloads, embedded Windows Desktop behavior, keyboard-only use, screen readers, physical touch devices or cross-OS acceptance.
- CI validation for this increment is pending on the updated main branch.


### 19 December 2026 — managed local demo receiver (integrated on main)

- Added a one-click built-in demo receiver that binds only to IPv4 loopback on an ephemeral port and handles synthetic webhook requests.
- Added status/start/stop local UI endpoints guarded by the existing Host/Origin/request-token checks. The receiver exposes only a read-only count of processed synthetic event IDs.
- Stopping the receiver is serialized with run admission, and closing the local UI also stops the receiver. Tests cover start → preflight → run → state → stop, UI shutdown cleanup and the stop/new-run race.
- Scenario Builder now creates a numbered copy when a generated name already exists rather than failing with a conflict; the source scenario is never overwritten.
- This improves the first-run local demo, but does not close keyboard/screen-reader, physical touch, narrow-screen or manual browser/desktop acceptance.

### 20 December 2026 — managed receiver lifecycle regression coverage

- Added regression coverage for idempotent receiver start/stop, cleanup when the receiver worker thread cannot start, and recovery after the serving thread exits unexpectedly.
- The tests use the temporary loopback UI fixture and never contact external webhook targets. The receiver continues to bind only to IPv4 loopback on an ephemeral port and expose only synthetic aggregate state.
- Code/test commits: [`3d59b57`](https://github.com/blvxx/HookStorm/commit/3d59b5797716246251a1693e4a4091c920e2387c) and lint correction [`4ea968c`](https://github.com/blvxx/HookStorm/commit/4ea968c8f16ec8c3e1ef5a849c4e1083527b58d4).
- Chromium UI workflow [50630832827](https://github.com/blvxx/HookStorm/actions/runs/50630832827) passed all 9 tests. At the time of this note, the full CI [50630832885](https://github.com/blvxx/HookStorm/actions/runs/50630832885) was completing the macOS wheel/sdist smoke test after all platform pytest suites and MCP tests had passed. Windows Desktop Build [50630832867](https://github.com/blvxx/HookStorm/actions/runs/50630832867) had passed its desktop lifecycle/package smoke tests and was building the self-contained application.
- Manual first-run, screen-reader, physical-touch and actual report-save acceptance remain open. A CI artifact is not a public release or clean-machine acceptance.

