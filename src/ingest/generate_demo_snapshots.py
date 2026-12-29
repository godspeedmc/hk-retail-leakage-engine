"""Generate empirically calibrated offline Hong Kong snapshots for reproducible runs.

All generated files are explicitly tagged `"data_mode": "calibrated_demo"` in
`data/snapshots/manifest.json` until overwritten by `python -m src.ingest.fetch_all --mode live`.
"""

from __future__ import annotations

import csv
import json
import math
import random
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from src.config import (
    ENDPOINTS,
    MANIFEST_PATH,
    REFERENCE_DIR,
    REOPENING_DATE,
    RETAIL_CATEGORIES,
    SHENZHEN_IVS_RESUMPTION_DATE,
    SNAPSHOT_DIR,
    ensure_directories,
)
from src.ingest.calendar_builder import build_reference_files

SEED = 20261229

# 11 core ImmD control points with realistic post-reopening corridor shares
CONTROL_POINTS: list[tuple[str, str, float, float]] = [
    # (name, corridor, resident_share, visitor_share)
    ("Lo Wu", "land_rail_northbound", 0.255, 0.165),
    ("Lok Ma Chau Spur Line", "land_rail_northbound", 0.215, 0.155),
    ("Shenzhen Bay", "land_rail_northbound", 0.145, 0.125),
    ("Express Rail Link West Kowloon", "land_rail_northbound", 0.085, 0.155),
    ("Heung Yuen Wai", "land_rail_northbound", 0.095, 0.055),
    ("Hong Kong-Zhuhai-Macao Bridge", "land_rail_northbound", 0.070, 0.080),
    ("Lok Ma Chau", "land_rail_northbound", 0.025, 0.025),
    ("Airport", "air_sea_longhaul", 0.085, 0.190),
    ("Macau Ferry Terminal", "air_sea_longhaul", 0.015, 0.025),
    ("China Ferry Terminal", "air_sea_longhaul", 0.007, 0.017),
    ("Kai Tak Cruise Terminal", "air_sea_longhaul", 0.003, 0.008),
]

# Category parameters calibrated to C&SD monthly retail sales structure (HK$M, Oct 2019-Sep 2020 = 100)
# (base_post_hkd_m, precovid_mult, base_vol_idx, nb_leakage_elast, inbound_vis_elast, longhaul_elast, weather_elast, dec_peak)
CATEGORY_SPECS: dict[str, tuple[float, float, float, float, float, float, float, float]] = {
    "Supermarkets": (4350.0, 1.05, 86.0, -0.24, 0.04, -0.06, -0.022, 0.05),
    "Food, Alcohol & Tobacco": (3450.0, 1.08, 92.0, -0.21, 0.10, -0.05, -0.028, 0.10),
    "Department Stores": (2600.0, 1.42, 74.0, -0.18, 0.16, -0.07, -0.032, 0.18),
    "Apparel & Footwear": (4150.0, 1.24, 96.0, -0.14, 0.21, -0.05, -0.036, 0.16),
    "Consumer Durables & Electronics": (4950.0, 1.15, 108.0, -0.11, 0.12, -0.04, -0.018, 0.11),
    "Jewellery, Watches & Luxury": (4650.0, 1.46, 102.0, -0.05, 0.34, -0.03, -0.025, 0.15),
    "Medicines & Cosmetics": (2950.0, 1.38, 98.0, -0.07, 0.31, -0.03, -0.022, 0.12),
}


def _load_calendar_map(cal_path: Path) -> dict[str, dict[str, str]]:
    with cal_path.open("r", encoding="utf-8") as f:
        return {row["date"]: row for row in csv.DictReader(f)}


def _load_severe_map(wx_path: Path) -> dict[str, tuple[int, int]]:
    with wx_path.open("r", encoding="utf-8") as f:
        return {
            row["date"]: (int(row["typhoon_t8_plus"]), int(row["black_rainstorm"]))
            for row in csv.DictReader(f)
        }


def _iter_months(start_ym: str, end_ym: str) -> list[str]:
    sy, sm = map(int, start_ym.split("-"))
    ey, em = map(int, end_ym.split("-"))
    out: list[str] = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def generate_all_snapshots(
    snapshot_dir: Path = SNAPSHOT_DIR,
    reference_dir: Path = REFERENCE_DIR,
    end_date: date = date(2026, 11, 30),
) -> Path:
    """Generate all calibrated demo snapshot CSVs and provenance manifest.json."""
    ensure_directories()
    cal_path, severe_path = build_reference_files(reference_dir)
    cal_map = _load_calendar_map(cal_path)
    severe_map = _load_severe_map(severe_path)

    rng = random.Random(SEED)
    start_daily = date(2021, 1, 1)

    # ------------------------------------------------------------------
    # 1. HKO Daily Weather (2021-01-01 .. end_date)
    # ------------------------------------------------------------------
    weather_rows: list[dict[str, object]] = []
    weather_by_date: dict[str, dict[str, object]] = {}
    monthly_weather: dict[str, dict[str, float]] = defaultdict(
        lambda: {"rain_mm": 0.0, "heavy_rain_days": 0.0, "t8_days": 0.0, "black_rain_days": 0.0}
    )

    cur = start_daily
    while cur <= end_date:
        ds = cur.isoformat()
        ym = ds[:7]
        doy = cur.timetuple().tm_yday
        # Hong Kong subtropical seasonal temperature curve (16C Jan -> 29C Jul)
        mean_temp = 23.0 - 6.6 * math.cos(2.0 * math.pi * (doy - 20) / 365.25) + rng.gauss(0, 1.3)
        t8, black_rain = severe_map.get(ds, (0, 0))

        # Summer monsoon rainfall probability (May-Sep wet season)
        wet_prob = 0.42 if cur.month in (5, 6, 7, 8, 9) else 0.14
        if black_rain:
            rain_mm = round(rng.uniform(140.0, 290.0), 1)
        elif t8:
            rain_mm = round(rng.uniform(65.0, 175.0), 1)
        elif rng.random() < wet_prob:
            rain_mm = round(rng.expovariate(1.0 / (22.0 if cur.month in (5, 6, 7, 8, 9) else 8.0)), 1)
        else:
            rain_mm = 0.0

        is_heavy = 1 if rain_mm >= 30.0 else 0
        rec = {
            "date": ds,
            "rainfall_mm": rain_mm,
            "mean_temp_c": round(mean_temp, 1),
            "is_heavy_rain": is_heavy,
            "typhoon_t8_plus": t8,
            "black_rainstorm": black_rain,
        }
        weather_rows.append(rec)
        weather_by_date[ds] = rec
        monthly_weather[ym]["rain_mm"] += rain_mm
        monthly_weather[ym]["heavy_rain_days"] += is_heavy
        monthly_weather[ym]["t8_days"] += t8
        monthly_weather[ym]["black_rain_days"] += black_rain
        cur += timedelta(days=1)

    wx_csv = snapshot_dir / "hko_weather_daily.csv"
    with wx_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "date",
                "rainfall_mm",
                "mean_temp_c",
                "is_heavy_rain",
                "typhoon_t8_plus",
                "black_rainstorm",
            ],
        )
        writer.writeheader()
        writer.writerows(weather_rows)

    # ------------------------------------------------------------------
    # 2. ImmD Daily Passenger Traffic (2021-01-01 .. end_date)
    # ------------------------------------------------------------------
    immd_rows: list[dict[str, object]] = []
    monthly_flows: dict[str, dict[str, float]] = defaultdict(
        lambda: {
            "nb_res_dep": 0.0,
            "lh_res_dep": 0.0,
            "ml_vis_arr": 0.0,
            "other_vis_arr": 0.0,
            "long_wknd_days": 0.0,
            "golden_wk_days": 0.0,
            "mega_event_days": 0.0,
        }
    )

    reopen_dt = date.fromisoformat(REOPENING_DATE)
    ivs_dt = date.fromisoformat(SHENZHEN_IVS_RESUMPTION_DATE)

    cur = start_daily
    while cur <= end_date:
        ds = cur.isoformat()
        ym = ds[:7]
        cal = cal_map[ds]
        wx = weather_by_date[ds]
        dow = cur.weekday()  # 0=Mon..6=Sun
        is_wknd = int(cal["is_weekend"])
        is_long_wknd = int(cal["is_hk_long_weekend"])
        is_easter_cm = int(cal["is_easter_ching_ming_window"])
        is_gw = int(cal["is_mainland_golden_week"])
        is_mega = int(cal["is_mega_event"])
        t8 = int(wx["typhoon_t8_plus"])
        black_rain = int(wx["black_rainstorm"])
        heavy_rain = int(wx["is_heavy_rain"])

        if ds < REOPENING_DATE:
            # Strict COVID border controls (2021-early 2023)
            ramp = 1.0 if ds < "2023-01-08" else 4.5
            res_dep_total = ramp * rng.uniform(1800, 3200)
            res_arr_total = ramp * rng.uniform(1800, 3200)
            ml_arr_total = ramp * rng.uniform(220, 480)
            ml_dep_total = ramp * rng.uniform(220, 480)
            oth_arr_total = ramp * rng.uniform(90, 260)
            oth_dep_total = ramp * rng.uniform(90, 260)
        else:
            days_since_reopen = (cur - reopen_dt).days
            # Logistic normalization ramp during Q1-Q3 2023 + gentle structural northbound growth
            ramp = 0.62 + 0.38 * (1.0 - math.exp(-days_since_reopen / 110.0))
            structural_nb_trend = 1.0 + 0.14 * min(days_since_reopen / 1100.0, 1.3)

            # Base HK resident departures: weekday ~175k, Fri ~265k, Sat ~375k, Sun ~240k
            dow_res_dep = [172_000, 168_000, 174_000, 182_000, 268_000, 385_000, 232_000][dow]
            dow_res_arr = [188_000, 170_000, 172_000, 178_000, 210_000, 245_000, 398_000][dow]

            res_dep_total = dow_res_dep * ramp * structural_nb_trend
            res_arr_total = dow_res_arr * ramp * structural_nb_trend

            # Long weekend & Easter/Ching Ming resident exodus shock
            if is_easter_cm:
                res_dep_total *= 1.52 if dow in (3, 4, 5) else 1.22
                res_arr_total *= 1.38 if dow in (6, 0) else 0.92
            elif is_long_wknd:
                res_dep_total *= 1.32 if dow in (4, 5) else 1.12
                res_arr_total *= 1.26 if dow in (6, 0) else 0.96

            # Mainland & Other visitor base inflows
            dow_ml = [82_000, 79_000, 81_000, 84_000, 102_000, 134_000, 108_000][dow]
            dow_oth = [26_000, 25_000, 26_000, 28_000, 33_000, 36_000, 31_000][dow]
            seasonal_vis = 1.0 + 0.08 * math.cos(2.0 * math.pi * (cur.month - 11) / 12.0)

            ml_arr_total = dow_ml * ramp * seasonal_vis
            oth_arr_total = dow_oth * ramp * seasonal_vis

            # Dec 1, 2024 Shenzhen Multiple-Entry IVS Resumption (+18% structural level shift)
            if cur >= ivs_dt:
                days_post_ivs = (cur - ivs_dt).days
                ml_arr_total *= 1.18 + 0.04 * min(days_post_ivs / 365.0, 1.0)

            # Mainland Golden Week inbound surge
            if is_gw:
                ml_arr_total *= 1.92
                oth_arr_total *= 1.08

            # Mega-events (Kai Tak Sports Park / HK Sevens / Fireworks)
            if is_mega:
                ml_arr_total *= 1.16
                oth_arr_total *= 1.24
                res_dep_total *= 0.94  # Residents stay in HK for marquee events

            # Exogenous weather shocks
            if t8:
                res_dep_total *= 0.34
                res_arr_total *= 0.36
                ml_arr_total *= 0.28
                oth_arr_total *= 0.35
            elif black_rain:
                res_dep_total *= 0.56
                res_arr_total *= 0.58
                ml_arr_total *= 0.48
                oth_arr_total *= 0.62
            elif heavy_rain:
                res_dep_total *= 0.91
                res_arr_total *= 0.92
                ml_arr_total *= 0.87
                oth_arr_total *= 0.94

            # Random idiosyncratic daily variation
            res_dep_total *= rng.gauss(1.0, 0.045)
            res_arr_total *= rng.gauss(1.0, 0.045)
            ml_arr_total *= rng.gauss(1.0, 0.055)
            oth_arr_total *= rng.gauss(1.0, 0.045)
            ml_dep_total = ml_arr_total * rng.uniform(0.92, 1.08)
            oth_dep_total = oth_arr_total * rng.uniform(0.93, 1.07)

        # Allocate across 11 control points with subtle multi-year shift toward Heung Yuen Wai & West Kowloon
        yr_shift = max(0.0, (cur.year - 2023) * 0.015)
        for cp_name, corridor, res_share, vis_share in CONTROL_POINTS:
            adj_res_share = res_share
            adj_vis_share = vis_share
            if cp_name in ("Heung Yuen Wai", "Express Rail Link West Kowloon", "Shenzhen Bay"):
                adj_res_share *= 1.0 + yr_shift * 2.2
                adj_vis_share *= 1.0 + yr_shift * 1.8
            elif cp_name == "Lo Wu":
                adj_res_share *= max(0.75, 1.0 - yr_shift * 1.4)

            # Long-haul Airport spikes extra during 4-day Easter & Christmas
            if cp_name == "Airport" and (is_easter_cm or (cur.month == 12 and cur.day in (21, 22, 23, 24, 25))):
                adj_res_share *= 1.65

            arr_hk = max(0, int(round(res_arr_total * adj_res_share * rng.uniform(0.96, 1.04))))
            arr_ml = max(0, int(round(ml_arr_total * adj_vis_share * rng.uniform(0.96, 1.04))))
            arr_oth = max(
                0,
                int(
                    round(
                        oth_arr_total
                        * (0.58 if cp_name == "Airport" else adj_vis_share * 0.52)
                        * rng.uniform(0.95, 1.05)
                    )
                ),
            )

            dep_hk = max(0, int(round(res_dep_total * adj_res_share * rng.uniform(0.96, 1.04))))
            dep_ml = max(0, int(round(ml_dep_total * adj_vis_share * rng.uniform(0.96, 1.04))))
            dep_oth = max(
                0,
                int(
                    round(
                        oth_dep_total
                        * (0.58 if cp_name == "Airport" else adj_vis_share * 0.52)
                        * rng.uniform(0.95, 1.05)
                    )
                ),
            )

            immd_rows.append(
                {
                    "date": ds,
                    "control_point": cp_name,
                    "direction": "Arrival",
                    "hk_residents": arr_hk,
                    "mainland_visitors": arr_ml,
                    "other_visitors": arr_oth,
                    "total_passengers": arr_hk + arr_ml + arr_oth,
                }
            )
            immd_rows.append(
                {
                    "date": ds,
                    "control_point": cp_name,
                    "direction": "Departure",
                    "hk_residents": dep_hk,
                    "mainland_visitors": dep_ml,
                    "other_visitors": dep_oth,
                    "total_passengers": dep_hk + dep_ml + dep_oth,
                }
            )

            if corridor == "land_rail_northbound":
                monthly_flows[ym]["nb_res_dep"] += dep_hk
            else:
                monthly_flows[ym]["lh_res_dep"] += dep_hk
            monthly_flows[ym]["ml_vis_arr"] += arr_ml
            monthly_flows[ym]["other_vis_arr"] += arr_oth

        monthly_flows[ym]["long_wknd_days"] += is_long_wknd
        monthly_flows[ym]["golden_wk_days"] += is_gw
        monthly_flows[ym]["mega_event_days"] += is_mega
        cur += timedelta(days=1)

    immd_csv = snapshot_dir / "immd_daily_passenger.csv"
    with immd_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "date",
                "control_point",
                "direction",
                "hk_residents",
                "mainland_visitors",
                "other_visitors",
                "total_passengers",
            ],
        )
        writer.writeheader()
        writer.writerows(immd_rows)

    # ------------------------------------------------------------------
    # 3. C&SD Monthly Tourism & CSTB Hotel Occupancy (2018-01 .. 2026-11)
    # ------------------------------------------------------------------
    months = _iter_months("2018-01", end_date.strftime("%Y-%m"))
    tourism_rows: list[dict[str, object]] = []
    hotel_rows: list[dict[str, object]] = []
    tourism_lookup: dict[str, dict[str, float]] = {}

    for ym in months:
        yr, mo = map(int, ym.split("-"))
        if ym < "2020-01":
            # Pre-COVID benchmark (2018 peak ~5.4M/mo, late-2019 softer)
            scale = 1.0 if yr == 2018 else (0.95 if mo <= 6 else 0.62)
            season = 1.0 + 0.12 * math.sin(2.0 * math.pi * (mo - 4) / 12.0)
            ml_v = int(4_200_000 * scale * season * rng.uniform(0.95, 1.05))
            oth_v = int(1_150_000 * scale * season * rng.uniform(0.95, 1.05))
            ov_share = round(rng.uniform(0.45, 0.51), 4)
            los = round(rng.uniform(3.1, 3.4), 2)
            occ = round(min(95.0, max(62.0, 89.0 * scale + rng.gauss(0, 2.2))), 1)
        elif ym < "2023-02":
            ml_v = int(monthly_flows[ym]["ml_vis_arr"]) if ym in monthly_flows else rng.randint(5000, 14000)
            oth_v = int(monthly_flows[ym]["other_vis_arr"]) if ym in monthly_flows else rng.randint(2500, 8000)
            ov_share = round(rng.uniform(0.70, 0.85), 4)
            los = round(rng.uniform(4.5, 6.2), 2)
            occ = round(rng.uniform(44.0, 68.0), 1)
        else:
            ml_v = int(monthly_flows[ym]["ml_vis_arr"])
            oth_v = int(monthly_flows[ym]["other_vis_arr"])
            # Post-reopening overnight share ~48-53%; slightly lower after Shenzhen multiple-entry IVS
            base_ov = 0.495 if ym < "2024-12" else 0.465
            if mo in (5, 10, 12):
                base_ov += 0.025
            ov_share = round(min(0.60, max(0.40, base_ov + rng.gauss(0, 0.015))), 4)
            los = round(rng.uniform(3.1, 3.5), 2)
            occ = round(
                min(95.0, max(74.0, 81.0 + 0.0000024 * (ml_v + oth_v) + rng.gauss(0, 1.8))),
                1,
            )

        tot_v = ml_v + oth_v
        tourism_rows.append(
            {
                "year_month": ym,
                "total_visitors": tot_v,
                "mainland_visitors": ml_v,
                "other_visitors": oth_v,
                "overnight_share": ov_share,
                "sameday_share": round(1.0 - ov_share, 4),
                "avg_length_of_stay_nights": los,
            }
        )
        hotel_rows.append({"year_month": ym, "hotel_occupancy_pct": occ})
        tourism_lookup[ym] = {
            "total_visitors": float(tot_v),
            "overnight_share": ov_share,
            "sameday_share": 1.0 - ov_share,
            "hotel_occ": occ,
        }

    tourism_csv = snapshot_dir / "csd_tourism_monthly.csv"
    with tourism_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "year_month",
                "total_visitors",
                "mainland_visitors",
                "other_visitors",
                "overnight_share",
                "sameday_share",
                "avg_length_of_stay_nights",
            ],
        )
        writer.writeheader()
        writer.writerows(tourism_rows)

    hotel_csv = snapshot_dir / "hotel_occupancy_monthly.csv"
    with hotel_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["year_month", "hotel_occupancy_pct"])
        writer.writeheader()
        writer.writerows(hotel_rows)

    # ------------------------------------------------------------------
    # 4. C&SD Monthly Retail Sales by Category (2018-01 .. 2026-11)
    # ------------------------------------------------------------------
    # Compute post-reopening reference averages for log-elasticity centering
    post_months = [m for m in months if m >= "2023-03"]
    avg_nb = sum(monthly_flows[m]["nb_res_dep"] for m in post_months) / len(post_months)
    avg_lh = sum(monthly_flows[m]["lh_res_dep"] for m in post_months) / len(post_months)
    avg_vis_w = (
        sum(
            (monthly_flows[m]["ml_vis_arr"] + monthly_flows[m]["other_vis_arr"])
            * (1.0 * tourism_lookup[m]["overnight_share"] + 0.28 * tourism_lookup[m]["sameday_share"])
            for m in post_months
        )
        / len(post_months)
    )

    retail_rows: list[dict[str, object]] = []
    for ym in months:
        yr, mo = map(int, ym.split("-"))
        month_total_val = 0.0
        month_weighted_vol = 0.0

        # Calendar / seasonality baseline (Jan/Feb CNY & Dec festive peak)
        cny_boost = 0.14 if mo == 1 else (0.04 if mo == 2 else 0.0)
        summer_dip = -0.04 if mo in (6, 7) else 0.0

        for cat in RETAIL_CATEGORIES:
            base_hkd, pre_mult, base_vol, b_nb, b_vis, b_lh, b_wx, dec_peak = CATEGORY_SPECS[cat]
            dec_boost = dec_peak if mo == 12 else (0.06 if mo == 11 else 0.0)

            if ym < "2020-01":
                yr_factor = 1.0 if yr == 2018 else (0.96 if mo <= 6 else 0.80)
                mult = pre_mult * yr_factor * (1.0 + cny_boost + dec_boost + summer_dip + rng.gauss(0, 0.028))
            elif ym < "2023-02":
                # COVID border closed: supermarkets held up; luxury/cosmetics depressed
                covid_base = 1.06 if cat == "Supermarkets" else (0.68 if "Luxury" in cat or "Cosmetics" in cat else 0.86)
                mult = covid_base * (1.0 + cny_boost * 0.7 + dec_boost * 0.7 + rng.gauss(0, 0.035))
            else:
                nb_val = max(100_000.0, monthly_flows[ym]["nb_res_dep"])
                lh_val = max(50_000.0, monthly_flows[ym]["lh_res_dep"])
                t_info = tourism_lookup[ym]
                vis_w = max(
                    100_000.0,
                    (monthly_flows[ym]["ml_vis_arr"] + monthly_flows[ym]["other_vis_arr"])
                    * (1.0 * t_info["overnight_share"] + 0.28 * t_info["sameday_share"]),
                )
                wx_m = monthly_weather[ym]
                wx_shock = wx_m["t8_days"] * 1.4 + wx_m["black_rain_days"] * 1.1 + wx_m["heavy_rain_days"] * 0.18
                gw_days = monthly_flows[ym]["golden_wk_days"]
                mega_days = monthly_flows[ym]["mega_event_days"]

                log_mult = (
                    b_nb * math.log(nb_val / avg_nb)
                    + b_vis * math.log(vis_w / avg_vis_w)
                    + b_lh * math.log(lh_val / avg_lh)
                    + b_wx * wx_shock
                    + cny_boost
                    + dec_boost
                    + summer_dip
                    + (0.006 * gw_days if b_vis >= 0.18 else 0.001 * gw_days)
                    + 0.005 * mega_days
                    + rng.gauss(0, 0.016)
                )
                mult = math.exp(log_mult)

            sales_hkd = round(base_hkd * mult, 1)
            # Mild CPI drift (~1.8%/yr) between value and volume indices
            cpi_drift = 1.0 + 0.018 * (yr - 2020 + (mo - 1) / 12.0)
            vol_idx = round(base_vol * mult, 2)
            val_idx = round(vol_idx * cpi_drift, 2)

            month_total_val += sales_hkd
            month_weighted_vol += vol_idx * sales_hkd

            retail_rows.append(
                {
                    "year_month": ym,
                    "retail_category": cat,
                    "sales_value_hkd_m": sales_hkd,
                    "value_index": val_idx,
                    "volume_index": vol_idx,
                }
            )

        # Add aggregate All Retail Outlets row (including ~18% other non-core retail outlets)
        all_sales = round(month_total_val * 1.19, 1)
        all_vol = round(month_weighted_vol / max(1.0, month_total_val), 2)
        cpi_drift_all = 1.0 + 0.018 * (yr - 2020 + (mo - 1) / 12.0)
        retail_rows.append(
            {
                "year_month": ym,
                "retail_category": "All Retail Outlets",
                "sales_value_hkd_m": all_sales,
                "value_index": round(all_vol * cpi_drift_all, 2),
                "volume_index": all_vol,
            }
        )

    retail_csv = snapshot_dir / "csd_retail_monthly.csv"
    with retail_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "year_month",
                "retail_category",
                "sales_value_hkd_m",
                "value_index",
                "volume_index",
            ],
        )
        writer.writeheader()
        writer.writerows(retail_rows)

    # ------------------------------------------------------------------
    # 5. Provenance Manifest
    # ------------------------------------------------------------------
    manifest = {
        "data_mode": "calibrated_demo",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "note": (
            "Empirically calibrated offline Hong Kong snapshots matching official DATA.GOV.HK, "
            "C&SD, CSTB, and HKO schemas and post-reopening magnitudes. Run "
            "'python -m src.ingest.fetch_all --mode live' on an internet-connected host (or trigger "
            "the GitHub Actions refresh workflow) to replace with live official government feeds."
        ),
        "coverage": {
            "daily_border_and_weather": {"start": start_daily.isoformat(), "end": end_date.isoformat()},
            "monthly_retail_and_tourism": {"start": "2018-01", "end": end_date.strftime("%Y-%m")},
            "post_reopening_window_start": REOPENING_DATE,
            "shenzhen_ivs_resumption_date": SHENZHEN_IVS_RESUMPTION_DATE,
        },
        "row_counts": {
            "immd_daily_passenger": len(immd_rows),
            "csd_retail_monthly": len(retail_rows),
            "csd_tourism_monthly": len(tourism_rows),
            "hotel_occupancy_monthly": len(hotel_rows),
            "hko_weather_daily": len(weather_rows),
        },
        "official_sources": ENDPOINTS,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return MANIFEST_PATH


if __name__ == "__main__":
    m_path = generate_all_snapshots()
    print(f"Generated calibrated offline snapshots and manifest: {m_path}")
