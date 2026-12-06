"""Configuration-based source selection for local MCP investigations."""

from __future__ import annotations

import os
import re
import shutil
from typing import Any


def _enabled(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def _auto_select_receiver_sources(
    requested: list[str],
    *,
    evidence_path: str | None,
    otel_evidence_path: str | None,
    environment: dict[str, str] | None = None,
) -> tuple[list[str], dict[str, Any]]:
    """Select only receiver sources whose paths or complete configuration were supplied."""
    env = os.environ if environment is None else environment
    if requested != ["auto"]:
        return list(requested), {
            "mode": "explicit",
            "requested": list(requested),
            "selected": list(requested),
            "skipped": [],
        }

    selected: list[str] = []
    skipped: list[dict[str, str]] = []

    if evidence_path:
        selected.append("jsonl")
    else:
        skipped.append({"source": "jsonl", "reason": "No evidence_path was supplied."})

    if otel_evidence_path:
        selected.append("otel")
    else:
        skipped.append({"source": "otel", "reason": "No otel_evidence_path was supplied."})

    loki_url = bool(env.get("HOOKSTORM_LOKI_URL", "").strip())
    loki_selector = bool(env.get("HOOKSTORM_LOKI_SELECTOR", "").strip())
    if loki_url and loki_selector:
        selected.append("loki")
    else:
        missing = []
        if not loki_url:
            missing.append("HOOKSTORM_LOKI_URL")
        if not loki_selector:
            missing.append("HOOKSTORM_LOKI_SELECTOR")
        skipped.append({
            "source": "loki",
            "reason": "Missing required configuration: " + ", ".join(missing) + ".",
        })

    datadog_api_key = bool(env.get("HOOKSTORM_DATADOG_API_KEY", "").strip())
    datadog_app_key = bool(env.get("HOOKSTORM_DATADOG_APP_KEY", "").strip())
    if datadog_api_key and datadog_app_key:
        selected.append("datadog")
    else:
        missing = []
        if not datadog_api_key:
            missing.append("HOOKSTORM_DATADOG_API_KEY")
        if not datadog_app_key:
            missing.append("HOOKSTORM_DATADOG_APP_KEY")
        skipped.append({
            "source": "datadog",
            "reason": "Missing required configuration: " + ", ".join(missing) + ".",
        })

    return selected, {
        "mode": "auto",
        "requested": ["auto"],
        "selected": selected,
        "skipped": skipped,
        "status": "selected" if selected else "no_configured_sources",
    }


def _auto_select_provider_source(
    requested: str | None,
    *,
    provider: str | None,
    event_id: str,
    github_owner: str | None,
    github_repo: str | None,
    github_hook_id: int | None,
    github_delivery_id: int | None,
    shopify_store: str | None,
    shopify_cli_runner: Any | None,
    environment: dict[str, str] | None = None,
) -> tuple[str | None, dict[str, Any]]:
    """Resolve auto provider selection only when one source is fully actionable."""
    if requested is None:
        return None, {
            "mode": "disabled",
            "requested": None,
            "selected": None,
            "candidates": [],
            "status": "not_requested",
        }
    if requested != "auto":
        return requested, {
            "mode": "explicit",
            "requested": requested,
            "selected": requested,
            "candidates": [requested],
            "status": "selected",
        }

    env = os.environ if environment is None else environment
    candidates: list[str] = []

    github_ready = (
        bool(env.get("HOOKSTORM_GITHUB_TOKEN", "").strip())
        and isinstance(github_owner, str)
        and bool(github_owner.strip())
        and isinstance(github_repo, str)
        and bool(github_repo.strip())
        and isinstance(github_hook_id, int)
        and not isinstance(github_hook_id, bool)
        and github_hook_id > 0
        and isinstance(github_delivery_id, int)
        and not isinstance(github_delivery_id, bool)
        and github_delivery_id > 0
    )
    stripe_ready = (
        bool(env.get("HOOKSTORM_STRIPE_API_KEY", "").strip())
        and isinstance(event_id, str)
        and re.fullmatch(r"evt_[A-Za-z0-9]+", event_id) is not None
    )
    configured_shopify_cli = env.get("HOOKSTORM_SHOPIFY_CLI", "shopify").strip()
    shopify_cli_ready = bool(
        configured_shopify_cli
        and (
            shopify_cli_runner is not None
            or shutil.which(configured_shopify_cli) is not None
        )
    )
    shopify_ready = bool(shopify_store and shopify_cli_ready)

    readiness = {
        "github": github_ready,
        "stripe": stripe_ready,
        "shopify": shopify_ready,
    }
    if provider is not None:
        if provider not in readiness:
            candidates = []
        elif readiness[provider]:
            candidates = [provider]
    else:
        candidates = [name for name, ready in readiness.items() if ready]

    if len(candidates) == 1:
        selected = candidates[0]
        return selected, {
            "mode": "auto",
            "requested": "auto",
            "selected": selected,
            "candidates": candidates,
            "status": "selected",
            "reason": "Exactly one provider has both usable configuration and sufficient lookup identifiers.",
        }
    if len(candidates) > 1:
        return None, {
            "mode": "auto",
            "requested": "auto",
            "selected": None,
            "candidates": candidates,
            "status": "ambiguous",
            "reason": "More than one provider is actionable. Select provider_source explicitly to avoid an unintended external query.",
        }

    return None, {
        "mode": "auto",
        "requested": "auto",
        "selected": None,
        "candidates": [],
        "status": "not_configured",
        "reason": (
            "No provider has both usable configuration and sufficient lookup identifiers. "
            "For GitHub, supply the repository, hook, delivery IDs, and read token; "
            "for Stripe, supply a Stripe Event ID and read key; for Shopify, supply a store and an available CLI."
        ),
    }
