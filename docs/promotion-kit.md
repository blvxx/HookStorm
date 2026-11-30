# HookStorm promotion kit

This kit is for a small, evidence-led launch of the existing alpha. It is not a claim of product-market fit. The [user validation experiment](user-validation.md) remains the source of truth for adoption targets and feedback recording.

## One product, two entry points

### Lead with the CLI

**HookStorm tests webhook receivers under unreliable delivery.** It runs repeatable scenarios for retries, duplicates, out-of-order events, timeouts, signatures, and lost acknowledgements, then checks HTTP responses and (when configured) resulting business state.

Lead with the local commit-then-drop example. It is concrete, takes no provider credentials, contacts no external endpoint, and ends with a state assertion: the receiver processed the event once even though the first acknowledgement was lost.

Do not lead with the full MCP integration list. The optional MCP server is a second story for engineers who already understand the CLI and want to investigate delivery incidents using configured provider and receiver evidence.

### Keep the category precise

HookStorm is not a webhook relay, event gateway, webhook inbox, hosted monitoring service, provider-redelivery API, or exactly-once guarantee. It is a local-first test runner and investigation toolkit for the application that receives webhooks.

Useful proof points:
- A one-command local retry/duplicate demo: `hookstorm demo`.
- A reproducible commit-then-drop scenario with a read-only business-state assertion.
- YAML scenarios, HTML/JSON/JUnit reports, CI scaffolding, and local history.
- Optional, read-only provider evidence and structured receiver evidence in MCP investigations.
- Replay is disabled by default, requires explicit confirmation, and remains loopback-only.

## Recommended first campaign

1. **Verify the package demo on the exact candidate commit.** Wait for the new installed-wheel and source-distribution smoke tests to pass. The demo should work after installation without depending on files from the repository checkout.
2. **Publish the practical walkthrough.** Adapt [the English article](articles/webhook-acknowledgement-loss.md) for DEV Community or another engineering blog. Use the [Russian article](articles/webhook-acknowledgement-loss.ru.md) for Russian-speaking developer channels.
3. **Record the 60–90 second local demo.** Use only synthetic IDs. Show the terminal, the retry/duplicate timeline, and the final `processed_events: 1` assertion. Do not show credentials, private paths, real customer identifiers, or local history from other projects.
4. **Invite a small number of relevant engineers to test it.** Personalize each invitation to a developer who owns a Python webhook consumer. Ask them to run one local scenario first, then adapt it to an isolated receiver only if they are interested. Do not mass-message, scrape contacts, or follow up repeatedly.
5. **Use one community post at a time.** Read the community's rules immediately before posting; do not copy the same announcement into multiple communities on the same day.
6. **Record activation, not just attention.** Count clean installations, independent demo runs, application-level tests, repeat runs, CI adoption, and reproducible issues. Stars and impressions are secondary.

## DEV Community

The [`#news` tag guidelines](https://dev.to/t/news) allow announcements of newly launched products and tools. The [`#opensource` tag guidelines](https://dev.to/t/opensource) explicitly say not to use that tag for project promotion, feature lists, or showing off a project; DEV points those posts to `#news`, Listings, or `#showdev` as appropriate.

For HookStorm:
- Use `#news` for a concise alpha/tool announcement.
- Use `#showdev` for a build/demo walkthrough.
- Use technology tags that genuinely match the article (for example Python, testing, webhooks, developer tools).
- Make the article useful without requiring the reader to install HookStorm. Explain the failure mode, show the scenario, and state what the test does not prove.

Suggested article title to adapt: **When a webhook commits the order but the acknowledgement disappears**.

## Hacker News

Show HN is appropriate only when the project is ready for readers to try. The official [Show HN guidelines](https://news.ycombinator.com/showhn.html) say that the project should be non-trivial, personally made, easy to try without signups, and something the author is available to discuss.

Important: the official [Hacker News guidelines](https://news.ycombinator.com/newsguidelines.html) prohibit generated text in submissions and comments, including AI-generated or AI-edited text. **Do not copy this document, an AI draft, or an AI-edited version into a Show HN submission or its comments.** The author must write the submission and replies personally. Do not automate posting, ask friends to upvote/comment, or use HN primarily for promotion.

Human preparation checklist:
- Try the clean install and `hookstorm demo` again on the exact commit you plan to show.
- Write the title and submission yourself, from your own experience building HookStorm.
- Explain the specific webhook failure that motivated the tool and what the demo shows.
- Include the repository link and one command a reader can run immediately.
- State the alpha status and boundaries honestly.
- Be available in the thread to answer technical questions and accept criticism.

## Reddit and other communities

Do not assume that a community allows project announcements just because it discusses Python, APIs, backend engineering, or open source. Check the current sidebar, rules, pinned showcase thread, and account-age restrictions before posting. The public r/Python wiki is a resource index, not a sufficient statement of its current self-promotion rules; avoid a standalone promotional post there unless the live rules explicitly permit it.

A useful contribution is a technical explanation of commit-then-drop behavior with a minimal YAML example. Mention HookStorm only as the reproducible tool used in the walkthrough, disclose that you maintain it, and follow the community's current rules.

## Russian-language community post

Adapt this draft for a relevant Telegram developer community, personal engineering channel, or professional social feed. Check the channel's self-promotion rules and avoid sending the same message repeatedly.

> В webhook-интеграциях есть неприятный сценарий: обработчик уже записал заказ в БД, но HTTP-подтверждение потерялось. Отправитель видит таймаут и повторяет событие. Если идемпотентность реализована неправильно, можно получить второй бизнес-эффект.
>
> Я развиваю HookStorm — open-source CLI для воспроизводимой проверки таких случаев: retries, дубликаты, порядок событий, таймауты, подписи и потерянные подтверждения. В репозитории есть локальный пример commit-then-drop: receiver фиксирует событие, теряет первый ответ, получает повтор и проверяет, что бизнес-эффект остался один.
>
> Запуск локальной демонстрации: `hookstorm demo`. Для проверки commit-then-drop есть отдельный YAML-сценарий и read-only проверка состояния.
>
> Сейчас собираю обратную связь от Python/backend-разработчиков, которые сами поддерживают webhook consumers. Особенно интересно, как вы проверяете повторную доставку и идемпотентность сегодня: тестами, staging, ручными сценариями или никак?
>
> Репозиторий: https://github.com/blvxx/HookStorm

## English community post

Adapt this for a relevant developer channel or forum after reviewing its rules:

> A webhook receiver can commit an order and still lose the HTTP acknowledgement. The sender sees a timeout and retries; the receiver must not apply the same business effect twice.
>
> I'm building HookStorm, an open-source Python CLI for repeatable webhook reliability tests: retries, duplicate delivery, ordering, timeouts, signatures, and ambiguous acknowledgements. The repository includes a local commit-then-drop scenario with a read-only state assertion, so you can reproduce the problem without a provider account or production endpoint.
>
> The local demo starts with `hookstorm demo`. I'm looking for feedback from engineers who own webhook consumers: how do you test this failure mode today?
>
> https://github.com/blvxx/HookStorm

## Two-week scorecard

Use the targets from [user validation](user-validation.md), not vanity metrics:

| Signal | Initial target | What counts |
|---|---:|---|
| Relevant invitations | 15 | Individually researched engineers who own inbound webhooks |
| Substantive conversations | 5 | The current workflow and a concrete pain point are understood |
| Independent local demo runs | 3 | Someone outside the project completes a clean install and demo |
| Application-level validation | 1 | A tester adapts one scenario to an isolated receiver |
| Strong continuation signal | 1 | A tester repeats a run, adds it to CI, or agrees to a specific next step |

Keep a dated record of the source channel, the person's role and stack, whether the demo ran, the problem found, the main blocker, and the next step they agreed to. Do not invent testimonials or count a star as adoption.

## Before publishing

- [ ] The latest CI and installed-distribution smoke tests pass on the exact commit.
- [ ] The local demo works from a clean environment.
- [ ] The article's commands and expected output were re-run.
- [ ] The alpha label and PyPI availability statement match the actual release state.
- [ ] Screenshots/video contain only synthetic IDs and no credentials or private paths.
- [ ] The post follows the current platform rules and discloses project ownership.
