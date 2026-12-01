# Каталог сценариев

В HookStorm есть готовые YAML-примеры для типичных сбоев webhook-доставки и форматов подписей провайдеров. Для первого безопасного запуска используйте `hookstorm quickstart`, а затем выберите подходящий сценарий ниже.

> **Безопасность:** при запуске сценарии отправляют реальные HTTP-запросы. Повторы, дубликаты и fault injection могут приводить к нескольким запросам и побочным эффектам в приложении. Используйте receiver, который контролируете, синтетические данные и изолированное тестовое/staging-окружение. Перед запуском прочитайте YAML.

## Доставка и надёжность

| Файл | Что проверяет | Примечание |
|---|---|---|
| [payment-retry.yaml](../examples/payment-retry.yaml) | Receiver возвращает retryable HTTP-ошибку (встроенный demo receiver один раз возвращает 503), затем принимает повтор | Хороший первый end-to-end сценарий |
| [duplicate-delivery.yaml](../examples/duplicate-delivery.yaml) | Повторно отправляет событие с тем же Event ID и проверяет ответ на дубликат | Для проверки idempotency |
| [out-of-order.yaml](../examples/out-of-order.yaml) | Отправляет события created/paid/fulfilled в обратном порядке | Проверяет устойчивость к нарушению порядка |
| [timeout.yaml](../examples/timeout.yaml) | Использует короткий timeout и повторяет запрос к медленному receiver | Настройте timeout под контракт вашего провайдера |
| [scheduled-events.yaml](../examples/scheduled-events.yaml) | Запускает три события со смещением 0, 250 и 500 мс с ограниченной параллельностью | Для проверки rollout и таймингов |

## Потерянные подтверждения и идемпотентность

| Файл | Что проверяет | Примечание |
|---|---|---|
| [commit-then-drop.yaml](../examples/commit-then-drop.yaml) | Receiver фиксирует операцию, но теряет HTTP-подтверждение; повтор не должен применить операцию второй раз | Есть read-only проверка состояния |
| [idempotency-verification.yaml](../examples/idempotency-verification.yaml) | Повторяет одно событие и проверяет число обработанных событий у receiver | Использует локальный state endpoint встроенного receiver |
| [deterministic-fault-injection.yaml](../examples/deterministic-fault-injection.yaml) | Внедряет ошибку соединения до отправки, затем потерю подтверждения после обработки | Требует поддержку локального state probe |

## Подписи и аутентификация

| Файл | Что проверяет |
|---|---|
| [invalid-signature.yaml](../examples/invalid-signature.yaml) | Receiver отклоняет неверную HMAC-подпись (ожидается HTTP 401) |
| [github-signature.yaml](../examples/github-signature.yaml) | Совместимая с GitHub подпись `X-Hub-Signature-256` |
| [stripe-signature.yaml](../examples/stripe-signature.yaml) | Timestamped HMAC-подпись в стиле Stripe |
| [shopify-signature.yaml](../examples/shopify-signature.yaml) | Совместимая с Shopify Base64 HMAC-подпись |
| [standard-webhooks.yaml](../examples/standard-webhooks.yaml) | Standard Webhooks v1: подпись Event ID, timestamp и исходного тела |
| [standard-webhooks-stale-timestamp.yaml](../examples/standard-webhooks-stale-timestamp.yaml) | Корректная подпись с timestamp за пределами допустимых пяти минут |

Подписанные сценарии читают секрет из переменной окружения (по умолчанию `HOOKSTORM_SECRET`). Используйте тестовый секрет; не помещайте настоящий секрет в YAML, commit или историю терминала.

## Локальный запуск

Из клона репозитория запустите встроенный receiver на втором терминале:

```bash
python examples/receiver.py
```

Затем выполните сценарий против loopback endpoint:

```bash
hookstorm validate examples/payment-retry.yaml
hookstorm run examples/payment-retry.yaml --target http://127.0.0.1:8000/webhook/flaky
```

Сценарии с секцией `verify:` могут обращаться к локальному state endpoint встроенного receiver на `127.0.0.1:8000`. Проверьте и измените эти URL перед использованием другого receiver.

Настройка GitHub Actions/GitLab CI описана в [руководстве по первому запуску](onboarding.ru.md) и [интеграции с CI](ci-integration.md).