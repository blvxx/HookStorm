# Manual Windows acceptance — HookStorm 0.1.0a5 review build

**Purpose:** owner-led review of the Windows desktop installer before any release decision. This checklist is evidence collection, not a production-readiness or license approval.

## Build under test

- Version: `0.1.0a5`.
- GitHub Actions run: [Windows Desktop Build #48387104709](https://github.com/blvxx/HookStorm/actions/runs/48387104709).
- Artifact: [HookStorm-Windows-Desktop — ID 16334057313](https://github.com/blvxx/HookStorm/actions/runs/48400926458/artifacts/16334057313).
- ZIP SHA-256: `b322797d3fe787410a60eca7c4aecda73b3226e1c10072a4889d10732b39c88b`.
- Manifest source: `refs/heads/main`, commit `7df7a5f72ba609832dd543a676bb9574356bfe9d`, workflow run `48400926458`.
- Installer inside ZIP: `installer/HookStorm-Setup-0.1.0a5.exe`.
- Installer size: `135270098` bytes.
- Installer SHA-256: `78088e36260c9a884b894ded3ae85f16c117950bc9d49934f6a0b6878c28d897`.
- Provenance: manifest records `refs/heads/main`, exact source SHA `7df7a5f72ba609832dd543a676bb9574356bfe9d`, and workflow run `48400926458`. This is the current-main review build; it is not a public release/tag.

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
