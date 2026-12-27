"""Async repository layer for SQLite persistence."""

from __future__ import annotations

import json
import uuid
from typing import Any

from app.db.database import connect_db
from app.db.models import (
    AnalystOutput,
    AuditResult,
    ClaimItem,
    EvidenceRecord,
    InvestigationPlan,
    utc_now_iso,
)


def _loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


async def create_investigation(
    question: str,
    config: dict[str, Any],
    investigation_id: str | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    inv_id = investigation_id or f"inv_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    db = await connect_db()
    try:
        await db.execute(
            """
            INSERT INTO investigations (id, session_id, question, status, config_json, created_at, updated_at)
            VALUES (?, ?, ?, 'queued', ?, ?, ?)
            """,
            (inv_id, session_id, question, json.dumps(config), now, now),
        )
        await db.commit()
    finally:
        await db.close()
    return {
        "id": inv_id,
        "session_id": session_id,
        "question": question,
        "status": "queued",
        "config": config,
        "created_at": now,
        "updated_at": now,
    }


async def update_investigation(
    inv_id: str,
    *,
    status: str | None = None,
    plan: InvestigationPlan | dict[str, Any] | None = None,
    analysis: AnalystOutput | dict[str, Any] | None = None,
    report_markdown: str | None = None,
    audit: AuditResult | dict[str, Any] | None = None,
    iteration_count: int | None = None,
    error: str | None = None,
    completed: bool = False,
) -> None:
    sets: list[str] = ["updated_at = ?"]
    params: list[Any] = [utc_now_iso()]

    if status is not None:
        sets.append("status = ?")
        params.append(status)
    if plan is not None:
        payload = plan.model_dump() if isinstance(plan, InvestigationPlan) else plan
        sets.append("plan_json = ?")
        params.append(json.dumps(payload))
    if analysis is not None:
        payload = analysis.model_dump() if isinstance(analysis, AnalystOutput) else analysis
        sets.append("analysis_json = ?")
        params.append(json.dumps(payload))
    if report_markdown is not None:
        sets.append("report_markdown = ?")
        params.append(report_markdown)
    if audit is not None:
        payload = audit.model_dump() if isinstance(audit, AuditResult) else audit
        sets.append("audit_json = ?")
        params.append(json.dumps(payload))
    if iteration_count is not None:
        sets.append("iteration_count = ?")
        params.append(iteration_count)
    if error is not None:
        sets.append("error = ?")
        params.append(error)
    if completed:
        sets.append("completed_at = ?")
        params.append(utc_now_iso())

    params.append(inv_id)
    db = await connect_db()
    try:
        await db.execute(
            f"UPDATE investigations SET {', '.join(sets)} WHERE id = ?", params
        )
        await db.commit()
    finally:
        await db.close()


async def replace_sub_questions(
    inv_id: str,
    plan: InvestigationPlan,
    assessments: dict[str, dict[str, Any]] | None = None,
) -> None:
    assessments = assessments or {}
    db = await connect_db()
    try:
        await db.execute("DELETE FROM sub_questions WHERE investigation_id = ?", (inv_id,))
        for sq in plan.sub_questions:
            a = assessments.get(sq.code, {})
            await db.execute(
                """
                INSERT INTO sub_questions
                    (investigation_id, code, question, hypothesis, target_sources_json,
                     status, synthesis, confidence)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    inv_id,
                    sq.code,
                    sq.question,
                    sq.hypothesis,
                    json.dumps(sq.target_sources),
                    a.get("status", "pending"),
                    a.get("synthesis", ""),
                    float(a.get("confidence", 0.0)),
                ),
            )
        await db.commit()
    finally:
        await db.close()


async def replace_evidence(inv_id: str, items: list[EvidenceRecord]) -> None:
    db = await connect_db()
    try:
        await db.execute("DELETE FROM evidence WHERE investigation_id = ?", (inv_id,))
        for item in items:
            await db.execute(
                """
                INSERT INTO evidence
                    (investigation_id, id, sub_question_code, source_type, source_name,
                     title, url, snippet, full_excerpt, content_hash, metadata_json,
                     credibility_tier, relevance_score, retrieved_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    inv_id,
                    item.id,
                    item.sub_question_code,
                    item.source_type,
                    item.source_name,
                    item.title,
                    item.url,
                    item.snippet,
                    item.full_excerpt,
                    item.content_hash,
                    json.dumps(item.metadata),
                    item.credibility_tier,
                    item.relevance_score,
                    item.retrieved_at,
                ),
            )
        await db.commit()
    finally:
        await db.close()


async def replace_claims(inv_id: str, claims: list[ClaimItem]) -> None:
    db = await connect_db()
    try:
        await db.execute("DELETE FROM claims WHERE investigation_id = ?", (inv_id,))
        for idx, c in enumerate(claims, start=1):
            cid = c.id or f"C-{idx:03d}"
            await db.execute(
                """
                INSERT INTO claims
                    (investigation_id, id, sub_question_code, statement, status,
                     confidence, supporting_evidence_ids_json,
                     contradicting_evidence_ids_json, rationale)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    inv_id,
                    cid,
                    c.sub_question_code,
                    c.statement,
                    c.status,
                    c.confidence,
                    json.dumps(c.supporting_evidence_ids),
                    json.dumps(c.contradicting_evidence_ids),
                    c.rationale,
                ),
            )
        await db.commit()
    finally:
        await db.close()


async def append_trace_event(
    inv_id: str,
    node: str,
    event_type: str,
    message: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now = utc_now_iso()
    payload = payload or {}
    db = await connect_db()
    try:
        cur = await db.execute(
            "SELECT COALESCE(MAX(seq), 0) AS max_seq FROM trace_events WHERE investigation_id = ?",
            (inv_id,),
        )
        row = await cur.fetchone()
        seq = int(row["max_seq"]) + 1
        await db.execute(
            """
            INSERT INTO trace_events
                (investigation_id, seq, node, event_type, message, payload_json, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (inv_id, seq, node, event_type, message, json.dumps(payload), now),
        )
        await db.commit()
    finally:
        await db.close()
    return {
        "seq": seq,
        "node": node,
        "event_type": event_type,
        "message": message,
        "payload": payload,
        "timestamp": now,
    }


async def get_trace_events(inv_id: str, after_seq: int = 0) -> list[dict[str, Any]]:
    db = await connect_db()
    try:
        cur = await db.execute(
            """
            SELECT seq, node, event_type, message, payload_json, timestamp
            FROM trace_events
            WHERE investigation_id = ? AND seq > ?
            ORDER BY seq ASC
            """,
            (inv_id, after_seq),
        )
        rows = await cur.fetchall()
        return [
            {
                "seq": r["seq"],
                "node": r["node"],
                "event_type": r["event_type"],
                "message": r["message"],
                "payload": _loads(r["payload_json"], {}),
                "timestamp": r["timestamp"],
            }
            for r in rows
        ]
    finally:
        await db.close()


async def list_investigations(
    limit: int = 50,
    session_id: str | None = None,
    include_demo: bool = True,
) -> list[dict[str, Any]]:
    db = await connect_db()
    try:
        if session_id is not None:
            where = "WHERE (i.session_id = ? OR i.session_id = 'demo')" if include_demo else "WHERE i.session_id = ?"
            params: tuple[Any, ...] = (session_id, limit)
        elif include_demo:
            where = "WHERE (i.session_id IS NULL OR i.session_id = 'demo')"
            params = (limit,)
        else:
            where = ""
            params = (limit,)
        cur = await db.execute(
            f"""
            SELECT i.*,
                (SELECT COUNT(*) FROM evidence e WHERE e.investigation_id = i.id) AS evidence_count,
                (SELECT COUNT(*) FROM claims c WHERE c.investigation_id = i.id) AS claim_count,
                (SELECT overall_score FROM eval_runs er WHERE er.investigation_id = i.id
                    ORDER BY er.created_at DESC LIMIT 1) AS latest_eval_score
            FROM investigations i
            {where}
            ORDER BY (CASE WHEN i.session_id = 'demo' THEN 1 ELSE 0 END) ASC, i.created_at DESC
            LIMIT ?
            """,
            params,
        )
        rows = await cur.fetchall()
        return [
            {
                "id": r["id"],
                "session_id": r["session_id"],
                "is_demo": r["session_id"] == "demo",
                "question": r["question"],
                "status": r["status"],
                "config": _loads(r["config_json"], {}),
                "iteration_count": r["iteration_count"],
                "evidence_count": r["evidence_count"],
                "claim_count": r["claim_count"],
                "latest_eval_score": r["latest_eval_score"],
                "audit": _loads(r["audit_json"], None),
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
                "completed_at": r["completed_at"],
            }
            for r in rows
        ]
    finally:
        await db.close()


async def get_investigation_detail(inv_id: str) -> dict[str, Any] | None:
    db = await connect_db()
    try:
        cur = await db.execute("SELECT * FROM investigations WHERE id = ?", (inv_id,))
        row = await cur.fetchone()
        if not row:
            return None

        sq_cur = await db.execute(
            "SELECT * FROM sub_questions WHERE investigation_id = ? ORDER BY id ASC",
            (inv_id,),
        )
        sqs = [
            {
                "code": r["code"],
                "question": r["question"],
                "hypothesis": r["hypothesis"],
                "target_sources": _loads(r["target_sources_json"], []),
                "status": r["status"],
                "synthesis": r["synthesis"],
                "confidence": r["confidence"],
            }
            for r in await sq_cur.fetchall()
        ]

        ev_cur = await db.execute(
            "SELECT * FROM evidence WHERE investigation_id = ? ORDER BY id ASC",
            (inv_id,),
        )
        evidence = [
            {
                "id": r["id"],
                "sub_question_code": r["sub_question_code"],
                "source_type": r["source_type"],
                "source_name": r["source_name"],
                "title": r["title"],
                "url": r["url"],
                "snippet": r["snippet"],
                "full_excerpt": r["full_excerpt"],
                "content_hash": r["content_hash"],
                "metadata": _loads(r["metadata_json"], {}),
                "credibility_tier": r["credibility_tier"],
                "relevance_score": r["relevance_score"],
                "retrieved_at": r["retrieved_at"],
            }
            for r in await ev_cur.fetchall()
        ]

        cl_cur = await db.execute(
            "SELECT * FROM claims WHERE investigation_id = ? ORDER BY id ASC",
            (inv_id,),
        )
        claims = [
            {
                "id": r["id"],
                "sub_question_code": r["sub_question_code"],
                "statement": r["statement"],
                "status": r["status"],
                "confidence": r["confidence"],
                "supporting_evidence_ids": _loads(r["supporting_evidence_ids_json"], []),
                "contradicting_evidence_ids": _loads(r["contradicting_evidence_ids_json"], []),
                "rationale": r["rationale"],
            }
            for r in await cl_cur.fetchall()
        ]

        tr_cur = await db.execute(
            """
            SELECT seq, node, event_type, message, payload_json, timestamp
            FROM trace_events WHERE investigation_id = ? ORDER BY seq ASC
            """,
            (inv_id,),
        )
        traces = [
            {
                "seq": r["seq"],
                "node": r["node"],
                "event_type": r["event_type"],
                "message": r["message"],
                "payload": _loads(r["payload_json"], {}),
                "timestamp": r["timestamp"],
            }
            for r in await tr_cur.fetchall()
        ]

        er_cur = await db.execute(
            """
            SELECT * FROM eval_runs WHERE investigation_id = ?
            ORDER BY created_at DESC LIMIT 1
            """,
            (inv_id,),
        )
        er_row = await er_cur.fetchone()
        latest_eval = None
        if er_row:
            em_cur = await db.execute(
                "SELECT metric_name, score, threshold, passed, reason FROM eval_metrics WHERE eval_run_id = ?",
                (er_row["id"],),
            )
            latest_eval = {
                "id": er_row["id"],
                "judge_model": er_row["judge_model"],
                "provider": er_row["provider"],
                "overall_score": er_row["overall_score"],
                "status": er_row["status"],
                "duration_ms": er_row["duration_ms"],
                "error": er_row["error"],
                "created_at": er_row["created_at"],
                "metrics": [
                    {
                        "metric_name": m["metric_name"],
                        "score": m["score"],
                        "threshold": m["threshold"],
                        "passed": bool(m["passed"]),
                        "reason": m["reason"],
                    }
                    for m in await em_cur.fetchall()
                ],
            }

        return {
            "id": row["id"],
            "session_id": row["session_id"],
            "is_demo": row["session_id"] == "demo",
            "question": row["question"],
            "status": row["status"],
            "config": _loads(row["config_json"], {}),
            "plan": _loads(row["plan_json"], None),
            "analysis": _loads(row["analysis_json"], None),
            "report_markdown": row["report_markdown"] or "",
            "audit": _loads(row["audit_json"], None),
            "iteration_count": row["iteration_count"],
            "error": row["error"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
            "sub_questions": sqs,
            "evidence": evidence,
            "claims": claims,
            "trace_events": traces,
            "latest_eval": latest_eval,
        }
    finally:
        await db.close()


async def delete_investigation(inv_id: str) -> bool:
    db = await connect_db()
    try:
        cur = await db.execute("DELETE FROM investigations WHERE id = ?", (inv_id,))
        await db.commit()
        return cur.rowcount > 0
    finally:
        await db.close()


# ---------------------------------------------------------------------------
# Documents & Datasets
# ---------------------------------------------------------------------------


async def list_documents(session_id: str | None = None) -> list[dict[str, Any]]:
    db = await connect_db()
    try:
        if session_id is not None:
            cur = await db.execute(
                "SELECT * FROM documents WHERE session_id = ? ORDER BY created_at DESC",
                (session_id,),
            )
        else:
            cur = await db.execute("SELECT * FROM documents ORDER BY created_at DESC")
        return [dict(r) for r in await cur.fetchall()]
    finally:
        await db.close()


async def get_document(doc_id: str) -> dict[str, Any] | None:
    db = await connect_db()
    try:
        cur = await db.execute("SELECT * FROM documents WHERE id = ?", (doc_id,))
        r = await cur.fetchone()
        return dict(r) if r else None
    finally:
        await db.close()


async def list_datasets(session_id: str | None = None) -> list[dict[str, Any]]:
    db = await connect_db()
    try:
        if session_id is not None:
            cur = await db.execute(
                "SELECT * FROM datasets WHERE session_id = ? ORDER BY created_at DESC",
                (session_id,),
            )
        else:
            cur = await db.execute("SELECT * FROM datasets ORDER BY created_at DESC")
        rows = await cur.fetchall()
        return [
            {
                "id": r["id"],
                "session_id": r["session_id"],
                "name": r["name"],
                "filename": r["filename"],
                "db_path": r["db_path"],
                "tables": _loads(r["tables_json"], {}),
                "row_counts": _loads(r["row_counts_json"], {}),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    finally:
        await db.close()


async def get_dataset(dataset_id: str) -> dict[str, Any] | None:
    db = await connect_db()
    try:
        cur = await db.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,))
        r = await cur.fetchone()
        if not r:
            return None
        return {
            "id": r["id"],
            "session_id": r["session_id"],
            "name": r["name"],
            "filename": r["filename"],
            "db_path": r["db_path"],
            "tables": _loads(r["tables_json"], {}),
            "row_counts": _loads(r["row_counts_json"], {}),
            "created_at": r["created_at"],
        }
    finally:
        await db.close()


# ---------------------------------------------------------------------------
# Evals & Spans
# ---------------------------------------------------------------------------


async def save_eval_run(
    investigation_id: str,
    judge_model: str,
    provider: str,
    overall_score: float | None,
    status: str,
    duration_ms: int,
    metrics: list[dict[str, Any]],
    error: str | None = None,
) -> dict[str, Any]:
    run_id = f"eval_{uuid.uuid4().hex[:10]}"
    now = utc_now_iso()
    db = await connect_db()
    try:
        await db.execute(
            """
            INSERT INTO eval_runs
                (id, investigation_id, judge_model, provider, overall_score, status,
                 duration_ms, error, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                investigation_id,
                judge_model,
                provider,
                overall_score,
                status,
                duration_ms,
                error,
                now,
            ),
        )
        for m in metrics:
            await db.execute(
                """
                INSERT INTO eval_metrics
                    (eval_run_id, metric_name, score, threshold, passed, reason)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    m["metric_name"],
                    float(m["score"]),
                    float(m["threshold"]),
                    1 if m["passed"] else 0,
                    m.get("reason", ""),
                ),
            )
        await db.commit()
    finally:
        await db.close()
    return {
        "id": run_id,
        "investigation_id": investigation_id,
        "judge_model": judge_model,
        "provider": provider,
        "overall_score": overall_score,
        "status": status,
        "duration_ms": duration_ms,
        "error": error,
        "created_at": now,
        "metrics": metrics,
    }


async def list_eval_runs(
    limit: int = 50, session_id: str | None = None
) -> list[dict[str, Any]]:
    db = await connect_db()
    try:
        if session_id is not None:
            cur = await db.execute(
                """
                SELECT er.*, i.question
                FROM eval_runs er
                JOIN investigations i ON i.id = er.investigation_id
                WHERE (i.session_id = ? OR i.session_id = 'demo')
                ORDER BY er.created_at DESC
                LIMIT ?
                """,
                (session_id, limit),
            )
        else:
            cur = await db.execute(
                """
                SELECT er.*, i.question
                FROM eval_runs er
                JOIN investigations i ON i.id = er.investigation_id
                WHERE (i.session_id IS NULL OR i.session_id = 'demo')
                ORDER BY er.created_at DESC
                LIMIT ?
                """,
                (limit,),
            )
        rows = await cur.fetchall()
        results = []
        for r in rows:
            em_cur = await db.execute(
                "SELECT metric_name, score, threshold, passed, reason FROM eval_metrics WHERE eval_run_id = ?",
                (r["id"],),
            )
            results.append(
                {
                    "id": r["id"],
                    "investigation_id": r["investigation_id"],
                    "question": r["question"],
                    "judge_model": r["judge_model"],
                    "provider": r["provider"],
                    "overall_score": r["overall_score"],
                    "status": r["status"],
                    "duration_ms": r["duration_ms"],
                    "error": r["error"],
                    "created_at": r["created_at"],
                    "metrics": [
                        {
                            "metric_name": m["metric_name"],
                            "score": m["score"],
                            "threshold": m["threshold"],
                            "passed": bool(m["passed"]),
                            "reason": m["reason"],
                        }
                        for m in await em_cur.fetchall()
                    ],
                }
            )
        return results
    finally:
        await db.close()


async def record_span(
    investigation_id: str,
    span_name: str,
    span_type: str,
    input_data: dict[str, Any],
    output_data: dict[str, Any],
    latency_ms: int,
    started_at: str,
) -> None:
    db = await connect_db()
    try:
        await db.execute(
            """
            INSERT INTO eval_spans
                (investigation_id, span_name, span_type, input_json, output_json, latency_ms, started_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                investigation_id,
                span_name,
                span_type,
                json.dumps(input_data)[:8000],
                json.dumps(output_data)[:8000],
                latency_ms,
                started_at,
            ),
        )
        await db.commit()
    finally:
        await db.close()


async def get_spans(investigation_id: str) -> list[dict[str, Any]]:
    db = await connect_db()
    try:
        cur = await db.execute(
            """
            SELECT id, span_name, span_type, input_json, output_json, latency_ms, started_at
            FROM eval_spans WHERE investigation_id = ? ORDER BY id ASC
            """,
            (investigation_id,),
        )
        return [
            {
                "id": r["id"],
                "span_name": r["span_name"],
                "span_type": r["span_type"],
                "input": _loads(r["input_json"], {}),
                "output": _loads(r["output_json"], {}),
                "latency_ms": r["latency_ms"],
                "started_at": r["started_at"],
            }
            for r in await cur.fetchall()
        ]
    finally:
        await db.close()
