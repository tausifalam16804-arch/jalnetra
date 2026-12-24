# JalNetra — Complete Power BI Desktop Build Guide

This folder contains a **production-ready Star-Schema BI Kit** generated directly from the verified SQLite database (`data/jalnetra.db`). Import these files into Power BI Desktop in ~10 minutes to build the exact 5-page **Municipal Non-Revenue Water (Ghost-Loss) Control Room**.

## Contents of `powerbi/`
| File | Purpose |
|---|---|
| `data/*.csv` | 10 clean UTF-8 Star-Schema tables (34,560 hourly telemetry rows + daily/monthly facts + AI-parsed complaints + repair audit) |
| `JalNetra_Theme.json` | Official Power BI custom JSON theme (`View → Themes → Browse for themes`) |
| `DAX_Measures.dax` | 40+ documented DAX measures across 8 display folders (IWA Balance, Time Intelligence, Anomaly Detection, Repair Audit, What-If Simulator, Dynamic Colors) |
| `PowerQuery_M_Scripts.pq` | Parameterized CSV import, optional SQLite ODBC live connection & PostgreSQL DirectQuery |

---

## 1. Star-Schema Data Model (ERD)

```mermaid
erDiagram
    dim_date ||--o{ fact_daily_dma : "date_key (1:*)"
    dim_date ||--o{ fact_complaints : "date_key (1:*)"
    dim_date ||--o{ fact_water_quality : "date_key (1:*)"
    dim_date ||--o{ fact_hourly_telemetry : "date_key (1:*)"
    dim_dma ||--o{ dim_pipe : "dma_id (1:*)"
    dim_dma ||--o{ fact_daily_dma : "dma_id (1:*)"
    dim_dma ||--o{ fact_monthly_water_balance : "dma_id (1:*)"
    dim_dma ||--o{ fact_dispatch_priority : "dma_id (1:1)"
    dim_dma ||--o{ fact_repairs : "dma_id (1:*)"
    dim_dma ||--o{ fact_complaints : "dma_id (1:*)"
    dim_dma ||--o{ fact_water_quality : "dma_id (1:*)"
    dim_dma ||--o{ fact_hourly_telemetry : "dma_id (1:*)"
```

### Relationships Table (Model View)
| From Table (Many) | Column | To Table (One) | Column | Cardinality | Cross-Filter |
|---|---|---|---|---|---|
| `fact_daily_dma` | `dma_id` | `dim_dma` | `dma_id` | `*:1` | Single |
| `fact_daily_dma` | `date_key` | `dim_date` | `date_key` | `*:1` | Single |
| `fact_monthly_water_balance` | `dma_id` | `dim_dma` | `dma_id` | `*:1` | Single |
| `fact_monthly_water_balance` | `month_start_date` | `dim_date` | `date_key` | `*:1` | Single (mark `dim_date` as Date Table) |
| `fact_dispatch_priority` | `dma_id` | `dim_dma` | `dma_id` | `1:1` | Both |
| `fact_repairs` | `dma_id` | `dim_dma` | `dma_id` | `*:1` | Single |
| `fact_complaints` | `dma_id` | `dim_dma` | `dma_id` | `*:1` | Single |
| `fact_complaints` | `date_key` | `dim_date` | `date_key` | `*:1` | Single |
| `fact_water_quality` | `dma_id` | `dim_dma` | `dma_id` | `*:1` | Single |
| `fact_water_quality` | `date_key` | `dim_date` | `date_key` | `*:1` | Single |
| `dim_pipe` | `dma_id` | `dim_dma` | `dma_id` | `*:1` | Single |
| `fact_hourly_telemetry` | `dma_id` | `dim_dma` | `dma_id` | `*:1` | Single |
| `fact_hourly_telemetry` | `date_key` | `dim_date` | `date_key` | `*:1` | Single |

> **Tip**: Set `fact_daily_dma[anomaly_type]` and `dim_dma[latitude]`/`[longitude]` data categories (`Latitude`, `Longitude`) for Power BI Azure/Filled Map visuals!

---

## 2. Step-by-Step Setup in Power BI Desktop
1. Open **Power BI Desktop → Blank Report**.
2. **View → Themes → Browse for themes** → select `JalNetra_Theme.json`.
3. **Transform data → Manage Parameters → New Parameter**:
   - Name: `pDataFolder` | Type: `Text` | Value: `C:\Users\HP\.gemini\antigravity\scratch\jalnetra\powerbi\data\`
4. Load all CSVs using `PowerQuery_M_Scripts.pq` (or simply **Get Data → Folder** pointing to `powerbi/data/`).
5. Right-click `dim_date` → **Mark as date table** → choose `date_key`.
6. Create a blank **Enter Data** table named `_Measures`, then paste measures from `DAX_Measures.dax`.
7. Add **Modeling → New Parameter → Numeric Range**:
   - Name: `Repair Budget Lakhs` | Min: `1` | Max: `15` | Increment: `0.5` | Default: `5`
   - Place its slicer on **Page 4 (Repair Audit & ROI Simulator)**.

---

## 3. Five-Page Executive Report Blueprint

### Page 1 — Executive Water Balance (IWA Overview)
- **Top Slicers**: `dim_date[year_month]`, `dim_dma[city_zone]`, `dim_dma[primary_pipe_material]`
- **5 KPI Cards**: `[System Input (ML)]`, `[NRW %]`, `[Daily Ghost Leak (MLD)]`, `[NRW Revenue Loss (INR Lakhs)]`, `[Annual Wasted CO2 (Tonnes)]`
- **Waterfall Chart**: IWA Balance breakdown (`System Input` → `Billed Authorized` → `Unbilled Auth` → `Apparent Loss` → `Real Physical Loss`)
- **Stacked Bar Chart**: Real Physical Loss vs Apparent Commercial Loss by `city_zone`
- **Map Visual**: Bubble map (`latitude`, `longitude`, bubble size = `[Daily Ghost Leak (kL/day)]`, color = `[NRW Status Color]`)
- **Matrix**: DMA Leaderboard with conditional-formatted data bars on `nrw_pct` and `est_daily_rev_loss_inr`

### Page 2 — Ghost-Leak Radar (MNF Anomaly Engine)
- **KPI Strip**: `[Silent Leaks Detected]`, `[Illegal Taps Flagged]`, `[Meter Drift Alerts]`, `[Active Critical or High DMAs]`
- **Combo Line & Area Chart**: X-axis `dim_date[date_key]` | Lines: `[Avg MNF (LPH)]`, `[Baseline MNF (LPH)]`, `[MNF Rolling 14d Avg (LPH)]` — clearly shows leak onset vs healthy baseline!
- **24-Hour Signature Line Chart**: X-axis `fact_hourly_telemetry[hour_of_day]` | Y-axis `inflow_lph` | Legend `dma_id` (visually compares **Silent Leak `DMA-03`** vs **Illegal Night Tap `DMA-07`** vs **Healthy `DMA-15`**!)
- **Scatter Plot**: X = `mnf_pct_above_baseline` | Y = `night_pressure_bar` | Bubble = `est_daily_leak_kl` | Legend = `anomaly_type` (spots **`DMA-14` Meter Drift** immediately — high flow, high pressure!)

### Page 3 — Citizen Complaints AI & Contamination Ingress
- **Cards**: `[Total Citizen Complaints]`, `[Open Contamination Alerts]`, `[Critical Sewage Ingress Events]`, `[Avg AI Extraction Confidence %]`
- **Clustered Bar**: Complaints by `ai_category` & `ai_severity`
- **Dual-Axis Chart**: `min_pressure_bar` vs `residual_chlorine_mg_l` across `date_key` (exposes sewage-ingress dip in `DMA-11`!)
- **Table Visual**: Raw Hinglish Complaint → AI Summary → Category → Severity → Recommended Action → Extraction Source (`deepseek-api` / `local-nlp-engine`)

### Page 4 — Repair ROI & Phantom-Fix Audit (+ Budget Simulator)
- **Slicer**: `Repair Budget Lakhs` (What-If Slider!)
- **Cards**: `[Phantom or Failed Fixes]`, `[Wasted Spend on Failed Fixes (INR)]`, `[Projected Water Recovered (kL/day)]`, `[Projected Annual Savings (INR Lakhs)]`, `[Projected Payback (Days)]`
- **Grouped Bar Chart**: `pre_7d_mnf_lph` vs `post_7d_mnf_lph` by `work_order_id` (exposes `WO-1018` & `WO-1014` flat lines!)
- **Audit Table**: Contractor Scorecard with conditional color `[Audit Verdict Color]`
- **Dispatch Priority Table**: Filtered to `[DMA Within Budget Flag] = 1` — shows the exact optimal fix-first list for the selected budget!

### Page 5 — DMA Deep-Dive (Drill-Through Target)
- Configure **Drill-Through** on `dim_dma[dma_id]`.
- Shows dynamic title `[DMA Selected Subtitle]`, pipe segments table (`dim_pipe`), burst history by `material`, local hourly curve, linked complaints, and repair history.

---

## 4. Row-Level Security (RLS) Roles
**Modeling → Manage Roles**:
- `CommissionerRole` — no filter (sees all 16 DMAs & financials)
- `ZoneEngineerRole` — table `dim_dma`, DAX filter:
  ```dax
  [city_zone] = LOOKUPVALUE(dim_dma[city_zone], dim_dma[ward_engineer], USERPRINCIPALNAME())
  ```
- `NorthZoneDemo` (for live testing via *View As*): `[city_zone] = "North"`
