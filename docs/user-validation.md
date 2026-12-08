# User validation plan

**Status:** independent demand has not yet been demonstrated. This is a small validation experiment, not a product-market-fit claim.

## The hypothesis

Python backend engineers who own inbound webhook handlers need a repeatable way to verify behavior that happy-path integration tests often miss: retries, duplicate deliveries, and an acknowledgement lost after the business operation has already committed.

HookStorm's narrow promise:

> Test whether your webhook handler stays correct when delivery is unreliable — before you trust it in production.

HookStorm is a local-first test runner and investigation toolkit. It is not a hosted webhook inbox, production gateway, delivery provider, or monitoring service.

## Who to talk to first

Start with Python backend engineers and small SaaS teams that:

- receive webhooks for payments, orders, subscriptions, or account events;
- own the receiver implementation and its idempotency behavior;
- already use pytest or CI, but lack a repeatable test for delivery failures;
- can run an isolated local or staging endpoint with synthetic data.

Do not target every developer or every webhook use case at once. First establish whether this audience experiences the problem frequently enough to adopt a dedicated tool.

## The first demo: committed side effect, lost acknowledgement

This is the strongest first demonstration because it tests a concrete business invariant: a retry must not apply the same business effect twice.

### Run it locally

Python 3.11+ is required. From a clean checkout:

~~~bash
git clone https://github.com/blvxx/HookStorm.git
cd HookStorm
python -m pip install .
~~~

Start the included receiver in the first terminal:

~~~bash
python examples/receiver.py
~~~

It listens on `127.0.0.1:8000` and stores demo state in an in-memory SQLite database. In a second terminal, from the repository root:

~~~bash
hookstorm validate examples/commit-then-drop.yaml
hookstorm run examples/commit-then-drop.yaml \
  --target http://127.0.0.1:8000/webhook/commit-then-drop
~~~

Open `hookstorm-report.html` in the repository root.

### Expected result

1. The receiver writes the event to SQLite and commits the transaction.
2. On the first attempt, it closes the connection without returning an acknowledgement.
3. HookStorm observes a transport failure and retries the same event ID.
4. The receiver recognizes the duplicate and does not apply the business effect again.
5. HookStorm calls the read-only state endpoint and verifies that exactly one event was stored.

A successful run should show a retry followed by a successful duplicate acknowledgement, with the final business-state assertion `processed_events: 1`.

This is a demonstration fixture, not a universal exactly-once guarantee or a substitute for testing an application's own transaction boundaries.

## Test against an application

Only test an endpoint you own or are explicitly authorized to test. Use a local environment or isolated staging tenant with synthetic records. Never point the demonstration at production and never use real customer payloads or production credentials.

Keep the first application-level test small:

1. Choose one webhook event with a stable provider event ID.
2. Make duplicate handling observable in a non-production receiver.
3. Create a scenario for that event and add a read-only verification probe for its resulting test state.
4. Run it against the isolated endpoint.
5. Check whether the report exposes a gap that the team's existing tests do not cover.

The default loopback safeguards should remain enabled for the local demo. For a remote staging endpoint, review the security guidance and use the required explicit opt-ins; do not weaken target validation just to make a test pass.

## What to learn from each tester

Ask people to run the demo and, where possible, adapt one scenario to their own non-production endpoint. Record observed behavior rather than compliments.

- **Context:** What role and team do they work in? Which webhook types do they own?
- **Current workflow:** How do they test retries, duplicates, and idempotency today?
- **First run:** Did installation and the demo work? Where did they get stuck?
- **Application result:** Did HookStorm reveal a real gap or confirm an existing guarantee?
- **Friction:** What was confusing, missing, or unnecessarily manual?
- **Repeat intent:** Would they add the scenario to CI or run it before a release? What exact change would make that happen?

Avoid leading questions such as “Would you use this?” or “Would you pay for this?” A completed run against a real test endpoint is a stronger signal than a positive opinion.

## Two-week experiment

The following targets are a lightweight first experiment, not an industry benchmark.

| Step | Target | Evidence |
|---|---:|---|
| Relevant, personalized invitations | 15 | Messages sent to engineers who publicly work with Python backends and inbound webhooks |
| Substantive conversations | 5 | A specific webhook-testing problem and current workaround are identified |
| Independent hands-on runs | 3 | People outside the project install HookStorm and complete the local demo |
| Application-level validation | 1 or more | A tester adapts a scenario to their own isolated receiver |
| Strong continuation signal | 1 or more | A tester repeats a run, adds it to CI, or requests a concrete adoption blocker to be fixed |

Use relevant developer discussions and individually researched outreach. Follow each community's current self-promotion rules. Do not mass-message strangers, scrape contact lists, manufacture testimonials, or buy engagement. No paid promotion is needed for this experiment.

### Decision after two weeks

- **Continue focused development** if several independent teams complete application-level tests and at least one shows repeat use or CI adoption.
- **Narrow the product** if testers repeatedly value one workflow (for example, idempotency verification) but ignore the broader fault matrix.
- **Pause feature expansion and keep HookStorm as an open-source portfolio project** if targeted conversations do not lead to hands-on use. That is useful evidence; it is not a reason to keep adding features indefinitely.

Do not build a hosted service, dashboard, paid infrastructure, or provider-specific retry presets before this experiment produces a repeat-use signal.

## Outreach drafts

### Russian

> Привет! Я разрабатываю HookStorm — open-source CLI для проверки webhook-обработчиков на повторы, сбои доставки и потерянные подтверждения. Ищу несколько Python/backend-разработчиков, которые принимают webhooks и готовы прогнать небольшой тест на локальном или изолированном staging-окружении. Самый показательный сценарий проверяет ситуацию, когда обработчик уже записал заказ, но HTTP-ответ потерялся: повторная доставка не должна создать второй заказ. Мне важен практический результат: получилось ли запустить тест на реальном тестовом обработчике и показал ли он что-то полезное. Репозиторий: https://github.com/blvxx/HookStorm. Было бы интересно попробовать на одном синтетическом событии?

### English

> Hi! I'm building HookStorm, an open-source CLI for testing webhook consumers under retries, duplicate deliveries, and lost acknowledgements. I'm looking for a few Python/backend engineers who own webhook endpoints and can try a small test in a local or isolated staging environment. The key demo covers a handler that commits an order but loses the HTTP acknowledgement: the retry must not create a second order. I'm looking for hands-on feedback, not just a reaction to the idea. Repo: https://github.com/blvxx/HookStorm. Would you be open to trying it with one synthetic event?

## Feedback record

Use the [anonymized validation session template](VALIDATION_SESSION_TEMPLATE.md) for each independent tester and the aggregate Gate 1 evidence ledger. It records observable outcomes without collecting names, employer/customer identities, endpoint URLs, credentials, payloads or private logs. Keep one record per independent tester:

~~~text
Anonymous tester ID (for example T01):
Role category and technical stack category:
Webhook provider or event type:
Current testing approach:
Installed successfully: yes / no
Ran the local demo: yes / no
Ran against an isolated application endpoint: yes / no
Found a gap in existing tests: yes / no — details:
Would repeat a run or add it to CI: yes / no — why:
Main blocker or missing capability:
Next action agreed:
~~~

The experiment is complete only when the evidence is recorded. Stars, downloads, and “looks cool” comments are not substitutes for independent use. Store anonymized notes only; public names, logos, quotes or results require separate explicit permission. Never retain credentials, payloads, private URLs or customer logs in the validation record.
