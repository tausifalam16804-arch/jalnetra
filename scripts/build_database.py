"""
JalNetra (WaterWatch Intelligence) — Deterministic Database Builder & Seeder
Creates SQLite DB from sql/01_schema_sqlite.sql + sql/02_views_sqlite.sql,
populates 90 days of realistic municipal water telemetry (34,560 hourly rows)
with planted real-world anomalies, and exports clean Star-Schema CSVs to powerbi/data/.
"""

from __future__ import annotations

import csv
import math
import random
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "jalnetra.db"
SCHEMA_SQL = ROOT / "sql" / "01_schema_sqlite.sql"
VIEWS_SQL = ROOT / "sql" / "02_views_sqlite.sql"
POWERBI_DATA_DIR = ROOT / "powerbi" / "data"

RNG = random.Random(20261224)

END_DATE = date(2026, 12, 24)
NUM_DAYS = 90
START_DATE = END_DATE - timedelta(days=NUM_DAYS - 1)  # 2026-09-26

# 16 realistic District Metered Areas across 4 city zones (4x4 spatial grid)
DMAS = [
    # (id, name, ward, zone, lat, lon, elev, pop, conns, dom%, com%, mat, km, age, target_nrw, base_mnf, repair_cost, prod_cost, tariff, engineer, r, c)
    ("DMA-01", "Azad Nagar Old",          12, "North", 28.698, 77.181, 219.4, 24500, 4900, 84, 16, "CI",   18.4, 38, 18.0, 12800, 145000, 18.0, 27.0, "R. K. Sharma",      1, 1),
    ("DMA-02", "Shanti Colony",            8, "North", 28.702, 77.204, 221.0, 19800, 4100, 88, 12, "DI",   14.2, 16, 15.0,  9800, 118000, 18.0, 26.0, "Priya Verma",       1, 2),
    ("DMA-03", "Old Kotwali Bazaar",       3, "North", 28.691, 77.226, 216.8, 31200, 6200, 58, 42, "CI",   24.6, 48, 20.0, 16800, 210000, 19.0, 31.0, "Arvind Mishra",     1, 3),
    ("DMA-04", "Model Town West",         15, "North", 28.705, 77.248, 223.5, 17600, 3600, 90, 10, "HDPE", 12.8,  7, 14.0,  8600,  95000, 17.5, 26.0, "Neha Kulkarni",     1, 4),

    ("DMA-05", "Rajeshwar Nagar",         21, "West",  28.675, 77.172, 214.2, 23400, 4650, 79, 21, "AC",   17.9, 31, 18.0, 12200, 165000, 18.0, 28.0, "Sandeep Yadav",     2, 1),
    ("DMA-06", "Green Park Extension",    19, "West",  28.678, 77.198, 218.0, 16200, 3400, 85, 15, "HDPE", 11.4,  9, 14.0,  8100,  92000, 17.5, 27.0, "Kavita Joshi",      2, 2),
    ("DMA-07", "Industrial Belt Phase-2", 27, "East",  28.669, 77.232, 212.6, 18900, 3100, 28, 72, "DI",   21.5, 22, 16.0, 14200, 138000, 18.5, 36.0, "Manoj Tiwari",      2, 3),
    ("DMA-08", "Station Road Hub",        24, "East",  28.674, 77.256, 213.8, 26800, 5100, 62, 38, "CI",   19.6, 35, 19.0, 14400, 172000, 18.5, 30.0, "Deepak Chauhan",    2, 4),

    ("DMA-09", "Nehru Park",              31, "West",  28.651, 77.176, 215.5, 21400, 4300, 86, 14, "DI",   15.7, 18, 15.0, 10800, 125000, 18.0, 27.0, "Anita Deshmukh",    3, 1),
    ("DMA-10", "Lakshmi Market",          33, "West",  28.649, 77.202, 213.1, 22900, 4550, 68, 32, "PVC",  16.3, 24, 17.0, 11800, 142000, 18.0, 29.0, "Vikram Rawat",      3, 2),
    ("DMA-11", "Gomti Vihar Sector-9",    36, "East",  28.645, 77.229, 210.4, 29400, 5850, 82, 18, "CI",   22.8, 41, 19.0, 15600, 195000, 19.0, 28.0, "Sunil Pandey",      3, 3),
    ("DMA-12", "Subhash Enclave",         38, "East",  28.652, 77.259, 214.9, 20600, 4150, 81, 19, "PVC",  15.1, 20, 16.0, 10400, 128000, 18.0, 27.5, "Meenakshi Nair",    3, 4),

    ("DMA-13", "Bhimtal Colony",          42, "South", 28.624, 77.182, 209.7, 21800, 4400, 87, 13, "AC",   16.9, 33, 18.0, 11500, 152000, 18.0, 26.5, "Harish Gautam",     4, 1),
    ("DMA-14", "Kaveri Enclave East",     45, "South", 28.621, 77.208, 217.2, 19200, 3850, 83, 17, "DI",   14.8, 14, 15.0,  9900, 110000, 17.5, 27.5, "Ritu Malhotra",     4, 2),
    ("DMA-15", "Vivek Vihar Heights",     48, "South", 28.626, 77.234, 224.1, 18100, 3700, 91,  9, "HDPE", 12.2,  5, 13.0,  8800,  88000, 17.5, 27.0, "Amitabh Sinha",     4, 3),
    ("DMA-16", "Sarojini Layout",         50, "South", 28.619, 77.258, 219.8, 16900, 3450, 89, 11, "DI",   13.0, 11, 14.0,  8400,  98000, 17.5, 26.5, "Pooja Bhatt",       4, 4),
]

LANDMARKS = {
    "DMA-01": ["Gali No 4 Hanuman Mandir", "Khasra Road Pullia", "Bada Kuan Chowk"],
    "DMA-02": ["Shanti Park Gate-2", "Community Hall Lane", "B-Block Overhead Tank"],
    "DMA-03": ["Sabzi Mandi West Gate", "Kotwali Thana Road", "Sarafa Bazaar Chauraha"],
    "DMA-04": ["Model Town Club Road", "C-12 Corner Park", "Ring Road Service Lane"],
    "DMA-05": ["Rajeshwar Bus Stop", "Primary School Lane", "Transformer Gali No 7"],
    "DMA-06": ["Green Park Nursery", "D-Block Jogging Track", "Lotus Circle"],
    "DMA-07": ["MIDC Plot 42 Corner", "Transport Nagar Gate", "Godown Lane East"],
    "DMA-08": ["Railway Crossing South", "Auto Stand Road", "Hotel Plaza Lane"],
    "DMA-09": ["Nehru Fountain Chowk", "Library Road", "A-Block Market"],
    "DMA-10": ["Lakshmi Temple Gali", "Cloth Market Rear", "Bank Square"],
    "DMA-11": ["Sector-9 Water Tank", "Anganwadi Lane", "Nala Bridge Approach"],
    "DMA-12": ["Subhash Chowk", "Clinic Wali Gali", "E-Block Park"],
    "DMA-13": ["Bhimtal Talab Road", "Post Office Gali", "Pump House No 3"],
    "DMA-14": ["Kaveri Tower Main Gate", "East Boulevard", "Metro Feeder Stop"],
    "DMA-15": ["Heights Club House", "Solar Pump Yard", "Tower-C Lane"],
    "DMA-16": ["Sarojini Park South", "School Bus Bay", "Phase-1 Crossing"],
}

# Realistic diurnal demand shape (hour 0..23) — 2-4 AM is true Minimum Night Flow
DIURNAL_BASE = [
    0.34, 0.28, 0.25, 0.24, 0.26, 0.42,  # 00-05
    0.78, 1.18, 1.32, 1.16, 0.92, 0.76,  # 06-11
    0.68, 0.66, 0.62, 0.60, 0.72, 0.94,  # 12-17
    1.12, 1.16, 0.98, 0.76, 0.56, 0.42,  # 18-23
]


def season_for(d: date) -> str:
    if d.month == 9:
        return "Monsoon-End"
    if d.month in (10, 11):
        return "Post-Monsoon"
    return "Winter"


def day_str(offset: int) -> str:
    return (START_DATE + timedelta(days=offset)).isoformat()


def scenario_effects(dma_id: str, d_idx: int, hour: int) -> tuple[float, float, float, str]:
    """
    Returns (extra_leak_multiplier_of_base_mnf, evening_boost_lph_mult, pressure_drop_bar, sensor_status)
    so every DMA exhibits a realistic, physically coherent water engineering behavior!
    """
    extra_mnf = 0.0
    eve_mult = 1.0
    p_drop = 0.0
    status = "OK"

    if dma_id == "DMA-03":
        # Old Kotwali Bazaar: Silent underground leak steadily worsening from day 42 onward!
        if d_idx >= 42:
            progress = min((d_idx - 42) / 47.0, 1.0)
            extra_mnf = 0.16 + 0.40 * progress  # reaches +56% above baseline MNF
            p_drop = 0.25 + 0.60 * progress     # still >= 1.2 bar so classifies as SILENT_LEAK (not burst)
    elif dma_id == "DMA-11":
        # Gomti Vihar Sector-9: Severe impending BURST_RISK + negative/low pressure sewage ingress!
        if d_idx >= 55:
            progress = min((d_idx - 55) / 34.0, 1.0)
            extra_mnf = 0.22 + 0.56 * progress  # climbs to +78% above baseline!
            p_drop = 0.55 + 1.15 * progress     # drops min pressure below 0.6 bar!
    elif dma_id == "DMA-01":
        # Azad Nagar Old: Chronic silent leak ramping from day 48
        if d_idx >= 48:
            progress = min((d_idx - 48) / 41.0, 1.0)
            extra_mnf = 0.12 + 0.26 * progress  # ~+38%
            p_drop = 0.20 + 0.35 * progress
    elif dma_id == "DMA-07":
        # Industrial Belt Phase-2: ILLEGAL evening/night tapping (20:00-01:00) + mild overnight trickle
        if d_idx >= 30:
            extra_mnf = 0.16
            if hour in (20, 21, 22, 23):
                eve_mult = 2.38  # pushes evening_to_morning_ratio cleanly > 1.30!
            elif hour in (0, 1):
                eve_mult = 1.65
            p_drop = 0.28
    elif dma_id == "DMA-14":
        # Kaveri Enclave East: Faulty Bulk METER_DRIFT (high inflow reading, healthy pressure, no complaints!)
        if d_idx >= 66:
            extra_mnf = 0.24
            p_drop = -0.04  # pressure stays totally healthy (~2.65 bar) -> sensor drift!
            status = "DRIFT_SUSPECT"
    elif dma_id == "DMA-12":
        # Subhash Enclave: EMERGING_LEAK — just spiked in the last 2 days so rolling Z-score jumps!
        if d_idx >= 88:
            extra_mnf = 0.21 + 0.02 * (d_idx - 88)
            p_drop = 0.18
    elif dma_id == "DMA-02":
        # Shanti Colony: Verified repair SUCCESS! Leak days 18..45, fixed day 45 -> drops sharply!
        if 18 <= d_idx <= 45:
            extra_mnf = 0.56
            p_drop = 0.55
        elif d_idx >= 46:
            extra_mnf = 0.01
    elif dma_id == "DMA-09":
        # Nehru Park: Verified repair SUCCESS! Leak days 32..58, fixed day 58 -> huge savings!
        if 32 <= d_idx <= 58:
            extra_mnf = 0.62
            p_drop = 0.62
        elif d_idx >= 59:
            extra_mnf = 0.02
    elif dma_id == "DMA-08":
        # Station Road Hub: PARTIAL_FIX — leak days 28..62 (+44%), patched on day 62 -> still +25%!
        if 28 <= d_idx <= 62:
            extra_mnf = 0.44
            p_drop = 0.42
        elif d_idx >= 63:
            extra_mnf = 0.25
            p_drop = 0.24
    elif dma_id == "DMA-05":
        # Rajeshwar Nagar: PHANTOM_OR_FAILED_FIX! Closed WO on day 68 yet leak stayed at +39%!
        if d_idx >= 38:
            extra_mnf = 0.39 + (0.01 if d_idx > 68 else 0.0)
            p_drop = 0.40
    elif dma_id == "DMA-13":
        # Bhimtal Colony: PHANTOM_OR_FAILED_FIX! Closed WO on day 52 yet leak crept from +30% to +35%!
        if d_idx >= 30:
            extra_mnf = 0.30 if d_idx <= 52 else 0.35
            p_drop = 0.34
    elif dma_id == "DMA-10":
        # Lakshmi Market: Recent repair completed 2 days ago (day 87) — PENDING_VERIFICATION
        if 45 <= d_idx <= 87:
            extra_mnf = 0.33
            p_drop = 0.32
        elif d_idx >= 88:
            extra_mnf = 0.04
            p_drop = 0.05

    return extra_mnf, eve_mult, p_drop, status


def build_database() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")

    # 1. Apply schema
    conn.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))

    # 2. Populate dim_date (90 days)
    date_rows = []
    for i in range(NUM_DAYS):
        d = START_DATE + timedelta(days=i)
        dow = int(d.strftime("%w"))
        date_rows.append((
            d.isoformat(),
            int(d.strftime("%Y%m%d")),
            d.year,
            (d.month - 1) // 3 + 1,
            d.month,
            d.strftime("%b"),
            d.strftime("%Y-%m"),
            int(d.strftime("%W")) + 1,
            d.day,
            dow,
            d.strftime("%a"),
            1 if dow in (0, 6) else 0,
            season_for(d),
        ))
    conn.executemany(
        "INSERT INTO dim_date VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", date_rows
    )

    # 3. Populate zones_dma
    conn.executemany(
        "INSERT INTO zones_dma VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        DMAS,
    )

    # 4. Populate pipe_segments (6 per DMA = 96 segments)
    pipe_rows = []
    soil_map = {"CI": "High", "AC": "High", "PVC": "Medium", "DI": "Medium", "HDPE": "Low"}
    for dma in DMAS:
        dma_id, _, _, _, _, _, _, _, _, _, _, mat, net_km, avg_age, _, _, _, _, _, _, _, _ = dma
        for seg_idx in range(1, 7):
            p_id = f"P-{dma_id.split('-')[1]}-{seg_idx:02d}"
            landmark = LANDMARKS[dma_id][(seg_idx - 1) % 3] + f" Sec-{seg_idx}"
            age = max(2, avg_age + RNG.randint(-8, 9))
            install_year = max(1972, min(2024, 2026 - age))
            diam = RNG.choice([150, 200, 250, 300, 400])
            length_m = round((net_km * 1000.0 / 6.0) * RNG.uniform(0.82, 1.18), 1)
            p_rating = 6.0 if mat in ("HDPE", "DI") else 4.5 if mat == "PVC" else 3.5
            soil = soil_map[mat]
            base_bursts = {"CI": 3, "AC": 2, "PVC": 1, "DI": 1, "HDPE": 0}[mat]
            if dma_id in ("DMA-03", "DMA-11"):
                base_bursts += 2
            bursts = max(0, base_bursts + RNG.randint(-1, 2))
            cond = max(18, min(97, int(96 - age * 1.15 - bursts * 6.5 + RNG.randint(-5, 5))))
            rep_cost = round(length_m * (diam / 200.0) * 4200.0, 0)
            pipe_rows.append((
                p_id, dma_id, landmark, mat, diam, length_m, install_year,
                p_rating, soil, bursts, cond, rep_cost
            ))
    conn.executemany(
        "INSERT INTO pipe_segments VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", pipe_rows
    )

    # 5. Populate hourly flow_pressure_telemetry (16 * 90 * 24 = 34,560 rows)
    tel_rows = []
    monthly_totals: dict[tuple[str, str], float] = {}
    for dma in DMAS:
        dma_id = dma[0]
        base_mnf = dma[15]
        # Healthy peak factor so consumption matches population * ~135 LPCD
        base_scale = base_mnf / 0.25  # avg diurnal factor around 0.72, night 0.25
        for d_idx in range(NUM_DAYS):
            d = START_DATE + timedelta(days=d_idx)
            d_key = d.isoformat()
            ym = d.strftime("%Y-%m")
            weekend_bump = 1.04 if d.weekday() >= 5 else 1.0
            seasonal_bump = 1.05 - 0.08 * (d_idx / NUM_DAYS)  # slightly cooler winter demand

            for hour in range(24):
                extra_mnf, eve_mult, p_drop, status = scenario_effects(dma_id, d_idx, hour)
                # Legitimate demand
                est_cons = base_scale * DIURNAL_BASE[hour] * weekend_bump * seasonal_bump
                est_cons *= RNG.uniform(0.95, 1.05)

                # Background benign seepage (varies slightly by pipe material/age)
                age_factor = 0.04 + (dma[13] / 100.0) * 0.14
                bg_seepage = base_mnf * age_factor * RNG.uniform(0.9, 1.1)

                # Actual meter inflow (includes leak + evening illegal tap)
                leak_lph = base_mnf * extra_mnf * RNG.uniform(0.95, 1.05)
                if status == "DRIFT_SUSPECT":
                    # Sensor over-reads steadily without extra physical flow loss
                    inflow = est_cons + bg_seepage + leak_lph
                else:
                    inflow = est_cons * (eve_mult if hour in (20, 21, 22, 23, 0, 1) else 1.0) + bg_seepage + leak_lph

                # Realistic pressure curve (lower during morning peak, higher at night unless leaking)
                nominal_p = 2.75 - 0.45 * max(0, DIURNAL_BASE[hour] - 0.7) + (dma[6] - 216.0) * 0.012
                pressure = nominal_p - p_drop + RNG.uniform(-0.08, 0.08)
                pressure = max(0.35, min(3.6, pressure))

                # Tank level oscillates inversely with demand
                tank = 76.0 - 24.0 * max(0, DIURNAL_BASE[hour] - 0.65) - (extra_mnf * 18.0) + RNG.uniform(-3.0, 3.0)
                tank = max(16.0, min(97.0, tank))

                # Pump energy ~0.42 kWh/kL scaled by head/pressure need
                kwh = (inflow / 1000.0) * (0.40 + (0.12 if pressure > 2.4 else 0.05)) * RNG.uniform(0.96, 1.04)

                tel_rows.append((
                    dma_id, d_key, hour, f"{d_key} {hour:02d}:00:00",
                    round(inflow, 1), round(est_cons, 1), round(pressure, 2),
                    round(tank, 1), round(kwh, 2), status,
                ))
                monthly_totals[(dma_id, ym)] = monthly_totals.get((dma_id, ym), 0.0) + inflow / 1_000_000.0

    conn.executemany(
        """INSERT INTO flow_pressure_telemetry
           (dma_id, date_key, hour_of_day, recorded_at, inflow_lph, estimated_consumption_lph,
            pressure_bar, tank_level_pct, pump_kwh, sensor_status)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        tel_rows,
    )

    # 6. Populate monthly_billing reconciled directly with SCADA system_input_ml!
    bill_rows = []
    for dma in DMAS:
        dma_id = dma[0]
        mat = dma[11]
        conns = dma[8]
        for (did, ym), input_ml in sorted(monthly_totals.items()):
            if did != dma_id:
                continue
            # Derive realistic physical vs commercial loss by DMA scenario
            real_pct = {"HDPE": 0.08, "DI": 0.14, "PVC": 0.17, "AC": 0.24, "CI": 0.29}[mat]
            app_meter_pct = 0.045 + (0.04 if mat in ("CI", "AC") else 0.0)
            app_theft_pct = 0.025
            if dma_id == "DMA-03" and ym >= "2026-11":
                real_pct += 0.14
            elif dma_id == "DMA-11" and ym >= "2026-11":
                real_pct += 0.16
            elif dma_id == "DMA-07":
                app_theft_pct += 0.13
                app_meter_pct += 0.05
            elif dma_id in ("DMA-05", "DMA-13") and ym >= "2026-11":
                real_pct += 0.11
            elif dma_id == "DMA-14" and ym == "2026-12":
                app_meter_pct += 0.11
            elif dma_id in ("DMA-02", "DMA-09") and ym == "2026-12":
                real_pct = max(0.09, real_pct - 0.05)

            unbilled_auth = input_ml * 0.022
            app_meter = input_ml * app_meter_pct * RNG.uniform(0.94, 1.06)
            app_theft = input_ml * app_theft_pct * RNG.uniform(0.92, 1.08)
            real_loss = input_ml * real_pct * RNG.uniform(0.95, 1.05)
            billed_total = max(input_ml * 0.35, input_ml - unbilled_auth - app_meter - app_theft - real_loss)
            billed_metered = billed_total * (0.91 if mat in ("HDPE", "DI") else 0.80)
            billed_unmetered = billed_total - billed_metered

            stuck = int(conns * app_meter_pct * RNG.uniform(0.85, 1.15))
            tampered = int(conns * app_theft_pct * (0.45 if dma_id == "DMA-07" else 0.25))
            estimated = int(stuck * 1.45)
            coll_eff = round(min(97.5, max(68.0, 93.0 - (app_theft_pct * 80.0) + RNG.uniform(-2.0, 2.0))), 1)

            bill_rows.append((
                dma_id, ym, round(input_ml, 3), round(billed_metered, 3), round(billed_unmetered, 3),
                round(unbilled_auth, 3), round(app_meter, 3), round(app_theft, 3),
                stuck, tampered, estimated, coll_eff,
            ))
    conn.executemany(
        """INSERT INTO monthly_billing
           (dma_id, year_month, system_input_ml, billed_metered_ml, billed_unmetered_ml,
            unbilled_authorized_ml, apparent_loss_meter_ml, apparent_loss_theft_ml,
            stuck_meters_count, tampered_meters_count, estimated_bills_count, collection_efficiency_pct)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        bill_rows,
    )

    # 7. Populate water_quality_samples (bi-weekly + targeted crisis samples)
    wq_rows = []
    for dma in DMAS:
        dma_id = dma[0]
        sample_days = list(range(3, NUM_DAYS, 7))
        for d_idx in sample_days:
            d_key = day_str(d_idx)
            pt = RNG.choice(LANDMARKS[dma_id])
            chlorine = RNG.uniform(0.45, 0.72)
            turbidity = RNG.uniform(0.8, 2.3)
            tds = RNG.uniform(210, 390)
            ph = RNG.uniform(7.0, 7.7)
            coliform = 0

            if dma_id == "DMA-11" and d_idx >= 66:
                chlorine = RNG.uniform(0.06, 0.18)
                turbidity = RNG.uniform(4.8, 8.9)
                tds = RNG.uniform(460, 640)
                coliform = 1 if d_idx >= 73 else 0
            elif dma_id == "DMA-03" and d_idx >= 68:
                chlorine = RNG.uniform(0.16, 0.28)
                turbidity = RNG.uniform(3.4, 5.6)
                tds = RNG.uniform(390, 510)
            elif dma_id == "DMA-01" and d_idx >= 72:
                chlorine = RNG.uniform(0.20, 0.34)
                turbidity = RNG.uniform(2.8, 4.4)
            elif dma_id == "DMA-05" and d_idx >= 70:
                chlorine = RNG.uniform(0.22, 0.35)
                turbidity = RNG.uniform(2.7, 4.1)

            status = "UNSAFE" if coliform == 1 or (chlorine < 0.18 and turbidity > 5.0) else \
                     "ADVISORY" if chlorine < 0.25 or turbidity > 4.2 else "SAFE"
            wq_rows.append((
                dma_id, d_key, pt, round(chlorine, 2), round(turbidity, 2),
                round(tds, 0), round(ph, 2), coliform, status
            ))
    conn.executemany(
        """INSERT INTO water_quality_samples
           (dma_id, date_key, sampling_point, residual_chlorine_mg_l, turbidity_ntu,
            tds_mg_l, ph_level, coliform_detected, lab_status)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        wq_rows,
    )

    # 8. Populate citizen_complaints (Authentic Hinglish & English complaints)
    comp_templates = [
        ("SILENT_LEAK", 4, 0, "Hinglish", "Subah subah gali mein sadak ke neeche se geela paani nikal raha hai, 3 din se ruk nahi raha.", "Seepage detected near road surface", "Deploy acoustic leak-detection team within 24h"),
        ("SILENT_LEAK", 3, 0, "English",  "Continuous wet patch and slow bubbling near footpath valve box for past 4 days.", "Persistent valve-box seepage reported", "Inspect service joint and tighten/clamp collar"),
        ("LOW_PRESSURE", 4, 0, "Hinglish", "Pichle 5 din se subah paani bahut slow aa raha hai, upar ki tanki bilkul nahi bhar rahi.", "Severe morning low-pressure zone complaint", "Check upstream pressure & silent branch leak"),
        ("LOW_PRESSURE", 3, 0, "English",  "Water pressure dropped sharply since last week; motor runs dry during 7 AM supply.", "Drop in domestic supply pressure", "Verify DMA PRV valve setting and line blockage"),
        ("CONTAMINATION", 5, 1, "Hinglish", "Aaj subah ganda aur badbu wala paani aaya hai, peene layak bilkul nahi hai, bachon ko khatra hai.", "Foul-smelling turbid water — sewage ingress risk", "URGENT: Flush line, test coliform & raise chlorine"),
        ("CONTAMINATION", 5, 1, "Hinglish", "Nal se peela aur mitti jaisa paani aa raha hai pichle 2 din se, health emergency ho sakti hai.", "Yellowish muddy water indicating possible ingress", "Issue boil-water advisory & inspect low-pressure joint"),
        ("CONTAMINATION", 4, 1, "English",  "Brownish water with foul odor during first 15 minutes of morning supply.", "Turbid foul-odor water at supply start", "Chlorination audit + cross-connection inspection"),
        ("PIPE_BURST", 5, 0, "Hinglish", "Main pipeline phat gayi hai, road pe poora paani bhar gaya hai, traffic band hone wala hai.", "Active main pipe burst causing road flooding", "Dispatch emergency crew & isolate sluice valve"),
        ("PIPE_BURST", 5, 0, "English",  "Heavy water gushing out from underground junction near main gate since 6 AM.", "Major underground junction rupture", "Immediate isolation & pipe-section replacement"),
        ("ILLEGAL_TAP", 3, 0, "Hinglish", "Raat ko 9 baje ke baad kuch godown wale sidha main line se booster pump laga ke paani kheench rahe hain.", "Suspected illegal night booster tapping", "Conduct surprise night vigilance raid & seal tap"),
        ("VALVE_FAULT", 3, 0, "Hinglish", "Chowk wala gate valve tight ho gaya hai aur side se halka leak bhi kar raha hai.", "Jammed leaking sluice/gate valve", "Schedule valve overhaul & gland packing"),
        ("METER_ISSUE", 2, 0, "English",  "Water meter dial appears stuck for two billing cycles; estimated bill seems inflated.", "Stuck/faulty domestic meter", "Queue consumer meter replacement & recalibration"),
    ]
    channels = ["WhatsApp", "Helpline 1916", "Mobile App", "Portal"]

    # Carefully timed story complaints so Early-Warning Lead Time proves SQL beats citizens!
    curated_complaints = [
        # DMA-03: SQL alerts on day 42, FIRST complaint arrives on day 62 (20-day lead!)
        ("DMA-03", 62, "LOW_PRESSURE", 4, 0, "Hinglish", "Sabzi Mandi West Gate ke paas subah paani bahut slow aa raha hai, 2 din se tanki half bhi nahi bhari.", "First pressure drop noticed in Old Kotwali"),
        ("DMA-03", 67, "SILENT_LEAK", 4, 0, "Hinglish", "Kotwali Thana Road pe footpath ke paas bina barish paani jama hai, lagta hai andar pipe phuta hai.", "Underground seepage surfacing near Thana Road"),
        ("DMA-03", 71, "CONTAMINATION", 4, 1, "Hinglish", "Sarafa Bazaar mein subah halka badbu aur mitti wala paani aaya hai.", "Early turbidity + odor warning in bazaar"),
        ("DMA-03", 76, "SILENT_LEAK", 5, 0, "English", "Continuous water flow seeping out from brick seam opposite old post box.", "Escalating seepage confirming active underground crack"),
        ("DMA-03", 81, "LOW_PRESSURE", 5, 0, "Hinglish", "Pichle ek hafte se poori gali mein zero pressure hai, tanker bulana pad raha hai.", "Severe local pressure collapse in DMA-03"),
        ("DMA-03", 85, "CONTAMINATION", 5, 1, "Hinglish", "Nal ka paani peela aa raha hai aur chlorine ki jagah gandi badbu hai.", "Critical contamination signal correlated with pressure dip"),
        ("DMA-03", 88, "PIPE_BURST", 5, 0, "Hinglish", "Subah 6 baje Kotwali Road junction pe surface pe paani ubhal kar bahar aane laga.", "Crack widening toward surface burst"),

        # DMA-11: SQL alerts day 55, complaints surge from day 69 (14-day lead!) + acute sewage ingress!
        ("DMA-11", 69, "LOW_PRESSURE", 4, 0, "Hinglish", "Sector-9 Water Tank ke neeche wali line mein pressure achanak bahut gir gaya hai.", "Sudden pressure loss near Sector-9 tank"),
        ("DMA-11", 72, "CONTAMINATION", 5, 1, "Hinglish", "Nala Bridge ke paas subah ganda kala-peela paani aa raha hai, bahut badbu hai!", "Suspected sewage ingress near nala crossing"),
        ("DMA-11", 75, "CONTAMINATION", 5, 1, "Hinglish", "Bachon ko pet dard ho raha hai, nal ke paani mein mitti aur gandi smell aa rahi hai.", "Health-impact contamination alert in Gomti Vihar"),
        ("DMA-11", 78, "PIPE_BURST", 5, 0, "Hinglish", "Anganwadi Lane mein road dhans rahi hai aur side se paani beh raha hai.", "Sub-surface washout signaling imminent burst"),
        ("DMA-11", 81, "CONTAMINATION", 5, 1, "English", "Turbid foul-smelling water supplied again at 6:30 AM, urgent lab check required.", "Repeated unsafe quality report"),
        ("DMA-11", 84, "LOW_PRESSURE", 5, 0, "Hinglish", "Motor chalane ke baad bhi 10 minute tak sirf hawa aur ganda paani nikalta hai.", "Air-lock + vacuum suction risk"),
        ("DMA-11", 87, "CONTAMINATION", 5, 1, "Hinglish", "Aaj bhi peela paani aa raha hai Sector-9 mein, turant repair aur tanker bhejo.", "Ongoing unresolved contamination crisis"),

        # DMA-07: Illegal night tapping complaints
        ("DMA-07", 54, "ILLEGAL_TAP", 4, 0, "Hinglish", "Transport Nagar Gate ke paas raat 10 baje commercial tankers sidha main line se paani bhar rahe hain.", "Commercial illegal tanker filling overnight"),
        ("DMA-07", 68, "ILLEGAL_TAP", 4, 0, "Hinglish", "Godown Lane East mein bina meter 2 bade booster pump raat ko lagatar chal rahe hain.", "Unmetered booster-pump tapping suspected"),
        ("DMA-07", 80, "ILLEGAL_TAP", 4, 0, "English", "Evening drop in pressure while factory plot 42 draws continuous high flow.", "Evening industrial theft corroborating SCADA spike"),

        # DMA-05 & DMA-13: Citizens still complaining AFTER contractors marked repair CLOSED!
        ("DMA-05", 73, "LOW_PRESSURE", 4, 0, "Hinglish", "Repair team 10 din pehle aayi thi par pressure abhi bhi bilkul kam hai, leak band nahi hua.", "Post-repair complaint exposing failed WO-1018"),
        ("DMA-05", 79, "SILENT_LEAK", 4, 0, "Hinglish", "Primary School Lane mein repair ke baad bhi zameen geeli hai aur paani beh raha hai.", "Active leak persists after closed work order"),
        ("DMA-05", 86, "CONTAMINATION", 4, 1, "Hinglish", "Repair ke baad se halka ganda paani bhi aa raha hai school gali mein.", "Secondary ingress risk after incomplete patch"),
        ("DMA-13", 60, "SILENT_LEAK", 4, 0, "Hinglish", "Post Office Gali mein kaam band bata diya par subah road pe seepage wapas aa gaya.", "Re-opened seepage exposing phantom WO-1014"),
        ("DMA-13", 74, "LOW_PRESSURE", 4, 0, "English", "Water supply pressure remains poor despite ticket marked resolved last month.", "Post-closure citizen escalation"),

        # DMA-01: Silent leak
        ("DMA-01", 65, "LOW_PRESSURE", 3, 0, "Hinglish", "Bada Kuan Chowk side mein pressure pichle hafte se kam ho gaya hai.", "Pressure fade in Azad Nagar Old"),
        ("DMA-01", 77, "SILENT_LEAK", 4, 0, "Hinglish", "Khasra Road Pullia ke neeche aawaz aa rahi hai jaise paani beh raha ho.", "Acoustic sound of underground leak"),
        ("DMA-01", 83, "LOW_PRESSURE", 4, 0, "Hinglish", "First floor pe paani nahi chadh raha pichle 4 din se.", "Upper-floor pressure deficit"),

        # DMA-08: Partial fix follow-up
        ("DMA-08", 70, "SILENT_LEAK", 3, 0, "English", "Leak reduced after clamp repair but minor dampness continues near crossing.", "Residual hairline leak after partial clamp"),
        ("DMA-08", 82, "LOW_PRESSURE", 3, 0, "Hinglish", "Auto Stand Road pe sham ka pressure pehle se theek hai par full nahi hua.", "Incomplete pressure recovery"),
    ]

    comp_rows = []
    for dma_id, d_idx, cat, sev, contam, lang, text, summary in curated_complaints:
        d_key = day_str(d_idx)
        hh = RNG.randint(6, 20)
        mm = RNG.randint(0, 59)
        action = (
            "URGENT: Flush line, chlorinate & inspect ingress joint" if contam
            else "Dispatch acoustic/excavation crew immediately" if sev >= 5
            else "Schedule DMA field audit & valve check within 48h"
        )
        comp_rows.append((
            dma_id, d_key, f"{d_key} {hh:02d}:{mm:02d}:00", RNG.choice(channels),
            RNG.choice(LANDMARKS[dma_id]), text, lang, cat, sev, contam,
            round(RNG.uniform(0.84, 0.96), 2), summary, action,
            "local-nlp-engine", "OPEN" if d_idx >= 70 else RNG.choice(["ASSIGNED", "OPEN"]),
        ))

    # Add background routine complaints across other DMAs (avoid DMA-14 in last 14 days so METER_DRIFT stays clean!)
    for _ in range(52):
        dma_id = RNG.choice([d[0] for d in DMAS if d[0] != "DMA-14"])
        d_idx = RNG.randint(4, 86)
        if dma_id in ("DMA-03", "DMA-11") and d_idx < 64:
            d_idx = RNG.randint(66, 88)
        cat, sev, contam, lang, text, summary, action = RNG.choice(comp_templates)
        if dma_id in ("DMA-04", "DMA-06", "DMA-15", "DMA-16") and contam == 1:
            cat, sev, contam, lang, text, summary, action = comp_templates[-1]
        d_key = day_str(d_idx)
        hh = RNG.randint(7, 21)
        mm = RNG.randint(0, 59)
        comp_rows.append((
            dma_id, d_key, f"{d_key} {hh:02d}:{mm:02d}:00", RNG.choice(channels),
            RNG.choice(LANDMARKS[dma_id]), text, lang, cat, sev, contam,
            round(RNG.uniform(0.76, 0.94), 2), summary, action,
            "local-nlp-engine", "RESOLVED" if d_idx < 50 else "OPEN",
        ))

    # Add 2 old historical meter complaints in DMA-14 (>30 days ago) so latest window is 0 complaints
    for old_d in (12, 28):
        d_key = day_str(old_d)
        comp_rows.append((
            "DMA-14", d_key, f"{d_key} 11:15:00", "Portal", LANDMARKS["DMA-14"][0],
            "Society bulk flow reading seems unusually high compared to actual tank fill.",
            "English", "METER_ISSUE", 2, 0, 0.89,
            "Suspected bulk meter over-read calibration issue",
            "Schedule ultrasonic clamp-on verification", "local-nlp-engine", "RESOLVED",
        ))

    conn.executemany(
        """INSERT INTO citizen_complaints
           (dma_id, date_key, created_at, channel, landmark, raw_text, language_tag,
            ai_category, ai_severity, contamination_flag, ai_confidence, ai_summary,
            ai_recommended_action, extraction_source, resolution_status)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        comp_rows,
    )

    # 9. Populate repair_work_orders (engineered for REAL pre/post 7d MNF audit stories!)
    wos = [
        # Verified Effective Fixes
        ("WO-1001", "DMA-02", "P-02-02", day_str(38), day_str(45), "PINHOLE_LEAK", "SECTION_REPLACE", "Apex JalInfra Pvt Ltd", "Suresh Kumar", 142000, 9.5, "CLOSED", "Replaced 18m corroded DI joint; acoustic silence verified post-pressure test."),
        ("WO-1002", "DMA-09", "P-09-01", day_str(50), day_str(58), "PIPE_BURST", "SECTION_REPLACE", "Apex JalInfra Pvt Ltd", "Ramesh Verma", 168000, 11.0, "CLOSED", "Full collar & 22m pipe replacement; pressure stabilized at 2.65 bar."),
        ("WO-1003", "DMA-04", "P-04-03", day_str(18), day_str(22), "VALVE_REPLACEMENT", "VALVE_OVERHAUL", "MetroFlow Services", "Dinesh Pal", 48000, 4.0, "CLOSED", "Preventive PRV gasket overhaul completed smoothly."),
        ("WO-1004", "DMA-06", "P-06-02", day_str(24), day_str(29), "METER_RECALIBRATION", "METER_SWAP", "HydroSense Tech", "Nitin Joshi", 32000, 2.5, "CLOSED", "Replaced drifting ultrasonic transmitter on feeder line."),
        ("WO-1005", "DMA-16", "P-16-01", day_str(31), day_str(35), "VALVE_REPLACEMENT", "VALVE_OVERHAUL", "MetroFlow Services", "Ajay Rana", 52000, 3.5, "CLOSED", "Replaced leaking sluice valve gland."),
        # Partial Fix (hairline leak still left behind!)
        ("WO-1009", "DMA-08", "P-08-03", day_str(54), day_str(62), "PATCH_CLAMP", "CLAMP_PATCH", "MetroFlow Services", "Kamlesh Rao", 118000, 6.5, "CLOSED", "Installed temporary stainless clamp on main crack; secondary joint unchecked."),
        # PHANTOM / FAILED FIXES (EXPOSED BY SQL PRE/POST MNF AUDIT!)
        ("WO-1014", "DMA-13", "P-13-02", day_str(44), day_str(52), "PATCH_CLAMP", "CLAMP_PATCH", "RapidPipe Contractors", "Brijesh Singh", 112000, 5.0, "CLOSED", "Contractor marked leak sealed; no post-repair pressure chart uploaded."),
        ("WO-1018", "DMA-05", "P-05-01", day_str(60), day_str(68), "JOINT_FAILURE", "CLAMP_PATCH", "RapidPipe Contractors", "Vikas Dubey", 185000, 7.0, "CLOSED", "Closed ticket citing dry surface; citizens still reporting low pressure & seepage."),
        # Pending 7-day verification (completed 2 days ago)
        ("WO-1021", "DMA-10", "P-10-04", day_str(79), day_str(87), "PINHOLE_LEAK", "SECTION_REPLACE", "Apex JalInfra Pvt Ltd", "Suresh Kumar", 136000, 8.0, "CLOSED", "Replaced 12m PVC segment; awaiting full 7-day MNF verification window."),
        # Active / Open Work Orders for Critical DMAs
        ("WO-1022", "DMA-03", "P-03-01", day_str(72), None, "PINHOLE_LEAK", "SECTION_REPLACE", "Apex JalInfra Pvt Ltd", "Ramesh Verma", 210000, 0.0, "IN_PROGRESS", "Acoustic pinpointing underway along Old Kotwali CI main."),
        ("WO-1023", "DMA-11", "P-11-02", day_str(76), None, "PIPE_BURST", "SECTION_REPLACE", "Unassigned", "TBD", 195000, 0.0, "OPEN", "Awaiting emergency isolation & sewage-ingress repair approval."),
        ("WO-1024", "DMA-07", "P-07-03", day_str(78), None, "ILLEGAL_TAP_REMOVAL", "TAP_SEAL", "MetroFlow Services", "Dinesh Pal", 38000, 0.0, "OPEN", "Surprise night vigilance inspection scheduled for Transport Nagar."),
        ("WO-1025", "DMA-14", "P-14-01", day_str(81), None, "METER_RECALIBRATION", "METER_SWAP", "HydroSense Tech", "Nitin Joshi", 14500, 0.0, "OPEN", "Clamp-on ultrasonic verification queued before any road digging."),
        ("WO-1026", "DMA-01", "P-01-02", day_str(82), None, "PINHOLE_LEAK", "SECTION_REPLACE", "Unassigned", "TBD", 145000, 0.0, "OPEN", "Flagged by SQL MNF Z-score > 3.5; prioritized in dispatch queue."),
        ("WO-1027", "DMA-12", "P-12-01", day_str(85), None, "PINHOLE_LEAK", "CLAMP_PATCH", "Unassigned", "TBD", 128000, 0.0, "OPEN", "Emerging night-flow step change detected 6 days ago."),
    ]
    conn.executemany(
        "INSERT INTO repair_work_orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", wos
    )

    # 10. Create analytical & Power BI views
    conn.executescript(VIEWS_SQL.read_text(encoding="utf-8"))

    # Seed one example AI copilot log
    conn.execute(
        """INSERT INTO ai_copilot_logs
           (created_at, task_type, user_prompt, generated_sql, execution_ms, row_count, engine_used, status)
           VALUES (?,?,?,?,?,?,?,?)""",
        (
            f"{END_DATE.isoformat()} 09:30:00",
            "NL_TO_SQL",
            "Top 5 DMAs losing the most water right now",
            "SELECT dma_id, dma_name, anomaly_type, est_daily_leak_kl, est_daily_rev_loss_inr FROM vw_prioritized_dispatch_queue ORDER BY est_daily_leak_kl DESC LIMIT 5;",
            3.4,
            5,
            "seed-verification",
            "OK",
        ),
    )

    conn.commit()

    # 11. Export clean Star-Schema CSVs for Power BI Desktop
    POWERBI_DATA_DIR.mkdir(parents=True, exist_ok=True)
    exports = {
        "dim_date.csv": "SELECT * FROM dim_date ORDER BY date_key",
        "dim_dma.csv": "SELECT * FROM zones_dma ORDER BY dma_id",
        "dim_pipe.csv": "SELECT * FROM pipe_segments ORDER BY pipe_id",
        "fact_daily_dma.csv": "SELECT * FROM vw_mnf_daily_anomalies ORDER BY date_key, dma_id",
        "fact_monthly_water_balance.csv": "SELECT * FROM vw_dma_water_balance_monthly ORDER BY year_month, dma_id",
        "fact_dispatch_priority.csv": "SELECT * FROM vw_prioritized_dispatch_queue ORDER BY dispatch_rank",
        "fact_repairs.csv": "SELECT * FROM vw_repair_roi_verification ORDER BY work_order_id",
        "fact_complaints.csv": "SELECT * FROM citizen_complaints ORDER BY complaint_id",
        "fact_water_quality.csv": "SELECT * FROM vw_contamination_risk_events ORDER BY sample_id",
        "fact_hourly_telemetry.csv": "SELECT dma_id, date_key, hour_of_day, recorded_at, inflow_lph, estimated_consumption_lph, pressure_bar, tank_level_pct, pump_kwh, sensor_status FROM flow_pressure_telemetry ORDER BY dma_id, date_key, hour_of_day",
    }
    exported_summary = []
    for fname, sql in exports.items():
        cur = conn.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        out_path = POWERBI_DATA_DIR / fname
        with out_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(cols)
            writer.writerows(rows)
        exported_summary.append((fname, len(rows)))

    # 12. Print crisp verification summary
    print(f"[OK] Built SQLite database: {DB_PATH}")
    print(f"     Date range: {START_DATE} -> {END_DATE} ({NUM_DAYS} days)")
    print(f"     Hourly telemetry rows: {len(tel_rows):,}")
    print("\n--- Latest Anomaly Detection Snapshot (vw_prioritized_dispatch_queue) ---")
    for r in conn.execute(
        """SELECT dispatch_rank, dma_id, dma_name, anomaly_type, repair_urgency_tier,
                  priority_score, mnf_pct_above_baseline, est_daily_leak_kl
           FROM vw_prioritized_dispatch_queue ORDER BY dispatch_rank"""
    ):
        print(f"  #{r[0]:>2} {r[1]} {r[2]:<24} {r[3]:<14} {r[4]:<12} score={r[5]:>5} mnf+{r[6]:>5}% leak={r[7]:>6.1f} kL/d")

    print("\n--- Repair Audit Verdicts (vw_repair_roi_verification) ---")
    for r in conn.execute(
        """SELECT work_order_id, dma_id, contractor_name, mnf_reduction_pct, audit_verdict
           FROM vw_repair_roi_verification WHERE contractor_status='CLOSED' ORDER BY mnf_reduction_pct ASC"""
    ):
        print(f"  {r[0]} {r[1]} {r[2]:<24} drop={r[3]:>5}%  -> {r[4]}")

    print("\n--- Early-Warning Advantage (SQL Alert vs First Citizen Complaint) ---")
    for r in conn.execute(
        "SELECT dma_id, dma_name, first_sql_alert_date, first_complaint_date, early_warning_lead_days FROM vw_complaint_leak_corroboration LIMIT 6"
    ):
        print(f"  {r[0]} {r[1]:<24} SQL={r[2]}  Complaint={r[3]}  Lead={r[4]} days")

    print("\n--- Power BI CSV Exports (powerbi/data/) ---")
    for fname, cnt in exported_summary:
        print(f"  {fname:<34} {cnt:>7,} rows")

    conn.close()


if __name__ == "__main__":
    build_database()
