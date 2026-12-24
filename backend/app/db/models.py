"""Pydantic domain & API models for the Investigation Platform."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

SourceType = Literal["web", "local_doc", "academic", "sql"]
CredibilityTier = Literal["high", "medium", "low", "dataset"]
ClaimStatus = Literal[
    "supported", "partially_supported", "contradicted", "insufficient_evidence"
]
InvestigationStatus = Literal[
    "queued",
    "running",
    "awaiting_plan_review",
    "completed",
    "failed",
    "cancelled",
]


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


# ---------------------------------------------------------------------------
# Planning & Analysis schemas (used by LangGraph structured outputs)
# ---------------------------------------------------------------------------


class SubQuestionPlan(BaseModel):
    code: str = Field(description="Short code like SQ-1, SQ-2, ...")
    question: str = Field(description="Specific investigable sub-question")
    hypothesis: str = Field(default="", description="Initial hypothesis or angle to test")
    target_sources: list[SourceType] = Field(
        default_factory=lambda: ["web", "academic"],
        description="Which source types to query for this sub-question",
    )
    search_queries: list[str] = Field(
        default_factory=list,
        description="1 to 3 focused search queries for this sub-question",
    )


class InvestigationPlan(BaseModel):
    core_question: str = Field(default="")
    scope_summary: str = Field(default="")
    key_entities: list[str] = Field(default_factory=list)
    sub_questions: list[SubQuestionPlan] = Field(default_factory=list)


class FollowUpTask(BaseModel):
    sub_question_code: str
    source_type: SourceType
    query: str
    rationale: str = ""


class FollowUpPlan(BaseModel):
    tasks: list[FollowUpTask] = Field(default_factory=list)
    stop_reason: str = ""


class SubQuestionAssessment(BaseModel):
    code: str
    status: Literal["answered", "partial", "inconclusive"] = "partial"
    synthesis: str = ""
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)


class ClaimItem(BaseModel):
    id: str = ""
    sub_question_code: str = "SQ-1"
    statement: str
    status: ClaimStatus = "supported"
    confidence: float = Field(default=0.6, ge=0.0, le=1.0)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    rationale: str = ""


class ContradictionItem(BaseModel):
    topic: str
    description: str
    evidence_ids: list[str] = Field(default_factory=list)
    severity: Literal["low", "medium", "high"] = "medium"


class GapItem(BaseModel):
    sub_question_code: str
    description: str
    priority: Literal["low", "medium", "high"] = "medium"
    suggested_sources: list[SourceType] = Field(default_factory=list)


class AnalystOutput(BaseModel):
    sub_question_assessments: list[SubQuestionAssessment] = Field(default_factory=list)
    corroborations: list[str] = Field(default_factory=list)
    contradictions: list[ContradictionItem] = Field(default_factory=list)
    gaps: list[GapItem] = Field(default_factory=list)
    claims: list[ClaimItem] = Field(default_factory=list)
    needs_followup: bool = False
    followup_rationale: str = ""


# ---------------------------------------------------------------------------
# Evidence & Audit models
# ---------------------------------------------------------------------------


class EvidenceRecord(BaseModel):
    id: str = ""
    sub_question_code: str = "SQ-1"
    source_type: SourceType
    source_name: str
    title: str
    url: str | None = None
    snippet: str
    full_excerpt: str = ""
    content_hash: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    credibility_tier: CredibilityTier = "medium"
    relevance_score: float = Field(default=0.5, ge=0.0, le=1.0)
    retrieved_at: str = Field(default_factory=utc_now_iso)


class AuditResult(BaseModel):
    total_evidence: int = 0
    cited_evidence_ids: list[str] = Field(default_factory=list)
    broken_citation_ids: list[str] = Field(default_factory=list)
    unused_evidence_ids: list[str] = Field(default_factory=list)
    uncited_sentence_count: int = 0
    uncited_sentence_samples: list[str] = Field(default_factory=list)
    citation_coverage: float = 0.0
    source_type_counts: dict[str, int] = Field(default_factory=dict)
    unique_domains: int = 0
    diversity_score: float = 0.0
    passed: bool = True
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# API Request / Response models
# ---------------------------------------------------------------------------


class CreateInvestigationRequest(BaseModel):
    question: str = Field(..., min_length=5, max_length=2000)
    enabled_sources: list[SourceType] = Field(
        default_factory=lambda: ["web", "academic", "local_doc", "sql"]
    )
    selected_doc_ids: list[str] = Field(default_factory=list)
    selected_dataset_ids: list[str] = Field(default_factory=list)
    max_iterations: int = Field(default=2, ge=1, le=5)
    review_plan: bool = False
    auto_eval: bool = False


class ResumePlanRequest(BaseModel):
    plan: InvestigationPlan


class RuntimeSettingsUpdate(BaseModel):
    llm_provider: Literal["ollama", "openai_compatible"] | None = None
    ollama_base_url: str | None = None
    openai_base_url: str | None = None
    investigator_model: str | None = None
    fast_model: str | None = None
    judge_model: str | None = None
    embedding_model: str | None = None
    max_iterations: int | None = Field(default=None, ge=1, le=5)
    max_sub_questions: int | None = Field(default=None, ge=1, le=8)
    max_results_per_source: int | None = Field(default=None, ge=1, le=12)
    web_timeout_sec: int | None = Field(default=None, ge=2, le=60)
    sql_timeout_sec: int | None = Field(default=None, ge=1, le=15)
    sql_max_rows: int | None = Field(default=None, ge=10, le=1000)


class SQLQueryRequest(BaseModel):
    sql: str = Field(..., min_length=3, max_length=4000)
    max_rows: int | None = Field(default=None, ge=1, le=500)


class TraceEvent(BaseModel):
    seq: int
    node: str
    event_type: str
    message: str
    payload: dict[str, Any] = Field(default_factory=dict)
    timestamp: str
