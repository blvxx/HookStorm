# HookStorm Commercial Strategy

**Status:** Strategy proposal — not an announcement of paid plans or a commitment to start commercial infrastructure now.  
**Product owner in the roadmap:** `blvxx`  
**Product status:** Alpha  
**Last reviewed against repository documentation:** 8 December 2026

> This document describes the intended commercial direction. It does not override the engineering priorities, phase order, acceptance criteria, or launch gates in [the product roadmap](ROADMAP.md). No paid tier, hosted service, customer adoption, production deployment, or revenue should be represented as available or achieved until there is direct evidence.

Operational execution order, current gate status, and shared AI-agent rules are maintained in the [Commercial Execution Plan](COMMERCIAL_EXECUTION_PLAN.md) and its [Russian version](COMMERCIAL_EXECUTION_PLAN.ru.md). The concrete paid edition hypotheses are recorded in [PAID_PRODUCT_SPEC.md](PAID_PRODUCT_SPEC.md); subscription lifecycle and billing boundaries are in [SUBSCRIPTIONS_ARCHITECTURE.md](SUBSCRIPTIONS_ARCHITECTURE.md). Use these shared documents rather than creating a parallel commercial checklist.

## 1. Executive direction

The proposed model is **open core**:

- Keep the existing HookStorm Community code useful, installable, and openly available under its current MIT license.
- Build future paid value around capabilities that can be developed and owned separately: team workflows, managed collaboration, centralized reporting, enterprise administration, deployment options, and support.
- Keep the public core as a practical product in its own right. Do not cripple it to force upgrades.
- Preserve the ability to sell official services and proprietary add-ons without suggesting that MIT prevents other people from selling their own forks.

The commercial objective is not to stop people from using or forking the current code. The objective is to make the official HookStorm product more useful to teams through a dependable roadmap, trusted releases, a maintained experience, support, and future features that are not part of the MIT-licensed codebase.

## 2. Current baseline — what exists today

The public repository describes HookStorm as a local-first webhook reliability testing and incident-investigation tool. It is an Alpha product; the README identifies source version `0.1.0a5` and says PyPI installation is not enabled. The current implementation includes a Python CLI, local browser console, scenario-based delivery testing, reports/history, integrations, and optional MCP investigation workflows.

The current Community code already includes meaningful capabilities, including:

- YAML scenarios and validation;
- retry behavior, duplicate deliveries, ordering, concurrency, scheduled offsets, and bounded failure simulation;
- signature testing for the documented providers/formats;
- HTTP assertions and optional read-only business-state verification;
- HTML, JSON, and JUnit XML reports;
- local SQLite run history and sanitized comparisons;
- pytest and CI workflows;
- local browser UI and optional MCP investigation tooling.

These capabilities are already in the public repository. **They must not be relabeled as paid-only features after the fact.** Keep their published MIT terms intact.

The desktop application is still described in the README as a prototype/build for review, not a public desktop release. Do not market it as a stable commercial application.

### Evidence and demand status

The repository's [user-validation plan](user-validation.md) explicitly says independent demand has not yet been demonstrated. A working implementation and green CI are engineering evidence; they do not prove that independent teams use the tool, will repeat the workflow, or will pay for it.

Until the validation experiment produces the required signals, commercial tiers below are hypotheses for planning only.

## 3. Who HookStorm should serve first

Start with a narrow audience that owns webhook receivers:

1. **Python backend engineers** who maintain inbound webhook handlers for payments, orders, subscriptions, and account events.
2. **SaaS integration developers** who work with external providers such as GitHub, Stripe, Shopify, or custom webhook senders.
3. **QA and reliability engineers** who need repeatable failure scenarios in CI.
4. **Platform and support engineers** who investigate delivery failures using receiver logs and local run evidence.

The first audience should remain Python teams because the current CLI, examples, and installation workflow are Python-first. Expand the target audience only when there is evidence that the onboarding and workflow transfer to other stacks.

## 4. Product editions — proposed, not released

### Community — current open-source product

**Purpose:** make webhook reliability testing accessible and build trust through a useful local-first tool.

Community retains the capabilities already published in the MIT-licensed repository. New Community work remains governed by the repository's public license and contribution policy.

Do not remove existing behavior from Community just to create an artificial upgrade path. Do not introduce telemetry, mandatory accounts, cloud dependencies, or remote network behavior into the local-first core without an explicit product and security decision.

### Pro — future hypothesis

**Target:** individual developers and small engineering teams that need repeatable workflows across projects.

Potential future value, subject to user validation and product approval:

- shared team workspaces and project-level access;
- centralized run and investigation history;
- scheduled checks for authorized test/staging endpoints;
- team comparison views and reporting;
- notifications and integrations with team workflows;
- richer exports and retention controls.

These are candidate features only. Some ideas — especially hosted history, scheduling, and centralized reporting — would require a hosted control plane and are explicitly gated by the validation and roadmap rules in this repository.

### Enterprise — future hypothesis

**Target:** companies with multiple teams, stricter security requirements, and a need for controlled internal deployment.

Potential future value:

- self-hosted deployment and controlled upgrades;
- organization and role management;
- SSO, audit history, and administrative policy;
- deployment/configuration guidance for restricted environments;
- extended retention and integration controls;
- contractual support and agreed response commitments.

Do not claim SSO, enterprise controls, a self-hosted commercial package, or an SLA exists until implemented, tested, documented, and offered under an approved agreement.

## 5. What can become the commercial moat

The current MIT code will remain forkable. The durable official-product advantage should come from value that is difficult to reproduce through a one-time copy of the repository:

- **Maintained workflow:** reliable releases, migrations, compatibility, documentation, and supported upgrade paths.
- **Team experience:** collaboration, shared history, access control, and administrative workflows.
- **Managed operations:** only if validated — hosting, storage, scheduling, notifications, and operational support.
- **Enterprise delivery:** deployment options, security review, auditability, and support agreements.
- **Trust and expertise:** documented safety boundaries, careful handling of evidence, and useful incident-investigation workflows.

Do not rely on obscurity, hidden source, or a license notice as the only protection for commercial value. Protect private credentials and infrastructure properly, but do not use security-by-obscurity as a product strategy.

## 6. Commercialization gates

The gates below prevent premature infrastructure work. The roadmap remains the authority for engineering phase order.

### Gate 0 — rights and dependency review

Before any proprietary add-on or commercial distribution:

- review the ownership and contribution history of existing code;
- inventory direct and transitive dependencies and their licenses;
- identify code or assets copied from third-party projects;
- confirm rights to product artwork, domains, and brand assets;
- decide how future contributions will be accepted;
- obtain qualified legal review where ownership or licensing is unclear.



The initial repository review is recorded in [LICENSING_AUDIT.md](LICENSING_AUDIT.md). It found no external human contributor in the visible GitHub commit/PR metadata reviewed, but this is not a legal chain-of-title opinion. It also identified open desktop-distribution checks for PySide6/Qt and Inno Setup, and an incomplete transitive dependency/SBOM inventory. Gate 0 remains open until the P0 items in that audit are resolved.

Do not change the existing MIT license or copyright notices as a shortcut.

### Gate 1 — independent user validation

Run the focused experiment in [user-validation.md](user-validation.md). Its current targets are:

- 15 relevant, personalized invitations;
- 5 substantive conversations;
- 3 independent hands-on runs;
- at least 1 application-level validation on an independent isolated receiver;
- at least 1 strong continuation signal, such as a repeat run, CI adoption, or a concrete adoption blocker.

Record actual evidence. Stars, impressions, downloads, and positive comments alone do not pass this gate.

### Gate 2 — paid-value validation

Only after Gate 1:

- interview teams that completed an application-level test;
- identify which repeated workflow is costly enough to justify payment;
- test whether the value is individual, team, or enterprise-level;
- document willingness-to-pay evidence without treating hypothetical answers as sales;
- compare hosted, self-hosted, and support-based delivery costs.

Do not invent prices before this work. Pricing needs to account for provider/API costs, hosting, support, data retention, and security responsibilities.

### Gate 3 — architecture and operational readiness

Before a hosted or private commercial release:

- write a separate product requirements document and threat model;
- define tenant isolation, authentication, authorization, retention, deletion, backups, audit, and incident response;
- keep the existing Python execution core as the single source of scenario/delivery behavior;
- use explicit adapters or service boundaries; do not fork retry, validation, signing, or safety logic;
- define billing, entitlement, license validation, and upgrade behavior;
- run privacy, security, and recovery reviews;
- update the roadmap with approved scope and acceptance criteria.

### Gate 4 — limited paid pilot

Start with a small number of teams and written expectations. Track onboarding completion, repeat usage, failure-investigation time, support load, and renewal intent. Do not describe a pilot as general availability.

## 7. Engineering and repository boundaries

- The public repository remains the home of the MIT-licensed Community code.
- Future proprietary service code should live in a separate private repository or another clearly separated distribution boundary after rights are verified.
- A proprietary service may depend on the Community package under its MIT terms, but it must preserve required license notices and must not copy third-party code without compatible rights.
- Keep one execution core. Do not create a second retry/delivery engine in a paid service, UI, or MCP adapter.
- Keep investigation read-only by default. Replay remains separate, explicit, target-restricted, and guarded.
- Never send payloads, response bodies, authorization headers, secrets, or customer data to a hosted service without a separately approved data model, consent, security review, and documented retention policy.
- Do not add product analytics or telemetry to Community by stealth. Any future telemetry must be an explicit, documented, opt-in design with a privacy review.
- Keep the current loopback-first and SSRF protections intact.
- Use exact status labels: planned, implemented, locally tested, CI verified, released. Do not present planned paid features as available.

## 8. Pricing hypotheses to test later

No price is approved in this document.

Potential models to test after Gate 1:

- **Pro subscription:** individual or small-team access to collaboration and managed workflow features.
- **Enterprise annual agreement:** self-hosted/private deployment, organization controls, and support.
- **Support package:** paid onboarding, integration assistance, and engineering support for teams that prefer to operate the Community tool themselves.

Do not charge for rights that the MIT license already grants to the existing public code. The paid offer must be a distinct service, additional software, support commitment, or other clearly described value.

## 9. Metrics

Measure product use rather than attention alone:

- independent clean installs and completed local demos;
- independent scenarios adapted to a real isolated receiver;
- repeat runs and CI adoption;
- reproducible issues, useful contributions, and time to first successful test;
- team requests for shared workflows or security controls;
- pilot activation, retention, support effort, and renewal signals once pilots exist.

Never publish customer names, logos, testimonials, production outcomes, or adoption metrics without permission and evidence.

## 10. Decision log

| Decision | Current position |
|---|---|
| Product model | Open-core proposal |
| Existing Community license | Keep MIT as published |
| Existing Community features | Do not retroactively move behind a paywall |
| Pro / Enterprise | Product hypotheses; not released |
| Hosted SaaS / cloud history | Blocked until user-validation and roadmap gates are met |
| Commercial pricing | Not set |
| Rights audit | Required before proprietary distribution |
| Contributor licensing | Current contributions are stated to be under MIT; no new dual-licensing rights are assumed |
| Roadmap authority | `docs/ROADMAP.md` remains the engineering source of truth |

## 11. References

- [Paid product specification](PAID_PRODUCT_SPEC.md)
- [Subscriptions architecture](SUBSCRIPTIONS_ARCHITECTURE.md)
- [Commercial execution plan](COMMERCIAL_EXECUTION_PLAN.md)
- [Product roadmap](ROADMAP.md)
- [User validation plan](user-validation.md)
- [Licensing and contributor rights map](LICENSING.md)
- [Launch and promotion plan](launch-plan.md)
- [Repository security policy](../SECURITY.md)
