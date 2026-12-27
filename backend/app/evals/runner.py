"""Runs DeepEval metrics locally on a completed investigation and stores results in SQLite."""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any

from deepeval.test_case import LLMTestCase

from app.config import get_settings
from app.db import repository as repo
from app.evals.judge import LocalJudgeLLM
from app.evals.metrics import build_investigation_metrics
from app.llm.factory import BYOKOverride, get_byok_override, reset_byok_override, set_byok_override

_UNICODE_DASH_RE = re.compile(r"[\u2010-\u2015\u2212]")
_CITE_ID_RE = re.compile(r"\[(E-\d{3,})\]")


def _build_retrieval_context(
    evidence: list[dict[str, Any]],
    report_markdown: str = "",
    max_items: int = 12,
    max_chars: int = 450,
) -> list[str]:
    norm_body = _UNICODE_DASH_RE.sub("-", (report_markdown or "").split("## Evidence Ledger Appendix")[0])
    cited_ids = set(_CITE_ID_RE.findall(norm_body))
    # Prioritize evidence actually cited inline in the report so Faithfulness & Traceability align.
    prioritized = sorted(
        evidence,
        key=lambda e: (1 if e.get("id") in cited_ids else 0, float(e.get("relevance_score", 0.5))),
        reverse=True,
    )
    ctx: list[str] = []
    for ev in prioritized[:max_items]:
        body = (ev.get("full_excerpt") or ev.get("snippet") or "")[:max_chars]
        ctx.append(
            f"[{ev.get('id')}] ({ev.get('source_type')} - {ev.get('source_name')}) "
            f"{ev.get('title')}: {body}"
        )
    return ctx


def _measure_sync(
    question: str,
    report_markdown: str,
    retrieval_context: list[str],
    judge_model_name: str,
    byok: BYOKOverride | None = None,
) -> list[dict[str, Any]]:
    token = set_byok_override(byok) if byok is not None else None
    try:
        report_core = report_markdown.split("## Evidence Ledger Appendix")[0].strip()
        test_case = LLMTestCase(
            input=question,
            actual_output=report_core[:4500],
            retrieval_context=retrieval_context[:12],
        )
        judge = LocalJudgeLLM(model_name=judge_model_name, temperature=0.0)
        metrics = build_investigation_metrics(judge)

        results: list[dict[str, Any]] = []
        for metric in metrics:
            name = getattr(metric, "name", None) or metric.__class__.__name__.replace("Metric", "")
            threshold = float(getattr(metric, "threshold", 0.7))
            try:
                metric.measure(test_case)
                score = round(float(metric.score or 0.0), 3)
                passed = bool(metric.is_successful())
                reason = str(getattr(metric, "reason", "") or "")
            except Exception as exc:
                score = 0.0
                passed = False
                reason = f"Evaluation error: {exc}"
            results.append(
                {
                    "metric_name": name,
                    "score": score,
                    "threshold": threshold,
                    "passed": passed,
                    "reason": reason,
                }
            )
        return results
    finally:
        if token is not None:
            reset_byok_override(token)


async def run_deepeval_for_investigation(investigation_id: str) -> dict[str, Any]:
    detail = await repo.get_investigation_detail(investigation_id)
    if not detail:
        raise FileNotFoundError(f"Investigation '{investigation_id}' not found.")
    if not detail.get("report_markdown"):
        raise ValueError("Investigation does not have a completed report to evaluate yet.")

    settings = get_settings()
    byok = get_byok_override()
    judge_model_name = (
        (byok.fast_model or byok.model) if byok is not None else (settings.judge_model or settings.investigator_model)
    )
    provider = "byok" if byok is not None else settings.llm_provider
    retrieval_context = _build_retrieval_context(
        detail.get("evidence") or [], report_markdown=detail.get("report_markdown") or ""
    )
    t0 = time.monotonic()

    try:
        metric_results = await asyncio.to_thread(
            _measure_sync,
            detail["question"],
            detail["report_markdown"],
            retrieval_context,
            judge_model_name,
            byok,
        )
        valid_scores = [m["score"] for m in metric_results if not m["reason"].startswith("Evaluation error:")]
        overall = round(sum(valid_scores) / len(valid_scores), 3) if valid_scores else 0.0
        status = "completed" if valid_scores else "failed"
        error = None if valid_scores else "All DeepEval metrics failed to run against the judge model."
    except Exception as exc:
        metric_results = []
        overall = None
        status = "failed"
        error = str(exc)

    duration_ms = int((time.monotonic() - t0) * 1000)
    return await repo.save_eval_run(
        investigation_id=investigation_id,
        judge_model=judge_model_name,
        provider=provider,
        overall_score=overall,
        status=status,
        duration_ms=duration_ms,
        metrics=metric_results,
        error=error,
    )
