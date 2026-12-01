# Быстрый старт HookStorm

Это краткий путь от чистой установки до первого полезного теста webhook reliability. Начинайте с локального receiver и синтетических данных. Не используйте production endpoint или production credentials для первого запуска.

## 1. Установка

Требуется Python 3.11 или новее.

~~~bash
git clone https://github.com/blvxx/HookStorm.git
cd HookStorm
python -m venv .venv
source .venv/bin/activate
python -m pip install .
~~~

Windows PowerShell:

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
~~~

## 2. Запустите единый quickstart

~~~bash
hookstorm quickstart
~~~

Команда выполняет три локальных действия: запускает retry/duplicate self-test против временного
receiver на `127.0.0.1`, сохраняет `hookstorm-quickstart-report.html` и создаёт
`scenarios/webhook.yaml`. Стандартный generic-шаблон использует `signature: none`, поэтому
секрет подписи не требуется. Внешние endpoint не вызываются, CI credentials не создаются.

Откройте HTML-отчёт, затем отредактируйте YAML: замените пример события и ожидаемый ответ
на контракт вашего receiver. Флаг `--with-ci` используйте, когда будете готовы создать
GitHub Actions workflow для staging. Команда не перезаписывает существующий отчёт; для замены
уже созданного YAML-сценария нужно явно передать `--force`.

Готовые тестовые примеры собраны в [каталоге сценариев](scenario-catalog.ru.md).
Только встроенную демонстрацию без создания YAML запускает `hookstorm demo`.

## 3. Проверьте сценарий на демонстрационном receiver

Откройте второй терминал и запустите receiver:

~~~bash
python examples/receiver.py
~~~

Затем выполните сценарий:

~~~bash
hookstorm validate examples/payment-retry.yaml
hookstorm run examples/payment-retry.yaml --target http://127.0.0.1:8000/webhook/flaky
~~~

Пример receiver работает локально и предназначен для синтетических тестовых данных. Откройте созданный HTML-отчёт.

## 4. Откройте браузерный интерфейс

~~~bash
hookstorm ui --scenarios-dir examples
~~~

Перейдите на http://127.0.0.1:8765/. Выберите YAML-сценарий, оставьте target на loopback и запустите тест. Интерфейс использует то же ядро HookStorm и локальную SQLite-историю запусков.

## 5. Расследуйте доставку

Для единой панели расследования нужны дополнительные MCP-зависимости:

~~~bash
python -m pip install 'hookstorm[mcp]'
hookstorm ui --scenarios-dir examples --evidence-dir .
~~~

Запустите сценарий, откройте карточку доставки и нажмите Investigate this event. Выберите соответствующий YAML-файл и настройте только те источники evidence, к которым у вас действительно есть доступ. Для первого локального запуска отключите provider lookup и используйте receiver evidence, если оно доступно.

Если данных недостаточно, отчёт может остаться неподтверждённым. Это ожидаемо: наблюдение о доставке у провайдера и локальный тест сами по себе не доказывают внутреннюю причину сбоя receiver.

## 6. Сохраните и сравните отчёты

После успешного расследования:
- Скачайте JSON для дальнейшей машинной обработки.
- Скачайте Markdown для читаемого технического отчёта.
- Откройте сохранённый отчёт позже в панели Investigation history & recurring issues.
- Сравните два снимка по статусу, покрытию evidence, размеру timeline и findings.
- Посмотрите повторяющиеся идентификаторы findings в последних сохранённых расследованиях.

Расследования сохраняются в локальной SQLite-базе HookStorm. Храните её приватно: в ней есть операционные метаданные, например Event ID, Run ID, названия источников и временные метки.

## Решение частых проблем

| Проблема | Что проверить |
|---|---|
| Команда hookstorm не найдена | Активируйте виртуальное окружение или переустановите пакет |
| Сценарии не отображаются | Запускайте UI из корня репозитория или укажите --scenarios-dir examples |
| Connection refused | Убедитесь, что python examples/receiver.py работает на 127.0.0.1:8000 |
| MCP не найден | Установите hookstorm[mcp] в то же окружение, из которого запускается UI |
| Receiver evidence не найдено | Настройте пути JSONL/OTLP или read-only переменные окружения Loki/Datadog |
| Provider source пропущен | Проверьте идентификаторы и credentials в окружении; не вводите секреты в браузер |
| Причина не подтверждена | Проверьте полноту evidence, связь идентификаторов, противоречия и границы доказательств |

## Чек-лист безопасности

- Используйте локальные или изолированные staging receiver, которые вы контролируете или имеете право тестировать.
- Используйте синтетические события и непроизводственные credentials.
- Оставляйте UI привязанным к 127.0.0.1; не публикуйте его через туннель, reverse proxy или port forwarding.
- Сохраняйте read-only режим provider adapters, кроме отдельной явно подтверждённой MCP-операции.
- Не считайте успешный HTTP-ответ доказательством exactly-once обработки бизнес-операции.
