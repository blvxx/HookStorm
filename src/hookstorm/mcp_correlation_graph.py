"""Build a bounded, evidence-linked identity graph for investigations."""

from __future__ import annotations

from typing import Any

_IDENTITY_FIELDS = (
    ("event_id", "event_id", "Event ID"),
    ("provider_delivery_id", "provider_delivery_id", "Provider delivery ID"),
    ("request_id", "request_id", "Request ID"),
    ("trace_id", "trace_id", "Trace ID"),
    ("run_id", "local_run_id", "Local run ID"),
)
_MAX_NODES = 250
_MAX_EDGES = 400
_MAX_EVIDENCE_REFS = 100


def _safe_identifier(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or len(value) > 256 or any(ord(char) < 32 for char in value):
        return None
    return value


def _match_status(kind: str, value: str, event_id: str, filters: dict[str, Any]) -> str:
    if kind == "event_id":
        return "exact" if value == event_id else "mismatch"
    filter_key = {
        "provider_delivery_id": "provider_delivery_id",
        "request_id": "request_id",
    }.get(kind)
    if filter_key is not None:
        expected = _safe_identifier(filters.get(filter_key))
        if expected is not None:
            return "exact" if value == expected else "mismatch"
    return "related_unverified"


def build_correlation_graph(
    *,
    event_id: str,
    timeline: list[dict[str, Any]],
    identity_filters: dict[str, Any] | None = None,
    receiver_source_reports: list[dict[str, Any]] | None = None,
    provider_evidence: dict[str, Any] | None = None,
    local_history: dict[str, Any] | None = None,
    timeline_truncated: bool = False,
) -> dict[str, Any]:
    """Build identity links only when identifiers occur in the same source record.

    Edges mean "observed together", never causation. The requested event ID is
    the investigation anchor; missing identities are omitted, not synthesized.
    """
    anchor = _safe_identifier(event_id)
    if anchor is None:
        return {
            "nodes": [],
            "edges": [],
            "status": "insufficient_evidence",
            "limitations": ["A valid event ID is required to build identity links."],
            "truncated": False,
        }

    filters = identity_filters if isinstance(identity_filters, dict) else {}
    source_reports = receiver_source_reports if isinstance(receiver_source_reports, list) else []
    provider = provider_evidence if isinstance(provider_evidence, dict) else {}
    history = local_history if isinstance(local_history, dict) else {}

    completeness: dict[str, bool | None] = {}
    for report in source_reports:
        if isinstance(report, dict) and isinstance(report.get("source"), str):
            completeness[report["source"]] = report.get("complete") is True
    provider_source = provider.get("source")
    if isinstance(provider_source, str):
        completeness[provider_source] = provider.get("complete") is True
    completeness["hookstorm_local_history"] = not (
        history.get("lookback_may_be_incomplete") is True
        or bool(history.get("warnings"))
    )

    nodes: dict[tuple[str, str], dict[str, Any]] = {}
    edges: dict[tuple[str, str], dict[str, Any]] = {}
    missing_identity_records = 0
    truncated = timeline_truncated is True

    for index, record in enumerate(timeline[:400]):
        if not isinstance(record, dict):
            continue
        source = record.get("source") if isinstance(record.get("source"), str) else "unknown_source"
        timestamp = record.get("timestamp") if isinstance(record.get("timestamp"), str) else None
        row_nodes: list[tuple[str, str]] = []
        row_event_id = _safe_identifier(record.get("event_id"))
        for field, kind, label in _IDENTITY_FIELDS:
            value = _safe_identifier(record.get(field))
            if value is None:
                continue
            key = (kind, value)
            status = (
                "exact"
                if kind == "local_run_id"
                and row_event_id == anchor
                and source == "hookstorm_local_history"
                else _match_status(kind, value, anchor, filters)
            )
            node = nodes.setdefault(
                key,
                {
                    "id": f"{kind}:{value}",
                    "type": kind,
                    "label": label,
                    "value": value,
                    "identity_match": status,
                    "evidence_refs": [],
                    "sources": [],
                    "timestamps": [],
                    "complete": completeness.get(source),
                },
            )
            if status == "mismatch":
                node["identity_match"] = "mismatch"
            elif status == "exact" and node["identity_match"] != "mismatch":
                node["identity_match"] = "exact"
            evidence_ref = f"timeline[{index}]"
            if evidence_ref not in node["evidence_refs"] and len(node["evidence_refs"]) < _MAX_EVIDENCE_REFS:
                node["evidence_refs"].append(evidence_ref)
            if source not in node["sources"] and len(node["sources"]) < 20:
                node["sources"].append(source)
            if timestamp and timestamp not in node["timestamps"] and len(node["timestamps"]) < 20:
                node["timestamps"].append(timestamp)
            if completeness.get(source) is False:
                node["complete"] = False
            row_nodes.append(key)

        if not row_nodes:
            missing_identity_records += 1
        for left_index, left in enumerate(row_nodes):
            for right in row_nodes[left_index + 1:]:
                ordered = tuple(sorted((left, right)))
                edge = edges.setdefault(
                    ordered,
                    {
                        "from": f"{ordered[0][0]}:{ordered[0][1]}",
                        "to": f"{ordered[1][0]}:{ordered[1][1]}",
                        "relation": "co_observed",
                        "match_status": "related_unverified",
                        "evidence_refs": [],
                        "sources": [],
                        "timestamps": [],
                    },
                )
                statuses = {nodes[left]["identity_match"], nodes[right]["identity_match"]}
                if "mismatch" in statuses:
                    edge["match_status"] = "mismatch"
                elif statuses == {"exact"}:
                    edge["match_status"] = "exact"
                evidence_ref = f"timeline[{index}]"
                if evidence_ref not in edge["evidence_refs"] and len(edge["evidence_refs"]) < _MAX_EVIDENCE_REFS:
                    edge["evidence_refs"].append(evidence_ref)
                if source not in edge["sources"] and len(edge["sources"]) < 20:
                    edge["sources"].append(source)
                if timestamp and timestamp not in edge["timestamps"] and len(edge["timestamps"]) < 20:
                    edge["timestamps"].append(timestamp)

    for edge_key, edge in edges.items():
        final_statuses = {
            nodes[edge_key[0]]["identity_match"],
            nodes[edge_key[1]]["identity_match"],
        }
        edge["match_status"] = (
            "mismatch"
            if "mismatch" in final_statuses
            else "exact"
            if final_statuses == {"exact"}
            else "related_unverified"
        )

    node_values = list(nodes.values())[:_MAX_NODES]
    edge_values = list(edges.values())[:_MAX_EDGES]
    if len(nodes) > _MAX_NODES or len(edges) > _MAX_EDGES or len(timeline) > 400:
        truncated = True

    statuses = {node["identity_match"] for node in node_values}
    if not node_values:
        status = "insufficient_evidence"
    elif "mismatch" in statuses:
        status = "conflicting"
    elif any(edge["match_status"] == "exact" for edge in edge_values):
        status = "consistent"
    else:
        status = "incomplete"

    limitations = [
        "Edges mean identifiers were observed in the same source record; they do not prove causation."
    ]
    if missing_identity_records:
        limitations.append(f"{missing_identity_records} timeline record(s) had no supported identity fields.")
    if any(node["identity_match"] == "related_unverified" for node in node_values):
        limitations.append("Some identifiers are related observations without an exact identity match.")
    if truncated:
        limitations.append("The correlation graph is bounded; additional evidence may be omitted.")
    if history.get("lookback_may_be_incomplete") is True:
        limitations.append("Local run history may be incomplete because the configured lookback limit was reached.")
    if provider and provider.get("complete") is not True:
        limitations.append("Provider evidence is incomplete or was not confirmed complete.")

    return {
        "status": status,
        "anchor_event_id": anchor,
        "nodes": node_values,
        "edges": edge_values,
        "node_count": len(node_values),
        "edge_count": len(edge_values),
        "truncated": truncated,
        "limitations": limitations[:20],
        "read_only": True,
    }
