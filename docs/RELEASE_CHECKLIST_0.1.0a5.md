# Release checklist — v0.1.0a5

**State:** candidate preparation; not published.  
**Package version:** `0.1.0a5` (`pyproject.toml`).  
**Release channel:** GitHub alpha pre-release.  
**Target:** the exact reviewed commit reachable from `main`, tagged `v0.1.0a5`.


**Windows artifact evidence baseline — 9 December 2026:** The last verified final-main Windows Desktop Build is [run 48331922519](https://github.com/blvxx/HookStorm/actions/runs/48331922519) on exact main SHA `47bd1d1cafc0f0b58050b98e358c5949107a5ff1`, artifact ID `16299566966`, ZIP size 331,616,065 bytes, SHA-256 `e589c99027d7ec635120204b532dfb0e61c6dfbc451a2f03a9a13788e506ae5e`. Its manifest records `refs/heads/main` and that exact SHA; all 438 payload files match manifest size and SHA-256. CycloneDX 1.6 contains 464 components/107 dependency relationships with explicitly incomplete coverage. The Qt/PySide/Shiboken map covers 308 selected files (302 PySide6, 6 Shiboken6): 307 have exact installed-distribution SHA-256 + byte-size matches (301 unique, 6 ambiguous, 1 unmatched generated `qt.conf`); all 308 file-level license statuses remain unresolved. The artifact includes the installer, manifest, CycloneDX and component-map formats. This is a CI review artifact, not a public release or license clearance.

**Release channel status — 9 December 2026:** `v0.1.0a5` remains untagged and unpublished; the latest public GitHub pre-release remains `v0.1.0a4`. No release tag, GitHub Release, PyPI publication or public desktop installer was created. Gate 0 and Gate 1 remain open.

## Latest source/CI snapshot — 9 December 2026

Current `main` head: [`7df7a5f72ba609832dd543a676bb9574356bfe9d`](https://github.com/blvxx/HookStorm/commit/7df7a5f72ba609832dd543a676bb9574356bfe9d), after merging PR #263 (Windows installer lifecycle smoke). PR #263 CI [run 48387105045](https://github.com/blvxx/HookStorm/actions/runs/48387105045) passed all seven jobs; Windows Desktop Build [run 48387104709](https://github.com/blvxx/HookStorm/actions/runs/48387104709) passed, including install/upgrade/uninstall and isolated user-data retention.

The latest available PR review artifact is [artifact 16325289423](https://github.com/blvxx/HookStorm/actions/runs/48387104709/artifacts/16325289423), 331,616,666 bytes, ZIP SHA-256 `51fe157ec43377edecdcd797333c3bc3c222af98b3d6d4fad6d0048fa2afb3ac`. Its manifest source is `refs/pull/263/merge`, synthetic merge SHA `925dafbd5384c28755365c534f8c94d63531d5a9`, workflow run `48387104709`. All 438 manifest payload files were independently matched to archive bytes. Installer `HookStorm-Setup-0.1.0a5.exe` is 135,278,562 bytes; SHA-256 `f1a7f26f2ae4127f2c7607b99b78c524bb726e5b35c5f12fdf1408f1b1d00239`. This PR merge-ref artifact can be used for owner-led manual evaluation. It is not a release build from the exact main SHA.

The current-main Windows Desktop Build [run 48400926458](https://github.com/blvxx/HookStorm/actions/runs/48400926458) and main CI [run 48400926338](https://github.com/blvxx/HookStorm/actions/runs/48400926338) are in progress at this snapshot. Before release, freeze an exact reviewed main SHA and rebuild/inspect the Windows artifact from that exact commit.

**Manual owner acceptance is pending.** Use a disposable Windows VM/test account and follow [`MANUAL_WINDOWS_ACCEPTANCE.md`](MANUAL_WINDOWS_ACCEPTANCE.md); record actual results before corrections/release. Gate 0 (Qt/WebEngine licenses/notices, native dependency route, OpenSSL/CPython notices, Inno Setup terms) and Gate 1 (independent user validation) remain open. No public release, PyPI publication, hosted SaaS or paid desktop distribution is authorized.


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
- [x] Merge the narrower Windows Qt dependency set in PR #248 (`6b062c4`); all seven PR CI jobs, webhook integration and Windows Desktop Build passed. Artifact ID `16244688340` was inspected: `PySide6_Pdf`, `QtPdf.pyd`, `Qt6Pdf.dll` and `qpdf.dll` are absent; all 438 payload hashes match its manifest. This is a PR merge-ref review artifact, not a final-main Windows build or public installer.
- [x] Merge the Windows Desktop Build push trigger in PR #250 (`1eb7540`); full main CI passed 7/7 and the new push-triggered Windows Desktop Build passed on the exact final main SHA. Final-main artifact ID `16247096407` was independently inspected; all 438 payload hashes match its manifest, whose `source.ref` is `refs/heads/main` and `source.commit` is the exact current main SHA.
- [x] Merge the coverage-limited CycloneDX exporter in PR #252 (`995142b`); the PR Windows artifact ID `16248450131` includes `HookStorm-build-sbom.cdx.json` and all 438 payload files match manifest hashes. The SBOM has 464 components/107 static-import relationships and declares incomplete coverage. This evidence is from the PR merge ref; a final-main artifact containing the SBOM is still being built and must be inspected before release.
- [x] Verify the post-merge final-main Windows artifact for PR #252 on commit `995142b`: run `48319244088`, artifact ID `16293402977`, SHA-256 `14c1dde336e2ef5397e744fcde54977aada6edd75a955d39446d3588e7ffd515`. Its manifest records exact `refs/heads/main` source; all 438 payload hashes match; CycloneDX 1.6 is present with 464 components/107 static-import relationships and valid manifest digest/reference mapping. Coverage is explicitly incomplete.
- [x] Merge and verify PR #254 (`47bd1d1`): all seven PR CI jobs passed; final-main Windows Desktop Build [run 48331922519](https://github.com/blvxx/HookStorm/actions/runs/48331922519) passed on exact main SHA. Artifact ID `16299566966`; all 438 payload files match manifest size/SHA-256; Qt/PySide/Shiboken map contains all 308 selected paths, with 307 exact installed-distribution matches (301 unique, 6 ambiguous, 1 unmatched). All file-level license states remain unresolved; coverage is partial.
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
- Desktop Beta is a separate phase. The focused Windows Qt packaging is merged in PR #219; PR #227 adds the reproducible manifest; PR #242/#243 established the Schannel/source-provenance review; PR #246 moved the build to CPython 3.14.11 / OpenSSL 3.5.10; PR #248 removed unused PySide6 PDF runtime; PR #250 added main-push builds; PR #252 added the coverage-limited CycloneDX 1.6 export; and PR #254 adds the exact-distribution provenance and per-file Qt/PySide/Shiboken map. The final-main artifact from commit `47bd1d1` passed the Windows Desktop Build, includes installer + manifest + CycloneDX + component map, and all 438 payload files match manifest hashes. The SBOM has 464 components/107 dependency relationships and explicitly incomplete coverage. The component map covers 308/308 selected paths and reports 307 exact installed-distribution matches (301 unique, 6 ambiguous, 1 unmatched generated `qt.conf`); all 308 file-level license states remain unresolved. This is not legal clearance or a complete dependency graph. OpenSSL/CPython notices, Qt/WebEngine/Chromium licensing route and notices, Inno Setup production-use decision and clean-machine lifecycle acceptance remain open (Gate 0).
- PyPI installation is not enabled. Distribution is through the GitHub Release assets/source checkout.
- Independent user validation has not yet been completed; no adoption, customer or willingness-to-pay claim is supported. The commit-then-drop example now has a merged CI E2E test (PR #225, merge commit `c186d073`), but CI is not an independent user run and does not change Gate 1 counts.
- Pro, Team and Enterprise are hypotheses/prototypes, not released paid editions. No hosted identity, production entitlements, checkout or payment provider is live.

## Post-release validation

- [ ] Ask independent Python/backend engineers who own webhook receivers to run the local quickstart and commit-then-drop demo.
- [ ] Record anonymized results using `docs/user-validation.md`; after validation-template PR #216 merges, use `docs/VALIDATION_SESSION_TEMPLATE.md` for each tester.
- [ ] Complete Gate 1 before deciding whether to invest in hosted Pro/Team or a paid pilot.
