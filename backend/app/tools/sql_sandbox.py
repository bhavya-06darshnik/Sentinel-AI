"""Read-only SQLite / CSV structured data analysis sandbox."""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

import sqlparse

from app.config import get_settings
from app.db.database import connect_db
from app.db.models import EvidenceRecord, utc_now_iso
from app.db.repository import get_dataset, list_datasets
from app.tools.safety import (
    ALLOWED_DATASET_EXTENSIONS,
    compute_content_hash,
    ensure_within_dir,
    sanitize_filename,
    sanitize_sql_identifier,
)

_FORBIDDEN_SQL_KEYWORDS = re.compile(
    r"\b(ATTACH|DETACH|PRAGMA|INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|VACUUM|REINDEX|load_extension|BEGIN|COMMIT|ROLLBACK)\b",
    re.IGNORECASE,
)


class UnsafeSQLError(ValueError):
    """Raised when a query violates read-only sandbox rules."""


def validate_readonly_sql(sql: str) -> str:
    """Ensure SQL is a single read-only SELECT or WITH query."""
    raw = (sql or "").strip()
    if not raw:
        raise UnsafeSQLError("SQL query is empty.")
    statements = [s for s in sqlparse.parse(raw) if str(s).strip() and str(s).strip() != ";"]
    if len(statements) != 1:
        raise UnsafeSQLError("Only a single SQL statement is allowed per query.")
    cleaned = str(statements[0]).strip().rstrip(";").strip()
    # Strip comments before keyword inspection
    no_comments = sqlparse.format(cleaned, strip_comments=True).strip()
    first_word = (no_comments.split(None, 1)[0] if no_comments else "").upper()
    if first_word not in {"SELECT", "WITH"}:
        raise UnsafeSQLError(f"Only SELECT / WITH read-only queries are allowed (got '{first_word}').")
    match = _FORBIDDEN_SQL_KEYWORDS.search(no_comments)
    if match:
        raise UnsafeSQLError(f"Forbidden SQL keyword detected: '{match.group(1)}'.")
    return cleaned


def _infer_column_type(values: list[str]) -> str:
    non_empty = [v.strip() for v in values if v is not None and v.strip() != ""]
    if not non_empty:
        return "TEXT"
    all_int = True
    all_float = True
    for v in non_empty[:200]:
        try:
            int(v)
        except ValueError:
            all_int = False
        try:
            float(v)
        except ValueError:
            all_float = False
    if all_int:
        return "INTEGER"
    if all_float:
        return "REAL"
    return "TEXT"


def _coerce_value(val: str, col_type: str) -> Any:
    if val is None or val.strip() == "":
        return None
    if col_type == "INTEGER":
        try:
            return int(val.strip())
        except ValueError:
            return val
    if col_type == "REAL":
        try:
            return float(val.strip())
        except ValueError:
            return val
    return val


def _inspect_sqlite_schema(db_path: Path) -> tuple[dict[str, list[dict[str, str]]], dict[str, int]]:
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5)
    try:
        conn.execute("PRAGMA query_only = ON;")
        tables: dict[str, list[dict[str, str]]] = {}
        row_counts: dict[str, int] = {}
        cur = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        for (tbl_name,) in cur.fetchall():
            cols_cur = conn.execute(f'PRAGMA table_info("{tbl_name}")')
            tables[tbl_name] = [
                {"name": c[1], "type": c[2] or "TEXT"} for c in cols_cur.fetchall()
            ]
            cnt_cur = conn.execute(f'SELECT COUNT(*) FROM "{tbl_name}"')
            row_counts[tbl_name] = int(cnt_cur.fetchone()[0])
        return tables, row_counts
    finally:
        conn.close()


async def ingest_dataset(
    filename: str,
    content: bytes,
    display_name: str | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    """Import a CSV into a new SQLite file or register an uploaded SQLite database read-only."""
    settings = get_settings()
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_DATASET_EXTENSIONS:
        raise ValueError(
            f"Dataset type '{ext}' not supported. Allowed: {', '.join(sorted(ALLOWED_DATASET_EXTENSIONS))}"
        )
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise ValueError(f"File exceeds maximum size of {settings.max_upload_mb} MB.")

    dataset_id = f"ds_{uuid.uuid4().hex[:10]}"
    name = (display_name or Path(safe_name).stem).strip() or dataset_id

    if ext == ".csv":
        target_db = ensure_within_dir(
            settings.datasets_dir / f"{dataset_id}.db", settings.datasets_dir
        )
        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.reader(io.StringIO(text))
        rows = list(reader)
        if not rows:
            raise ValueError("CSV file is empty.")
        raw_headers = rows[0]
        data_rows = [r for r in rows[1:] if any(cell.strip() for cell in r)]
        table_name = sanitize_sql_identifier(Path(safe_name).stem, fallback="dataset")

        # Ensure unique column names
        seen: dict[str, int] = {}
        headers: list[str] = []
        for idx, h in enumerate(raw_headers):
            base = sanitize_sql_identifier(h, fallback=f"col_{idx + 1}")
            count = seen.get(base, 0)
            seen[base] = count + 1
            headers.append(base if count == 0 else f"{base}_{count}")

        col_types = [
            _infer_column_type([r[i] if i < len(r) else "" for r in data_rows])
            for i in range(len(headers))
        ]
        conn = sqlite3.connect(target_db)
        try:
            col_defs = ", ".join(f'"{h}" {t}' for h, t in zip(headers, col_types))
            conn.execute(f'CREATE TABLE "{table_name}" ({col_defs})')
            placeholders = ", ".join("?" for _ in headers)
            prepared = [
                [_coerce_value(r[i] if i < len(r) else "", col_types[i]) for i in range(len(headers))]
                for r in data_rows
            ]
            if prepared:
                conn.executemany(
                    f'INSERT INTO "{table_name}" VALUES ({placeholders})', prepared
                )
            conn.commit()
        finally:
            conn.close()
    else:
        target_db = ensure_within_dir(
            settings.datasets_dir / f"{dataset_id}.db", settings.datasets_dir
        )
        target_db.write_bytes(content)

    try:
        tables, row_counts = _inspect_sqlite_schema(target_db)
    except Exception as exc:
        target_db.unlink(missing_ok=True)
        raise ValueError(f"Could not inspect SQLite dataset: {exc}") from exc

    now = utc_now_iso()
    db = await connect_db()
    try:
        await db.execute(
            """
            INSERT INTO datasets (id, session_id, name, filename, db_path, tables_json, row_counts_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dataset_id,
                session_id,
                name,
                safe_name,
                str(target_db),
                json.dumps(tables),
                json.dumps(row_counts),
                now,
            ),
        )
        await db.commit()
    finally:
        await db.close()

    return {
        "id": dataset_id,
        "name": name,
        "filename": safe_name,
        "tables": tables,
        "row_counts": row_counts,
        "created_at": now,
    }


async def delete_dataset(dataset_id: str) -> bool:
    ds = await get_dataset(dataset_id)
    if not ds:
        return False
    db = await connect_db()
    try:
        await db.execute("DELETE FROM datasets WHERE id = ?", (dataset_id,))
        await db.commit()
    finally:
        await db.close()
    Path(ds["db_path"]).unlink(missing_ok=True)
    return True


def execute_readonly_sql_on_path(
    db_path: Path, sql: str, *, max_rows: int | None = None, timeout_sec: int | None = None
) -> dict[str, Any]:
    """Execute a validated read-only SQL query against a SQLite file with timeout and row cap."""
    settings = get_settings()
    validated = validate_readonly_sql(sql)
    cap = max_rows or settings.sql_max_rows
    timeout = timeout_sec or settings.sql_timeout_sec
    deadline = time.monotonic() + timeout

    def _check_timeout() -> int:
        return 1 if time.monotonic() > deadline else 0

    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=timeout)
    try:
        conn.execute("PRAGMA query_only = ON;")
        conn.set_progress_handler(_check_timeout, 1000)
        cur = conn.execute(validated)
        columns = [desc[0] for desc in (cur.description or [])]
        fetched = cur.fetchmany(cap + 1)
        truncated = len(fetched) > cap
        rows = [list(r) for r in fetched[:cap]]
    except sqlite3.OperationalError as exc:
        if "interrupted" in str(exc).lower():
            raise TimeoutError(f"SQL query exceeded {timeout}s timeout.") from exc
        raise
    finally:
        conn.close()

    return {
        "sql": validated,
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "truncated": truncated,
    }


def format_rows_markdown(columns: list[str], rows: list[list[Any]], limit: int = 20) -> str:
    if not columns:
        return "(no columns)"
    header = "| " + " | ".join(columns) + " |"
    sep = "| " + " | ".join("---" for _ in columns) + " |"
    body = [
        "| " + " | ".join("" if v is None else str(v)[:80] for v in row) + " |"
        for row in rows[:limit]
    ]
    return "\n".join([header, sep, *body])


async def query_dataset_sql(
    dataset_id: str, sql: str, max_rows: int | None = None
) -> dict[str, Any]:
    ds = await get_dataset(dataset_id)
    if not ds:
        raise FileNotFoundError(f"Dataset '{dataset_id}' not found.")
    result = execute_readonly_sql_on_path(Path(ds["db_path"]), sql, max_rows=max_rows)
    result["dataset_id"] = dataset_id
    result["dataset_name"] = ds["name"]
    result["markdown_preview"] = format_rows_markdown(result["columns"], result["rows"])
    return result


async def describe_available_datasets(dataset_ids: list[str] | None = None) -> list[dict[str, Any]]:
    all_ds = await list_datasets()
    if dataset_ids:
        id_set = set(dataset_ids)
        return [d for d in all_ds if d["id"] in id_set]
    return all_ds


async def gather_sql_schema_evidence(
    sub_question_code: str, dataset_ids: list[str] | None = None
) -> list[EvidenceRecord]:
    """Provide dataset schema summaries and sample rows as baseline SQL evidence."""
    datasets = await describe_available_datasets(dataset_ids)
    records: list[EvidenceRecord] = []
    for ds in datasets:
        for tbl_name, cols in ds["tables"].items():
            row_count = ds["row_counts"].get(tbl_name, 0)
            col_summary = ", ".join(f"{c['name']} ({c['type']})" for c in cols)
            try:
                sample = execute_readonly_sql_on_path(
                    Path(ds["db_path"]),
                    f'SELECT * FROM "{tbl_name}" LIMIT 10',
                    max_rows=10,
                )
                md = format_rows_markdown(sample["columns"], sample["rows"], limit=10)
            except Exception as exc:
                md = f"(sample failed: {exc})"
            excerpt = f"Dataset: {ds['name']} | Table: {tbl_name} | Rows: {row_count}\nColumns: {col_summary}\n\nSample:\n{md}"
            records.append(
                EvidenceRecord(
                    sub_question_code=sub_question_code,
                    source_type="sql",
                    source_name=f"SQL Sandbox ({ds['name']})",
                    title=f"Table `{tbl_name}` ({row_count} rows)",
                    url=None,
                    snippet=excerpt[:450],
                    full_excerpt=excerpt[:2500],
                    content_hash=compute_content_hash(f"sql|{ds['id']}|{tbl_name}|{row_count}"),
                    metadata={
                        "dataset_id": ds["id"],
                        "table_name": tbl_name,
                        "row_count": row_count,
                        "columns": cols,
                    },
                    credibility_tier="dataset",
                    relevance_score=0.75,
                )
            )
    return records
