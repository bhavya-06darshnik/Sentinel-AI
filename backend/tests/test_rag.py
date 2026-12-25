"""Tests for local document ingestion and FTS5/RAG retrieval."""

from __future__ import annotations

from app.tools.rag import delete_document, ingest_document, search_local_docs


async def test_ingest_and_search_markdown_fts5(temp_data_dir, monkeypatch):
    # Force FTS5 fallback by simulating no Ollama embeddings endpoint
    monkeypatch.setattr("app.tools.rag.get_ollama_embeddings", lambda: None)

    md_content = (
        b"# Green Hydrogen Report\n\n"
        b"Electrolyzer capital expenditure and renewable electricity cost remain the primary "
        b"economic bottlenecks for commercial grid-scale green hydrogen production.\n\n"
        b"Round-trip efficiency for power-to-hydrogen-to-power is typically between 30% and 40%."
    )

    doc = await ingest_document("hydrogen_brief.md", md_content)
    assert doc["chunk_count"] >= 1
    assert doc["index_backend"] == "fts5"

    hits = await search_local_docs("electrolyzer bottlenecks green hydrogen", sub_question_code="SQ-2")
    assert len(hits) >= 1
    assert hits[0].source_type == "local_doc"
    assert "electrolyzer" in hits[0].full_excerpt.lower()

    assert await delete_document(doc["id"]) is True
    assert await search_local_docs("electrolyzer bottlenecks") == []
