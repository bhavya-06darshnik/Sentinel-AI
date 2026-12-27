"""LangGraph node implementations for the Agentic Investigation Engine."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import interrupt

from app.config import get_settings
from app.db import repository as repo
from app.db.models import (
    AnalystOutput,
    ClaimItem,
    EvidenceRecord,
    FollowUpPlan,
    InvestigationPlan,
    SourceType,
    SubQuestionPlan,
)
from app.graph.audit import audit_report_citations
from app.graph.prompts import (
    ANALYST_SYSTEM,
    FOLLOWUP_SYSTEM,
    PLANNER_SYSTEM,
    SYNTHESIZER_SYSTEM,
)
from app.graph.state import InvestigationState
from app.llm.factory import get_chat_model
from app.llm.structured import invoke_structured, strip_thinking_tags
from app.tools.registry import execute_source_task
from app.tools.sql_sandbox import describe_available_datasets

EventCallback = Callable[[str, str, str, dict[str, Any]], Awaitable[None]]


_TIER_PRIORITY = {"high": 3, "dataset": 3, "medium": 2, "low": 1}


def _format_evidence_for_prompt(
    ledger: list[EvidenceRecord], max_items: int = 16, max_excerpt_chars: int = 420
) -> str:
    if not ledger:
        return "(No evidence gathered yet.)"
    ranked = sorted(
        ledger,
        key=lambda e: (_TIER_PRIORITY.get(e.credibility_tier, 0), e.relevance_score),
        reverse=True,
    )
    lines: list[str] = []
    for ev in ranked[:max_items]:
        loc = ev.url or ev.source_name
        excerpt = (ev.full_excerpt or ev.snippet)[:max_excerpt_chars].replace("\n", " ")
        lines.append(
            f"[{ev.id}] ({ev.source_type} | {ev.source_name} | tier={ev.credibility_tier} | SQ={ev.sub_question_code})\n"
            f"  Title: {ev.title}\n"
            f"  Source: {loc}\n"
            f"  Excerpt: {excerpt}"
        )
    return "\n\n".join(lines)


def _plan_to_tasks(
    plan: InvestigationPlan, enabled_sources: list[SourceType]
) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    allowed = set(enabled_sources)
    for sq in plan.sub_questions:
        sources = [s for s in sq.target_sources if s in allowed] or list(enabled_sources)[:2]
        queries = [q.strip() for q in sq.search_queries if q.strip()] or [sq.question]
        for s in sources:
            q = queries[0] if s != "web" else queries[0]
            key = (sq.code, s, q.lower())
            if key not in seen:
                seen.add(key)
                tasks.append(
                    {
                        "sub_question_code": sq.code,
                        "source_type": s,
                        "query": q,
                    }
                )
            if s == "web" and len(queries) > 1:
                q2 = queries[1]
                key2 = (sq.code, s, q2.lower())
                if key2 not in seen:
                    seen.add(key2)
                    tasks.append(
                        {"sub_question_code": sq.code, "source_type": s, "query": q2}
                    )
    return tasks


def make_nodes(
    emit: EventCallback,
    *,
    llm_factory: Callable[[str], Any] | None = None,
):
    """Build LangGraph node callables bound to an event emitter and optional LLM factory (for testing)."""

    def _get_llm(role: str):
        if llm_factory is not None:
            return llm_factory(role)
        return get_chat_model(role=role, temperature=0.0)  # type: ignore[arg-type]

    async def intake_planner(state: InvestigationState) -> dict[str, Any]:
        inv_id = state["investigation_id"]
        question = state["question"]
        enabled = state.get("enabled_sources") or ["web", "academic"]
        settings = get_settings()

        # Filter out local_doc/sql if no docs/datasets exist in DB to avoid wasted tasks
        effective_sources: list[SourceType] = []
        for s in enabled:
            if s == "local_doc":
                docs = await repo.list_documents()
                if state.get("selected_doc_ids") or docs:
                    effective_sources.append(s)
            elif s == "sql":
                ds = await describe_available_datasets(state.get("selected_dataset_ids") or None)
                if ds:
                    effective_sources.append(s)
            else:
                effective_sources.append(s)
        if not effective_sources:
            effective_sources = ["web", "academic"]

        await emit(inv_id, "intake_planner", "node_start", "Decomposing question into sub-questions and source plan…", {"sources": effective_sources})

        llm = _get_llm("investigator")
        try:
            plan = await invoke_structured(
                llm,
                InvestigationPlan,
                [
                    SystemMessage(
                        content=PLANNER_SYSTEM.format(
                            max_sqs=settings.max_sub_questions,
                            enabled_sources=", ".join(effective_sources),
                        )
                    ),
                    HumanMessage(content=f"Investigation Question:\n{question}"),
                ],
            )
        except Exception as exc:
            await emit(inv_id, "intake_planner", "warning", f"Structured planner fallback used ({exc}).", {})
            plan = InvestigationPlan(
                core_question=question,
                scope_summary="Single-angle fallback plan due to planner schema error.",
                sub_questions=[
                    SubQuestionPlan(
                        code="SQ-1",
                        question=question,
                        hypothesis="Gather primary facts and cross-check independent sources.",
                        target_sources=effective_sources,
                        search_queries=[question],
                    )
                ],
            )

        # Normalize codes & clamp count
        plan.core_question = plan.core_question or question
        plan.sub_questions = plan.sub_questions[: settings.max_sub_questions]
        if not plan.sub_questions:
            plan.sub_questions = [
                SubQuestionPlan(
                    code="SQ-1",
                    question=question,
                    target_sources=effective_sources,
                    search_queries=[question],
                )
            ]
        for idx, sq in enumerate(plan.sub_questions, start=1):
            sq.code = f"SQ-{idx}"
            sq.target_sources = [s for s in sq.target_sources if s in effective_sources] or effective_sources

        await repo.update_investigation(inv_id, status="running", plan=plan)
        await repo.replace_sub_questions(inv_id, plan)

        tasks = _plan_to_tasks(plan, effective_sources)
        await emit(
            inv_id,
            "intake_planner",
            "node_end",
            f"Created plan with {len(plan.sub_questions)} sub-question(s) and {len(tasks)} retrieval task(s).",
            {"sub_questions": [sq.model_dump() for sq in plan.sub_questions], "task_count": len(tasks)},
        )
        return {
            "enabled_sources": effective_sources,
            "plan": plan.model_dump(),
            "pending_tasks": tasks,
            "iteration": 0,
        }

    async def human_review(state: InvestigationState) -> dict[str, Any]:
        inv_id = state["investigation_id"]
        if not state.get("review_plan"):
            return {}

        await repo.update_investigation(inv_id, status="awaiting_plan_review")
        await emit(
            inv_id,
            "human_review",
            "status",
            "Paused for plan review. Approve or edit sub-questions to continue.",
            {"status": "awaiting_plan_review", "plan": state.get("plan")},
        )
        # LangGraph interrupt suspends execution until resumed with Command(resume=edited_plan)
        resumed = interrupt({"plan": state.get("plan")})

        if isinstance(resumed, dict):
            edited_plan = InvestigationPlan.model_validate(resumed)
        else:
            edited_plan = InvestigationPlan.model_validate(state["plan"])

        await repo.update_investigation(inv_id, status="running", plan=edited_plan)
        await repo.replace_sub_questions(inv_id, edited_plan)
        tasks = _plan_to_tasks(edited_plan, state.get("enabled_sources") or ["web", "academic"])
        await emit(
            inv_id,
            "human_review",
            "node_end",
            f"Plan approved with {len(edited_plan.sub_questions)} sub-question(s).",
            {"task_count": len(tasks)},
        )
        return {"plan": edited_plan.model_dump(), "pending_tasks": tasks}

    async def evidence_gatherer(state: InvestigationState) -> dict[str, Any]:
        inv_id = state["investigation_id"]
        tasks = state.get("pending_tasks") or []
        iteration = int(state.get("iteration", 0)) + 1

        await emit(
            inv_id,
            "evidence_gatherer",
            "node_start",
            f"Gathering evidence (round {iteration}): {len(tasks)} parallel task(s)…",
            {"iteration": iteration, "tasks": tasks},
        )

        sql_llm = _get_llm("fast") if any(t["source_type"] == "sql" for t in tasks) else None

        async def _run_one(task: dict[str, Any]) -> list[dict[str, Any]]:
            st: SourceType = task["source_type"]
            q = task["query"]
            sq = task["sub_question_code"]
            await emit(
                inv_id,
                "evidence_gatherer",
                "tool_call",
                f"[{sq}] Querying {st}: {q[:120]}",
                {"source_type": st, "sub_question_code": sq, "query": q},
            )
            try:
                recs = await execute_source_task(
                    source_type=st,
                    query=q,
                    sub_question_code=sq,
                    selected_doc_ids=state.get("selected_doc_ids") or None,
                    selected_dataset_ids=state.get("selected_dataset_ids") or None,
                    llm=sql_llm if st == "sql" else None,
                )
                return [r.model_dump() for r in recs]
            except Exception as exc:
                await emit(
                    inv_id,
                    "evidence_gatherer",
                    "warning",
                    f"[{sq}] {st} task failed: {exc}",
                    {"source_type": st, "query": q},
                )
                return []

        sem = asyncio.Semaphore(6)

        async def _guarded(t: dict[str, Any]) -> list[dict[str, Any]]:
            async with sem:
                return await _run_one(t)

        batches = await asyncio.gather(*(_guarded(t) for t in tasks))
        collected = [item for batch in batches for item in batch]

        await emit(
            inv_id,
            "evidence_gatherer",
            "node_end",
            f"Round {iteration} collected {len(collected)} raw evidence item(s).",
            {"iteration": iteration, "raw_count": len(collected)},
        )
        return {"raw_evidence": collected, "iteration": iteration}

    async def evidence_normalizer(state: InvestigationState) -> dict[str, Any]:
        inv_id = state["investigation_id"]
        raw_items = state.get("raw_evidence") or []

        # Preserve existing IDs and deduplicate by content_hash or canonical URL
        seen_hashes: set[str] = set()
        seen_urls: set[str] = set()
        ledger: list[EvidenceRecord] = []

        for raw in raw_items:
            try:
                ev = EvidenceRecord.model_validate(raw)
            except Exception:
                continue
            if ev.content_hash in seen_hashes:
                continue
            if ev.url and ev.url.rstrip("/").lower() in seen_urls:
                continue
            seen_hashes.add(ev.content_hash)
            if ev.url:
                seen_urls.add(ev.url.rstrip("/").lower())
            ev.id = f"E-{len(ledger) + 1:03d}"
            ledger.append(ev)

        await repo.replace_evidence(inv_id, ledger)
        await repo.update_investigation(inv_id, iteration_count=int(state.get("iteration", 1)))
        await emit(
            inv_id,
            "evidence_normalizer",
            "evidence_added",
            f"Evidence Ledger updated: {len(ledger)} unique item(s) indexed (from {len(raw_items)} raw).",
            {
                "unique_count": len(ledger),
                "by_source": _count_by(ledger, "source_type"),
            },
        )
        return {"evidence_ledger": [e.model_dump() for e in ledger]}

    async def investigator_analyst(state: InvestigationState) -> dict[str, Any]:
        inv_id = state["investigation_id"]
        question = state["question"]
        plan = InvestigationPlan.model_validate(state.get("plan") or {"core_question": question})
        ledger = [EvidenceRecord.model_validate(e) for e in (state.get("evidence_ledger") or [])]

        await emit(
            inv_id,
            "investigator_analyst",
            "node_start",
            f"Cross-examining {len(ledger)} evidence item(s) for corroborations, contradictions & gaps…",
            {},
        )

        llm = _get_llm("investigator")
        evidence_block = _format_evidence_for_prompt(ledger)
        plan_block = "\n".join(
            f"- {sq.code}: {sq.question} (hypothesis: {sq.hypothesis})"
            for sq in plan.sub_questions
        )
        try:
            analysis = await invoke_structured(
                llm,
                AnalystOutput,
                [
                    SystemMessage(content=ANALYST_SYSTEM),
                    HumanMessage(
                        content=(
                            f"Core Question: {question}\n\n"
                            f"Sub-Questions:\n{plan_block}\n\n"
                            f"Evidence Ledger:\n{evidence_block}"
                        )
                    ),
                ],
            )
        except Exception as exc:
            await emit(inv_id, "investigator_analyst", "warning", f"Analyst fallback used ({exc}).", {})
            analysis = AnalystOutput(
                needs_followup=False,
                followup_rationale="Fallback analysis due to structured parsing error.",
            )

        # Normalize claim IDs & filter hallucinated evidence IDs
        valid_ids = {e.id for e in ledger}
        normalized_claims: list[ClaimItem] = []
        for idx, c in enumerate(analysis.claims, start=1):
            c.id = f"C-{idx:03d}"
            c.supporting_evidence_ids = [i for i in c.supporting_evidence_ids if i in valid_ids]
            c.contradicting_evidence_ids = [i for i in c.contradicting_evidence_ids if i in valid_ids]
            normalized_claims.append(c)
        analysis.claims = normalized_claims

        assess_map = {a.code: a.model_dump() for a in analysis.sub_question_assessments}
        await repo.replace_sub_questions(inv_id, plan, assess_map)
        await repo.replace_claims(inv_id, analysis.claims)
        await repo.update_investigation(inv_id, analysis=analysis)

        high_gaps = [g for g in analysis.gaps if g.priority == "high"]
        iteration = int(state.get("iteration", 1))
        max_iters = int(state.get("max_iterations", get_settings().max_iterations))
        should_followup = (
            iteration < max_iters
            and (analysis.needs_followup or bool(high_gaps) or len(ledger) < 3)
        )

        if analysis.contradictions:
            await emit(
                inv_id,
                "investigator_analyst",
                "gap_detected",
                f"Detected {len(analysis.contradictions)} contradiction(s) and {len(analysis.gaps)} gap(s).",
                {
                    "contradictions": [c.model_dump() for c in analysis.contradictions],
                    "gaps": [g.model_dump() for g in analysis.gaps],
                },
            )
        await emit(
            inv_id,
            "investigator_analyst",
            "node_end",
            f"Extracted {len(analysis.claims)} claim(s). Follow-up needed: {'yes' if should_followup else 'no'}.",
            {"claims": len(analysis.claims), "should_followup": should_followup},
        )
        return {"analysis": analysis.model_dump(), "should_followup": should_followup}

    async def followup_planner(state: InvestigationState) -> dict[str, Any]:
        inv_id = state["investigation_id"]
        enabled = state.get("enabled_sources") or ["web", "academic"]
        analysis = AnalystOutput.model_validate(state.get("analysis") or {})

        await emit(inv_id, "followup_planner", "node_start", "Designing targeted follow-up queries to close gaps…", {})
        llm = _get_llm("fast")
        gaps_txt = "\n".join(
            f"- [{g.sub_question_code}] ({g.priority}) {g.description}" for g in analysis.gaps
        ) or "(No explicit gaps listed; broaden coverage.)"
        contra_txt = "\n".join(
            f"- ({c.severity}) {c.topic}: {c.description}" for c in analysis.contradictions
        ) or "(None)"

        try:
            fplan = await invoke_structured(
                llm,
                FollowUpPlan,
                [
                    SystemMessage(
                        content=FOLLOWUP_SYSTEM.format(enabled_sources=", ".join(enabled))
                    ),
                    HumanMessage(
                        content=(
                            f"Core Question: {state['question']}\n\n"
                            f"Gaps:\n{gaps_txt}\n\n"
                            f"Contradictions:\n{contra_txt}"
                        )
                    ),
                ],
            )
        except Exception:
            fplan = FollowUpPlan(stop_reason="Follow-up planning failed; proceeding to synthesis.")

        tasks = [
            {
                "sub_question_code": t.sub_question_code,
                "source_type": t.source_type if t.source_type in enabled else enabled[0],
                "query": t.query,
            }
            for t in fplan.tasks[:5]
            if t.query.strip()
        ]
        if not tasks:
            await emit(inv_id, "followup_planner", "node_end", f"No follow-up tasks generated ({fplan.stop_reason}). Proceeding to synthesis.", {})
            return {"pending_tasks": [], "should_followup": False}

        await emit(inv_id, "followup_planner", "node_end", f"Queued {len(tasks)} follow-up retrieval task(s).", {"tasks": tasks})
        return {"pending_tasks": tasks, "should_followup": True}

    async def report_synthesizer(state: InvestigationState) -> dict[str, Any]:
        inv_id = state["investigation_id"]
        question = state["question"]
        plan = InvestigationPlan.model_validate(state.get("plan") or {"core_question": question})
        ledger = [EvidenceRecord.model_validate(e) for e in (state.get("evidence_ledger") or [])]
        analysis = AnalystOutput.model_validate(state.get("analysis") or {})

        await emit(inv_id, "report_synthesizer", "node_start", "Synthesizing traceable report with inline [E-xxx] citations…", {})

        llm = _get_llm("investigator")
        evidence_block = _format_evidence_for_prompt(ledger, max_items=18, max_excerpt_chars=450)
        claims_block = "\n".join(
            f"- {c.id} [{c.status}, conf={c.confidence:.2f}] {c.statement} "
            f"(support={c.supporting_evidence_ids}, contra={c.contradicting_evidence_ids})"
            for c in analysis.claims
        ) or "(No pre-extracted claims.)"
        contra_block = "\n".join(
            f"- [{c.severity}] {c.topic}: {c.description} {c.evidence_ids}"
            for c in analysis.contradictions
        ) or "(None identified.)"
        gaps_block = "\n".join(
            f"- [{g.sub_question_code}/{g.priority}] {g.description}" for g in analysis.gaps
        ) or "(None identified.)"
        plan_block = "\n".join(f"- {sq.code}: {sq.question}" for sq in plan.sub_questions)

        resp = await llm.ainvoke(
            [
                SystemMessage(content=SYNTHESIZER_SYSTEM),
                HumanMessage(
                    content=(
                        f"# Investigation Question\n{question}\n\n"
                        f"## Sub-Questions\n{plan_block}\n\n"
                        f"## Extracted Claims\n{claims_block}\n\n"
                        f"## Contradictions\n{contra_block}\n\n"
                        f"## Gaps\n{gaps_block}\n\n"
                        f"## Evidence Ledger\n{evidence_block}\n\n"
                        "Write the complete investigation report in Markdown now."
                    )
                ),
            ]
        )
        raw_report = resp.content if isinstance(resp.content, str) else str(resp.content)
        report_md = strip_thinking_tags(raw_report)
        # Normalize Unicode dashes (e.g. U+2011) inside [E‑001] citations to ASCII '-'.
        import re as _re

        report_md = _re.sub(
            r"\[E[\u2010-\u2015\u2212](\d{3,})\]",
            r"[E-\1]",
            report_md,
        )

        # Append deterministic Evidence Ledger Appendix so provenance is always complete
        appendix_lines = [
            "",
            "---",
            "## Evidence Ledger Appendix",
            "",
            "| ID | Source Type | Source | Title | Tier | SQ | Hash |",
            "|---|---|---|---|---|---|---|",
        ]
        for ev in ledger:
            title_clean = ev.title.replace("|", " ")[:75]
            source_cell = f"[{ev.source_name}]({ev.url})" if ev.url else ev.source_name
            appendix_lines.append(
                f"| `{ev.id}` | `{ev.source_type}` | {source_cell} | {title_clean} | `{ev.credibility_tier}` | `{ev.sub_question_code}` | `{ev.content_hash[:10]}` |"
            )
        full_report = report_md.rstrip() + "\n" + "\n".join(appendix_lines) + "\n"

        await emit(inv_id, "report_synthesizer", "node_end", f"Report drafted ({len(full_report)} chars).", {})
        return {"report_markdown": full_report}

    async def citation_auditor(state: InvestigationState) -> dict[str, Any]:
        inv_id = state["investigation_id"]
        ledger = [EvidenceRecord.model_validate(e) for e in (state.get("evidence_ledger") or [])]
        report_md = state.get("report_markdown") or ""

        await emit(inv_id, "citation_auditor", "node_start", "Auditing inline [E-xxx] citations and source diversity…", {})
        audit = audit_report_citations(report_md, ledger)

        await repo.update_investigation(
            inv_id,
            status="completed",
            report_markdown=report_md,
            audit=audit,
            completed=True,
        )
        await emit(
            inv_id,
            "citation_auditor",
            "node_end",
            f"Audit {'PASSED' if audit.passed else 'FLAGGED'}: {len(audit.cited_evidence_ids)}/{audit.total_evidence} cited, "
            f"{len(audit.broken_citation_ids)} broken IDs, coverage {audit.citation_coverage:.0%}.",
            audit.model_dump(),
        )
        await emit(inv_id, "workflow", "status", "Investigation completed.", {"status": "completed"})
        return {"audit_report": audit.model_dump()}

    return {
        "intake_planner": intake_planner,
        "human_review": human_review,
        "evidence_gatherer": evidence_gatherer,
        "evidence_normalizer": evidence_normalizer,
        "investigator_analyst": investigator_analyst,
        "followup_planner": followup_planner,
        "report_synthesizer": report_synthesizer,
        "citation_auditor": citation_auditor,
    }


def _count_by(items: list[EvidenceRecord], attr: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        key = str(getattr(item, attr, "unknown"))
        counts[key] = counts.get(key, 0) + 1
    return counts
