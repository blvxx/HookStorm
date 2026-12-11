# Быстрый старт HookStorm

Начните с локального self-test. Для него не нужны аккаунт провайдера, production endpoint или секрет подписи.

## 1. Установите HookStorm и запустите первый тест

Требуется Python 3.11 или новее. Установка через PyPI пока не включена, поэтому пакет устанавливается из репозитория.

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

## 2. Посмотрите результат

Quickstart запускает retry/duplicate self-test против временного receiver на 127.0.0.1, сохраняет hookstorm-quickstart-report.html и создаёт scenarios/webhook.yaml. Используются синтетические данные, внешние endpoint не вызываются.

Откройте HTML-отчёт, затем проверьте созданный YAML и замените пример события и ожидаемый ответ на контракт вашего receiver. Этот self-test подтверждает, что HookStorm работает локально; он не проверяет ваше приложение.

В Windows в следующих примерах используйте .\.venv\Scripts\hookstorm.exe. В macOS/Linux виртуальное окружение уже активировано. Чтобы вызывать короткую команду hookstorm в Windows, активируйте его командой .\.venv\Scripts\Activate.ps1.

## Быстрое знакомство через браузерную консоль

В стартовом окне HookStorm нажмите **Run safe demo**. Консоль создаст временный приёмник на `127.0.0.1` со случайным локальным портом, запустит синтетический сценарий с повторной доставкой и сохранит результат в локальную историю. Внешние endpoint и аккаунты провайдеров не используются. Откройте раздел «Запуски», выберите демо и посмотрите попытки и отчёты.

Это демонстрация самого HookStorm, а не проверка вашего приложения. Для проверки своего интеграционного сценария пройдите шаги ниже и используйте только свой локальный или разрешённый staging receiver.

В разделе **Help → Beginner guide** собраны пять шагов первого запуска, FAQ и объяснения основных терминов. Там же можно открыть разделы «Тесты», «Запуски» и «Отладка».

## Опционально: проверьте локальный receiver

Запустите демонстрационный receiver во втором терминале:

**Windows PowerShell:**

~~~powershell
.\.venv\Scripts\python.exe examples\receiver.py
~~~

**macOS / Linux:**

~~~bash
python examples/receiver.py
~~~

Затем запустите сценарий с повтором из корневого каталога репозитория:

~~~bash
hookstorm validate examples/payment-retry.yaml
hookstorm run examples/payment-retry.yaml --target http://127.0.0.1:8000/webhook/flaky
~~~

В Windows добавляйте перед каждой командой hookstorm путь .\.venv\Scripts\hookstorm.exe. Демо receiver один раз возвращает HTTP 503, затем принимает повторный запрос. HookStorm сохраняет HTML-отчёт. [Демо commit-then-drop](demo-walkthrough.md) показывает, как receiver обрабатывает потерю подтверждения и проверяет, что бизнес-эффект применяется один раз.

## Опционально: используйте браузерную консоль

~~~bash
hookstorm ui --scenarios-dir examples
~~~

Откройте http://127.0.0.1:8765/. Выберите сценарий, проверьте соединение с локальным receiver, затем запустите тест и изучите результат. Проверка оценивает конфигурацию и открывает локальное TCP-соединение; событие она не отправляет. Интерфейс использует то же Python-ядро и локальную SQLite-историю.

В Windows запустите .\.venv\Scripts\hookstorm.exe ui --scenarios-dir examples.

## Дополнительно: расследуйте доставку через MCP

Установите необязательное дополнение MCP в то же окружение, что и HookStorm:

**Windows PowerShell:**

~~~powershell
.\.venv\Scripts\python.exe -m pip install -e '.[mcp]'
.\.venv\Scripts\hookstorm.exe ui --scenarios-dir examples --evidence-dir .
~~~

**macOS / Linux:**

~~~bash
python -m pip install -e '.[mcp]'
hookstorm ui --scenarios-dir examples --evidence-dir .
~~~

Запустите сценарий, откройте карточку доставки и выберите Investigate this event. Укажите соответствующий сценарий и настройте только доступные вам источники evidence. Для первой локальной проверки отключите provider lookup и используйте receiver evidence, если оно доступно.

Если данных недостаточно, отчёт может остаться неподтверждённым. Это ожидаемо: наблюдение провайдера и локальный тест сами по себе не доказывают внутреннюю причину сбоя receiver.

## Дополнительно: сохраняйте и сравнивайте расследования

- Скачивайте JSON для обработки программами или Markdown для чтения.
- Открывайте отчёт позже в панели Investigation history & recurring issues.
- Сравнивайте сохранённые снимки по статусу, покрытию evidence, timeline и findings.
- Просматривайте повторяющиеся идентификаторы findings в последних расследованиях.

Расследования хранятся в указанной локальной SQLite-базе истории. Храните её приватно: в базе остаются операционные метаданные, например Event ID, Run ID, источники и временные метки.

## Решение частых проблем

| Проблема | Что проверить |
|---|---|
| Команда hookstorm не найдена | Используйте путь к Windows executable выше, активируйте виртуальное окружение или переустановите пакет командой python -m pip install . |
| Сценарии не отображаются | Запускайте команды из корня репозитория или укажите --scenarios-dir examples |
| Receiver не отвечает | Убедитесь, что демонстрационный receiver работает на 127.0.0.1:8000 |
| MCP не найден | Установите MCP-extra в то же окружение, из которого запускается UI |
| Причина не подтверждена | Проверьте полноту evidence, связь идентификаторов, противоречия и границы доказательств; отсутствие логов ничего не доказывает |

## Безопасные настройки

- Используйте локальные или изолированные staging receiver, которые вы контролируете или имеете право тестировать.
- Используйте синтетические события и непроизводственные credentials.
- Оставляйте UI привязанным к 127.0.0.1; не публикуйте его через туннель, reverse proxy или port forwarding.
- Provider adapters по умолчанию работают только на чтение. Оставляйте replay отключённым, кроме отдельного защищённого действия.
- Не считайте успешный HTTP-ответ доказательством exactly-once обработки бизнес-операции.
