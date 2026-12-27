"""End-to-end LangGraph workflow smoke test using deterministic fake LLM and mocked evidence."""

from __future__ import annotations

import json

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from app.db import repository as repo
from app.db.models import EvidenceRecord
from app.graph.workflow import build_investigation_graph


def _fake_llm_sequence(responses: list[str]) -> GenericFakeChatModel:
    return GenericFakeChatModel(messages=iter([AIMessage(content=r) for r in responses]))


async def test_graph_end_to_end_with_hitl_and_audit(temp_data_dir, monkeypatch):
    async def fake_execute_source_task(**kwargs):
        return [
            EvidenceRecord(
                sub_question_code=kwargs["sub_question_code"],
                source_type="academic",
                source_name="arXiv",
                title="Mock Paper on Solar vs Wind",
                url="https://arxiv.org/abs/2501.00001",
                snippet="Offshore wind has higher capacity factor (45%) than utility solar PV (22%).",
                full_excerpt="Offshore wind has higher capacity factor (45%) than utility solar PV (22%), with lifecycle emissions around 12 vs 41 gCO2e/kWh.",
                content_hash="mockhash000001",
                credibility_tier="high",
                relevance_score=0.9,
            )
        ]

    monkeypatch.setattr("app.graph.nodes.execute_source_task", fake_execute_source_task)

    plan_json = json.dumps(
        {
            "core_question": "Compare solar PV vs offshore wind",
            "scope_summary": "Compare emissions and capacity factor.",
            "key_entities": ["Solar PV", "Offshore Wind"],
            "sub_questions": [
                {
                    "code": "SQ-1",
                    "question": "How do capacity factors compare?",
                    "hypothesis": "Offshore wind generally exceeds solar PV.",
                    "target_sources": ["academic"],
                    "search_queries": ["solar vs offshore wind capacity factor"],
                }
            ],
        }
    )
    analysis_json = json.dumps(
        {
            "sub_question_assessments": [
                {
                    "code": "SQ-1",
                    "status": "answered",
                    "synthesis": "Offshore wind shows higher capacity factor.",
                    "confidence": 0.85,
                    "supporting_evidence_ids": ["E-001"],
                    "contradicting_evidence_ids": [],
                }
            ],
            "corroborations": [],
            "contradictions": [],
            "gaps": [],
            "claims": [
                {
                    "id": "C-001",
                    "sub_question_code": "SQ-1",
                    "statement": "Offshore wind averages a 45% capacity factor vs 22% for utility solar.",
                    "status": "supported",
                    "confidence": 0.85,
                    "supporting_evidence_ids": ["E-001"],
                    "contradicting_evidence_ids": [],
                    "rationale": "Directly stated in E-001.",
                }
            ],
            "needs_followup": False,
            "followup_rationale": "",
        }
    )
    report_md = (
        "## Executive Summary\n"
        "Offshore wind achieves higher capacity factors (45%) and lower lifecycle emissions (12 gCO2e/kWh) "
        "compared to utility-scale solar PV (22%, 41 gCO2e/kWh) [E-001].\n"
    )

    llm = _fake_llm_sequence([plan_json, analysis_json, report_md])
    events = []

    async def emit(inv_id, node, event_type, message, payload):
        events.append((node, event_type, message))

    inv = await repo.create_investigation("Compare solar PV vs offshore wind", {"review_plan": True})
    cp_path = temp_data_dir / "test_checkpoints.db"

    async with AsyncSqliteSaver.from_conn_string(str(cp_path)) as cp:
        graph = build_investigation_graph(emit, checkpointer=cp, llm_factory=lambda _role: llm)
        cfg = {"configurable": {"thread_id": inv["id"]}}

        # Run until HITL interrupt
        await graph.ainvoke(
            {
                "investigation_id": inv["id"],
                "question": "Compare solar PV vs offshore wind",
                "enabled_sources": ["academic"],
                "max_iterations": 1,
                "review_plan": True,
                "raw_evidence": [],
                "evidence_ledger": [],
                "iteration": 0,
            },
            config=cfg,
        )
        paused = await repo.get_investigation_detail(inv["id"])
        assert paused is not None and paused["status"] == "awaiting_plan_review"

        # Resume with approved plan
        await graph.ainvoke(Command(resume=paused["plan"]), config=cfg)

    done = await repo.get_investigation_detail(inv["id"])
    assert done is not None
    assert done["status"] == "completed"
    assert len(done["evidence"]) == 1
    assert done["evidence"][0]["id"] == "E-001"
    assert len(done["claims"]) == 1
    assert done["audit"]["passed"] is True
    assert "[E-001]" in done["report_markdown"]
