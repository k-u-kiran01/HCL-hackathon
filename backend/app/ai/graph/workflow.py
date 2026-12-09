from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from app.ai.graph.checkpointer import get_checkpointer
from app.ai.graph.nodes import InvestigationGraphNodes
from app.ai.graph.state import InvestigationState


def build_investigation_graph(
    nodes: InvestigationGraphNodes,
    *,
    checkpointer: Any | None = None,
) -> Any:
    """Build and compile the acyclic LangGraph multi-agent investigation DAG."""
    builder = StateGraph(InvestigationState)

    builder.add_node("load_context", nodes.load_context)
    builder.add_node("route_specialists", nodes.route_specialists)
    builder.add_node("monitoring_node", nodes.monitoring_node)
    builder.add_node("log_analysis_node", nodes.log_analysis_node)
    builder.add_node("security_node", nodes.security_node)
    builder.add_node("knowledge_retrieval_node", nodes.knowledge_retrieval_node)
    builder.add_node("aggregate_and_validate_evidence", nodes.aggregate_and_validate_evidence)
    builder.add_node("detect_contradictions", nodes.detect_contradictions)
    builder.add_node("generate_ranked_rca", nodes.generate_ranked_rca)
    builder.add_node("persist_and_emit", nodes.persist_and_emit)

    builder.add_edge(START, "load_context")
    builder.add_edge("load_context", "route_specialists")
    builder.add_conditional_edges(
        "route_specialists",
        nodes.fan_out_specialists,
        [
            "monitoring_node",
            "log_analysis_node",
            "security_node",
            "knowledge_retrieval_node",
        ],
    )

    builder.add_edge("monitoring_node", "aggregate_and_validate_evidence")
    builder.add_edge("log_analysis_node", "aggregate_and_validate_evidence")
    builder.add_edge("security_node", "aggregate_and_validate_evidence")
    builder.add_edge("knowledge_retrieval_node", "aggregate_and_validate_evidence")

    builder.add_edge("aggregate_and_validate_evidence", "detect_contradictions")
    builder.add_edge("detect_contradictions", "generate_ranked_rca")
    builder.add_edge("generate_ranked_rca", "persist_and_emit")
    builder.add_edge("persist_and_emit", END)

    active_checkpointer = checkpointer if checkpointer is not None else get_checkpointer()
    return builder.compile(checkpointer=active_checkpointer)
