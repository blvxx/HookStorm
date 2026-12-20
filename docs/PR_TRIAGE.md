# Open pull-request triage

**Audit date:** 2026-12-20  
**Baseline reviewed:** `main` at `4ea968c8f16ec8c3e1ef5a849c4e1083527b58d4` (20 December 2026; code and workflow status rechecked).  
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
| [#272](https://github.com/blvxx/HookStorm/pull/272) | Closed without merging the feature branch | The desktop lifecycle change was reviewed and ported to main in commit [`3b8df13`](https://github.com/blvxx/HookStorm/commit/3b8df1374f1abd259cd5223bb1e196b1a8b2c7b8). The branch itself was not merged. |
| [#276](https://github.com/blvxx/HookStorm/pull/276) | Closed without merging the feature branch | The unique managed loopback receiver implementation was ported to main in commit [`48cad19`](https://github.com/blvxx/HookStorm/commit/48cad19a925d06511a592f33da543e0029162073); lifecycle regression coverage was extended in [`3d59b57`](https://github.com/blvxx/HookStorm/commit/3d59b5797716246251a1693e4a4091c920e2387c). The branch itself was not merged. |

The three Dependabot branches were closed by GitHub after their equivalent updates landed directly in main.

## Still open

| PR | Current decision | Required next step |
|---|---|---|
| [#111 — run history and replay UI](https://github.com/blvxx/HookStorm/pull/111) | Keep as the parent feature stream; draft; 29 commits; base `main`; merge state `dirty`. Head `230a9c8` was last committed **2 Dec 18:34 UTC**. | PR-head CI, Windows Desktop Build and Webhook scenarios passed (`46941855081`, `46941855198`, `46941855297`), but GitHub still reports conflicts with current `main`. Rebase and resolve the reviewed delta before any merge. #113 remains stacked on this branch. |
| [#113 — delivery investigation from run history](https://github.com/blvxx/HookStorm/pull/113) | Keep stacked on #111; draft; 20 commits; base `feature/stage-4-runs`; merge state `unstable`. Head `193f07c` was last committed **3 Dec 16:57 UTC**. | Latest PR-head CI failed (`47156743473`). Do not merge independently. Stabilise #111 first, then rebase #113 onto the updated parent and rerun tests. |
| [#270 — shared AI development context kit](https://github.com/blvxx/HookStorm/pull/270) | Keep for focused review; draft; 1 commit; base `main`; merge state `clean`. Head `25adb16` is unchanged since 11 Dec. | PR-head CI passed (`48689030884`). Compare every proposed instruction change with current `AGENTS.md`, Copilot, Cursor, Claude, Gemini and Windsurf guidance. Port only still-useful project-specific guidance; do not merge merely because the branch is clean. |
| [#271 — unified onboarding and development checks](https://github.com/blvxx/HookStorm/pull/271) | Keep as the single onboarding stream; draft; 23 commits; base `main`; merge state `dirty`. Head `de1f4ee` is unchanged since 11 Dec. | CI, Windows Desktop Build and Webhook scenarios passed (`48691516346`, `48691516345`, `48691516395`), but the branch still conflicts with `main`. Rebase first, then rerun the full matrix and complete manual keyboard, screen-reader, narrow viewport and touch acceptance. |
| [#274 — local data backup and restore](https://github.com/blvxx/HookStorm/pull/274) | Keep; not merge-ready; draft; 8 commits; base `feat/desktop-server-lifecycle`; clean only relative to that base. Head `a787c14` is unchanged since 11 Dec. | PR-head CI passed (`48699759534`), but this is not a main-ready branch. Resolve/review the desktop lifecycle parent before any port or rebase. Then rerun CI and complete manual Windows create/verify/restore/rollback acceptance. Backups are unencrypted and may contain private evidence. |

## 20 December current-head verification

The five open PRs above were rechecked against their actual head SHAs and base branches on 20 December. A green check on a PR head does not establish that it is mergeable against current main. In particular, #111 and #271 remain dirty, #113 is a dependent branch with a failing CI run, #274 still targets a feature branch, and #270 is clean but remains a draft. PRs #272 and #276 are closed without merging; their unique accepted implementation deltas are present in main as recorded in the closed/superseded table.

The stale-PR health check uses the latest head commit rather than trusting a recently touched `updated_at` field. #111's current head commit is from 2 December; #113's is from 3 December. The Engineering Board label sync changed PR metadata on 20 December but did not add code commits. No PR was merged, closed, retargeted or rebased during this review.

## Recent main changes associated with triage

- `48cad19a925d06511a592f33da543e0029162073` ported the managed loopback demo receiver implementation from the closed #276 branch.
- `3b8df1374f1abd259cd5223bb1e196b1a8b2c7b8` ported desktop server lifecycle supervision from the closed #272 branch.
- `3d59b5797716246251a1693e4a4091c920e2387c` added receiver idempotency, startup-failure cleanup and unexpected-worker-exit recovery tests.
- `4ea968c8f16ec8c3e1ef5a849c4e1083527b58d4` corrected the lint issue in that test addition.
- Full CI for `4ea968c` is tracked in [run 50630832885](https://github.com/blvxx/HookStorm/actions/runs/50630832885); the browser workflow passed 9/9 tests in [run 50630832827](https://github.com/blvxx/HookStorm/actions/runs/50630832827), and the Windows Desktop Build remains tracked in [run 50630832867](https://github.com/blvxx/HookStorm/actions/runs/50630832867).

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
