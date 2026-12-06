"""Read-only Shopify app-log inspection tools for the local MCP server."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from hookstorm.providers import ShopifyAppLogsAdapter


def register_shopify_tool(
    *,
    server: Any,
    runner: Callable[..., Any],
    root: Path,
    history_db: str | None,
    get_run_fn: Callable[..., dict[str, Any]],
    load_scenario_fn: Callable[..., tuple[Any, dict[str, Any]]],
    correlate_delivery_fn: Callable[..., dict[str, Any]],
) -> None:
    """Register the read-only Shopify delivery-log inspection tool."""

    @server.tool()
    def hookstorm_list_shopify_deliveries(
        since: str = "1h",
        until: str | None = None,
        limit: int = 20,
        status: str | None = "failure",
        store: str | None = None,
        client_id: str | None = None,
        run_id: str | None = None,
        scenario_path: str | None = None,
    ) -> dict[str, Any]:
        """Read Shopify webhook logs and optionally correlate them with one local HookStorm run."""
        if (run_id is None) != (scenario_path is None):
            raise ValueError("run_id and scenario_path must be supplied together")
        adapter = ShopifyAppLogsAdapter(runner=runner)
        deliveries = adapter.list_webhook_deliveries(
            since=since,
            until=until,
            limit=limit,
            status=status,
            store=store,
            client_id=client_id,
            cwd=str(root),
        )
        if run_id is not None and scenario_path is not None:
            run = get_run_fn(run_id, history_db)
            _, scenario = load_scenario_fn(scenario_path)
            for item in deliveries:
                item["correlation"] = correlate_delivery_fn(item, run, scenario)
        return {
            "provider": "shopify",
            "source": "shopify_cli_app_logs",
            "query": {
                "since": since,
                "until": until,
                "limit": limit,
                "status": status,
                "store": store,
                "client_id": client_id,
            },
            "count": len(deliveries),
            "deliveries": deliveries,
            "read_only": True,
            "correlation_requested": run_id is not None,
            "limitations": [
                "Requires Shopify CLI 5.1+ and an existing authenticated Shopify account session.",
                "The CLI supports a lookback of up to 7 days in windows no longer than 24 hours, with at most 1,000 records per call.",
                "CI automation tokens are not supported by this CLI log command.",
                "Shopify CLI log records can omit or truncate bodies; missing payload fingerprints prevent payload-based correlation.",
                "Correlation is confirmed only when the local scenario fingerprint, event identity, payload, topic, and target agree.",
                "This tool reads logs only and does not request Shopify to redeliver an event.",
            ],
        }
