# HookStorm — development plan

**Plan date:** 20 December 2026  
**Authority:** `docs/ROADMAP.md` remains the canonical roadmap. This document turns its active priorities into an execution checklist; it does not change phase order or commercial/licensing gates.

## P0 — finish Phase 2 guided local workflow

- [x] Beginner-first Scenario Builder and built-in scenario templates.
- [x] Bilingual English/Russian local browser UI and contextual validation guidance.
- [x] YAML source editing with canonical validation, preview-before-save and separate-copy behavior.
- [x] Local run progress, history and sanitized HTML/JSON/JUnit report export.
- [x] Native browser report-save picker with cancellation handling and blob-download fallback.
- [x] Regression coverage for picker-before-fetch ordering, stream write/close/abort, cancellation and fallback.
- [x] Chromium browser workflow passes 9/9 tests on code revision `4ea968c` (run [50630832827](https://github.com/blvxx/HookStorm/actions/runs/50630832827)).
- [ ] Record first-run acceptance from a new user on a clean profile: quickstart, scenario selection, preflight, execution, history and report export.
- [ ] Complete keyboard-only and screen-reader acceptance for the full guided workflow.
- [ ] Verify narrow layouts and actual touch-device behavior.
- [ ] Verify report saving in real supported browsers/embedded desktop views, including cancellation, denied permissions and fallback behavior; record browser/OS versions and results.

**Exit:** automated tests remain green and the manual acceptance record covers first run, accessibility, responsive layout and file saving. CI alone does not close this gate.

## P1 — managed local demo receiver lifecycle

- [x] Port the reviewed managed loopback receiver implementation from the now-closed PR #276 into `main` (implementation commit [48cad19](https://github.com/blvxx/HookStorm/commit/48cad19a925d06511a592f33da543e0029162073)).
- [x] Keep receiver lifecycle operations in the Python service layer; the UI only calls guarded local API endpoints. Start/stop is serialized with run admission, and UI shutdown closes the receiver.
- [x] Add regression coverage for idempotent start/stop, thread-start failure cleanup and recovery after an unexpected worker exit (test commit [3d59b57](https://github.com/blvxx/HookStorm/commit/3d59b5797716246251a1693e4a4091c920e2387c); lint correction [4ea968c](https://github.com/blvxx/HookStorm/commit/4ea968c8f16ec8c3e1ef5a849c4e1083527b58d4)).
- [x] Keep receiver output synthetic and bounded; the receiver exposes only aggregate synthetic event counts, not arbitrary command output or private filesystem paths.
- [ ] Complete manual browser checks for first-run recovery and receiver controls on supported browsers and an embedded desktop view.

**Exit:** automated lifecycle and security checks pass; the remaining manual browser/desktop acceptance is recorded separately and is not inferred from CI.

## P2 — desktop lifecycle and distribution gate

- [x] Port and verify the desktop server lifecycle change from the now-closed PR #272 (main commit [3b8df13](https://github.com/blvxx/HookStorm/commit/3b8df1374f1abd259cd5223bb1e196b1a8b2c7b8)); automated tests cover supervised shutdown, timeouts, restart and listener recovery.
- [ ] Review PR #274 separately; it still targets `feat/desktop-server-lifecycle`, not `main`. Do not merge it as a standalone snapshot; rebase/port only after reviewing backup/restore and rollback invariants.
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

- Main code revision: `4ea968c8f16ec8c3e1ef5a849c4e1083527b58d4`.
- Chromium browser UI: [run 50630832827](https://github.com/blvxx/HookStorm/actions/runs/50630832827), 9/9 tests passed.
- Full CI: [run 50630832885](https://github.com/blvxx/HookStorm/actions/runs/50630832885). All six platform/Python test matrix jobs and the MCP job passed; artifact upload/download compatibility passed. At the time of this document update, the macOS and Windows wheel/sdist smoke-test steps were still completing.
- Windows Desktop Build: [run 50630832867](https://github.com/blvxx/HookStorm/actions/runs/50630832867). Lifecycle/package smoke tests passed and the self-contained desktop build was still running. A completed build is not clean-machine acceptance or legal clearance.
