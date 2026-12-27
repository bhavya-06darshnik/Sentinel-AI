"""DeepEval evaluation triggers, history, and trajectory span routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.api.byok import extract_byok
from app.api.routes_session import get_optional_session, require_session
from app.db import repository as repo
from app.evals.runner import run_deepeval_for_investigation
from app.llm.factory import reset_byok_override, set_byok_override

router = APIRouter(prefix="/api", tags=["evals"])


@router.post("/evals/investigations/{inv_id}")
async def trigger_eval(inv_id: str, request: Request) -> dict:
    sess = await require_session(request)
    detail = await repo.get_investigation_detail(inv_id)
    if not detail or detail.get("session_id") != sess["session_id"]:
        raise HTTPException(status_code=404, detail="Investigation not found")
    byok = extract_byok(request)
    token = set_byok_override(byok) if byok is not None else None
    try:
        return await run_deepeval_for_investigation(inv_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        if token is not None:
            reset_byok_override(token)


@router.get("/evals")
async def get_eval_history(request: Request, limit: int = Query(default=50, ge=1, le=200)) -> dict:
    sess = await get_optional_session(request)
    sid = sess["session_id"] if sess else None
    runs = await repo.list_eval_runs(limit=limit, session_id=sid)
    metric_totals: dict[str, list[float]] = {}
    for r in runs:
        for m in r.get("metrics") or []:
            if not m.get("reason", "").startswith("Evaluation error:"):
                metric_totals.setdefault(m["metric_name"], []).append(float(m["score"]))
    averages = {
        name: round(sum(vals) / len(vals), 3) for name, vals in metric_totals.items() if vals
    }
    return {"items": runs, "averages": averages}


@router.get("/investigations/{inv_id}/spans")
async def get_investigation_spans(inv_id: str, request: Request) -> dict:
    sess = await get_optional_session(request)
    detail = await repo.get_investigation_detail(inv_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Investigation not found")
    if detail.get("session_id") not in (None, "demo") and (
        not sess or detail.get("session_id") != sess["session_id"]
    ):
        raise HTTPException(status_code=404, detail="Investigation not found")
    return {"items": await repo.get_spans(inv_id)}
