"""Tests for read-only SQLite / CSV sandbox."""

from __future__ import annotations

import pytest

from app.tools.sql_sandbox import (
    UnsafeSQLError,
    ingest_dataset,
    query_dataset_sql,
    validate_readonly_sql,
)


@pytest.mark.parametrize(
    "bad_sql",
    [
        "DROP TABLE energy;",
        "DELETE FROM energy",
        "INSERT INTO energy VALUES (1)",
        "UPDATE energy SET value = 0",
        "ATTACH DATABASE '/tmp/x.db' AS x",
        "PRAGMA table_info(energy)",
        "SELECT 1; SELECT 2",
        "SELECT load_extension('evil')",
        "",
    ],
)
def test_validate_readonly_sql_blocks_dangerous_queries(bad_sql: str):
    with pytest.raises(UnsafeSQLError):
        validate_readonly_sql(bad_sql)


def test_validate_readonly_sql_allows_select_and_with():
    assert validate_readonly_sql("SELECT * FROM energy LIMIT 10;").startswith("SELECT")
    assert validate_readonly_sql("WITH cte AS (SELECT 1 AS x) SELECT * FROM cte").startswith("WITH")


async def test_ingest_csv_and_query_readonly(temp_data_dir):
    csv_bytes = b"Technology,Emissions_gCO2e,Capacity_Factor\nSolar PV,41,0.22\nOffshore Wind,12,0.45\nCoal,820,0.65\n"
    ds = await ingest_dataset("energy_compare.csv", csv_bytes, display_name="Energy Compare")
    assert "energy_compare" in ds["tables"]
    assert ds["row_counts"]["energy_compare"] == 3

    res = await query_dataset_sql(
        ds["id"],
        "SELECT technology, emissions_gco2e FROM energy_compare ORDER BY emissions_gco2e ASC",
    )
    assert res["row_count"] == 3
    assert res["rows"][0][0] == "Offshore Wind"
    assert res["rows"][0][1] == 12

    # Ensure mutation attempts are blocked
    with pytest.raises(UnsafeSQLError):
        await query_dataset_sql(ds["id"], "DELETE FROM energy_compare")
