# Open pull-request triage

**Audit date:** 2026-12-19  
**Baseline reviewed:** `main` at `9431ed9fc0a5ceaf656a7dbd5d12e75bdce5da92` (subsequent change only records the #267 supersession decision)  
**Scope:** public pull requests in this repository only. This is a review and decision record, not permission to bypass required checks or manual acceptance.

## Operating rules

- Keep one active implementation stream for each feature. Close older branches only when a newer PR demonstrably contains their work.
- Do not merge a branch that is substantially behind or diverged from current `main`; rebase or port the minimum reviewed change first.
- Every release-sensitive change must pass the full CI matrix on the exact candidate SHA.
- A successful automated test is not a substitute for the recorded manual Windows, keyboard, screen-reader, mobile, or restore/rollback acceptance gates.
- Do not publish to PyPI, deploy Pages, or replace user data merely to smoke-test a workflow. Use a scoped test artifact or an explicit owner-approved release operation.
- Keep this document current when a PR is closed, rebased, ported, or superseded.

## Closed or superseded

| PR | Disposition | Evidence / result |
|---|---|---|
| [#44](https://github.com/blvxx/HookStorm/pull/44) | Closed as obsolete umbrella branch | 348 commits ahead / 353 behind, 80 files and a very large divergent diff. No safe whole-branch merge. |
| [#88](https://github.com/blvxx/HookStorm/pull/88) | Closed after extracting the useful regression test | The SQLite recovery test was ported to `tests/test_history.py` in commit `c3325f6bb2753c8d8647d3f1d7472f490877efef`. The branch's publishing guide was stale; current `docs/pypi-publishing.md` is authoritative. |
| [#265](https://github.com/blvxx/HookStorm/pull/265) | Closed after porting its unique manual Windows acceptance checklist | Updated checklist now lives in `docs/MANUAL_WINDOWS_ACCEPTANCE.md` at `ab7626ccaf8febda205110e324ea45cad8e93a7d`, with refreshed 19 Dec build run `50464704907`, artifact ID `17300776372`, ZIP digest and installer SHA. Manual owner acceptance remains open. |
| [#110](https://github.com/blvxx/HookStorm/pull/110) | Closed as superseded by #111 | #111 is 11 commits ahead of #110's head and has the same changed-file set for the scenario-library/editor stream. |
| [#266](https://github.com/blvxx/HookStorm/pull/266) | Closed as superseded by #271 | #271 is the consolidated onboarding stream and explicitly carries #266's safe demo, beginner guide, and FAQ. |
| [#267](https://github.com/blvxx/HookStorm/pull/267) | Closed as superseded by #271 after file comparison | #271 retains the safe-demo API, Run safe demo, Beginner guide, FAQ, Russian onboarding, and Windows typography; it adds consolidated English/Russian onboarding, responsive layout and additional tests. #267 was not merged independently. |
| [#114](https://github.com/blvxx/HookStorm/pull/114) | Closed as replaced by main | Cache restore is pinned to v6.1.0 in main. |
| [#115](https://github.com/blvxx/HookStorm/pull/115) | Closed as replaced by main | Release artifact download is pinned to v8.0.2 in main. |
| [#116](https://github.com/blvxx/HookStorm/pull/116) | Closed as replaced by main | Cache save is pinned to v6.1.0 in main. |
| [#268](https://github.com/blvxx/HookStorm/pull/268) | Closed after direct main update | `actions/deploy-pages` v5.0.1 is pinned in main; Pages build/artifact smoke passed in run `50495623924`. Actual deploy remains manual and was intentionally skipped on push. |
| [#269](https://github.com/blvxx/HookStorm/pull/269) | Closed after direct main update | `actions/upload-pages-artifact` v5.0.0 (latest upstream release) is pinned in main; build and artifact upload passed in run `50495623924`. Actual deploy remains manual. |

The three Dependabot branches were closed by GitHub after their equivalent updates landed directly in main.

## Still open

| PR | Current decision | Required next step |
|---|---|---|
| [#111 — run history and replay UI](https://github.com/blvxx/HookStorm/pull/111) | Keep as the parent feature stream; draft | Rebase on current main, resolve UI/history conflicts, run full CI and browser tests. #113 is stacked on this branch. |
| [#113 — delivery investigation from run history](https://github.com/blvxx/HookStorm/pull/113) | Keep stacked on #111; draft | Do not merge independently. First stabilise #111, then rebase #113 onto the updated parent and re-run tests. |
| [#270 — shared AI development context kit](https://github.com/blvxx/HookStorm/pull/270) | Keep for focused review; draft | Its baseline refers to main at 7 December and its current-task note is dated 11 December. Refresh against current AGENTS.md, Copilot, Cursor, Claude, Gemini and Windsurf instructions. Port only still-useful project-specific guidance or close as duplicated. |
| [#271 — unified onboarding and development checks](https://github.com/blvxx/HookStorm/pull/271) | Keep as the single onboarding stream; draft | Rebase on current main, run the full Python/platform matrix plus browser tests, and complete the separate manual keyboard, screen-reader, narrow viewport and touch acceptance gate. |
| [#274 — local data backup and restore](https://github.com/blvxx/HookStorm/pull/274) | Keep; not merge-ready; draft | Its base is `feat/desktop-server-lifecycle`, not main. Resolve/port that parent lifecycle work first. Then run CI and complete manual Windows create/verify/restore/rollback acceptance. Backups are unencrypted and may contain private evidence. |

## Recent main changes associated with triage

- `8d05c73d8f2e380bbbb6666798712b904dfef979` upgraded cache and download-artifact actions and added an artifact upload/download smoke test.
- `c3325f6bb2753c8d8647d3f1d7472f490877efef` added a regression test that verifies missing SQLite history tables are recreated without losing prior runs.
- `291fbc432cd3733f3c82d50ece91c3582939f424` updated the release-workflow test expectation to the v8.0.2 download-artifact pin. CI for this commit must be checked before declaring the update complete.

## Action-version policy

- `actions/cache`: v6.1.0 — pinned in main.
- `actions/download-artifact`: v8.0.2 — pinned in main.
- `actions/upload-artifact`: v7.0.2 — pinned in main.
- `actions/deploy-pages`: v5.0.1 — pinned in main at `368f82528645a54fb793d4d04e342629a3f51346`.
- `actions/upload-pages-artifact`: v5.0.0 — pinned in main at `fc324d3547104276b827a68afc52ff2a11cc49c9`; this is the current upstream latest, not v5.0.1.

The Pages build and artifact upload are now exercised by a push-triggered smoke path. The deploy job runs only for an explicit `workflow_dispatch`; the 19 Dec push test passed build/artifact upload and intentionally skipped deployment. Do not publish the demo without an explicit owner decision.

## Resume sequence

1. Confirm full CI and browser tests pass on the newest main SHA after the action-pin test update.
2. Close or update #114–#116 only after confirming their equivalent changes remain present in main.
3. Rebase #271 first; decide whether #267 has any unique work after comparison.
4. Rebase #111, then #113 in dependency order.
5. Complete the manual owner-led Windows acceptance using `docs/MANUAL_WINDOWS_ACCEPTANCE.md` and record results.
6. Rebase and validate #274 only after its desktop-server-lifecycle base is resolved.
7. Keep Pages deployment owner-triggered; before publishing, run `workflow_dispatch` and verify the resulting public deployment.
8. Refresh or close #270 after comparing its AI context with the current root instructions.
