# Release checklist

HookStorm remains in the alpha pre-release stage. The package version is recorded in `pyproject.toml` and `src/hookstorm/__init__.py`; tag and release only the exact reviewed `main` commit after every required gate below is complete. Do not publish a stable release until the project owner explicitly makes that decision.

## Before tagging

- [ ] Merge all reviewed reliability, security, and packaging changes into `main`.
- [ ] Confirm the full CI matrix and the webhook scenario workflow are green on the exact release commit.
- [ ] Confirm every repository and generated GitHub Actions workflow pins third-party actions to reviewed full commit SHAs, and the scaffolded HookStorm install pin matches the reviewed revision.
- [ ] Confirm `pyproject.toml` and `hookstorm.__version__` agree with the intended release version.
- [ ] Move the corresponding changelog entries from **Unreleased** into a dated/versioned section.
- [ ] Build both wheel and source distribution with `python -m build`.
- [ ] Install both wheel and source distribution in clean virtual environments; run `hookstorm --version`, `hookstorm init --no-workflow`, `hookstorm validate` on the generated scenario, `hookstorm quickstart --scenario-path quickstart-scenario.yaml --report quickstart-report.html`, and `hookstorm demo --format json --output demo-report.json` without relying on source-checkout files. Assert the quickstart creates an unsigned generic scenario and HTML report, and the demo report shows two passed deliveries and four HTTP attempts.
- [ ] Verify investigation history persistence, report reopening, snapshot comparison, and recurring-finding summaries against an upgraded existing SQLite database.
- [ ] Inspect saved investigation JSON and Markdown exports for payloads, response bodies, headers, credentials, and unbounded provider records.
- [ ] Review README installation instructions, supported Python versions, security defaults, and known limitations.
- [ ] Confirm the English and Russian README both lead with a runnable source install, describe the quickstart outcome, distinguish the current source version from the latest published GitHub pre-release, and identify the active roadmap phase.
- [ ] Verify the documented Windows PowerShell and macOS/Linux commands from clean Python 3.11+ environments, including the quickstart and local receiver example.
- [ ] Open every first-screen README documentation link and confirm it leads to the matching language and current workflow.
- [ ] Confirm no credentials, private endpoint URLs, local database files, or generated reports are included in the release artifacts.

## GitHub release

1. Create an annotated tag from the reviewed `main` commit, using the `vX.Y.Z` format.
2. Create a GitHub Release from that tag.
3. Include the relevant changelog notes and mark the release as a pre-release until the project owner explicitly considers the compatibility and support commitments stable.
4. Publish the GitHub Release. The release workflow attaches the validated wheel and source distribution automatically after the build checks pass.

## Optional PyPI publication

The GitHub Release workflow skips its PyPI job by default. It runs only when the repository Actions variable `PUBLISH_TO_PYPI` is set to `true`; leaving the variable unset publishes GitHub Release assets without attempting a PyPI upload.

Before enabling PyPI publication:

- Configure a PyPI Trusted Publisher for this repository and the dedicated publishing workflow.
- Use GitHub Actions OIDC; do not store a long-lived PyPI API token in repository secrets.
- Publish only from a GitHub Release event after verifying the tag points to the reviewed commit.
- Set the repository Actions variable `PUBLISH_TO_PYPI` to `true` only after confirming the Trusted Publisher and project ownership; remove or set it to `false` to disable future PyPI uploads.
- Verify the uploaded artifacts by installing the released version in a fresh environment.

## Optional Windows desktop beta

- [ ] Build the desktop app and installer from the exact reviewed commit; confirm the packaged `--version`, UI/download smoke checks, and installer compilation pass.
- [ ] Record the installer and compressed artifact sizes. The current CI bundle is large and unsigned; do not present it as a supported public installer.
- [ ] Verify first install, upgrade over an existing install, uninstall, and user-data retention on a clean Windows profile. Confirm backup/restore steps and report download behavior.
- [ ] Before public distribution, decide whether the package size is acceptable, sign the installer, publish a SHA-256 checksum, and provide installation and uninstall instructions.

## Post-release verification

- [ ] Install the published artifact in a clean environment on Python 3.11+.
- [ ] Run `hookstorm --version`, `hookstorm validate`, and a local receiver integration scenario.
- [ ] Verify the release page, installation commands, and changelog links.
- [ ] Open follow-up issues for deferred features rather than silently changing the release scope.
