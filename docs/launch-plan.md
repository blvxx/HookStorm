# HookStorm launch and promotion plan

## Positioning

**One-line positioning:** HookStorm is an open-source webhook reliability test and incident-investigation toolkit for developers who build webhook receivers and integrations.

**Primary promise:** Reproduce webhook edge cases locally, inspect the evidence, and make safer decisions about retries and idempotency.

**Short pitch:**

> Webhooks fail in ways ordinary happy-path tests miss. HookStorm lets you test retries, duplicate delivery, ordering, timeouts, signatures, and ambiguous acknowledgements against a local receiver. Its optional MCP server can bring together receiver logs, provider delivery observations, and local run history into one evidence-bounded investigation — without silently replaying production events.

**Do not position it as:** a hosted webhook gateway, an APM replacement, a provider redelivery service, an autonomous production incident fixer, or a guarantee that duplicates can never happen. HookStorm is a local-first testing and investigation tool; external systems and receiver-side atomic idempotency remain important.

## Category distinction

Do not market HookStorm as a replacement for webhook delivery infrastructure. Hookdeck describes its product as a managed event gateway for receiving, routing, transforming, and delivering events; Svix focuses on webhook sending infrastructure, delivery attempts, retry handling, and monitoring. Those products address adjacent but different jobs. HookStorm's strongest positioning is the **receiver-side engineering workflow before and during debugging**: create repeatable failure scenarios, validate a consumer's retry/idempotency behavior locally, and assemble evidence from configured logs and provider APIs.

This avoids a weak “we do everything better” comparison. Explain what HookStorm complements: it tests the reliability of the application that receives webhooks, regardless of whether the upstream events come from a hosted gateway, a provider, or a custom system.

## Who to reach first

1. Backend and platform engineers who own webhook consumers in Python services.
2. SaaS integration developers handling GitHub, Stripe, Shopify, or custom HMAC webhooks.
3. QA and reliability engineers who need reproducible delivery-failure scenarios in CI.
4. MCP / AI-agent developers who want a tool to inspect structured integration evidence, with explicit safety boundaries.

Start with Python teams because installation, examples, and the CLI are immediately actionable. Expand the message to other languages only after gathering examples and feedback from real users.

## Validate demand before a broader launch

Engineering capability and successful CI runs do not yet prove that independent teams have the problem or will repeat the workflow. Before expanding the feature set or running a broad community launch, use the focused [two-week user validation experiment](user-validation.md). It starts with the local commit-then-drop demo, then measures independent hands-on runs, application-level validation, and repeat-use signals.

## Message hierarchy

- **Pain:** webhook happy-path tests do not cover retry storms, duplicate events, out-of-order delivery, request timeouts, signature errors, or commit-then-drop ambiguity.
- **Proof:** a runnable local demo, YAML scenarios, HTML/JSON/JUnit reports, repeatable CLI commands, and CI integration.
- **Differentiator:** the MCP investigation workflow correlates selected provider records, structured receiver evidence, local runs, consistency checks, and guarded replay state.
- **Trust:** local-first defaults, loopback-only replay, explicit opt-ins, read-only provider adapters, redacted history, and no automatic production replay.
- **Call to action:** install it, run the demo, then try one scenario against a local receiver.

## Assets to prepare before launch

- A 90-second screen recording using the [end-to-end demo walkthrough](demo-walkthrough.md): run the built-in retry/duplicate demo, trigger a real local receiver signature rejection, show the structured evidence, and open the MCP investigation report. Use synthetic IDs and data only.
- One static architecture diagram showing CLI/scenario → local receiver → sanitized history/report, plus optional MCP sources for provider/receiver evidence. Label provider observations separately from receiver root-cause evidence.
- A clean README first screen: one-sentence pitch, demo clip, install command, quickstart, feature list, safety boundary, and links to MCP docs.
- One copy-ready sample scenario demonstrating an edge case, with expected output checked into the repository.
- A release note with exact tested Python versions, commands, and CI status. Do not make test or compatibility claims that have not passed on the release commit.
- A practical article based on the [commit-then-drop walkthrough](articles/webhook-acknowledgement-loss.md), with a Russian companion for Russian-language channels.
- The [promotion kit](promotion-kit.md), including channel-specific restrictions and an activation scorecard. Treat it as an execution aid, not proof of demand.

## Organic distribution sequence

### 1. GitHub is the conversion destination

Improve the repository page before posting anywhere else. Use repository topics that describe the actual product (for example: `webhooks`, `testing`, `reliability`, `python`, `developer-tools`, `mcp`). Keep the first README screen focused on the value and a runnable demo, not an exhaustive feature inventory. Pin the latest release and keep the issue templates and contribution guide clear.

### 2. Show the problem, not a feature checklist

Publish three independent technical demonstrations:

- **Retry and duplicate safety:** one receiver, one event ID, a repeated delivery, and a business-state assertion that proves whether the receiver processed it once.
- **Ambiguous acknowledgement:** the receiver commits the event but the client loses the acknowledgement; show why a timeout alone cannot prove the request was not processed.
- **Evidence-led investigation:** show structured receiver evidence and a provider delivery observation side by side, then explain exactly what is and is not confirmed.

Each post should include a small reproducible scenario, the command to run it, a short clip or screenshot, and a direct GitHub link. The post should be useful even to someone who never installs HookStorm.

### 3. Community launch

Use a staggered launch rather than posting identical promotional text everywhere on one day:

- **Hacker News – Show HN:** launch only when the demo is self-contained and the repository quickstart works from a clean environment. Lead with the engineering problem and what the demo teaches; disclose that it is your project and respond to technical criticism.
- **Reddit:** choose only communities where webhook/backend/testing content is on-topic. Read each community's current self-promotion rules before posting. Prefer a technical walkthrough with a reproducible scenario over a bare link.
- **Dev.to / Hashnode:** publish a practical article such as “Testing webhook retries and duplicate delivery locally” with code, scenario YAML, expected results, and a short limitations section.
- **Python and MCP communities:** share a focused MCP demo only after the MCP installation and tool instructions have been validated. Be explicit that the server uses local stdio and that configured evidence sources are optional.
- **Existing developer conversations:** answer relevant webhook reliability questions with concrete help first; mention HookStorm only when it genuinely demonstrates the point.

Avoid mass direct messages, scraped email lists, fake testimonials, vote manipulation, repetitive cross-posting, and paid promotion. Do not create separate accounts to manufacture engagement.

## Two-week execution schedule

| Day | Deliverable | Success signal |
|---|---|---|
| 1 | Polish README opening, topics, quickstart, and release checklist | A developer can understand the product and run the demo without assistance |
| 2 | Record the 60–90 second demo | Viewers can see the problem and result in under two minutes |
| 3 | Publish the retry/duplicate walkthrough | Meaningful technical questions or scenario feedback |
| 4 | Publish the ambiguous-acknowledgement walkthrough | Developers discuss real edge cases and receiver-side safeguards |
| 5 | Publish the MCP investigation walkthrough | Feedback on source configuration, report usefulness, and agent workflow |
| 6–7 | Submit one tailored Show HN post and one relevant community post | Qualified visits, stars, issues, and substantive comments |
| 8–10 | Publish an expanded technical article with runnable examples | Article reads, repository referrals, and example reuse |
| 11–12 | Turn feedback into small documentation fixes or one focused issue | Closed feedback loop and clearer onboarding |
| 13–14 | Publish a concise progress update with evidence and limitations | Returning contributors, new users, or integration requests |

Do not treat a star spike as product validation. Track whether visitors install the package, run the demo, open an issue with a reproducible case, try an example, or contribute a fix.

## Ready-to-adapt launch copy

### Show HN preparation

Do not use an AI-generated or AI-edited submission or comment on Hacker News. The current [Hacker News guidelines](https://news.ycombinator.com/newsguidelines.html) explicitly prohibit generated text, and the [Show HN guidelines](https://news.ycombinator.com/showhn.html) require a non-trivial project that readers can try and whose author is available to discuss it. The author must write the submission and all replies personally.

Prepare these facts, then write the post yourself:

- The failure mode: a receiver commits a side effect but the HTTP acknowledgement is lost; a retry must not duplicate the side effect.
- What people can run: clone the repository, install from source, then run `hookstorm demo` or the commit-then-drop scenario against the included loopback receiver.
- What the demo proves: the same event is retried and the receiver-side state assertion remains `processed_events: 1`.
- What it does not prove: universal exactly-once delivery, provider retry schedules, or production safety.
- Why you built it and what feedback you genuinely want from webhook consumer maintainers.

Do not ask friends to vote or comment, automate posting, or treat Hacker News primarily as an advertising channel.

### Short technical community post

I built a small open-source tool for testing the webhook cases that tend to escape happy-path tests: retries, duplicates, out-of-order events, timeouts, signature failures, and ambiguous acknowledgements.

HookStorm runs scenarios against a local receiver and produces CI-friendly reports. I'm sharing a reproducible demo rather than just a feature list: [GitHub repository link]

I'd value feedback from people who maintain webhook consumers: which failure mode is hardest to reproduce in your stack?

### Short Russian-language post

Сделал open-source инструмент для проверки webhook-интеграций не только по happy path: ретраи, дубликаты, нарушение порядка, таймауты, ошибки подписи и ситуация, когда обработчик уже сохранил событие, но ответ потерялся.

HookStorm запускает воспроизводимые сценарии против локального обработчика, формирует HTML/JSON/JUnit-отчёты и может использоваться в CI. Дополнительный MCP-сервер собирает выбранные логи и историю локальных запусков в единый отчёт, не выполняя автоматический replay.

Буду рад технической критике и примерам проблем, которые стоит добавить: [ссылка на GitHub]

## Metrics to review weekly

- Repository visits → unique visitors → stars (interest, not activation).
- README quickstart clicks and demo/installation questions (onboarding friction).
- PyPI downloads, where available, interpreted cautiously because downloads include CI and mirrors.
- Reproducible issues, scenario contributions, pull requests, and repeat users (stronger product signals).
- Which post or example brought a user who actually ran the demo.

Keep a simple dated log of posts and outcomes. After two weeks, double down on the channel that produces technical conversations and real installations, not the channel with the most impressions.

## Launch gates

Do not announce a “stable” or production-ready product until the release checklist is complete on the exact tagged commit. Before a public campaign:

- Verify the clean-install quickstart and built-in demo from a fresh environment.
- Verify every README command and screenshot against the current release.
- Show synthetic data in recordings; never expose local history, real provider IDs, credentials, or customer logs.
- State supported provider APIs and their limitations precisely.
- Keep the alpha label visible while the product remains pre-1.0.


## Official launch references

- Hacker News [Show HN guidelines](https://news.ycombinator.com/showhn.html) and [general guidelines](https://news.ycombinator.com/newsguidelines.html): the project must be runnable and personally maintained; generated or AI-edited submission/comment text is not allowed.
- DEV Community [#news guidelines](https://dev.to/t/news): suitable for announcements of new products and developer tools.
- DEV Community [#opensource guidelines](https://dev.to/t/opensource): do not use this tag for product promotion, feature lists, or showing off a project; use `#news`, Listings, or `#showdev` as appropriate.
- Reddit: inspect the live rules and pinned threads of each target community before posting; the general Python wiki is not a substitute for current self-promotion rules.
- Product Hunt [How to promote a launch](https://help.producthunt.com/en/articles/17734384-5-how-to-promote-your-launch-and-what-to-avoid): seek genuine feedback; do not request or buy upvotes, spam, or mass-message strangers.
- Product Hunt [How launches work](https://help.producthunt.com/en/articles/17734306-1-how-product-hunt-works): makers can submit their own product; use a personal maker account and prepare the page and assets.
- Adjacent-category examples: [Hookdeck Basics](https://hookdeck.com/docs/hookdeck-basics) and [Svix webhook monitoring](https://www.svix.com/webhook-monitoring/). Recheck their current positioning before writing any direct comparison.
