# JalNetra (WaterWatch Intelligence)
**Hyperlocal Non-Revenue Water ("Ghost-Loss"), Silent Underground Pipe-Leak & Phantom-Repair Audit Platform**

Built with **SQL (SQLite + PostgreSQL + SQL Server T-SQL)** · **Power BI Star-Schema Kit (CSV + Theme JSON + 40+ DAX Measures + Power Query M)** · **DeepSeek AI (V3/R1 + Offline Local NLP/SQL Fallback)** · **FastAPI + Zero-Dependency Interactive Control Room UI**.

---

## Real Unsolved Problem (Why JalNetra Is Different)
Har Indian city (aur globally kaafi municipalities) **35%–50% saaf peene ka paani zameen ke neeche hi kho deti hai** — silent cracks, failed joints, stuck valves, illegal night booster-pump tapping, aur galat meter calibration ki wajah se.

Traditional dashboards bas mahine ke end mein *"Total Billed vs Supplied"* dikhate hain. Wo ye **4 real problems kabhi solve nahi karte**:
1. **Silent Leak Blindness** — Road tootne ya paani behne se 2–4 hafte pehle hi 2 AM–4 AM ka Minimum Night Flow (MNF) badh chuka hota hai, par koi connect nahi karta.
2. **Excavating False Alarms** — Bulk meter drift (sensor error) ko real leak samajh kar sadak khod di jaati hai (lakhs wasted!).
3. **Phantom / Failed Contractor Repairs** — Contractors ticket `CLOSED` mark kar dete hain aur payment le lete hain, par asli underground leak band hi nahi hota!
4. **Disconnected Hinglish Citizen Complaints** — WhatsApp/1916 messages (*"Gali no 4 mein 3 din se ganda badbu wala paani aa raha hai"*) unstructured pade rehte hain, pressure drop + chlorine drop (sewage ingress!) ke saath fuse nahi hote.

**JalNetra** in chaaron signals ko **SQL Window Functions + Power BI Star Schema + DeepSeek AI** se ek single actionable control room mein jodta hai!

---

## Architecture

```mermaid
flowchart LR
    A["Hourly SCADA Telemetry\n(34,560 rows, 16 DMAs, 90d)"] --> D[("SQLite Database\ndata/jalnetra.db")]
    B["Monthly Billing +\nPipe Registry +\nWater Quality Labs"] --> D
    C["Hinglish/English Citizen\nComplaints (WhatsApp/1916)"] --> AI["DeepSeek AI Service\n(Live V3/R1 or Local NLP)"]
    AI --> D
    D --> V["7 Analytical SQL Views\n(CTEs, Window Z-Scores,\nIWA Balance, Repair Audit)"]
    V --> API["FastAPI Backend\n+ Read-Only SQL Lab\n+ Budget ROI Optimizer"]
    API --> UI["6-Page Interactive\nControl Room Web UI"]
    V --> PBI["Power BI Desktop Kit\n(10 CSVs + Theme JSON +\nDAX + Power Query M)"]
```

---

## Quick Start (1-Click Launch)
1. Double-click **`run.bat`** — OR run manually in PowerShell:
   ```powershell
   $py = "C:\Users\HP\AppData\Local\Python\bin\python.exe"
   & $py scripts\build_database.py
   & $py -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```
2. Open **`http://127.0.0.1:8000`** in your browser.
3. *(Optional)* **Enable Live DeepSeek AI (V3 / R1)**:
   - Click **"Local NLP Engine"** in the bottom-left sidebar inside the UI (OR copy `.env.example` → `.env` and set `DEEPSEEK_API_KEY=sk-...`).
   - Without an API key, all 3 AI features (Hinglish Complaint Parser, NL-to-SQL Copilot, Root-Cause Engineering Brief) still work **100% offline** via the transparent Local NLP/SQL Engine!

---

## What's Inside Each Layer

### 1. SQL Mastery (`sql/`)
- `01_schema_sqlite.sql` — 9 normalized tables (`dim_date`, `zones_dma`, `pipe_segments`, `flow_pressure_telemetry`, `monthly_billing`, `water_quality_samples`, `citizen_complaints`, `repair_work_orders`, `ai_copilot_logs`), PK/FK/CHECK constraints, indexes, and date-integrity triggers.
- `02_views_sqlite.sql` — 7 analytical views using **CTEs, Window Frames (`ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING`), Rolling Z-Scores, `LAG`, `RANK()`, `NTILE(4)`**:
  - `vw_star_fact_daily_dma`
  - `vw_dma_water_balance_monthly` (IWA Standard Real Physical vs Apparent Loss)
  - `vw_mnf_daily_anomalies` (Classifies `BURST_RISK`, `SILENT_LEAK`, `ILLEGAL_TAP`, `EMERGING_LEAK`, `METER_DRIFT`, `NORMAL`)
  - `vw_repair_roi_verification` (Pre-7d vs Post-7d MNF audit exposing **`PHANTOM_OR_FAILED_FIX`** with zero false positives on preventive maintenance!)
  - `vw_contamination_risk_events` (Low pressure + chlorine drop + coliform sewage-ingress detector)
  - `vw_prioritized_dispatch_queue` (Composite ROI & health-risk fix-first ranking)
  - `vw_complaint_leak_corroboration` (Proves SQL catches leaks **14–30 days BEFORE** citizen complaints!)
- `03_showcase_queries_sqlite.sql` — 12 portfolio-ready analytical queries (also runnable live in the **SQL Lab** page!).
- `04_postgres_schema_and_views.sql` — Portable PostgreSQL 15+ version (Supabase / Neon / pgAdmin).
- `05_sqlserver_tsql_analytics.sql` — Portable SQL Server T-SQL version (SSMS / Power BI).

### 2. Power BI Desktop Kit (`powerbi/`)
- `data/*.csv` — 10 clean UTF-8 Star-Schema CSV exports generated directly from `data/jalnetra.db`.
- `JalNetra_Theme.json` — Importable custom Power BI theme matching the Control Room palette.
- `DAX_Measures.dax` — 40+ documented DAX measures across 8 display folders (IWA Balance, Ghost Loss & CO₂, MNF Anomalies, Time Intelligence, Repair Audit, Health Risk, What-If Repair Budget Parameter, Dynamic Titles & Colors).
- `PowerQuery_M_Scripts.pq` — Parameterized CSV loader + SQLite ODBC + PostgreSQL DirectQuery snippets.
- `POWERBI_BUILD_GUIDE.md` — Star-Schema ERD (Mermaid), exact relationship cardinalities, 5-page visual-by-visual wireframe, Drill-Through setup, and Row-Level Security (RLS) DAX roles!

### 3. Live 6-Page Interactive Web Control Room (`frontend/` + `backend/`)
1. **Water Balance** — KPI strip, IWA Waterfall, 90-Day MNF Trend, Zone Real vs Apparent Stacked Bar, clickable 4×4 DMA Grid, Fix-First Queue.
2. **Ghost-Leak Radar** — Filterable anomaly classes, 24-Hour Signature Comparison (Silent Leak vs Illegal Tap vs Meter Drift vs Healthy), Flow vs Pressure Scatter, Early-Warning Lead Time Bar.
3. **Complaints AI (Hinglish)** — Live parser inserting into SQLite, Category Chart, `DMA-11` Pressure vs Chlorine Sewage-Ingress Curve, Water Quality Lab Alert table.
4. **Repair Audit & ROI** — What-If Repair Budget Slider (`₹1L–₹12L`) comparing JalNetra ROI/Health allocation vs naive Loudest-Complaint-First, Pre vs Post 7-day MNF Chart exposing `WO-1018` & `WO-1014`, Contractor Scorecard.
5. **Live SQL Lab** — Run 10 showcase queries or custom read-only SQL (protected by SQLite `mode=ro` URI + keyword guard) and export results to CSV.
6. **DeepSeek Copilot & Power BI Hub** — Ask questions in English/Hinglish → verified SQL + auto-chart + insight; one-click downloads for all Power BI CSVs, Theme JSON, DAX, M scripts & SQL files.

---

## Planted Discovery Stories (Explore Right Away!)
- **`DMA-11` (Gomti Vihar Sector-9)**: `BURST_RISK` (`P1_CRITICAL`) — +85% MNF, pressure dip < 0.6 bar, chlorine < 0.18 mg/L, **coliform detected**!
- **`DMA-03` (Old Kotwali Bazaar)**: `SILENT_LEAK` — SQL caught it **20 days before** the first citizen complained!
- **`DMA-07` (Industrial Belt Phase-2)**: `ILLEGAL_TAP` — massive 20:00–01:00 evening/night surge (`evening_to_morning_ratio > 1.25×`).
- **`DMA-14` (Kaveri Enclave East)**: `METER_DRIFT` — inflow reads high while pressure is totally healthy & 0 complaints → **do NOT excavate road!**
- **`DMA-05` (`WO-1018`) & `DMA-13` (`WO-1014`)**: Exposed **`PHANTOM_OR_FAILED_FIX`** — contractor closed tickets billing ₹2.97L combined, yet 7-day post-repair MNF barely moved!
- **`DMA-02` (`WO-1001`) & `DMA-09` (`WO-1002`)**: **`VERIFIED_EFFECTIVE`** — MNF plummeted ~35%!

---

## Run Automated Tests
```powershell
$py = "C:\Users\HP\AppData\Local\Python\bin\python.exe"
& $py -m pytest tests\test_jalnetra.py -v
```
