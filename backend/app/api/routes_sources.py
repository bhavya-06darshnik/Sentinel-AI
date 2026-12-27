"""Document RAG and structured SQL dataset management routes (session-isolated)."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from app.api.routes_session import require_session
from app.db import repository as repo
from app.db.models import SQLQueryRequest
from app.tools.rag import delete_document, ingest_document
from app.tools.sql_sandbox import (
    UnsafeSQLError,
    delete_dataset,
    ingest_dataset,
    query_dataset_sql,
)

router = APIRouter(prefix="/api/sources", tags=["sources"])


@router.post("/documents")
async def upload_document(request: Request, file: UploadFile = File(...)) -> dict:
    sess = await require_session(request)
    content = await file.read()
    try:
        return await ingest_document(
            file.filename or "document.txt", content, session_id=sess["session_id"]
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/documents")
async def get_documents(request: Request) -> dict:
    sess = await require_session(request)
    return {"items": await repo.list_documents(session_id=sess["session_id"])}


@router.delete("/documents/{doc_id}")
async def remove_document(doc_id: str, request: Request) -> dict:
    sess = await require_session(request)
    doc = await repo.get_document(doc_id)
    if not doc or doc.get("session_id") != sess["session_id"]:
        raise HTTPException(status_code=404, detail="Document not found")
    await delete_document(doc_id)
    return {"deleted": True, "id": doc_id}


@router.post("/datasets")
async def upload_dataset(
    request: Request,
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
) -> dict:
    sess = await require_session(request)
    content = await file.read()
    try:
        return await ingest_dataset(
            file.filename or "dataset.csv",
            content,
            display_name=name,
            session_id=sess["session_id"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/datasets")
async def get_datasets(request: Request) -> dict:
    sess = await require_session(request)
    return {"items": await repo.list_datasets(session_id=sess["session_id"])}


@router.delete("/datasets/{dataset_id}")
async def remove_dataset(dataset_id: str, request: Request) -> dict:
    sess = await require_session(request)
    ds = await repo.get_dataset(dataset_id)
    if not ds or ds.get("session_id") != sess["session_id"]:
        raise HTTPException(status_code=404, detail="Dataset not found")
    await delete_dataset(dataset_id)
    return {"deleted": True, "id": dataset_id}


@router.post("/datasets/{dataset_id}/query")
async def preview_sql_query(dataset_id: str, body: SQLQueryRequest, request: Request) -> dict:
    sess = await require_session(request)
    ds = await repo.get_dataset(dataset_id)
    if not ds or ds.get("session_id") != sess["session_id"]:
        raise HTTPException(status_code=404, detail="Dataset not found")
    try:
        return await query_dataset_sql(dataset_id, body.sql, max_rows=body.max_rows)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except UnsafeSQLError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(status_code=408, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"SQL execution error: {exc}") from exc
