"""Optimization & What-If simulation engine for JalNetra repair budget planning."""

from __future__ import annotations

from typing import Any

from backend.database import fetch_all


def run_budget_simulator(budget_lakhs: float, strategy: str = "roi") -> dict[str, Any]:
    """
    Compare JalNetra's ROI-first (liters saved/₹ + health weighting) repair allocation
    against a naive 'loudest complaints first' baseline strategy!
    """
    budget_inr = max(50_000.0, float(budget_lakhs) * 100_000.0)
    candidates = fetch_all(
        """SELECT * FROM vw_prioritized_dispatch_queue
           WHERE anomaly_type <> 'NORMAL'
           ORDER BY dispatch_rank"""
    )

    def _allocate(rows: list[dict[str, Any]], key_fn) -> dict[str, Any]:
        remaining = budget_inr
        selected = []
        skipped = []
        for item in sorted(rows, key=key_fn, reverse=True):
            cost = float(item["est_intervention_cost_inr"])
            if cost <= remaining:
                remaining -= cost
                selected.append(item)
            else:
                skipped.append(item)

        total_cost = sum(float(x["est_intervention_cost_inr"]) for x in selected)
        kl_day = sum(float(x["recoverable_kl_per_day"]) for x in selected)
        annual_prod_inr = kl_day * 18.0 * 365.0
        annual_rev_inr = kl_day * 28.5 * 365.0
        kwh_day = kl_day * 0.42
        co2_tonnes_yr = (kwh_day * 0.71 * 365.0) / 1000.0
        payback_days = round(total_cost / max(kl_day * 18.0, 1.0), 1) if kl_day > 0 else None
        contam_covered = sum(1 for x in selected if int(x["recent_coliform"]) == 1 or int(x["contam_comp_14d"]) > 0)

        return {
            "selected_count": len(selected),
            "selected_dmas": [
                {
                    "dma_id": x["dma_id"],
                    "dma_name": x["dma_name"],
                    "anomaly_type": x["anomaly_type"],
                    "repair_urgency_tier": x["repair_urgency_tier"],
                    "cost_inr": round(float(x["est_intervention_cost_inr"])),
                    "recoverable_kl_day": round(float(x["recoverable_kl_per_day"]), 1),
                    "annual_saving_lakhs": round(float(x["recoverable_kl_per_day"]) * 18.0 * 365.0 / 100_000.0, 2),
                    "liters_per_inr": round(float(x["liters_saved_per_day_per_inr"]), 3),
                    "payback_days": int(x["est_payback_days"]),
                    "open_complaints": int(x["open_complaints_14d"]),
                    "health_risk": bool(int(x["recent_coliform"]) == 1 or float(x["recent_chlorine"]) < 0.25),
                    "action_label": (
                        "Ultrasonic Meter Calibration" if x["anomaly_type"] == "METER_DRIFT"
                        else "Night Vigilance & Tap Seal" if x["anomaly_type"] == "ILLEGAL_TAP"
                        else "Emergency Pipe Section Replace" if x["anomaly_type"] == "BURST_RISK"
                        else "Acoustic Pinpoint & Clamp/Replace"
                    ),
                }
                for x in selected
            ],
            "skipped_dmas": [
                {
                    "dma_id": x["dma_id"],
                    "dma_name": x["dma_name"],
                    "cost_inr": round(float(x["est_intervention_cost_inr"])),
                    "recoverable_kl_day": round(float(x["recoverable_kl_per_day"]), 1),
                }
                for x in skipped
            ],
            "budget_used_lakhs": round(total_cost / 100_000.0, 2),
            "budget_left_lakhs": round(remaining / 100_000.0, 2),
            "recoverable_kl_day": round(kl_day, 1),
            "recoverable_ml_year": round(kl_day * 365.0 / 1000.0, 1),
            "annual_prod_saving_lakhs": round(annual_prod_inr / 100_000.0, 2),
            "annual_rev_gain_lakhs": round(annual_rev_inr / 100_000.0, 2),
            "annual_co2_avoided_tonnes": round(co2_tonnes_yr, 1),
            "daily_kwh_saved": round(kwh_day, 1),
            "payback_days": payback_days,
            "contamination_zones_covered": contam_covered,
        }

    # Strategy 1: JalNetra ROI + Health Risk
    roi_result = _allocate(
        candidates,
        lambda x: float(x["liters_saved_per_day_per_inr"]) * 1.4
        + (0.45 if int(x["recent_coliform"]) == 1 else 0.0),
    )
    # Strategy 2: JalNetra Priority Score
    priority_result = _allocate(candidates, lambda x: float(x["priority_score"]))
    # Baseline: Naive 'Loudest Complaint First'
    naive_result = _allocate(
        candidates,
        lambda x: (int(x["open_complaints_14d"]), float(x["est_daily_leak_kl"])),
    )

    chosen = priority_result if strategy == "priority" else roi_result
    delta_kl = round(chosen["recoverable_kl_day"] - naive_result["recoverable_kl_day"], 1)
    delta_lakhs = round(chosen["annual_prod_saving_lakhs"] - naive_result["annual_prod_saving_lakhs"], 2)

    return {
        "budget_lakhs": round(budget_lakhs, 2),
        "strategy": strategy,
        "recommended": chosen,
        "naive_complaints_first": naive_result,
        "jalnetra_advantage": {
            "extra_kl_per_day": delta_kl,
            "extra_annual_saving_lakhs": delta_lakhs,
            "extra_ml_per_year": round(delta_kl * 365.0 / 1000.0, 1),
            "headline": (
                f"JalNetra saves +{delta_kl:.1f} kL/day (₹{delta_lakhs:.2f}L/yr extra) vs loudest-complaint-first dispatch"
                if delta_kl > 0
                else f"At ₹{budget_lakhs:.1f}L budget, both strategies cover top high-volume zones — drag slider to ₹2–₹6L to see ROI divergence."
            ),
        },
        "total_actionable_cost_lakhs": round(sum(float(x["est_intervention_cost_inr"]) for x in candidates) / 100_000.0, 2),
    }
