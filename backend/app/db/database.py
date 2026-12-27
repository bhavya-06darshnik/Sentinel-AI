"""Async SQLite database initialization and connection helpers."""

from __future__ import annotations

from pathlib import Path

import aiosqlite

from app.config import get_settings

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    pass_salt TEXT NOT NULL DEFAULT '',
    pass_hash TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    last_active_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions(expires_at);

CREATE TABLE IF NOT EXISTS investigations (
    id TEXT PRIMARY KEY,
    session_id TEXT DEFAULT NULL,
    question TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    config_json TEXT NOT NULL DEFAULT '{}',
    plan_json TEXT,
    analysis_json TEXT,
    report_markdown TEXT,
    audit_json TEXT,
    iteration_count INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS sub_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id TEXT NOT NULL,
    code TEXT NOT NULL,
    question TEXT NOT NULL,
    hypothesis TEXT NOT NULL DEFAULT '',
    target_sources_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'pending',
    synthesis TEXT NOT NULL DEFAULT '',
    confidence REAL NOT NULL DEFAULT 0.0,
    FOREIGN KEY (investigation_id) REFERENCES investigations(id) ON DELETE CASCADE,
    UNIQUE (investigation_id, code)
);

CREATE TABLE IF NOT EXISTS evidence (
    investigation_id TEXT NOT NULL,
    id TEXT NOT NULL,
    sub_question_code TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_name TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT,
    snippet TEXT NOT NULL,
    full_excerpt TEXT NOT NULL DEFAULT '',
    content_hash TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    credibility_tier TEXT NOT NULL DEFAULT 'medium',
    relevance_score REAL NOT NULL DEFAULT 0.5,
    retrieved_at TEXT NOT NULL,
    PRIMARY KEY (investigation_id, id),
    FOREIGN KEY (investigation_id) REFERENCES investigations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS claims (
    investigation_id TEXT NOT NULL,
    id TEXT NOT NULL,
    sub_question_code TEXT NOT NULL,
    statement TEXT NOT NULL,
    status TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 0.5,
    supporting_evidence_ids_json TEXT NOT NULL DEFAULT '[]',
    contradicting_evidence_ids_json TEXT NOT NULL DEFAULT '[]',
    rationale TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (investigation_id, id),
    FOREIGN KEY (investigation_id) REFERENCES investigations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS trace_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    node TEXT NOT NULL,
    event_type TEXT NOT NULL,
    message TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    timestamp TEXT NOT NULL,
    FOREIGN KEY (investigation_id) REFERENCES investigations(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_trace_inv_seq ON trace_events(investigation_id, seq);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    session_id TEXT DEFAULT NULL,
    filename TEXT NOT NULL,
    file_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    sha256 TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    index_backend TEXT NOT NULL DEFAULT 'fts5',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS doc_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    filename TEXT NOT NULL,
    content TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE
);

CREATE VIRTUAL TABLE IF NOT EXISTS doc_chunks_fts USING fts5(
    chunk_id UNINDEXED,
    doc_id UNINDEXED,
    filename,
    content
);

CREATE TABLE IF NOT EXISTS datasets (
    id TEXT PRIMARY KEY,
    session_id TEXT DEFAULT NULL,
    name TEXT NOT NULL,
    filename TEXT NOT NULL,
    db_path TEXT NOT NULL,
    tables_json TEXT NOT NULL DEFAULT '{}',
    row_counts_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS eval_runs (
    id TEXT PRIMARY KEY,
    investigation_id TEXT NOT NULL,
    judge_model TEXT NOT NULL,
    provider TEXT NOT NULL,
    overall_score REAL,
    status TEXT NOT NULL DEFAULT 'completed',
    duration_ms INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (investigation_id) REFERENCES investigations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS eval_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    eval_run_id TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    score REAL NOT NULL,
    threshold REAL NOT NULL,
    passed INTEGER NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (eval_run_id) REFERENCES eval_runs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS eval_spans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id TEXT NOT NULL,
    span_name TEXT NOT NULL,
    span_type TEXT NOT NULL,
    input_json TEXT NOT NULL DEFAULT '{}',
    output_json TEXT NOT NULL DEFAULT '{}',
    latency_ms INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    FOREIGN KEY (investigation_id) REFERENCES investigations(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_spans_inv ON eval_spans(investigation_id);
"""


def get_db_path() -> Path:
    return get_settings().platform_db_path


async def init_db(db_path: Path | None = None) -> None:
    target = db_path or get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(target) as db:
        await db.executescript(SCHEMA_SQL)
        # Safe additive migrations for pre-existing local SQLite databases
        for table in ("investigations", "documents", "datasets"):
            cur = await db.execute(f"PRAGMA table_info({table})")
            cols = {row[1] for row in await cur.fetchall()}
            if "session_id" not in cols:
                await db.execute(f"ALTER TABLE {table} ADD COLUMN session_id TEXT DEFAULT NULL")
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_inv_session ON investigations(session_id)"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_docs_session ON documents(session_id)"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_ds_session ON datasets(session_id)"
        )
        await db.commit()


async def connect_db(db_path: Path | None = None) -> aiosqlite.Connection:
    target = db_path or get_db_path()
    db = await aiosqlite.connect(target)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA foreign_keys = ON;")
    return db
