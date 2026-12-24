"""
JalNetra (WaterWatch Intelligence) — FastAPI Backend Server
Serves REST APIs backed by SQLite (jalnetra.db), DeepSeek AI endpoints,
What-If Budget Optimizer, Read-Only SQL Lab, Power BI Asset Downloads,
and the interactive 6-page Web Control Room UI.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.analytics_engine import run_budget_simulator
from backend.config import (
    DB_PATH,
    FRONTEND_DIR,
    POWERBI_DATA_DIR,
    POWERBI_DIR,
    SQL_DIR,
    config,
)
from backend.database import (
    SQLSafetyError,
    execute_safe_select,
    fetch_all,
    fetch_one,
    get_conn,
)
from backend.deepseek_service import (
    generate_root_cause_brief,
    nl_to_sql_copilot,
    parse_complaint,
)

app = FastAPI(
    title="JalNetra — Smart Non-Revenue Water & Ghost-Leak Intelligence API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Pydantic Models
# ---------------------------------------------------------------------------
class ComplaintIn(BaseModel):
    raw_text: str = Field(..., min_length=6, max_length=600)
    dma_id: str | None = None
    landmark: str | None = None
    channel: str = Field(default="WhatsApp")


class SQLRunIn(BaseModel):
    sql: str = Field(..., min_length=6, max_length=6000)


class CopilotIn(BaseModel):
    question: str = Field(..., min_length=3, max_length=400)


class DeepSeekConfigIn(BaseModel):
    api_key: str = Field(default="", max_length=256)
    model: str = Field(default="deepseek-chat", max_length=80)
    base_url: str = Field(default="https://api.deepseek.com", max_length=160)
    persist: bool = False


class SimulatorIn(BaseModel):
    budget_lakhs: float = Field(default=5.0, ge=0.5, le=30.0)
    strategy: str = Field(default="roi")


# ---------------------------------------------------------------------------
# Showcase SQL Library (mirrors sql/03_showcase_queries_sqlite.sql)
# ---------------------------------------------------------------------------
def _load_showcase_queries() -> list[dict[str, str]]:
    items = [
        ("Q1", "Pareto 80/20 Ghost Water Loss", "CTEs + Window Running Share",
         """WITH dma_loss AS (
    SELECT dma_id, dma_name, city_zone,
           ROUND(SUM(nrw_volume_ml), 2) AS total_nrw_ml,
           ROUND(SUM(total_nrw_rev_loss_inr) / 100000.0, 2) AS rev_loss_lakhs
    FROM vw_dma_water_balance_monthly
    GROUP BY dma_id, dma_name, city_zone
)
SELECT dma_id, dma_name, city_zone, total_nrw_ml, rev_loss_lakhs,
       ROUND(total_nrw_ml * 100.0 / SUM(total_nrw_ml) OVER (), 2) AS share_pct,
       ROUND(SUM(total_nrw_ml) OVER (ORDER BY total_nrw_ml DESC ROWS UNBOUNDED PRECEDING)
             * 100.0 / SUM(total_nrw_ml) OVER (), 2) AS cum_share_pct
FROM dma_loss
ORDER BY total_nrw_ml DESC;"""),
        ("Q2", "Real Physical vs Apparent Commercial Loss", "IWA Balance by Zone",
         """SELECT city_zone,
       ROUND(SUM(system_input_ml), 2) AS input_ml,
       ROUND(SUM(billed_authorized_ml), 2) AS billed_ml,
       ROUND(SUM(apparent_loss_ml), 2) AS apparent_ml,
       ROUND(SUM(real_physical_loss_ml), 2) AS real_physical_ml,
       ROUND(SUM(nrw_volume_ml) * 100.0 / SUM(system_input_ml), 2) AS nrw_pct,
       ROUND(SUM(real_loss_prod_cost_inr) / 100000.0, 2) AS physical_loss_lakhs
FROM vw_dma_water_balance_monthly
WHERE year_month = (SELECT MAX(year_month) FROM vw_dma_water_balance_monthly)
GROUP BY city_zone
ORDER BY nrw_pct DESC;"""),
        ("Q3", "Fix-First Priority Queue (ROI Ranked)", "RANK() + NTILE(4)",
         """SELECT dispatch_rank, dma_id, dma_name, anomaly_type, repair_urgency_tier,
       priority_score, mnf_pct_above_baseline, est_daily_leak_kl,
       ROUND(est_daily_rev_loss_inr, 0) AS daily_rev_loss_inr,
       liters_saved_per_day_per_inr, est_payback_days
FROM vw_prioritized_dispatch_queue
ORDER BY dispatch_rank;"""),
        ("Q4", "Phantom / Failed-Fix Contractor Audit", "Pre/Post 7d MNF Delta",
         """SELECT work_order_id, dma_name, contractor_name, issue_type, completed_date,
       repair_cost_inr, pre_7d_mnf_lph, post_7d_mnf_lph,
       mnf_reduction_pct, verified_saved_kl_per_day, audit_verdict
FROM vw_repair_roi_verification
ORDER BY CASE audit_verdict
    WHEN 'PHANTOM_OR_FAILED_FIX' THEN 1
    WHEN 'PARTIAL_FIX' THEN 2
    WHEN 'PENDING_VERIFICATION' THEN 3
    WHEN 'VERIFIED_EFFECTIVE' THEN 4
    ELSE 5 END, repair_cost_inr DESC;"""),
        ("Q5", "Early-Warning Advantage (SQL vs Citizens)", "Lead-Time Proof",
         """SELECT dma_id, dma_name, city_zone, first_sql_alert_date, first_complaint_date,
       early_warning_lead_days, total_alert_days, peak_mnf_excess_pct, total_complaints
FROM vw_complaint_leak_corroboration
ORDER BY early_warning_lead_days DESC;"""),
        ("Q6", "Sewage-Ingress Health Risk Events", "Pressure × Chlorine Join",
         """SELECT date_key, dma_id, dma_name, sampling_point, residual_chlorine_mg_l,
       turbidity_ntu, min_pressure_bar, coliform_detected, ingress_risk_level
FROM vw_contamination_risk_events
WHERE ingress_risk_level IN ('CRITICAL_INGRESS_RISK', 'HIGH_WATCH')
ORDER BY coliform_detected DESC, date_key DESC
LIMIT 20;"""),
        ("Q7", "Contractor Performance Scorecard", "Savings per Rupee",
         """SELECT contractor_name, COUNT(*) AS closed_orders,
       SUM(CASE WHEN audit_verdict = 'VERIFIED_EFFECTIVE' THEN 1 ELSE 0 END) AS verified_fixes,
       SUM(CASE WHEN audit_verdict = 'PHANTOM_OR_FAILED_FIX' THEN 1 ELSE 0 END) AS failed_fixes,
       ROUND(SUM(repair_cost_inr) / 100000.0, 2) AS billed_lakhs,
       ROUND(SUM(verified_saved_kl_per_day), 1) AS saved_kl_day,
       ROUND(SUM(verified_saved_kl_per_day) * 1000.0 / MAX(SUM(repair_cost_inr), 1), 3) AS liters_per_inr
FROM vw_repair_roi_verification
WHERE contractor_status = 'CLOSED'
GROUP BY contractor_name
ORDER BY failed_fixes DESC, liters_per_inr ASC;"""),
        ("Q8", "Hourly Signature: Silent Leak vs Illegal Tap", "Diurnal Pivot",
         """SELECT t.hour_of_day,
       ROUND(AVG(CASE WHEN t.dma_id = 'DMA-03' THEN t.inflow_lph END), 0) AS silent_leak_dma03,
       ROUND(AVG(CASE WHEN t.dma_id = 'DMA-07' THEN t.inflow_lph END), 0) AS illegal_tap_dma07,
       ROUND(AVG(CASE WHEN t.dma_id = 'DMA-15' THEN t.inflow_lph END), 0) AS healthy_dma15
FROM flow_pressure_telemetry t
WHERE t.date_key >= date((SELECT MAX(date_key) FROM dim_date), '-14 day')
GROUP BY t.hour_of_day
ORDER BY t.hour_of_day;"""),
        ("Q9", "Pipe Material & Age Burst Correlation", "Asset Risk Profile",
         """SELECT material, COUNT(*) AS segments,
       ROUND(AVG(2026 - install_year), 1) AS avg_age_yrs,
       SUM(historical_bursts_3yr) AS total_bursts_3yr,
       ROUND(AVG(condition_score), 1) AS avg_condition_score,
       ROUND(SUM(replacement_cost_inr) / 10000000.0, 2) AS capex_cr
FROM pipe_segments
GROUP BY material
ORDER BY total_bursts_3yr DESC;"""),
        ("Q10", "Energy & CO2 Wasted Pumping Leaks", "Sustainability Audit",
         """SELECT city_zone,
       ROUND(SUM(est_daily_leak_kl) / 1000.0, 3) AS daily_leak_mld,
       ROUND(SUM(est_daily_leak_kl) * 0.42, 0) AS wasted_kwh_day,
       ROUND(SUM(est_wasted_co2_kg) * 365.0 / 1000.0, 1) AS annual_co2_tonnes,
       ROUND(SUM(est_daily_prod_loss_inr) * 365.0 / 100000.0, 2) AS annual_prod_cost_lakhs
FROM vw_prioritized_dispatch_queue
GROUP BY city_zone
ORDER BY annual_co2_tonnes DESC;"""),
    ]
    return [
        {"id": i, "title": t, "badge": b, "sql": s}
        for i, t, b, s in items
    ]


# ---------------------------------------------------------------------------
# Health & Settings Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/health")
def api_health() -> dict[str, Any]:
    row = fetch_one("SELECT COUNT(*) AS tel_rows, MAX(date_key) AS latest_date FROM flow_pressure_telemetry")
    return {
        "status": "ok",
        "database": str(DB_PATH.name),
        "telemetry_rows": row["tel_rows"] if row else 0,
        "latest_date": row["latest_date"] if row else None,
        "ai": config.public_status(),
    }


@app.get("/api/config/ai")
def api_get_ai_config() -> dict[str, Any]:
    return config.public_status()


@app.post("/api/config/ai")
def api_update_ai_config(payload: DeepSeekConfigIn) -> dict[str, Any]:
    return config.update_deepseek(
        api_key=payload.api_key,
        model=payload.model,
        base_url=payload.base_url,
        persist=payload.persist,
    )


# ---------------------------------------------------------------------------
# Page 1: Executive Overview (IWA Water Balance)
# ---------------------------------------------------------------------------
@app.get("/api/overview")
def api_overview(city_zone: str = Query(default="ALL")) -> dict[str, Any]:
    zone_filter = ""
    params: tuple[Any, ...] = ()
    if city_zone and city_zone.upper() != "ALL":
        zone_filter = " AND city_zone = ?"
        params = (city_zone,)

    latest_ym = fetch_one("SELECT MAX(year_month) AS ym FROM vw_dma_water_balance_monthly")["ym"]
    latest_dt = fetch_one("SELECT MAX(date_key) AS dt FROM dim_date")["dt"]

    wb = fetch_one(
        f"""SELECT
                ROUND(SUM(system_input_ml), 2) AS input_ml,
                ROUND(SUM(billed_authorized_ml), 2) AS billed_ml,
                ROUND(SUM(unbilled_authorized_ml), 2) AS unbilled_ml,
                ROUND(SUM(apparent_loss_ml), 2) AS apparent_ml,
                ROUND(SUM(apparent_loss_meter_ml), 2) AS apparent_meter_ml,
                ROUND(SUM(apparent_loss_theft_ml), 2) AS apparent_theft_ml,
                ROUND(SUM(real_physical_loss_ml), 2) AS real_ml,
                ROUND(SUM(nrw_volume_ml), 2) AS nrw_ml,
                ROUND(SUM(nrw_volume_ml) * 100.0 / NULLIF(SUM(system_input_ml), 0), 1) AS nrw_pct,
                ROUND(SUM(total_nrw_rev_loss_inr) / 100000.0, 2) AS rev_loss_lakhs,
                ROUND(SUM(real_loss_prod_cost_inr) / 100000.0, 2) AS prod_loss_lakhs,
                SUM(stuck_meters_count) AS stuck_meters,
                SUM(tampered_meters_count) AS tampered_meters
            FROM vw_dma_water_balance_monthly
            WHERE year_month = ? {zone_filter}""",
        (latest_ym, *params),
    )

    daily_stats = fetch_one(
        f"""SELECT
                ROUND(SUM(est_daily_leak_kl), 1) AS daily_leak_kl,
                ROUND(SUM(est_daily_rev_loss_inr), 0) AS daily_rev_loss_inr,
                ROUND(SUM(est_daily_prod_loss_inr), 0) AS daily_prod_loss_inr,
                ROUND(SUM(est_wasted_co2_kg) * 365.0 / 1000.0, 1) AS annual_co2_tonnes,
                SUM(CASE WHEN anomaly_type <> 'NORMAL' THEN 1 ELSE 0 END) AS active_anomalies,
                SUM(CASE WHEN repair_urgency_tier IN ('P1_CRITICAL', 'P2_HIGH') THEN 1 ELSE 0 END) AS urgent_dmas,
                SUM(CASE WHEN recent_coliform = 1 THEN 1 ELSE 0 END) AS coliform_zones
            FROM vw_prioritized_dispatch_queue
            WHERE 1=1 {zone_filter}""",
        params,
    )

    repair_kpis = fetch_one(
        f"""SELECT
                SUM(CASE WHEN audit_verdict = 'PHANTOM_OR_FAILED_FIX' THEN 1 ELSE 0 END) AS failed_fixes,
                SUM(CASE WHEN audit_verdict = 'VERIFIED_EFFECTIVE' THEN 1 ELSE 0 END) AS verified_fixes,
                ROUND(SUM(CASE WHEN audit_verdict IN ('VERIFIED_EFFECTIVE', 'PARTIAL_FIX') THEN verified_saved_kl_per_day ELSE 0 END), 1) AS verified_saved_kl_day,
                ROUND(SUM(CASE WHEN audit_verdict = 'PHANTOM_OR_FAILED_FIX' THEN repair_cost_inr ELSE 0 END) / 100000.0, 2) AS failed_spend_lakhs
            FROM vw_repair_roi_verification
            WHERE 1=1 {zone_filter}""",
        params,
    )

    # 90-day city-wide daily MNF vs Baseline trend
    trend = fetch_all(
        f"""SELECT
                date_key,
                ROUND(SUM(mnf_lph) / 1000.0, 1) AS total_mnf_m3h,
                ROUND(SUM(baseline_mnf_lph) / 1000.0, 1) AS total_base_m3h,
                ROUND(SUM(est_daily_leak_kl), 1) AS leak_kl
            FROM vw_mnf_daily_anomalies
            WHERE 1=1 {zone_filter}
            GROUP BY date_key
            ORDER BY date_key""",
        params,
    )

    # Zone split for stacked bar
    by_zone = fetch_all(
        """SELECT
                city_zone,
                ROUND(SUM(billed_authorized_ml), 2) AS billed_ml,
                ROUND(SUM(unbilled_authorized_ml), 2) AS unbilled_ml,
                ROUND(SUM(apparent_loss_ml), 2) AS apparent_ml,
                ROUND(SUM(real_physical_loss_ml), 2) AS real_ml,
                ROUND(SUM(nrw_volume_ml) * 100.0 / NULLIF(SUM(system_input_ml), 0), 1) AS nrw_pct
           FROM vw_dma_water_balance_monthly
           WHERE year_month = ?
           GROUP BY city_zone
           ORDER BY nrw_pct DESC""",
        (latest_ym,),
    )

    # DMA grid map / leaderboard
    dmas = fetch_all(
        f"""SELECT
                q.*,
                wb.nrw_pct,
                wb.real_physical_loss_ml,
                wb.apparent_loss_ml
            FROM vw_prioritized_dispatch_queue q
            LEFT JOIN vw_dma_water_balance_monthly wb
              ON wb.dma_id = q.dma_id AND wb.year_month = ?
            WHERE 1=1 {zone_filter.replace('city_zone', 'q.city_zone')}
            ORDER BY q.dispatch_rank""",
        (latest_ym, *params),
    )

    # Early warning lead average
    ew = fetch_all(
        "SELECT dma_id, dma_name, early_warning_lead_days, first_sql_alert_date, first_complaint_date FROM vw_complaint_leak_corroboration WHERE early_warning_lead_days > 0 ORDER BY early_warning_lead_days DESC"
    )
    avg_lead = round(sum(x["early_warning_lead_days"] for x in ew) / len(ew), 1) if ew else 0

    return {
        "latest_month": latest_ym,
        "latest_date": latest_dt,
        "city_zone": city_zone,
        "kpis": {
            **(wb or {}),
            **(daily_stats or {}),
            **(repair_kpis or {}),
            "avg_early_warning_days": avg_lead,
        },
        "water_balance_waterfall": [
            {"label": "System Input", "value": wb["input_ml"], "type": "total"},
            {"label": "Billed Auth", "value": -wb["billed_ml"], "type": "good"},
            {"label": "Unbilled Auth", "value": -wb["unbilled_ml"], "type": "neutral"},
            {"label": "Apparent Loss", "value": -wb["apparent_ml"], "type": "warn"},
            {"label": "Real Physical Loss", "value": wb["real_ml"], "type": "bad_end"},
        ],
        "daily_trend": trend,
        "by_zone": by_zone,
        "dmas": dmas,
        "early_warnings": ew,
    }


# ---------------------------------------------------------------------------
# Page 2: Ghost-Leak Radar (MNF Anomaly Engine & DMA Deep-Dive)
# ---------------------------------------------------------------------------
@app.get("/api/anomalies")
def api_anomalies(anomaly_type: str = Query(default="ALL")) -> dict[str, Any]:
    rows = fetch_all("SELECT * FROM vw_prioritized_dispatch_queue ORDER BY dispatch_rank")
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["anomaly_type"]] = counts.get(r["anomaly_type"], 0) + 1
    filtered = rows if anomaly_type.upper() == "ALL" else [r for r in rows if r["anomaly_type"] == anomaly_type.upper()]

    # Hourly signature comparison (Silent Leak DMA-03 vs Illegal Tap DMA-07 vs Healthy DMA-15)
    signatures = fetch_all(
        """SELECT
                hour_of_day,
                ROUND(AVG(CASE WHEN dma_id = 'DMA-03' THEN inflow_lph END), 0) AS silent_leak_lph,
                ROUND(AVG(CASE WHEN dma_id = 'DMA-07' THEN inflow_lph END), 0) AS illegal_tap_lph,
                ROUND(AVG(CASE WHEN dma_id = 'DMA-14' THEN inflow_lph END), 0) AS meter_drift_lph,
                ROUND(AVG(CASE WHEN dma_id = 'DMA-15' THEN inflow_lph END), 0) AS healthy_lph
           FROM flow_pressure_telemetry
           WHERE date_key >= date((SELECT MAX(date_key) FROM dim_date), '-14 day')
           GROUP BY hour_of_day
           ORDER BY hour_of_day"""
    )

    corroboration = fetch_all("SELECT * FROM vw_complaint_leak_corroboration ORDER BY early_warning_lead_days DESC")

    return {
        "counts": counts,
        "rows": filtered,
        "all_rows": rows,
        "hourly_signatures": signatures,
        "early_warning": corroboration,
    }


@app.get("/api/dmas/{dma_id}/detail")
def api_dma_detail(dma_id: str) -> dict[str, Any]:
    dma_id = dma_id.upper()
    dma = fetch_one("SELECT * FROM vw_prioritized_dispatch_queue WHERE dma_id = ?", (dma_id,))
    if not dma:
        raise HTTPException(status_code=404, detail=f"DMA '{dma_id}' not found.")

    series = fetch_all(
        """SELECT date_key, mnf_lph, baseline_mnf_lph, roll14_mnf_avg,
                  night_pressure_bar, min_pressure_bar, avg_chlorine_mg_l,
                  est_daily_leak_kl, anomaly_type, severity_level, rolling_z_score
           FROM vw_mnf_daily_anomalies
           WHERE dma_id = ?
           ORDER BY date_key""",
        (dma_id,),
    )
    hourly = fetch_all(
        """SELECT hour_of_day,
                  ROUND(AVG(inflow_lph), 0) AS inflow_lph,
                  ROUND(AVG(estimated_consumption_lph), 0) AS est_cons_lph,
                  ROUND(AVG(pressure_bar), 2) AS pressure_bar
           FROM flow_pressure_telemetry
           WHERE dma_id = ? AND date_key >= date((SELECT MAX(date_key) FROM dim_date), '-14 day')
           GROUP BY hour_of_day
           ORDER BY hour_of_day""",
        (dma_id,),
    )
    pipes = fetch_all("SELECT * FROM pipe_segments WHERE dma_id = ? ORDER BY condition_score ASC", (dma_id,))
    complaints = fetch_all("SELECT * FROM citizen_complaints WHERE dma_id = ? ORDER BY date_key DESC LIMIT 12", (dma_id,))
    repairs = fetch_all("SELECT * FROM vw_repair_roi_verification WHERE dma_id = ? ORDER BY reported_date DESC", (dma_id,))
    wq = fetch_all("SELECT * FROM vw_contamination_risk_events WHERE dma_id = ? ORDER BY date_key DESC LIMIT 10", (dma_id,))
    return {
        "dma": dma,
        "daily_series": series,
        "hourly_profile": hourly,
        "pipes": pipes,
        "recent_complaints": complaints,
        "repairs": repairs,
        "recent_wq": wq,
    }


@app.post("/api/brief/{dma_id}")
async def api_root_cause_brief(dma_id: str) -> dict[str, Any]:
    detail = api_dma_detail(dma_id)
    brief = await generate_root_cause_brief(detail)
    return {"dma_id": dma_id.upper(), "dma_name": detail["dma"]["dma_name"], **brief}


# ---------------------------------------------------------------------------
# Page 3: Citizen Complaints AI Triage & Contamination Ingress
# ---------------------------------------------------------------------------
@app.get("/api/complaints")
def api_list_complaints(
    category: str = Query(default="ALL"),
    dma_id: str = Query(default="ALL"),
    contam_only: bool = Query(default=False),
) -> dict[str, Any]:
    where = ["1=1"]
    params: list[Any] = []
    if category and category.upper() != "ALL":
        where.append("c.ai_category = ?")
        params.append(category.upper())
    if dma_id and dma_id.upper() != "ALL":
        where.append("c.dma_id = ?")
        params.append(dma_id.upper())
    if contam_only:
        where.append("c.contamination_flag = 1")

    rows = fetch_all(
        f"""SELECT c.*, z.dma_name, z.city_zone
            FROM citizen_complaints c
            JOIN zones_dma z ON z.dma_id = c.dma_id
            WHERE {' AND '.join(where)}
            ORDER BY c.created_at DESC, c.complaint_id DESC
            LIMIT 120""",
        tuple(params),
    )
    by_cat = fetch_all(
        """SELECT ai_category, COUNT(*) AS cnt, ROUND(AVG(ai_severity), 2) AS avg_sev, SUM(contamination_flag) AS contam
           FROM citizen_complaints GROUP BY ai_category ORDER BY cnt DESC"""
    )
    wq_alerts = fetch_all(
        """SELECT * FROM vw_contamination_risk_events
           WHERE ingress_risk_level <> 'NORMAL'
           ORDER BY coliform_detected DESC, date_key DESC
           LIMIT 25"""
    )
    wq_trend = fetch_all(
        """SELECT date_key,
                  ROUND(AVG(residual_chlorine_mg_l), 2) AS avg_chlorine,
                  ROUND(AVG(min_pressure_bar), 2) AS avg_min_pressure
           FROM vw_contamination_risk_events
           WHERE dma_id = 'DMA-11'
           GROUP BY date_key
           ORDER BY date_key"""
    )
    return {
        "rows": rows,
        "by_category": by_cat,
        "water_quality_alerts": wq_alerts,
        "dma11_ingress_curve": wq_trend,
        "ai_mode": config.public_status()["mode"],
    }


@app.post("/api/complaints")
async def api_submit_complaint(payload: ComplaintIn) -> dict[str, Any]:
    parsed = await parse_complaint(payload.raw_text, payload.dma_id, payload.landmark)
    today = fetch_one("SELECT MAX(date_key) AS dt FROM dim_date")["dt"]
    now_str = f"{today} {datetime.now().strftime('%H:%M:%S')}"
    valid_channels = {"WhatsApp", "Helpline 1916", "Mobile App", "Portal"}
    channel = payload.channel if payload.channel in valid_channels else "WhatsApp"

    with get_conn(readonly=False) as conn:
        cur = conn.execute(
            """INSERT INTO citizen_complaints
               (dma_id, date_key, created_at, channel, landmark, raw_text, language_tag,
                ai_category, ai_severity, contamination_flag, ai_confidence, ai_summary,
                ai_recommended_action, extraction_source, resolution_status)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'OPEN')""",
            (
                parsed["dma_id"],
                today,
                now_str,
                channel,
                parsed["landmark"],
                payload.raw_text.strip(),
                parsed["language_tag"],
                parsed["ai_category"],
                parsed["ai_severity"],
                parsed["contamination_flag"],
                parsed["ai_confidence"],
                parsed["ai_summary"],
                parsed["ai_recommended_action"],
                parsed["extraction_source"],
            ),
        )
        new_id = cur.lastrowid
        conn.commit()

    dma_name = fetch_one("SELECT dma_name FROM zones_dma WHERE dma_id = ?", (parsed["dma_id"],))["dma_name"]
    return {
        "complaint_id": new_id,
        "dma_name": dma_name,
        "created_at": now_str,
        "raw_text": payload.raw_text.strip(),
        "channel": channel,
        **parsed,
    }


# ---------------------------------------------------------------------------
# Page 4: Repair ROI Audit & What-If Budget Simulator
# ---------------------------------------------------------------------------
@app.get("/api/repairs")
def api_repairs() -> dict[str, Any]:
    rows = fetch_all(
        """SELECT * FROM vw_repair_roi_verification
           ORDER BY CASE audit_verdict
               WHEN 'PHANTOM_OR_FAILED_FIX' THEN 1
               WHEN 'PARTIAL_FIX' THEN 2
               WHEN 'PENDING_VERIFICATION' THEN 3
               WHEN 'IN_PROGRESS' THEN 4
               WHEN 'VERIFIED_EFFECTIVE' THEN 5
               ELSE 6 END,
               repair_cost_inr DESC"""
    )
    scorecard = fetch_all(
        """SELECT contractor_name,
                  COUNT(*) AS total_closed,
                  SUM(CASE WHEN audit_verdict = 'VERIFIED_EFFECTIVE' THEN 1 ELSE 0 END) AS verified_fixes,
                  SUM(CASE WHEN audit_verdict = 'PARTIAL_FIX' THEN 1 ELSE 0 END) AS partial_fixes,
                  SUM(CASE WHEN audit_verdict = 'PHANTOM_OR_FAILED_FIX' THEN 1 ELSE 0 END) AS failed_fixes,
                  SUM(CASE WHEN audit_verdict = 'PREVENTIVE_OK' THEN 1 ELSE 0 END) AS preventive_ok,
                  ROUND(SUM(repair_cost_inr) / 100000.0, 2) AS billed_lakhs,
                  ROUND(SUM(verified_saved_kl_per_day), 1) AS saved_kl_day,
                  ROUND(SUM(verified_saved_kl_per_day) * 1000.0 / MAX(SUM(repair_cost_inr), 1), 3) AS liters_per_inr
           FROM vw_repair_roi_verification
           WHERE contractor_status = 'CLOSED'
           GROUP BY contractor_name
           ORDER BY failed_fixes DESC, liters_per_inr ASC"""
    )
    summary = {
        "failed_fixes": sum(1 for r in rows if r["audit_verdict"] == "PHANTOM_OR_FAILED_FIX"),
        "partial_fixes": sum(1 for r in rows if r["audit_verdict"] == "PARTIAL_FIX"),
        "verified_fixes": sum(1 for r in rows if r["audit_verdict"] == "VERIFIED_EFFECTIVE"),
        "wasted_inr": sum(float(r["repair_cost_inr"]) for r in rows if r["audit_verdict"] == "PHANTOM_OR_FAILED_FIX"),
        "saved_kl_day": round(sum(float(r["verified_saved_kl_per_day"]) for r in rows if r["audit_verdict"] in ("VERIFIED_EFFECTIVE", "PARTIAL_FIX")), 1),
    }
    return {"summary": summary, "rows": rows, "scorecard": scorecard}


@app.post("/api/simulator")
def api_simulator(payload: SimulatorIn) -> dict[str, Any]:
    return run_budget_simulator(payload.budget_lakhs, payload.strategy)


# ---------------------------------------------------------------------------
# Page 5: Live Read-Only SQL Lab
# ---------------------------------------------------------------------------
@app.get("/api/sql-showcase")
def api_sql_showcase() -> dict[str, Any]:
    return {"queries": _load_showcase_queries()}


@app.post("/api/sql-lab")
def api_sql_lab(payload: SQLRunIn) -> dict[str, Any]:
    try:
        return execute_safe_select(payload.sql, max_rows=250)
    except SQLSafetyError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"SQL Error: {exc}")


# ---------------------------------------------------------------------------
# Page 6: DeepSeek AI NL-to-SQL Copilot & Power BI Download Hub
# ---------------------------------------------------------------------------
@app.post("/api/copilot")
async def api_copilot(payload: CopilotIn) -> dict[str, Any]:
    try:
        return await nl_to_sql_copilot(payload.question)
    except SQLSafetyError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Copilot error: {exc}")


@app.get("/api/copilot/history")
def api_copilot_history() -> dict[str, Any]:
    rows = fetch_all(
        "SELECT log_id, created_at, task_type, user_prompt, generated_sql, execution_ms, row_count, engine_used, status FROM ai_copilot_logs ORDER BY log_id DESC LIMIT 20"
    )
    return {"rows": rows}


@app.get("/api/powerbi/assets")
def api_powerbi_assets() -> dict[str, Any]:
    csv_files = []
    if POWERBI_DATA_DIR.exists():
        for p in sorted(POWERBI_DATA_DIR.glob("*.csv")):
            csv_files.append({"name": p.name, "size_kb": round(p.stat().st_size / 1024.0, 1), "url": f"/api/export/csv/{p.name}"})
    kit_files = []
    for name, label in [
        ("JalNetra_Theme.json", "Power BI JSON Report Theme"),
        ("DAX_Measures.dax", "40+ Production DAX Measures"),
        ("PowerQuery_M_Scripts.pq", "Power Query M Scripts (CSV / SQLite / Postgres)"),
        ("POWERBI_BUILD_GUIDE.md", "Star-Schema ERD & 5-Page Build Guide"),
    ]:
        p = POWERBI_DIR / name
        if p.exists():
            kit_files.append({"name": name, "label": label, "size_kb": round(p.stat().st_size / 1024.0, 1), "url": f"/api/export/kit/{name}"})
    sql_files = []
    if SQL_DIR.exists():
        for p in sorted(SQL_DIR.glob("*.sql")):
            sql_files.append({"name": p.name, "size_kb": round(p.stat().st_size / 1024.0, 1), "url": f"/api/export/sql/{p.name}"})
    return {"csv_files": csv_files, "kit_files": kit_files, "sql_files": sql_files}


def _safe_file_response(base_dir: Path, filename: str, media_type: str | None = None) -> FileResponse:
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename.")
    target = (base_dir / filename).resolve()
    if not str(target).startswith(str(base_dir.resolve())) or not target.exists():
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(target, filename=filename, media_type=media_type)


@app.get("/api/export/csv/{filename}")
def api_export_csv(filename: str) -> FileResponse:
    return _safe_file_response(POWERBI_DATA_DIR, filename, "text/csv")


@app.get("/api/export/kit/{filename}")
def api_export_kit(filename: str) -> FileResponse:
    return _safe_file_response(POWERBI_DIR, filename)


@app.get("/api/export/sql/{filename}")
def api_export_sql(filename: str) -> FileResponse:
    return _safe_file_response(SQL_DIR, filename, "text/plain")


@app.post("/api/export/query-csv")
def api_export_query_csv(payload: SQLRunIn) -> StreamingResponse:
    try:
        res = execute_safe_select(payload.sql, max_rows=5000)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=res["columns"])
    writer.writeheader()
    writer.writerows(res["rows"])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=jalnetra_query_result.csv"},
    )


# ---------------------------------------------------------------------------
# Static Frontend SPA Serving
# ---------------------------------------------------------------------------
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        return JSONResponse({"message": "Frontend not built yet."})
    return FileResponse(index_file)
