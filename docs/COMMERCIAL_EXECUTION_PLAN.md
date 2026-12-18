# HookStorm Commercial Execution Plan

**Status:** Validation-first operating plan; no commercial tier is released.  
**Last checked:** 18 December 2026  
**Canonical engineering plan:** [ROADMAP.md](ROADMAP.md)

> This is the shared execution runbook for the project owner and every AI coding agent. It turns the open-core strategy into ordered work and decision gates. It does not claim that customers, revenue, paid plans, or commercial infrastructure exist.

## 1. Source of truth and document responsibilities

Use these documents together; do not create a competing roadmap:

| Document | Authority |
|---|---|
| [ROADMAP.md](ROADMAP.md) | Engineering phases, phase order, architecture, acceptance criteria, current implementation status |
| [COMMERCIAL_STRATEGY.md](COMMERCIAL_STRATEGY.md) | Open-core thesis, target segments, edition hypotheses, commercial boundaries |
| **This document** | Order of commercial work, go/no-go gates, current commercial status, agent execution rules |
| [LICENSING.md](LICENSING.md) | Existing MIT rights, contribution policy, and restrictions on future proprietary work |
| [LICENSING_AUDIT.md](LICENSING_AUDIT.md) | Preliminary rights/dependency review and unresolved distribution checks |
| [user-validation.md](user-validation.md) | Independent tester experiment, interview questions, evidence record |
| [PAID_PRODUCT_SPEC.md](PAID_PRODUCT_SPEC.md) | Proposed Pro / Team / Enterprise value and release sequence |
| [SUBSCRIPTIONS_ARCHITECTURE.md](SUBSCRIPTIONS_ARCHITECTURE.md) | Provider-neutral subscription design and local prototype boundaries |
| [WORKSPACE_ANALYTICS_UX_SPEC.md](WORKSPACE_ANALYTICS_UX_SPEC.md) | Design-only analytics dashboard proposal; not implementation approval |
| [ACCOUNT_IDENTITY_ARCHITECTURE.md](ACCOUNT_IDENTITY_ARCHITECTURE.md) | Design-only account and tenant security proposal; not implementation approval |
| [launch-plan.md](launch-plan.md) | Public communication and launch preparation |

If documents appear to conflict, ROADMAP.md controls engineering phase order; LICENSING.md controls the repository's stated licensing boundaries; this plan controls the commercial gate sequence. Do not silently override another document—propose a reviewed change.

## 2. Current verified baseline

The following is the repository's verified state as checked on 18 December 2026:

| Area | Verified position |
|---|---|
| Product | Local-first webhook reliability testing and evidence-bounded incident investigation |
| Lifecycle | Alpha |
| Source version | **0.1.0a5** in pyproject.toml and README |
| GitHub release | README identifies **v0.1.0a4** as the latest published pre-release |
| PyPI | README says PyPI installation is not enabled |
| Community license | MIT; keep existing published code and notices under their current terms |
| Existing product value | CLI, local browser UI, scenario runner, reports/history, integrations, pytest/CI and optional MCP workflows are already in the public repository |
| Desktop | Prototype/build for review, not a stable public desktop release; latest inspected final-main artifact remains from 9 Dec on 47bd1d1, not current 3274d08b |
| Latest product-code CI snapshot | `3274d08b`: [7/7 matrix + MCP jobs passed](https://github.com/blvxx/HookStorm/actions/runs/50268403162); wheel/sdist build and installed smoke passed; [4 Chromium UI tests passed](https://github.com/blvxx/HookStorm/actions/runs/50268403409) |
| Documentation-only sync at status check | `d484e1cc` was a docs-only head after the verified code snapshot; its [Chromium run](https://github.com/blvxx/HookStorm/actions/runs/50288974834) passed and [full CI](https://github.com/blvxx/HookStorm/actions/runs/50288974886) was queued at that check. Further commits in this documentation update also changed docs only. |
| Independent demand | Not yet demonstrated in the user-validation document |
| Pro / Enterprise | Hypotheses only; not released |
| Pricing / revenue | No approved price or revenue claim is recorded |

Do not turn planned capabilities into present-tense marketing claims. Re-check the files above before publishing any status statement.

## 3. Positioning and first buyer

### Product promise

> Test whether your webhook handler stays correct when delivery is unreliable — before you trust it in production.

The first use case to demonstrate is a receiver that commits a business change but loses the HTTP acknowledgement. The retry must not apply the same business effect twice. This is tangible, explainable, and can be demonstrated safely with synthetic data.

HookStorm is a **test runner and investigation toolkit**. It is not a webhook relay, inbox, message broker, production gateway, provider delivery service, or general monitoring platform. Never promise universal exactly-once delivery.

### Initial audience

Prioritize, in this order:

1. Python backend engineers who own inbound webhook handlers for payments, orders, subscriptions, or account events.
2. SaaS integration developers who maintain provider callbacks and idempotency behavior.
3. QA/reliability engineers who need repeatable webhook failure scenarios in CI.
4. Platform/support engineers who investigate delivery incidents using receiver-side evidence.

Do not broaden to every developer or every programming language before Python-first onboarding and repeated use are validated.

## 4. Open-core product boundary

### Community — current product

- Keep the existing public Community code under its published MIT license.
- Keep the current CLI, local execution core, local UI, reports/history, provider formats, pytest/CI integrations and investigation capabilities useful.
- Do not retroactively move existing MIT features behind a paywall.
- Do not add mandatory accounts, telemetry, cloud dependencies or implicit remote traffic to the local-first core.
- Preserve license notices and third-party attributions.

MIT permits commercial use of the already-published code, including commercial forks. Do not claim that the current license prevents others from selling a fork. The official product must earn preference through trusted maintenance, brand, releases, support, and distinct future value—not through obscurity.

### Potential paid value — hypotheses only

| Offer | Potential buyer value | Release gate |
|---|---|---|
| Support / onboarding package | Help adapting scenarios to a team's receiver, CI and release process | Gate 1 validates a repeated problem; support capacity and scope are explicit |
| Pro | Team workspaces, shared project history, collaboration, reports, notifications or managed scheduling | Gate 2 proves recurring team value; Gate 3 approves hosted data/security architecture |
| Enterprise | Controlled self-hosting/deployment, organization controls, auditability, SSO and support commitments | Rights audit, security review, real buyer demand, tested packaging and contractual readiness |

These are not current products. No feature, SLA, support response time, SSO, hosted history or self-hosted package may be advertised as available until it exists and has passed the relevant release checks.

**Recommended sequence to test, not a final business decision:** begin with a narrowly scoped paid onboarding/support pilot if users demonstrate a concrete need. It tests willingness to pay without first building a hosted control plane. Consider Pro/Enterprise software only after repeated demand explains why a service package is insufficient.

## 5. Commercial decision gates

Gate 0 (rights/distribution) and Gate 1 (independent validation) can proceed in parallel. Gate 2 requires Gate 1; proprietary implementation or distribution requires Gate 0 plus the applicable later gates. A gate remains blocked while its own prerequisites are open.

### Gate 0 — rights, dependencies and distribution

**Current status: OPEN.** See [LICENSING_AUDIT.md](LICENSING_AUDIT.md).

Before proprietary code, a paid desktop binary, or a dual-licensing promise:

- [ ] Confirm the rights chain for substantial code, tests, docs, diagrams, artwork and generated assets; check employment, client, contractor and AI-assisted source obligations where relevant.
- [ ] Reconcile the HookStorm Contributors copyright/author metadata with the actual rights-holder evidence. Do not rewrite notices until supported.
- [ ] Review the actual PySide6/Qt modules and plugins included in the Windows bundle; decide on a compliant LGPL route or an appropriate commercial Qt license.
- [ ] Re-check Inno Setup commercial-use terms and the CI compiler-use position before paid installer distribution.
- [ ] Resolve the transitive dependency inventory: generate a reproducible resolved dependency export for core, dev, MCP and desktop.
- [ ] Generate a release SBOM (SPDX or CycloneDX) and a THIRD_PARTY_NOTICES.md/license-text package appropriate to the actual distribution.
- [ ] Review bundled native libraries and files collected by PyInstaller, not only pyproject.toml.
- [ ] Check HookStorm name, logo, domain and brand-use position before investing in a proprietary brand offer.
- [ ] Obtain qualified legal review where rights or licensing obligations remain unclear.

**Gate 0 pass condition:** P0 provenance and distribution questions are resolved with recorded evidence; the relevant release artifact has a checked dependency/SBOM/notices inventory. A GitHub commit history alone is not proof of legal ownership.

Do not change LICENSE, pyproject.toml license metadata, copyright notices or contributor terms as a shortcut. Do not create a private repository and copy code into it before rights and dependency checks are approved.

### Gate 1 — independent user validation

**Current status: NOT PASSED.** Independent demand is not yet demonstrated in [user-validation.md](user-validation.md).

Run the two-week experiment defined there:

| Measure | Target | What counts |
|---|---:|---|
| Personalized invitations | 15 | Relevant Python/backend engineers who actually own webhook receivers |
| Substantive conversations | 5 | Specific current pain and workaround are understood |
| Independent hands-on runs | 3 | People outside the project install and complete the local demo |
| Application-level validation | 1+ | A tester adapts a scenario to an isolated receiver they own/control |
| Strong continuation signal | 1+ | Repeat run, CI adoption, or a concrete blocker they ask to resolve |

Rules:

- Demonstrate the committed-side-effect/lost-acknowledgement case first.
- Use only a local or isolated staging endpoint with synthetic data and explicit authorization.
- Record outcomes in user-validation.md; distinguish observed behavior from opinions.
- Ask about the current workflow, friction, application-level result, repeat intent and blockers.
- Do not count stars, impressions, downloads, compliments or hypothetical "I would use it" statements as validation.
- Do not publish customer names, logos, quotes or results without permission.
- Do not mass-message, scrape contacts, manufacture engagement or make claims based on unverified feedback.

**Gate 1 pass condition:** the experiment's hands-on and application-level evidence is recorded, with at least one credible continuation signal. If the experiment fails, narrow the product or pause commercial expansion; do not respond by building more features automatically.

### Gate 2 — paid-value validation

**Current status: BLOCKED by Gate 1.**

Only after Gate 1 passes:

- [ ] Interview teams that actually completed an application-level test.
- [ ] Identify the budget owner separately from the end user and technical evaluator.
- [ ] Identify the recurring task, current cost/workaround, frequency and consequence of failure.
- [ ] Test whether the buyer needs support, self-hosting, team collaboration, shared history or a managed service.
- [ ] Compare the cost of delivery, support, security, hosting, retention, backups and acquisition.
- [ ] Record explicit willingness-to-pay evidence, procurement constraints and reasons to decline.
- [ ] Compare support-led, Pro subscription and Enterprise agreement models.

**Do not set or publish prices before this work.** A hypothetical price reaction is not a sale. Do not create a pricing page or claim an available paid plan without an approved offer.

### Gate 3 — product, security and operations design

**Current status: BLOCKED for hosted/production functionality by Gates 0–2.**

The UX and identity architecture documents are non-binding design proposals created for review. They do not pass Gate 0, Gate 1 or Gate 2, do not satisfy the complete Gate 3 security/operations review, and do not authorize any hosted code, provider integration, account provisioning or collection of customer data.

**Owner-authorized narrow exception:** local-only, provider-neutral domain prototypes may be developed in `services/subscription-core/` and `services/team-workspace/`. The workspace package may model opaque local identities, roles, hashed single-use invitations, projects, sanitized run summaries and append-only audit events in local SQLite. Both packages are public MIT code; neither contains a provider connection, checkout, public endpoint, identity service, hosted storage, telemetry or production access enforcement. This exception does not pass Gate 0, Gate 1, Gate 2 or Gate 3 and must not be used to provision real customers.

Before implementing hosted or proprietary functionality:

- [ ] Write a narrowly scoped PRD from validated buyer requirements.
- [ ] Write a threat model and data-flow diagram.
- [ ] Define tenant isolation, authentication, authorization, roles, secrets management and audit events.
- [ ] Define data minimization, retention, export, deletion, backup, restore and incident response.
- [ ] Keep the existing Python execution core as the sole source of scenario validation, delivery, retries, signing, assertions and safety policy.
- [ ] Use adapters/service boundaries; do not fork or reimplement the runner in a paid service, desktop UI or MCP adapter.
- [ ] Define billing, entitlements, licensing, upgrades, support scope and customer terms.
- [ ] Make telemetry explicit, opt-in and separately reviewed; never add hidden telemetry to Community.
- [ ] Keep customer payloads, response bodies, authorization headers and secrets out of hosted systems by default.

No cloud sync, centralized run history, scheduled remote testing or customer-data ingestion is authorized by this plan alone. Live/sandbox payment-provider connections, checkout, public billing endpoints and production entitlement enforcement remain blocked until provider eligibility and the applicable legal/security gates are approved.

### Gate 4 — limited paid pilot

**Current status: BLOCKED by Gates 0–3.**

Only after a real buyer, bounded scope and operational capacity exist:

- [ ] Agree the pilot scope, supported workflow, price, duration and success criteria in writing.
- [ ] Define support ownership, response expectations, escalation and exclusions.
- [ ] Agree data handling, retention, deletion and security responsibilities before receiving customer data.
- [ ] Measure activation, time to first useful run, repeat use, CI adoption, support effort and renewal intent.
- [ ] Label the result a pilot; do not call it general availability.
- [ ] Make a documented go/no-go decision before expanding the offer.

## 6. Engineering sequence and dependencies

Commercial urgency does not reorder the engineering roadmap. Use ROADMAP.md for the live status and acceptance criteria.

1. Complete the active engineering phase gates, including manual browser/accessibility acceptance where still open.
2. Complete evidence-bounded investigation requirements without weakening provider/receiver proof boundaries.
3. Stabilize the desktop lifecycle and distribution only after the actual packaging/license checks are addressed.
4. Complete release quality: synchronized version/changelog/tag/assets, PyPI Trusted Publishing only after ownership/OIDC/environment verification, pinned GitHub Action, pytest and MCP compatibility tests.
5. Run Gate 1 independent validation.
6. Run Gate 2 paid-value validation only if Gate 1 passes.
7. Design and implement Gate 3/4 scope only after the corresponding decisions are approved.

Do not confuse CI passing, a GitHub pre-release, a working demo or repository stars with independent adoption or commercial readiness.

## 7. Metrics and evidence

Track evidence that reflects product use:

- time from clean install to first successful demo;
- independent installs and completed local demos;
- independent application-level scenarios;
- repeat runs and CI adoption;
- observed gaps found or existing controls confirmed;
- recurring user blockers and their resolution;
- pilot activation, retention, support hours and renewal intent if a pilot exists.

Keep evidence minimal and privacy-safe. Use anonymous tester IDs unless a tester explicitly agrees to be identified. Never store production payloads, credentials or customer logs in the repository.

## 8. Shared execution rules for AI agents

Every AI agent working on HookStorm must:

1. Read AGENTS.md, ROADMAP.md, this file, COMMERCIAL_STRATEGY.md, LICENSING.md, LICENSING_AUDIT.md and the relevant validation/launch document before making a commercial change.
2. Check the current default branch, recent commits, open PRs and relevant CI before editing; do not assume a prior chat summary reflects current GitHub state.
3. Work on a focused branch and use a reviewable PR for non-trivial changes.
4. Update this plan and the relevant source document only when backed by a commit, test result, CI run, release, or recorded user evidence.
5. Use exact status labels: planned, implemented, locally tested, CI verified, released, gate passed, or blocked.
6. Never fabricate testers, interviews, customer logos, adoption, benchmarks, revenue, prices or legal clearance.
7. Never change the existing MIT license, ownership metadata, copyright notices or contribution terms without an explicit reviewed task and the checks in LICENSING.md.
8. Never start paid infrastructure, hosted storage, telemetry, billing, a proprietary code copy or a dual-licensing process before its gates pass.
9. Do not publish to PyPI, create external accounts, purchase licenses, contact prospects, send marketing messages or disclose project/user information without explicit authorization for that specific external action.
10. Preserve backwards compatibility, one execution core, local-first safety, privacy and evidence boundaries.

### Immediate next action

The next commercial milestone remains **Gate 1 preparation and execution**, while the engineering roadmap and Gate 0 rights work continue in parallel. The local-only subscription/workspace increments #203 and #206–#210 remain merged: subscription domain, Team workspace domain, strict signature-flag validation, Team entitlement bridge, Pro personal-workspace facade and read-only workspace trends. PR #215 and PR #222 are merged: paid entitlements fail closed before the period starts and whenever either billing-period boundary is missing. PR #219 is merged: Windows desktop now uses focused Qt collection and a CI guard for known Qt 6.12 GPL-only components; this is a packaging improvement, not legal clearance or a public desktop release. PR #217 merged the refreshed Gate 1 checklist link. These remain public MIT prototypes or CI review builds; none is live billing, a hosted service, production authorization, a released paid feature, or evidence that customers will pay. PR #223 now also has a restart-persistence regression test for AMBIGUOUS event IDs and conflict receipts; its Subscription Core and Team Workspace workflows passed on the updated commit, while the full CI matrix is queued. PR #227 adds a reproducible Windows desktop build manifest; the latest Windows Desktop Build workflow passed, while its general CI run is queued. The manifest improves artifact traceability but is not an SBOM or license clearance. The analytics UX and account/identity documents are design proposals only. Gate 0 must pass before proprietary distribution, dual-licensing promises or a paid desktop binary; it does not block testing the existing MIT Community product. Run the existing two-week validation experiment in user-validation.md with synthetic data and record evidence. Do not build hosted Pro/SaaS functionality or invent pricing before the evidence gates.

Active GitHub trackers: [#201 — Windows Qt bundle and distribution audit](https://github.com/blvxx/HookStorm/issues/201) and [#202 — independent user validation](https://github.com/blvxx/HookStorm/issues/202).

## 9. Status snapshot and change log

### 8 December 2026 — execution plan established

- Added this shared operating plan and linked it from the agent instructions and product/commercial roadmaps.
- Reconfirmed the documented MIT Community boundary and the alpha / pre-PyPI baseline.
- Gate 0 remains open; the licensing audit still lists unresolved provenance, Qt/Inno Setup, transitive dependency, SBOM and notices work.
- Gate 1 remains unpassed; independent demand is not demonstrated in the validation record.
- Gates 2–4 remain blocked. No paid tier, price, hosted service, customer adoption or revenue is claimed.
- The provider-neutral subscription-domain prototype was merged in PR #203. The isolated local Team workspace domain prototype is in PR #206. Neither represents live billing, a provider integration, production access enforcement, hosted storage, a released paid feature or a passed commercial gate.
- This work records technical groundwork only; it does not mark a commercial gate as passed.

### 8 December 2026 — subscription and focused desktop changes merged

- PR #215 merged as `559cd66`: paid entitlements are denied before a future `current_period_starts_at` boundary.
- PR #222 merged as `8ac7b7d`: paid entitlements now also fail closed when either billing-period start or end is missing. Subscription Core, Team Workspace and the full CI matrix passed.
- PR #219 merged as `9cdb327`: the Windows desktop build no longer uses package-wide PySide6/Shiboken collection. The focused QtQml/QtGui hooks, GPL-only filename audit, packaged EXE smoke checks and installer compilation passed on Windows workflow [48131800361](https://github.com/blvxx/HookStorm/actions/runs/48131800361). The artifact is a CI review build, not a public desktop release; Gate 0 remains open for SBOM, native dependency provenance/notices, LGPL or Qt Commercial Edition decision, Inno Setup review and clean-profile acceptance.
- PR #217 merged as `38e92d7`, correcting the Gate 1 validation checklist link. PR #214 is merged, but the 0.1.0a5 tag and GitHub release have not been published.
- Commercial gates are unchanged: Gate 0 remains open, Gate 1 remains unpassed, and Gates 2–4 remain blocked.

### 8 December 2026 — conflicting provider event duplicates under review (PR #223)

- A repeated `provider + event_id` is treated as a duplicate only when event type and payload fingerprint match. Conflicting repeats return AMBIGUOUS, do not apply a second subscription snapshot, and retain only allowlisted conflict metadata in a separate table.
- Subscription Core and Team Workspace workflows passed. The full CI matrix is still running; this prototype is not a production billing endpoint or live payment integration.

### 8 December 2026 — Windows build manifest under review (PR #227)

- PR #227 adds a JSON manifest with file hashes and PE-image metadata to the Windows desktop artifact. The latest Windows Desktop Build workflow passed on the PR head; the general CI run is queued.
- This is a build inventory and traceability improvement, not an SBOM, a complete transitive dependency map, or legal license clearance. Gate 0 remains open.


### 18 December 2026 — verified source and CI baseline

- Current source snapshot: [`3274d08b`](https://github.com/blvxx/HookStorm/commit/3274d08bef581962241d6d7488d28a27d2d37345), package version `0.1.0a5`; latest published pre-release remains `v0.1.0a4`.
- Full current-main CI [50268403162](https://github.com/blvxx/HookStorm/actions/runs/50268403162) passed all seven jobs, including the supported Linux/Windows/macOS Python matrix and MCP tests. It also built and checked wheel/sdist and ran isolated installed-distribution smoke tests. Current-main Chromium UI run [50268403409](https://github.com/blvxx/HookStorm/actions/runs/50268403409) passed four tests.
- No new Windows desktop artifact was verified for this main SHA; the last inspected final-main artifact remains from 9 December on `47bd1d1`. The clean-machine install/upgrade/uninstall and component licensing checks remain open.
- Commercial status is unchanged: Gate 0 OPEN; Gate 1 NOT PASSED; Gates 2–4 BLOCKED. CI does not count as independent product validation or legal clearance.

## 11. References

- [Paid product specification](PAID_PRODUCT_SPEC.md)
- [Subscriptions architecture](SUBSCRIPTIONS_ARCHITECTURE.md)
- [Team workspace architecture](TEAM_WORKSPACE_ARCHITECTURE.md)
- [Product roadmap](ROADMAP.md)
- [Commercial strategy](COMMERCIAL_STRATEGY.md)
- [Licensing and contributor rights](LICENSING.md)
- [Preliminary licensing audit](LICENSING_AUDIT.md)
- [User validation plan](user-validation.md)
- [Launch and promotion plan](launch-plan.md)
- [AI agent instructions](../AGENTS.md)

## 11. Verified implementation update — 9 December 2026

The following changes are merged to `main`:

- [PR #231](https://github.com/blvxx/HookStorm/pull/231) — merge commit `f42e5b9`: provider-event deduplication now distinguishes matching repeats from conflicting or unverifiable repeats. Conflicts are marked ambiguous, the second subscription snapshot is not applied, and only allowlisted metadata is retained in the conflict-receipt table. The SQLite upgrade preserves existing subscription state. Subscription Core and Team Workspace prototype workflows passed on this commit ([run 48194135458](https://github.com/blvxx/HookStorm/actions/runs/48194135458) and [run 48194135333](https://github.com/blvxx/HookStorm/actions/runs/48194135333)). The post-merge main-branch matrix passed on [run 48194135384](https://github.com/blvxx/HookStorm/actions/runs/48194135384).
- [PR #237](https://github.com/blvxx/HookStorm/pull/237) — merge commit `68121da`: saved run, investigation and report routes distinguish a genuinely missing record (404) from a failed local-history read (500), while keeping private database diagnostics out of browser responses. The PR-head matrix, webhook integration and Windows Desktop Build passed. The post-merge main-branch matrix also passed on [run 48194248359](https://github.com/blvxx/HookStorm/actions/runs/48194248359), and the main webhook integration passed on [run 48194248334](https://github.com/blvxx/HookStorm/actions/runs/48194248334).
- [PR #239](https://github.com/blvxx/HookStorm/pull/239) — merge commit `2d7ee15`: the Windows desktop bundle now selects Qt's native Schannel TLS backend and removes the optional Qt OpenSSL backend/files, while retaining the separate OpenSSL runtime required by CPython. The PR-head CI matrix and Windows desktop build passed. Main-branch CI passed on [run 48194259360](https://github.com/blvxx/HookStorm/actions/runs/48194259360), and webhook integration passed on [run 48194259310](https://github.com/blvxx/HookStorm/actions/runs/48194259310).
- [PR #242](https://github.com/blvxx/HookStorm/pull/242) — merge commit `5f0121c`: adds a SHA-256 native DLL source-candidate inventory to the Windows build manifest. The PR-head CI matrix and Windows Desktop Build passed; the directly inspected artifact confirms Qt Schannel is present, the optional Qt OpenSSL backend and 3.5.9 pair are absent, and the retained CPython OpenSSL 3.0.16 pair matches `Python/3.12.10/x64/DLLs` by exact hash. The Windows artifact audit and evidence limitations are recorded in [PR #243](https://github.com/blvxx/HookStorm/pull/243), now merged into `main` as `759a0b3`. The post-merge main-branch CI matrix for exact commit `5f0121c` completed successfully on [run 48204086198](https://github.com/blvxx/HookStorm/actions/runs/48204086198).

Commercial status is unchanged: Gate 0 remains OPEN; Gate 1 is NOT PASSED; Gates 2–4 remain BLOCKED. Subscription Core and Team Workspace are local, provider-neutral MIT prototypes. There is no live billing provider, checkout, hosted identity, hosted storage, production entitlement enforcement, released Pro/Team/Enterprise plan, or verified willingness-to-pay. Do not describe the prototypes as paid products.

The latest published GitHub pre-release remains `v0.1.0a4`. Source version `0.1.0a5` is not tagged or published; PyPI publication and a public desktop release remain disabled. The Schannel change plus manifest source inventory improve the build candidate but do not close Gate 0: a complete native-dependency SBOM and notices, Qt/QtWebEngine component license mapping, retained CPython OpenSSL license/notices, Inno Setup terms, and clean-machine lifecycle acceptance remain open.

The next commercial action remains the independent Gate 1 user-validation experiment in [user-validation.md](user-validation.md). Record only real independent hands-on runs and application-level evidence. CI, merged PRs, and internal prototype tests do not count as customer validation.


## 12. Verified Windows licensing audit update — 9 December 2026

- [PR #243](https://github.com/blvxx/HookStorm/pull/243) merged into `main` as `759a0b339153af1087dd5f4bb95640aa8a7c0b0c` after all seven PR-head CI checks passed.
- `docs/LICENSING_AUDIT.md` records the inspected PR #242 Windows artifact evidence: Qt Schannel is present; the optional Qt OpenSSL backend and separate OpenSSL 3.5.9 pair are absent; the retained CPython OpenSSL 3.0.16 DLL pair matches the runner's Python DLL directory by exact SHA-256.
- The audit keeps the evidence boundaries explicit: the build-environment distribution inventory is not a complete SBOM; a hash match is not upstream license approval; and the inspected artifact still has a third-party license/notice evidence gap.
- The full main-branch CI matrix for merge commit `759a0b3` completed successfully: all 7 jobs passed in [run 48215168675](https://github.com/blvxx/HookStorm/actions/runs/48215168675), including Windows and macOS.
- Commercial gates are unchanged: Gate 0 remains OPEN, Gate 1 is NOT PASSED, Gates 2–4 remain BLOCKED. The latest published pre-release remains `v0.1.0a4`; `v0.1.0a5` is not published.

## 13. Windows runtime baseline updated to CPython 3.14.11 — PR #246

- [PR #246](https://github.com/blvxx/HookStorm/pull/246) merged into `main` as `851f5b2`. Windows Desktop Build [run 48216988692](https://github.com/blvxx/HookStorm/actions/runs/48216988692) and all seven standard PR CI jobs passed.
- The workflow downloads the official CPython 3.14.11 Windows x64 installer from python.org and verifies SHA-256 `6151191bc5710e215e92edd214056313415330105e563c8028b78054539dabae` against the official SPDX SBOM before execution. The runtime guard confirms Python 3.14.11 and OpenSSL 3.5.10.
- Artifact ID `16243996488`, ZIP SHA-256 `9aa35c2c55727c2fe278b8dbac2773a580e462170d1b17cc63f5cc5de1c266b1`; all 440 payload files matched their manifest size and SHA-256.
- The bundle contains CPython OpenSSL 3.5.10 DLLs whose hashes match candidates under the `python_dlls` inventory root. Qt Schannel is present and the optional Qt OpenSSL backend is absent. EXE smoke tests, Qt audit, Inno Setup installer compilation and manifest generation passed.
- This is a PR merge-ref CI artifact, not a public release or a Windows Desktop Build on the final main SHA. The checked-in Windows workflow blob is identical to the workflow used in the inspected artifact.
- Gate 0 remains OPEN: only two explicit license texts (HookStorm and Pluggy) were found in the app bundle; full SBOM/notices, OpenSSL Apache 2.0 notices, Qt/WebEngine/PDF licensing route, Inno Setup terms and clean-profile acceptance remain unresolved. `v0.1.0a5` remains untagged and unpublished.
- Post-merge main CI for `851f5b2` completed successfully: all 7 jobs passed in [run 48219749334](https://github.com/blvxx/HookStorm/actions/runs/48219749334).

## 14. Unused Qt PDF runtime removed from Windows desktop bundle — PR #248

- [PR #248](https://github.com/blvxx/HookStorm/pull/248) merged into `main` as `6b062c4`. The optional `desktop` extra now installs `PySide6_Essentials` and `PySide6_WebEngine` directly; WebEngine resolves its required Addons dependency. The broad `PySide6` metapackage and separate `PySide6_Pdf` distribution are no longer installed.
- The Windows workflow verifies the installed dependency set; the Qt bundle audit rejects `QtPdf.pyd`, `Qt6Pdf.dll` and `qpdf.dll`.
- PR CI passed 7/7, webhook scenarios passed, and Windows Desktop Build [run 48220275949](https://github.com/blvxx/HookStorm/actions/runs/48220275949) completed successfully: dependency guard, desktop tests, PyInstaller, Schannel, Qt audit, packaged EXE smoke tests, Inno Setup, manifest and artifact upload.
- Artifact ID `16244688340`, ZIP SHA-256 `98e0bf49aba439b0bc8651900ed75826357376d64f42245a917a8bd1bc90ec6f`, size 331,551,966 bytes. All 438 payload files matched the manifest by size and SHA-256; the installer is present.
- The bundle contains Essentials/Addons/WebEngine/Shiboken only. The PDF distribution and three PDF runtime files are absent. Qt WebEngine, Schannel and OpenSSL 3.5.10 remain present. Compared with the preceding artifact, the ZIP is 4,203,615 bytes smaller and has two fewer entries.
- This is a PR merge-ref artifact, not a public desktop release or a Windows build from final main. All relevant build-input Git blobs were checked and match final main.
- Gate 0 remains OPEN: LGPL/Qt Commercial decision, WebEngine/Chromium and OpenSSL notices, complete SBOM, Inno Setup terms and clean-profile acceptance are unresolved. `v0.1.0a5` remains unpublished.
- Post-merge main CI for `6b062c4` is in [run 48221225920](https://github.com/blvxx/HookStorm/actions/runs/48221225920); webhook integration passed in [run 48221225965](https://github.com/blvxx/HookStorm/actions/runs/48221225965).

## 15. Windows artifact built from the exact final main SHA — 9 December 2026

- After PR [#250](https://github.com/blvxx/HookStorm/pull/250), Windows Desktop Build runs on relevant `push` events to `main`, enabling a manifest from the final main commit rather than only a PR merge ref.
- On commit `1eb7540885b32ee58f905d3233238958f807f30a`, the full main CI matrix passed 7/7 on [run 48222257156](https://github.com/blvxx/HookStorm/actions/runs/48222257156), and Windows Desktop Build passed on [run 48222257177](https://github.com/blvxx/HookStorm/actions/runs/48222257177).
- Artifact ID `16247096407`, ZIP size 331,476,100 bytes, SHA-256 `f5bc331048c6b14ae22be65450fa21da8c722af16f23d94b192da7700fc43956`. All 438 payload files matched the manifest by size and SHA-256; its source is `refs/heads/main` at the exact `1eb7540...` SHA.
- The artifact retains CPython 3.14.11/OpenSSL 3.5.10, Qt WebEngine and Schannel; the broad PySide6 metapackage/PySide6_Pdf, PDF runtime and Qt OpenSSL backend are absent. The installer is included.
- This is the first recorded Windows build directly from final main. It remains a CI artifact, not a public release or legal clearance. Only two explicit license texts (HookStorm and Pluggy) are present; Gate 0 stays OPEN.
- `v0.1.0a5` remains untagged and unpublished.

## 16. CycloneDX export added to Windows artifacts — PR #252

- [PR #252](https://github.com/blvxx/HookStorm/pull/252) merged into `main` as `995142b`. The Windows Desktop Build now generates `HookStorm-build-sbom.cdx.json` (CycloneDX 1.6) after the manifest and uploads it with the app/installer/manifest.
- Windows PR build [run 48225958413](https://github.com/blvxx/HookStorm/actions/runs/48225958413) passed, including 12 exporter tests. Artifact ID `16248450131`, ZIP SHA-256 `e794bcc19242471b00caf0ea2ca3656fa36e464bda7e68bf02d778efbef9702b`; all 438 payload files matched their manifest size/hash records.
- The SBOM has 464 components (438 file components + 26 build-environment Python distributions) and 107 static-import relationships. All file hashes match the manifest; dependency references resolve; the embedded manifest digest is correct.
- The export is explicitly partial/incomplete. It is not a complete SBOM or legal opinion; unknown native dependencies/licenses remain unresolved. Gate 0 remains OPEN.
- The inspected artifact is from the PR merge ref `refs/pull/252/merge`. The post-merge Windows Desktop Build on exact main SHA `995142b` in [run 48319244088](https://github.com/blvxx/HookStorm/actions/runs/48319244088) is still running at Inno Setup; the final-main SBOM has not yet been downloaded or verified. Main CI [run 48319244000](https://github.com/blvxx/HookStorm/actions/runs/48319244000) is 6/7 successful, with macOS queued.

## 17. Final-main CycloneDX SBOM artifact verified

- Post-merge Windows Desktop Build [run 48319244088](https://github.com/blvxx/HookStorm/actions/runs/48319244088) completed successfully on a push for commit `995142b6434599f9c69982fac55d5f94ca3c1e3f`. The manifest source is `refs/heads/main` and the same exact SHA.
- Final-main artifact ID `16293402977`, ZIP size 331,626,096 bytes, SHA-256 `14c1dde336e2ef5397e744fcde54977aada6edd75a955d39446d3588e7ffd515`. All 438 payload files match the manifest byte size and SHA-256.
- The CycloneDX 1.6 JSON is present: 464 components (438 file + 26 build-environment distribution components), 107 static-import relationships. All file paths/hashes map to the manifest; dependency refs resolve; embedded manifest digest is correct.
- The SBOM explicitly marks coverage partial/incomplete; it is not a complete native dependency SBOM or legal opinion. Gate 0 remains OPEN.
- Main CI [run 48319244000](https://github.com/blvxx/HookStorm/actions/runs/48319244000) has 6/7 successful jobs at this documentation snapshot, with the final macOS job queued.



## 18. Verified Qt / Shiboken component map — PR #254 — 9 December 2026

- [PR #254](https://github.com/blvxx/HookStorm/pull/254) merged into `main` as `47bd1d1cafc0f0b58050b98e358c5949107a5ff1`. It adds exact SHA-256 + byte-size provenance matches from installed distributions to bundled files, plus JSON/Markdown component maps for all manifest paths under `PySide6/` and `shiboken6/`.
- PR standard CI passed 7/7 in [run 48329263896](https://github.com/blvxx/HookStorm/actions/runs/48329263896); its Windows Desktop Build passed in [run 48329263980](https://github.com/blvxx/HookStorm/actions/runs/48329263980).
- The Windows Desktop Build on final main [run 48331922519](https://github.com/blvxx/HookStorm/actions/runs/48331922519) passed on exact SHA `47bd1d1cafc0f0b58050b98e358c5949107a5ff1`.
- Final-main artifact ID `16299566966`, ZIP size 331,616,065 bytes, SHA-256 `e589c99027d7ec635120204b532dfb0e61c6dfbc451a2f03a9a13788e506ae5e`. Manifest source is `refs/heads/main` at the exact commit; all 438 payload files match manifest size and SHA-256.
- CycloneDX 1.6 contains 464 components and 107 dependency relationships; it remains a partial/incomplete inventory, not a complete native dependency SBOM or license opinion.
- The Qt/Shiboken map contains 308 entries (302 PySide6, 6 Shiboken6), matching all 308 selected manifest paths. 307/308 have exact installed-distribution SHA-256 + byte-size matches: 301 uniquely matched, 6 with multiple exact candidates and 1 unmatched generated `qt.conf`. It records no absolute runner paths.
- Every file-level license state remains `unresolved`; license coverage is `incomplete` and native dependency coverage `partial`. Multiple source matches are not silently resolved; static PE import candidates do not prove dynamic dependencies.
- PyPI currently labels the PySide6-Essentials 6.12.1 Windows x86-64 wheel provenance as "Without provenance". Qt's [6.12 SBOM documentation](https://doc.qt.io/qt-6.12/sbom.html) describes version/platform/build-matched SBOMs installed under the Qt `sbom/` directory or generated with `-sbom`; the inspected HookStorm artifact does not contain such an upstream Qt SBOM.
- The map is engineering traceability only. It does not select an LGPL-compliant Qt route or prove a commercial Qt entitlement, bundled notices, WebEngine/Chromium obligations or Inno Setup clearance.

The Windows artifact subtask is implemented and CI-verified on final main. **Gate 0 remains OPEN** pending exact upstream Qt/WebEngine SBOM and notices, per-file license resolution, OpenSSL/CPython notices and provenance, Qt LGPL-versus-Commercial route, Inno Setup production-use decision, and clean-profile Windows lifecycle acceptance. Main standard CI run [48331922667](https://github.com/blvxx/HookStorm/actions/runs/48331922667) has six successful jobs; macOS/Python 3.12 remains queued at this documentation snapshot.
