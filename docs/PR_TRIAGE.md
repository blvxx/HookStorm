# Open pull-request triage

**Audit date:** 2026-12-22  
**Comparison basis:** runtime/source baseline `57bd5c1c38c9fe113c0dbb232edb73064889d160`; current main is `d91798dd16b8a90dc5d59c6ea66d4b7d99282ff1`. Runtime code has not changed since that source baseline; subsequent commits update triage/acceptance documentation and the CI artifact-roundtrip workflow. PR distances below were rechecked against current main on 22 December 2026.  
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

All five open PRs remain drafts. No PR was merged, closed, retargeted or rebased during this review.

| PR | Current decision | Evidence on 22 Dec 2026 | Required next step |
|---|---|---|---|
| [#111 — run history and replay UI](https://github.com/blvxx/HookStorm/pull/111) | Keep as the parent feature stream; do not merge yet. | Head `230a9c8`, base `main`; 29 commits ahead and 218 behind current main (diverged). PR CI, Windows Desktop Build and Webhook scenarios passed (`46941855081`, `46941855198`, `46941855297`). Changed files include a large `src/hookstorm/ui.py` delta (996 lines changed). | Rebase/port the smallest reviewed UI and test delta onto current main. Resolve conflicts, run the full current-main matrix and browser tests, then review the complete diff. #113 remains dependent on this stream. |
| [#113 — delivery investigation from run history](https://github.com/blvxx/HookStorm/pull/113) | Keep stacked on #111; not independently mergeable. | Head `193f07c`, base `feature/stage-4-runs` at #111 head `230a9c8`; 20 commits ahead, 0 behind its base. Latest PR-head CI failed (`47156743473`). | First stabilize #111. Then rebase #113 onto the updated parent, inspect its timeline/evidence diff and rerun the full PR checks. |
| [#270 — shared AI development context kit](https://github.com/blvxx/HookStorm/pull/270) | Keep for focused documentation review; no runtime changes. | Head `25adb16`, base `main`; 1 commit ahead and 71 behind current main. PR CI passed (`48689030884`). Nine files change/add across Cursor, Copilot, Claude, Gemini, Windsurf and `docs/ai/`. | Compare each instruction with current `AGENTS.md` and active roadmap. Refresh references to superseded PRs #266/#267 before porting or rebasing. Merge only the still-useful guidance. |
| [#271 — unified onboarding and development checks](https://github.com/blvxx/HookStorm/pull/271) | Keep as the single onboarding implementation stream. | Head `de1f4ee`, base `main`; 23 commits ahead and 71 behind current main. CI, Windows Desktop Build and Webhook scenarios passed (`48691516346`, `48691516345`, `48691516395`). It consolidates the intent of closed PRs #266 and #267. | Rebase onto current main, check that safe demo and onboarding work is still unique, rerun the full matrix, then complete keyboard-only, screen-reader, narrow viewport and touch acceptance. |
| [#274 — local data backup and restore](https://github.com/blvxx/HookStorm/pull/274) | Keep, but do not merge against its current feature-branch base. | Head `a787c14`, base `feat/desktop-server-lifecycle`; 8 commits ahead and 1 behind that base, CI passed (`48699759534`). Its current diff adds the backup/restore module, tests and desktop actions. The base branch is from closed PR #272 and is itself 5 commits ahead / 71 behind current main. The lifecycle `desktop.py` and `tests/test_desktop.py` files on that base are byte-for-byte identical to current main, but #274's head adds further desktop changes. | Port/rebase the backup delta onto current main and review the combined desktop diff; do not simply change the PR base to main. Run full CI and perform manual Windows create/verify/restore/rollback acceptance. Backups remain unencrypted and may contain private evidence. |

## HookStorm duplicate branch refs

The 275-branch inventory was paged in full on 22 December. Four pairs have identical tip SHAs; in each pair keep the first branch and consider only the second for deletion:

| Keep | Deletion candidate | Shared tip SHA |
|---|---|---|
| `feat/baseline-config-fingerprints` | `feat/baseline-config-fingerprints-after-pr19` | `cfa244fd4ef31a990ba26fbfe55d7effa5de9ce6` |
| `feat/first-public-alpha-release` | `feat/first-public-alpha-release-after-pr20` | `7bdf6ca9389606177f32713e1db74adb0a137f57` |
| `feat/secure-remote-transport-and-response-caps` | `feat/secure-remote-transport-after-alpha` | `07e1a7cc1b1fc2f898dc20eab19c844260aaca0b` |
| `phase-3/evidence-correlation-graph-final` | `phase-3/evidence-correlation-graph-ci` | `b22375cbbdae928f268bd3143c2091988683fa33` |

None of the four deletion candidates is a head or base branch of the five open PRs. All five PR head/base refs are explicitly preserved. Identical tips make these four duplicate refs redundant, but the deletion operation has **not** been executed: the connected browser automation wallet was negative at the time of this audit and the GitHub connector exposes no delete-ref action. Do not substitute a forced ref update or delete any other branch as part of this cleanup.

The remaining non-main branches are not classified as garbage by name or age. Many contain unique commits, and some are used as feature bases. Do not mass-delete them; compare each with current main and the full open-PR head/base set first.

## 22 December current-head verification

The five open PRs above were rechecked against their actual head SHAs and base branches on 22 December. A green check on a PR head does not establish that it is mergeable against current main. Current main is `d91798dd16b8a90dc5d59c6ea66d4b7d99282ff1`; runtime-source baseline remains `57bd5c1c38c9fe113c0dbb232edb73064889d160`. Subsequent changes were triage/acceptance documentation and a CI-only artifact round-trip job split. In particular, #111 and #271 remain dirty, #113 is a dependent branch with a failing CI run, #274 still targets a feature branch, and #270 is clean but remains a draft. PRs #272 and #276 are closed without merging; their unique accepted implementation deltas are present in main as recorded in the closed/superseded table.

The stale-PR health check uses the latest head commit rather than trusting a recently touched `updated_at` field. The PR heads have not advanced since the earlier review. #111's current head commit is from 2 December; #113's is from 3 December. The Engineering Board label sync changed PR metadata on 20 December but did not add code commits. No PR was merged, closed, retargeted or rebased during this review.

## Recent main changes associated with triage

- `48cad19a925d06511a592f33da543e0029162073` ported the managed loopback demo receiver implementation from the closed #276 branch.
- `3b8df1374f1abd259cd5223bb1e196b1a8b2c7b8` ported desktop server lifecycle supervision from the closed #272 branch.
- `3d59b5797716246251a1693e4a4091c920e2387c` added receiver idempotency, startup-failure cleanup and unexpected-worker-exit recovery tests.
- `4ea968c8f16ec8c3e1ef5a849c4e1083527b58d4` corrected the lint issue in that test addition.
- `d91798dd16b8a90dc5d59c6ea66d4b7d99282ff1` splits the artifact upload/download smoke test into producer and dependent consumer jobs after repeated `Artifact not found` failures when both actions ran inside one job. Current-main CI run `51123758237` is queued; do not mark the fix verified until that job passes.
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

1. Rebase #271 onto current main and validate the consolidated onboarding workflow.
2. Review/port #270's instruction files; remove stale references to PRs #266/#267.
3. Rebase #111 onto current main; preserve the feature stream's unique run-history UI work.
4. Only after #111 is stable, rebase #113 onto the refreshed #111 head and fix its failed CI.
5. Port #274's backup/restore delta onto current main; do not merge its closed-PR base.
6. Complete manual owner-led Windows and accessibility acceptance; record exact build hashes and results.
7. Delete only the four duplicate refs listed above, after browser write access is available; preserve all other branches.
8. Keep Pages deployment owner-triggered; do not publish as part of routine CI.

