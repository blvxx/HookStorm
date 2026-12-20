# HookStorm — project audit

**Audit date:** 20 December 2026  
**Scope:** public repository structure, roadmap, package and interface boundaries, security guidance, tests/CI and current active feature work. This is a repository-level engineering review, not a penetration test, user study, legal opinion or production-readiness certification.

## Current shape

HookStorm is an alpha local-first webhook reliability testing and evidence-bounded incident investigation tool. One Python execution core is exposed through CLI, local browser UI, pytest integration, GitHub Action, MCP and an optional Windows desktop prototype. The source version is 0.1.0a5; PyPI installation is not enabled. The latest published GitHub pre-release remains v0.1.0a4.

The local browser UI now includes a built-in synthetic demo receiver bound only to IPv4 loopback on an ephemeral port. The receiver is owned by the Python UI service, has guarded status/start/stop endpoints, serializes stop against new run admission, and is closed when the UI server shuts down. The desktop server lifecycle manager is also integrated on main; the desktop is still a prototype, not a released application.

## Strengths

- Scenario validation, bounded retries, delivery execution, signing, assertions, local history and reports share the Python core.
- Local-first defaults are explicit: remote requests require opt-in; DNS pinning, Host/Origin checks, timeout bounds and response-size limits are documented.
- Deterministic failure injection supports repeatable testing of retries, duplicates, ordering and ambiguous acknowledgements.
- Investigation reports distinguish provider observations, local runs and receiver-side evidence; missing evidence does not become a confirmed root cause.
- History and ordinary reports use allow-lists and omit request payloads, response bodies and credential values.
- The guided UI has bilingual flows, preview-before-save YAML editing, contextual errors and browser regression coverage.
- Native report saving is progressively enhanced with the File System Access API; the standard blob-download path remains available.
- Receiver lifecycle regression tests now cover successful use, idempotent start/stop, startup failure cleanup, unexpected worker exit/restart, UI shutdown and stop/new-run serialization.

## Verified evidence

- Exact main code revision: `4ea968c8f16ec8c3e1ef5a849c4e1083527b58d4`.
- Chromium browser UI: [run 50630832827](https://github.com/blvxx/HookStorm/actions/runs/50630832827), 9/9 tests passed.
- Full CI: [run 50630832885](https://github.com/blvxx/HookStorm/actions/runs/50630832885). At the time of this audit update, Linux Python 3.11–3.14, Windows Python 3.12, macOS Python 3.12 pytest tests, MCP tests and artifact upload/download compatibility had passed. macOS and Windows wheel/sdist smoke tests were still running.
- Windows Desktop Build: [run 50630832867](https://github.com/blvxx/HookStorm/actions/runs/50630832867). Desktop lifecycle/package smoke tests passed; the self-contained application build was still running.
- Implementation provenance: the managed receiver implementation is on main in [48cad19](https://github.com/blvxx/HookStorm/commit/48cad19a925d06511a592f33da543e0029162073); desktop lifecycle supervision is on main in [3b8df13](https://github.com/blvxx/HookStorm/commit/3b8df1374f1abd259cd5223bb1e196b1a8b2c7b8); additional receiver lifecycle tests are in [3d59b57](https://github.com/blvxx/HookStorm/commit/3d59b5797716246251a1693e4a4091c920e2387c), with the lint correction in [4ea968c](https://github.com/blvxx/HookStorm/commit/4ea968c8f16ec8c3e1ef5a849c4e1083527b58d4).

## Gaps and risks

1. **Phase 2 manual UX acceptance:** first-run acceptance, real report saving, keyboard-only use, screen-reader announcements, narrow-screen layouts and real touch-device behavior still need dated hands-on results. Automated Chromium tests are not a substitute.
2. **Desktop clean-machine acceptance:** first install, upgrade, uninstall, data retention and report downloads still need a clean Windows profile/VM record. The current desktop output is a CI review artifact, not a supported release.
3. **Desktop rights/distribution:** the Windows build is unsigned. Qt/PySide6/WebEngine/Chromium component-license and notice review, OpenSSL/CPython notices and Inno Setup terms remain open. See `docs/LICENSING_AUDIT.md`; Gate 0 remains open.
4. **PR #274 — backup/restore:** it remains a draft branch based on `feat/desktop-server-lifecycle`, not main. Review/rebase or selectively port it only after backup, restore, rollback and data-retention invariants are reviewed. Backups may contain private evidence.
5. **Release/publishing:** PyPI Trusted Publishing and a public package release are not enabled. No claim of package availability from PyPI is permitted.
6. **Independent validation:** no verified independent team adoption or repeat-use study is recorded. Local fixtures and CI prove code behavior only.
7. **Hosted/commercial scope:** cloud sync, SaaS, telemetry, billing and customer account services remain outside the approved current strategy.

## Highest-value next work

1. Complete the remaining Phase 2 manual acceptance record, especially real browser downloads and accessibility.
2. Complete the Windows desktop build evidence, then run a clean-profile install/upgrade/uninstall and data-retention acceptance before considering a public desktop beta.
3. Review PR #274 against the current main lifecycle and backup/restore invariants; do not merge its stale base as-is.
4. Resolve desktop licensing/SBOM/notices before any proprietary or paid distribution.
5. Run independent hands-on validation and prioritize from observed repeat use, not idea volume.

## Source of truth

- `AGENTS.md` — repository operating rules.
- `docs/ROADMAP.md` — authoritative engineering phase order and acceptance criteria.
- `docs/DEVELOPMENT_PLAN.md` — execution checklist derived from the roadmap.
- `docs/PHASE-2-PLAN.md` / `docs/PHASE-3-PLAN.md` — detailed phase plans.
- `docs/PR_TRIAGE.md` — current open/closed PR decisions and dependency order.
- `docs/LICENSING.md` and `docs/LICENSING_AUDIT.md` — rights, component and distribution evidence.
