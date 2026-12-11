# Desktop application roadmap

HookStorm should grow from a local-first CLI into an approachable desktop application without creating a second execution engine or weakening its local-only security defaults.

This document records a staged direction. A working desktop shell is a prototype until clean-machine packaging and lifecycle tests pass.

## Product direction

The desktop app should make the common workflow possible without requiring users to edit YAML or work in a terminal:

1. Open HookStorm and see whether the local engine is ready.
2. Create or import a webhook test scenario through guided forms.
3. Choose a local or explicitly authorized test/staging receiver.
4. Run the test and watch delivery attempts, retries, and outcomes.
5. Inspect a clear report and understand what failed.
6. Save, reopen, and compare previous runs.

Advanced users must retain access to YAML, CLI commands, and the full existing feature set.

## What exists today

The repository includes:

- A Python CLI and reusable execution core.
- A local browser UI started with `hookstorm ui`.
- Scenario selection, loopback-only run controls, sanitized run history, delivery details, and report downloads.
- An optional investigation panel backed by the existing MCP integration.
- An optional native desktop shell in `hookstorm.desktop`; Windows CI builds a self-contained app folder and an unsigned per-user Inno Setup installer. Clean-machine installation and lifecycle behavior are not yet verified.

The browser UI is the first graphical product surface. The desktop prototype embeds that same UI in a native window and supervises the existing local Python server. It does not create a second execution engine.

## Desktop prototype: current implementation

The first proof of concept uses **PySide6 + Qt WebEngine** because it keeps the shell in Python and can host the existing local UI without rewriting it.

Install the optional dependency and launch the desktop window:

~~~bash
python -m pip install -e ".[desktop]"
hookstorm-desktop
~~~

The desktop lifecycle now uses a small server-thread supervisor: shutdown is idempotent, the listener is closed only after the serving thread exits, and a timed-out stop is reported rather than silently leaving a daemon thread behind. The Qt application object is initialized before the local server is started, so a GUI startup failure cannot strand the listener. Unit tests cover normal stop, repeated stop, pre-start cleanup, and a delayed thread exit. This is automated lifecycle coverage; it does not replace clean-profile Windows acceptance. The desktop window also monitors that thread, automatically restarts it if the serving loop exits unexpectedly, and offers a visible Reconnect action when the embedded page cannot load. This is local-process recovery only; it does not retry or replay webhook deliveries.

The prototype:

- Starts the existing UI server on an ephemeral port bound to IPv4 loopback.
- Opens the UI in a native application window.
- Stores scenarios, evidence files, and SQLite history under the user's application-data directory.
- Stops the local server when the window closes.
- Keeps desktop dependencies out of the core installation.

The Windows workflow also runs the packaged executable's version and UI/download smoke checks, then compiles the installer. These are build-runner checks, not clean-machine install, upgrade, or uninstall acceptance. A verified final-main Windows review artifact from 9 December 2026 was 331,616,065 bytes (about 331.6 MB decimal / 316.3 MiB as a ZIP); this is an artifact snapshot, not an installed-size or future release-size guarantee. CI artifacts expire and are unsigned; treat them as review/demo builds, not public releases.

This is a technology spike, not a final framework commitment. PySide6/Qt WebEngine increases the packaged application size; measure clean-machine behavior and distribution size before deciding whether to keep it or compare a Tauri sidecar implementation.

## Windows demo build: current limits

- The installer is per-user and does not require administrator rights. It installs the program under `%LOCALAPPDATA%\Programs\HookStorm`.
- The application stores scenarios, evidence files, and `history.sqlite3` under `%LOCALAPPDATA%\HookStorm`. Use the `hookstorm-data` command to create, verify, and restore portable backups. Close HookStorm Desktop before restoring data.

### Local data backup and restore

The `hookstorm-data` command uses the same per-user data directory as Desktop. It is included in the Python package and does not require the optional Qt dependencies.

In the native Desktop window, open **Data** in the menu bar:

- **Create backup…** — choose where to save a ZIP archive.
- **Verify backup…** — select an archive and check its contents and SQLite integrity.
- **Restore backup…** — select an archive and confirm the replacement. The local engine is stopped while the archive is validated and restored, then restarted automatically. Close any other HookStorm windows first.

These operations run in the background so the window remains responsive. The menu is disabled while an operation is running, and the app cannot be closed until it finishes.

```powershell
# Create a backup outside the live data directory
hookstorm-data backup "D:\HookStorm-backups\hookstorm-2026-12-11.zip"

# Verify its manifest, file hashes, and SQLite integrity
hookstorm-data verify "D:\HookStorm-backups\hookstorm-2026-12-11.zip"

# Close HookStorm Desktop first, then explicitly confirm replacement
hookstorm-data restore "D:\HookStorm-backups\hookstorm-2026-12-11.zip" --yes
```

The archive contains scenario files, local evidence files, and a consistent SQLite history snapshot made with SQLite's backup API. Restore validates every listed path and SHA-256 checksum, rejects unsafe ZIP paths and symbolic links, stages the complete data set beside the destination, and swaps it into place with rollback if the replacement fails.

Backups are **not encrypted**. They may contain private evidence and operational metadata; store them on a protected local or removable drive and do not share them casually. Restore replaces the selected data directory, so close HookStorm first and verify the archive before restoring.

- The data directory is outside the install directory, so uninstalling the app is expected to leave user data in place. Verify that behavior on a clean Windows profile before promising it to users.
- The Windows installer is currently unsigned. Windows may show a security prompt; do not describe the CI artifact as a public installer.
- The current workflow artifact is temporary and expires after 14 days. Rebuild a fresh artifact for each demo; do not link an expired run or present it as a supported release.

Before a customer-facing desktop beta, verify first install, upgrade over an existing install, uninstall, data retention, and report download on a clean Windows machine. Record the Windows version, installer commit, and result in the release checklist.

## Recommended architecture

Keep the Python package as the single source of truth for scenario validation, delivery execution, history, reports, and security policy.

Build the desktop experience as a thin shell around the existing local UI and a managed local HookStorm process:

- **Python core:** owns all webhook execution, validation, history, and policy decisions.
- **Local UI/API:** remains the presentation and local control layer. Bind only to loopback; do not expose a network listener to the LAN.
- **Desktop shell:** launches and supervises the local process, opens the UI in an application window, reports startup/shutdown errors, and provides native packaging.
- **Data:** keep scenarios and SQLite history on the user's machine. Make data locations visible and offer explicit export/import rather than silently syncing them.
- **Secrets:** never store signing keys in scenario files or frontend state. Continue to obtain secrets through environment-backed configuration initially; evaluate OS keychain integration separately.

A desktop shell must not reimplement webhook delivery in JavaScript or duplicate the Python validation rules.

## Technology decision

The current prototype is a reversible PySide6 + Qt WebEngine spike, not a final decision. Compare it against:

- **Tauri 2 + Python sidecar:** potentially smaller, but introduces Rust tooling and sidecar packaging/signing work.
- **PySide6 + embedded web view:** the current simplest Python-first prototype, but likely produces a larger bundle.
- **Installable local web app (PWA):** the lowest-cost interim step, but does not provide the same managed-process lifecycle or native installer experience.

Choose based on a working Windows build first, then verify macOS and Linux packaging. Do not commit to a framework until the prototype can reliably start, stop, and recover the Python engine on a clean machine.

## Delivery stages

### Stage 1 — improve the existing graphical workflow

- Make the first-run path obvious: start the included receiver, open the UI, select a sample scenario, run it, and open the report.
- Improve empty states and actionable error messages.
- Add a guided scenario form for the most common fields while preserving an advanced YAML editor/import path.
- Keep all run controls loopback-only in the initial beginner workflow.
- Add UI tests for startup, scenario selection, preflight, execution, history, and report downloads.

### Stage 2 — stabilize the local app boundary

- Separate UI-facing operations from internal implementation details.
- Define and test health/readiness and graceful-shutdown behavior.
- Ensure the process binds only to 127.0.0.1 and rejects unexpected Host/Origin values.
- Add bounded request/response handling and clear handling of a stopped or crashed engine.
- Document data paths, backup, restore, and uninstall behavior.

### Stage 3 — desktop proof of concept

- Build a Windows desktop prototype that starts and supervises the local Python engine.
- Open the existing UI in an application window.
- Show startup errors and provide a reliable Quit action that stops the child process.
- Package a clean-machine test build without requiring a globally installed Python.
- Verify that closing the window cannot leave an unintended background listener running.

### Stage 4 — cross-platform beta

- Validate the packaging flow on Windows, macOS, and Linux.
- Add code signing/notarization only when distribution requirements and credentials are available.
- Provide version checks and a safe upgrade path that preserves user data.
- Publish checksums and installation instructions for each platform.

## First desktop MVP: acceptance criteria

The first public desktop build is ready only when a new user can:

- Install and open the application without manually installing Python.
- See a clear ready/not-ready state for the local engine.
- Run a bundled safe demo without contacting an external endpoint.
- Create or import a scenario and validate it before execution.
- Run against a local receiver and inspect delivery-level results.
- Open and export a sanitized report.
- Quit the app without leaving the local service running.

The MVP must not silently run tests against production, expose the local service to the network, or upload scenarios, payloads, reports, or secrets.

## Constraints and non-goals

- Keep the core install lightweight; desktop dependencies belong in a separate packaging layer.
- No paid hosting or mandatory account is required.
- No cloud sync, team workspace, remote receiver management, or production webhook relay in the first desktop release.
- Do not build a new frontend framework before validating the existing local UI with first-time users.
- Keep CLI and CI use fully supported; the desktop app is an additional interface, not a replacement.

### Windows TLS packaging policy

The Windows desktop candidate keeps Qt's native Schannel TLS backend (`qschannelbackend.dll`) and does not bundle Qt's optional OpenSSL backend. The desktop UI is local-only; remote webhook execution remains in the Python core/CLI. Python's own OpenSSL 3.0.16 runtime DLLs are retained for CPython's `_ssl` and `_hashlib` extensions. The build removes only `qopensslbackend.dll` and the extra Qt OpenSSL x64 DLL pair, then verifies the packaged Schannel backend and launches the frozen UI/report-download smoke test. This packaging change must pass a clean Windows build before it is treated as accepted release behavior.

## Windows artifact provenance snapshot — 9 December 2026

The final-main Windows Desktop Build [run 48331922519](https://github.com/blvxx/HookStorm/actions/runs/48331922519) completed on exact commit [`47bd1d1cafc0f0b58050b98e358c5949107a5ff1`](https://github.com/blvxx/HookStorm/commit/47bd1d1cafc0f0b58050b98e358c5949107a5ff1).

- Review artifact ID: `16299566966`.
- ZIP size: `331,616,065` bytes.
- ZIP SHA-256: `e589c99027d7ec635120204b532dfb0e61c6dfbc451a2f03a9a13788e506ae5e`.
- The archive contains 438 application payload files plus the manifest, CycloneDX SBOM and Qt component-map files. All 438 payload files were independently checked against the manifest; every byte size and SHA-256 matched.
- The CycloneDX 1.6 export contains 464 components and 107 dependency relationships. It is explicitly coverage-limited; it does not resolve every dynamic Qt plugin, WebEngine/Chromium subcomponent, operating-system dependency or embedded third-party library.
- The Qt/PySide/Shiboken map covers all 308 selected packaged paths (302 PySide6 and 6 Shiboken6). 307 files match one or more installed-distribution records by exact SHA-256 and size: 301 unique matches and 6 ambiguous matches; one generated `qt.conf` has no exact package-file match. All 308 per-file license statuses remain unresolved.
- The build environment records PySide6-Essentials 6.12.1, PySide6-Addons 6.12.1, PySide6-WebEngine 6.12.1.140 and Shiboken6 6.12.1. Their package-level PyPI expression is `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`; this does not select a distribution route or settle bundled module/Chromium obligations.

Detailed source and licensing evidence is maintained in [`LICENSING_AUDIT.md`](LICENSING_AUDIT.md) and [`WINDOWS_DESKTOP_ARTIFACT_AUDIT_2026-12-08.md`](WINDOWS_DESKTOP_ARTIFACT_AUDIT_2026-12-08.md). This artifact is evidence of a successful reproducible build and file integrity only. It is not a public release, complete SBOM, LGPL compliance determination, Qt Commercial entitlement, or authorization for paid/proprietary distribution.

**Gate 0 remains OPEN.** Before customer-facing or paid distribution, resolve build-matched Qt SBOM/notices, per-file license and WebEngine/Chromium third-party obligations, OpenSSL/CPython notices, the LGPL-versus-Commercial route, Inno Setup commercial-use/CI terms, rights provenance and qualified legal review where required. Complete clean-profile Windows install, upgrade, uninstall, data-retention, startup/shutdown and actual report-download acceptance independently of CI smoke checks.
