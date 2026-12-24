-- ============================================================================
-- JalNetra — Analytical & Power BI Star-Schema SQL Views (SQLite 3.35+)
-- Demonstrates: CTEs, Window Functions, Rolling Z-Scores, IWA Water Balance,
--               Pre/Post Repair Verification, Contamination Ingress Detection
-- ============================================================================

DROP VIEW IF EXISTS vw_complaint_leak_corroboration;
DROP VIEW IF EXISTS vw_prioritized_dispatch_queue;
DROP VIEW IF EXISTS vw_contamination_risk_events;
DROP VIEW IF EXISTS vw_repair_roi_verification;
DROP VIEW IF EXISTS vw_mnf_daily_anomalies;
DROP VIEW IF EXISTS vw_dma_water_balance_monthly;
DROP VIEW IF EXISTS vw_star_fact_daily_dma;

-- 1. Power BI Star-Schema Daily Fact Table (Grain: 1 DMA × 1 Day)
CREATE VIEW vw_star_fact_daily_dma AS
WITH daily_tel AS (
    SELECT
        dma_id,
        date_key,
        ROUND(SUM(inflow_lph) / 1000.0, 3) AS daily_input_kl,
        ROUND(SUM(estimated_consumption_lph) / 1000.0, 3) AS daily_est_consumption_kl,
        ROUND(SUM(MAX(inflow_lph - estimated_consumption_lph, 0)) / 1000.0, 3) AS daily_excess_kl,
        ROUND(AVG(CASE WHEN hour_of_day BETWEEN 2 AND 4 THEN inflow_lph END), 1) AS mnf_lph,
        ROUND(AVG(CASE WHEN hour_of_day BETWEEN 20 AND 23 THEN inflow_lph END), 1) AS evening_flow_lph,
        ROUND(AVG(CASE WHEN hour_of_day BETWEEN 7 AND 10 THEN inflow_lph END), 1) AS morning_peak_lph,
        ROUND(AVG(pressure_bar), 2) AS avg_pressure_bar,
        ROUND(MIN(pressure_bar), 2) AS min_pressure_bar,
        ROUND(MAX(pressure_bar), 2) AS max_pressure_bar,
        ROUND(AVG(CASE WHEN hour_of_day BETWEEN 2 AND 4 THEN pressure_bar END), 2) AS night_pressure_bar,
        ROUND(AVG(tank_level_pct), 1) AS avg_tank_level_pct,
        ROUND(SUM(pump_kwh), 1) AS daily_pump_kwh,
        MAX(CASE WHEN sensor_status = 'DRIFT_SUSPECT' THEN 1 ELSE 0 END) AS drift_flag
    FROM flow_pressure_telemetry
    GROUP BY dma_id, date_key
),
daily_comp AS (
    SELECT
        dma_id,
        date_key,
        COUNT(*) AS complaint_count,
        SUM(contamination_flag) AS contamination_complaints,
        MAX(ai_severity) AS max_complaint_severity
    FROM citizen_complaints
    GROUP BY dma_id, date_key
),
daily_wq AS (
    SELECT
        dma_id,
        date_key,
        ROUND(AVG(residual_chlorine_mg_l), 2) AS avg_chlorine_mg_l,
        ROUND(MAX(turbidity_ntu), 2) AS max_turbidity_ntu,
        MAX(coliform_detected) AS coliform_flag
    FROM water_quality_samples
    GROUP BY dma_id, date_key
)
SELECT
    t.dma_id,
    t.date_key,
    d.date_int,
    d.year_month,
    t.daily_input_kl,
    t.daily_est_consumption_kl,
    t.daily_excess_kl,
    t.mnf_lph,
    t.evening_flow_lph,
    t.morning_peak_lph,
    t.avg_pressure_bar,
    t.min_pressure_bar,
    t.max_pressure_bar,
    t.night_pressure_bar,
    t.avg_tank_level_pct,
    t.daily_pump_kwh,
    t.drift_flag,
    z.baseline_mnf_lph,
    ROUND(MAX(t.mnf_lph - z.baseline_mnf_lph, 0), 1) AS excess_mnf_lph,
    ROUND(MAX(t.mnf_lph - z.baseline_mnf_lph, 0) * 24.0 / 1000.0, 2) AS est_daily_leak_kl,
    ROUND(MAX(t.mnf_lph - z.baseline_mnf_lph, 0) * 24.0 / 1000.0 * z.water_prod_cost_per_kl, 0) AS est_daily_prod_loss_inr,
    ROUND(MAX(t.mnf_lph - z.baseline_mnf_lph, 0) * 24.0 / 1000.0 * z.retail_tariff_per_kl, 0) AS est_daily_rev_loss_inr,
    ROUND(MAX(t.mnf_lph - z.baseline_mnf_lph, 0) * 24.0 / 1000.0 * 0.42 * 0.71, 2) AS est_wasted_co2_kg,
    COALESCE(c.complaint_count, 0) AS complaint_count,
    COALESCE(c.contamination_complaints, 0) AS contamination_complaints,
    COALESCE(c.max_complaint_severity, 0) AS max_complaint_severity,
    w.avg_chlorine_mg_l,
    w.max_turbidity_ntu,
    COALESCE(w.coliform_flag, 0) AS coliform_flag
FROM daily_tel t
JOIN zones_dma z ON z.dma_id = t.dma_id
JOIN dim_date d ON d.date_key = t.date_key
LEFT JOIN daily_comp c ON c.dma_id = t.dma_id AND c.date_key = t.date_key
LEFT JOIN daily_wq w ON w.dma_id = t.dma_id AND w.date_key = t.date_key;

-- 2. IWA-Standard Monthly Water Balance (Separates Real Physical Loss vs Apparent Loss)
CREATE VIEW vw_dma_water_balance_monthly AS
SELECT
    b.year_month,
    b.dma_id,
    z.dma_name,
    z.city_zone,
    z.primary_pipe_material,
    z.target_nrw_pct,
    ROUND(b.system_input_ml, 3) AS system_input_ml,
    ROUND(b.billed_metered_ml + b.billed_unmetered_ml, 3) AS billed_authorized_ml,
    ROUND(b.unbilled_authorized_ml, 3) AS unbilled_authorized_ml,
    ROUND(b.apparent_loss_meter_ml + b.apparent_loss_theft_ml, 3) AS apparent_loss_ml,
    ROUND(b.apparent_loss_meter_ml, 3) AS apparent_loss_meter_ml,
    ROUND(b.apparent_loss_theft_ml, 3) AS apparent_loss_theft_ml,
    ROUND(MAX(b.system_input_ml - (b.billed_metered_ml + b.billed_unmetered_ml + b.unbilled_authorized_ml + b.apparent_loss_meter_ml + b.apparent_loss_theft_ml), 0), 3) AS real_physical_loss_ml,
    ROUND(b.system_input_ml - (b.billed_metered_ml + b.billed_unmetered_ml), 3) AS nrw_volume_ml,
    ROUND(CASE WHEN b.system_input_ml > 0 THEN 100.0 * (b.system_input_ml - (b.billed_metered_ml + b.billed_unmetered_ml)) / b.system_input_ml ELSE 0 END, 2) AS nrw_pct,
    ROUND(CASE WHEN b.system_input_ml > 0 THEN 100.0 * (b.system_input_ml - (b.billed_metered_ml + b.billed_unmetered_ml)) / b.system_input_ml - z.target_nrw_pct ELSE 0 END, 2) AS nrw_gap_vs_target_pp,
    ROUND(MAX(b.system_input_ml - (b.billed_metered_ml + b.billed_unmetered_ml + b.unbilled_authorized_ml + b.apparent_loss_meter_ml + b.apparent_loss_theft_ml), 0) * 1000.0 * z.water_prod_cost_per_kl, 0) AS real_loss_prod_cost_inr,
    ROUND((b.apparent_loss_meter_ml + b.apparent_loss_theft_ml) * 1000.0 * z.retail_tariff_per_kl, 0) AS apparent_loss_rev_inr,
    ROUND((b.system_input_ml - (b.billed_metered_ml + b.billed_unmetered_ml)) * 1000.0 * z.retail_tariff_per_kl, 0) AS total_nrw_rev_loss_inr,
    b.stuck_meters_count,
    b.tampered_meters_count,
    b.estimated_bills_count,
    b.collection_efficiency_pct,
    -- Infrastructure Leakage Index proxy: L / connection / day
    ROUND(MAX(b.system_input_ml - (b.billed_metered_ml + b.billed_unmetered_ml + b.unbilled_authorized_ml + b.apparent_loss_meter_ml + b.apparent_loss_theft_ml), 0) * 1000000.0 / (z.total_connections * 30.0), 1) AS real_loss_l_per_conn_day
FROM monthly_billing b
JOIN zones_dma z ON z.dma_id = b.dma_id;

-- 3. Minimum Night Flow (MNF) Rolling Anomaly Detection Engine (Pure SQL!)
CREATE VIEW vw_mnf_daily_anomalies AS
WITH base AS (
    SELECT
        f.*,
        z.dma_name,
        z.city_zone,
        z.primary_pipe_material,
        z.avg_pipe_age_yrs,
        z.water_prod_cost_per_kl,
        z.retail_tariff_per_kl,
        AVG(f.mnf_lph) OVER (
            PARTITION BY f.dma_id ORDER BY f.date_key
            ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING
        ) AS roll14_mnf_avg,
        AVG(f.mnf_lph * f.mnf_lph) OVER (
            PARTITION BY f.dma_id ORDER BY f.date_key
            ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING
        ) AS roll14_mnf_sq_avg,
        AVG(f.night_pressure_bar) OVER (
            PARTITION BY f.dma_id ORDER BY f.date_key
            ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING
        ) AS roll14_press_avg,
        COUNT(*) OVER (
            PARTITION BY f.dma_id ORDER BY f.date_key
            ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING
        ) AS prior_days,
        LAG(f.mnf_lph, 7) OVER (PARTITION BY f.dma_id ORDER BY f.date_key) AS mnf_lag7,
        SUM(f.complaint_count) OVER (
            PARTITION BY f.dma_id ORDER BY f.date_key
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ) AS complaints_7d,
        SUM(f.contamination_complaints) OVER (
            PARTITION BY f.dma_id ORDER BY f.date_key
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ) AS contam_complaints_7d
    FROM vw_star_fact_daily_dma f
    JOIN zones_dma z ON z.dma_id = f.dma_id
),
scored AS (
    SELECT
        *,
        ROUND(CASE WHEN prior_days >= 7 THEN SQRT(MAX(roll14_mnf_sq_avg - roll14_mnf_avg * roll14_mnf_avg, 0.0)) ELSE 0.0 END, 1) AS roll14_mnf_std,
        -- Z-score against BOTH healthy baseline AND rolling 14-day window
        ROUND((mnf_lph - baseline_mnf_lph) / MAX(baseline_mnf_lph * 0.09, 250.0), 2) AS baseline_z_score,
        ROUND(CASE WHEN prior_days >= 7 THEN
            (mnf_lph - roll14_mnf_avg) / MAX(SQRT(MAX(roll14_mnf_sq_avg - roll14_mnf_avg * roll14_mnf_avg, 0.0)), roll14_mnf_avg * 0.05, 180.0)
            ELSE 0.0 END, 2) AS rolling_z_score,
        ROUND((mnf_lph - baseline_mnf_lph) * 100.0 / baseline_mnf_lph, 1) AS mnf_pct_above_baseline,
        ROUND(CASE WHEN morning_peak_lph > 0 THEN evening_flow_lph / morning_peak_lph ELSE 0 END, 2) AS evening_to_morning_ratio,
        ROUND(CASE WHEN mnf_lag7 > 0 THEN (mnf_lph - mnf_lag7) * 100.0 / mnf_lag7 ELSE 0 END, 1) AS mnf_7d_growth_pct,
        ROUND(CASE WHEN roll14_press_avg > 0 THEN night_pressure_bar - roll14_press_avg ELSE 0 END, 2) AS pressure_delta_bar
    FROM base
)
SELECT
    dma_id,
    dma_name,
    city_zone,
    primary_pipe_material,
    avg_pipe_age_yrs,
    date_key,
    year_month,
    mnf_lph,
    baseline_mnf_lph,
    ROUND(COALESCE(roll14_mnf_avg, baseline_mnf_lph), 1) AS roll14_mnf_avg,
    roll14_mnf_std,
    baseline_z_score,
    rolling_z_score,
    mnf_pct_above_baseline,
    mnf_7d_growth_pct,
    evening_flow_lph,
    morning_peak_lph,
    evening_to_morning_ratio,
    night_pressure_bar,
    min_pressure_bar,
    pressure_delta_bar,
    drift_flag,
    excess_mnf_lph,
    est_daily_leak_kl,
    est_daily_prod_loss_inr,
    est_daily_rev_loss_inr,
    est_wasted_co2_kg,
    complaints_7d,
    contam_complaints_7d,
    avg_chlorine_mg_l,
    max_turbidity_ntu,
    coliform_flag,
    CASE
        WHEN drift_flag = 1 AND night_pressure_bar >= 2.2 AND complaints_7d <= 1 THEN 'METER_DRIFT'
        WHEN evening_to_morning_ratio >= 1.18 AND mnf_pct_above_baseline >= 12 THEN 'ILLEGAL_TAP'
        WHEN mnf_pct_above_baseline >= 55 AND min_pressure_bar < 1.1 THEN 'BURST_RISK'
        WHEN mnf_pct_above_baseline >= 24 AND baseline_z_score >= 2.5 THEN 'SILENT_LEAK'
        WHEN rolling_z_score >= 2.8 AND prior_days >= 7 AND mnf_pct_above_baseline >= 14 THEN 'EMERGING_LEAK'
        ELSE 'NORMAL'
    END AS anomaly_type,
    CASE
        WHEN (drift_flag = 1 AND night_pressure_bar >= 2.2 AND complaints_7d <= 1) THEN 'MEDIUM'
        WHEN mnf_pct_above_baseline >= 55 OR (min_pressure_bar < 0.85 AND COALESCE(avg_chlorine_mg_l, 1.0) < 0.25) THEN 'CRITICAL'
        WHEN mnf_pct_above_baseline >= 28 OR (evening_to_morning_ratio >= 1.18 AND mnf_pct_above_baseline >= 15) THEN 'HIGH'
        WHEN mnf_pct_above_baseline >= 14 OR rolling_z_score >= 2.5 THEN 'MEDIUM'
        ELSE 'LOW'
    END AS severity_level
FROM scored;

-- 4. Repair ROI & Phantom/Failed-Fix Verification Audit (Pre 7d vs Post 7d MNF!)
CREATE VIEW vw_repair_roi_verification AS
WITH pre_post AS (
    SELECT
        r.work_order_id,
        r.dma_id,
        z.dma_name,
        z.city_zone,
        z.baseline_mnf_lph,
        z.water_prod_cost_per_kl,
        z.retail_tariff_per_kl,
        r.pipe_id,
        r.reported_date,
        r.completed_date,
        r.issue_type,
        r.repair_method,
        r.contractor_name,
        r.crew_lead,
        r.repair_cost_inr,
        r.downtime_hours,
        r.contractor_status,
        r.notes,
        (SELECT ROUND(AVG(f.mnf_lph), 1)
         FROM vw_star_fact_daily_dma f
         WHERE f.dma_id = r.dma_id
           AND r.completed_date IS NOT NULL
           AND f.date_key >= date(r.completed_date, '-7 day')
           AND f.date_key < r.completed_date) AS pre_7d_mnf_lph,
        (SELECT ROUND(AVG(f.mnf_lph), 1)
         FROM vw_star_fact_daily_dma f
         WHERE f.dma_id = r.dma_id
           AND r.completed_date IS NOT NULL
           AND f.date_key > r.completed_date
           AND f.date_key <= date(r.completed_date, '+7 day')) AS post_7d_mnf_lph,
        (SELECT COUNT(*)
         FROM vw_star_fact_daily_dma f
         WHERE f.dma_id = r.dma_id
           AND r.completed_date IS NOT NULL
           AND f.date_key > r.completed_date
           AND f.date_key <= date(r.completed_date, '+7 day')) AS post_days_observed
    FROM repair_work_orders r
    JOIN zones_dma z ON z.dma_id = r.dma_id
)
SELECT
    *,
    ROUND(COALESCE(pre_7d_mnf_lph - post_7d_mnf_lph, 0), 1) AS mnf_reduction_lph,
    ROUND(CASE WHEN pre_7d_mnf_lph > 0 AND post_7d_mnf_lph IS NOT NULL
               THEN (pre_7d_mnf_lph - post_7d_mnf_lph) * 100.0 / pre_7d_mnf_lph
               ELSE 0 END, 1) AS mnf_reduction_pct,
    ROUND(MAX(COALESCE(pre_7d_mnf_lph - post_7d_mnf_lph, 0), 0) * 24.0 / 1000.0, 2) AS verified_saved_kl_per_day,
    ROUND(MAX(COALESCE(pre_7d_mnf_lph - post_7d_mnf_lph, 0), 0) * 24.0 * 30.0 / 1000.0 * water_prod_cost_per_kl, 0) AS monthly_savings_inr,
    ROUND(CASE
        WHEN MAX(COALESCE(pre_7d_mnf_lph - post_7d_mnf_lph, 0), 0) > 0
        THEN repair_cost_inr / (MAX(pre_7d_mnf_lph - post_7d_mnf_lph, 0) * 24.0 / 1000.0 * water_prod_cost_per_kl)
        ELSE NULL END, 1) AS payback_days,
    CASE
        WHEN contractor_status <> 'CLOSED' OR completed_date IS NULL THEN 'IN_PROGRESS'
        WHEN post_days_observed < 5 THEN 'PENDING_VERIFICATION'
        WHEN issue_type IN ('VALVE_REPLACEMENT', 'METER_RECALIBRATION')
             AND pre_7d_mnf_lph <= baseline_mnf_lph * 1.15 THEN 'PREVENTIVE_OK'
        WHEN pre_7d_mnf_lph <= baseline_mnf_lph * 1.12 THEN 'PREVENTIVE_OK'
        WHEN pre_7d_mnf_lph > 0 AND ((pre_7d_mnf_lph - post_7d_mnf_lph) * 100.0 / pre_7d_mnf_lph) >= 22 THEN 'VERIFIED_EFFECTIVE'
        WHEN pre_7d_mnf_lph > 0 AND ((pre_7d_mnf_lph - post_7d_mnf_lph) * 100.0 / pre_7d_mnf_lph) >= 5 THEN 'PARTIAL_FIX'
        ELSE 'PHANTOM_OR_FAILED_FIX'
    END AS audit_verdict
FROM pre_post;

-- 5. Contamination & Sewage-Ingress Risk Events
CREATE VIEW vw_contamination_risk_events AS
SELECT
    w.sample_id,
    w.dma_id,
    z.dma_name,
    z.city_zone,
    w.date_key,
    w.sampling_point,
    w.residual_chlorine_mg_l,
    w.turbidity_ntu,
    w.tds_mg_l,
    w.ph_level,
    w.coliform_detected,
    w.lab_status,
    f.min_pressure_bar,
    f.avg_pressure_bar,
    f.contamination_complaints,
    CASE
        WHEN w.coliform_detected = 1 OR (w.residual_chlorine_mg_l < 0.2 AND f.min_pressure_bar < 0.85) THEN 'CRITICAL_INGRESS_RISK'
        WHEN w.turbidity_ntu > 4.5 OR w.residual_chlorine_mg_l < 0.25 OR f.contamination_complaints > 0 THEN 'HIGH_WATCH'
        ELSE 'NORMAL'
    END AS ingress_risk_level
FROM water_quality_samples w
JOIN zones_dma z ON z.dma_id = w.dma_id
LEFT JOIN vw_star_fact_daily_dma f ON f.dma_id = w.dma_id AND f.date_key = w.date_key;

-- 6. Prioritized "What Should We Fix First?" Dispatch Queue (Latest Day × ROI Rank)
CREATE VIEW vw_prioritized_dispatch_queue AS
WITH latest_dt AS (
    SELECT MAX(date_key) AS max_date FROM vw_mnf_daily_anomalies
),
pipe_health AS (
    SELECT
        dma_id,
        COUNT(*) AS pipe_count,
        ROUND(AVG(condition_score), 1) AS avg_condition_score,
        SUM(historical_bursts_3yr) AS total_bursts_3yr
    FROM pipe_segments
    GROUP BY dma_id
),
recent_wq AS (
    SELECT
        dma_id,
        ROUND(AVG(residual_chlorine_mg_l), 2) AS recent_chlorine,
        ROUND(MAX(turbidity_ntu), 2) AS recent_turbidity,
        MAX(coliform_detected) AS recent_coliform
    FROM water_quality_samples
    WHERE date_key >= date((SELECT max_date FROM latest_dt), '-14 day')
    GROUP BY dma_id
),
recent_comp AS (
    SELECT
        dma_id,
        COUNT(*) AS open_complaints_14d,
        SUM(contamination_flag) AS contam_comp_14d,
        MAX(ai_severity) AS max_sev_14d
    FROM citizen_complaints
    WHERE date_key >= date((SELECT max_date FROM latest_dt), '-14 day')
    GROUP BY dma_id
),
combined AS (
    SELECT
        a.dma_id,
        a.dma_name,
        a.city_zone,
        z.ward_engineer,
        z.primary_pipe_material,
        z.avg_pipe_age_yrs,
        z.population_served,
        z.avg_repair_cost_inr,
        z.grid_row,
        z.grid_col,
        z.latitude,
        z.longitude,
        a.date_key,
        a.anomaly_type,
        a.severity_level,
        a.mnf_lph,
        a.baseline_mnf_lph,
        a.mnf_pct_above_baseline,
        a.baseline_z_score,
        a.mnf_7d_growth_pct,
        a.night_pressure_bar,
        a.min_pressure_bar,
        a.evening_to_morning_ratio,
        a.est_daily_leak_kl,
        a.est_daily_prod_loss_inr,
        a.est_daily_rev_loss_inr,
        a.est_wasted_co2_kg,
        COALESCE(ph.avg_condition_score, 70) AS avg_condition_score,
        COALESCE(ph.total_bursts_3yr, 0) AS total_bursts_3yr,
        COALESCE(rw.recent_chlorine, 0.5) AS recent_chlorine,
        COALESCE(rw.recent_turbidity, 1.5) AS recent_turbidity,
        COALESCE(rw.recent_coliform, 0) AS recent_coliform,
        COALESCE(rc.open_complaints_14d, 0) AS open_complaints_14d,
        COALESCE(rc.contam_comp_14d, 0) AS contam_comp_14d,
        -- If anomaly is meter drift, field action is cheap recalibration (15% of excavation cost)
        ROUND(CASE WHEN a.anomaly_type = 'METER_DRIFT' THEN z.avg_repair_cost_inr * 0.12
                   WHEN a.anomaly_type = 'ILLEGAL_TAP' THEN z.avg_repair_cost_inr * 0.25
                   ELSE z.avg_repair_cost_inr END, 0) AS est_intervention_cost_inr,
        -- Realistic recovery factor (meter drift saves calibration accuracy, leak saves physical water)
        ROUND(CASE WHEN a.anomaly_type = 'METER_DRIFT' THEN a.est_daily_leak_kl * 0.20
                   WHEN a.anomaly_type = 'ILLEGAL_TAP' THEN a.est_daily_leak_kl * 0.72
                   WHEN a.anomaly_type IN ('SILENT_LEAK', 'BURST_RISK', 'EMERGING_LEAK') THEN a.est_daily_leak_kl * 0.78
                   ELSE a.est_daily_leak_kl * 0.35 END, 2) AS recoverable_kl_per_day,
        -- Composite Priority Score (0–100)
        ROUND(MIN(100.0,
            MIN(a.est_daily_leak_kl / 14.0, 40.0) +
            (CASE WHEN COALESCE(rw.recent_coliform, 0) = 1 THEN 22
                  WHEN COALESCE(rw.recent_chlorine, 0.5) < 0.22 THEN 16
                  WHEN COALESCE(rc.contam_comp_14d, 0) > 0 THEN 12
                  ELSE 0 END) +
            MIN(COALESCE(rc.open_complaints_14d, 0) * 2.5, 15.0) +
            MIN((100 - COALESCE(ph.avg_condition_score, 70)) * 0.28, 15.0) +
            (CASE WHEN a.anomaly_type = 'BURST_RISK' THEN 10
                  WHEN a.anomaly_type = 'SILENT_LEAK' THEN 7
                  WHEN a.anomaly_type = 'ILLEGAL_TAP' THEN 6
                  WHEN a.anomaly_type = 'METER_DRIFT' THEN 4
                  ELSE 0 END)
        ), 1) AS priority_score
    FROM vw_mnf_daily_anomalies a
    JOIN latest_dt l ON a.date_key = l.max_date
    JOIN zones_dma z ON z.dma_id = a.dma_id
    LEFT JOIN pipe_health ph ON ph.dma_id = a.dma_id
    LEFT JOIN recent_wq rw ON rw.dma_id = a.dma_id
    LEFT JOIN recent_comp rc ON rc.dma_id = a.dma_id
)
SELECT
    *,
    ROUND(recoverable_kl_per_day * 1000.0 / MAX(est_intervention_cost_inr, 1.0), 3) AS liters_saved_per_day_per_inr,
    ROUND(CASE WHEN recoverable_kl_per_day > 0
               THEN est_intervention_cost_inr / (recoverable_kl_per_day * 18.0)
               ELSE 9999 END, 0) AS est_payback_days,
    RANK() OVER (ORDER BY priority_score DESC) AS dispatch_rank,
    NTILE(4) OVER (ORDER BY priority_score DESC) AS risk_quartile,
    CASE
        WHEN priority_score >= 70 THEN 'P1_CRITICAL'
        WHEN priority_score >= 48 THEN 'P2_HIGH'
        WHEN priority_score >= 28 THEN 'P3_WATCH'
        ELSE 'NORMAL'
    END AS repair_urgency_tier
FROM combined;

-- 7. Early-Warning Advantage: Sensor Detection Date vs First Citizen Complaint Date
CREATE VIEW vw_complaint_leak_corroboration AS
WITH first_anomaly AS (
    SELECT
        dma_id,
        MIN(date_key) AS first_sql_alert_date,
        MAX(mnf_pct_above_baseline) AS peak_mnf_excess_pct,
        COUNT(*) AS total_alert_days
    FROM vw_mnf_daily_anomalies
    WHERE anomaly_type IN ('SILENT_LEAK', 'BURST_RISK', 'EMERGING_LEAK')
    GROUP BY dma_id
),
first_complaint AS (
    SELECT
        dma_id,
        MIN(date_key) AS first_complaint_date,
        COUNT(*) AS total_complaints,
        SUM(contamination_flag) AS contam_complaints
    FROM citizen_complaints
    WHERE ai_category IN ('SILENT_LEAK', 'PIPE_BURST', 'LOW_PRESSURE', 'CONTAMINATION')
    GROUP BY dma_id
)
SELECT
    z.dma_id,
    z.dma_name,
    z.city_zone,
    fa.first_sql_alert_date,
    fc.first_complaint_date,
    CAST(COALESCE(julianday(fc.first_complaint_date) - julianday(fa.first_sql_alert_date), 0) AS INTEGER) AS early_warning_lead_days,
    fa.total_alert_days,
    ROUND(fa.peak_mnf_excess_pct, 1) AS peak_mnf_excess_pct,
    COALESCE(fc.total_complaints, 0) AS total_complaints,
    COALESCE(fc.contam_complaints, 0) AS contam_complaints
FROM zones_dma z
JOIN first_anomaly fa ON fa.dma_id = z.dma_id
LEFT JOIN first_complaint fc ON fc.dma_id = z.dma_id
ORDER BY early_warning_lead_days DESC;
