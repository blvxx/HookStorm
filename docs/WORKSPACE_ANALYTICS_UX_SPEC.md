# Workspace Analytics — UX Specification

**Status:** design-only proposal; no dashboard UI is implemented or approved for release.  
**Last reviewed:** 8 December 2026  
**Related implementation prototype:** [services/team-workspace/](../services/team-workspace/README.md)  
**Related architecture:** [Account and Identity Architecture](ACCOUNT_IDENTITY_ARCHITECTURE.md)  
**Commercial gates:** [Commercial Execution Plan](COMMERCIAL_EXECUTION_PLAN.md)

> This document records a future product experience for review. It does not authorize a hosted dashboard, account system, telemetry, customer-data ingestion, pricing page, or paid launch. Gate 0 is open, Gate 1 has not passed, Gate 2 is blocked, and hosted implementation under Gate 3 remains blocked.

## 1. Product intent

The proposed Pro analytics experience answers four practical questions for an engineer:

1. Are my webhook scenarios becoming more reliable over time?
2. Which projects are producing the most failed or aborted runs?
3. Is the scenario pass rate improving or regressing?
4. Are test runs taking longer than before?

It is a reporting surface over already-sanitized run summaries. It is not a second runner, a monitoring platform, an incident-management system, or a place to inspect webhook payloads.

### User and plan scope

- Primary user: an individual Python/backend engineer or technical owner using one private workspace.
- Candidate Pro access: **personal_workspace** and **workspace_trends**.
- Team and Enterprise catalog proposals also include these features, but Team collaboration remains a separate capability.
- Community CLI, local UI, reports, history, pytest and CI integrations remain available without login, subscription, cloud service or online activation.
- No existing MIT Community capability may be moved behind a paywall.

## 2. Navigation and information architecture

Proposed navigation is deliberately small:

- **Overview** — workspace-level summary and recent trend.
- **Projects** — project list and project-level aggregates.
- **Trends** — time-series view with window and granularity controls.
- **Workspace settings** — workspace name and local/control-plane account settings only after a real identity design is approved.

The first dashboard release should not include sharing links, public reports, invitations, exports, scheduled runs, remote replay, or alerting. Each of those introduces additional authorization, retention, or operational requirements.

## 3. Overview screen

### Desktop layout

~~~text
┌────────────────────────────────────────────────────────────────┐
│ HookStorm                                      Workspace: My QA │
├────────────────────────────────────────────────────────────────┤
│ Overview   Projects   Trends                     Last 30 days  │
│                                                                │
│ Workspace overview                              Updated: time  │
│ [7 days] [30 days] [90 days]             [Daily] [Weekly]      │
│                                                                │
│ ┌────────────────┐ ┌────────────────┐ ┌─────────────────────┐ │
│ │ Run success    │ │ Scenario pass  │ │ Average duration    │ │
│ │ 96.4%          │ │ 98.1%          │ │ 1.42 s              │ │
│ └────────────────┘ └────────────────┘ └─────────────────────┘ │
│ ┌────────────────┐                                             │
│ │ Total runs     │                                             │
│ │ 284            │                                             │
│ └────────────────┘                                             │
│                                                                │
│ Run reliability                                                │
│ [time-series chart: success rate and run volume]                │
│                                                                │
│ Project performance                                            │
│ Project       Runs    Run success    Scenario pass    Avg time  │
│ Payments       120       98.3%           99.1%          1.1 s   │
│ Orders          84       94.0%           96.2%          1.8 s   │
│ Billing         80       95.0%           97.4%          1.4 s   │
└────────────────────────────────────────────────────────────────┘
~~~

This is a structural wireframe only. Values above are illustrative labels for layout and must never be shown as real product data.

### KPI cards

Show four primary metrics:

| Card | Definition | Empty-window behavior |
|---|---|---|
| Run success rate | succeeded runs / all sampled runs × 100 | “No runs” — do not show 0% |
| Scenario pass rate | sum(passed scenarios) / sum(scenario count) × 100 | “No scenario data” when denominator is zero |
| Average duration | arithmetic mean of run duration in milliseconds | “No duration data” when no runs exist |
| Total runs | number of sampled runs inside the selected window | 0 |

Aborted runs are included in the run-success denominator and are shown separately in the volume breakdown. This definition must be visible in a tooltip/help text so the metric cannot be mistaken for a provider delivery-success rate.

### Charts

Use separate visual channels rather than putting percentages and counts on an unexplained shared axis.

1. **Run volume:** daily/weekly bars split by succeeded, failed and aborted.
2. **Reliability:** run-success rate and scenario-pass rate as separate series, with a 0–100% scale.
3. **Duration:** average run duration in milliseconds, shown separately and never normalized against percentages.

The first implementation may ship only the run-volume and reliability charts. Duration can remain a KPI until user validation establishes that a time-series view is useful.

Chart requirements:
- Include visible axis labels, units, date range and a text/table equivalent for screen readers.
- Tooltips show exact counts and denominator values.
- Colour is not the only signal; retain labels, marker shape or line style.
- Do not infer a regression or show alarm colours from a single data point.
- Preserve empty calendar buckets instead of visually compressing days/weeks with no runs.

## 4. Trends screen

Controls:

- Window: 7, 30 or 90 UTC calendar days.
- Granularity: day or week.
- Optional project filter, only after the backend can validate the selected project is in the caller's authorized workspace.
- Sortable project breakdown by run count, run-success rate, scenario-pass rate or average duration.

Weekly buckets are Monday-aligned. The first and last weekly bucket can extend beyond the exact selected calendar window; only records inside the requested UTC window contribute to those buckets. The UI should visually mark partial edge weeks or explain this in a tooltip.

The current local prototype returns project aggregates for archived projects too, but the ProjectTrend model does not expose archive state. Before UI implementation, either add an explicit archived flag to the report contract or change the service to exclude archived projects. Do not silently label archived projects as active.

## 5. Data and API contract

The current local prototype API is EntitledWorkspaceTrendService.get_workspace_trends(...). A future authenticated application may expose an endpoint similar to:

~~~http
GET /api/v1/workspaces/{workspace_id}/trends?window_days=30&granularity=day
Cookie: session=<opaque-session>
~~~

This route is illustrative and does not exist today.

The browser sends only:
- the opaque workspace identifier selected in the UI;
- the supported window;
- the supported granularity;
- an optional project filter after server-side validation.

The browser must never send or choose:
- account_id, actor_user_id, owner identity, role, plan ID, subscription status or entitlement flags;
- a price, payment-provider customer ID or subscription ID;
- a claimed authorization decision.

The server resolves the authenticated principal from the session, authorizes the workspace, resolves current entitlements from trusted server-side state, and only then calls the reporting service.

The response should contain only:
- workspace ID and report generation/window timestamps;
- window length and granularity;
- aggregate run/scenario counts and calculated rates;
- daily/weekly buckets;
- project IDs, display names and aggregate metrics;
- sample count and an explicit truncated indicator.

It must not return evidence references, webhook payloads, response bodies, raw HTTP headers, authorization values, signing secrets, provider credentials, endpoint URLs, repository paths or raw diagnostic text.

### Prototype limits that the UI must surface

- The local service currently samples at most 500 recent run summaries.
- If the oldest sampled record is still inside the requested window, the service sets truncated=true; the result may omit older in-window records.
- A truncated report must show a visible, non-alarmist warning such as “Showing a bounded sample; older runs may be missing.”
- Do not describe a sampled rate as a complete historical metric when truncated=true.
- The current service uses UTC calendar windows. Do not silently convert stored timestamps into a browser-local window.

## 6. States and error handling

| State | UX behavior |
|---|---|
| First use / no runs | Explain that analytics appear after metadata-only run summaries exist; link to the local Community workflow without implying that login is needed |
| No runs in selected range | Keep chart axes and empty buckets; show “No runs in this period” |
| Feature unavailable | Explain that this account does not currently have workspace analytics access; no fake checkout or price CTA |
| Session expired | Ask the user to sign in again; do not lose unsaved local Community work |
| Workspace not accessible | Return a generic not-found/access message that does not reveal whether another tenant owns the ID |
| Temporary service failure | Preserve the selected filters and show retry; Community CLI must continue to work |
| Truncated sample | Show the bounded-sample warning adjacent to the chart and in accessible text |

Proposed API status mapping, subject to security review:
- 401: no valid authenticated session.
- 404: workspace absent or outside the caller's visible scope.
- 403: authenticated caller lacks a required entitlement for the requested feature.
- 422: invalid window, granularity or filter.
- 429: rate limit.
- 5xx: generic request failure with a server-generated correlation ID.

Do not expose database exception text, provider webhook details, internal account IDs or authorization-policy internals to the browser.

## 7. Privacy, security and accessibility

- The UI displays aggregate metadata only.
- It must not add event payload viewing, request/response inspection, secret management or remote replay.
- No hidden analytics, session recording, advertising pixels or telemetry.
- A future opt-in product telemetry proposal must be separate, minimal, documented and reviewed; it is not part of this design.
- All actions must be keyboard-accessible, have visible focus, and expose chart data in text/table form.
- Support reduced motion and responsive layouts.
- Use explicit units, date/time-zone labels, and clear denominator definitions.
- Avoid colour-only status communication.

## 8. Acceptance criteria for a future implementation

The UI may be implemented only after the applicable commercial and security gates pass. Then require:

1. Real API data only; no hardcoded or demonstration metrics in production.
2. Server-side session, workspace authorization and entitlement enforcement on every request.
3. Cross-tenant negative tests for every endpoint and project filter.
4. Rate-limit and bounded-query tests; truncated results are always disclosed.
5. Tests for empty, expired, missing-entitlement, invalid-window and partial-week states.
6. Accessible chart equivalents and keyboard navigation.
7. No impact on Community CLI/local UI startup, execution, reports or offline operation.
8. No raw payloads, evidence references or secrets in responses, browser storage or logs.
9. Product validation that the displayed metrics answer a recurring user question.

## 9. Explicit non-goals

This design does not approve or specify implementation of:
- hosted SaaS, login, account provisioning or cloud sync;
- billing provider, checkout, price or subscription portal;
- public/private report sharing or CSV/PDF export;
- scheduled staging runs, alerting, monitoring or remote replay;
- raw event explorer, payload inspection or evidence retrieval;
- retention, deletion or backup operations (these require their own approved service design).

See [Account and Identity Architecture](ACCOUNT_IDENTITY_ARCHITECTURE.md) for the separate target security boundary.
