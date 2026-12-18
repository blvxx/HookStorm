# HookStorm

[English](README.md) | [Русский](README.ru.md)

**Проверяйте надёжность вебхуков до того, как ошибки попадут в production.**

HookStorm — локальная CLI-утилита для проверки обработчиков вебхуков в контролируемых условиях сбоев. Она отправляет реальные HTTP-запросы на выбранный вами endpoint, воспроизводит повторные и нестандартные доставки и проверяет ответы получателя, а при необходимости — состояние его бизнес-данных.

Смотрите [инженерный разбор HookStorm](https://blvxx.github.io/portfolio/case-studies.html#hookstorm): архитектура, ключевые модули, CI и ограничения проекта.

<!-- PROFILE_CARD_START -->
<!-- Approved original 400x400 visual card. Add at assets/profile-card.webp without cropping or resizing. -->
<!-- PROFILE_CARD_END -->

[![CI](https://github.com/blvxx/HookStorm/actions/workflows/ci.yml/badge.svg)](https://github.com/blvxx/HookStorm/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](https://www.python.org/)
[![Лицензия: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

> **Alpha · исходная версия 0.1.0a5.** Последняя опубликованная pre-release на GitHub — [v0.1.0a4](https://github.com/blvxx/HookStorm/releases/tag/v0.1.0a4). Установка через PyPI пока не включена.

## Быстрый старт

**Требования:** Python 3.11 или новее. Установка через PyPI пока не включена, поэтому пакет устанавливается из исходников.

**Windows PowerShell:**

~~~powershell
git clone https://github.com/blvxx/HookStorm.git
cd HookStorm
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\hookstorm.exe quickstart
~~~

**macOS / Linux:**

~~~bash
git clone https://github.com/blvxx/HookStorm.git
cd HookStorm
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
hookstorm quickstart
~~~

Quickstart запускает retry/duplicate self-test против временного receiver на 127.0.0.1, сохраняет hookstorm-quickstart-report.html и создаёт scenarios/webhook.yaml. Используются синтетические данные, секрет подписи не нужен, внешние endpoint не вызываются. Откройте HTML-отчёт, затем проверьте YAML перед адаптацией к своему receiver.

Чтобы использовать короткую команду hookstorm в следующих примерах, активируйте окружение: .\.venv\Scripts\Activate.ps1 в Windows или source .venv/bin/activate в macOS/Linux. Если PowerShell блокирует активацию, используйте .\.venv\Scripts\hookstorm.exe.

## Что делает HookStorm

HookStorm — локальная CLI-утилита и браузерная консоль для проверки webhook receiver в контролируемых условиях сбоев. Она отправляет HTTP-запросы только на выбранный вами endpoint, проверяет повторы и другие крайние случаи, анализирует ответы и, при необходимости, состояние бизнес-данных. Это **инструмент тестирования**, а не webhook relay, inbox, очередь или production-сервис доставки.

Обычный happy-path тест может не выявить дубликаты, события не по порядку, ошибки проверки подписи, медленные ответы и ситуацию, когда receiver сохранил изменение, но HTTP-подтверждение потерялось. HookStorm воспроизводит такие случаи с помощью повторяемых YAML-сценариев.

| Область | Возможности |
|---|---|
| Поведение доставки | Повторы, экспоненциальная задержка, дубликаты, обратный порядок, ограниченная параллельность (до 50 событий), отложенный старт событий |
| Имитация сбоев | Ошибка соединения до отправки; имитация потери подтверждения после обработки запроса получателем |
| Форматы подписей | Generic HMAC, Stripe, GitHub, Shopify, Slack v0, Telegram secret-token header и Standard Webhooks v1 |
| Проверки | Ожидаемый HTTP-статус, вложенные JSON-проверки по подмножеству, отдельные ожидания для дубликатов |
| Бизнес-состояние | Необязательный read-only GET-запрос после доставок; Bearer- и API-key-аутентификация из переменных окружения |
| Отчёты и история | Автономные HTML, JSON и JUnit XML; локальная SQLite-история и очищенное сравнение результатов |
| Расследования | Сохранённые локальные отчёты, сравнение снимков, повторяющиеся findings и очищенный экспорт JSON/Markdown |

При повторах и дубликатах сохраняются event ID и тело запроса. Подписи с временной меткой пересоздаются для каждой попытки. JSON- и JUnit-отчёты сохраняют исходный порядок сценария, даже если сетевые запросы выполнялись в обратном порядке или параллельно.

## Проверка на локальном receiver

Чтобы выполнить настоящий HTTP-обмен, не выходя из компьютера, откройте второй терминал в каталоге репозитория и запустите:

~~~bash
python examples/receiver.py
~~~

В первом терминале проверьте и запустите сценарий с повтором:

~~~bash
hookstorm validate examples/payment-retry.yaml
hookstorm run examples/payment-retry.yaml --target http://127.0.0.1:8000/webhook/flaky
~~~

Демо receiver один раз возвращает HTTP 503, затем принимает повторный запрос. Отчёт сохраняется в hookstorm-report.html. Для проверки идемпотентности откройте [демо commit-then-drop](docs/demo-walkthrough.md): receiver обрабатывает событие, теряет первое подтверждение и проверяет, что повтор не применит бизнес-эффект второй раз.

## Что попробовать дальше

- [Краткое руководство](docs/onboarding.ru.md) — quickstart, локальный receiver и браузерная консоль.
- [Каталог сценариев](docs/scenario-catalog.ru.md) — повторы, дубликаты, порядок, таймауты, fault injection и подписи.
- [Локальная браузерная консоль](docs/local-web-ui.ru.md) — создание сценариев и локальная история запусков; target остаётся loopback.
- [End-to-end демо](docs/demo-walkthrough.md) — проверка идемпотентности и дополнительное расследование через MCP.
- [GitHub Action](docs/github-action.md), [pytest-интеграция](docs/pytest-integration.md) и [демо на GitHub Pages](docs/demo-pages.md).
- [Дорожная карта](docs/ROADMAP.ru.md) — активен этап Phase 2: Guided local workflow.

Для панели расследований установите дополнительный пакет MCP командой python -m pip install 'hookstorm[mcp]'; см. [настройку источников MCP](docs/mcp-server.md). CI собирает прототип приложения Windows и неподписанный установщик без прав администратора для ревью и демонстраций. Установка, обновление и удаление на чистой машине пока не проверены, поэтому это ещё не публичный desktop-релиз; подробности — в [плане desktop-приложения](docs/desktop-app-roadmap.md).

## Цикл тестирования

![Цикл тестирования вебхуков](./docs/webhook-test-lifecycle.svg)

Сценарии выполняются против контролируемых тестовых получателей и детерминированных условий отказа.

Для разработки установите дополнительные инструменты командой python -m pip install -e ".[dev]", затем выполните ruff check . и pytest. Для pytest-интеграции используйте автоматически обнаруживаемую фикстуру hookstorm; см. [руководство](docs/pytest-integration.md).
## Сценарий — это обычный YAML

Пример отправляет событие создания заказа, повторяет запрос при выбранных HTTP-статусах и проверяет ответ:

```yaml
version: 1
name: Order webhook
retry:
  max_attempts: 3
  backoff_ms: 200
  retry_on: [408, 429, 500, 502, 503, 504]
events:
  - id: order.created
    event_id: evt_order_1001
    payload:
      order_id: order_1001
      total: 12500
    expect_status: [200]
    expect_json:
      accepted: true
```

Сначала проверьте конфигурацию без отправки запросов, затем запустите сценарий:

```bash
hookstorm validate scenarios/order.yaml
hookstorm run scenarios/order.yaml --target http://127.0.0.1:8000/webhook
```

Один сценарий может содержать от 1 до 500 событий. YAML-файл ограничен 16 МиБ и 16 alias. Размер payload каждого события ограничен 1 МиБ, а суммарный размер payload во всём сценарии — 16 МиБ. Номера попыток fault injection не могут превышать `retry.max_attempts`. Неизвестные поля и дублирующиеся YAML-ключи отклоняются, чтобы ошибки конфигурации обнаруживались заранее.

Полное описание параметров и ограничений находится в [руководстве по формату сценариев](docs/scenario-format.md).

## Основные возможности

### Повторы, дубликаты и порядок

- `retry.max_attempts` — общее количество попыток вместе с первой отправкой (1–10).
- `retry.retry_on` задаёт HTTP-статусы, при которых выполняется повтор. Таймауты и транспортные ошибки повторяются независимо от этого списка, пока остаются попытки.
- `delivery.duplicate_count` добавляет повторные доставки с теми же event ID и телом (0–100).
- `delivery.order: reverse` меняет порядок выполнения событий на обратный.
- `delivery.concurrency` запускает независимые события параллельно (1–50); повторы и дубликаты одного события остаются последовательными.
- `events[].schedule_after_ms` задаёт задержку старта события относительно начала всего запуска.

### Детерминированная имитация сбоев

Параметр `delivery.fault_injection` позволяет выбрать попытки для двух клиентских симуляций:

- `connect_error_attempts`: ошибка до того, как запрос попадёт к получателю;
- `response_loss_attempts`: получатель обрабатывает запрос, но HookStorm отбрасывает его ответ до получения подтверждения.

Это управляемые тестовые симуляции, а не сетевой прокси. Чтобы проверить реальное закрытие TCP-соединения получателем после фиксации изменения в БД, запустите `examples/commit-then-drop.yaml` с endpoint демонстрационного receiver `/webhook/commit-then-drop`.

Подробнее: [Неоднозначное подтверждение вебхука](docs/ambiguous-acknowledgements.md).

### Проверка подписей

Поддерживаются следующие провайдеры:

| Провайдер | Заголовок подписи |
|---|---|
| Generic | `X-HookStorm-Signature` |
| Stripe | `Stripe-Signature` |
| GitHub | `X-Hub-Signature-256` |
| Shopify | `X-Shopify-Hmac-Sha256` |
| Slack | `X-Slack-Signature`, `X-Slack-Request-Timestamp` |
| Telegram | `X-Telegram-Bot-Api-Secret-Token` (общий секретный токен заголовка, не криптографическая подпись) |
| Standard Webhooks v1 | `webhook-id`, `webhook-timestamp`, `webhook-signature` |

Для режимов `signature: valid` и `signature: invalid` задайте `HOOKSTORM_SECRET` в окружении терминала. Для Telegram задайте в `HOOKSTORM_SECRET` то же значение, что и `secret_token` при настройке webhook через `setWebhook`; HookStorm отправит его в `X-Telegram-Bot-Api-Secret-Token`. Это проверка общего секретного заголовка, а не HMAC-подпись. Для Slack используется HMAC-SHA256 по `v0:<timestamp>:<raw_body>` и заголовки `X-Slack-Signature` и `X-Slack-Request-Timestamp`. Секреты Standard Webhooks должны иметь префикс `whsec_`. Не помещайте секреты в YAML и не коммитьте их в репозиторий.

Standard Webhooks реализован для v1 HMAC. Асимметричная подпись и ротация ключей пока не поддерживаются.

### Проверка бизнес-состояния после доставки

HTTP 200 сам по себе не доказывает, что заказ или платёж записан только один раз. Добавьте необязательный блок `verify`, чтобы после всех доставок выполнить read-only GET-запрос:

```yaml
verify:
  url: http://127.0.0.1:8000/__hookstorm/state
  expect_status: [200]
  expect_json:
    processed_events: 1
```

HookStorm передаёт заголовок `X-HookStorm-Run`, чтобы receiver мог вернуть состояние текущего запуска. Для проверки поддерживается Bearer- или API-key-аутентификация через переменные окружения. С точки зрения HookStorm probe является read-only; ваш endpoint должен предоставлять состояние без его изменения. Это проверка состояния, которое отдаёт ваш endpoint, а не универсальная гарантия exactly-once.

## Полезные команды

| Команда | Назначение |
|---|---|
| `hookstorm demo` | Запустить локальную демонстрацию retry и duplicate без внешнего endpoint |
| `hookstorm init --template stripe` | Создать стартовый сценарий с примером события и подписи провайдера |
| `hookstorm init --ci-provider gitlab` | Создать pipeline для GitLab CI вместо GitHub Actions |
| `hookstorm update-workflow` | Обновить SHA HookStorm в сгенерированном workflow после обновления |
| `hookstorm watch FILE.yaml` | Перезапускать сценарий при изменении YAML-файла |
| `hookstorm init` | Создать стартовый сценарий и GitHub Actions workflow |
| `hookstorm init --no-workflow` | Создать только сценарий |
| `hookstorm validate FILE.yaml` | Проверить YAML без отправки запросов |
| `hookstorm doctor FILE.yaml` | Проверить конфигурацию и обязательные переменные окружения |
| `hookstorm doctor FILE.yaml --connect` | Дополнительно проверить DNS/TCP и TLS; HTTP-запрос не отправляется |
| `hookstorm run FILE.yaml` | Выполнить сценарий с использованием `HOOKSTORM_TARGET_URL` (или указать `--target URL`) |
| `hookstorm export-pytest FILE.yaml` | Сгенерировать pytest-интеграционный тест |
| `hookstorm history list` | Показать последние локальные запуски |
| `hookstorm history show RUN_ID` | Посмотреть подробности запуска |
| `hookstorm history compare BASELINE_RUN_ID` | Сравнить последний запуск с baseline |
| `hookstorm history export latest --output baseline.json` | Экспортировать очищенный переносимый baseline |

Коды завершения: `0` — проверки пройдены, `1` — сценарий завершился, но одна или несколько проверок не прошли, `2` — ошибка конфигурации или выполнения.

Для локальной разработки задайте `HOOKSTORM_TARGET_URL` один раз и не передавайте
`--target` при каждом запуске `run` или `watch`. Явный `--target` имеет приоритет.
HookStorm не загружает `.env` автоматически: передавайте переменные через shell
или менеджер секретов.

`hookstorm watch scenarios/webhook.yaml` выполняет запуск сразу, а затем отслеживает
изменения файла с указанным интервалом (`--interval`, от 0.2 до 60 секунд). Ошибочные
изменения отображаются, но не завершают watch; после следующего изменения проверки
запустятся снова. Для остановки нажмите Ctrl+C. В интерактивном терминале также отображается прогресс каждой доставки; в CI и при перенаправлении вывода он не засоряет логи.

`hookstorm init --template` поддерживает `generic`, `stripe`, `github`, `shopify`
и `standard-webhooks`. Шаблоны содержат типичные примеры payload и формат подписи.
GitHub-шаблон использует GUID в `X-GitHub-Delivery`. Shopify-шаблон разделяет ID отдельной
доставки (`X-Shopify-Webhook-Id`) и ID действия продавца (`X-Shopify-Event-Id`), а также
содержит примеры домена магазина, версии API и временной метки. Это отправная точка, а не
полная спецификация: адаптируйте данные и проверки под свой receiver.

После осознанного обновления HookStorm выполните `hookstorm update-workflow` в репозитории
приложения. Команда меняет только SHA HookStorm в сгенерированном workflow и сохраняет
остальные настройки. Для GitLab CI укажите `--path .gitlab-ci.yml`.

Чтобы создать GitLab CI вместо GitHub Actions, выполните `hookstorm init --ci-provider gitlab`.
Сгенерированный `.gitlab-ci.yml` намеренно запускается только в default branch. Добавьте
`HOOKSTORM_TARGET_URL` и (для сценариев с подписью) `HOOKSTORM_SECRET` в GitLab CI/CD variables;
секреты храните как masked и protected, а default branch защитите. Pipeline выполняет
preflight, запускает сценарий, сравнивает и обновляет baseline только после успешной проверки
и публикует JUnit-отчёт. По умолчанию feature branches и merge requests не запускают этот job.

## MCP-сервер (опционально)

Установите интеграцию командой `python -m pip install -e ".[mcp]"`, затем запускайте `hookstorm-mcp`. MCP предоставляет локальные инструменты для просмотра истории запусков, проверки YAML-сценариев без раскрытия payload, анализа ошибок с контекстом YAML и (после явного включения) повтора одного или нескольких выбранных неуспешных событий.

Сервер использует локальный транспорт stdio и не открывает сетевой порт. Повтор по умолчанию отключён: нужны `HOOKSTORM_MCP_ENABLE_REPLAY=1` и подтверждение `confirm=true` для конкретного вызова; разрешены только loopback-цели. Перед отправкой также проверяются fingerprint сценария и совпадение адреса с исходным запуском, если пользователь явно не разрешил изменения.

Подробнее: [MCP-сервер HookStorm](docs/mcp-server.md).

## Отчёты и история

Формат отчёта выбирается через `--format html|json|junit`. По умолчанию создаётся HTML. JUnit формирует отдельный testcase для каждой доставки, включая дубликаты, и подходит для CI-систем.

По умолчанию история хранится локально в SQLite:

- Linux / macOS: `~/.hookstorm/history.sqlite3`
- Windows: `%USERPROFILE%\.hookstorm\history.sqlite3`

История и экспортированные baseline не содержат payload, HTTP-заголовки запросов, тела ответов и значения секретов. В них сохраняются служебные идентификаторы, например event ID, и target URL без query string. Проверяйте эти файлы перед передачей другим людям. В POSIX-системах каталог и файлы истории доступны только текущему пользователю.

JSON-baseline позволяет сравнивать запуски между отдельными CI jobs без общей SQLite-базы. См. [интеграцию с CI](docs/ci-integration.md).

## Безопасность по умолчанию

- **По умолчанию разрешён только loopback.** Команда `hookstorm run` блокирует удалённые цели, пока пользователь явно не разрешит их.
- Для удалённого HTTPS требуется `--allow-remote`.
- Для HTTP вне loopback нужны оба флага: `--allow-remote --allow-insecure-http`. Предпочитайте HTTPS.
- Перенаправления не выполняются, credentials внутри URL отклоняются, переменные окружения с настройками HTTPX proxy не используются.
- Тела HTTP-ответов читаются потоково с лимитом 2 МиБ. HookStorm запрашивает identity encoding и отклоняет неожиданное сжатие до декомпрессии.
- В отчёты не попадают payload, заголовки запросов, тела ответов и секреты. При этом отчёты содержат информацию о target и идентификаторы событий.
- Используйте изолированные development- или staging-данные. Не запускайте хаотические сценарии против production-платежей или критической инфраструктуры.

Подробнее: [Политика безопасности](SECURITY.md) и [Архитектура](docs/architecture.md).

## Интеграция с GitHub Actions

Выполните `hookstorm init` в корне репозитория вашего приложения. Команда создаст:

- `scenarios/webhook.yaml` — сценарий, который нужно адаптировать под ваш receiver;
- `.github/workflows/webhook-regression.yml` — готовый workflow для staging.

В GitHub Environment `staging` задайте `HOOKSTORM_TARGET_URL` как variable, а `HOOKSTORM_SECRET` как secret, если используются подписи. Созданный workflow пропускает pull request из fork-репозиториев, выполняет preflight до отправки событий и обновляет baseline только после успешного доверенного запуска из `main`.

Подробнее о настройке, baseline и защите staging: [Интеграция с CI в репозиториях приложений](docs/ci-integration.md).

## Ограничения и известные границы

- Не более 500 событий в сценарии; payload одного события — до 1 МиБ.
- До 50 параллельных независимых событий; до 100 дополнительных дубликатов на событие.
- Таймаут одного HTTP-запроса — до 5 минут. Общий бюджет запуска — 60 минут по умолчанию, настраивается до 24 часов.
- Лимит тела ответа — 2 МиБ; сжатые ответы отклоняются. JSON-значения сценариев, ответы, разбираемые для проверок, и импортируемая история ограничены 128 уровнями вложенности объектов/массивов.
- Клиентская симуляция потери ответа не является настоящим сетевым обрывом. Для теста реального TCP close используйте демонстрационный сценарий commit-then-drop.
- Standard Webhooks поддерживается только в режиме v1 HMAC.

## Документация

- [Формат сценариев](docs/scenario-format.md)
- [Архитектура](docs/architecture.md)
- [Неоднозначные подтверждения и идемпотентность](docs/ambiguous-acknowledgements.md)
- [Сценарий потери подтверждения после commit](docs/articles/webhook-acknowledgement-loss.ru.md)
- [Интеграция с GitHub Actions](docs/ci-integration.md)
- [История изменений](CHANGELOG.md)
- [Политика безопасности](SECURITY.md)
- [Участие в разработке](CONTRIBUTING.md)
- [Чек-лист релиза](docs/release-checklist.md)
- [План проверки спроса (англ.)](docs/user-validation.md)

## Разработка

```bash
python -m pip install -e ".[dev]"
ruff check .
pytest
python -m build --sdist --wheel --outdir dist
python scripts/smoke_wheel.py --all
```

Для реальных браузерных UI-тестов установите отдельную дополнительную зависимость и Chromium:

```bash
python -m pip install -e ".[browser-test]"
python -m playwright install chromium
pytest browser_tests -q
```

Chromium-набор запускает локальный UI HookStorm на временном loopback-порту и использует только временные сценарии и историю. Проверяются клавиатурная навигация, восстановление через command palette, preview/save сценария и отсутствие горизонтального переполнения на узких экранах. Эти проверки не заменяют ручную проверку скринридера, реального touch-устройства и загрузок отчётов в разных ОС.

Основной CI проверяет Python 3.11–3.14 на Ubuntu, а также Python 3.12 на Windows и macOS. В каждой конфигурации запускаются lint и тесты, собираются wheel и source distribution, затем оба артефакта устанавливаются и проверяются в чистом окружении. Отдельный Chromium workflow запускает браузерные проверки при push в `main`.

## Лицензия

MIT. См. [LICENSE](LICENSE).
