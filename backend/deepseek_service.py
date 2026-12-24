"""
DeepSeek AI Integration Service for JalNetra.
Supports live DeepSeek API (V3/R1 via OpenAI-compatible /chat/completions)
AND a transparent, zero-crash Local Intelligence Engine fallback when
DEEPSEEK_API_KEY is not yet configured.
"""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from backend.config import config
from backend.database import (
    SQLSafetyError,
    execute_safe_select,
    fetch_all,
    get_schema_prompt_summary,
    log_copilot_event,
)

VALID_CATEGORIES = {
    "PIPE_BURST", "SILENT_LEAK", "LOW_PRESSURE",
    "CONTAMINATION", "ILLEGAL_TAP", "METER_ISSUE", "VALVE_FAULT", "OTHER",
}

DMA_KEYWORD_HINTS = {
    "DMA-01": ["azad nagar", "hanuman mandir", "khasra", "bada kuan", "gali no 4"],
    "DMA-02": ["shanti colony", "shanti park", "community hall"],
    "DMA-03": ["old kotwali", "kotwali", "sabzi mandi", "sarafa", "thana road"],
    "DMA-04": ["model town", "club road"],
    "DMA-05": ["rajeshwar", "primary school", "transformer gali"],
    "DMA-06": ["green park", "lotus circle", "jogging"],
    "DMA-07": ["industrial", "midc", "transport nagar", "godown", "plot 42"],
    "DMA-08": ["station road", "railway crossing", "auto stand", "hotel plaza"],
    "DMA-09": ["nehru park", "fountain chowk", "library road"],
    "DMA-10": ["lakshmi market", "lakshmi temple", "cloth market", "bank square"],
    "DMA-11": ["gomti vihar", "sector-9", "sector 9", "anganwadi", "nala bridge"],
    "DMA-12": ["subhash enclave", "subhash chowk", "clinic wali"],
    "DMA-13": ["bhimtal", "talab road", "post office gali", "pump house"],
    "DMA-14": ["kaveri", "east boulevard", "metro feeder"],
    "DMA-15": ["vivek vihar", "solar pump", "tower-c"],
    "DMA-16": ["sarojini", "phase-1 crossing"],
}


async def _call_deepseek(messages: list[dict[str, str]], json_mode: bool = False, temperature: float = 0.1) -> str:
    payload: dict[str, Any] = {
        "model": config.deepseek_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": 900,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {
        "Authorization": f"Bearer {config.deepseek_api_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=28.0) as client:
        resp = await client.post(
            f"{config.deepseek_base_url}/chat/completions",
            headers=headers,
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if m:
            return json.loads(m.group(0))
        raise


def _extract_sql_text(text: str) -> str:
    m = re.search(r"```(?:sql)?\s*(.*?)\s*```", text, flags=re.IGNORECASE | re.DOTALL)
    if m:
        return m.group(1).strip()
    return text.strip()


def _detect_dma_from_text(text: str, dma_hint: str | None) -> str:
    if dma_hint and re.match(r"^DMA-\d{2}$", dma_hint.strip().upper()):
        return dma_hint.strip().upper()
    low = text.lower()
    m = re.search(r"\bdma[-\s]?(\d{1,2})\b", low)
    if m:
        idx = int(m.group(1))
        if 1 <= idx <= 16:
            return f"DMA-{idx:02d}"
    for dma_id, words in DMA_KEYWORD_HINTS.items():
        if any(w in low for w in words):
            return dma_id
    return "DMA-03"


def _local_parse_complaint(raw_text: str, dma_hint: str | None = None, landmark_hint: str | None = None) -> dict[str, Any]:
    low = raw_text.lower()
    hinglish_markers = ["paani", "pani", "aa raha", "nahi", "ganda", "badbu", "phat", "subah", "raat", "tanki", "gali", "pichle", "bahut", "peela", "mitti", "sadak", "beh raha", "nal", "chori", "lagta", "hai", "mein", "se"]
    is_hinglish = sum(1 for w in hinglish_markers if w in low) >= 2
    language_tag = "Hinglish" if is_hinglish else "English"

    contam_words = ["badbu", "ganda", "peela", "kala", "mitti", "dirty", "brown", "smell", "odor", "foul", "sewage", "turbid", "pet dard", "bimar", "unsafe", "contamination", "muddy"]
    burst_words = ["phat", "burst", "rupture", "gush", "flood", "sadak pe poora", "road flooded", "ubhal", "fountain", "traffic band", "main pipeline"]
    tap_words = ["illegal", "chori", "theft", "tanker", "booster", "godown", "bina meter", "kheench", "tapping"]
    leak_words = ["geela", "seep", "damp", "wet patch", "leak", "bubbl", "aawaz", "pinhole", "trickl", "footpath"]
    press_words = ["slow", "pressure", "tanki", "low", "zero", "motor", "nahi chadh", "kam aa raha", "dry"]
    valve_words = ["valve", "tight", "jam", "gate valve", "sluice"]
    meter_words = ["meter", "stuck", "bill", "reading", "dial", "calibrated"]

    contam_hits = sum(1 for w in contam_words if w in low)
    burst_hits = sum(1 for w in burst_words if w in low)
    tap_hits = sum(1 for w in tap_words if w in low)
    leak_hits = sum(1 for w in leak_words if w in low)
    press_hits = sum(1 for w in press_words if w in low)
    valve_hits = sum(1 for w in valve_words if w in low)
    meter_hits = sum(1 for w in meter_words if w in low)

    contam_flag = 1 if contam_hits > 0 else 0
    if contam_hits > 0:
        cat, sev, summary, action = (
            "CONTAMINATION",
            5 if any(k in low for k in ["pet dard", "bimar", "bach", "kala", "badbu", "sewage", "urgent"]) else 4,
            "Possible sewage/dirt ingress flagged via turbid or foul-smelling water cues",
            "URGENT: Dispatch water-quality team, test coliform, flush line & check low-pressure joints",
        )
    elif burst_hits > 0:
        cat, sev, summary, action = (
            "PIPE_BURST",
            5,
            "Active main/junction pipe rupture causing visible water flooding",
            "Isolate sluice valve immediately & dispatch emergency pipe-replacement crew",
        )
    elif tap_hits > 0:
        cat, sev, summary, action = (
            "ILLEGAL_TAP",
            4,
            "Suspected unmetered/illegal tapping or booster pump draw from main line",
            "Schedule surprise night vigilance check & seal unauthorized tap",
        )
    elif valve_hits > 0:
        cat, sev, summary, action = (
            "VALVE_FAULT",
            3,
            "Jammed or seeping sluice/gate valve reported",
            "Assign valve overhaul crew & verify gland packing",
        )
    elif meter_hits > 0:
        cat, sev, summary, action = (
            "METER_ISSUE",
            2,
            "Stuck, faulty, or disputed water meter reading",
            "Queue consumer/bulk meter calibration & swap test",
        )
    elif leak_hits > 0:
        cat, sev, summary, action = (
            "SILENT_LEAK",
            4 if any(k in low for k in ["3 din", "4 din", "hafte", "continuous", "week"]) else 3,
            "Persistent underground seepage or joint leak detected from surface clues",
            "Deploy acoustic leak-detector team within 24–48h & inspect nearest pipe joint",
        )
    elif press_hits > 0:
        cat, sev, summary, action = (
            "LOW_PRESSURE",
            4 if any(k in low for k in ["zero", "nahi chadh", "motor", "tanki", "5 din", "hafte"]) else 3,
            "Domestic supply pressure drop — possible upstream hidden leak or PRV issue",
            "Correlate against DMA night-flow (MNF) spike & inspect PRV valve setting",
        )
    else:
        cat, sev, summary, action = (
            "OTHER",
            2,
            "General water utility service inquiry logged for ward review",
            "Route ticket to ward engineer for routine callback",
        )

    dma_id = _detect_dma_from_text(raw_text, dma_hint)
    conf = min(0.95, 0.72 + 0.06 * max(contam_hits, burst_hits, tap_hits, leak_hits, press_hits, valve_hits, meter_hits))

    return {
        "dma_id": dma_id,
        "landmark": (landmark_hint or "").strip() or "Citizen Reported Spot",
        "language_tag": language_tag,
        "ai_category": cat,
        "ai_severity": sev,
        "contamination_flag": contam_flag,
        "ai_confidence": round(conf, 2),
        "ai_summary": summary,
        "ai_recommended_action": action,
        "extraction_source": "local-nlp-engine",
    }


async def parse_complaint(raw_text: str, dma_hint: str | None = None, landmark_hint: str | None = None) -> dict[str, Any]:
    """Parse unstructured Hinglish/English complaint using DeepSeek API (or transparent local fallback)."""
    if config.is_deepseek_live:
        dmas = fetch_all("SELECT dma_id, dma_name, city_zone FROM zones_dma ORDER BY dma_id")
        dma_list_str = ", ".join(f"{d['dma_id']}={d['dma_name']}" for d in dmas)
        sys_prompt = (
            "You are JalNetra's Municipal Water Complaint Triage AI. "
            "Extract structured JSON from messy Hinglish/English/Hindi-Roman citizen water complaints. "
            f"Valid DMAs: {dma_list_str}. "
            "Return STRICT JSON with keys: dma_id (DMA-01..DMA-16), landmark, language_tag (Hinglish|English|Hindi-Roman), "
            "ai_category (PIPE_BURST|SILENT_LEAK|LOW_PRESSURE|CONTAMINATION|ILLEGAL_TAP|METER_ISSUE|VALVE_FAULT|OTHER), "
            "ai_severity (integer 1-5), contamination_flag (0 or 1), ai_confidence (0.0-1.0), "
            "ai_summary (concise <= 15 words), ai_recommended_action (concise <= 16 words)."
        )
        user_msg = f"Complaint text: {raw_text}\nDMA hint: {dma_hint or 'auto'}\nLandmark hint: {landmark_hint or 'auto'}"
        try:
            raw_reply = await _call_deepseek(
                [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_msg}],
                json_mode=True,
                temperature=0.05,
            )
            parsed = _extract_json_object(raw_reply)
            cat = str(parsed.get("ai_category", "OTHER")).upper()
            if cat not in VALID_CATEGORIES:
                cat = "OTHER"
            lang = str(parsed.get("language_tag", "Hinglish"))
            if lang not in {"Hinglish", "English", "Hindi-Roman"}:
                lang = "Hinglish"
            dma_id = str(parsed.get("dma_id", "")).upper()
            if not re.match(r"^DMA-(0[1-9]|1[0-6])$", dma_id):
                dma_id = _detect_dma_from_text(raw_text, dma_hint)
            result = {
                "dma_id": dma_id,
                "landmark": str(parsed.get("landmark") or landmark_hint or "Citizen Reported Spot")[:100],
                "language_tag": lang,
                "ai_category": cat,
                "ai_severity": max(1, min(5, int(parsed.get("ai_severity", 3)))),
                "contamination_flag": 1 if int(parsed.get("contamination_flag", 0)) else 0,
                "ai_confidence": round(max(0.1, min(0.99, float(parsed.get("ai_confidence", 0.88)))), 2),
                "ai_summary": str(parsed.get("ai_summary") or "Citizen water complaint triaged by DeepSeek")[:180],
                "ai_recommended_action": str(parsed.get("ai_recommended_action") or "Assign ward engineer for field check")[:180],
                "extraction_source": "deepseek-api",
            }
            log_copilot_event("COMPLAINT_PARSE", raw_text, None, None, 1, "deepseek-api", "OK")
            return result
        except Exception as exc:
            fallback = _local_parse_complaint(raw_text, dma_hint, landmark_hint)
            fallback["fallback_note"] = f"DeepSeek API unavailable ({type(exc).__name__}); used local NLP fallback."
            log_copilot_event("COMPLAINT_PARSE", raw_text, None, None, 1, "local-nlp-engine-fallback", "ERROR")
            return fallback

    result = _local_parse_complaint(raw_text, dma_hint, landmark_hint)
    log_copilot_event("COMPLAINT_PARSE", raw_text, None, None, 1, "local-nlp-engine", "OK")
    return result


def _local_nl_to_sql(question: str) -> tuple[str, str, str]:
    """Return (sql, chart_hint, insight_prefix) for common English & Hinglish water analytics questions."""
    q = question.lower()

    if any(w in q for w in ["phantom", "failed", "fake", "contractor", "audit", "galat", "bekar", "theek nahi"]):
        return (
            """SELECT work_order_id, dma_name, contractor_name, repair_cost_inr,
                      pre_7d_mnf_lph, post_7d_mnf_lph, mnf_reduction_pct,
                      verified_saved_kl_per_day, audit_verdict
               FROM vw_repair_roi_verification
               WHERE contractor_status = 'CLOSED'
               ORDER BY mnf_reduction_pct ASC""",
            "bar",
            "Pre/Post 7-day night-flow audit across closed repairs",
        )
    if any(w in q for w in ["illegal", "chori", "theft", "tap", "tanker", "booster", "evening"]):
        return (
            """SELECT dma_id, dma_name, city_zone, evening_to_morning_ratio,
                      mnf_pct_above_baseline, est_daily_leak_kl, anomaly_type
               FROM vw_mnf_daily_anomalies
               WHERE date_key = (SELECT MAX(date_key) FROM dim_date)
               ORDER BY evening_to_morning_ratio DESC
               LIMIT 8""",
            "bar",
            "DMAs ranked by evening-to-morning surge ratio (illegal night tapping signature)",
        )
    if any(w in q for w in ["contaminat", "ganda", "chlorine", "coliform", "sewage", "health", "badbu", "unsafe", "quality", "bimari"]):
        return (
            """SELECT date_key, dma_id, dma_name, sampling_point,
                      residual_chlorine_mg_l, turbidity_ntu, min_pressure_bar,
                      coliform_detected, ingress_risk_level
               FROM vw_contamination_risk_events
               WHERE ingress_risk_level <> 'NORMAL'
               ORDER BY coliform_detected DESC, date_key DESC
               LIMIT 15""",
            "table",
            "Low-pressure sewage-ingress & water quality advisory events",
        )
    if any(w in q for w in ["early", "warning", "pehle", "lead", "ahead", "citizen", "before"]):
        return (
            """SELECT dma_id, dma_name, first_sql_alert_date, first_complaint_date,
                      early_warning_lead_days, peak_mnf_excess_pct, total_complaints
               FROM vw_complaint_leak_corroboration
               ORDER BY early_warning_lead_days DESC""",
            "bar",
            "How many days earlier JalNetra SQL alerts fired vs first citizen complaints",
        )
    if any(w in q for w in ["drift", "meter", "sensor", "excavat", "khudai", "stuck"]):
        return (
            """SELECT dma_id, dma_name, city_zone, primary_pipe_material,
                      SUM(stuck_meters_count) AS total_stuck_meters,
                      SUM(tampered_meters_count) AS total_tampered_meters,
                      ROUND(SUM(apparent_loss_ml), 2) AS apparent_loss_ml,
                      ROUND(SUM(apparent_loss_rev_inr) / 100000.0, 2) AS apparent_loss_lakhs
               FROM vw_dma_water_balance_monthly
               GROUP BY dma_id, dma_name, city_zone, primary_pipe_material
               ORDER BY apparent_loss_ml DESC
               LIMIT 10""",
            "bar",
            "Commercial apparent loss & faulty/stuck meter hotspots",
        )
    if any(w in q for w in ["pipe", "material", "burst", "age", "old", "purana", "cast iron", "hdpe"]):
        return (
            """SELECT material, COUNT(*) AS segments,
                      ROUND(AVG(2026 - install_year), 1) AS avg_age_yrs,
                      SUM(historical_bursts_3yr) AS total_bursts_3yr,
                      ROUND(AVG(condition_score), 1) AS avg_condition_score,
                      ROUND(SUM(replacement_cost_inr) / 10000000.0, 2) AS replacement_cr
               FROM pipe_segments
               GROUP BY material
               ORDER BY total_bursts_3yr DESC""",
            "bar",
            "Pipe material & age risk profile vs 3-year burst history",
        )
    if any(w in q for w in ["co2", "carbon", "energy", "power", "bijli", "kwh", "pump"]):
        return (
            """SELECT city_zone,
                      ROUND(SUM(est_daily_leak_kl), 1) AS daily_leak_kl,
                      ROUND(SUM(est_daily_leak_kl) * 0.42, 0) AS wasted_kwh_day,
                      ROUND(SUM(est_wasted_co2_kg) * 365.0 / 1000.0, 1) AS annual_co2_tonnes,
                      ROUND(SUM(est_daily_prod_loss_inr) * 365.0 / 100000.0, 2) AS annual_prod_cost_lakhs
               FROM vw_prioritized_dispatch_queue
               GROUP BY city_zone
               ORDER BY annual_co2_tonnes DESC""",
            "bar",
            "Wasted pumping electricity & carbon footprint caused by underground leaks",
        )
    if any(w in q for w in ["paisa", "rev", "rupee", "money", "loss", "lost"]) and any(w in q for w in ["zone", "dma", "kahan", "kaun"]):
        return (
            """SELECT dma_id, dma_name, city_zone, anomaly_type, repair_urgency_tier,
                      mnf_pct_above_baseline, est_daily_leak_kl,
                      ROUND(est_daily_rev_loss_inr, 0) AS daily_rev_loss_inr,
                      ROUND(est_daily_rev_loss_inr * 30 / 100000.0, 2) AS monthly_rev_loss_lakhs
               FROM vw_prioritized_dispatch_queue
               ORDER BY est_daily_rev_loss_inr DESC
               LIMIT 7""",
            "bar",
            "Top zones/DMAs currently losing the most money & water per day",
        )
    if any(w in q for w in ["zone", "north", "south", "east", "west", "nrw", "balance", "area"]):
        return (
            """SELECT city_zone,
                      ROUND(SUM(system_input_ml), 2) AS input_ml,
                      ROUND(SUM(billed_authorized_ml), 2) AS billed_ml,
                      ROUND(SUM(real_physical_loss_ml), 2) AS real_loss_ml,
                      ROUND(SUM(apparent_loss_ml), 2) AS apparent_loss_ml,
                      ROUND(SUM(nrw_volume_ml) * 100.0 / SUM(system_input_ml), 2) AS nrw_pct
               FROM vw_dma_water_balance_monthly
               WHERE year_month = (SELECT MAX(year_month) FROM vw_dma_water_balance_monthly)
               GROUP BY city_zone
               ORDER BY nrw_pct DESC""",
            "bar",
            "Latest-month IWA Water Balance & NRW% by city zone",
        )
    if any(w in q for w in ["hinglish", "complaint", "shikayat", "whatsapp", "helpline"]):
        return (
            """SELECT dma_id, ai_category, COUNT(*) AS complaints,
                      ROUND(AVG(ai_severity), 2) AS avg_severity,
                      SUM(contamination_flag) AS contam_alerts
               FROM citizen_complaints
               GROUP BY dma_id, ai_category
               ORDER BY contam_alerts DESC, complaints DESC
               LIMIT 12""",
            "bar",
            "AI-categorized citizen complaint hotspots across DMAs",
        )
    if any(w in q for w in ["fix first", "priority", "queue", "budget", "roi", "kaha", "pehle kya"]):
        return (
            """SELECT dispatch_rank, dma_id, dma_name, anomaly_type, repair_urgency_tier,
                      priority_score, est_daily_leak_kl, est_intervention_cost_inr,
                      liters_saved_per_day_per_inr, est_payback_days
               FROM vw_prioritized_dispatch_queue
               ORDER BY dispatch_rank
               LIMIT 8""",
            "bar",
            "Optimal Fix-First Dispatch Queue ranked by Priority Score & ROI",
        )

    # Default flagship executive query: Top leaking zones losing money
    return (
        """SELECT dma_id, dma_name, city_zone, anomaly_type, repair_urgency_tier,
                  mnf_pct_above_baseline, est_daily_leak_kl,
                  ROUND(est_daily_rev_loss_inr, 0) AS daily_rev_loss_inr,
                  ROUND(est_daily_rev_loss_inr * 30 / 100000.0, 2) AS monthly_rev_loss_lakhs
           FROM vw_prioritized_dispatch_queue
           ORDER BY est_daily_leak_kl DESC
           LIMIT 7""",
        "bar",
        "Top DMAs currently losing the most water & revenue per day",
    )


def _summarize_rows_locally(prefix: str, rows: list[dict[str, Any]], columns: list[str]) -> str:
    if not rows:
        return f"{prefix}: No matching records found."
    top = rows[0]
    highlights = ", ".join(f"{k}: {top[k]}" for k in columns[:4] if top.get(k) is not None)
    return f"{prefix}. Returned {len(rows)} row(s). Top record — {highlights}."


async def nl_to_sql_copilot(question: str) -> dict[str, Any]:
    """Translate English/Hinglish question -> verified read-only SQL -> execute -> insight."""
    engine = "local-nlp-engine"
    sql = ""
    chart_hint = "bar"
    fallback_note = None

    if config.is_deepseek_live:
        schema_txt = get_schema_prompt_summary()
        sys_prompt = (
            "You are JalNetra's Senior SQL Analytics Copilot. "
            "Translate the user's English or Hinglish question into ONE safe, read-only SQLite SELECT/WITH query. "
            "Use the pre-built views whenever appropriate. Never emit DML/DDL/PRAGMA/comments with multiple statements. "
            "Return ONLY the SQL inside a ```sql ... ``` block.\n\n" + schema_txt
        )
        try:
            raw = await _call_deepseek(
                [{"role": "system", "content": sys_prompt}, {"role": "user", "content": question}],
                json_mode=False,
                temperature=0.0,
            )
            sql = _extract_sql_text(raw)
            engine = "deepseek-api"
        except Exception as exc:
            sql, chart_hint, prefix = _local_nl_to_sql(question)
            fallback_note = f"DeepSeek API unavailable ({type(exc).__name__}); used local NL-to-SQL engine."
            engine = "local-nlp-engine"
    else:
        sql, chart_hint, prefix = _local_nl_to_sql(question)

    try:
        res = execute_safe_select(sql, max_rows=200)
    except (SQLSafetyError, Exception) as exc:
        if engine == "deepseek-api":
            # Retry once cleanly with local fallback if LLM wrote invalid SQL
            sql, chart_hint, prefix = _local_nl_to_sql(question)
            res = execute_safe_select(sql, max_rows=200)
            fallback_note = f"Generated SQL rejected ({exc}); recovered with verified analytical query."
            engine = "local-nlp-engine"
        else:
            log_copilot_event("NL_TO_SQL", question, sql, None, None, engine, "ERROR")
            raise

    # Build concise data-grounded insight
    if engine == "deepseek-api" and res["rows"]:
        try:
            preview = json.dumps(res["rows"][:8], ensure_ascii=False)
            insight = await _call_deepseek(
                [
                    {"role": "system", "content": "Give a crisp 2-sentence executive insight strictly from the SQL query results below. Mention exact numbers/DMAs. Reply in the same language (English or Hinglish) as the user question."},
                    {"role": "user", "content": f"Question: {question}\nSQL: {res['sql']}\nRows (top 8): {preview}"},
                ],
                temperature=0.2,
            )
        except Exception:
            insight = _summarize_rows_locally("DeepSeek SQL executed successfully", res["rows"], res["columns"])
    else:
        insight = _summarize_rows_locally(prefix if 'prefix' in locals() else "Query executed", res["rows"], res["columns"])

    log_copilot_event("NL_TO_SQL", question, res["sql"], res["execution_ms"], res["row_count"], engine, "OK")

    return {
        "question": question,
        "engine_used": engine,
        "fallback_note": fallback_note,
        "sql": res["sql"],
        "columns": res["columns"],
        "rows": res["rows"],
        "row_count": res["row_count"],
        "execution_ms": res["execution_ms"],
        "chart_hint": chart_hint,
        "insight": insight,
    }


async def generate_root_cause_brief(dma_ctx: dict[str, Any]) -> dict[str, Any]:
    """Synthesize telemetry + water quality + pipe health + complaints into an engineering dispatch brief."""
    dma = dma_ctx["dma"]
    comps = dma_ctx.get("recent_complaints", [])
    repairs = dma_ctx.get("repairs", [])
    wq = dma_ctx.get("recent_wq", [])

    if config.is_deepseek_live:
        sys_prompt = (
            "You are a Chief Municipal Water Hydraulic Engineer. "
            "Produce a concise, structured JSON engineering root-cause brief for the selected DMA. "
            "Keys: headline, root_cause_hypothesis, confidence_label (High|Medium|Low), "
            "recommended_action, field_checklist (array of 4 crisp steps), "
            "health_advisory (string), avoid_mistake (1 sentence on what NOT to waste money on)."
        )
        payload = json.dumps({
            "dma_id": dma["dma_id"],
            "dma_name": dma["dma_name"],
            "anomaly_type": dma["anomaly_type"],
            "priority_score": dma["priority_score"],
            "pipe_material": dma["primary_pipe_material"],
            "pipe_age_yrs": dma["avg_pipe_age_yrs"],
            "mnf_pct_above_baseline": dma["mnf_pct_above_baseline"],
            "night_pressure_bar": dma["night_pressure_bar"],
            "min_pressure_bar": dma["min_pressure_bar"],
            "evening_to_morning_ratio": dma["evening_to_morning_ratio"],
            "est_daily_leak_kl": dma["est_daily_leak_kl"],
            "est_intervention_cost_inr": dma["est_intervention_cost_inr"],
            "est_payback_days": dma["est_payback_days"],
            "recent_chlorine": dma["recent_chlorine"],
            "recent_coliform": dma["recent_coliform"],
            "recent_complaints": [c["raw_text"] for c in comps[:5]],
            "closed_repairs": [{"id": r["work_order_id"], "verdict": r["audit_verdict"], "drop_pct": r["mnf_reduction_pct"]} for r in repairs[:4]],
        }, ensure_ascii=False)
        try:
            raw = await _call_deepseek(
                [{"role": "system", "content": sys_prompt}, {"role": "user", "content": payload}],
                json_mode=True,
                temperature=0.2,
            )
            brief = _extract_json_object(raw)
            brief["engine_used"] = "deepseek-api"
            log_copilot_event("ROOT_CAUSE_BRIEF", f"Brief for {dma['dma_id']}", None, None, 1, "deepseek-api", "OK")
            return brief
        except Exception:
            pass

    # Deterministic, data-backed hydraulic engineering brief
    atype = dma["anomaly_type"]
    failed = [r for r in repairs if r["audit_verdict"] == "PHANTOM_OR_FAILED_FIX"]
    if atype == "METER_DRIFT":
        brief = {
            "headline": f"Sensor Drift Alert — Do NOT Excavate {dma['dma_name']}!",
            "root_cause_hypothesis": (
                f"Inflow reads +{dma['mnf_pct_above_baseline']}% above baseline, yet night pressure remains healthy "
                f"({dma['night_pressure_bar']} bar) with {dma['open_complaints_14d']} citizen complaints. "
                "Signature strongly indicates bulk ultrasonic/electromagnetic meter calibration drift, not a physical leak."
            ),
            "confidence_label": "High",
            "recommended_action": f"Deploy clamp-on ultrasonic reference meter (est. ₹{int(dma['est_intervention_cost_inr']):,}) instead of road excavation.",
            "field_checklist": [
                "Run 2-hour clamp-on ultrasonic comparison beside bulk feeder meter",
                "Inspect sensor wiring, zero-offset drift, and battery/UPS voltage",
                "Recalibrate or swap transmitter module if delta > ±5%",
                "Re-run vw_mnf_daily_anomalies after 48 hours to confirm baseline restoration",
            ],
            "health_advisory": "Safe — positive pressure maintained and residual chlorine adequate.",
            "avoid_mistake": "Avoid spending ₹1.1L+ digging the road when pressure & citizen data show zero underground rupture.",
        }
    elif atype == "ILLEGAL_TAP":
        brief = {
            "headline": f"Unauthorized Night/Evening Extraction Suspected in {dma['dma_name']}",
            "root_cause_hypothesis": (
                f"Evening-to-morning flow ratio spiked to {dma['evening_to_morning_ratio']}× (normal < 1.05×), "
                f"paired with mild overnight MNF (+{dma['mnf_pct_above_baseline']}%). Pattern matches illegal commercial tanker filling "
                "or unmetered booster-pump tapping between 20:00 and 01:00."
            ),
            "confidence_label": "High",
            "recommended_action": f"Conduct surprise night vigilance audit & seal illegal taps (est. ₹{int(dma['est_intervention_cost_inr']):,}, payback ~{int(dma['est_payback_days'])} days).",
            "field_checklist": [
                "Deploy vigilance squad between 21:00–00:30 near Transport/Industrial feeder lines",
                "Check commercial plots for direct booster pumps bypassing meters",
                "Install tamper-proof collar seals & smart AMR sub-meters on top 10 accounts",
                "Track 7-day evening_to_morning_ratio post-action to verify theft elimination",
            ],
            "health_advisory": "Monitor pressure dips caused by illegal pump suction near downstream lanes.",
            "avoid_mistake": "Replacing pipes will not stop revenue loss when water is being siphoned through unmetered taps.",
        }
    elif atype == "BURST_RISK":
        brief = {
            "headline": f"CRITICAL: Imminent Pipe Burst & Sewage-Ingress Risk in {dma['dma_name']}",
            "root_cause_hypothesis": (
                f"Night flow surged +{dma['mnf_pct_above_baseline']}% ({dma['est_daily_leak_kl']:.0f} kL/day lost) while minimum pressure "
                f"collapsed to {dma['min_pressure_bar']} bar in {dma['avg_pipe_age_yrs']}-year-old {dma['primary_pipe_material']} mains. "
                f"Low residual chlorine ({dma['recent_chlorine']} mg/L) and coliform={dma['recent_coliform']} indicate active cross-contamination risk."
            ),
            "confidence_label": "High",
            "recommended_action": f"Emergency isolation, boil-water advisory & pipe-section replacement (₹{int(dma['est_intervention_cost_inr']):,}, payback ~{int(dma['est_payback_days'])} days).",
            "field_checklist": [
                "Issue immediate boil-water advisory & boost chlorination dosing at overhead tank",
                "Isolate affected feeder branch and deploy mobile water tankers for citizens",
                "Excavate & replace corroded pipe section (avoid temporary clamp patch on CI > 35 yrs)",
                "Collect coliform re-test 24h after pressurization + verify MNF drops > 50%",
            ],
            "health_advisory": "CRITICAL HEALTH ADVISORY: Active sewage-ingress danger while pressure < 0.85 bar.",
            "avoid_mistake": "Do not postpone repair or use a cheap rubber clamp — sub-surface washout risks road collapse & outbreak.",
        }
    elif failed:
        brief = {
            "headline": f"Silent Leak Persists After Failed Work Order {failed[0]['work_order_id']} ({dma['dma_name']})",
            "root_cause_hypothesis": (
                f"Contractor marked {failed[0]['work_order_id']} CLOSED, yet 7-day post-repair MNF dropped only {failed[0]['mnf_reduction_pct']}%. "
                f"Zone is still leaking {dma['est_daily_leak_kl']:.0f} kL/day (+{dma['mnf_pct_above_baseline']}% above baseline) — either a dry joint was patched or a secondary crack remains."
            ),
            "confidence_label": "High",
            "recommended_action": f"Hold contractor payment pending acoustic re-audit & verified post-repair MNF drop ≥ 25%.",
            "field_checklist": [
                f"Freeze final invoice sign-off for {failed[0]['work_order_id']} ({failed[0]['contractor_name']})",
                "Re-survey street corridor with acoustic correlator during 02:00–04:00 quiet window",
                "Mandate geotagged repair photos + 7-day SCADA MNF delta proof before closure",
                "Prioritize full joint replacement instead of repeat surface patching",
            ],
            "health_advisory": "Watch chlorine residual closely until pressure stabilizes above 1.5 bar.",
            "avoid_mistake": "Never pay repeat patch invoices without checking JalNetra's 7-day pre/post MNF verification view.",
        }
    elif atype in ("SILENT_LEAK", "EMERGING_LEAK"):
        brief = {
            "headline": f"Active Underground {atype.replace('_', ' ').title()} — {dma['dma_name']} (+{dma['mnf_pct_above_baseline']}% MNF)",
            "root_cause_hypothesis": (
                f"{dma['avg_pipe_age_yrs']}-yr {dma['primary_pipe_material']} network shows persistent 2 AM–4 AM excess flow "
                f"({dma['est_daily_leak_kl']:.0f} kL/day, Z={dma['baseline_z_score']}). Water is escaping unseen underground "
                f"costing ₹{int(dma['est_daily_rev_loss_inr']):,}/day in lost revenue."
            ),
            "confidence_label": "High" if abs(float(dma["baseline_z_score"])) >= 3.0 else "Medium",
            "recommended_action": f"Dispatch acoustic pinpointing & section repair (₹{int(dma['est_intervention_cost_inr']):,}, payback ~{int(dma['est_payback_days'])} days).",
            "field_checklist": [
                "Run acoustic listening rod survey along lowest-condition pipe segments at night",
                "Step-test sub-valves inside DMA to isolate leaking street block in 1 night",
                "Perform permanent collar/section replacement & hydro-pressure test",
                "Audit post-repair 7-day MNF in Repair Audit tab to confirm savings",
            ],
            "health_advisory": f"Chlorine currently {dma['recent_chlorine']} mg/L — re-sample if pressure dips below 1.0 bar.",
            "avoid_mistake": "Waiting for visible road flooding loses ~20× more treated water than intervening during silent-leak phase.",
        }
    else:
        brief = {
            "headline": f"Healthy Benchmark Zone — {dma['dma_name']}",
            "root_cause_hypothesis": f"Minimum Night Flow is within healthy tolerance ({dma['mnf_pct_above_baseline']}% vs baseline) with stable pressure ({dma['night_pressure_bar']} bar).",
            "confidence_label": "High",
            "recommended_action": "Continue routine SCADA monitoring & annual preventive valve inspection.",
            "field_checklist": [
                "Keep pressure reducing valve (PRV) tuned to avoid surge fatigue",
                "Verify bulk meter calibration every 6 months",
                "Share best practices with high-NRW CI/AC zones",
                "Log quarterly chlorine residuals",
            ],
            "health_advisory": "Safe — all quality & pressure parameters within CPHEEO norms.",
            "avoid_mistake": "No emergency spend needed here; redirect capex toward P1/P2 high-ROI zones.",
        }

    brief["engine_used"] = "local-nlp-engine"
    log_copilot_event("ROOT_CAUSE_BRIEF", f"Brief for {dma['dma_id']}", None, None, 1, "local-nlp-engine", "OK")
    return brief
