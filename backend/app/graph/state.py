"""LangGraph state schema for multi-agent investigations."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from app.db.models import SourceType


class InvestigationState(TypedDict, total=False):
    investigation_id: str
    question: str
    enabled_sources: list[SourceType]
    selected_doc_ids: list[str]
    selected_dataset_ids: list[str]
    max_iterations: int
    review_plan: bool
    auto_eval: bool

    # Planning
    plan: dict[str, Any]
    pending_tasks: list[dict[str, Any]]

    # Evidence accumulation (append reducer across gather iterations)
    raw_evidence: Annotated[list[dict[str, Any]], operator.add]
    evidence_ledger: list[dict[str, Any]]

    # Analysis & loop control
    analysis: dict[str, Any]
    iteration: int
    should_followup: bool

    # Final output
    report_markdown: str
    audit_report: dict[str, Any]
    error: str
