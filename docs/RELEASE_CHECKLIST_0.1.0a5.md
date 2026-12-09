# Release checklist — v0.1.0a5

**State:** candidate preparation; not published.  
**Package version:** `0.1.0a5` (`pyproject.toml`).  
**Release channel:** GitHub alpha pre-release.  
**Target:** the exact reviewed commit reachable from `main`, tagged `v0.1.0a5`.


**Current release snapshot — 9 December 2026:** `v0.1.0a5` is not tagged or published. The latest published GitHub pre-release remains `v0.1.0a4`. Main is now at `851f5b2dfb3f6b9392f4005a624806f09f163209` after PR #246. The previous Schannel code baseline `5f0121c` passed the full seven-job matrix on [run 48204086198](https://github.com/blvxx/HookStorm/actions/runs/48204086198), and documentation merge commit `759a0b3` passed all seven jobs on [run 48215168675](https://github.com/blvxx/HookStorm/actions/runs/48215168675). The CPython 3.14.11 Windows artifact from PR #246 passed Windows Desktop Build [run 48216988692]; the exact artifact and all 440 payload hashes were inspected (artifact ID `16243996488`, SHA-256 `9aa35c2c55727c2fe278b8dbac2773a580e462170d1b17cc63f5cc5de1c266b1`). The post-merge main CI run for `851f5b2` is [run 48219749334](https://github.com/blvxx/HookStorm/actions/runs/48219749334) and is still in progress at this snapshot. No release tag, GitHub Release, PyPI publication or public desktop installer was created.

## Release prerequisites

- [x] Merge candidate preparation PR #214; the a5 release assets/workflow preparation is in `main`.
- [x] Merge the canonical commit-then-drop E2E test in PR #225 (`c186d073`); the seven-job PR matrix passed and the resulting main push CI passed.
- [x] Merge reproducible Windows build manifest support in PR #227 (`6ec8726a`); the PR Windows Desktop Build and main-branch CI passed.
- [x] Merge provider-event conflict handling in PR #231 (`f42e5b9`); Subscription Core and Team Workspace prototype workflows passed, and the post-merge main-branch CI matrix passed on [run 48194135384](https://github.com/blvxx/HookStorm/actions/runs/48194135384).
- [x] Merge safe local-history error handling in PR #237 (`68121da`); PR-head CI, webhook integration and Windows Desktop Build passed; the post-merge main-branch CI matrix passed on [run 48194248359](https://github.com/blvxx/HookStorm/actions/runs/48194248359), and webhook integration passed on [run 48194248334](https://github.com/blvxx/HookStorm/actions/runs/48194248334).
- [x] Merge Windows Schannel packaging in PR #239 (`2d7ee15`); the PR-head CI matrix and Windows Desktop Build passed; the post-merge main CI matrix passed on [run 48194259360](https://github.com/blvxx/HookStorm/actions/runs/48194259360) and webhook integration passed on [run 48194259310](https://github.com/blvxx/HookStorm/actions/runs/48194259310).
- [x] Merge native DLL source inventory in PR #242 (`5f0121c`); PR-head CI and Windows Desktop Build passed. The inspected artifact confirms Schannel is present and the extra Qt OpenSSL 3.5.9 pair is absent. Artifact ID `16232447779`, SHA-256 `9fbc9622e75e6a41fa50e11cdfc39a64d2819505494aacb6e4d758fe0fb250f1` (see PR #243).
- [x] Merge the Windows licensing/artifact evidence documentation in PR #243 (`759a0b3`); all seven PR-head CI checks passed. This was a documentation-only merge and did not create a new Windows desktop artifact. The post-merge main CI run is recorded above and must be checked before release.
- [x] Merge the Windows CPython 3.14.11 runtime baseline in PR #246 (`851f5b2`); all seven PR CI jobs and Windows Desktop Build passed. Artifact ID `16243996488` was inspected and all 440 payload hashes match its manifest. This is a PR merge-ref review artifact, not a final-main Windows build or public installer.
- [x] Confirm `pyproject.toml` is exactly `0.1.0a5`.
- [x] Confirm `CHANGELOG.md` contains the consolidated a5 notes.
- [ ] Capture the exact reviewed `main` SHA immediately before release execution and bind the release tag to that SHA.
- [ ] Confirm the release tag does not already exist and points to the reviewed `main` commit.
- [x] Verify the current main-branch CI baseline: full matrix passed on `c186d07316939891a968d4e853877ecabd84b022` in [run 48154570536](https://github.com/blvxx/HookStorm/actions/runs/48154570536) after the latest release-candidate merges.
- [ ] Capture the exact reviewed `main` SHA immediately before release execution and repeat the full matrix on that frozen SHA: Python 3.11–3.14 on Linux, Python 3.12 on Windows/macOS, and MCP tests.
- [ ] Run the release workflow against the draft release/tag; require lint, tests, wheel/sdist build, Twine metadata validation and installed-artifact smoke tests to pass.
- [ ] Confirm the GitHub Release contains both the wheel and source archive and that their version matches the tag.
- [ ] Publish as a GitHub **pre-release**, not a stable release.
- [ ] Keep PyPI publishing disabled by default. It requires a separate, explicit manual workflow dispatch with `publish_to_pypi=true`; a normal GitHub Release publication must not publish to PyPI.

## Included product scope

The a5 candidate includes the local-first CLI and browser workflow, retry and fault-handling improvements, guided scenario creation and YAML editing, provider starter templates/signing examples, pytest and GitHub Actions integrations, MCP investigation tools, delivery history/progress and source-grounded investigation improvements already merged to `main`.

The release is a pre-release for evaluation. It is not a production webhook relay, managed webhook delivery service, stable desktop distribution or hosted paid product.

## Known limitations — do not market as completed

- Phase 2 manual first-run, real-browser, keyboard-only, screen-reader and narrow-screen acceptance remains open.
- Phase 3 incident report and manual investigation/accessibility acceptance remain open.
- Desktop Beta is a separate phase. The focused Windows Qt packaging is merged in PR #219; its build passed the targeted Qt 6.12 GPL-only filename audit, packaged EXE checks, and installer compilation on [run 48131800361](https://github.com/blvxx/HookStorm/actions/runs/48131800361). PR #227 adds the reproducible manifest. PR #242/#243 established the prior CPython 3.12.10 / OpenSSL 3.0.16 Schannel candidate and its audit. The current Windows workflow baseline was updated in PR #246 to official CPython 3.14.11 / OpenSSL 3.5.10; artifact ID `16243996488` passed the Windows desktop build, Schannel selection, Qt audit, packaged EXE smoke tests, Inno Setup compile and full manifest integrity check. This remains a PR merge-ref CI review artifact, not a public desktop release or a Windows build on the final main SHA. Only HookStorm and Pluggy license texts were found in the app bundle; complete SBOM/notices, OpenSSL Apache 2.0 notices, Qt/QtWebEngine/Chromium/PDF licensing, Qt LGPL/Commercial decision, Inno Setup terms and clean-machine lifecycle acceptance remain open (Gate 0).
- PyPI installation is not enabled. Distribution is through the GitHub Release assets/source checkout.
- Independent user validation has not yet been completed; no adoption, customer or willingness-to-pay claim is supported. The commit-then-drop example now has a merged CI E2E test (PR #225, merge commit `c186d073`), but CI is not an independent user run and does not change Gate 1 counts.
- Pro, Team and Enterprise are hypotheses/prototypes, not released paid editions. No hosted identity, production entitlements, checkout or payment provider is live.

## Post-release validation

- [ ] Ask independent Python/backend engineers who own webhook receivers to run the local quickstart and commit-then-drop demo.
- [ ] Record anonymized results using `docs/user-validation.md`; after validation-template PR #216 merges, use `docs/VALIDATION_SESSION_TEMPLATE.md` for each tester.
- [ ] Complete Gate 1 before deciding whether to invest in hosted Pro/Team or a paid pilot.
