# Manual Windows acceptance — HookStorm 0.1.0a5 review build

**Purpose:** owner-led review of the Windows desktop installer before any release decision. This checklist is evidence collection, not a production-readiness or license approval.

## Build under test

- Version: `0.1.0a5`.
- Latest successful GitHub Actions run: [Windows Desktop Build #50630832867](https://github.com/blvxx/HookStorm/actions/runs/50630832867).
- Artifact: [HookStorm-Windows-Desktop — ID 17367703418](https://github.com/blvxx/HookStorm/actions/runs/50630832867/artifacts/17367703418).
- ZIP size: `331656658` bytes.
- ZIP SHA-256 (GitHub artifact digest): `317fc72f8721db41e8bfde78c7aa163e75e681ac73dfc1e4b5672b27d907f1dd`.
- Test report artifact: [hookstorm-windows-desktop-junit — ID 17367044805](https://github.com/blvxx/HookStorm/actions/runs/50630832867/artifacts/17367044805).
- Manifest: `HookStorm-build-manifest.json`; use its checksums for the exact installer and packaged executable inside this artifact.
- Installer inside ZIP: `installer/HookStorm-Setup-0.1.0a5.exe`.
- Manifest source: `refs/heads/main`, commit `4ea968c8f16ec8c3e1ef5a849c4e1083527b58d4`, workflow run `50630832867`.
- Provenance note: current main is `57bd5c1c38c9fe113c0dbb232edb73064889d160`. A compare from the build SHA to current main found only README and documentation changes; no application source, tests, packaging or Windows workflow files changed. The artifact therefore remains the latest applicable Windows build for the current runtime sources. It is a review artifact, not a public release or signed installer.
- Hosted-runner install, upgrade, uninstall, packaged executable, TLS backend and desktop smoke checks all passed in run `50630832867`. Owner-led manual acceptance below remains **Pending**.

## Safety and preparation

- [ ] Prefer a disposable Windows VM or a separate test account. Do not test over a production HookStorm installation or on irreplaceable data.
- [ ] Keep Windows Defender/SmartScreen enabled. If Windows blocks or warns about the unsigned review build, record the exact message and stop; do not disable security controls to force execution.
- [ ] Extract the ZIP to a new folder. Verify the ZIP and installer SHA-256 values above before running.
- [ ] Record Windows edition/build, architecture, account type (standard/admin), display scaling and antivirus/endpoint protection state.

## Install and first launch

- [ ] Run `HookStorm-Setup-0.1.0a5.exe` as a normal user. Note whether unexpected elevation or extra permissions are requested.
- [ ] Confirm installation completes and a Start Menu entry is created.
- [ ] Launch HookStorm from the Start Menu. Confirm the main window appears without a blank/white view, missing Qt libraries or startup crash.
- [ ] Close and relaunch the app. Confirm it starts cleanly and the local service is not left running after exit.

## Main workflow

- [ ] Create a scenario from a built-in template or guided first-run flow.
- [ ] Edit at least one request/step, preview it and save the scenario.
- [ ] Run preflight. Confirm validation errors are understandable and actionable.
- [ ] Run a harmless local demo against the bundled/local receiver. Confirm the result appears in history and the status, attempts and HTTP outcomes make sense.
- [ ] Open the saved scenario and report again after restarting the application.

## Report downloads and accessibility

- [ ] Download HTML, JSON and JUnit reports. Confirm each file actually appears in the browser/Windows download destination, is non-zero, and opens/parses successfully. A “download started” toast alone is not proof of a saved file.
- [ ] Navigate the main workflow with keyboard only. Record missing focus indicators, traps, unexpected focus jumps or controls that cannot be reached.
- [ ] Check text scaling/display scaling and a narrow window size. Record clipping, horizontal overflow, hidden actions or unusable navigation.
- [ ] When available, perform a screen-reader spot check and record the screen reader/version. Do not mark the accessibility gate passed based on visual inspection alone.

## Upgrade, uninstall and user data

- [ ] Run the same `0.1.0a5` installer again over the existing installation to exercise the in-place reinstall path.
- [ ] Confirm the app launches after reinstall and that scenarios, history and preferences remain as expected.
- [ ] Uninstall from Windows Installed Apps / the HookStorm uninstaller. Confirm the app itself is removed and check the documented user-data retention behavior before deleting anything.
- [ ] Reinstall once more, if needed, to verify that retained data can be used again.

## Results to report

For every failure, capture:
- Step number and exact click/command sequence.
- Expected result vs actual result.
- Screenshot or sanitized log (remove tokens, URLs with secrets, personal paths and customer payloads).
- Whether the issue is reproducible after a clean restart.

Suggested summary:

| Area | Result | Notes |
|---|---|---|
| Install / first launch | Pending | |
| Guided scenario / save | Pending | |
| Preflight / run / history | Pending | |
| HTML / JSON / JUnit downloads | Pending | |
| Keyboard / focus | Pending | |
| Narrow layout / scaling | Pending | |
| Upgrade / data retention | Pending | |
| Uninstall | Pending | |
| Restart / clean shutdown | Pending | |

## Release boundary

This review build is not a public release. The successful hosted-runner install/upgrade/uninstall test does not replace this manual acceptance. Gate 0 remains open until the exact Qt/WebEngine/Chromium and native dependency licenses/notices, OpenSSL/CPython notices, the LGPL-versus-Commercial route and Inno Setup production-use terms are resolved. No publication or paid distribution is approved by completion of this checklist alone.
