"""LangGraph StateGraph assembly with AsyncSqliteSaver persistence."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.graph.nodes import EventCallback, make_nodes
from app.graph.state import InvestigationState


def _route_after_analysis(state: InvestigationState) -> str:
    return "followup_planner" if state.get("should_followup") else "report_synthesizer"


def _route_after_followup(state: InvestigationState) -> str:
    return "evidence_gatherer" if state.get("pending_tasks") else "report_synthesizer"


def build_investigation_graph(
    emit: EventCallback,
    checkpointer: Any = None,
    *,
    llm_factory: Callable[[str], Any] | None = None,
):
    """Compile the full multi-agent Investigation StateGraph."""
    nodes = make_nodes(emit, llm_factory=llm_factory)

    workflow = StateGraph(InvestigationState)
    workflow.add_node("intake_planner", nodes["intake_planner"])
    workflow.add_node("human_review", nodes["human_review"])
    workflow.add_node("evidence_gatherer", nodes["evidence_gatherer"])
    workflow.add_node("evidence_normalizer", nodes["evidence_normalizer"])
    workflow.add_node("investigator_analyst", nodes["investigator_analyst"])
    workflow.add_node("followup_planner", nodes["followup_planner"])
    workflow.add_node("report_synthesizer", nodes["report_synthesizer"])
    workflow.add_node("citation_auditor", nodes["citation_auditor"])

    workflow.add_edge(START, "intake_planner")
    workflow.add_edge("intake_planner", "human_review")
    workflow.add_edge("human_review", "evidence_gatherer")
    workflow.add_edge("evidence_gatherer", "evidence_normalizer")
    workflow.add_edge("evidence_normalizer", "investigator_analyst")
    workflow.add_conditional_edges(
        "investigator_analyst",
        _route_after_analysis,
        {
            "followup_planner": "followup_planner",
            "report_synthesizer": "report_synthesizer",
        },
    )
    workflow.add_conditional_edges(
        "followup_planner",
        _route_after_followup,
        {
            "evidence_gatherer": "evidence_gatherer",
            "report_synthesizer": "report_synthesizer",
        },
    )
    workflow.add_edge("report_synthesizer", "citation_auditor")
    workflow.add_edge("citation_auditor", END)

    return workflow.compile(checkpointer=checkpointer)
