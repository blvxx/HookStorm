# HookStorm — development plan

**Plan date:** 2026-12-17  
**Authority:** `docs/ROADMAP.md` remains the canonical roadmap. This document turns its current priorities into an execution checklist; it does not supersede commercial or licensing gates.

## P0 — finish the guided local workflow

- [ ] Resolve and review the current browser-managed demo receiver change (PR #276); verify all CI jobs before merge.
- [ ] Run keyboard-only acceptance for first run, scenario creation, preflight, execution, history and report export.
- [ ] Check narrow viewport and touch interaction; verify focus order and visible focus.
- [ ] Complete screen-reader/semantic review of primary workflow controls and live progress announcements.
- [ ] Verify JSON/Markdown/HTML download behavior, filenames, MIME types and recovery messages in a real browser.
- [ ] Keep local receiver start/stop and run admission serialized; retain regression tests for lifecycle races.

**Exit:** all automated workflows green and manual acceptance results recorded with browser/OS versions and reproducible steps.

## P1 — desktop release candidate

- [ ] Complete clean Windows install, upgrade and uninstall smoke tests on a clean profile.
- [ ] Verify data retention/removal behavior and that uninstall does not remove user data unexpectedly.
- [ ] Finish Qt/PySide6 and installer licensing review already identified in the licensing audit.
- [ ] Produce reproducible build manifest, SBOM and dependency/component map; describe coverage limitations.
- [ ] Verify packaged application behavior offline and under non-admin user permissions.

**Exit:** release checklist, build provenance and licensing checks documented; no open high-risk installer defects.

## P2 — core quality and compatibility

- [ ] Maintain fixtures for every supported signature provider and malformed/duplicate YAML cases.
- [ ] Add regression tests for history migrations, report redaction and interrupted runs.
- [ ] Preserve YAML/CLI/result compatibility; use explicit schema migrations when required.
- [ ] Benchmark bounded concurrency and large-but-valid scenarios with repeatable fixtures.

## P3 — release and distribution readiness

- [ ] Prepare release notes, upgrade notes and a source/wheel smoke test.
- [ ] Validate package metadata and installation in isolated environments.
- [ ] Treat PyPI publishing as a separate explicitly approved action; do not publish automatically from roadmap work.
- [ ] Update README, changelog, case study and version references only after an actual release.

## Non-goals until gates pass

No hosted SaaS, telemetry, customer account service, payment provider, cloud workspace, production replay service, or proprietary Community-code split without the explicit roadmap, commercial and licensing approvals.
