-- ============================================================================
-- JalNetra — 12 Showcase Analytical SQL Queries (Portfolio & Live SQL Lab)
-- ============================================================================

-- Q1: Executive Pareto (80/20 Rule) — Which DMAs cause 80% of Ghost Water Loss?
WITH dma_loss AS (
    SELECT
        dma_id,
        dma_name,
        city_zone,
        ROUND(SUM(nrw_volume_ml), 2) AS total_nrw_ml,
        ROUND(SUM(total_nrw_rev_loss_inr) / 100000.0, 2) AS rev_loss_lakhs
    FROM vw_dma_water_balance_monthly
    GROUP BY dma_id, dma_name, city_zone
),
ranked AS (
    SELECT
        *,
        ROUND(total_nrw_ml * 100.0 / SUM(total_nrw_ml) OVER (), 2) AS share_pct,
        ROUND(SUM(total_nrw_ml) OVER (ORDER BY total_nrw_ml DESC ROWS UNBOUNDED PRECEDING)
              * 100.0 / SUM(total_nrw_ml) OVER (), 2) AS cum_share_pct
    FROM dma_loss
)
SELECT * FROM ranked ORDER BY total_nrw_ml DESC;

-- Q2: Real Physical Leak vs Apparent Commercial Loss Split (Latest Month)
SELECT
    city_zone,
    ROUND(SUM(system_input_ml), 2) AS input_ml,
    ROUND(SUM(billed_authorized_ml), 2) AS billed_ml,
    ROUND(SUM(apparent_loss_ml), 2) AS apparent_commercial_ml,
    ROUND(SUM(real_physical_loss_ml), 2) AS real_physical_ml,
    ROUND(SUM(nrw_volume_ml) * 100.0 / SUM(system_input_ml), 2) AS nrw_pct,
    ROUND(SUM(real_loss_prod_cost_inr) / 100000.0, 2) AS physical_loss_lakhs
FROM vw_dma_water_balance_monthly
WHERE year_month = (SELECT MAX(year_month) FROM vw_dma_water_balance_monthly)
GROUP BY city_zone
ORDER BY nrw_pct DESC;

-- Q3: Active Ghost-Leak Radar — Top Priority Fix-First Queue
SELECT
    dispatch_rank,
    dma_id,
    dma_name,
    anomaly_type,
    repair_urgency_tier,
    priority_score,
    mnf_pct_above_baseline,
    est_daily_leak_kl,
    ROUND(est_daily_rev_loss_inr, 0) AS daily_rev_loss_inr,
    est_payback_days,
    open_complaints_14d
FROM vw_prioritized_dispatch_queue
ORDER BY dispatch_rank;

-- Q4: Phantom / Failed-Fix Contractor Audit (Closed Orders That Didn't Cut Night Flow!)
SELECT
    work_order_id,
    dma_name,
    contractor_name,
    issue_type,
    repair_method,
    completed_date,
    repair_cost_inr,
    pre_7d_mnf_lph,
    post_7d_mnf_lph,
    mnf_reduction_pct,
    verified_saved_kl_per_day,
    audit_verdict
FROM vw_repair_roi_verification
ORDER BY
    CASE audit_verdict
        WHEN 'PHANTOM_OR_FAILED_FIX' THEN 1
        WHEN 'PARTIAL_FIX' THEN 2
        WHEN 'PENDING_VERIFICATION' THEN 3
        ELSE 4
    END,
    repair_cost_inr DESC;

-- Q5: Early-Warning Proof — How Many Days Before Citizen Complaints Did SQL Catch Leaks?
SELECT * FROM vw_complaint_leak_corroboration
ORDER BY early_warning_lead_days DESC;

-- Q6: Sewage-Ingress Health Risk (Low Pressure + Chlorine Drop + Coliform)
SELECT
    date_key,
    dma_id,
    dma_name,
    sampling_point,
    residual_chlorine_mg_l,
    turbidity_ntu,
    min_pressure_bar,
    coliform_detected,
    contamination_complaints,
    ingress_risk_level
FROM vw_contamination_risk_events
WHERE ingress_risk_level IN ('CRITICAL_INGRESS_RISK', 'HIGH_WATCH')
ORDER BY
    CASE ingress_risk_level WHEN 'CRITICAL_INGRESS_RISK' THEN 1 ELSE 2 END,
    date_key DESC
LIMIT 25;

-- Q7: Contractor Scorecard (Verified Savings per Rupee Spent!)
SELECT
    contractor_name,
    COUNT(*) AS closed_orders,
    SUM(CASE WHEN audit_verdict = 'VERIFIED_EFFECTIVE' THEN 1 ELSE 0 END) AS verified_fixes,
    SUM(CASE WHEN audit_verdict = 'PHANTOM_OR_FAILED_FIX' THEN 1 ELSE 0 END) AS failed_fixes,
    ROUND(SUM(repair_cost_inr) / 100000.0, 2) AS total_billed_lakhs,
    ROUND(SUM(verified_saved_kl_per_day), 1) AS total_kl_saved_day,
    ROUND(SUM(verified_saved_kl_per_day) * 1000.0 / MAX(SUM(repair_cost_inr), 1), 3) AS liters_saved_per_inr
FROM vw_repair_roi_verification
WHERE contractor_status = 'CLOSED'
GROUP BY contractor_name
ORDER BY failed_fixes DESC, liters_saved_per_inr ASC;

-- Q8: Hourly Signature Comparison (Silent Leak vs Illegal Tap vs Healthy DMA)
SELECT
    t.hour_of_day,
    ROUND(AVG(CASE WHEN t.dma_id = 'DMA-03' THEN t.inflow_lph END), 0) AS silent_leak_dma03_lph,
    ROUND(AVG(CASE WHEN t.dma_id = 'DMA-07' THEN t.inflow_lph END), 0) AS illegal_tap_dma07_lph,
    ROUND(AVG(CASE WHEN t.dma_id = 'DMA-15' THEN t.inflow_lph END), 0) AS healthy_dma15_lph
FROM flow_pressure_telemetry t
WHERE t.date_key >= date((SELECT MAX(date_key) FROM dim_date), '-14 day')
GROUP BY t.hour_of_day
ORDER BY t.hour_of_day;

-- Q9: Pipe Material & Age vs Burst Frequency Correlation
SELECT
    material,
    COUNT(*) AS segments,
    ROUND(AVG(2026 - install_year), 1) AS avg_age_yrs,
    SUM(historical_bursts_3yr) AS total_bursts_3yr,
    ROUND(AVG(condition_score), 1) AS avg_condition_score,
    ROUND(SUM(replacement_cost_inr) / 10000000.0, 2) AS replacement_capex_cr
FROM pipe_segments
GROUP BY material
ORDER BY total_bursts_3yr DESC;

-- Q10: DeepSeek AI-Parsed Hinglish Complaint Hotspots
SELECT
    dma_id,
    ai_category,
    COUNT(*) AS complaints,
    ROUND(AVG(ai_severity), 2) AS avg_severity,
    SUM(contamination_flag) AS contam_alerts,
    ROUND(AVG(ai_confidence) * 100, 1) AS avg_ai_conf_pct
FROM citizen_complaints
GROUP BY dma_id, ai_category
HAVING COUNT(*) >= 2
ORDER BY contam_alerts DESC, complaints DESC
LIMIT 20;

-- Q11: Energy & Carbon Footprint Wasted Pumping Underground Leaks
SELECT
    city_zone,
    ROUND(SUM(est_daily_leak_kl) / 1000.0, 3) AS daily_leak_mld,
    ROUND(SUM(est_daily_leak_kl) * 0.42, 0) AS wasted_kwh_per_day,
    ROUND(SUM(est_wasted_co2_kg) * 365.0 / 1000.0, 1) AS annual_wasted_co2_tonnes,
    ROUND(SUM(est_daily_prod_loss_inr) * 365.0 / 10000000.0, 2) AS annual_prod_loss_cr
FROM vw_prioritized_dispatch_queue
GROUP BY city_zone
ORDER BY annual_prod_loss_cr DESC;

-- Q12: 7-Day Rolling Streak of Critical/High Alerts per DMA (Persistence Filter)
WITH streak_flags AS (
    SELECT
        dma_id,
        dma_name,
        date_key,
        severity_level,
        anomaly_type,
        SUM(CASE WHEN severity_level IN ('CRITICAL', 'HIGH') THEN 1 ELSE 0 END) OVER (
            PARTITION BY dma_id ORDER BY date_key
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ) AS alert_days_last_7d
    FROM vw_mnf_daily_anomalies
)
SELECT dma_id, dma_name, date_key, anomaly_type, severity_level, alert_days_last_7d
FROM streak_flags
WHERE date_key = (SELECT MAX(date_key) FROM dim_date)
ORDER BY alert_days_last_7d DESC, dma_id;
