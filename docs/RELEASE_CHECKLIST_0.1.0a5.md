# Release checklist — v0.1.0a5

**State:** candidate preparation; not published.  
**Package version:** `0.1.0a5` (`pyproject.toml`).  
**Release channel:** GitHub alpha pre-release.  
**Target:** the exact reviewed commit reachable from `main`, tagged `v0.1.0a5`.


**Current release snapshot — 9 December 2026:** `v0.1.0a5` is not tagged or published. The latest published GitHub pre-release remains `v0.1.0a4`. Main is now at `759a0b339153af1087dd5f4bb95640aa8a7c0b0c` after PR #243 (documentation-only licensing audit update). The prior Schannel code commit `2d7ee15` passed full CI on [run 48194259360](https://github.com/blvxx/HookStorm/actions/runs/48194259360) and webhook integration on [run 48194259310](https://github.com/blvxx/HookStorm/actions/runs/48194259310); the code baseline `5f0121c` passed the full seven-job matrix on [run 48204086198](https://github.com/blvxx/HookStorm/actions/runs/48204086198). The full main-branch CI run for documentation merge commit `759a0b3` is tracked in [run 48215168675](https://github.com/blvxx/HookStorm/actions/runs/48215168675); at the time of this snapshot it had not yet completed all seven jobs, so no post-merge success is claimed. No release tag, GitHub Release, PyPI publication or public desktop installer was created by this checklist update.

## Release prerequisites

- [x] Merge candidate preparation PR #214; the a5 release assets/workflow preparation is in `main`.
- [x] Merge the canonical commit-then-drop E2E test in PR #225 (`c186d073`); the seven-job PR matrix passed and the resulting main push CI passed.
- [x] Merge reproducible Windows build manifest support in PR #227 (`6ec8726a`); the PR Windows Desktop Build and main-branch CI passed.
- [x] Merge provider-event conflict handling in PR #231 (`f42e5b9`); Subscription Core and Team Workspace prototype workflows passed, and the post-merge main-branch CI matrix passed on [run 48194135384](https://github.com/blvxx/HookStorm/actions/runs/48194135384).
- [x] Merge safe local-history error handling in PR #237 (`68121da`); PR-head CI, webhook integration and Windows Desktop Build passed; the post-merge main-branch CI matrix passed on [run 48194248359](https://github.com/blvxx/HookStorm/actions/runs/48194248359), and webhook integration passed on [run 48194248334](https://github.com/blvxx/HookStorm/actions/runs/48194248334).
- [x] Merge Windows Schannel packaging in PR #239 (`2d7ee15`); the PR-head CI matrix and Windows Desktop Build passed; the post-merge main CI matrix passed on [run 48194259360](https://github.com/blvxx/HookStorm/actions/runs/48194259360) and webhook integration passed on [run 48194259310](https://github.com/blvxx/HookStorm/actions/runs/48194259310).
- [x] Merge native DLL source inventory in PR #242 (`5f0121c`); PR-head CI and Windows Desktop Build passed. The inspected artifact confirms Schannel is present and the extra Qt OpenSSL 3.5.9 pair is absent. Artifact ID `16232447779`, SHA-256 `9fbc9622e75e6a41fa50e11cdfc39a64d2819505494aacb6e4d758fe0fb250f1` (see PR #243).
- [x] Merge the Windows licensing/artifact evidence documentation in PR #243 (`759a0b3`); all seven PR-head CI checks passed. This was a documentation-only merge and did not create a new Windows desktop artifact. The post-merge main CI run is recorded above and must be checked before release.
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
- Desktop Beta is a separate phase. The focused Windows Qt packaging is merged in PR #219; its build passed the targeted Qt 6.12 GPL-only filename audit, packaged EXE checks, and installer compilation on [run 48131800361](https://github.com/blvxx/HookStorm/actions/runs/48131800361). PR #227 is also merged and adds a reproducible manifest to the Windows artifact; the final-head desktop build passed on [run 48146784189](https://github.com/blvxx/HookStorm/actions/runs/48146784189). The downloaded artifact was independently hash-verified and inspected in [PR #228](https://github.com/blvxx/HookStorm/pull/228), which is a documentation review, not a release clearance. This remains a CI review artifact, not a public desktop release. PR #242's inspected Windows artifact includes Qt Schannel, excludes `qopensslbackend.dll` and the extra OpenSSL 3.5.9 DLL pair, and ties the retained CPython OpenSSL 3.0.16 pair to the CPython DLL directory by SHA-256. This is a PR merge-ref CI review artifact, not a public release or a build of final main `759a0b3`. Full native-dependency SBOM/licensing, retained OpenSSL license/notices, Qt/QtWebEngine component mapping and notices, LGPL/Qt Commercial decision, Inno Setup terms, and clean-machine install/upgrade/uninstall/report-download acceptance remain open (Gate 0).
- PyPI installation is not enabled. Distribution is through the GitHub Release assets/source checkout.
- Independent user validation has not yet been completed; no adoption, customer or willingness-to-pay claim is supported. The commit-then-drop example now has a merged CI E2E test (PR #225, merge commit `c186d073`), but CI is not an independent user run and does not change Gate 1 counts.
- Pro, Team and Enterprise are hypotheses/prototypes, not released paid editions. No hosted identity, production entitlements, checkout or payment provider is live.

## Post-release validation

- [ ] Ask independent Python/backend engineers who own webhook receivers to run the local quickstart and commit-then-drop demo.
- [ ] Record anonymized results using `docs/user-validation.md`; after validation-template PR #216 merges, use `docs/VALIDATION_SESSION_TEMPLATE.md` for each tester.
- [ ] Complete Gate 1 before deciding whether to invest in hosted Pro/Team or a paid pilot.
