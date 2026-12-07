from __future__ import annotations

from hookstorm.mcp_correlation_graph import build_correlation_graph


def test_graph_links_only_identifiers_observed_in_same_record() -> None:
    graph = build_correlation_graph(
        event_id="evt_expected",
        identity_filters={"provider_delivery_id": "wh_123", "request_id": "req_123"},
        timeline=[
            {
                "kind": "receiver_log",
                "source": "jsonl",
                "timestamp": "2026-12-07T10:00:00Z",
                "event_id": "evt_expected",
                "provider_delivery_id": "wh_123",
                "request_id": "req_123",
                "trace_id": "trace_123",
            },
            {
                "kind": "provider_delivery_attempt",
                "source": "shopify_cli_app_logs",
                "event_id": "evt_expected",
                "provider_delivery_id": "wh_123",
                "request_id": "req_123",
            },
        ],
        receiver_source_reports=[{"source": "jsonl", "complete": True}],
        provider_evidence={"source": "shopify_cli_app_logs", "complete": True},
    )

    assert graph["status"] == "consistent"
    assert graph["read_only"] is True
    assert {node["type"] for node in graph["nodes"]} == {
        "event_id", "provider_delivery_id", "request_id", "trace_id"
    }
    assert all(edge["relation"] == "co_observed" for edge in graph["edges"])
    assert all(edge["evidence_refs"] for edge in graph["edges"])
    assert next(node for node in graph["nodes"] if node["type"] == "trace_id")[
        "identity_match"
    ] == "related_unverified"


def test_graph_does_not_invent_missing_identifiers_or_cross_record_edges() -> None:
    graph = build_correlation_graph(
        event_id="evt_expected",
        timeline=[
            {"source": "receiver_a", "event_id": "evt_expected"},
            {"source": "receiver_b", "trace_id": "trace_orphan"},
            {"source": "receiver_c", "severity": "error"},
        ],
    )

    assert len(graph["nodes"]) == 2
    assert graph["edges"] == []
    assert graph["status"] == "incomplete"
    assert any("no supported identity fields" in item for item in graph["limitations"])


def test_graph_marks_requested_identity_mismatch_as_conflict() -> None:
    graph = build_correlation_graph(
        event_id="evt_expected",
        identity_filters={"provider_delivery_id": "wh_expected"},
        timeline=[
            {
                "source": "provider",
                "event_id": "evt_expected",
                "provider_delivery_id": "wh_other",
            }
        ],
    )

    assert graph["status"] == "conflicting"
    delivery = next(node for node in graph["nodes"] if node["type"] == "provider_delivery_id")
    assert delivery["identity_match"] == "mismatch"
    assert graph["edges"][0]["match_status"] == "mismatch"


def test_graph_bounds_nodes_edges_and_evidence_references() -> None:
    timeline = [
        {"source": "jsonl", "event_id": "evt_expected", "request_id": f"req_{index}"}
        for index in range(500)
    ]
    graph = build_correlation_graph(event_id="evt_expected", timeline=timeline)

    assert graph["node_count"] <= 250
    assert graph["edge_count"] <= 400
    assert graph["truncated"] is True


def test_identity_mismatch_is_separate_from_a_distinct_exact_delivery_id() -> None:
    graph = build_correlation_graph(
        event_id="evt_expected",
        identity_filters={"provider_delivery_id": "wh_expected"},
        timeline=[
            {
                "source": "receiver",
                "event_id": "evt_expected",
                "provider_delivery_id": "wh_expected",
            },
            {
                "source": "provider",
                "event_id": "evt_expected",
                "provider_delivery_id": "wh_other",
            },
        ],
    )

    assert graph["status"] == "conflicting"
    assert {edge["match_status"] for edge in graph["edges"]} == {"exact", "mismatch"}
    exact_edge = next(edge for edge in graph["edges"] if edge["match_status"] == "exact")
    mismatch_edge = next(edge for edge in graph["edges"] if edge["match_status"] == "mismatch")
    assert "wh_expected" in exact_edge["from"] + exact_edge["to"]
    assert "wh_other" in mismatch_edge["from"] + mismatch_edge["to"]


def test_local_run_is_exactly_linked_only_when_event_is_in_same_history_record() -> None:
    graph = build_correlation_graph(
        event_id="evt_expected",
        timeline=[
            {
                "source": "hookstorm_local_history",
                "kind": "hookstorm_run",
                "event_id": "evt_expected",
                "run_id": "run_123",
            }
        ],
        local_history={"lookback_may_be_incomplete": False},
    )

    run_node = next(node for node in graph["nodes"] if node["type"] == "local_run_id")
    assert run_node["identity_match"] == "exact"
    assert graph["edges"][0]["match_status"] == "exact"
