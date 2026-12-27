"""Local document ingestion & hybrid RAG (ChromaDB vector + SQLite FTS5 fallback)."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import get_settings
from app.db.database import connect_db
from app.db.models import EvidenceRecord, utc_now_iso
from app.llm.factory import get_ollama_embeddings
from app.tools.safety import (
    ALLOWED_DOC_EXTENSIONS,
    compute_bytes_hash,
    compute_content_hash,
    ensure_within_dir,
    sanitize_filename,
)

_CHROMA_COLLECTION = "investigation_docs"
_SPLITTER = RecursiveCharacterTextSplitter(
    chunk_size=800,
    chunk_overlap=150,
    separators=["\n\n", "\n", ". ", " ", ""],
)


def extract_document_text(file_path: Path) -> str:
    """Extract plain text from PDF, Markdown, TXT, or CSV."""
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(file_path))
        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            if text.strip():
                pages.append(f"[Page {idx}]\n{text.strip()}")
        return "\n\n".join(pages)
    if suffix in {".md", ".txt", ".csv"}:
        return file_path.read_text(encoding="utf-8", errors="replace")
    raise ValueError(f"Unsupported document extension: {suffix}")


def _get_chroma_collection():
    import chromadb

    client = chromadb.PersistentClient(path=str(get_settings().chroma_dir))
    return client.get_or_create_collection(name=_CHROMA_COLLECTION)


async def ingest_document(
    filename: str, content: bytes, session_id: str | None = None
) -> dict[str, Any]:
    """Save, chunk, and index an uploaded document into FTS5 (always) and ChromaDB (when embeddings ready)."""
    settings = get_settings()
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_DOC_EXTENSIONS:
        raise ValueError(
            f"File type '{ext}' is not supported. Allowed: {', '.join(sorted(ALLOWED_DOC_EXTENSIONS))}"
        )
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise ValueError(f"File exceeds maximum size of {settings.max_upload_mb} MB.")

    doc_id = f"doc_{uuid.uuid4().hex[:10]}"
    storage_path = ensure_within_dir(
        settings.documents_dir / f"{doc_id}_{safe_name}", settings.documents_dir
    )
    storage_path.write_bytes(content)

    raw_text = extract_document_text(storage_path).strip()
    if not raw_text:
        storage_path.unlink(missing_ok=True)
        raise ValueError("No readable text could be extracted from this file.")

    chunks = _SPLITTER.split_text(raw_text)
    sha = compute_bytes_hash(content)
    index_backend = "fts5"

    # Attempt vector indexing via OllamaEmbeddings -> ChromaDB; degrade gracefully to FTS5.
    embedder = get_ollama_embeddings()
    if embedder is not None:
        try:
            vectors = await embedder.aembed_documents(chunks)
            collection = _get_chroma_collection()
            collection.add(
                ids=[f"{doc_id}_{i}" for i in range(len(chunks))],
                embeddings=vectors,
                documents=chunks,
                metadatas=[
                    {"doc_id": doc_id, "filename": safe_name, "chunk_index": i}
                    for i in range(len(chunks))
                ],
            )
            index_backend = "chroma+fts5"
        except Exception:
            index_backend = "fts5"

    now = utc_now_iso()
    db = await connect_db()
    try:
        await db.execute(
            """
            INSERT INTO documents
                (id, session_id, filename, file_type, size_bytes, chunk_count, sha256,
                 storage_path, index_backend, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (doc_id, session_id, safe_name, ext.lstrip("."), len(content), len(chunks), sha, str(storage_path), index_backend, now),
        )
        for idx, chunk in enumerate(chunks):
            cur = await db.execute(
                """
                INSERT INTO doc_chunks (doc_id, chunk_index, filename, content, metadata_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (doc_id, idx, safe_name, chunk, json.dumps({"chunk_index": idx})),
            )
            chunk_row_id = cur.lastrowid
            await db.execute(
                """
                INSERT INTO doc_chunks_fts (chunk_id, doc_id, filename, content)
                VALUES (?, ?, ?, ?)
                """,
                (str(chunk_row_id), doc_id, safe_name, chunk),
            )
        await db.commit()
    finally:
        await db.close()

    return {
        "id": doc_id,
        "filename": safe_name,
        "file_type": ext.lstrip("."),
        "size_bytes": len(content),
        "chunk_count": len(chunks),
        "sha256": sha,
        "index_backend": index_backend,
        "created_at": now,
    }


async def delete_document(doc_id: str) -> bool:
    db = await connect_db()
    try:
        cur = await db.execute("SELECT storage_path FROM documents WHERE id = ?", (doc_id,))
        row = await cur.fetchone()
        if not row:
            return False
        storage_path = Path(row["storage_path"])
        await db.execute("DELETE FROM doc_chunks_fts WHERE doc_id = ?", (doc_id,))
        await db.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        await db.commit()
    finally:
        await db.close()

    storage_path.unlink(missing_ok=True)
    try:
        collection = _get_chroma_collection()
        collection.delete(where={"doc_id": doc_id})
    except Exception:
        pass
    return True


def _build_fts_query(query: str) -> str:
    tokens = [t for t in re.findall(r"[A-Za-z0-9]{2,}", query) if len(t) > 1][:10]
    if not tokens:
        return ""
    return " OR ".join(f'"{t}"' for t in tokens)


async def search_local_docs(
    query: str,
    sub_question_code: str = "SQ-1",
    doc_ids: list[str] | None = None,
    top_k: int = 4,
) -> list[EvidenceRecord]:
    """Retrieve relevant chunks from ChromaDB (when embeddings available) or SQLite FTS5."""
    records: list[EvidenceRecord] = []

    # 1. Try ChromaDB vector search if Ollama embeddings are configured & reachable
    embedder = get_ollama_embeddings()
    if embedder is not None:
        try:
            qvec = await embedder.aembed_query(query)
            collection = _get_chroma_collection()
            where = {"doc_id": {"$in": doc_ids}} if doc_ids else None
            res = collection.query(query_embeddings=[qvec], n_results=top_k, where=where)
            docs = (res.get("documents") or [[]])[0]
            metas = (res.get("metadatas") or [[]])[0]
            dists = (res.get("distances") or [[]])[0]
            for doc_text, meta, dist in zip(docs, metas, dists):
                fname = (meta or {}).get("filename", "local_doc")
                cidx = (meta or {}).get("chunk_index", 0)
                score = round(max(0.1, min(1.0, 1.0 / (1.0 + float(dist)))), 3)
                records.append(
                    EvidenceRecord(
                        sub_question_code=sub_question_code,
                        source_type="local_doc",
                        source_name=f"Local Doc ({fname})",
                        title=f"{fname} (chunk {cidx})",
                        url=None,
                        snippet=doc_text[:450],
                        full_excerpt=doc_text[:2500],
                        content_hash=compute_content_hash(f"{fname}|{cidx}|{doc_text[:150]}"),
                        metadata={
                            "query": query,
                            "doc_id": (meta or {}).get("doc_id"),
                            "filename": fname,
                            "chunk_index": cidx,
                            "retrieval": "chroma",
                        },
                        credibility_tier="high",
                        relevance_score=score,
                    )
                )
            if records:
                return records
        except Exception:
            pass

    # 2. Fallback: SQLite FTS5 BM25 keyword search
    fts_q = _build_fts_query(query)
    if not fts_q:
        return []

    db = await connect_db()
    try:
        if doc_ids:
            placeholders = ",".join("?" for _ in doc_ids)
            sql = f"""
                SELECT doc_id, filename, content, bm25(doc_chunks_fts) AS rank
                FROM doc_chunks_fts
                WHERE doc_chunks_fts MATCH ? AND doc_id IN ({placeholders})
                ORDER BY rank LIMIT ?
            """
            params = [fts_q, *doc_ids, top_k]
        else:
            sql = """
                SELECT doc_id, filename, content, bm25(doc_chunks_fts) AS rank
                FROM doc_chunks_fts
                WHERE doc_chunks_fts MATCH ?
                ORDER BY rank LIMIT ?
            """
            params = [fts_q, top_k]
        cur = await db.execute(sql, params)
        rows = await cur.fetchall()
    except Exception:
        rows = []
    finally:
        await db.close()

    for idx, row in enumerate(rows):
        content = row["content"]
        fname = row["filename"]
        records.append(
            EvidenceRecord(
                sub_question_code=sub_question_code,
                source_type="local_doc",
                source_name=f"Local Doc ({fname})",
                title=f"{fname} (match {idx + 1})",
                url=None,
                snippet=content[:450],
                full_excerpt=content[:2500],
                content_hash=compute_content_hash(f"{fname}|{content[:150]}"),
                metadata={
                    "query": query,
                    "doc_id": row["doc_id"],
                    "filename": fname,
                    "retrieval": "fts5",
                },
                credibility_tier="high",
                relevance_score=round(max(0.4, 0.9 - idx * 0.1), 2),
            )
        )
    return records
