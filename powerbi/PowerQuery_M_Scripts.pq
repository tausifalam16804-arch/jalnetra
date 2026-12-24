// ============================================================================
// JalNetra — Power Query (M) Scripts for Power BI Desktop
// Option A: Zero-setup Star-Schema CSV Folder Import (Recommended First)
// Option B: Direct SQLite ODBC or PostgreSQL DirectQuery
// ============================================================================

// --- 1. Parameter: pDataFolder ---
// Create a Text Parameter in Power BI Desktop named `pDataFolder` pointing to:
// C:\Users\HP\.gemini\antigravity\scratch\jalnetra\powerbi\data\

// --- 2. Reusable CSV Loader Function: fnLoadJalNetraCSV ---
let
    fnLoadJalNetraCSV = (fileName as text) as table =>
        let
            FullPath = Text.TrimEnd(pDataFolder, "\") & "\" & fileName,
            Raw = Csv.Document(File.Contents(FullPath), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
            Promoted = Table.PromoteHeaders(Raw, [PromoteAllScalars=true])
        in
            Promoted
in
    fnLoadJalNetraCSV


// --- 3. Query: dim_date ---
let
    Source = fnLoadJalNetraCSV("dim_date.csv"),
    Typed = Table.TransformColumnTypes(Source, {
        {"date_key", type date},
        {"date_int", Int64.Type},
        {"year_num", Int64.Type},
        {"quarter_num", Int64.Type},
        {"month_num", Int64.Type},
        {"month_name", type text},
        {"year_month", type text},
        {"week_of_year", Int64.Type},
        {"day_of_month", Int64.Type},
        {"day_of_week", Int64.Type},
        {"day_name", type text},
        {"is_weekend", Int64.Type},
        {"season_label", type text}
    })
in
    Typed


// --- 4. Query: dim_dma ---
let
    Source = fnLoadJalNetraCSV("dim_dma.csv"),
    Typed = Table.TransformColumnTypes(Source, {
        {"dma_id", type text},
        {"dma_name", type text},
        {"ward_number", Int64.Type},
        {"city_zone", type text},
        {"latitude", type number},
        {"longitude", type number},
        {"elevation_m", type number},
        {"population_served", Int64.Type},
        {"total_connections", Int64.Type},
        {"domestic_pct", type number},
        {"commercial_pct", type number},
        {"primary_pipe_material", type text},
        {"network_length_km", type number},
        {"avg_pipe_age_yrs", Int64.Type},
        {"target_nrw_pct", type number},
        {"baseline_mnf_lph", type number},
        {"avg_repair_cost_inr", type number},
        {"water_prod_cost_per_kl", type number},
        {"retail_tariff_per_kl", type number},
        {"ward_engineer", type text},
        {"grid_row", Int64.Type},
        {"grid_col", Int64.Type}
    })
in
    Typed


// --- 5. Query: fact_daily_dma ---
let
    Source = fnLoadJalNetraCSV("fact_daily_dma.csv"),
    Typed = Table.TransformColumnTypes(Source, {
        {"dma_id", type text},
        {"date_key", type date},
        {"mnf_lph", type number},
        {"baseline_mnf_lph", type number},
        {"roll14_mnf_avg", type number},
        {"baseline_z_score", type number},
        {"rolling_z_score", type number},
        {"mnf_pct_above_baseline", type number},
        {"evening_to_morning_ratio", type number},
        {"night_pressure_bar", type number},
        {"min_pressure_bar", type number},
        {"est_daily_leak_kl", type number},
        {"est_daily_prod_loss_inr", type number},
        {"est_daily_rev_loss_inr", type number},
        {"est_wasted_co2_kg", type number},
        {"anomaly_type", type text},
        {"severity_level", type text}
    })
in
    Typed


// --- 6. Query: fact_monthly_water_balance (add MonthStartDate for dim_date join!) ---
let
    Source = fnLoadJalNetraCSV("fact_monthly_water_balance.csv"),
    AddMonthStart = Table.AddColumn(Source, "month_start_date", each Date.FromText([year_month] & "-01"), type date),
    Typed = Table.TransformColumnTypes(AddMonthStart, {
        {"system_input_ml", type number},
        {"billed_authorized_ml", type number},
        {"unbilled_authorized_ml", type number},
        {"apparent_loss_ml", type number},
        {"real_physical_loss_ml", type number},
        {"nrw_volume_ml", type number},
        {"nrw_pct", type number},
        {"real_loss_prod_cost_inr", type number},
        {"apparent_loss_rev_inr", type number},
        {"total_nrw_rev_loss_inr", type number},
        {"stuck_meters_count", Int64.Type},
        {"tampered_meters_count", Int64.Type},
        {"estimated_bills_count", Int64.Type},
        {"collection_efficiency_pct", type number}
    })
in
    Typed


// --- 7. Query: fact_repairs ---
let
    Source = fnLoadJalNetraCSV("fact_repairs.csv"),
    Typed = Table.TransformColumnTypes(Source, {
        {"reported_date", type date},
        {"completed_date", type date},
        {"repair_cost_inr", type number},
        {"pre_7d_mnf_lph", type number},
        {"post_7d_mnf_lph", type number},
        {"mnf_reduction_pct", type number},
        {"verified_saved_kl_per_day", type number},
        {"monthly_savings_inr", type number},
        {"payback_days", type number},
        {"audit_verdict", type text}
    })
in
    Typed


// --- 8. OPTIONAL: Direct Live SQLite ODBC Connection ---
// Requires 64-bit SQLite3 ODBC Driver (ch-werner.de/sqliteodbc/)
/*
let
    Source = Odbc.DataSource("Driver={SQLite3 ODBC Driver};Database=C:\Users\HP\.gemini\antigravity\scratch\jalnetra\data\jalnetra.db;", [HierarchicalNavigation=true]),
    DailyAnomalies = Source{[Name="vw_mnf_daily_anomalies",Kind="View"]}[Data]
in
    DailyAnomalies
*/

// --- 9. OPTIONAL: PostgreSQL DirectQuery Connection ---
/*
let
    Source = PostgreSQL.Database("localhost:5432", "jalnetra_db"),
    DailyView = Source{[Schema="jalnetra", Item="vw_mnf_rolling_anomalies"]}[Data]
in
    DailyView
*/
