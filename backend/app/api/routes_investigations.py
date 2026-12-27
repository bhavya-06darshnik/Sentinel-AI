"""Investigation lifecycle, SSE streaming, HITL resume, and report export routes (session-isolated)."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, Response
from sse_starlette.sse import EventSourceResponse

from app.api.byok import extract_byok
from app.api.routes_session import get_optional_session, require_session
from app.db import repository as repo
from app.db.models import CreateInvestigationRequest, ResumePlanRequest
from app.export.renderer import render_html, render_json_bundle, render_markdown
from app.graph.runner import runner

router = APIRouter(prefix="/api/investigations", tags=["investigations"])


def _can_read(detail: dict, sess: dict | None) -> bool:
    owner = detail.get("session_id")
    if owner in (None, "demo"):
        return True
    return sess is not None and owner == sess["session_id"]


@router.post("")
async def create_and_start(body: CreateInvestigationRequest, request: Request) -> dict:
    sess = await require_session(request)
    sid = sess["session_id"]
    config = body.model_dump(exclude={"question"})
    record = await repo.create_investigation(body.question, config, session_id=sid)
    initial_state = {
        "investigation_id": record["id"],
        "question": body.question,
        "enabled_sources": body.enabled_sources,
        "selected_doc_ids": body.selected_doc_ids,
        "selected_dataset_ids": body.selected_dataset_ids,
        "max_iterations": body.max_iterations,
        "review_plan": body.review_plan,
        "auto_eval": body.auto_eval,
        "raw_evidence": [],
        "evidence_ledger": [],
        "iteration": 0,
    }
    runner.start(record["id"], initial_state, byok=extract_byok(request), session_id=sid)
    return record


@router.get("")
async def list_all(request: Request, limit: int = Query(default=50, ge=1, le=200)) -> dict:
    sess = await get_optional_session(request)
    sid = sess["session_id"] if sess else None
    return {"items": await repo.list_investigations(limit=limit, session_id=sid, include_demo=True)}


@router.get("/{inv_id}")
async def get_detail(inv_id: str, request: Request) -> dict:
    sess = await get_optional_session(request)
    detail = await repo.get_investigation_detail(inv_id)
    if not detail or not _can_read(detail, sess):
        raise HTTPException(status_code=404, detail="Investigation not found")
    return detail


@router.delete("/{inv_id}")
async def delete_one(inv_id: str, request: Request) -> dict:
    sess = await require_session(request)
    detail = await repo.get_investigation_detail(inv_id)
    if not detail or detail.get("session_id") != sess["session_id"]:
        raise HTTPException(status_code=404, detail="Investigation not found")
    await runner.cancel(inv_id)
    deleted = await repo.delete_investigation(inv_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Investigation not found")
    return {"deleted": True, "id": inv_id}


@router.post("/{inv_id}/cancel")
async def cancel_one(inv_id: str, request: Request) -> dict:
    sess = await require_session(request)
    detail = await repo.get_investigation_detail(inv_id)
    if not detail or detail.get("session_id") != sess["session_id"]:
        raise HTTPException(status_code=404, detail="Investigation not found")
    cancelled = await runner.cancel(inv_id)
    return {"cancelled": cancelled, "id": inv_id}


@router.post("/{inv_id}/resume")
async def resume_after_plan_review(
    inv_id: str, body: ResumePlanRequest, request: Request
) -> dict:
    sess = await require_session(request)
    detail = await repo.get_investigation_detail(inv_id)
    if not detail or detail.get("session_id") != sess["session_id"]:
        raise HTTPException(status_code=404, detail="Investigation not found")
    if detail["status"] != "awaiting_plan_review":
        raise HTTPException(
            status_code=409,
            detail=f"Investigation is '{detail['status']}', not awaiting plan review.",
        )
    runner.resume(
        inv_id,
        body.plan.model_dump(),
        byok=extract_byok(request),
        session_id=sess["session_id"],
    )
    return {"resumed": True, "id": inv_id}


@router.get("/{inv_id}/stream")
async def stream_events(
    inv_id: str,
    request: Request,
    after_seq: int = Query(default=0, ge=0),
    session_token: str | None = Query(default=None),
):
    sess = await get_optional_session(request, session_token)
    detail = await repo.get_investigation_detail(inv_id)
    if not detail or not _can_read(detail, sess):
        raise HTTPException(status_code=404, detail="Investigation not found")

    async def event_generator():
        q = runner.subscribe(inv_id)
        last_seq = after_seq
        try:
            past = await repo.get_trace_events(inv_id, after_seq=after_seq)
            for ev in past:
                last_seq = max(last_seq, ev["seq"])
                yield {"event": "trace", "id": str(ev["seq"]), "data": json.dumps(ev)}

            cur = await repo.get_investigation_detail(inv_id)
            if cur and cur["status"] in {"completed", "failed", "cancelled"} and not runner.is_running(inv_id):
                yield {"event": "done", "data": json.dumps({"status": cur["status"]})}
                return

            while True:
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=15.0)
                    if ev["seq"] <= last_seq:
                        continue
                    last_seq = ev["seq"]
                    yield {"event": "trace", "id": str(ev["seq"]), "data": json.dumps(ev)}
                    if ev.get("event_type") in {"status", "error"} and ev.get("payload", {}).get("status") in {
                        "completed",
                        "failed",
                        "cancelled",
                        "awaiting_plan_review",
                    }:
                        yield {"event": "done", "data": json.dumps({"status": ev["payload"]["status"]})}
                        return
                except TimeoutError:
                    yield {"event": "ping", "data": "{}"}
        finally:
            runner.unsubscribe(inv_id, q)

    return EventSourceResponse(event_generator())


@router.get("/{inv_id}/export")
async def export_report(
    inv_id: str,
    request: Request,
    format: str = Query(default="md", pattern="^(md|json|html)$"),
    session_token: str | None = Query(default=None),
):
    sess = await get_optional_session(request, session_token)
    detail = await repo.get_investigation_detail(inv_id)
    if not detail or not _can_read(detail, sess):
        raise HTTPException(status_code=404, detail="Investigation not found")

    if format == "md":
        content = render_markdown(detail)
        return PlainTextResponse(
            content,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{inv_id}.md"'},
        )
    if format == "json":
        content = render_json_bundle(detail)
        return Response(
            content,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{inv_id}.json"'},
        )
    content = render_html(detail)
    return Response(
        content,
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{inv_id}.html"'},
    )
