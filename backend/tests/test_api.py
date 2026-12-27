"""FastAPI integration tests for health, sources, SQL sandbox, and report exports."""

from __future__ import annotations

import httpx

from app.db import repository as repo
from app.db.models import EvidenceRecord
from app.main import app


async def test_api_sources_and_export(temp_data_dir):
    inv = await repo.create_investigation("Test export question", {"enabled_sources": ["web"]})
    await repo.replace_evidence(
        inv["id"],
        [
            EvidenceRecord(
                id="E-001",
                source_type="web",
                source_name="Example",
                title="Sample Source",
                url="https://example.com/report",
                snippet="Verified sample snippet.",
                content_hash="abc123",
            )
        ],
    )
    await repo.update_investigation(
        inv["id"],
        status="completed",
        report_markdown="## Executive Summary\nSample finding verified [E-001].",
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Guest can see public/demo investigations & export them
        r_list = await client.get("/api/investigations")
        assert r_list.status_code == 200
        assert any(i["id"] == inv["id"] for i in r_list.json()["items"])

        for fmt in ("md", "json", "html"):
            r_exp = await client.get(f"/api/investigations/{inv['id']}/export?format={fmt}")
            assert r_exp.status_code == 200
            assert "E-001" in r_exp.text

        # Uploading datasets requires an ephemeral private session
        r_unauth = await client.post(
            "/api/sources/datasets",
            files={"file": ("sales.csv", b"region,amount\nNorth,100\n", "text/csv")},
        )
        assert r_unauth.status_code == 401

        r_sess = await client.post("/api/session", json={"display_name": "tester"})
        assert r_sess.status_code == 200
        headers = {"X-Session-Token": r_sess.json()["token"]}

        # Upload CSV dataset and run safe SQL inside session
        r_up = await client.post(
            "/api/sources/datasets",
            headers=headers,
            files={"file": ("sales.csv", b"region,amount\nNorth,100\nSouth,250\n", "text/csv")},
        )
        assert r_up.status_code == 200
        ds_id = r_up.json()["id"]

        r_q = await client.post(
            f"/api/sources/datasets/{ds_id}/query",
            headers=headers,
            json={"sql": "SELECT SUM(amount) AS total FROM sales"},
        )
        assert r_q.status_code == 200
        assert r_q.json()["rows"][0][0] == 350

        r_bad = await client.post(
            f"/api/sources/datasets/{ds_id}/query",
            headers=headers,
            json={"sql": "DROP TABLE sales"},
        )
        assert r_bad.status_code == 400


async def test_demo_seed_idempotent(temp_data_dir):
    from app.db.demo_seed import seed_demo_if_empty

    assert await seed_demo_if_empty() is True
    # Running a second time must not duplicate or overwrite existing data
    assert await seed_demo_if_empty() is False
    detail = await repo.get_investigation_detail("inv_demo_solar_wind")
    assert detail is not None
    assert detail["status"] == "completed"
    assert len(detail["evidence"]) >= 10
    assert detail["audit"]["passed"] is True
    assert detail["latest_eval"] is not None
