"""Tests for ephemeral private sessions, cross-session isolation, hard wipe, and 6-hour TTL purge."""

from __future__ import annotations

from datetime import datetime, timedelta, UTC
from pathlib import Path

import httpx

from app.db import repository as repo
from app.db.database import connect_db
from app.db.demo_seed import seed_demo_if_empty
from app.db.sessions import create_session, purge_expired_sessions
from app.main import app


async def test_session_isolation_wipe_and_ttl(temp_data_dir):
    await seed_demo_if_empty()

    # Plaintext token & passphrase must never appear in SQLite
    sess_a = await create_session("alice", passphrase="super-secret-passphrase")
    db = await connect_db()
    try:
        cur = await db.execute("SELECT * FROM sessions WHERE id = ?", (sess_a["session_id"],))
        row = dict(await cur.fetchone())
    finally:
        await db.close()
    assert row["token_hash"] != sess_a["token"]
    assert "super-secret-passphrase" not in str(row)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        h_a = {"X-Session-Token": sess_a["token"]}
        sess_b = (await client.post("/api/session", json={"display_name": "bob"})).json()
        h_b = {"X-Session-Token": sess_b["token"]}

        # Guest sees demo report freely
        r_guest = await client.get("/api/investigations/inv_demo_solar_wind")
        assert r_guest.status_code == 200
        assert r_guest.json()["is_demo"] is True

        # Alice creates a private investigation & uploads a dataset
        inv_a = await repo.create_investigation(
            "Alice private topic", {"enabled_sources": ["web"]}, session_id=sess_a["session_id"]
        )
        r_ds = await client.post(
            "/api/sources/datasets",
            headers=h_a,
            files={"file": ("private.csv", b"k,v\na,1\n", "text/csv")},
        )
        assert r_ds.status_code == 200
        ds_id = r_ds.json()["id"]
        ds_record = await repo.get_dataset(ds_id)
        assert ds_record is not None and Path(ds_record["db_path"]).exists()

        # Bob CANNOT read or delete Alice's investigation or dataset
        assert (await client.get(f"/api/investigations/{inv_a['id']}", headers=h_b)).status_code == 404
        assert (await client.delete(f"/api/investigations/{inv_a['id']}", headers=h_b)).status_code == 404
        assert (await client.delete(f"/api/sources/datasets/{ds_id}", headers=h_b)).status_code == 404

        # Alice wipes & logs out -> her DB rows, physical CSV DB file, and session vanish
        r_wipe = await client.post("/api/session/wipe", headers=h_a)
        assert r_wipe.status_code == 200
        assert r_wipe.json()["wiped"] is True
        assert await repo.get_investigation_detail(inv_a["id"]) is None
        assert not Path(ds_record["db_path"]).exists()
        assert (await client.get("/api/session/me", headers=h_a)).status_code == 401

        # Demo report and Bob's session are completely untouched
        assert (await client.get("/api/investigations/inv_demo_solar_wind")).status_code == 200
        assert (await client.get("/api/session/me", headers=h_b)).status_code == 200

        # Expire Bob past 6-hour TTL and verify auto-purge deletes him
        past_iso = (datetime.now(UTC) - timedelta(hours=7)).isoformat()
        db = await connect_db()
        try:
            await db.execute(
                "UPDATE sessions SET expires_at = ? WHERE id = ?", (past_iso, sess_b["session_id"])
            )
            await db.commit()
        finally:
            await db.close()
        purged = await purge_expired_sessions()
        assert purged == 1
        assert (await client.get("/api/session/me", headers=h_b)).status_code == 401
