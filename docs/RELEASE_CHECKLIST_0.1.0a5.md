# Release checklist — v0.1.0a5

**State:** candidate preparation; not published.  
**Package version:** `0.1.0a5` (`pyproject.toml`).  
**Release channel:** GitHub alpha pre-release.  
**Target:** the exact reviewed commit reachable from `main`, tagged `v0.1.0a5`.

## Release prerequisites

- [x] Merge candidate preparation PR #214; the a5 release assets/workflow preparation is in `main`.
- [x] Confirm `pyproject.toml` is exactly `0.1.0a5`.
- [x] Confirm `CHANGELOG.md` contains the consolidated a5 notes.
- [ ] Capture the exact reviewed `main` SHA immediately before release execution and bind the release tag to that SHA.
- [ ] Confirm the release tag does not already exist and points to the reviewed `main` commit.
- [ ] Run the full main CI matrix on the exact release SHA: Python 3.11–3.14 on Linux, Python 3.12 on Windows/macOS, and MCP tests. The last fully successful main-branch CI run before the newest merges was [48137155660](https://github.com/blvxx/HookStorm/actions/runs/48137155660) on `96d8c138`; the current main run [48138917667](https://github.com/blvxx/HookStorm/actions/runs/48138917667) is still pending on the post-#221 main commit.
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
- Desktop Beta is a separate phase. The focused Windows Qt packaging is merged in PR #219; its build passed the targeted Qt 6.12 GPL-only filename audit, packaged EXE checks, and installer compilation on [run 48131800361](https://github.com/blvxx/HookStorm/actions/runs/48131800361). This is a CI review artifact, not a public desktop release. Full native-dependency SBOM/licensing, OpenSSL 3.5.9/3.0.16 provenance, third-party notices, LGPL/Qt Commercial decision, Inno Setup terms, and clean-machine install/upgrade/uninstall/report-download acceptance remain open (Gate 0).
- PyPI installation is not enabled. Distribution is through the GitHub Release assets/source checkout.
- Independent user validation has not yet been completed; no adoption, customer or willingness-to-pay claim is supported. The commit-then-drop example now has a CI e2e test in PR #225, but CI is not an independent user run and does not change Gate 1 counts.
- Pro, Team and Enterprise are hypotheses/prototypes, not released paid editions. No hosted identity, production entitlements, checkout or payment provider is live.

## Post-release validation

- [ ] Ask independent Python/backend engineers who own webhook receivers to run the local quickstart and commit-then-drop demo.
- [ ] Record anonymized results using `docs/user-validation.md`; after validation-template PR #216 merges, use `docs/VALIDATION_SESSION_TEMPLATE.md` for each tester.
- [ ] Complete Gate 1 before deciding whether to invest in hosted Pro/Team or a paid pilot.
