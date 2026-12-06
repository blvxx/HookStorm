"""Regression tests for MCP target normalization and correlation safety."""

from __future__ import annotations

import pytest

from hookstorm.mcp_correlations import (
    _normalized_target,
    _target_matches_history,
    _validate_replay_target,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("HTTP://LOCALHOST:80/hooks?token=private#section", "http://localhost/hooks"),
        ("https://Example.COM:443/webhooks?api_key=private", "https://example.com/webhooks"),
        ("https://bücher.example/hook", "https://xn--bcher-kva.example/hook"),
        ("http://[::1]:8080/hook", "http://[::1]:8080/hook"),
    ],
)
def test_normalized_target_canonicalizes_without_query_or_fragment(
    value: str, expected: str
) -> None:
    assert _normalized_target(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "https://user:password@example.com/hook",
        "ftp://example.com/hook",
        "https:///missing-host",
        "https://example.com:invalid/hook",
        "",
        None,
    ],
)
def test_normalized_target_rejects_unsafe_or_invalid_values(value: str | None) -> None:
    assert _normalized_target(value) is None


def test_replay_target_rejects_query_strings_before_validation() -> None:
    with pytest.raises(ValueError, match="must not contain query strings"):
        _validate_replay_target("http://127.0.0.1:8080/hooks?token=private")


def test_replay_target_rejects_embedded_credentials_and_fragments() -> None:
    with pytest.raises(ValueError, match="embedded credentials or URL fragments"):
        _validate_replay_target("http://user:password@127.0.0.1:8080/hooks")
    with pytest.raises(ValueError, match="embedded credentials or URL fragments"):
        _validate_replay_target("http://127.0.0.1:8080/hooks#fragment")


def test_target_history_match_remains_exact() -> None:
    assert _target_matches_history("http://127.0.0.1:8080/hook", "http://127.0.0.1:8080/hook")
    assert not _target_matches_history(
        "http://127.0.0.1:8080/hook",
        "http://127.0.0.1:8080/hook/",
    )
