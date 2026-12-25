"""Dispatcher mapping investigation tasks to free evidence adapters."""

from __future__ import annotations

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from app.config import get_settings
from app.db.models import EvidenceRecord, SourceType
from app.llm.structured import invoke_structured
from app.tools.academic import gather_academic_evidence
from app.tools.rag import search_local_docs
from app.tools.safety import compute_content_hash
from app.tools.sql_sandbox import (
    describe_available_datasets,
    format_rows_markdown,
    gather_sql_schema_evidence,
    query_dataset_sql,
)
from app.tools.web import gather_web_evidence


class GeneratedSQLPlan(BaseModel):
    dataset_id: str = ""
    sql: str = ""
    rationale: str = ""


async def _run_sql_investigation_task(
    query: str,
    sub_question_code: str,
    dataset_ids: list[str] | None,
    llm: BaseChatModel | None,
) -> list[EvidenceRecord]:
    datasets = await describe_available_datasets(dataset_ids)
    if not datasets:
        return []

    records: list[EvidenceRecord] = []
    if llm is not None:
        schema_lines = []
        for ds in datasets:
            for tbl, cols in ds["tables"].items():
                col_txt = ", ".join(f"{c['name']}:{c['type']}" for c in cols)
                schema_lines.append(
                    f"- dataset_id='{ds['id']}' ({ds['name']}), table=\"{tbl}\" ({ds['row_counts'].get(tbl, 0)} rows): {col_txt}"
                )
        try:
            plan = await invoke_structured(
                llm,
                GeneratedSQLPlan,
                [
                    SystemMessage(
                        content=(
                            "You are a careful SQLite analyst. Write ONE read-only SELECT or WITH query "
                            "to gather quantitative evidence for the question using the listed schema. "
                            "Always include LIMIT <= 50."
                        )
                    ),
                    HumanMessage(
                        content="Available SQLite datasets:\n"
                        + "\n".join(schema_lines)
                        + f"\n\nInvestigation query: {query}"
                    ),
                ],
            )
            if plan.sql and plan.dataset_id:
                res = await query_dataset_sql(plan.dataset_id, plan.sql, max_rows=50)
                md = format_rows_markdown(res["columns"], res["rows"], limit=20)
                excerpt = (
                    f"SQL Query: `{res['sql']}`\n"
                    f"Rationale: {plan.rationale}\n"
                    f"Rows returned: {res['row_count']}{' (truncated)' if res['truncated'] else ''}\n\n{md}"
                )
                records.append(
                    EvidenceRecord(
                        sub_question_code=sub_question_code,
                        source_type="sql",
                        source_name=f"SQL Sandbox ({res['dataset_name']})",
                        title=f"SQL Result: {plan.rationale[:80] or query[:80]}",
                        url=None,
                        snippet=excerpt[:450],
                        full_excerpt=excerpt[:2800],
                        content_hash=compute_content_hash(f"sqlres|{plan.dataset_id}|{res['sql']}"),
                        metadata={
                            "dataset_id": plan.dataset_id,
                            "sql": res["sql"],
                            "row_count": res["row_count"],
                            "columns": res["columns"],
                        },
                        credibility_tier="dataset",
                        relevance_score=0.88,
                    )
                )
        except Exception:
            pass

    if not records:
        records = await gather_sql_schema_evidence(sub_question_code, dataset_ids)
    return records


async def execute_source_task(
    *,
    source_type: SourceType,
    query: str,
    sub_question_code: str,
    selected_doc_ids: list[str] | None = None,
    selected_dataset_ids: list[str] | None = None,
    llm: BaseChatModel | None = None,
) -> list[EvidenceRecord]:
    """Dispatch a single evidence-gathering task to the appropriate adapter."""
    max_res = get_settings().max_results_per_source
    if source_type == "web":
        return await gather_web_evidence(query, sub_question_code, max_results=max_res)
    if source_type == "academic":
        return await gather_academic_evidence(query, sub_question_code, max_per_api=max(2, max_res // 2))
    if source_type == "local_doc":
        return await search_local_docs(query, sub_question_code, doc_ids=selected_doc_ids or None, top_k=max_res)
    if source_type == "sql":
        return await _run_sql_investigation_task(query, sub_question_code, selected_dataset_ids or None, llm)
    return []
