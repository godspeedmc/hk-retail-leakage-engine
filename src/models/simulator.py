"""Store-Profile What-If Holiday & Weather Simulator for HK Retail Operations Managers."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

from src.config import MODEL_DIR

# Empirical border flow shocks (% change vs. regular weekend baseline) per calendar profile
PERIOD_BORDER_SHOCKS: dict[str, dict[str, float]] = {
    "Regular Weekend (Fri-Sun)": {
        "nb_leakage_pct": 0.0,
        "inbound_vis_pct": 0.0,
        "longhaul_pct": 0.0,
        "calendar_direct_pct": 0.0,
    },
    "3-Day HK Public Holiday Long Weekend": {
        "nb_leakage_pct": 32.0,
        "inbound_vis_pct": 6.0,
        "longhaul_pct": 24.0,
        "calendar_direct_pct": -1.5,
    },
    "4-Day Easter / Ching Ming Exodus": {
        "nb_leakage_pct": 52.0,
        "inbound_vis_pct": 4.0,
        "longhaul_pct": 58.0,
        "calendar_direct_pct": -2.5,
    },
    "Mainland Golden Week (Labour / National Day)": {
        "nb_leakage_pct": 14.0,
        "inbound_vis_pct": 88.0,
        "longhaul_pct": 8.0,
        "calendar_direct_pct": 2.0,
    },
    "Mega-Event Weekend (Kai Tak / Sevens / Fireworks)": {
        "nb_leakage_pct": -6.0,
        "inbound_vis_pct": 22.0,
        "longhaul_pct": 5.0,
        "calendar_direct_pct": 3.5,
    },
}

WEATHER_SHOCKS: dict[str, dict[str, float]] = {
    "Clear / Mild Weather": {"wx_units": 0.0, "direct_footfall_pct": 0.0, "safety_floor_pct": 1.0},
    "Heavy Rain (>30mm / Amber-Red Warning)": {
        "wx_units": 1.6,
        "direct_footfall_pct": -8.5,
        "safety_floor_pct": 0.85,
    },
    "Typhoon Signal No. 8+ / Black Rainstorm": {
        "wx_units": 4.8,
        "direct_footfall_pct": -34.0,
        "safety_floor_pct": 0.45,
    },
}

POLICY_REGIMES: dict[str, float] = {
    "Current Regime (Post-Dec 2024 Shenzhen Multiple-Entry IVS)": 16.0,
    "Pre-Dec 2024 Baseline (Single-Entry Shenzhen IVS)": 0.0,
}


@dataclass
class SimulationResult:
    retail_category: str
    period_type: str
    weather_scenario: str
    policy_regime: str
    predicted_sales_pct: float
    ci_90_low_pct: float
    ci_90_high_pct: float
    predicted_foot_traffic_pct: float
    baseline_weekly_revenue_hkd: float
    expected_revenue_delta_hkd: float
    ci_90_low_hkd: float
    ci_90_high_hkd: float
    baseline_shift_staff: int
    recommended_shift_staff: int
    staff_delta: int
    recommended_inventory_adj_pct: float
    perishable_order_adj_pct: float
    decomposition: dict[str, float]
    operations_playbook: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def load_elasticity_lookup(model_dir: Path = MODEL_DIR) -> dict[str, dict[str, float]]:
    """Load fitted category elasticities from JSON artifact."""
    path = model_dir / "category_elasticities.json"
    if not path.exists():
        from src.models.category_elasticity import run_category_elasticity

        records = run_category_elasticity(output_dir=model_dir)
    else:
        records = json.loads(path.read_text(encoding="utf-8"))
    return {str(r["retail_category"]): r for r in records}


def simulate_store_scenario(
    retail_category: str,
    period_type: str,
    weather_scenario: str = "Clear / Mild Weather",
    policy_regime: str = "Current Regime (Post-Dec 2024 Shenzhen Multiple-Entry IVS)",
    weekly_revenue_hkd: float = 450_000.0,
    baseline_shift_staff: int = 12,
    perishable_share_pct: float = 35.0,
    elasticity_lookup: dict[str, dict[str, float]] | None = None,
) -> SimulationResult:
    """Predict store-level sales/foot-traffic variance, 90% CI, staffing, and inventory actions."""
    lookup = elasticity_lookup or load_elasticity_lookup()
    if retail_category not in lookup:
        raise ValueError(f"Unknown retail category: {retail_category!r}")
    if period_type not in PERIOD_BORDER_SHOCKS:
        raise ValueError(f"Unknown period_type: {period_type!r}")
    if weather_scenario not in WEATHER_SHOCKS:
        raise ValueError(f"Unknown weather_scenario: {weather_scenario!r}")
    if policy_regime not in POLICY_REGIMES:
        raise ValueError(f"Unknown policy_regime: {policy_regime!r}")

    e = lookup[retail_category]
    p_shock = PERIOD_BORDER_SHOCKS[period_type]
    w_shock = WEATHER_SHOCKS[weather_scenario]
    ivs_vis_boost_pct = POLICY_REGIMES[policy_regime]

    # Log-change inputs from border shocks
    d_ln_nb = math.log(1.0 + p_shock["nb_leakage_pct"] / 100.0)
    total_vis_pct = p_shock["inbound_vis_pct"] + ivs_vis_boost_pct
    d_ln_vis = math.log(1.0 + total_vis_pct / 100.0)
    d_ln_lh = math.log(1.0 + p_shock["longhaul_pct"] / 100.0)

    # Blend OLS HAC and Ridge elasticities (65/35) for robust operational predictions
    b_nb = 0.65 * float(e["nb_leakage_elasticity"]) + 0.35 * float(e["ridge_nb_elasticity"])
    b_vis = 0.65 * float(e["inbound_vis_elasticity"]) + 0.35 * float(e["ridge_vis_elasticity"])
    b_lh = float(e["longhaul_elasticity"])
    b_wx = min(-0.012, float(e["weather_shock_elasticity"]))

    se_nb = float(e["nb_leakage_se"])
    se_vis = float(e["inbound_vis_se"])
    se_lh = float(e["longhaul_se"])
    se_wx = float(e["weather_shock_se"])

    # Decomposed percentage impacts
    nb_contrib_pct = 100.0 * (math.exp(b_nb * d_ln_nb) - 1.0)
    vis_holiday_pct = 100.0 * (math.exp(b_vis * math.log(1.0 + p_shock["inbound_vis_pct"] / 100.0)) - 1.0)
    vis_policy_pct = 100.0 * (
        math.exp(b_vis * d_ln_vis) / math.exp(b_vis * math.log(1.0 + p_shock["inbound_vis_pct"] / 100.0)) - 1.0
    )
    lh_contrib_pct = 100.0 * (math.exp(b_lh * d_ln_lh) - 1.0)
    wx_contrib_pct = 100.0 * (math.exp(b_wx * w_shock["wx_units"]) - 1.0) + w_shock["direct_footfall_pct"]
    cal_contrib_pct = p_shock["calendar_direct_pct"]

    total_sales_pct = (
        nb_contrib_pct + vis_holiday_pct + vis_policy_pct + lh_contrib_pct + wx_contrib_pct + cal_contrib_pct
    )
    total_sales_pct = max(-65.0, min(65.0, total_sales_pct))

    # Propagate parameter uncertainty into 90% prediction interval
    var_log = (
        (d_ln_nb * se_nb) ** 2
        + (d_ln_vis * se_vis) ** 2
        + (d_ln_lh * se_lh) ** 2
        + (w_shock["wx_units"] * se_wx) ** 2
        + 0.018**2  # idiosyncratic store-level weekly noise floor
    )
    ci_half_pct = max(2.2, 1.645 * 100.0 * math.sqrt(var_log))
    ci_low_pct = round(max(-75.0, total_sales_pct - ci_half_pct), 2)
    ci_high_pct = round(min(75.0, total_sales_pct + ci_half_pct), 2)

    # Foot traffic reacts slightly more strongly than basket revenue
    foot_traffic_pct = round(total_sales_pct * 1.12, 2)

    rev_delta = round(weekly_revenue_hkd * (total_sales_pct / 100.0), 0)
    rev_low = round(weekly_revenue_hkd * (ci_low_pct / 100.0), 0)
    rev_high = round(weekly_revenue_hkd * (ci_high_pct / 100.0), 0)

    # Staffing rule: 0.65 labor elasticity to traffic variance, subject to minimum safety/coverage floor
    raw_staff = baseline_shift_staff * (1.0 + 0.65 * (foot_traffic_pct / 100.0))
    min_floor = max(2, int(math.floor(baseline_shift_staff * w_shock["safety_floor_pct"] * 0.65)))
    if "Typhoon" in weather_scenario:
        rec_staff = max(2, int(round(baseline_shift_staff * w_shock["safety_floor_pct"])))
    else:
        rec_staff = max(min_floor, int(round(raw_staff)))
    staff_delta = rec_staff - baseline_shift_staff

    # Inventory rule: general stock tracks 0.80x sales delta; perishables track 1.05x to avoid spoilage
    inv_adj_pct = round(total_sales_pct * 0.80, 1)
    perish_factor = 0.85 + 0.35 * (perishable_share_pct / 100.0)
    perish_adj_pct = round(total_sales_pct * perish_factor, 1)

    if "Typhoon" in weather_scenario:
        playbook = (
            "Severe Weather Protocol: Activate T8+/Black Rainstorm skeleton roster, defer non-essential "
            "perishable deliveries by 24h, and prepare for post-storm pent-up replenishment surge."
        )
    elif total_sales_pct <= -6.0:
        playbook = (
            "Northbound Leakage Mitigation: Trim casual weekend part-time shifts, tighten fresh/perishable "
            "ordering to cut spoilage, and deploy HK-resident loyalty/staycation bundle promos."
        )
    elif total_sales_pct >= 6.0:
        playbook = (
            "Inbound Surge Readiness: Add peak floor & Putonghua-speaking coverage, pull forward hero SKU "
            "replenishment by 48h, and activate WeChat Pay / AlipayHK tourist cross-sell bundles."
        )
    else:
        playbook = (
            "Balanced Demand Regime: Maintain baseline roster with flexible 2-hour staggered shift buffers "
            "and standard safety stock."
        )

    return SimulationResult(
        retail_category=retail_category,
        period_type=period_type,
        weather_scenario=weather_scenario,
        policy_regime=policy_regime,
        predicted_sales_pct=round(total_sales_pct, 2),
        ci_90_low_pct=ci_low_pct,
        ci_90_high_pct=ci_high_pct,
        predicted_foot_traffic_pct=foot_traffic_pct,
        baseline_weekly_revenue_hkd=round(weekly_revenue_hkd, 0),
        expected_revenue_delta_hkd=rev_delta,
        ci_90_low_hkd=rev_low,
        ci_90_high_hkd=rev_high,
        baseline_shift_staff=baseline_shift_staff,
        recommended_shift_staff=rec_staff,
        staff_delta=staff_delta,
        recommended_inventory_adj_pct=inv_adj_pct,
        perishable_order_adj_pct=perish_adj_pct,
        decomposition={
            "Northbound Leakage": round(nb_contrib_pct, 2),
            "Long-Haul Outbound": round(lh_contrib_pct, 2),
            "Inbound Visitor Holiday": round(vis_holiday_pct, 2),
            "Shenzhen IVS Policy": round(vis_policy_pct, 2),
            "Weather Impact": round(wx_contrib_pct, 2),
            "Calendar Direct": round(cal_contrib_pct, 2),
        },
        operations_playbook=playbook,
    )
