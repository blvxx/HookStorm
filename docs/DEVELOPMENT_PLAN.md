# HookStorm — development plan

**Plan date:** 19 December 2026  
**Authority:** `docs/ROADMAP.md` remains the canonical roadmap. This document turns its active priorities into an execution checklist; it does not change phase order or commercial/licensing gates.

## P0 — finish Phase 2 guided local workflow

- [x] Beginner-first Scenario Builder and built-in scenario templates.
- [x] Bilingual English/Russian local browser UI and contextual validation guidance.
- [x] YAML source editing with canonical validation, preview-before-save and separate-copy behavior.
- [x] Local run progress, history and sanitized HTML/JSON/JUnit report export.
- [x] Native browser report-save picker with cancellation handling and blob-download fallback.
- [x] Regression coverage for picker-before-fetch ordering, stream write/close/abort, cancellation and fallback.
- [x] Chromium browser workflow passes 9/9 tests on current main code revision `66d37d1`.
- [ ] Record first-run acceptance from a new user on a clean profile: quickstart, scenario selection, preflight, execution, history and report export.
- [ ] Complete keyboard-only and screen-reader acceptance for the full guided workflow.
- [ ] Verify narrow layouts and actual touch-device behavior.
- [ ] Verify report saving in real supported browsers/embedded desktop views, including cancellation, denied permissions and fallback behavior; record browser/OS versions and results.

**Exit:** automated tests remain green and the manual acceptance record covers first run, accessibility, responsive layout and file saving. CI alone does not close this gate.

## P1 — review the managed local demo receiver

- [ ] Review PR #276 against current main, especially process ownership, serialized start/stop, port binding, cleanup, crash recovery and admission of new runs.
- [ ] Keep receiver lifecycle operations in the Python service layer; browser JavaScript must not launch arbitrary processes or bypass target safety.
- [ ] Add regression tests for double-start, stop-during-run, startup failure, port conflict, unexpected process exit and cleanup after cancellation.
- [ ] Verify receiver output is synthetic and bounded; do not expose raw private filesystem paths or arbitrary command output in the UI.
- [ ] Rebase or port only the reviewed, unique delta directly into main after all checks pass.

**Exit:** receiver lifecycle is deterministic, loopback-only, bounded and covered by automated plus manual browser checks.

## P2 — desktop lifecycle and distribution gate

- [ ] Review PR #272's desktop server lifecycle changes against current main; inspect process supervision, shutdown timeouts, window-close behavior, orphan listeners and error recovery.
- [ ] Review PR #274 separately; it depends on the desktop lifecycle branch and must not be merged as a standalone snapshot without rebasing and validating its backup/restore invariants.
- [ ] Complete a clean Windows install, upgrade and uninstall smoke test on a fresh user profile.
- [ ] Confirm user scenarios, evidence and SQLite history remain intact after upgrade/uninstall unless the user explicitly requests removal.
- [ ] Produce reproducible build provenance, an SBOM with stated coverage limits, and a dependency/component map.
- [ ] Resolve Qt/PySide6/WebEngine/Chromium notice and licensing obligations, OpenSSL/CPython notices, and the Inno Setup CI/production-use terms in `docs/LICENSING_AUDIT.md`.
- [ ] Choose and substantiate a permitted Qt distribution route before any proprietary or paid distribution.
- [ ] Add signing/notarization only after the rights and clean-install gates are resolved.

**Exit:** clean-machine install/upgrade/uninstall works; process lifecycle and user-data retention are verified; rights and notices are evidenced. A green build alone is not distribution approval.

## P3 — strengthen quality and compatibility

- [ ] Maintain fixtures for every signature format, malformed YAML, duplicate keys and backward-compatible scenario behavior.
- [ ] Add migration tests for existing SQLite history and interrupted/partial runs.
- [ ] Benchmark bounded concurrency and large-but-valid scenarios with repeatable fixtures.
- [ ] Continue testing report redaction, receiver evidence provenance and identity correlation.
- [ ] Preserve Python 3.11–3.14, Windows/macOS, browser and wheel/sdist smoke checks.
- [ ] Keep optional dependencies out of the core install unless the feature requires them.

**Exit:** documented compatibility boundaries, regression coverage and green CI on the exact commit.

## P4 — independent user validation

- [ ] Run structured hands-on sessions with Python backend developers and teams that own webhook receivers.
- [ ] Record installation and first-run friction separately from feature requests.
- [ ] Measure whether users add scenarios to CI or pre-release workflows and return to the tool.
- [ ] Record failures and non-adoption reasons; do not convert interest or positive comments into adoption claims.
- [ ] Prioritize only after evidence from repeated use.

**Exit:** reproducible user-validation notes, explicit limitations and a reasoned continue/stop decision.

## Explicit non-goals until the roadmap gates pass

No hosted SaaS, cloud sync, customer accounts, telemetry, payment integration, production replay service, PyPI publication, proprietary code split or external marketing activity is authorized by this plan. See `docs/ROADMAP.md`, `docs/COMMERCIAL_EXECUTION_PLAN.md` and `docs/LICENSING_AUDIT.md`.

## Verification snapshot

- Main code revision: `66d37d1de9bef26f2e7ad7894362c69a62307f7f`.
- Full CI on that revision: [run 50330400415](https://github.com/blvxx/HookStorm/actions/runs/50330400415), all seven jobs passed.
- Browser UI: [run 50330400456](https://github.com/blvxx/HookStorm/actions/runs/50330400456), 9/9 tests passed.
- Windows Desktop Build passed on immediately preceding code revision `5bc0d630`: [run 50328868516](https://github.com/blvxx/HookStorm/actions/runs/50328868516). This is build evidence, not clean-machine acceptance or legal clearance.
