# Release checklist — v0.1.0a5

**State:** candidate preparation; not published.  
**Package version:** `0.1.0a5` (`pyproject.toml`).  
**Release channel:** GitHub alpha pre-release.  
**Target:** the exact reviewed commit reachable from `main`, tagged `v0.1.0a5`.

## Release prerequisites

- [ ] Merge the candidate preparation PR and confirm the final `main` SHA.
- [ ] Confirm `pyproject.toml` is exactly `0.1.0a5`.
- [ ] Confirm `CHANGELOG.md` has the consolidated a5 notes and no a5 feature is left only under Unreleased.
- [ ] Confirm the release tag does not already exist and points to the reviewed `main` commit.
- [ ] Run the full main CI matrix: Python 3.11–3.14 on Linux, Python 3.12 on Windows/macOS, and MCP tests.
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
- Desktop Beta is a separate phase. Clean-machine install/upgrade/uninstall and the exact Qt/PySide/Shiboken bundle license inventory remain open.
- PyPI installation is not enabled. Distribution is through the GitHub Release assets/source checkout.
- Independent user validation has not yet been completed; no adoption, customer or willingness-to-pay claim is supported.
- Pro, Team and Enterprise are hypotheses/prototypes, not released paid editions. No hosted identity, production entitlements, checkout or payment provider is live.

## Post-release validation

- [ ] Ask independent Python/backend engineers who own webhook receivers to run the local quickstart and commit-then-drop demo.
- [ ] Record anonymized results using `docs/user-validation.md`; after validation-template PR #213 merges, use `docs/VALIDATION_SESSION_TEMPLATE.md` for each tester.
- [ ] Complete Gate 1 before deciding whether to invest in hosted Pro/Team or a paid pilot.
