# Дорожная карта HookStorm

**Владелец продукта:** blvxx  
**Статус продукта:** alpha  
**Текущая версия исходников на момент фиксации плана:** 0.1.0a5  
**Дата фиксации плана:** 6 декабря 2026  
**Главный планируемый путь:** единый Python engine → CLI и локальный интерфейс → desktop-приложение, с профессиональными возможностями расследования и MCP.

> Этот документ — источник истины для приоритетов и фаз развития HookStorm. Он описывает целевое состояние и критерии завершения, а не утверждает, что запланированные возможности уже реализованы. Фактическое состояние каждой задачи должно подтверждаться кодом, тестами, CI и/или опубликованным релизом.

Операционный порядок коммерциализации: [COMMERCIAL_EXECUTION_PLAN.ru.md](COMMERCIAL_EXECUTION_PLAN.ru.md) (English: [COMMERCIAL_EXECUTION_PLAN.md](COMMERCIAL_EXECUTION_PLAN.md)). Спецификация платного продукта: [PAID_PRODUCT_SPEC.md](PAID_PRODUCT_SPEC.md); архитектура подписок: [SUBSCRIPTIONS_ARCHITECTURE.md](SUBSCRIPTIONS_ARCHITECTURE.md). Общие правила для AI-агентов: [AGENTS.md](../AGENTS.md).

## 1. Видение продукта

**HookStorm — локальная инженерная платформа для проверки надёжности webhook-интеграций, воспроизведения сбоев, проверки идемпотентности и расследования проблем доставки.**

HookStorm должен одинаково хорошо обслуживать два сценария:

1. Разработчик запускает готовый локальный тест, получает понятный результат и не обязан знать YAML или внутреннюю архитектуру HTTP.
2. Инженер описывает точный YAML-сценарий, подключает HookStorm к pytest/CI или использует MCP для расследования с доказательствами и явными ограничениями.

CLI, локальная Web UI, desktop shell, pytest-плагин, GitHub Action и MCP должны использовать **одно Python-ядро**. Нельзя создавать отдельный движок доставки или параллельно реализовывать retry/validation/security в интерфейсах.

## 2. Продуктовые принципы и неизменяемые границы

1. **Local-first.** Локальный loopback — безопасный путь по умолчанию. Удалённая цель требует явного opt-in. Не ослаблять защиту SSRF/DNS rebinding ради удобства.
2. **Один execution core.** Валидация сценариев, доставка, повторы, подписи, проверки, история и политика безопасности принадлежат Python core.
3. **Детерминированность.** Fault injection, задержки, порядок и случайные вариации должны воспроизводиться. Если используется jitter, он должен поддерживать фиксированный seed и явно отражаться в результате.
4. **Evidence before conclusions.** Наблюдение провайдера, запись receiver и локальный запуск — разные типы свидетельств. Отсутствие записи не доказывает отсутствие действия. Не подтверждать root cause без достаточных, согласованных receiver-side evidence.
5. **Read-only by default.** Исследование источников не должно менять состояние. Replay — отдельное действие с явным подтверждением, ограничениями цели и проверками бизнес-состояния.
6. **Privacy by design.** Не сохранять payload, сырые response body, заголовки авторизации или секреты в истории и стандартных отчётах. Новые поля должны проходить whitelist/redaction review.
7. **No production claims without proof.** Локальное демо, synthetic fixtures и CI не равны production deployment или независимому пользовательскому подтверждению.
8. **Backward compatibility.** Изменение формата YAML, result JSON, SQLite history или публичных CLI/API команд требует оценки совместимости, миграции/версии схемы и тестов.
9. **Human-readable UX.** Сложные опции должны иметь безопасные значения по умолчанию, ясные подсказки и actionable errors. Продвинутый YAML/CLI остаётся доступен.
10. **No feature inflation.** Новые крупные направления не вытесняют текущую фазу без записанного решения и обоснования.

## 3. Архитектурная целевая модель

- **Core:** config/schema validation, safety, runner, retry policy, signing, assertions, history, reports.
- **Interfaces:** CLI, local HTTP API / browser UI, optional desktop shell, pytest plugin, GitHub Action.
- **Investigation:** provider adapters, receiver evidence adapters, correlation, consistency analysis, investigation exports.
- **MCP:** интерфейс над существующими domain operations; никаких скрытых обходов безопасности и отдельной логики исполнения.
- **Storage:** локальные сценарии, SQLite history и явный экспорт/импорт. Облачная синхронизация не входит в текущую стратегию.

Рефакторинг должен сохранять границы: UI не импортирует внутренности runner напрямую там, где можно использовать application/service API; MCP tools должны быть тонкими адаптерами к проверяемым операциям; доменная логика не должна зависеть от Qt или HTTP handler.

## 4. Приоритеты и фазы

### Phase 1 — Core hardening (завершена 6 декабря 2026)

**Цель:** укрепить существующее ядро и подготовить кодовую базу к безопасному расширению.

Объём работ:

- [x] Аудит retry, timeout, cancellation, concurrency, response handling и fault injection.
- [x] Добавить управляемую retry policy: ограниченный exponential backoff, поддержка HTTP `Retry-After`, настраиваемый jitter с воспроизводимым seed.
- [x] Проверять и фиксировать вычисленную задержку повтора, её источник и факт ограничения верхним пределом.
- [x] Классифицировать сетевые и прикладные ошибки без записи чувствительных данных.
- [x] Проверить абсолютные deadline для delivery, verification и всего run.
- [x] Усилить тесты на повторные попытки, concurrency, отмену задач, медленные/бесконечные ответы, некорректные заголовки и крайние случаи.
- [x] Провести аудит fingerprint и совместимости сценариев при добавлении новых retry-параметров.
- [x] Провести аудит SQLite history: schema/versioning, старые базы, атомарные обновления и приватные права файлов.
- [x] Разделить крупные UI/MCP-модули на логические части без изменения публичного поведения; делать это отдельными небольшими шагами.
- [x] Проверить, что CI подтверждает тесты, lint, wheel/sdist build и clean-install smoke test.

**Правила retry policy:**

- Сохранить старое поведение при отсутствии новых опций.
- Не использовать случайность без явного включения.
- Jitter должен быть воспроизводим при заданном seed, включая параллельные события.
- `Retry-After` поддерживает delta-seconds и HTTP-date.
- Соблюдать установленный верхний предел ожидания; если серверный интервал ограничен настройкой, явно сообщать об этом в метаданных попытки и документации.
- Не делать паузу после последней попытки.
- Рассчитывать worst-case run duration с учётом допустимых задержек retry.
- Не менять event ID, payload и идемпотентную идентичность между попытками.

**Критерии завершения Phase 1:**

- все существующие тесты проходят;
- новые retry policy cases покрыты unit и integration tests;
- старые YAML сценарии продолжают валидироваться без изменений;
- новые параметры строго валидируются, неизвестные поля отклоняются;
- CI green на поддерживаемой матрице;
- history не сохраняет секреты, payload или сырые response данные;
- крупные рефакторинги не меняют внешнее поведение и сопровождаются регрессионными тестами;
- документация описывает точную семантику задержек, deadline и error categories.

### Phase 2 — Guided local workflow (текущий фокус)

План реализации и аудит существующей UI-базы: [PHASE-2-PLAN.md](PHASE-2-PLAN.md).

**Цель:** сделать первый успешный тест понятным без знания YAML и командной строки.

- [x] Scenario Builder: формы для event, target, signature, retry, duplicate, order и verification.
- [x] Встроенные шаблоны для generic, Stripe, GitHub, Shopify, Standard Webhooks, Slack и Telegram.
- [x] Локальный YAML-редактор: загрузка существующего сценария, редактирование, проверка/предпросмотр и сохранение отдельной копии; неподдерживаемые поля отклоняются, а не теряются. Сохранение доступно только после свежего preview текущего YAML и имени файла; любые изменения сбрасывают preview.
- [x] Ясно обозначить loopback-only browser UI; проверка authorized staging остаётся отдельным CLI workflow с явным opt-in.
- [x] Разделить простой и расширенный режимы Scenario Builder; редкие параметры доставки, retries, подписи и verification скрыты в Advanced options.
- [x] Хронология результата и live progress: событие, попытка, HTTP status, время, категория ошибки и параметры retry (PR #162).
- [x] Пустая история и ошибки загрузки истории имеют отдельные состояния и понятное восстановление.
- [x] Inline field errors: привязка к полю, aria-invalid/aria-describedby, перенос фокуса и assertive announcements (PR #165).
- [x] Контекстные подсказки следующего шага для известных транспортных, HTTP- и response-категорий; неизвестные причины не классифицируются.
- [x] Добавлены короткие пояснения на русском и английском для названия сценария, event type/ID, ожидаемых HTTP-кодов, payload и проверки JSON-ответа.
- [x] Добавлены двуязычные пояснения расширенных настроек retry и verification: число попыток, Retry-After, параллельность, смещение времени, read-only проверка состояния и учётные данные через переменные окружения.
- [x] Добавлены контекстные подсказки на русском и английском для ошибок preflight: сценарий, target, query-параметры URL, signing secret, verification target/auth и сетевое соединение. Подсказки опираются на стабильные label/status и не раскрывают секреты или raw exceptions.
- [ ] Завершить оставшиеся контекстные подсказки следующих шагов и ручную приёмку первого запуска: startup, выбор сценария, preflight, выполнение, история, экспорт, доступность и узкие экраны. Сквозной loopback API-тест покрывает preview → save → preflight → run → history → HTML report; проверка в реальном браузере и assistive technology ещё не выполнена.
- [x] Сохранять все поддерживаемые схемой расширенные YAML-поля через исходный редактор; неизвестные поля отклоняются каноническим валидатором.

**Критерии завершения:**

- новичок проходит quickstart без ручного редактирования YAML;
- advanced YAML workflow остаётся доступен;
- UI не содержит собственного execution/retry engine;
- local server остаётся loopback-only и проверяет допустимые Host/Origin;
- тесты подтверждают безопасность и сценарий первого запуска.

### Phase 3 — Investigation 2.0

**Цель:** сделать расследование событий наглядным, объяснимым и основанным на источниках.

- [x] Единая временная шкала provider, receiver, local run и trace observations; provenance источников реализован в `5d857bbd`.
- [x] Correlation graph: event ID, provider delivery ID, request ID, trace ID и local run ID (PR #180).
- [x] Отображение источника, времени, полноты, identity match и ограничений каждого доказательства; неизвестные значения остаются явными.
- [x] Чёткие состояния: consistent, conflicting, incomplete, insufficient evidence.
- [x] Не показывать искусственный confidence score без валидированной методики; неподтверждённое поле confidence удалено в PR #183.
- [x] Incident report: facts, contradictions, confirmed receiver error, unknowns, evidence coverage and safe next steps; sourced facts carry explicit evidence references in browser and Markdown views. Manual browser, accessibility and report-level acceptance remain tracked separately in [PHASE-3-PLAN.md](PHASE-3-PLAN.md).
- [x] Шаблоны расследований для invalid signature, duplicate payment/order, missed acknowledgement, ordering, timeout и downstream failure (PR #181).
- [x] Сравнение инцидентов и повторяющиеся finding IDs с точной ссылкой на источник (PR #182).

**Критерии завершения:**

- каждый факт в отчёте имеет источник и identity relation;
- конфликтующие источники блокируют категоричные выводы;
- provider observations не выдаются за receiver-side root cause;
- export не содержит payload, secrets, auth headers и raw response bodies;
- replay не запускается из read-only investigation.

### Phase 4 — Desktop beta

**Цель:** выпустить удобное устанавливаемое приложение без второго движка.

- [ ] Довести текущий PySide6 + Qt WebEngine prototype до надёжного lifecycle.
- [ ] Проверить запуск/остановку local engine, ephemeral loopback port, ошибки старта и graceful shutdown.
- [ ] Убедиться, что после закрытия окна не остаётся случайного server process/listener.
- [ ] Сделать управляемые каталоги scenarios, evidence и history; видимые пути и понятный backup/export.
- [ ] Показать status/readiness локального engine.
- [ ] Собрать self-contained Windows build и installer; проверить на чистой Windows VM без глобального Python.
- [ ] Проверить обновление и удаление, не стирая пользовательские сценарии/историю без явного согласия.
- [ ] Сравнить PySide6 с Tauri + Python sidecar только на базе измеренной сборки, lifecycle и затрат поддержки.
- [ ] После Windows beta оценить macOS/Linux packaging.

**Критерии завершения:**

- чистая установка и удаление воспроизводимы;
- приложение запускается без заранее установленного Python;
- остановка закрывает принадлежащие приложению процессы;
- core и CLI продолжают работать независимо от desktop;
- Qt остаётся optional dependency для CLI пользователей.

### Phase 5 — Developer ecosystem and release quality

**Цель:** сделать HookStorm простым для установки и внедрения в существующие engineering workflows.

- [ ] Синхронизировать версию, CHANGELOG, tag и release assets.
- [ ] Включить PyPI Trusted Publishing только после настройки и проверки владельца project name, GitHub environment и OIDC.
- [ ] Укрепить GitHub Action: pin версии, отчёты, примеры и workflow security.
- [ ] Поддерживать pytest plugin и generated CI templates с обратной совместимостью.
- [ ] Добавить официальные MCP compatibility smoke tests.
- [ ] Рассмотреть PR annotations и дополнительные CI форматы только при подтверждённом спросе.
- [ ] Публиковать SBOM/provenance и подпись артефактов после определения подходящего процесса.
- [ ] Согласовать Linux/macOS/Windows package matrix.

**Критерии завершения:**

- clean install из опубликованного package работает;
- release assets соответствуют tag/version/commit;
- CI action устанавливает точную закреплённую версию;
- PyPI publish, если включён, использует Trusted Publishing/OIDC и защищённое environment;
- release notes и known limitations актуальны.

### Phase 6 — Independent validation and expansion

**Цель:** проверить, что HookStorm полезен независимым инженерным командам, прежде чем увеличивать продуктовый масштаб.

- [ ] Провести hands-on тесты с разработчиками Python backend и командами, владеющими webhook receivers.
- [ ] Зафиксировать проблемы установки и первого запуска.
- [ ] Получить сценарии из изолированных тестовых или staging окружений.
- [ ] Измерить, обнаруживает ли HookStorm пробелы в существующих тестах.
- [ ] Проверить повторное использование: добавлен ли сценарий в CI/предрелизный workflow.
- [ ] Сформировать приоритеты по наблюдаемой обратной связи, а не по числу идей.
- [ ] Только после повторяющейся потребности оценивать proxy mode, multi-language SDK, plugins, team collaboration или hosted service.

**Критерии завершения:**

- есть задокументированные независимые hands-on результаты;
- обратная связь отделена от предположений;
- известны основные причины отказа от повторного использования;
- решение о расширении платформы содержит подтверждённое обоснование.

### Phase 7 — Проверка коммерческого потенциала и продуктализация (условная)

**Цель:** определить, стоит ли превращать HookStorm в устойчивый коммерческий продукт. Эта фаза исследовательская: её нельзя начинать только потому, что появилась идея монетизации.

Условие входа — Phase 6 должна подтвердить повторяющуюся ценность для пользователей:
- [ ] Провести структурированные интервью с командами, отвечающими за webhook-интеграции и разбор инцидентов.
- [ ] Выбрать узкий сегмент покупателей и дорогую для них проблему; отдельно определить пользователя, технического оценщика и владельца бюджета.
- [ ] Подтвердить повторное использование в реальных workflow разработки/CI, а не только положительные отзывы или скачивания.
- [ ] Проверить готовность платить конкретными предложениями или пилотами; фиксировать возражения и альтернативы.
- [ ] Сравнить модели: open-core с платными возможностями, лицензии для команд/enterprise, платная поддержка или hosted service.
- [ ] Оценить затраты на поддержку, сопровождение, инфраструктуру, безопасность, compliance и привлечение клиентов до выбора модели.
- [ ] Определить, что останется open source и какие возможности, если вообще какие-либо, станут платными; не вводить искусственные ограничения, разрушающие ценность основного инструмента.
- [ ] При рассмотрении hosted-функций разработать отдельную threat model и правила хранения данных. По умолчанию не собирать клиентские payload и secrets.
- [ ] Запускать небольшой платный пилот только при наличии реального покупателя, чётких границ работ и возможности обеспечить поддержку.

**Контрольное решение:** переходить к коммерческой продуктализации только при наличии повторного использования, конкретного покупателя и проблемы, подтверждённой готовности платить и устойчивой модели поставки. Иначе оставить HookStorm полезным, самостоятельным open-source проектом и вернуться к вопросу позже на основании новых данных.

**Критерии завершения:** задокументированное решение go/no-go, проверенная гипотеза целевого сегмента и цены, явная граница open-source/commercial, оценка затрат и поддержки, а также security/privacy review для hosted-компонентов. Завершение исследования не означает автоматический коммерческий запуск.

## 5. Отдельный исследовательский backlog (не блокирует текущие фазы)

| Идея | Возможная ценность | Условие рассмотрения |
|---|---|---|
| Local traffic replay proxy | Более реалистичные TCP/TLS/connection fault сценарии | После Phase 1; отдельная threat model |
| OpenAPI / JSON Schema import | Контрактные проверки и генерация сценариев | После базовых assertions и Scenario Builder |
| PR annotations / SARIF | Удобнее CI feedback | После стабилизации result schema |
| Plugin architecture | Пользовательские adapters/assertions | После стабилизации extension API |
| Distributed/load scenarios | Поведение при большом потоке событий | Нужны bounded resource model и отдельные safety controls |
| Multi-language SDKs | Python, JS, Go, Java receivers | После независимой проверки спроса |
| Team workspaces / hosted service | Совместная история и отчёты | Только после подтверждения спроса, отдельной security/operations модели и условной коммерческой фазы |

## 6. Что не входит в текущую стратегию

- превращение HookStorm в webhook relay, inbox, message broker или замену provider delivery infrastructure;
- обещание exactly-once delivery;
- автоматическое изменение production систем;
- автоматический replay production событий;
- hosted SaaS, облачная синхронизация и хранение клиентских payload до прохождения условных gate по спросу, безопасности и операционной модели;
- переписывание существующего Python execution engine на JavaScript/Rust ради desktop UI;
- AI-generated root cause без источников и проверяемых доказательств.

## 7. Definition of Done для любой задачи

Задача считается завершённой только при выполнении применимых пунктов:

1. Реализация находится в правильном слое архитектуры.
2. Добавлены unit/integration/regression tests.
3. Существующее поведение и обратная совместимость проверены.
4. Ошибки, таймауты и граничные условия имеют определённое поведение.
5. Секреты, payload и private metadata защищены.
6. Документация и примеры обновлены.
7. Lint, тесты, package build и относящиеся к задаче CI проходят.
8. Статус задокументирован как implemented, tested, released или planned — без подмены одного другим.

## 8. Журнал выполнения

Обновлять этот раздел после каждого существенного этапа. Не отмечать задачу выполненной только потому, что изменён план или написан код — нужна проверка.

### 2026-12-06 — план зафиксирован

- Создана единая шестифазная дорожная карта.
- Установлен текущий фокус: Phase 1 — Core hardening.
- План включает retry policy, error classification, history compatibility, UI/MCP modularization и CI quality gates.
- Фактическая реализация Phase 1 ещё не подтверждена этим документом; её статус обновляется отдельными коммитами и результатами CI.

### 6 декабря 2026 — первый инкремент Phase 1 (PR #123)

**Реализовано в PR-ветке; ещё не выпущено в релиз:**

- Добавлен отдельный модуль retry policy: ограниченный exponential backoff, опциональный разбор `Retry-After` (delta-seconds и HTTP-date) и детерминированный full jitter на основе seed/event/duplicate/attempt.
- Добавлено ограничение максимального серверного ожидания. Если корректный `Retry-After` превышает лимит, HookStorm пропускает повтор, а не отправляет его раньше запрошенного срока.
- Сохранено старое поведение повторов и прежние scenario fingerprints, когда новые параметры отсутствуют или имеют значения по умолчанию.
- Добавлена стабильная классификация транспортных, HTTP- и response-ошибок; метаданные задержки повтора показываются в HTML, JSON history и JUnit.
- Расширена history-санитизация через строгий allowlist; исходный заголовок Retry-After не сохраняется.
- Добавлены unit-, runner-, config- и history-тесты; описан новый YAML-формат retry.
- Добавлены AI entry points для AGENTS, Claude Code, Gemini CLI, GitHub Copilot, Cursor и Windsurf. Все ссылаются на эту дорожную карту и `AGENTS.md`, не создавая отдельных планов.

**Подтверждение проверок:** полная CI-матрица и webhook-scenario workflow успешно прошли на кодовом коммите [`5b9fe016`](https://github.com/blvxx/HookStorm/commit/5b9fe01605c632b4740fce27a988bfa64ffcc9eb): Linux/Python 3.11–3.14, Windows/Python 3.12, macOS/Python 3.12, сборка пакетов, проверка метаданных, clean-install smoke tests, MCP tests и webhook scenarios. Последующая вершина PR добавляет только AI instruction entry points; её отдельный CI указан в [PR #123](https://github.com/blvxx/HookStorm/pull/123).

**Phase 1 остаётся в работе.** Инкремент retry реализован и проверен CI, но ещё не выпущен. Совместимость со старой SQLite history подтверждена отдельным регрессионным тестом. Остаются аудит retry/concurrency/cancellation, дальнейшая декомпозиция MCP server и дополнительные крайние случаи. Не отмечать Phase 1 завершённой, пока не выполнены все критерии приёмки выше.

### 6 декабря 2026 — модульная декомпозиция Phase 1 и проверка history (PR #125, #127, #129)

- **Проверено CI и объединено:** [PR #125](https://github.com/blvxx/HookStorm/pull/125) вынес HTML-шаблон local UI и privacy-safe модель представления расследования в отдельные модули. До merge прошли полная CI-матрица, webhook scenario workflow и сборка Windows desktop.
- **Проверено CI и объединено:** [PR #127](https://github.com/blvxx/HookStorm/pull/127) вынес политику выбора MCP-источников в `mcp_selection.py`. Прошли MCP-specific job, Linux/Python 3.11–3.14, Windows/Python 3.12 и macOS/Python 3.12; webhook scenario tests также прошли.
- **Проверено CI и объединено:** [PR #129](https://github.com/blvxx/HookStorm/pull/129) вынес privacy-safe диагностику MCP и сводки сценариев в `mcp_diagnostics.py`, сохранил совместимые импорты через `mcp_server.py` и добавил регрессионные тесты для безопасных retry metadata, трактовки response loss, границ доказательности HTTP 409 и исключения payload/значений заголовков из контекста. MCP-job прошёл 66 тестов; полная матрица прошла на Linux/Python 3.11–3.14, Windows/Python 3.12 и macOS/Python 3.12; webhook scenario workflow также прошёл.
- **Проверка совместимости history:** существующие тесты создают SQLite-таблицу `runs` старого формата до появления retry metadata и проверяют, что `get_run` и `list_runs` читают старые записи, а инициализация добавляет новые таблицы. Также уже есть тесты owner-only permissions для базы по умолчанию и атомарного резервирования guarded replay при конкурентных вызовах. Разрушающая миграция или переписывание схемы не вводились.
- **Проверено CI и объединено:** [PR #139](https://github.com/blvxx/HookStorm/pull/139) проверяет, что общий timeout runner отменяет параллельные worker обработки ответа и дожидается их завершения до возврата. [PR #140](https://github.com/blvxx/HookStorm/pull/140) ограничивает чтение baseline JSON размером 10 МиБ + один контрольный байт и проверяет обе границы. Для обоих изменений прошли полная Linux/Windows/macOS и MCP CI-матрица, а также webhook integration.
- **На проверке:** дополнительные SQLite-регрессионные тесты проверяют, что существующий файл базы с избыточно открытыми POSIX permissions переводится в `0600`, а физически повреждённая SQLite-база диагностируется без изменения её байтов.

**Phase 1 остаётся активной.** Инкременты декомпозиции UI и MCP в PR #125, #127, #129, #131 и #132 объединены и проверены CI. Полный аудит retry/concurrency/cancellation, защиты history и всех остальных критериев Phase 1 ещё требуется.

- **Проверено CI и объединено:** [PR #131](https://github.com/blvxx/HookStorm/pull/131) вынес корреляцию provider и receiver evidence в `mcp_correlations.py`; целевые тесты безопасности URL/target и полная матрица Linux/Windows/macOS прошли.
- **Проверено CI и объединено:** [PR #132](https://github.com/blvxx/HookStorm/pull/132) вынес безопасную загрузку сценариев в `mcp_scenarios.py`: разрешение корня, ограничение путей, проверку YAML-расширений и лимит 2 МиБ. Специализированные security-тесты, полная CI-матрица и webhook integration workflow прошли.
- **Проверено CI и объединено:** [PR #133](https://github.com/blvxx/HookStorm/pull/133) вынес подготовку одиночного и пакетного replay в `mcp_replay.py`, сохранив совместимые импорты из `mcp_server.py`. Тесты покрывают eligibility неуспешной доставки, уникальность событий, ограничения batch, fingerprints сценариев, смену target и явное подтверждение изменений.
- **Проверено CI и объединено:** [PR #135](https://github.com/blvxx/HookStorm/pull/135) сериализует проверку и обновление состояния replay-attempt через SQLite `BEGIN IMMEDIATE`. Регрессионный тест одновременно запускает переходы `verified` и `outcome_unknown` и проверяет, что успешно завершается ровно один. Полная CI-матрица Linux/Python 3.11–3.14, Windows/Python 3.12, macOS/Python 3.12 и MCP job завершилась успешно; webhook integration workflow также прошёл. Merge commit: [`d84ff828`](https://github.com/blvxx/HookStorm/commit/d84ff8285fbc8fe3b97ae54c603c156f00a49e56).
- [PR #134](https://github.com/blvxx/HookStorm/pull/134) закрыт как устаревшая ветка; его исправление перенесено в чистую ветку PR #135 и объединено только после успешного CI.

- **Проверено CI и объединено:** [PR #137](https://github.com/blvxx/HookStorm/pull/137) вынес чистые helper-функции investigation timeline в `mcp_timeline.py`: безопасную проекцию receiver records по allowlist, проверку provider timestamp в окне расследования и детерминированную сортировку. Тесты покрывают границы окна, некорректные timestamp, исключение payload/headers и порядок сортировки. Публичный MCP tool и структура ответа сохранены.
- **Проверено CI и объединено:** [PR #138](https://github.com/blvxx/HookStorm/pull/138) вынес сводку idempotency business-state probe и явный allowlist полей для отчёта/сохранения из вложенного replay-handler в `mcp_replay.py`. Регрессионный тест подтверждает исключение request headers, response body и raw diagnostics. Полная матрица Linux/Windows/macOS, MCP job, package smoke tests и webhook integration workflow прошли.
- **Проверено CI и объединено:** [PR #139](https://github.com/blvxx/HookStorm/pull/139) добавил runner-level регрессионный тест: два параллельных worker доходят до обработки ответа, общий deadline срабатывает, после чего тест проверяет отмену и завершение обоих worker до возврата `run_scenario`. CI Linux/Python 3.11–3.14, Windows/Python 3.12, macOS/Python 3.12 и MCP job прошёл.
- **Проверено CI и объединено:** [PR #140](https://github.com/blvxx/HookStorm/pull/140) ограничивает импорт baseline JSON размером 10 МиБ: файл читается максимум до `лимит + 1 байт`; тесты проверяют отказ выше лимита и приём файла ровно на границе.
- **Проверено CI и объединено:** [PR #141](https://github.com/blvxx/HookStorm/pull/141) проверяет, что права уже существующего POSIX-файла базы ужесточаются до `0600`, а физически повреждённая SQLite-база диагностируется без изменения её байтов.
- **Проверено CI и объединено:** [PR #142](https://github.com/blvxx/HookStorm/pull/142) ограничивает размер новых санитизированных записей истории и экспортируемых baseline 10 МиБ, согласуя запись с лимитом импортёра. Слишком большие записи отклоняются до открытия базы, а экспорт — до записи в файл назначения.
- **Проверено CI и объединено:** [PR #143](https://github.com/blvxx/HookStorm/pull/143) подтверждает, что слишком большой экспорт оставляет существующий файл назначения побайтно неизменным.
- **На проверке в PR #144:** `save_run` отклоняет повторный `run_id`; для обогащения результата верификацией вводится отдельный `update_run`, который требует неизменности исходного запуска и данных доставок.

### 6 декабря 2026 — неизменяемость истории запусков (PR #144)

- **Проверено CI и объединено:** [PR #144](https://github.com/blvxx/HookStorm/pull/144) заменяет разрушающий INSERT OR REPLACE на обычную вставку с отказом при повторном ID запуска, сохраняя исходную запись. Отдельная операция update_run разрешает добавлять метаданные верификации только при неизменности идентичности запуска и доказательств доставки.
- Регрессионные тесты проверяют отказ при повторном ID, сохранность исходной записи, безопасное добавление верификации и запрет изменения данных доставки. CI и webhook-scenario workflow успешно прошли на PR head [0a5c5b73](https://github.com/blvxx/HookStorm/commit/0a5c5b738e9ebc1db822867fc3bf914620f4eb46); merge commit: [1fb2fb36](https://github.com/blvxx/HookStorm/commit/1fb2fb364e0e7084228df3bc806db59087f80022).
- **Phase 1 остаётся активной.** Следующий инкремент аудита добавляет отдельное покрытие отмены запуска по запросу вызывающего кода для параллельных response workers; это дополняет существующий тест отмены по общему deadline и не меняет runtime-поведение.

### 6 декабря 2026 — отмена runner и упаковка UI

- **Проверено CI и объединено:** [PR #145](https://github.com/blvxx/HookStorm/pull/145) добавляет отдельное покрытие отмены запуска вызывающим кодом для двух параллельных response workers. Тест проверяет, что оба worker выполняют очистку до передачи отмены обратно вызывающему коду. Все семь CI jobs прошли; merge commit: [`1936a06a`](https://github.com/blvxx/HookStorm/commit/1936a06aa5bbbd7d4efbdb02a97f495776ecaa65).
- **Проверено CI и объединено:** [PR #146](https://github.com/blvxx/HookStorm/pull/146) переносит текущий HTML консоли в ресурс пакета через `importlib.resources`; проверки wheel/sdist и установленного артефакта прошли. Это заменяет устаревший PR #126 без отката актуального UI и API. Merge commit: [`143b1666`](https://github.com/blvxx/HookStorm/commit/143b1666336fcf0ca5c7207c9a3d508e765e081d).

### 6 декабря 2026 — версионирование SQLite-схемы (PR #147)

- **Проверено CI и объединено:** [PR #147](https://github.com/blvxx/HookStorm/pull/147) добавляет `PRAGMA user_version`, транзакционно обновляет старые базы без версии и отклоняет базы с будущей версией до любых изменений. Тесты проверяют миграцию legacy-базы, сохранность существующих запусков и отсутствие изменений для будущей версии схемы. Все семь CI jobs и webhook integration workflow прошли; merge commit: [`809554ad`](https://github.com/blvxx/HookStorm/commit/809554ad69654d9b4530b9bcc292dbd0eebb2987).

### 6 декабря 2026 — выделение поиска доставок и provider tools MCP

- **Проверено CI и объединено:** [PR #148](https://github.com/blvxx/HookStorm/pull/148) переносит ограниченный поиск по санитизированной истории доставок в `mcp_search.py`. Публичный контракт MCP tool, фильтрация, лимиты и privacy projection сохранены. Полная матрица CI, проверки сборки и установки пакетов, MCP-тесты и webhook integration workflow прошли; merge commit: [`30e1645f`](https://github.com/blvxx/HookStorm/commit/30e1645f610895626823663769cd850c485dead8).
- **Проверено CI и объединено:** [PR #149](https://github.com/blvxx/HookStorm/pull/149) переносит регистрацию read-only MCP-инструментов GitHub webhook deliveries и Stripe Events в `mcp_provider_tools.py`. Provider adapters, callbacks корреляции, имена инструментов, схемы аргументов, форматы ответов и режим только чтения сохранены. Полная матрица из семи CI jobs, MCP job и webhook integration workflow прошли; merge commit: [`893d305c`](https://github.com/blvxx/HookStorm/commit/893d305ca6a6d48b6d0850d5e3d6b2abc8ca6787).
- **На проверке в PR #150:** read-only MCP-инструмент Shopify app logs переносится в `mcp_shopify_tools.py` с сохранением фильтров, корреляции с локальным запуском, метаданных ответа и режима чтения через CLI. Слияние допускается только после успешного CI.

**Phase 1 остаётся активной.** MCP-сервер декомпозируется небольшими инкрементами с сохранением поведения. Продолжаются аудит retry/concurrency/cancellation, SQLite, упаковки, безопасности и интерфейсов; фазу нельзя считать завершённой до подтверждения всех критериев приёмки.

### 6 декабря 2026 — декомпозиция MCP-инструментов receiver evidence (PR ожидает проверки)

- **Реализовано в PR-ветке; CI ещё не подтверждён:** четыре read-only MCP-инструмента для JSONL, OpenTelemetry OTLP JSON, Loki и Datadog вынесены в `mcp_receiver_tools.py`.
- Сохранены публичные имена инструментов, аргументы и значения по умолчанию, ограничения запросов к evidence, метаданные пагинации, privacy-ограничения и опциональная корреляция с локальным запуском и сценарием. Общий `hookstorm_investigate_delivery` остаётся в `mcp_server.py` и продолжает использовать существующие зависимости источников доказательств.
- Совместимые импорты в `mcp_server.py` оставлены: это рефакторинг границы регистрации инструментов, а не изменение семантики evidence.
- Не отмечать этап завершённым до успешных MCP regression tests, полной CI-матрицы, package smoke tests и webhook integration workflow.


### 6 декабря 2026 — Phase 1 завершена; переход к Phase 2

**Phase 1 закрыта на commit [bedba3f4](https://github.com/blvxx/HookStorm/commit/bedba3f42954995408f2f11ac726f2f9e8a8bacd).**

- Завершён аудит retry policy, `Retry-After`, backoff/jitter, стабильных error categories, deadlines, response limits, fault injection, event identity и scenario fingerprints. Проверки находятся в `tests/test_retry.py`, `tests/test_runner.py` и `tests/test_config.py`.
- Подтверждены cancellation/concurrency границы: общий deadline и внешняя отмена отменяют и дожидаются завершения параллельных response workers.
- Завершён аудит SQLite history: legacy DB compatibility, `PRAGMA user_version`, отказ от будущей схемы без мутаций, atomic state transitions, immutable run records, безопасное обогащение verification, ограничение размеров, sanitization, owner-only permissions и диагностика corruption. Регрессии находятся в `tests/test_history.py`.
- Основные UI/MCP границы декомпозированы небольшими behavior-preserving изменениями. PR #148–#151 merged; receiver evidence tools вынесены в отдельный модуль.
- PR #151 merged: [bedba3f4](https://github.com/blvxx/HookStorm/commit/bedba3f42954995408f2f11ac726f2f9e8a8bacd).
- Main CI run [47695341411](https://github.com/blvxx/HookStorm/actions/runs/47695341411) завершился успешно: все 7 jobs — MCP, Linux/Python 3.11–3.14, Windows/Python 3.12 и macOS/Python 3.12. Проверены lint, тесты, wheel/sdist, metadata и clean-install smoke tests.
- Webhook integration run [47695341473](https://github.com/blvxx/HookStorm/actions/runs/47695341473) завершился успешно.
- Все критерии приёмки Phase 1 выполнены. Дальнейшие изменения относятся к Phase 2, а не к бесконечному hardening/refactoring.

**Phase 2 активна: Guided local workflow.** Базовый guided flow, семь starter templates, безопасный preview, beginner/advanced builder, YAML import/editor, завершённая delivery-attempt timeline, понятные состояния истории и рекомендации по следующим шагам реализованы и объединены в PR #156–#161. Live progress объединён в PR #162. Выбор имени YAML-копии добавлен в PR #163 после успешных семи CI jobs, webhook integration и сборки Windows installer. План: [docs/PHASE-2-PLAN.md](PHASE-2-PLAN.md).


### 7 декабря 2026 — live progress во время запуска

- PR #161 объединён после успешной полной CI-матрицы из семи jobs и webhook integration workflow. Commit: [74e78570](https://github.com/blvxx/HookStorm/commit/74e78570a9d7ab71853390663dd812fa588d0bcc).
- В ветке `phase-2/live-run-progress` добавлен per-attempt callback Python runner и read-only `GET /api/run-progress` для локальной консоли. Существующий синхронный `POST /api/runs` и блокировка параллельных запусков сохранены.
- Browser UI показывает последние попытки, HTTP status, latency, elapsed time, retry state и completed-delivery count во время выполнения. В progress snapshot нет payload, response body, headers, credentials или raw error text; история попыток в памяти ограничена.
- Добавлены runner и UI integration tests, включая наблюдение retry до завершения запуска. Не считать slice завершённым до прохождения CI и webhook workflow.


### 7 декабря 2026 — live progress объединён

- PR #162 объединён в [da557ceb](https://github.com/blvxx/HookStorm/commit/da557ceb2584634bb706187a7f082d44d9e3f918) после успешных семи CI jobs, webhook integration tests и Windows desktop build на PR head.
- Добавлены allowlisted per-attempt callback, read-only loopback progress endpoint и компактная live timeline в браузере. Синхронный run API и local-only security boundaries сохранены.
- Post-merge CI и webhook scenario workflows на main ещё выполняются; зафиксировать итоговый статус после завершения.


### 7 декабря 2026 — безопасное имя YAML-копии подтверждено

- PR #163 объединён в [825b234e](https://github.com/blvxx/HookStorm/commit/825b234e96f519c251e55d7394407ca188793f28) после успешной полной CI-матрицы, webhook scenario tests и сборки Windows installer.
- YAML-редактор позволяет задать безопасное имя отдельной копии; конфликт имени возвращает HTTP 409, существующий сценарий не перезаписывается.
- Следующий инкремент Phase 2 улучшает клавиатурный фокус, состояние переключателя языка и адаптивную компоновку, добавляя регрессионные проверки.

- [x] Добавлены консервативные подсказки при ошибке read-only проверки состояния приёмника: аутентификация, отсутствующий маршрут, rate limit, ошибка сервера, тайм-аут/соединение, неожиданный HTTP-статус и несовпадение JSON.


### 8 декабря 2026 года — локальный доменный прототип Team Workspace (PR #206)

- В `services/team-workspace/` добавлен отдельный прототип: жизненный цикл workspace, роли owner/admin/member/viewer, одноразовые приглашения с хранением SHA-256-хеша, каталог проектов, санитизированные сводки запусков, неизменяемые audit events и базовый подсчёт участников.
- Пакет изолирован от Community runner и локального UI. В нём нет identity provider, отправки приглашений, публичного endpoint, hosted storage, синхронизации, платёжной интеграции или production-границы авторизации.
- Ролевая модель, приватность и границы угроз описаны в [TEAM_WORKSPACE_ARCHITECTURE.md](TEAM_WORKSPACE_ARCHITECTURE.md). Реализация проходит проверку в [PR #206](https://github.com/blvxx/HookStorm/pull/206); отдельный workflow не заменяет основную CI-матрицу продукта.
- Это только условная техническая основа коммерческого направления. Этапы инженерной дорожной карты не переставляются, Phase 2 не объявляется завершённой, независимый спрос не доказан, ворота 1 и 3 не пройдены. Hosted Team остаётся заблокированным до проверки спроса и дизайна безопасности.


### 8 декабря 2026 года — локальная связка подписок с entitlements Team (PR #208)

- Добавлен прототип application facade, проверяющий предложенный каталог подписок перед передачей Team-операций в SQLite-хранилище: `team_workspaces` управляет доступом к workspace/участникам/приглашениям/проектам, а `shared_run_history` — чтением и записью общих сводок запусков.
- `SubscriptionFeatureChecker` связывает lifecycle evaluator из subscription-core со структурным протоколом feature checker в workspace-пакете. Пакеты не импортируют реализацию друг друга; провайдер, сервис аккаунтов, платёжный endpoint и hosted storage не добавлялись.
- Проверка закрывает доступ, если checker возвращает что-либо, кроме буквального boolean `True`. Добавлены управляемые часы и интеграционные тесты для Team, Pro, истёкшей и приостановленной подписки, а также grace period.
- PR [#208](https://github.com/blvxx/HookStorm/pull/208) проходит CI. Это не завершает Phase 2, не означает прохождение ворот 1/3 и не разрешает hosted service; MIT Community runner и локальные сценарии не затронуты.


### 8 декабря 2026 года — синхронизация статуса Phase 3 Incident Report

- Русская дорожная карта синхронизирована с английской: структура Incident Report и содержательные разделы facts / contradictions / confirmed receiver error / unknowns / evidence coverage / safe next steps реализованы.
- PR #199 merged: подтверждённые факты в browser и Markdown views содержат источники и явные evidence references.
- Это не закрывает оставшиеся ручные проверки браузера, доступности, скачивания и report-level acceptance. Их статус остаётся открытым в [PHASE-3-PLAN.md](PHASE-3-PLAN.md).


### 9 декабря 2026 года — Windows Qt provenance, аудит лицензий и синхронизация дорожной карты

- **Реализовано и проверено CI:** [PR #254](https://github.com/blvxx/HookStorm/pull/254) добавил provenance сопоставление файлов установленного Python-дистрибутива с файлами `PySide6/` и `shiboken6/` в Windows bundle. Merge commit: [47bd1d1](https://github.com/blvxx/HookStorm/commit/47bd1d1cafc0f0b58050b98e358c5949107a5ff1).
- Windows Desktop Build на итоговом main SHA `47bd1d1` прошёл в [run 48331922519](https://github.com/blvxx/HookStorm/actions/runs/48331922519). Все 438 файлов payload совпали с manifest по размеру и SHA-256; архив artifact ID `16299566966`, SHA-256: `e589c99027d7ec635120204b532dfb0e61c6dfbc451a2f03a9a13788e506ae5e`.
- Карта компонентов охватывает все 308 выбранных файлов: 302 PySide6 и 6 Shiboken6. Для 307 файлов найдены точные совпадения с установленными дистрибутивами по SHA-256 и размеру (301 уникальное совпадение, 6 неоднозначных; один сгенерированный `qt.conf` не сопоставлен). Статус лицензии каждого из 308 файлов остаётся **неразрешённым**; покрытие native dependencies и лицензий неполное.
- SBOM CycloneDX 1.6 содержит 464 компонента и 107 связей зависимостей, но его покрытие ограничено. Он не доказывает полноту динамических/plugin/OS dependencies и не является юридическим разрешением на распространение.
- [PR #255](https://github.com/blvxx/HookStorm/pull/255) синхронизировал аудит лицензирования, коммерческий план на русском и английском языках и checklist релиза `0.1.0a5` с результатами provenance-проверки. Merge commit: [e23c129](https://github.com/blvxx/HookStorm/commit/e23c12914b360bb706609e312681fd544ad2cce0); все 7 PR CI jobs прошли в [run 48333922600](https://github.com/blvxx/HookStorm/actions/runs/48333922600).
- [PR #256](https://github.com/blvxx/HookStorm/pull/256) дополнил английскую дорожную карту ссылкой на результаты component map и был объединён после прохождения всех 7 CI jobs. Merge commit: [daf07e68](https://github.com/blvxx/HookStorm/commit/daf07e689ed33e8baebdf460b812eccea75ab238).
- Это существенный технический шаг Phase 4, но **не завершение Desktop Beta**. Установка на чистой Windows VM, upgrade/uninstall, сохранность пользовательских данных, загрузки отчётов и lifecycle/ownership checks остаются открытыми.
- **Gate 0 остаётся ОТКРЫТЫМ** ([issue #201](https://github.com/blvxx/HookStorm/issues/201)): нужны upstream Qt SBOM и notices для фактически включённых модулей, разрешение лицензии по каждому распространяемому файлу, notices OpenSSL/CPython, обоснованный выбор Qt LGPL или Commercial и решение по условиям production-использования Inno Setup. Карта компонентов и SBOM сами по себе не подтверждают право на коммерческую дистрибуцию.
- Ручная приёмка браузерного workflow и доступности Phase 2 вынесена в [issue #257](https://github.com/blvxx/HookStorm/issues/257): keyboard-only, screen reader, narrow viewport/touch и реальные browser download/save outcomes пока не закрыты. CI и source assertions не засчитываются как ручная проверка.
- **Gate 1 не пройден** ([issue #202](https://github.com/blvxx/HookStorm/issues/202)): независимые установки, hands-on сессии, проверка на чужом изолированном receiver и повторное использование по-прежнему требуют реальных результатов; локальное демо и CI не меняют эти показатели.
- Post-merge main CI для `daf07e68` выполняется в [run 48365370227](https://github.com/blvxx/HookStorm/actions/runs/48365370227). Не считать обновлённый main полностью CI-проверенным до завершения всех семи jobs.


### 9 декабря 2026 года — smoke test установленного wheel/sdist для commit-then-drop (PR #258)

- **Проверено CI и объединено:** [PR #258](https://github.com/blvxx/HookStorm/pull/258) расширяет `scripts/smoke_wheel.py`: установленный wheel и установленный source distribution запускают документированный синтетический сценарий `commit-then-drop` через установленную консольную команду `hookstorm` из отдельного чистого venv, вне исходного checkout. Merge commit: [`c7c6213`](https://github.com/blvxx/HookStorm/commit/c7c6213b046c8306444fcf3e7d954822014f650c).
- Тест запускает встроенный stdlib receiver на временном loopback-порту и проверяет потерю первого ACK после фиксации синтетического эффекта, повтор с тем же event ID, успешный HTTP 200 на второй попытке, успешную проверку receiver-side state и ровно один бизнес-эффект. В `finally` останавливаются сервер и поток, закрывается in-memory database.
- PR CI [run 48358296762, attempt 3](https://github.com/blvxx/HookStorm/actions/runs/48358296762) прошёл все 7 jobs: MCP, Linux/Python 3.11–3.14, Windows/Python 3.12 и macOS/Python 3.12. Это кроссплатформенная проверка установленного дистрибутива, а не независимая пользовательская установка или валидация.
- Русская дорожная карта синхронизирована в PR #259, merge commit [`bd458797`](https://github.com/blvxx/HookStorm/commit/bd45879746a26ac4006dd93155dd7c32cba858dc); английская запись provenance-evidence обновлена в PR #256, commit [`daf07e68`](https://github.com/blvxx/HookStorm/commit/daf07e689ed33e8baebdf460b812eccea75ab238).
- Post-merge main CI для нового head `c7c6213` отслеживается в [run 48376232962](https://github.com/blvxx/HookStorm/actions/runs/48376232962). Не отмечать точный SHA main как полностью проверенный до успешного завершения всех 7 jobs, включая macOS.
- Gate 1 остаётся **НЕ ПРОЙДЕН**. Автоматический синтетический тест не меняет счётчики независимых установок, hands-on сессий, проверки на пользовательском receiver или повторного использования; см. [issue #202](https://github.com/blvxx/HookStorm/issues/202).


### 9 декабря 2026 года — smoke test жизненного цикла Windows installer объединён; передача на ручную приёмку

- **Объединено:** PR [#263](https://github.com/blvxx/HookStorm/pull/263), merge commit [`7df7a5f7`](https://github.com/blvxx/HookStorm/commit/7df7a5f72ba609832dd543a676bb9574356bfe9d), добавляет автоматическую проверку жизненного цикла Inno Setup installer в `.github/workflows/windows-desktop.yml`.
- На PR head [`e6d0a75`](https://github.com/blvxx/HookStorm/commit/e6d0a752cc4672f992e68d56451ac6b8990d0344) CI [run 48387105045](https://github.com/blvxx/HookStorm/actions/runs/48387105045) прошёл все 7 jobs, а Windows Desktop Build [run 48387104709](https://github.com/blvxx/HookStorm/actions/runs/48387104709) завершился успешно. В Windows log подтверждены первая установка, запуск приложения и UI/download smoke, установка поверх существующей версии, повторный запуск, удаление и сохранность изолированного маркера пользовательских данных.
- Точный Windows review artifact с main [ID 16334057313](https://github.com/blvxx/HookStorm/actions/runs/48400926458/artifacts/16334057313), размер 331 607 589 байт; SHA-256 ZIP: `b322797d3fe787410a60eca7c4aecda73b3226e1c10072a4889d10732b39c88b`. Manifest указывает версию `0.1.0a5`, workflow run `48400926458`, source ref `refs/heads/main` и точный source commit `7df7a5f72ba609832dd543a676bb9574356bfe9d`. Все 438 файлов payload совпали с manifest по размеру и SHA-256; отсутствующих или несовпадающих файлов нет.
- Установщик `installer/HookStorm-Setup-0.1.0a5.exe`: 135 270 098 байт, SHA-256 `78088e36260c9a884b894ded3ae85f16c117950bc9d49934f6a0b6878c28d897`. Это review build с текущего main, а не публичный релиз и не tagged release artifact.
- Матрица CI точного `main` [run 48400926338](https://github.com/blvxx/HookStorm/actions/runs/48400926338) прошла все 7 jobs. Windows Desktop Build [run 48400926458](https://github.com/blvxx/HookStorm/actions/runs/48400926458) также успешно прошёл упаковку и полный lifecycle installer.
- В архив входят manifest на 438 файлов, частичный/incomplete CycloneDX 1.6 SBOM (464 компонента, 107 связей) и Qt/PySide/Shiboken map на 308 записей. SBOM и component map не закрывают все third-party зависимости и файловые лицензионные статусы.
- **Следующий шаг владельца — ручная приёмка Windows Beta:** использовать отдельную Windows VM или тестовую учётную запись; проверить установку/запуск, guided local workflow, фактическое наличие файлов отчётов на диске, базовую клавиатурную/доступностную работу, повторную установку/upgrade, удаление и ожидаемое сохранение пользовательских данных. Зафиксировать Windows build, тип учётной записи, скриншоты/логи и точные шаги в [`MANUAL_WINDOWS_ACCEPTANCE.md`](MANUAL_WINDOWS_ACCEPTANCE.md). Не смешивать эту проверку с автоматическим CI.
- Для точного merged `main` SHA `7df7a5f` выполняется новая Windows Desktop Build [run 48400926458](https://github.com/blvxx/HookStorm/actions/runs/48400926458); на момент обновления дорожной карты она ещё не завершена. Для релиза потребуется свежий артефакт с точного замороженного release SHA.
- Gate 0 остаётся OPEN (лицензии/notices Qt/WebEngine/Chromium, native dependency inventory, notices OpenSSL/CPython, маршрут Qt LGPL или Commercial и production-use terms Inno Setup). Gate 1 остаётся NOT PASSED. Публичный релиз, публикация в PyPI, hosted SaaS, checkout, обработка платежей и платное распространение не разрешены.
