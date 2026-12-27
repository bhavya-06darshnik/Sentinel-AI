"""Seeds a pre-computed demo investigation on startup when the database is empty.

Allows public visitors to explore a full traceable report, clickable citations,
Evidence Drawer, and DeepEval scorecard with zero LLM API calls.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.db import repository as repo
from app.db.models import AuditResult, EvidenceRecord, InvestigationPlan
from app.graph.audit import audit_report_citations

_SEED_PATH = Path(__file__).with_name("demo_seed.json")


async def seed_demo_if_empty() -> bool:
    if not _SEED_PATH.exists():
        return False
    existing = await repo.list_investigations(limit=1)
    if existing:
        return False

    bundle = json.loads(_SEED_PATH.read_text(encoding="utf-8"))
    inv_id = bundle.get("id", "inv_demo_solar_wind")
    await repo.create_investigation(
        question=bundle["question"],
        config=bundle.get("config") or {"demo": True, "enabled_sources": ["web", "academic"]},
        investigation_id=inv_id,
        session_id="demo",
    )

    if bundle.get("plan"):
        plan = InvestigationPlan.model_validate(bundle["plan"])
        await repo.replace_sub_questions(inv_id, plan)
        await repo.update_investigation(inv_id, plan=plan)

    evidence = [EvidenceRecord.model_validate(e) for e in (bundle.get("evidence") or [])]
    if evidence:
        await repo.replace_evidence(inv_id, evidence)

    report_md = bundle.get("report_markdown") or ""
    audit: AuditResult = audit_report_citations(report_md, evidence)
    await repo.update_investigation(
        inv_id,
        status="completed",
        report_markdown=report_md,
        audit=audit,
        iteration_count=int(bundle.get("iteration_count", 1)),
        completed=True,
    )

    for ev in bundle.get("trace_events") or []:
        await repo.append_trace_event(
            inv_id,
            ev.get("node", "workflow"),
            ev.get("event_type", "status"),
            ev.get("message", ""),
            ev.get("payload") or {},
        )

    eval_data = bundle.get("latest_eval")
    if eval_data and eval_data.get("metrics"):
        await repo.save_eval_run(
            investigation_id=inv_id,
            judge_model=eval_data.get("judge_model", "openai/gpt-oss-20b"),
            provider=eval_data.get("provider", "demo"),
            overall_score=eval_data.get("overall_score"),
            status=eval_data.get("status", "completed"),
            duration_ms=int(eval_data.get("duration_ms", 0)),
            metrics=eval_data["metrics"],
        )
    return True
