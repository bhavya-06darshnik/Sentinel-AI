"""Ephemeral private session manager with 6-hour inactivity TTL auto-wipe."""

from __future__ import annotations

import asyncio
import hashlib
import secrets
from datetime import datetime, timedelta, UTC
from pathlib import Path
from typing import Any

import aiosqlite

from app.config import get_settings
from app.db.database import connect_db

SESSION_TTL_HOURS = 6
DEMO_SESSION_ID = "demo"
PURGE_INTERVAL_SEC = 900  # Check for expired sessions every 15 minutes


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _hash_passphrase(passphrase: str, salt: str) -> str:
    return hashlib.scrypt(
        passphrase.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=2**12,
        r=8,
        p=1,
    ).hex()


async def create_session(display_name: str, passphrase: str = "") -> dict[str, Any]:
    """Create a fresh ephemeral session lasting 6 hours from last activity."""
    name = (display_name or "").strip()[:48] or "Guest"
    session_id = f"sess_{secrets.token_hex(8)}"
    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw_token)
    salt = secrets.token_hex(8)
    pass_hash = _hash_passphrase(passphrase, salt) if passphrase else ""
    now = _utc_now()
    expires = now + timedelta(hours=SESSION_TTL_HOURS)

    db = await connect_db()
    try:
        await db.execute(
            """
            INSERT INTO sessions
                (id, display_name, token_hash, pass_salt, pass_hash, created_at, last_active_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                name,
                token_hash,
                salt if passphrase else "",
                pass_hash,
                now.isoformat(),
                now.isoformat(),
                expires.isoformat(),
            ),
        )
        await db.commit()
    finally:
        await db.close()

    return {
        "session_id": session_id,
        "display_name": name,
        "token": raw_token,
        "ttl_hours": SESSION_TTL_HOURS,
        "created_at": now.isoformat(),
        "expires_at": expires.isoformat(),
    }


async def resolve_session(raw_token: str | None) -> dict[str, Any] | None:
    """Validate an ephemeral session token, auto-wiping it if expired."""
    token = (raw_token or "").strip()
    if not token:
        return None
    token_hash = _hash_token(token)
    db = await connect_db()
    try:
        cur = await db.execute(
            "SELECT * FROM sessions WHERE token_hash = ?", (token_hash,)
        )
        row = await cur.fetchone()
        if not row:
            return None
        sess = dict(row)
    finally:
        await db.close()

    now = _utc_now()
    try:
        exp = datetime.fromisoformat(sess["expires_at"])
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=UTC)
    except Exception:
        exp = now - timedelta(seconds=1)

    if now >= exp:
        await wipe_session(sess["id"])
        return None

    # Slide the 6-hour inactivity window forward on active use
    new_exp = (now + timedelta(hours=SESSION_TTL_HOURS)).isoformat()
    db = await connect_db()
    try:
        await db.execute(
            "UPDATE sessions SET last_active_at = ?, expires_at = ? WHERE id = ?",
            (now.isoformat(), new_exp, sess["id"]),
        )
        await db.commit()
    finally:
        await db.close()

    return {
        "session_id": sess["id"],
        "display_name": sess["display_name"],
        "ttl_hours": SESSION_TTL_HOURS,
        "created_at": sess["created_at"],
        "last_active_at": now.isoformat(),
        "expires_at": new_exp,
    }


async def _wipe_checkpoints_for_session(session_id: str) -> None:
    cp_path = get_settings().checkpoint_db_path
    if not cp_path.exists():
        return
    prefix = f"{session_id}:%"
    try:
        async with aiosqlite.connect(cp_path) as cp_db:
            for tbl in ("checkpoints", "writes", "checkpoint_writes", "checkpoint_blobs"):
                try:
                    await cp_db.execute(f"DELETE FROM {tbl} WHERE thread_id LIKE ?", (prefix,))
                except Exception:
                    pass
            await cp_db.commit()
    except Exception:
        pass


async def wipe_session(session_id: str) -> dict[str, int]:
    """Hard-delete all investigations, docs, datasets, files, vectors, checkpoints, and session row."""
    if not session_id or session_id == DEMO_SESSION_ID:
        return {"investigations": 0, "documents": 0, "datasets": 0}

    doc_paths: list[Path] = []
    doc_ids: list[str] = []
    ds_paths: list[Path] = []

    db = await connect_db()
    try:
        cur = await db.execute(
            "SELECT id, storage_path FROM documents WHERE session_id = ?", (session_id,)
        )
        for row in await cur.fetchall():
            doc_ids.append(row["id"])
            doc_paths.append(Path(row["storage_path"]))

        cur = await db.execute(
            "SELECT db_path FROM datasets WHERE session_id = ?", (session_id,)
        )
        for row in await cur.fetchall():
            ds_paths.append(Path(row["db_path"]))

        # Delete child FTS5 rows explicitly (virtual table doesn't cascade)
        for did in doc_ids:
            await db.execute("DELETE FROM doc_chunks_fts WHERE doc_id = ?", (did,))

        inv_cur = await db.execute(
            "DELETE FROM investigations WHERE session_id = ?", (session_id,)
        )
        doc_cur = await db.execute(
            "DELETE FROM documents WHERE session_id = ?", (session_id,)
        )
        ds_cur = await db.execute(
            "DELETE FROM datasets WHERE session_id = ?", (session_id,)
        )
        await db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        await db.commit()
        counts = {
            "investigations": inv_cur.rowcount,
            "documents": doc_cur.rowcount,
            "datasets": ds_cur.rowcount,
        }
    finally:
        await db.close()

    # Delete physical uploaded files
    for p in (*doc_paths, *ds_paths):
        try:
            p.unlink(missing_ok=True)
        except Exception:
            pass

    # Delete ChromaDB vectors if present
    if doc_ids:
        try:
            import chromadb

            client = chromadb.PersistentClient(path=str(get_settings().chroma_dir))
            col = client.get_or_create_collection(name="investigation_docs")
            for did in doc_ids:
                col.delete(where={"doc_id": did})
        except Exception:
            pass

    # Delete LangGraph checkpoints for this session
    await _wipe_checkpoints_for_session(session_id)
    return counts


async def purge_expired_sessions() -> int:
    """Purge all sessions whose 6-hour inactivity TTL has elapsed."""
    now_iso = _utc_now().isoformat()
    db = await connect_db()
    try:
        cur = await db.execute(
            "SELECT id FROM sessions WHERE expires_at <= ?", (now_iso,)
        )
        expired_ids = [row["id"] for row in await cur.fetchall()]
    finally:
        await db.close()

    for sid in expired_ids:
        await wipe_session(sid)
    return len(expired_ids)


async def session_purge_loop() -> None:
    """Background loop auto-wiping expired ephemeral sessions."""
    while True:
        try:
            await purge_expired_sessions()
        except Exception:
            pass
        await asyncio.sleep(PURGE_INTERVAL_SEC)
