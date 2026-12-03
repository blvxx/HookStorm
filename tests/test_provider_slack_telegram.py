
import asyncio
import hashlib
import hmac

import pytest

from hookstorm.runner import _signature_headers


@pytest.mark.parametrize("offset", [0, -300, 3600])
def test_slack_signature_uses_official_v0_timestamp_base_string(offset: int) -> None:
    body = b"{\"type\":\"event_callback\",\"event\":{\"type\":\"app_mention\"}}"
    secret = "slack-test-signing-secret"
    headers = _signature_headers(body, secret, "valid", "slack", "evt_slack", offset)
    timestamp = headers["X-Slack-Request-Timestamp"]
    expected = hmac.new(secret.encode(), b"v0:" + timestamp.encode() + b":" + body, hashlib.sha256).hexdigest()
    assert headers["X-Slack-Signature"] == f"v0={expected}"


def test_slack_invalid_signature_keeps_header_shape() -> None:
    headers = _signature_headers(b"{}", "secret", "invalid", "slack", "evt_slack")
    assert headers["X-Slack-Signature"].startswith("v0=")
    assert headers["X-Slack-Request-Timestamp"].isdigit()


def test_telegram_secret_token_is_sent_as_shared_secret_header() -> None:
    headers = _signature_headers(b"{}", "telegram-secret", "valid", "telegram", "evt_tg")
    assert headers == {"X-Telegram-Bot-Api-Secret-Token": "telegram-secret"}


def test_telegram_invalid_secret_token_is_distinct_and_missing_mode_omits_header() -> None:
    invalid = _signature_headers(b"{}", "telegram-secret", "invalid", "telegram", "evt_tg")
    missing = _signature_headers(b"{}", "telegram-secret", "missing", "telegram", "evt_tg")
    assert invalid["X-Telegram-Bot-Api-Secret-Token"] != "telegram-secret"
    assert len(invalid["X-Telegram-Bot-Api-Secret-Token"]) == len("telegram-secret")
    assert missing == {}

@pytest.mark.parametrize("secret", ["bad token", "bad.token", "x" * 257])
def test_telegram_invalid_secret_token_is_rejected_before_network(receiver, secret: str) -> None:
    base, state = receiver
    from hookstorm.config import validate_scenario
    from hookstorm.runner import run_scenario
    data = validate_scenario({
        "version": 1,
        "name": "invalid Telegram secret token",
        "delivery": {"signature": "valid", "signature_provider": "telegram"},
        "events": [{"id": "message", "event_id": "evt_tg_invalid", "payload": {}}],
    })
    with pytest.raises(ValueError, match="Telegram secret tokens"):
        asyncio.run(run_scenario(data, base, secret=secret))
    assert state["requests"] == []
