-- ============================================================================
-- JalNetra (WaterWatch Intelligence) — SQLite Normalized Schema (v1.0)
-- Target: SQLite 3.35+ (verified on SQLite 3.50.4)
-- Purpose: Non-Revenue Water (Ghost-Loss), Silent Leak & Contamination Engine
-- ============================================================================

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- 1. Date Dimension (Star-Schema ready for Power BI)
CREATE TABLE IF NOT EXISTS dim_date (
    date_key        TEXT PRIMARY KEY,               -- YYYY-MM-DD
    date_int        INTEGER NOT NULL UNIQUE,        -- YYYYMMDD
    year_num        INTEGER NOT NULL,
    quarter_num     INTEGER NOT NULL CHECK (quarter_num BETWEEN 1 AND 4),
    month_num       INTEGER NOT NULL CHECK (month_num BETWEEN 1 AND 12),
    month_name      TEXT NOT NULL,
    year_month      TEXT NOT NULL,                  -- YYYY-MM
    week_of_year    INTEGER NOT NULL,
    day_of_month    INTEGER NOT NULL,
    day_of_week     INTEGER NOT NULL,               -- 0=Sun..6=Sat
    day_name        TEXT NOT NULL,
    is_weekend      INTEGER NOT NULL CHECK (is_weekend IN (0, 1)),
    season_label    TEXT NOT NULL CHECK (season_label IN ('Monsoon-End', 'Post-Monsoon', 'Winter'))
);

-- 2. District Metered Areas (DMAs / Ward Zones)
CREATE TABLE IF NOT EXISTS zones_dma (
    dma_id                  TEXT PRIMARY KEY,       -- e.g., 'DMA-01'
    dma_name                TEXT NOT NULL UNIQUE,
    ward_number             INTEGER NOT NULL,
    city_zone               TEXT NOT NULL CHECK (city_zone IN ('North', 'South', 'East', 'West')),
    latitude                REAL NOT NULL,
    longitude               REAL NOT NULL,
    elevation_m             REAL NOT NULL,
    population_served       INTEGER NOT NULL CHECK (population_served > 0),
    total_connections       INTEGER NOT NULL CHECK (total_connections > 0),
    domestic_pct            REAL NOT NULL CHECK (domestic_pct BETWEEN 0 AND 100),
    commercial_pct          REAL NOT NULL CHECK (commercial_pct BETWEEN 0 AND 100),
    primary_pipe_material   TEXT NOT NULL CHECK (primary_pipe_material IN ('CI', 'DI', 'AC', 'PVC', 'HDPE')),
    network_length_km       REAL NOT NULL CHECK (network_length_km > 0),
    avg_pipe_age_yrs        INTEGER NOT NULL CHECK (avg_pipe_age_yrs >= 0),
    target_nrw_pct          REAL NOT NULL CHECK (target_nrw_pct BETWEEN 5 AND 40),
    baseline_mnf_lph        REAL NOT NULL CHECK (baseline_mnf_lph > 0),
    avg_repair_cost_inr     REAL NOT NULL CHECK (avg_repair_cost_inr > 0),
    water_prod_cost_per_kl  REAL NOT NULL DEFAULT 18.0,
    retail_tariff_per_kl    REAL NOT NULL DEFAULT 28.0,
    ward_engineer           TEXT NOT NULL,
    grid_row                INTEGER NOT NULL CHECK (grid_row BETWEEN 1 AND 4),
    grid_col                INTEGER NOT NULL CHECK (grid_col BETWEEN 1 AND 4)
);

-- 3. Underground Pipe Segments (Network Asset Registry)
CREATE TABLE IF NOT EXISTS pipe_segments (
    pipe_id                 TEXT PRIMARY KEY,       -- e.g., 'P-01-01'
    dma_id                  TEXT NOT NULL REFERENCES zones_dma(dma_id) ON DELETE CASCADE,
    street_landmark         TEXT NOT NULL,
    material                TEXT NOT NULL CHECK (material IN ('CI', 'DI', 'AC', 'PVC', 'HDPE')),
    diameter_mm             INTEGER NOT NULL CHECK (diameter_mm BETWEEN 50 AND 900),
    length_m                REAL NOT NULL CHECK (length_m > 0),
    install_year            INTEGER NOT NULL CHECK (install_year BETWEEN 1960 AND 2026),
    pressure_rating_bar     REAL NOT NULL CHECK (pressure_rating_bar > 0),
    soil_corrosivity        TEXT NOT NULL CHECK (soil_corrosivity IN ('Low', 'Medium', 'High')),
    historical_bursts_3yr   INTEGER NOT NULL DEFAULT 0 CHECK (historical_bursts_3yr >= 0),
    condition_score         INTEGER NOT NULL CHECK (condition_score BETWEEN 1 AND 100),
    replacement_cost_inr    REAL NOT NULL CHECK (replacement_cost_inr > 0)
);

-- 4. Hourly Smart Flow, Pressure & Energy Telemetry (SCADA / AMR Log)
CREATE TABLE IF NOT EXISTS flow_pressure_telemetry (
    telemetry_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    dma_id                  TEXT NOT NULL REFERENCES zones_dma(dma_id) ON DELETE CASCADE,
    date_key                TEXT NOT NULL REFERENCES dim_date(date_key),
    hour_of_day             INTEGER NOT NULL CHECK (hour_of_day BETWEEN 0 AND 23),
    recorded_at             TEXT NOT NULL,          -- ISO timestamp YYYY-MM-DD HH:00:00
    inflow_lph              REAL NOT NULL CHECK (inflow_lph >= 0),
    estimated_consumption_lph REAL NOT NULL CHECK (estimated_consumption_lph >= 0),
    pressure_bar            REAL NOT NULL CHECK (pressure_bar >= 0),
    tank_level_pct          REAL NOT NULL CHECK (tank_level_pct BETWEEN 0 AND 100),
    pump_kwh                REAL NOT NULL CHECK (pump_kwh >= 0),
    sensor_status           TEXT NOT NULL DEFAULT 'OK' CHECK (sensor_status IN ('OK', 'DRIFT_SUSPECT', 'CALIBRATION')),
    UNIQUE (dma_id, date_key, hour_of_day)
);

-- 5. Monthly Billing & Meter Health (Separates Real Physical vs Apparent Commercial Loss)
CREATE TABLE IF NOT EXISTS monthly_billing (
    billing_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    dma_id                  TEXT NOT NULL REFERENCES zones_dma(dma_id) ON DELETE CASCADE,
    year_month              TEXT NOT NULL,          -- YYYY-MM
    system_input_ml         REAL NOT NULL CHECK (system_input_ml >= 0),
    billed_metered_ml       REAL NOT NULL CHECK (billed_metered_ml >= 0),
    billed_unmetered_ml     REAL NOT NULL CHECK (billed_unmetered_ml >= 0),
    unbilled_authorized_ml  REAL NOT NULL CHECK (unbilled_authorized_ml >= 0),
    apparent_loss_meter_ml  REAL NOT NULL CHECK (apparent_loss_meter_ml >= 0),
    apparent_loss_theft_ml  REAL NOT NULL CHECK (apparent_loss_theft_ml >= 0),
    stuck_meters_count      INTEGER NOT NULL DEFAULT 0,
    tampered_meters_count   INTEGER NOT NULL DEFAULT 0,
    estimated_bills_count   INTEGER NOT NULL DEFAULT 0,
    collection_efficiency_pct REAL NOT NULL CHECK (collection_efficiency_pct BETWEEN 0 AND 100),
    UNIQUE (dma_id, year_month)
);

-- 6. Water Quality & Contamination Samples (Catching Sewage Ingress on Low Pressure)
CREATE TABLE IF NOT EXISTS water_quality_samples (
    sample_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    dma_id                  TEXT NOT NULL REFERENCES zones_dma(dma_id) ON DELETE CASCADE,
    date_key                TEXT NOT NULL REFERENCES dim_date(date_key),
    sampling_point          TEXT NOT NULL,
    residual_chlorine_mg_l  REAL NOT NULL CHECK (residual_chlorine_mg_l >= 0),
    turbidity_ntu           REAL NOT NULL CHECK (turbidity_ntu >= 0),
    tds_mg_l                REAL NOT NULL CHECK (tds_mg_l >= 0),
    ph_level                REAL NOT NULL CHECK (ph_level BETWEEN 4.0 AND 10.5),
    coliform_detected       INTEGER NOT NULL CHECK (coliform_detected IN (0, 1)),
    lab_status              TEXT NOT NULL CHECK (lab_status IN ('SAFE', 'ADVISORY', 'UNSAFE'))
);

-- 7. Citizen Complaints (Raw Hinglish/English + DeepSeek AI Structured Extraction)
CREATE TABLE IF NOT EXISTS citizen_complaints (
    complaint_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    dma_id                  TEXT NOT NULL REFERENCES zones_dma(dma_id) ON DELETE CASCADE,
    date_key                TEXT NOT NULL REFERENCES dim_date(date_key),
    created_at              TEXT NOT NULL,
    channel                 TEXT NOT NULL CHECK (channel IN ('WhatsApp', 'Helpline 1916', 'Mobile App', 'Portal')),
    landmark                TEXT NOT NULL,
    raw_text                TEXT NOT NULL,
    language_tag            TEXT NOT NULL CHECK (language_tag IN ('Hinglish', 'English', 'Hindi-Roman')),
    ai_category             TEXT NOT NULL CHECK (ai_category IN (
                                'PIPE_BURST', 'SILENT_LEAK', 'LOW_PRESSURE',
                                'CONTAMINATION', 'ILLEGAL_TAP', 'METER_ISSUE', 'VALVE_FAULT', 'OTHER'
                            )),
    ai_severity             INTEGER NOT NULL CHECK (ai_severity BETWEEN 1 AND 5),
    contamination_flag      INTEGER NOT NULL CHECK (contamination_flag IN (0, 1)),
    ai_confidence           REAL NOT NULL CHECK (ai_confidence BETWEEN 0 AND 1),
    ai_summary              TEXT NOT NULL,
    ai_recommended_action   TEXT NOT NULL,
    extraction_source       TEXT NOT NULL CHECK (extraction_source IN ('deepseek-api', 'local-nlp-engine')),
    resolution_status       TEXT NOT NULL DEFAULT 'OPEN' CHECK (resolution_status IN ('OPEN', 'ASSIGNED', 'RESOLVED', 'VERIFIED'))
);

-- 8. Repair Work Orders (Pre/Post Flow Audit Detects Phantom/Failed Fixes!)
CREATE TABLE IF NOT EXISTS repair_work_orders (
    work_order_id           TEXT PRIMARY KEY,       -- e.g., 'WO-1001'
    dma_id                  TEXT NOT NULL REFERENCES zones_dma(dma_id) ON DELETE CASCADE,
    pipe_id                 TEXT REFERENCES pipe_segments(pipe_id) ON DELETE SET NULL,
    reported_date           TEXT NOT NULL REFERENCES dim_date(date_key),
    completed_date          TEXT REFERENCES dim_date(date_key),
    issue_type              TEXT NOT NULL CHECK (issue_type IN (
                                'PINHOLE_LEAK', 'JOINT_FAILURE', 'PIPE_BURST',
                                'VALVE_REPLACEMENT', 'ILLEGAL_TAP_REMOVAL', 'METER_RECALIBRATION', 'PATCH_CLAMP'
                            )),
    repair_method           TEXT NOT NULL CHECK (repair_method IN ('CLAMP_PATCH', 'SECTION_REPLACE', 'VALVE_OVERHAUL', 'TAP_SEAL', 'METER_SWAP')),
    contractor_name         TEXT NOT NULL,
    crew_lead               TEXT NOT NULL,
    repair_cost_inr         REAL NOT NULL CHECK (repair_cost_inr >= 0),
    downtime_hours          REAL NOT NULL CHECK (downtime_hours >= 0),
    contractor_status       TEXT NOT NULL CHECK (contractor_status IN ('OPEN', 'IN_PROGRESS', 'CLOSED')),
    notes                   TEXT NOT NULL
);

-- 9. DeepSeek AI Copilot Audit Log
CREATE TABLE IF NOT EXISTS ai_copilot_logs (
    log_id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at              TEXT NOT NULL,
    task_type               TEXT NOT NULL CHECK (task_type IN ('NL_TO_SQL', 'COMPLAINT_PARSE', 'ROOT_CAUSE_BRIEF')),
    user_prompt             TEXT NOT NULL,
    generated_sql           TEXT,
    execution_ms            REAL,
    row_count               INTEGER,
    engine_used             TEXT NOT NULL,
    status                  TEXT NOT NULL CHECK (status IN ('OK', 'ERROR'))
);

-- Performance Indexes for Analytical Views & Power BI Queries
CREATE INDEX IF NOT EXISTS idx_telemetry_dma_date ON flow_pressure_telemetry(dma_id, date_key, hour_of_day);
CREATE INDEX IF NOT EXISTS idx_telemetry_date ON flow_pressure_telemetry(date_key);
CREATE INDEX IF NOT EXISTS idx_complaints_dma_date ON citizen_complaints(dma_id, date_key);
CREATE INDEX IF NOT EXISTS idx_complaints_cat_sev ON citizen_complaints(ai_category, ai_severity);
CREATE INDEX IF NOT EXISTS idx_wq_dma_date ON water_quality_samples(dma_id, date_key);
CREATE INDEX IF NOT EXISTS idx_repairs_dma_completed ON repair_work_orders(dma_id, completed_date);
CREATE INDEX IF NOT EXISTS idx_pipes_dma ON pipe_segments(dma_id);
CREATE INDEX IF NOT EXISTS idx_billing_ym ON monthly_billing(year_month, dma_id);

-- Integrity Trigger: Ensure completed_date >= reported_date when closing work orders
CREATE TRIGGER IF NOT EXISTS trg_validate_repair_dates_insert
BEFORE INSERT ON repair_work_orders
WHEN NEW.completed_date IS NOT NULL AND NEW.completed_date < NEW.reported_date
BEGIN
    SELECT RAISE(ABORT, 'completed_date cannot precede reported_date');
END;

CREATE TRIGGER IF NOT EXISTS trg_validate_repair_dates_update
BEFORE UPDATE ON repair_work_orders
WHEN NEW.completed_date IS NOT NULL AND NEW.completed_date < NEW.reported_date
BEGIN
    SELECT RAISE(ABORT, 'completed_date cannot precede reported_date');
END;
