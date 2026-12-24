-- ============================================================================
-- JalNetra — SQL Server (T-SQL) Analytical Script for SSMS & Power BI
-- Compatible with SQL Server 2019 / 2022 & Azure SQL
-- ============================================================================

-- Rolling 14-Day Minimum Night Flow (MNF) Anomaly Detection using T-SQL STDEV()
WITH DailyMNF AS (
    SELECT
        t.dma_id,
        t.date_key,
        ROUND(AVG(CASE WHEN t.hour_of_day BETWEEN 2 AND 4 THEN t.inflow_lph END), 1) AS mnf_lph,
        ROUND(AVG(CASE WHEN t.hour_of_day BETWEEN 2 AND 4 THEN t.pressure_bar END), 2) AS night_pressure_bar,
        ROUND(AVG(CASE WHEN t.hour_of_day BETWEEN 20 AND 23 THEN t.inflow_lph END), 1) AS evening_flow_lph,
        ROUND(AVG(CASE WHEN t.hour_of_day BETWEEN 7 AND 10 THEN t.inflow_lph END), 1) AS morning_peak_lph
    FROM dbo.flow_pressure_telemetry t
    GROUP BY t.dma_id, t.date_key
),
RollingStats AS (
    SELECT
        d.*,
        z.dma_name,
        z.city_zone,
        z.baseline_mnf_lph,
        z.water_prod_cost_per_kl,
        AVG(d.mnf_lph) OVER (
            PARTITION BY d.dma_id ORDER BY d.date_key
            ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING
        ) AS roll14_avg,
        STDEV(d.mnf_lph) OVER (
            PARTITION BY d.dma_id ORDER BY d.date_key
            ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING
        ) AS roll14_std
    FROM DailyMNF d
    INNER JOIN dbo.zones_dma z ON z.dma_id = d.dma_id
)
SELECT
    dma_id,
    dma_name,
    city_zone,
    date_key,
    mnf_lph,
    baseline_mnf_lph,
    ROUND(roll14_avg, 1) AS roll14_avg,
    ROUND((mnf_lph - baseline_mnf_lph) * 100.0 / NULLIF(baseline_mnf_lph, 0), 1) AS mnf_pct_above_baseline,
    ROUND(
        CASE WHEN (mnf_lph - baseline_mnf_lph) > 0
             THEN (mnf_lph - baseline_mnf_lph) * 24.0 / 1000.0
             ELSE 0 END, 2
    ) AS est_daily_leak_kl,
    ROUND(
        CASE WHEN (mnf_lph - baseline_mnf_lph) > 0
             THEN (mnf_lph - baseline_mnf_lph) * 24.0 / 1000.0 * water_prod_cost_per_kl
             ELSE 0 END, 0
    ) AS est_daily_prod_loss_inr,
    CASE
        WHEN (mnf_lph - baseline_mnf_lph) * 100.0 / NULLIF(baseline_mnf_lph, 0) >= 55 AND night_pressure_bar < 1.2 THEN 'BURST_RISK'
        WHEN evening_flow_lph / NULLIF(morning_peak_lph, 0) >= 1.18 AND (mnf_lph - baseline_mnf_lph) * 100.0 / NULLIF(baseline_mnf_lph, 0) >= 12 THEN 'ILLEGAL_TAP'
        WHEN (mnf_lph - baseline_mnf_lph) * 100.0 / NULLIF(baseline_mnf_lph, 0) >= 24 THEN 'SILENT_LEAK'
        ELSE 'NORMAL'
    END AS anomaly_type
FROM RollingStats
WHERE date_key = (SELECT MAX(date_key) FROM dbo.flow_pressure_telemetry)
ORDER BY est_daily_leak_kl DESC;
