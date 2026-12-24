-- ============================================================================
-- JalNetra — PostgreSQL 15+ Portable Schema & Analytical Views
-- Ready for: pgAdmin, Supabase, Neon, AWS RDS & Power BI PostgreSQL Connector
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS jalnetra;
SET search_path TO jalnetra;

CREATE TABLE IF NOT EXISTS dim_date (
    date_key        DATE PRIMARY KEY,
    date_int        INT NOT NULL UNIQUE,
    year_num        SMALLINT NOT NULL,
    quarter_num     SMALLINT NOT NULL CHECK (quarter_num BETWEEN 1 AND 4),
    month_num       SMALLINT NOT NULL CHECK (month_num BETWEEN 1 AND 12),
    month_name      VARCHAR(12) NOT NULL,
    year_month      CHAR(7) NOT NULL,
    week_of_year    SMALLINT NOT NULL,
    day_of_month    SMALLINT NOT NULL,
    day_of_week     SMALLINT NOT NULL,
    day_name        VARCHAR(12) NOT NULL,
    is_weekend      BOOLEAN NOT NULL,
    season_label    VARCHAR(20) NOT NULL
);

CREATE TABLE IF NOT EXISTS zones_dma (
    dma_id                  VARCHAR(12) PRIMARY KEY,
    dma_name                VARCHAR(80) NOT NULL UNIQUE,
    ward_number             SMALLINT NOT NULL,
    city_zone               VARCHAR(10) NOT NULL CHECK (city_zone IN ('North', 'South', 'East', 'West')),
    latitude                DOUBLE PRECISION NOT NULL,
    longitude               DOUBLE PRECISION NOT NULL,
    elevation_m             NUMERIC(6,2) NOT NULL,
    population_served       INT NOT NULL CHECK (population_served > 0),
    total_connections       INT NOT NULL CHECK (total_connections > 0),
    domestic_pct            NUMERIC(5,2) NOT NULL,
    commercial_pct          NUMERIC(5,2) NOT NULL,
    primary_pipe_material   VARCHAR(10) NOT NULL CHECK (primary_pipe_material IN ('CI', 'DI', 'AC', 'PVC', 'HDPE')),
    network_length_km       NUMERIC(6,2) NOT NULL,
    avg_pipe_age_yrs        SMALLINT NOT NULL,
    target_nrw_pct          NUMERIC(5,2) NOT NULL,
    baseline_mnf_lph        NUMERIC(10,2) NOT NULL,
    avg_repair_cost_inr     NUMERIC(12,2) NOT NULL,
    water_prod_cost_per_kl  NUMERIC(8,2) NOT NULL DEFAULT 18.0,
    retail_tariff_per_kl    NUMERIC(8,2) NOT NULL DEFAULT 28.0,
    ward_engineer           VARCHAR(80) NOT NULL,
    grid_row                SMALLINT NOT NULL,
    grid_col                SMALLINT NOT NULL
);

CREATE TABLE IF NOT EXISTS flow_pressure_telemetry (
    telemetry_id                BIGSERIAL PRIMARY KEY,
    dma_id                      VARCHAR(12) NOT NULL REFERENCES zones_dma(dma_id) ON DELETE CASCADE,
    date_key                    DATE NOT NULL REFERENCES dim_date(date_key),
    hour_of_day                 SMALLINT NOT NULL CHECK (hour_of_day BETWEEN 0 AND 23),
    recorded_at                 TIMESTAMP NOT NULL,
    inflow_lph                  NUMERIC(12,2) NOT NULL,
    estimated_consumption_lph   NUMERIC(12,2) NOT NULL,
    pressure_bar                NUMERIC(5,2) NOT NULL,
    tank_level_pct              NUMERIC(5,2) NOT NULL,
    pump_kwh                    NUMERIC(8,2) NOT NULL,
    sensor_status               VARCHAR(20) NOT NULL DEFAULT 'OK',
    UNIQUE (dma_id, date_key, hour_of_day)
);

CREATE TABLE IF NOT EXISTS monthly_billing (
    billing_id                  SERIAL PRIMARY KEY,
    dma_id                      VARCHAR(12) NOT NULL REFERENCES zones_dma(dma_id) ON DELETE CASCADE,
    year_month                  CHAR(7) NOT NULL,
    system_input_ml             NUMERIC(10,3) NOT NULL,
    billed_metered_ml           NUMERIC(10,3) NOT NULL,
    billed_unmetered_ml         NUMERIC(10,3) NOT NULL,
    unbilled_authorized_ml      NUMERIC(10,3) NOT NULL,
    apparent_loss_meter_ml      NUMERIC(10,3) NOT NULL,
    apparent_loss_theft_ml      NUMERIC(10,3) NOT NULL,
    stuck_meters_count          INT NOT NULL DEFAULT 0,
    tampered_meters_count       INT NOT NULL DEFAULT 0,
    estimated_bills_count       INT NOT NULL DEFAULT 0,
    collection_efficiency_pct   NUMERIC(5,2) NOT NULL,
    UNIQUE (dma_id, year_month)
);

-- Load Power BI CSV exports quickly using psql \copy:
-- \copy jalnetra.dim_date FROM 'powerbi/data/dim_date.csv' CSV HEADER;
-- \copy jalnetra.zones_dma FROM 'powerbi/data/dim_dma.csv' CSV HEADER;

-- Native PostgreSQL STDDEV_SAMP Rolling MNF Leak Anomaly View (Power BI DirectQuery)
CREATE OR REPLACE VIEW vw_mnf_rolling_anomalies AS
WITH daily_mnf AS (
    SELECT
        dma_id,
        date_key,
        ROUND(AVG(inflow_lph) FILTER (WHERE hour_of_day BETWEEN 2 AND 4), 1) AS mnf_lph,
        ROUND(AVG(pressure_bar) FILTER (WHERE hour_of_day BETWEEN 2 AND 4), 2) AS night_pressure_bar,
        ROUND(AVG(inflow_lph) FILTER (WHERE hour_of_day BETWEEN 20 AND 23), 1) AS evening_flow_lph,
        ROUND(AVG(inflow_lph) FILTER (WHERE hour_of_day BETWEEN 7 AND 10), 1) AS morning_peak_lph
    FROM flow_pressure_telemetry
    GROUP BY dma_id, date_key
),
win AS (
    SELECT
        m.*,
        z.dma_name,
        z.baseline_mnf_lph,
        AVG(m.mnf_lph) OVER w AS roll14_avg,
        STDDEV_SAMP(m.mnf_lph) OVER w AS roll14_std
    FROM daily_mnf m
    JOIN zones_dma z ON z.dma_id = m.dma_id
    WINDOW w AS (PARTITION BY m.dma_id ORDER BY m.date_key ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING)
)
SELECT
    dma_id,
    dma_name,
    date_key,
    mnf_lph,
    baseline_mnf_lph,
    ROUND(roll14_avg, 1) AS roll14_avg,
    ROUND(roll14_std, 1) AS roll14_std,
    ROUND((mnf_lph - roll14_avg) / GREATEST(COALESCE(roll14_std, 0), roll14_avg * 0.05, 180.0), 2) AS rolling_z_score,
    ROUND((mnf_lph - baseline_mnf_lph) * 100.0 / baseline_mnf_lph, 1) AS mnf_pct_above_baseline,
    ROUND(GREATEST(mnf_lph - baseline_mnf_lph, 0) * 24.0 / 1000.0, 2) AS est_daily_leak_kl
FROM win;
