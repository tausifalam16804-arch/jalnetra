"""Automated verification suite for JalNetra SQL, Power BI Kit, DeepSeek Fallback & FastAPI."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import DB_PATH, POWERBI_DATA_DIR, POWERBI_DIR
from backend.database import SQLSafetyError, validate_readonly_sql
from backend.main import app

client = TestClient(app)


def test_database_exists_and_row_counts():
    assert DB_PATH.exists(), "jalnetra.db should exist"
    conn = sqlite3.connect(DB_PATH)
    assert conn.execute("SELECT COUNT(*) FROM zones_dma").fetchone()[0] == 16
    assert conn.execute("SELECT COUNT(*) FROM dim_date").fetchone()[0] == 90
    assert conn.execute("SELECT COUNT(*) FROM flow_pressure_telemetry").fetchone()[0] == 34560
    assert conn.execute("SELECT COUNT(*) FROM pipe_segments").fetchone()[0] == 96
    assert conn.execute("SELECT COUNT(*) FROM monthly_billing").fetchone()[0] == 64
    fk_issues = conn.execute("PRAGMA foreign_key_check").fetchall()
    assert fk_issues == [], f"Foreign key violations found: {fk_issues}"
    conn.close()


def test_repair_date_integrity_trigger():
    conn = sqlite3.connect(DB_PATH)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            """INSERT INTO repair_work_orders VALUES
               ('WO-BAD', 'DMA-01', NULL, '2026-12-20', '2026-12-10', 'PINHOLE_LEAK',
                'CLAMP_PATCH', 'Test', 'Test', 1000, 1.0, 'CLOSED', 'invalid date order')"""
        )
    conn.close()


def test_all_anomaly_types_and_repair_verdicts():
    conn = sqlite3.connect(DB_PATH)
    latest_types = {
        r[0]
        for r in conn.execute(
            "SELECT DISTINCT anomaly_type FROM vw_prioritized_dispatch_queue"
        ).fetchall()
    }
    assert {"BURST_RISK", "SILENT_LEAK", "ILLEGAL_TAP", "METER_DRIFT", "NORMAL"}.issubset(latest_types)

    verdicts = {
        r[0]
        for r in conn.execute(
            "SELECT DISTINCT audit_verdict FROM vw_repair_roi_verification"
        ).fetchall()
    }
    assert {"VERIFIED_EFFECTIVE", "PHANTOM_OR_FAILED_FIX", "PARTIAL_FIX", "PREVENTIVE_OK"}.issubset(verdicts)

    lead_row = conn.execute(
        "SELECT early_warning_lead_days FROM vw_complaint_leak_corroboration WHERE dma_id='DMA-03'"
    ).fetchone()
    assert lead_row is not None and lead_row[0] >= 15
    conn.close()


@pytest.mark.parametrize(
    "bad_sql",
    [
        "DROP TABLE zones_dma;",
        "DELETE FROM citizen_complaints;",
        "UPDATE zones_dma SET ward_number = 1;",
        "PRAGMA table_info(zones_dma);",
        "SELECT * FROM zones_dma; DROP TABLE zones_dma;",
        "ATTACH DATABASE 'x.db' AS x;",
    ],
)
def test_sql_safety_guardrails_block_mutations(bad_sql: str):
    with pytest.raises(SQLSafetyError):
        validate_readonly_sql(bad_sql)


def test_powerbi_exports_and_theme_valid():
    expected = [
        "dim_date.csv",
        "dim_dma.csv",
        "dim_pipe.csv",
        "fact_daily_dma.csv",
        "fact_monthly_water_balance.csv",
        "fact_dispatch_priority.csv",
        "fact_repairs.csv",
        "fact_complaints.csv",
        "fact_water_quality.csv",
        "fact_hourly_telemetry.csv",
    ]
    for fname in expected:
        p = POWERBI_DATA_DIR / fname
        assert p.exists() and p.stat().st_size > 200, f"Missing/empty CSV: {fname}"

    theme = json.loads((POWERBI_DIR / "JalNetra_Theme.json").read_text(encoding="utf-8"))
    assert "dataColors" in theme and len(theme["dataColors"]) >= 5
    assert (POWERBI_DIR / "DAX_Measures.dax").stat().st_size > 1000
    assert (POWERBI_DIR / "PowerQuery_M_Scripts.pq").stat().st_size > 1000


def test_api_endpoints_and_hinglish_workflows():
    assert client.get("/").status_code == 200
    assert client.get("/api/health").json()["telemetry_rows"] == 34560

    ov = client.get("/api/overview?city_zone=ALL")
    assert ov.status_code == 200
    assert len(ov.json()["dmas"]) == 16

    an = client.get("/api/anomalies")
    assert an.status_code == 200
    assert len(an.json()["hourly_signatures"]) == 24

    det = client.get("/api/dmas/DMA-11/detail")
    assert det.status_code == 200
    assert det.json()["dma"]["anomaly_type"] == "BURST_RISK"

    brief = client.post("/api/brief/DMA-14")
    assert brief.status_code == 200
    assert "drift" in brief.json()["headline"].lower()

    # Read-only SQL Lab allows SELECT and rejects DROP
    ok_sql = client.post("/api/sql-lab", json={"sql": "SELECT dma_id, anomaly_type FROM vw_prioritized_dispatch_queue LIMIT 3"})
    assert ok_sql.status_code == 200 and ok_sql.json()["row_count"] == 3
    bad_sql = client.post("/api/sql-lab", json={"sql": "DROP TABLE zones_dma"})
    assert bad_sql.status_code == 400

    # Hinglish NL-to-SQL Copilot
    cop = client.post("/api/copilot", json={"question": "Which contractor repairs failed to cut night flow?"})
    assert cop.status_code == 200
    assert cop.json()["row_count"] >= 2
    assert "vw_repair_roi_verification" in cop.json()["sql"]

    # Budget Simulator
    sim = client.post("/api/simulator", json={"budget_lakhs": 4.0, "strategy": "roi"})
    assert sim.status_code == 200
    assert sim.json()["recommended"]["recoverable_kl_day"] > 0

    # Live Hinglish Complaint Submit + Clean up synthetic test row
    comp = client.post(
        "/api/complaints",
        json={"raw_text": "Sector-9 mein subah se ganda badbu aur mitti wala paani aa raha hai", "channel": "WhatsApp"},
    )
    assert comp.status_code == 200
    body = comp.json()
    assert body["ai_category"] == "CONTAMINATION"
    assert body["contamination_flag"] == 1
    assert body["dma_id"] == "DMA-11"
    # Clean up test row
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM citizen_complaints WHERE complaint_id = ?", (body["complaint_id"],))
    conn.commit()
    conn.close()

    # Power BI Asset downloads
    assert client.get("/api/export/csv/dim_dma.csv").status_code == 200
    assert client.get("/api/export/kit/JalNetra_Theme.json").status_code == 200
    assert client.get("/api/export/sql/02_views_sqlite.sql").status_code == 200
    assert client.get("/api/export/csv/../../.env").status_code in (400, 404)
