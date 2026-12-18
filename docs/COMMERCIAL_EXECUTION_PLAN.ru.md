# План коммерциализации HookStorm

**Статус:** операционный план с приоритетом проверки спроса; платные редакции не выпущены.  
**Последняя сверка:** 18 декабря 2026 года  
**Главный инженерный план:** [ROADMAP.ru.md](ROADMAP.ru.md)

> Это единый рабочий регламент для владельца проекта и всех AI-агентов. Он превращает open-core стратегию в последовательность задач и контрольных точек. Документ не утверждает, что у проекта уже есть клиенты, выручка, платные тарифы или коммерческая инфраструктура.

## 1. Источники истины и назначение документов

Используйте документы совместно и не создавайте конкурирующую дорожную карту:

| Документ | За что отвечает |
|---|---|
| [ROADMAP.ru.md](ROADMAP.ru.md) | Инженерные фазы, порядок работ, архитектура, критерии приёмки и статус реализации |
| [COMMERCIAL_STRATEGY.md](COMMERCIAL_STRATEGY.md) | Open-core модель, целевые сегменты, гипотезы редакций и коммерческие границы |
| **Этот документ** | Порядок коммерческих работ, критерии go/no-go, текущее состояние и правила для AI-агентов |
| [LICENSING.md](LICENSING.md) | Текущие права MIT, правила вкладов и ограничения будущей проприетарной разработки |
| [LICENSING_AUDIT.md](LICENSING_AUDIT.md) | Предварительный аудит прав, зависимостей и нерешённых вопросов дистрибуции |
| [user-validation.md](user-validation.md) | Эксперимент с независимыми пользователями, вопросы интервью и фиксация доказательств |
| [PAID_PRODUCT_SPEC.md](PAID_PRODUCT_SPEC.md) | Гипотезы Pro / Team / Enterprise и порядок запуска |
| [SUBSCRIPTIONS_ARCHITECTURE.md](SUBSCRIPTIONS_ARCHITECTURE.md) | Архитектура подписок и границы локального прототипа |
| [launch-plan.md](launch-plan.md) | Подготовка публичных публикаций и запуска |

При расхождениях ROADMAP.md определяет порядок инженерных фаз, LICENSING.md — заявленные границы лицензирования, а этот документ — порядок прохождения коммерческих ворот. Не переопределяйте другой документ молча: предложите согласованное изменение.

## 2. Подтверждённое исходное состояние

Ниже — подтверждённое состояние репозитория на 18 декабря 2026 года:

| Область | Подтверждённое положение |
|---|---|
| Продукт | Локальная проверка надёжности webhook и расследование инцидентов на основе доказательств |
| Стадия | Alpha |
| Версия исходников | **0.1.0a5** в pyproject.toml и README |
| GitHub-релиз | README указывает **v0.1.0a4** как последний опубликованный pre-release |
| PyPI | В README указано, что установка через PyPI пока не включена |
| Лицензия Community | MIT; опубликованный код и уведомления сохраняют текущие условия |
| Существующая ценность | CLI, локальный браузерный UI, сценарии, отчёты/история, интеграции, pytest/CI и необязательные MCP-инструменты уже находятся в публичном репозитории |
| Desktop | Прототип/сборка для проверки, а не стабильный публичный desktop-релиз; последний проверенный final-main artifact — от 9 декабря на 47bd1d1, не на текущем 3274d08b |\n| Текущий main CI | 3274d08b: [7/7 matrix + MCP jobs прошли](https://github.com/blvxx/HookStorm/actions/runs/50268403162); сборка wheel/sdist и installed smoke прошли; [4 Chromium UI tests прошли](https://github.com/blvxx/HookStorm/actions/runs/50268403409) |
| Независимый спрос | В плане валидации пока не подтверждён |
| Pro / Enterprise | Только гипотезы; не выпущены |
| Цена / выручка | Утверждённая цена и подтверждённая выручка не зафиксированы |

Не превращайте запланированные возможности в маркетинговые заявления о существующих функциях. Перед публикацией статуса повторно проверяйте указанные документы.

## 3. Позиционирование и первый покупатель

### Обещание продукта

> Проверь, что webhook-обработчик остаётся корректным при ненадёжной доставке — до того, как доверишь ему production.

Первый демонстрационный сценарий: обработчик уже зафиксировал бизнес-изменение, но HTTP-подтверждение потерялось. Повторная доставка не должна повторно применить то же бизнес-действие. Это конкретная и понятная проблема, которую можно безопасно показать на синтетических данных.

HookStorm — **инструмент тестирования и расследования**, а не webhook relay, inbox, message broker, production gateway, сервис доставки провайдера или универсальный мониторинг. Нельзя обещать универсальную гарантию exactly-once.

### Первая аудитория

Приоритет сегментов:

1. Python backend-разработчики, отвечающие за входящие webhook-обработчики платежей, заказов, подписок и событий аккаунта.
2. Разработчики SaaS-интеграций, поддерживающие callback-и провайдеров и idempotency.
3. QA/reliability-инженеры, которым нужны повторяемые сценарии сбоев webhook в CI.
4. Platform/support-инженеры, расследующие сбои доставки по receiver-side evidence.

Не расширяйте аудиторию на всех разработчиков и все языки программирования, пока не проверены Python-first onboarding и повторное использование.

## 4. Граница open-core продукта

### Community — существующий продукт

- Сохранить публичный Community-код под опубликованной лицензией MIT.
- Сохранить полезность текущих CLI, локального execution core, UI, отчётов/истории, форматов подписей, pytest/CI-интеграций и расследований.
- Не переносить уже опубликованные MIT-возможности задним числом за paywall.
- Не добавлять в локальное ядро обязательные аккаунты, telemetry, cloud-зависимости или неявные сетевые обращения.
- Сохранять лицензионные уведомления и attribution сторонних компонентов.

MIT разрешает коммерческое использование уже опубликованного кода, включая коммерческие форки. Нельзя заявлять, что текущая лицензия запрещает другим продавать свои форки. Официальный продукт должен выигрывать за счёт надёжной поддержки, бренда, релизов, сервиса и отдельной будущей ценности, а не сокрытия кода.

### Возможная платная ценность — только гипотезы

| Предложение | Потенциальная ценность для покупателя | Условие запуска |
|---|---|---|
| Поддержка / onboarding | Помощь с адаптацией сценариев под receiver, CI и release-процесс команды | Ворота 1 подтвердили повторяющуюся проблему; объём поддержки и доступная нагрузка определены |
| Pro | Командные пространства, общая история проектов, совместная работа, отчёты, уведомления или управляемое расписание | Ворота 2 подтвердили повторяющуюся командную ценность; ворота 3 одобрили архитектуру данных и безопасности |
| Enterprise | Контролируемое self-hosted-развёртывание, управление организациями, аудит, SSO и поддержка по договору | Проверка прав, security review, реальный спрос покупателя, проверенная упаковка и договорная готовность |

Это не существующие продукты. Нельзя рекламировать SSO, SLA, hosted history, self-hosted package или платную поддержку как доступные, пока они не созданы, не проверены и не утверждены к выпуску.

**Рекомендуемая последовательность для проверки, а не окончательное бизнес-решение:** начать с ограниченного платного onboarding/support-пилота, если пользователи подтвердят конкретную потребность. Это позволит проверить готовность платить без предварительной разработки hosted control plane. К Pro/Enterprise переходить только если повторяющийся спрос покажет, почему услуги поддержки недостаточно.

## 5. Коммерческие контрольные ворота

Ворота 0 (права/дистрибуция) и ворота 1 (независимая валидация) можно проходить параллельно. Ворота 2 требуют прохождения ворот 1; проприетарная разработка или дистрибуция требуют прохождения ворот 0 и соответствующих последующих этапов. Каждые ворота остаются заблокированными, пока не выполнены именно их зависимости.

### Ворота 0 — права, зависимости и дистрибуция

**Текущий статус: ОТКРЫТЫ.** См. [LICENSING_AUDIT.md](LICENSING_AUDIT.md).

До написания проприетарного кода, выпуска платного desktop-бинарника или обещаний dual licensing:

- [ ] Подтвердить цепочку прав на существенный код, тесты, документацию, диаграммы, иллюстрации и generated assets; при необходимости проверить обязательства по трудоустройству, клиентским/подрядным работам и AI-assisted source.
- [ ] Сверить уведомление об авторских правах и metadata HookStorm Contributors с фактическими доказательствами правообладателя. Не переписывать уведомления без оснований.
- [ ] Проверить реальные PySide6/Qt-модули и плагины в Windows bundle; выбрать соответствующий требованиям LGPL-путь или подходящую коммерческую лицензию Qt.
- [ ] Повторно проверить коммерческие условия Inno Setup и использование компилятора в CI перед платной дистрибуцией установщика.
- [ ] Закрыть транзитивный dependency inventory: создать воспроизводимый resolved dependency export для core, dev, MCP и desktop.
- [ ] Сгенерировать SBOM релиза (SPDX или CycloneDX) и THIRD_PARTY_NOTICES.md/набор лицензионных текстов для фактического способа распространения.
- [ ] Проверить native-библиотеки и файлы, включаемые PyInstaller, а не только pyproject.toml.
- [ ] Проверить возможность использования имени HookStorm, логотипа, домена и брендовых материалов до вложений в проприетарное предложение.
- [ ] Получить квалифицированную юридическую оценку, если вопросы прав или лицензирования остаются неясными.

**Условие прохождения ворот 0:** P0-вопросы происхождения кода и дистрибуции закрыты с зафиксированными доказательствами; для соответствующего release artifact проверены зависимости, SBOM и notices. Один лишь GitHub commit history не доказывает юридическое владение.

Не меняйте LICENSE, лицензионные metadata в pyproject.toml, copyright notices или правила приёма вкладов в качестве обходного пути. Не создавайте private repo и не копируйте в него исходники до согласования прав и лицензий зависимостей.

### Ворота 1 — независимая валидация пользователей

**Текущий статус: НЕ ПРОЙДЕНЫ.** Независимый спрос пока не подтверждён в [user-validation.md](user-validation.md).

Проведите двухнедельный эксперимент, уже описанный в этом файле:

| Показатель | Цель | Что засчитывается |
|---|---:|---|
| Персональные приглашения | 15 | Релевантные Python/backend-разработчики, которые действительно владеют webhook receiver |
| Содержательные беседы | 5 | Понята конкретная текущая проблема и существующий workaround |
| Независимые hands-on запуски | 3 | Люди вне проекта устанавливают HookStorm и проходят локальный demo |
| Проверка на приложении | 1+ | Тестер адаптирует сценарий к изолированному receiver, которым владеет или управляет |
| Сильный сигнал продолжения | 1+ | Повторный запуск, добавление в CI или конкретный blocker, который просят устранить |

Правила:

- Сначала показывать сценарий «бизнес-операция зафиксирована, HTTP-подтверждение потеряно».
- Использовать только локальный или изолированный staging endpoint, синтетические данные и явное разрешение.
- Записывать результаты в user-validation.md, отделяя наблюдения от мнений.
- Спрашивать о текущем процессе, сложностях, результате проверки на приложении, намерении повторять и блокерах.
- Не считать звёзды, показы, скачивания, комплименты или гипотетическое «я бы пользовался» доказательством спроса.
- Не публиковать имена клиентов, логотипы, цитаты или результаты без разрешения.
- Не рассылать массовые сообщения, не собирать контакты скрейпингом, не создавать искусственную вовлечённость и не заявлять непроверенные результаты.

**Условие прохождения ворот 1:** hands-on и application-level доказательства записаны, есть хотя бы один убедительный сигнал продолжения. Если эксперимент не проходит, сузить продукт или приостановить коммерческое расширение, а не автоматически добавлять новые функции.

### Ворота 2 — проверка готовности платить

**Текущий статус: ЗАБЛОКИРОВАНЫ воротами 1.**

Только после прохождения ворот 1:

- [ ] Провести интервью с командами, которые действительно проверили HookStorm на своём приложении.
- [ ] Отдельно определить budget owner, конечного пользователя и технического оценщика.
- [ ] Определить повторяющуюся задачу, текущие затраты/workaround, частоту и последствия сбоя.
- [ ] Проверить, что именно нужно покупателю: поддержка, self-hosting, team collaboration, shared history или managed service.
- [ ] Сравнить затраты на предоставление услуги, поддержку, безопасность, hosting, retention, backups и привлечение клиентов.
- [ ] Записать конкретные сигналы готовности платить, закупочные ограничения и причины отказа.
- [ ] Сравнить модели support-led, Pro subscription и Enterprise agreement.

**Не устанавливать и не публиковать цену до этой работы.** Гипотетическая реакция на цену не является продажей. Не создавать pricing page и не заявлять о доступном тарифе без утверждённого предложения.

### Ворота 3 — проектирование продукта, безопасности и эксплуатации

**Текущий статус: ЗАБЛОКИРОВАНЫ для hosted/production-функций воротами 0–2.**

**Ограниченное исключение по прямому запросу владельца продукта:** разрешены локальные, независимые от провайдера прототипы доменных моделей в services/subscription-core/ и services/team-workspace/. Пакет рабочих пространств может моделировать непрозрачные локальные ID, роли, одноразовые приглашения с хешированием токенов, проекты, санитизированные сводки запусков и неизменяемые audit events в локальной SQLite. Оба пакета — публичный MIT-код; в них нет платёжного провайдера, checkout, публичного endpoint, сервиса идентификации, hosted storage, telemetry или production-проверки доступа. Это исключение не означает прохождение ворот 0–3 и не разрешает выдавать доступ реальным клиентам.

До реализации hosted или proprietary-функций:

- [ ] Написать узкий PRD по подтверждённым требованиям покупателя.
- [ ] Подготовить threat model и data-flow diagram.
- [ ] Определить tenant isolation, authentication, authorization, роли, управление секретами и audit events.
- [ ] Определить минимизацию данных, retention, export, deletion, backup, restore и incident response.
- [ ] Оставить существующий Python execution core единственным источником логики валидации сценариев, доставки, retries, signing, assertions и safety policy.
- [ ] Использовать adapters/service boundaries; не копировать и не переписывать runner в платном сервисе, desktop UI или MCP adapter.
- [ ] Определить billing, entitlements, licensing, upgrades, поддержку и клиентские условия.
- [ ] Сделать telemetry явной, opt-in и отдельно проверенной; не внедрять скрытую telemetry в Community.
- [ ] По умолчанию не передавать в hosted-системы payloads, response bodies, authorization headers и secrets.

Сам по себе этот план не разрешает cloud sync, централизованную историю запусков, удалённое расписание тестов или приём клиентских данных. Подключение sandbox/live платёжного провайдера, checkout, публичные billing endpoints и production-проверка подписок остаются заблокированными до одобрения требований к продавцу, безопасности и правовым условиям.

### Ворота 4 — ограниченный платный пилот

**Текущий статус: ЗАБЛОКИРОВАНЫ воротами 0–3.**

Только после появления реального покупателя, ограниченного объёма работ и операционной готовности:

- [ ] Письменно согласовать scope, поддерживаемый workflow, стоимость, срок и критерии успеха.
- [ ] Определить ответственность за поддержку, сроки ответа, эскалации и исключения.
- [ ] До получения клиентских данных согласовать их обработку, хранение, удаление и распределение security-обязанностей.
- [ ] Измерять активацию, время до первого полезного запуска, повторное использование, CI adoption, трудозатраты поддержки и намерение продлить пилот.
- [ ] Обозначать результат как пилот, а не general availability.
- [ ] Принять и записать go/no-go решение до расширения предложения.

## 6. Инженерная последовательность и зависимости

Коммерческие задачи не меняют порядок инженерной дорожной карты. Текущий статус и критерии приёмки брать из ROADMAP.md.

1. Завершать активные инженерные фазы и их контрольные точки, включая ручную браузерную/accessibility-приёмку, если она ещё открыта.
2. Завершить требования к evidence-bounded investigation, не размывая границы доказательств provider/receiver.
3. Стабилизировать desktop lifecycle и дистрибуцию только после проверки реальной упаковки и лицензий.
4. Закрыть release quality: синхронизацию version/changelog/tag/assets, PyPI Trusted Publishing только после проверки ownership/OIDC/environment, pinning GitHub Action и тесты совместимости pytest/MCP.
5. Провести независимую валидацию по воротам 1.
6. Проверять готовность платить по воротам 2 только при успехе ворот 1.
7. Проектировать и реализовывать scope ворот 3/4 только после соответствующего решения.

Успешный CI, GitHub pre-release, работающий demo или звёзды репозитория не означают независимое внедрение и коммерческую готовность.

## 7. Метрики и доказательства

Отслеживать реальные признаки использования:

- время от чистой установки до первого успешного demo;
- независимые установки и завершённые локальные демонстрации;
- независимые application-level сценарии;
- повторные запуски и CI adoption;
- обнаруженные пробелы или подтверждённые существующие механизмы защиты;
- повторяющиеся пользовательские блокеры и их устранение;
- activation, retention, часы поддержки и намерение продлить пилот, если он появится.

Хранить минимум данных и соблюдать приватность. Использовать анонимные ID тестеров, если они явно не согласились на раскрытие личности. Не помещать в репозиторий production payloads, credentials или клиентские логи.

## 8. Общие правила выполнения для AI-агентов

Каждый AI-агент, работающий над HookStorm, обязан:

1. Перед коммерческими изменениями прочитать AGENTS.md, ROADMAP.md, этот документ, COMMERCIAL_STRATEGY.md, LICENSING.md, LICENSING_AUDIT.md, PAID_PRODUCT_SPEC.md, SUBSCRIPTIONS_ARCHITECTURE.md и дизайн-спецификации WORKSPACE_ANALYTICS_UX_SPEC.md / ACCOUNT_IDENTITY_ARCHITECTURE.md, если задача затрагивает аналитику или аккаунты.
2. Проверить текущую default branch, последние commits, открытые PR и релевантный CI; не считать summary из старого чата актуальным состоянием GitHub.
3. Работать в отдельной целевой ветке и использовать reviewable PR для нетривиальных изменений.
4. Обновлять этот план и связанные документы только на основании commit, результата теста, CI, релиза или записанного пользовательского доказательства.
5. Использовать точные статусы: planned, implemented, locally tested, CI verified, released, gate passed, blocked.
6. Не придумывать тестеров, интервью, клиентские логотипы, adoption, benchmarks, выручку, цены или юридическое разрешение.
7. Не менять существующую MIT-лицензию, ownership metadata, copyright notices или contribution terms без отдельной проверенной задачи и процедур из LICENSING.md.
8. Не запускать платную инфраструктуру, hosted storage, telemetry, billing, копирование кода в proprietary repo или dual-licensing до прохождения соответствующих ворот. UX- и account/identity-документы являются только проектными предложениями и сами по себе не разрешают реализацию.
9. Не публиковать в PyPI, не создавать внешние аккаунты, не покупать лицензии, не связываться с потенциальными клиентами, не отправлять маркетинговые сообщения и не раскрывать информацию о проекте/пользователях без отдельного разрешения на конкретное внешнее действие.
10. Сохранять обратную совместимость, единый execution core, local-first safety, приватность и границы доказательств.

### Ближайшее действие

Следующая коммерческая задача — **независимая валидация Gate 1** на синтетических данных. Gate 0 остаётся открытым, Gate 1 не пройдены, Gates 2–4 заблокированы. PR и CI подтверждают инженерную работу, но не заменяют независимое использование, внедрение или willingness-to-pay.

Актуальные изменения в `main` на 9 декабря 2026 года:
- [PR #231](https://github.com/blvxx/HookStorm/pull/231), merge commit `f42e5b9`: конфликтующие повторы provider events получают AMBIGUOUS, не применяют второе состояние подписки и записываются только как metadata в отдельную таблицу; миграция SQLite сохраняет существующие данные. Subscription Core и Team Workspace workflows прошли; полная CI-матрица на main позднее прошла в run [48194135384](https://github.com/blvxx/HookStorm/actions/runs/48194135384).
- [PR #237](https://github.com/blvxx/HookStorm/pull/237), merge commit `68121da`: UI различает отсутствующую запись (404) и сбой чтения локальной истории (500) для run, investigation и report, не раскрывая браузеру внутренние пути и ошибки SQLite. Проверки PR-head прошли; main CI прошёл в run [48194248359](https://github.com/blvxx/HookStorm/actions/runs/48194248359), webhook integration — в run [48194248334](https://github.com/blvxx/HookStorm/actions/runs/48194248334).
- [PR #239](https://github.com/blvxx/HookStorm/pull/239), merge commit `2d7ee15`: Windows desktop использует Qt Schannel, удаляет необязательный Qt OpenSSL backend и его DLL, сохраняя отдельный OpenSSL runtime CPython. CI и Windows Desktop Build на PR-head прошли; main CI прошёл в [run 48194259360](https://github.com/blvxx/HookStorm/actions/runs/48194259360), webhook integration — в [run 48194259310](https://github.com/blvxx/HookStorm/actions/runs/48194259310).
- [PR #242](https://github.com/blvxx/HookStorm/pull/242), merge commit `5f0121c`: в Windows build manifest добавлена SHA-256-инвентаризация кандидатов источников native DLL. CI-матрица PR и Windows Desktop Build прошли. Проверенный artifact показывает Qt Schannel, отсутствие `qopensslbackend.dll` и OpenSSL 3.5.9 пары; оставшиеся CPython OpenSSL 3.0.16 DLL совпадают по SHA-256 с `Python/3.12.10/x64/DLLs`. Подробный аудит Windows-артефакта и ограничения доказательств оформлены в [PR #243](https://github.com/blvxx/HookStorm/pull/243), который теперь объединён в `main` коммитом `759a0b3`. Полная main CI-матрица на точном коммите `5f0121c` успешно завершилась в [run 48204086198](https://github.com/blvxx/HookStorm/actions/runs/48204086198).

Полная main CI-матрица после PR #231 прошла на [run 48194135384](https://github.com/blvxx/HookStorm/actions/runs/48194135384); отдельные проверки Subscription Core и Team Workspace также прошли ([48194135458](https://github.com/blvxx/HookStorm/actions/runs/48194135458), [48194135333](https://github.com/blvxx/HookStorm/actions/runs/48194135333)). После PR #237 полная матрица прошла на [run 48194248359](https://github.com/blvxx/HookStorm/actions/runs/48194248359), webhook integration — [run 48194248334](https://github.com/blvxx/HookStorm/actions/runs/48194248334). После PR #239 полная матрица прошла на [run 48194259360](https://github.com/blvxx/HookStorm/actions/runs/48194259360), webhook integration — [run 48194259310](https://github.com/blvxx/HookStorm/actions/runs/48194259310).

Subscription Core и Team Workspace остаются локальными MIT-прототипами без платёжного провайдера, checkout, hosted identity/storage и production enforcement. Pro / Team / Enterprise не выпущены; цены и willingness-to-pay не подтверждены. Последний опубликованный GitHub pre-release — `v0.1.0a4`; версия `0.1.0a5` не помечена тегом и не опубликована.

Gate 0 по-прежнему требует полного SBOM и third-party notices, карты Qt/QtWebEngine зависимостей и лицензий, проверки лицензии и notices для CPython OpenSSL 3.0.16, проверки Inno Setup и clean-machine acceptance. Schannel и новая hash-инвентаризация подтверждают состав конкретного кандидата сборки, но не являются юридическим разрешением на дистрибуцию.

Не создавать hosted Pro/SaaS и не запускать live billing до прохождения соответствующих ворот. Следующий реальный шаг — провести Gate 1 эксперимент по [user-validation.md](user-validation.md) и фиксировать только независимые hands-on запуски и application-level результаты.

Активные GitHub-задачи: [#201 — аудит Windows Qt bundle и дистрибуции](https://github.com/blvxx/HookStorm/issues/201) и [#202 — независимая валидация пользователей](https://github.com/blvxx/HookStorm/issues/202).

## 9. Снимок статуса и журнал изменений

### 8 декабря 2026 года — зафиксирован план коммерческого выполнения

- Добавлен единый рабочий план и ссылки на него в инструкции для агентов, продуктовой дорожной карте и коммерческой стратегии.
- Повторно подтверждены граница MIT Community и исходное состояние alpha / pre-PyPI.
- Ворота 0 остаются открытыми: аудит лицензирования всё ещё содержит нерешённые вопросы происхождения, Qt/Inno Setup, транзитивных зависимостей, SBOM и notices.
- Ворота 1 не пройдены: независимый спрос не подтверждён в записи эксперимента.
- Ворота 2–4 заблокированы. Платный тариф, цена, hosted service, adoption клиентов и выручка не заявляются.
- Локальный домен подписок и Team Workspace, а также entitlement-инкременты #207–#210 объединены и проверены CI. PR #209 добавил личное workspace Pro, PR #210 — read-only аналитику по проектам. Это технические MIT-прототипы, а не live billing, hosted storage, production-авторизация или выпуск платного продукта.
- Дизайн-спецификации аналитического интерфейса и аккаунтной безопасности добавлены в [WORKSPACE_ANALYTICS_UX_SPEC.md](WORKSPACE_ANALYTICS_UX_SPEC.md) и [ACCOUNT_IDENTITY_ARCHITECTURE.md](ACCOUNT_IDENTITY_ARCHITECTURE.md). Они не меняют статус ворот и не разрешают реализацию hosted-сервиса.
- Это техническая и проектная основа, а не основание объявлять коммерческие ворота пройденными.

### 8 декабря 2026 года — подписки и узкая Windows-сборка объединены

- PR #215 слит в `559cd66`: платные entitlements блокируются до будущей границы `current_period_starts_at`.
- PR #222 слит в `8ac7b7d`: доступ также блокируется, если отсутствует начало или окончание billing period. Полная CI-матрица, Subscription Core и Team Workspace проверки прошли.
- PR #219 слит в `9cdb327`: Windows desktop больше не собирает все модули PySide6/Shiboken. Узкие QtQml/QtGui hooks, GPL-only filename audit, smoke-тест упакованного EXE и компиляция installer прошли в Windows workflow [48131800361](https://github.com/blvxx/HookStorm/actions/runs/48131800361). Артефакт — CI-сборка для проверки, не публичный desktop-релиз. Gate 0 остаётся открытым из-за SBOM, происхождения native-зависимостей/notices, решения по LGPL или Qt Commercial Edition, проверки Inno Setup и clean-profile acceptance.
- PR #217 слит в `38e92d7`: исправлена ссылка на комплект проверки Gate 1. PR #214 также слит, но тег и GitHub-релиз 0.1.0a5 ещё не опубликованы.
- PR #233 добавляет корректное различение 404 (запись отсутствует) и 500 (ошибка чтения SQLite) для run, investigation и report routes. Webhook integration и Windows Desktop Build прошли; общая матрица ожидает macOS.
- PR #234 добавляет hash-based native OpenSSL source-candidate inventory в следующий Windows build manifest; Windows Desktop Build ещё выполняется.
- Коммерческие ворота не изменились: Gate 0 открыт, Gate 1 не пройдены, Gates 2–4 заблокированы.

### 8 декабря 2026 года — конфликтующие дубликаты provider events проходят проверку (PR #223)

- Повтор `provider + event_id` считается обычным дубликатом только при совпадении event type и payload fingerprint. Конфликт возвращает AMBIGUOUS, не применяет вторую подписку и сохраняет только allowlisted metadata в отдельной таблице.
- Subscription Core и Team Workspace workflows прошли; полная CI-матрица ещё выполняется. Это локальный прототип, не production billing endpoint и не интеграция live-платежей.

### 8 декабря 2026 года — Windows build manifest на проверке (PR #227)

- PR #227 добавляет JSON manifest с хешами файлов и метаданными PE-образов к Windows desktop artifact. Windows Desktop Build workflow на последнем commit прошла; общая CI-проверка ожидает запуска.
- Это инвентаризация сборки и прослеживаемости, а не SBOM, полная карта транзитивных зависимостей или юридическое подтверждение лицензий. Gate 0 остаётся открытым.

### 9 декабря 2026 года — аудит Windows-лицензирования объединён (PR #243)

- PR [#243](https://github.com/blvxx/HookStorm/pull/243) объединён в `main` коммитом `759a0b339153af1087dd5f4bb95640aa8a7c0b0c` после прохождения всех 7 проверок PR CI.
- В `docs/LICENSING_AUDIT.md` зафиксированы факты по проверенному Windows artifact PR #242: Schannel присутствует, необязательный Qt OpenSSL backend и отдельная пара OpenSSL 3.5.9 отсутствуют; CPython OpenSSL 3.0.16 совпадает с runner Python DLL directory по SHA-256.
- Документ отдельно фиксирует пределы доказательств: build-environment distribution inventory не является полным SBOM; обнаружение исходного файла по hash не закрывает upstream license/notice obligations; в артефакте остаётся пробел по сторонним лицензиям/notices.
- Полная CI-матрица на merge commit PR #243 успешно завершилась: все 7 jobs прошли в [run 48215168675](https://github.com/blvxx/HookStorm/actions/runs/48215168675), включая Windows и macOS.
- Gate 0 остаётся открытым. Gate 1 не пройдены, Gates 2–4 заблокированы; последний опубликованный GitHub pre-release — `v0.1.0a4`, `v0.1.0a5` не опубликован.

## 10. Ссылки

- [Спецификация платного продукта](PAID_PRODUCT_SPEC.md)
- [Архитектура подписок](SUBSCRIPTIONS_ARCHITECTURE.md)
- [Архитектура рабочих пространств Team](TEAM_WORKSPACE_ARCHITECTURE.md)
- [UX-спецификация аналитики](WORKSPACE_ANALYTICS_UX_SPEC.md)
- [Архитектура аккаунтов и безопасности арендаторов](ACCOUNT_IDENTITY_ARCHITECTURE.md)
- [Дорожная карта продукта](ROADMAP.ru.md)
- [Коммерческая стратегия](COMMERCIAL_STRATEGY.md)
- [Лицензирование и права участников](LICENSING.md)
- [Предварительный аудит лицензий](LICENSING_AUDIT.md)
- [План проверки спроса](user-validation.md)
- [План запуска и продвижения](launch-plan.md)
- [Инструкции для AI-агентов](../AGENTS.md)

### 9 декабря 2026 года — актуализированы PR, CI и релизные ворота

- PR #229 объединён в `dc227728`: ошибки локальной истории и записи результатов не раскрывают браузеру пути к SQLite или внутренние детали; ошибки сохраняются в локальном терминальном логе. На последнем PR-head прошли полная CI-матрица, webhook integration и Windows Desktop Build.
- PR #230 объединён в `1c62b574`: checklist v0.1.0a5 отражает актуальную main CI-проверку, E2E-пример commit-then-drop и Windows manifest. Тег `v0.1.0a5` не создан; последний опубликованный GitHub pre-release — `v0.1.0a4`.
- PR #228 объединён в `ddc4d7f9` после успеха всех семи матричных проверок, включая macOS/Python 3.12. В нём зафиксирован проверенный artifact PR #227, включая OpenSSL 3.0.16/3.5.9, Qt/QtWebEngine и отсутствие явного комплекта части third-party notices. Это аудит одного артефакта, а не полный SBOM или legal clearance; Gate 0 остаётся открытым.
- Старый PR #223 закрыт как устаревшая ветка. Его пять изменённых файлов перенесены на актуальную main в [PR #231](https://github.com/blvxx/HookStorm/pull/231), без переноса 117 посторонних/устаревших коммитов. Subscription Core Prototype и Team Workspace Prototype прошли; все доступные Linux/Windows/MCP jobs общей матрицы зелёные, macOS/Python 3.12 ещё ожидает запуска.
- Коммерческие ворота не изменились: Gate 0 открыт, Gate 1 не пройдены, Gates 2–4 заблокированы. Локальные подписки и workspace остаются MIT-прототипами; live billing, hosted service и платные редакции не включены.

### 9 декабря 2026 года — объединены исправления подписок, истории и Windows TLS

- PR #231 объединён в `f42e5b9`. Конфликтные provider events переводятся в AMBIGUOUS; второй snapshot не применяется; конфликтная metadata сохраняется без исходного webhook body. Миграция существующей SQLite-базы проверена, Subscription Core и Team Workspace workflows прошли.
- PR #237 объединён в `68121da`. Ошибки чтения SQLite больше не маскируются под 404; внутренние диагностические сведения остаются в локальном логе. Проверки PR-head прошли, а main CI после merge запущен повторно.
- PR #239 объединён в `2d7ee15`. Упакованный Windows desktop использует Qt Schannel, удаляя только необязательный Qt OpenSSL backend; Python OpenSSL DLL остаются на месте. Проверки PR-head и Windows Desktop Build прошли; свежие main-branch проверки ещё выполнялись.
- Коммерческие ворота не изменились: Gate 0 открыт, Gate 1 не пройдены, Gates 2–4 заблокированы. Live payments, checkout, hosted product, платные редакции, независимые клиенты и выручка не подтверждены.

### 9 декабря 2026 года — Windows native-source manifest объединён (PR #242)

- PR #242 объединён в `5f0121c`. Новый manifest инвентаризирует разрешённые имена OpenSSL DLL, SHA-256 и безопасные подсказки источников, не сохраняя абсолютные пути build runner.
- Windows Desktop Build на PR merge ref прошёл в [run 48194873891](https://github.com/blvxx/HookStorm/actions/runs/48194873891). ZIP artifact ID `16232447779`, SHA-256 `9fbc9622e75e6a41fa50e11cdfc39a64d2819505494aacb6e4d758fe0fb250f1`.
- Проверка содержимого подтвердила: Qt Schannel присутствует; Qt OpenSSL backend и отдельные DLL 3.5.9 отсутствуют; CPython OpenSSL 3.0.16 DLL совпадают с runner Python DLL directory по SHA-256. Это подтверждает происхождение файлов в этом artifact, но не закрывает проверку upstream license/notices.
- Gate 0 остаётся открытым, Gate 1 не пройдены, Gates 2–4 заблокированы. Live billing и платные редакции не выпущены.

### 9 декабря 2026 года — Windows runtime baseline обновлён до CPython 3.14.11 (PR #246)

- PR [#246](https://github.com/blvxx/HookStorm/pull/246) объединён в `main` коммитом `851f5b2`. Windows Desktop Build [run 48216988692](https://github.com/blvxx/HookStorm/actions/runs/48216988692) и все 7 jobs основной PR CI прошли.
- Workflow скачивает официальный CPython 3.14.11 Windows x64 installer с python.org и проверяет SHA-256 `6151191bc5710e215e92edd214056313415330105e563c8028b78054539dabae` по официальному SPDX SBOM до запуска. Runtime guard подтверждает Python 3.14.11 и OpenSSL 3.5.10.
- Artifact ID `16243996488`, ZIP SHA-256 `9aa35c2c55727c2fe278b8dbac2773a580e462170d1b17cc63f5cc5de1c266b1`; 440 payload-файлов полностью совпали с manifest по размеру и SHA-256.
- В пакете находятся CPython OpenSSL 3.5.10 DLL; их SHA-256 совпадают с кандидатами из `python_dlls`. Qt Schannel присутствует, Qt OpenSSL backend отсутствует. EXE smoke tests, Qt audit, Inno Setup installer compilation и manifest generation прошли.
- Это PR merge-ref CI artifact, а не публикация и не Windows Desktop Build на финальном main SHA. Workflow blob в проверенном artifact совпадает с файлом в `main`.
- Gate 0 остаётся открытым: в приложении найдены только два явных license text файла (HookStorm и Pluggy); полный SBOM/notices, OpenSSL Apache 2.0 notices, Qt/WebEngine/PDF licensing route, Inno Setup terms и clean-profile acceptance не закрыты. `v0.1.0a5` не помечена тегом и не опубликована.
- Post-merge main CI для `851f5b2` завершился успешно: все 7 jobs прошли в [run 48219749334](https://github.com/blvxx/HookStorm/actions/runs/48219749334).

### 9 декабря 2026 года — из Windows desktop bundle удалён неиспользуемый Qt PDF runtime (PR #248)

- PR [#248](https://github.com/blvxx/HookStorm/pull/248) объединён в `main` коммитом `6b062c4`. Optional extra `desktop` теперь устанавливает только `PySide6_Essentials` и `PySide6_WebEngine`; WebEngine разрешает требуемый Addons. Широкий метапакет `PySide6` и отдельный `PySide6_Pdf` больше не устанавливаются.
- Windows workflow проверяет состав установленных дистрибутивов, а Qt bundle audit запрещает `QtPdf.pyd`, `Qt6Pdf.dll` и `qpdf.dll`.
- PR CI прошёл 7/7, webhook scenarios прошли, Windows Desktop Build [run 48220275949](https://github.com/blvxx/HookStorm/actions/runs/48220275949) завершился успешно: dependency guard, desktop tests, PyInstaller, Schannel, Qt audit, packaged EXE smoke tests, Inno Setup, manifest и artifact upload.
- Artifact ID `16244688340`, ZIP SHA-256 `98e0bf49aba439b0bc8651900ed75826357376d64f42245a917a8bd1bc90ec6f`, 331,551,966 bytes. Все 438 payload-файлов совпали с manifest по размеру и SHA-256; installer присутствует.
- В пакете остались Essentials/Addons/WebEngine/Shiboken. PDF distribution и три PDF runtime файла отсутствуют. Qt WebEngine, Schannel и OpenSSL 3.5.10 остались на месте. По сравнению с предыдущим артефактом размер уменьшился на 4,203,615 байт и две ZIP-записи.
- Это PR merge-ref artifact, а не публичный desktop-релиз или Windows build на финальном main SHA. Все связанные build inputs были сверены по Git blob SHA и совпадают с текущим main.
- Gate 0 остаётся открытым: LGPL/Qt Commercial decision, WebEngine/Chromium и OpenSSL notices, полный SBOM, Inno Setup terms и clean-profile acceptance не закрыты. `v0.1.0a5` не опубликована.
- Post-merge CI на `6b062c4` запущен в [run 48221225920](https://github.com/blvxx/HookStorm/actions/runs/48221225920); webhook integration прошла в [run 48221225965](https://github.com/blvxx/HookStorm/actions/runs/48221225965).

### 9 декабря 2026 года — Windows artifact построен с точного final main SHA

- После PR [#250](https://github.com/blvxx/HookStorm/pull/250) Windows Desktop Build запускается по `push` на `main` при изменениях runtime/packaging-файлов. Это позволяет проверять артефакт, собранный с финального main SHA, а не только PR merge-ref.
- На коммите `1eb7540885b32ee58f905d3233238958f807f30a` полная main CI-матрица прошла 7/7 в [run 48222257156](https://github.com/blvxx/HookStorm/actions/runs/48222257156); Windows Desktop Build прошёл в [run 48222257177](https://github.com/blvxx/HookStorm/actions/runs/48222257177).
- Artifact ID `16247096407`, ZIP размер 331,476,100 байт, SHA-256 `f5bc331048c6b14ae22be65450fa21da8c722af16f23d94b192da7700fc43956`. Все 438 payload-файлов совпали с manifest по размеру и SHA-256; source в manifest — `refs/heads/main` и точный SHA `1eb7540...`.
- Артефакт сохраняет CPython 3.14.11/OpenSSL 3.5.10, Qt WebEngine и Schannel; broad PySide6/PySide6_Pdf, PDF runtime и Qt OpenSSL backend отсутствуют. Установщик присутствует.
- Это первая зафиксированная Windows-сборка непосредственно с final main. Однако она остаётся CI-артефактом, не публичным релизом и не legal clearance. В пакете только два явных license-текста — HookStorm и Pluggy. Gate 0 остаётся открытым.
- `v0.1.0a5` не отмечена тегом и не опубликована.

### 9 декабря 2026 года — PR #252 добавил CycloneDX export для Windows artifact

- PR [#252](https://github.com/blvxx/HookStorm/pull/252) объединён в `main` коммитом `995142b`. Windows Desktop Build после manifest теперь генерирует `HookStorm-build-sbom.cdx.json` (CycloneDX 1.6) и загружает его вместе с app/installer/manifest.
- Windows PR build [run 48225958413](https://github.com/blvxx/HookStorm/actions/runs/48225958413) прошёл, включая 12 exporter tests. Artifact ID `16248450131`, ZIP SHA-256 `e794bcc19242471b00caf0ea2ca3656fa36e464bda7e68bf02d778efbef9702b`; все 438 payload-файлов совпали с manifest по размеру и SHA-256.
- SBOM содержит 464 components (438 файлов + 26 Python distributions из build environment) и 107 статических import relationships. Все file hashes совпадают с manifest; dependency refs разрешаются; manifest digest внутри SBOM верен.
- Экспорт помечен как partial/incomplete, это не полный SBOM и не юридическое заключение. Неизвестные native dependencies/лицензии не считаются автоматически разрешёнными. Gate 0 остаётся открытым.
- Artifact был собран с PR merge-ref `refs/pull/252/merge`. Post-merge Windows Desktop Build с exact main SHA `995142b` в [run 48319244088](https://github.com/blvxx/HookStorm/actions/runs/48319244088) пока выполняется на Inno Setup; итоговый main SBOM ещё не скачан и не проверен. Main CI [run 48319244000](https://github.com/blvxx/HookStorm/actions/runs/48319244000) — 6/7 успешно, macOS job ожидает запуска.

### 9 декабря 2026 года — CycloneDX SBOM проверен на final main artifact

- Post-merge Windows Desktop Build [run 48319244088](https://github.com/blvxx/HookStorm/actions/runs/48319244088) завершился успешно на push коммите `995142b6434599f9c69982fac55d5f94ca3c1e3f`. Manifest указывает `refs/heads/main` и этот же SHA.
- Final-main artifact ID `16293402977`, ZIP размер 331,626,096 байт, SHA-256 `14c1dde336e2ef5397e744fcde54977aada6edd75a955d39446d3588e7ffd515`. Все 438 payload files совпали с manifest по размеру и SHA-256.
- CycloneDX 1.6 файл присутствует в архиве: 464 components (438 file + 26 build-environment distributions), 107 static-import relationships. Все file hashes/paths соответствуют manifest, dependency refs разрешаются, embedded manifest digest точен.
- SBOM помечен как partial/incomplete, это не полный native dependency SBOM и не юридическое заключение. Gate 0 остаётся открытым.
- Main CI [run 48319244000](https://github.com/blvxx/HookStorm/actions/runs/48319244000) на момент документационного snapshot имеет 6/7 успехов, последняя macOS job ожидает запуска.



### 9 декабря 2026 года — PR #254: карта компонентов Qt / PySide / Shiboken проверена на final main

- [PR #254](https://github.com/blvxx/HookStorm/pull/254) объединён в `main` коммитом `47bd1d1cafc0f0b58050b98e358c5949107a5ff1`. Добавлены exact SHA-256 + byte-size сопоставления файлов установленного Python-дистрибутива с файлами Windows bundle, а также JSON/Markdown карта Qt/PySide/Shiboken.
- Все 7 стандартных PR CI jobs прошли в [run 48329263896](https://github.com/blvxx/HookStorm/actions/runs/48329263896); PR Windows Desktop Build прошёл в [run 48329263980](https://github.com/blvxx/HookStorm/actions/runs/48329263980).
- Windows Desktop Build на final main [run 48331922519](https://github.com/blvxx/HookStorm/actions/runs/48331922519) прошёл на точном SHA `47bd1d1cafc0f0b58050b98e358c5949107a5ff1`.
- Final-main artifact ID `16299566966`, ZIP размер 331,616,065 байт, SHA-256 `e589c99027d7ec635120204b532dfb0e61c6dfbc451a2f03a9a13788e506ae5e`. Manifest указывает `refs/heads/main` и точный SHA; все 438 payload-файлов совпали с manifest по размеру и SHA-256.
- CycloneDX 1.6 содержит 464 компонента и 107 dependency relationships, но остаётся partial/incomplete, не полным native dependency SBOM и не лицензионным заключением.
- Qt/Shiboken component map содержит 308 записей (302 PySide6, 6 Shiboken6) и покрывает все 308 выбранных путей manifest. У 307/308 файлов есть exact installed-distribution hash+size match: 301 однозначное совпадение, 6 неоднозначных candidate lists и 1 файл без совпадения — сгенерированный `qt.conf`. Абсолютные пути runner не записываются.
- У всех 308 файлов license status остаётся `unresolved`; license coverage — `incomplete`, native dependency coverage — `partial`. Неоднозначные совпадения не выбираются автоматически; PE static-import candidates не раскрывают динамические загрузки.
- PyPI указывает для Windows x86-64 wheel PySide6-Essentials 6.12.1 статус provenance "Without provenance". В [Qt 6.12 SBOM documentation](https://doc.qt.io/qt-6.12/sbom.html) описаны version/platform/build-matched SBOM в каталоге Qt `sbom/` или генерация через `-sbom`; в проверенном HookStorm artifact upstream Qt SBOM не найден.
- Это трассировка состава bundle, а не выбор LGPL route, подтверждение Qt Commercial entitlement, полных WebEngine/Chromium notices или Inno Setup clearance.

Инженерная подзадача component map реализована и CI-verified на final main. **Gate 0 остаётся открытым**: необходимы точные upstream Qt/WebEngine SBOM и notices, разрешение лицензии каждого компонента, OpenSSL/CPython notices и provenance, Qt LGPL-versus-Commercial decision, Inno Setup production-use decision и clean-profile Windows lifecycle acceptance. Main CI [run 48331922667](https://github.com/blvxx/HookStorm/actions/runs/48331922667) имеет 6 успешных jobs; macOS/Python 3.12 ожидает запуска на момент этого snapshot.
