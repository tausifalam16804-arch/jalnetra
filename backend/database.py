"""SQLite access helpers with defense-in-depth read-only validation for SQL Lab & NL-to-SQL."""

from __future__ import annotations

import re
import sqlite3
import time
from contextlib import contextmanager
from typing import Any, Iterator

from backend.config import DB_PATH

FORBIDDEN_SQL_TOKENS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|DETACH|"
    r"PRAGMA|VACUUM|REINDEX|ANALYZE|GRANT|REVOKE|LOAD_EXTENSION|BEGIN|COMMIT|ROLLBACK|SAVEPOINT)\b",
    re.IGNORECASE,
)


class SQLSafetyError(ValueError):
    """Raised when a user- or LLM-supplied SQL query violates read-only guardrails."""


def _strip_sql_comments(sql: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    no_line = re.sub(r"--[^\n]*", " ", no_block)
    return no_line.strip()


def validate_readonly_sql(sql: str) -> str:
    """Allow strictly ONE read-only SELECT/WITH statement."""
    cleaned = _strip_sql_comments(sql)
    if not cleaned:
        raise SQLSafetyError("Query is empty.")
    # Allow a single trailing semicolon, disallow multi-statement injection
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if ";" in cleaned:
        raise SQLSafetyError("Only a single SQL statement is allowed.")
    # Remove single-quoted string literals before checking forbidden keywords
    without_literals = re.sub(r"'(?:''|[^'])*'", "''", cleaned)
    if not re.match(r"^(SELECT|WITH)\b", without_literals, re.IGNORECASE):
        raise SQLSafetyError("Only read-only SELECT or WITH queries are permitted.")
    match = FORBIDDEN_SQL_TOKENS.search(without_literals)
    if match:
        raise SQLSafetyError(f"Blocked SQL keyword: {match.group(1).upper()}. Read-only access only.")
    return cleaned


@contextmanager
def get_conn(readonly: bool = False) -> Iterator[sqlite3.Connection]:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found at {DB_PATH}. Run scripts/build_database.py first.")
    if readonly:
        uri = f"file:{DB_PATH.as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=10.0)
    else:
        conn = sqlite3.connect(DB_PATH, timeout=10.0)
        conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def fetch_all(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with get_conn(readonly=True) as conn:
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def fetch_one(sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    with get_conn(readonly=True) as conn:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None


def execute_safe_select(sql: str, max_rows: int = 500) -> dict[str, Any]:
    """Validate and execute a read-only SQL query using SQLite URI mode=ro."""
    safe_sql = validate_readonly_sql(sql)
    t0 = time.perf_counter()
    with get_conn(readonly=True) as conn:
        # Engine-level authorizer defense-in-depth (permits only READ/SELECT/FUNCTION)
        cur = conn.execute(safe_sql)
        columns = [d[0] for d in cur.description] if cur.description else []
        raw_rows = cur.fetchmany(max_rows + 1)
    truncated = len(raw_rows) > max_rows
    rows = [dict(zip(columns, r)) for r in raw_rows[:max_rows]]
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "sql": safe_sql + ";",
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "truncated": truncated,
        "execution_ms": elapsed_ms,
    }


def log_copilot_event(
    task_type: str,
    user_prompt: str,
    generated_sql: str | None,
    execution_ms: float | None,
    row_count: int | None,
    engine_used: str,
    status: str = "OK",
) -> None:
    from datetime import datetime
    with get_conn(readonly=False) as conn:
        conn.execute(
            """INSERT INTO ai_copilot_logs
               (created_at, task_type, user_prompt, generated_sql, execution_ms, row_count, engine_used, status)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                task_type,
                user_prompt[:500],
                generated_sql[:2000] if generated_sql else None,
                execution_ms,
                row_count,
                engine_used,
                status,
            ),
        )
        conn.commit()


def get_schema_prompt_summary() -> str:
    """Compact schema description injected into DeepSeek NL-to-SQL system prompt."""
    return """SQLite Database: jalnetra.db (Indraprastha Jal Board — 16 DMAs, 90 days 2026-09-26 to 2026-12-24)

Key Tables:
- dim_date(date_key, date_int, year_num, quarter_num, month_num, month_name, year_month, day_name, is_weekend, season_label)
- zones_dma(dma_id, dma_name, ward_number, city_zone, population_served, total_connections, primary_pipe_material, network_length_km, avg_pipe_age_yrs, target_nrw_pct, baseline_mnf_lph, avg_repair_cost_inr, water_prod_cost_per_kl, retail_tariff_per_kl, ward_engineer)
- pipe_segments(pipe_id, dma_id, street_landmark, material, diameter_mm, length_m, install_year, soil_corrosivity, historical_bursts_3yr, condition_score, replacement_cost_inr)
- flow_pressure_telemetry(dma_id, date_key, hour_of_day, recorded_at, inflow_lph, estimated_consumption_lph, pressure_bar, tank_level_pct, pump_kwh, sensor_status)
- monthly_billing(dma_id, year_month, system_input_ml, billed_metered_ml, billed_unmetered_ml, unbilled_authorized_ml, apparent_loss_meter_ml, apparent_loss_theft_ml, stuck_meters_count, tampered_meters_count, collection_efficiency_pct)
- water_quality_samples(sample_id, dma_id, date_key, sampling_point, residual_chlorine_mg_l, turbidity_ntu, tds_mg_l, ph_level, coliform_detected, lab_status)
- citizen_complaints(complaint_id, dma_id, date_key, created_at, channel, landmark, raw_text, language_tag, ai_category, ai_severity, contamination_flag, ai_confidence, ai_summary, ai_recommended_action, extraction_source, resolution_status)
- repair_work_orders(work_order_id, dma_id, pipe_id, reported_date, completed_date, issue_type, repair_method, contractor_name, crew_lead, repair_cost_inr, downtime_hours, contractor_status, notes)

Pre-Built Analytical Views (PREFER THESE):
- vw_dma_water_balance_monthly(year_month, dma_id, dma_name, city_zone, primary_pipe_material, target_nrw_pct, system_input_ml, billed_authorized_ml, unbilled_authorized_ml, apparent_loss_ml, real_physical_loss_ml, nrw_volume_ml, nrw_pct, nrw_gap_vs_target_pp, real_loss_prod_cost_inr, apparent_loss_rev_inr, total_nrw_rev_loss_inr, stuck_meters_count, tampered_meters_count, collection_efficiency_pct)
- vw_mnf_daily_anomalies(dma_id, dma_name, city_zone, date_key, year_month, mnf_lph, baseline_mnf_lph, roll14_mnf_avg, baseline_z_score, rolling_z_score, mnf_pct_above_baseline, evening_to_morning_ratio, night_pressure_bar, min_pressure_bar, drift_flag, est_daily_leak_kl, est_daily_prod_loss_inr, est_daily_rev_loss_inr, est_wasted_co2_kg, complaints_7d, anomaly_type, severity_level)
- vw_prioritized_dispatch_queue(dispatch_rank, dma_id, dma_name, city_zone, ward_engineer, primary_pipe_material, avg_pipe_age_yrs, anomaly_type, severity_level, repair_urgency_tier, priority_score, mnf_pct_above_baseline, night_pressure_bar, min_pressure_bar, est_daily_leak_kl, est_daily_prod_loss_inr, est_daily_rev_loss_inr, est_wasted_co2_kg, est_intervention_cost_inr, recoverable_kl_per_day, liters_saved_per_day_per_inr, est_payback_days, open_complaints_14d, contam_comp_14d, recent_chlorine, recent_coliform)
- vw_repair_roi_verification(work_order_id, dma_id, dma_name, city_zone, contractor_name, issue_type, repair_method, reported_date, completed_date, repair_cost_inr, pre_7d_mnf_lph, post_7d_mnf_lph, mnf_reduction_pct, verified_saved_kl_per_day, monthly_savings_inr, payback_days, contractor_status, audit_verdict)
  Note: audit_verdict values = 'VERIFIED_EFFECTIVE', 'PARTIAL_FIX', 'PHANTOM_OR_FAILED_FIX', 'PREVENTIVE_OK', 'PENDING_VERIFICATION', 'IN_PROGRESS'.
- vw_contamination_risk_events(dma_id, dma_name, city_zone, date_key, sampling_point, residual_chlorine_mg_l, turbidity_ntu, min_pressure_bar, coliform_detected, lab_status, contamination_complaints, ingress_risk_level)
- vw_complaint_leak_corroboration(dma_id, dma_name, city_zone, first_sql_alert_date, first_complaint_date, early_warning_lead_days, total_alert_days, peak_mnf_excess_pct, total_complaints, contam_complaints)
"""
