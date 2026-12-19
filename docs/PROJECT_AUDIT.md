# HookStorm — project audit

**Audit date:** 19 December 2026  
**Scope:** public repository structure, roadmap, package and interface boundaries, security guidance, tests/CI and current active feature work. This is a repository-level engineering review, not a penetration test, user study, legal opinion or production-readiness certification.

## Current shape

HookStorm is an alpha local-first webhook reliability testing and evidence-bounded incident investigation tool. A shared Python core is exposed through CLI, local browser UI, pytest integration, GitHub Action, MCP and an optional Windows desktop prototype. The current source version is 0.1.0a5; PyPI installation is not enabled. The latest published GitHub pre-release remains v0.1.0a4.

## Strengths

- Scenario validation, bounded retries, delivery execution, signing, assertions, local history and reports share the Python core.
- Local-first defaults are explicit: remote requests require opt-in; DNS pinning, Host/Origin checks, timeout bounds and response-size limits are documented.
- Deterministic failure injection supports repeatable testing of retries, duplicates, ordering and ambiguous acknowledgements.
- Investigation reports distinguish provider observations, local runs and receiver-side evidence; missing evidence does not become a confirmed root cause.
- History and ordinary reports use allow-lists and omit request payloads, response bodies and credential values.
- The guided UI has bilingual flows, preview-before-save YAML editing, contextual errors and browser regression coverage.
- Native report saving is progressively enhanced with the File System Access API; the standard blob-download path remains available.
- Main CI covers Python 3.11–3.14 on Linux plus Python 3.12 on Windows and macOS. The full current-main CI and Chromium browser workflow have passed.

## Verified evidence

- Exact main code revision: `66d37d1de9bef26f2e7ad7894362c69a62307f7f`.
- Full CI: [run 50330400415](https://github.com/blvxx/HookStorm/actions/runs/50330400415), all seven jobs passed, including the rerun macOS/Python 3.12 job.
- Chromium browser UI: [run 50330400456](https://github.com/blvxx/HookStorm/actions/runs/50330400456), 9/9 browser tests passed.
- Windows desktop build: [run 50328868516](https://github.com/blvxx/HookStorm/actions/runs/50328868516) passed on the immediately preceding code revision `5bc0d630`. This does not establish clean-machine install/upgrade/uninstall acceptance.
- Native Save picker source checks cover invocation before network await, cancellation, stream creation/write/close/abort, bilingual status and the fallback download path. They do not replace manual file-save verification across browsers.

## Gaps and risks

1. **Phase 2 manual UX acceptance:** first-run, screen-reader, keyboard-only, narrow viewport and real-device touch checks still need dated results. Automated Chromium tests are not a substitute.
2. **Managed local demo receiver:** PR #276 contains distinct browser-managed receiver work. It remains unmerged and needs focused lifecycle, port ownership, cancellation, crash-recovery and safe-output review.
3. **Desktop process lifecycle:** PR #272 is a separate lifecycle candidate; PR #274 depends on its branch. Review and rebase these separately. Never merge the dependent backup/restore branch as a stale snapshot.
4. **Desktop rights/distribution:** the Windows build is unsigned and has no clean-machine acceptance. The Qt/PySide6/WebEngine/Chromium component-license and notice review, OpenSSL/CPython notices and Inno Setup terms remain open. See `docs/LICENSING_AUDIT.md`; Gate 0 remains open.
5. **Release/publishing:** PyPI Trusted Publishing and a public package release are not enabled. No claim of package availability from PyPI is permitted.
6. **Independent validation:** no verified independent team adoption or repeat-use study is recorded. Local fixtures and CI prove code behavior only.
7. **Hosted/commercial scope:** cloud sync, SaaS, telemetry, billing and customer account services remain outside the approved current strategy.

## Highest-value next work

1. Close the remaining Phase 2 manual acceptance record, especially real browser downloads and accessibility.
2. Review PR #276's managed demo receiver lifecycle and port only its unique, safe parts.
3. Review PR #272 desktop lifecycle, then assess dependent PR #274 separately.
4. Resolve desktop licensing/SBOM/notices and clean-machine lifecycle gates before any distribution decision.
5. Run independent hands-on validation and prioritize from observed repeat use, not feature volume.

## Source of truth

- `AGENTS.md` — repository operating rules.
- `docs/ROADMAP.md` — canonical engineering phase order and acceptance criteria.
- `docs/DEVELOPMENT_PLAN.md` — execution checklist derived from the roadmap.
- `docs/PHASE-2-PLAN.md` / `docs/PHASE-3-PLAN.md` — detailed active phase plans.
- `docs/LICENSING.md` and `docs/LICENSING_AUDIT.md` — rights, component and distribution evidence.
