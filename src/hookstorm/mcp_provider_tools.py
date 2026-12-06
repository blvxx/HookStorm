"""Read-only provider inspection tools for the local MCP server."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from hookstorm.providers import GitHubWebhookAdapter, StripeEventAdapter


def register_provider_tools(
    *,
    server: Any,
    history_db: str | None,
    github_http_client: Any | None,
    stripe_http_client: Any | None,
    get_run_fn: Callable[..., dict[str, Any]],
    load_scenario_fn: Callable[..., tuple[Any, dict[str, Any]]],
    correlate_github_delivery_fn: Callable[..., dict[str, Any]],
    correlate_stripe_event_fn: Callable[..., dict[str, Any]],
) -> None:
    """Register read-only GitHub and Stripe inspection tools on an MCP server."""

    @server.tool()
    def hookstorm_list_github_deliveries(
        owner: str,
        repo: str,
        hook_id: int,
        limit: int = 20,
        status: str | None = None,
    ) -> dict[str, Any]:
        """List external GitHub repository webhook deliveries; performs read-only API calls."""
        with GitHubWebhookAdapter(client=github_http_client) as adapter:
            deliveries = adapter.list_deliveries(
                owner,
                repo,
                hook_id,
                limit=limit,
                status=status,
            )
        return {
            "provider": "github",
            "source": "github_repository_webhook_delivery_api",
            "count": len(deliveries),
            "deliveries": deliveries,
            "read_only": True,
            "limitations": [
                "The tool reads delivery metadata only; it does not redeliver provider events.",
                "Use hookstorm_inspect_github_delivery for one delivery's request/response metadata.",
            ],
        }

    @server.tool()
    def hookstorm_inspect_github_delivery(
        owner: str,
        repo: str,
        hook_id: int,
        delivery_id: int,
        run_id: str | None = None,
        scenario_path: str | None = None,
    ) -> dict[str, Any]:
        """Inspect one GitHub delivery and optionally correlate it with a local HookStorm run."""
        if (run_id is None) != (scenario_path is None):
            raise ValueError("run_id and scenario_path must be supplied together")

        with GitHubWebhookAdapter(client=github_http_client) as adapter:
            external = adapter.get_delivery(
                owner,
                repo,
                hook_id,
                delivery_id,
            )

        result: dict[str, Any] = {
            "provider": "github",
            "source": "github_repository_webhook_delivery_api",
            "delivery": external,
            "read_only": True,
        }
        if run_id is not None and scenario_path is not None:
            run = get_run_fn(run_id, history_db)
            _, scenario = load_scenario_fn(scenario_path)
            result["correlation"] = correlate_github_delivery_fn(
                external,
                run,
                scenario,
            )
        else:
            result["correlation"] = {
                "status": "not_requested",
                "instruction": "Pass both run_id and scenario_path to attempt evidence-based correlation.",
            }
        return result

    @server.tool()
    def hookstorm_retrieve_stripe_event(
        event_id: str,
        run_id: str | None = None,
        scenario_path: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve one Stripe Event object; it does not retrieve endpoint delivery attempts."""
        if (run_id is None) != (scenario_path is None):
            raise ValueError("run_id and scenario_path must be supplied together")
        with StripeEventAdapter(client=stripe_http_client) as adapter:
            external = adapter.get_event(event_id)
        result: dict[str, Any] = {
            **external,
            "read_only": True,
        }
        if run_id is not None and scenario_path is not None:
            run = get_run_fn(run_id, history_db)
            _, scenario = load_scenario_fn(scenario_path)
            result["correlation"] = correlate_stripe_event_fn(
                external,
                run,
                scenario,
            )
        else:
            result["correlation"] = {
                "status": "not_requested",
                "instruction": "Pass both run_id and scenario_path to compare the event with one local HookStorm run.",
            }
        return result

    @server.tool()
    def hookstorm_list_stripe_events(
        limit: int = 20,
        event_type: str | None = None,
        event_types: list[str] | None = None,
        delivery_success: bool | None = False,
        created_after: int | None = None,
        created_before: int | None = None,
        starting_after: str | None = None,
        ending_before: str | None = None,
        run_id: str | None = None,
        scenario_path: str | None = None,
    ) -> dict[str, Any]:
        """List Stripe Events with bounded filters; this is not an endpoint attempt-log API."""
        if (run_id is None) != (scenario_path is None):
            raise ValueError("run_id and scenario_path must be supplied together")
        with StripeEventAdapter(client=stripe_http_client) as adapter:
            result = adapter.list_events(
                limit=limit,
                event_type=event_type,
                event_types=event_types,
                delivery_success=delivery_success,
                created_after=created_after,
                created_before=created_before,
                starting_after=starting_after,
                ending_before=ending_before,
            )
        if run_id is not None and scenario_path is not None:
            run = get_run_fn(run_id, history_db)
            _, scenario = load_scenario_fn(scenario_path)
            for item in result["events"]:
                item["correlation"] = correlate_stripe_event_fn(item, run, scenario)
            result["correlation_requested"] = True
        else:
            result["correlation_requested"] = False
        result["read_only"] = True
        return result
