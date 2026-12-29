"""Daily Causal Shock & Interrupted Time Series (ITS) Attribution Engine.

Evaluates 4 flagship Hong Kong post-reopening shocks using statsmodels UnobservedComponents
(BSTS-style local linear trend + day-of-week seasonal + exogenous regressors) and HAC ITS
regressions, with an automatic pure-Python HAC ITS fallback when statsmodels is unavailable.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

from src.config import DUCKDB_PATH, MODEL_DIR, PBI_EXPORT_DIR, REOPENING_DATE
from src.models.offline_math import fit_ols_hac

try:
    import duckdb
    import numpy as np
    import pandas as pd
    import statsmodels.api as sm
    from statsmodels.tsa.statespace.structural import UnobservedComponents

    HAS_SCI_STACK = True
except ImportError:
    HAS_SCI_STACK = False


# Definitions for the 4 flagship Hong Kong causal shock case studies
SHOCK_CASE_STUDIES: list[dict[str, str]] = [
    {
        "shock_id": "easter_ching_ming_exodus",
        "title": "Easter & Ching Ming 4-Day Resident Exodus (2024)",
        "category": "Recurring HK Long Weekend",
        "metric": "northbound_res_dep",
        "metric_label": "Northbound HK Resident Departures (Land/Rail)",
        "window_start": "2024-03-28",
        "window_end": "2024-04-04",
        "pre_start": "2024-01-15",
        "pre_end": "2024-03-27",
        "method_hint": "ucm_counterfactual",
        "narrative": (
            "Consecutive Good Friday, Easter Monday, and Ching Ming holidays triggered a multi-day "
            "northbound exodus through Lo Wu, Lok Ma Chau Spur Line, Shenzhen Bay, and West Kowloon HSR."
        ),
    },
    {
        "shock_id": "mainland_golden_week",
        "title": "Mainland National Day Golden Week Surge (Oct 2024)",
        "category": "Mainland Inbound Holiday Shock",
        "metric": "ncpi_raw",
        "metric_label": "Daily Net Consumption Pressure Index (NCPI)",
        "window_start": "2024-10-01",
        "window_end": "2024-10-07",
        "pre_start": "2024-07-15",
        "pre_end": "2024-09-30",
        "method_hint": "ucm_counterfactual",
        "narrative": (
            "Mainland Golden Week inbound arrivals temporarily flip Hong Kong's spending-weighted NCPI "
            "strongly positive, driving retail uplift in jewellery, cosmetics, and luxury flagship corridors."
        ),
    },
    {
        "shock_id": "shenzhen_ivs_resumption",
        "title": "Shenzhen Multiple-Entry IVS Resumption (Dec 1, 2024)",
        "category": "Structural Policy Shift (ITS)",
        "metric": "mainland_vis_arr",
        "metric_label": "Daily Mainland Visitor Arrivals",
        "window_start": "2024-12-01",
        "window_end": "2025-02-28",
        "pre_start": "2024-06-01",
        "pre_end": "2024-11-30",
        "method_hint": "its_policy_break",
        "narrative": (
            "Resumption of Shenzhen resident multiple-entry Individual Visit Scheme endorsements on "
            "December 1, 2024 created a sustained structural level shift in inbound Mainland arrivals."
        ),
    },
    {
        "shock_id": "severe_weather_t8_black_rain",
        "title": "Super Typhoon Saola & Record Black Rainstorm (Sep 2023)",
        "category": "Exogenous Severe Weather Shock",
        "metric": "total_vis_arr",
        "metric_label": "Total Daily Visitor Arrivals",
        "window_start": "2023-09-01",
        "window_end": "2023-09-08",
        "pre_start": "2023-06-15",
        "pre_end": "2023-08-31",
        "method_hint": "ucm_counterfactual",
        "narrative": (
            "Back-to-back Super Typhoon Saola (T10) and the September 7-8 historic Black Rainstorm "
            "sharply suppressed both cross-border mobility and local brick-and-mortar footfall."
        ),
    },
]


def _load_daily_rows() -> list[dict[str, object]]:
    """Load mart_daily_ncpi rows from DuckDB if available, else Power BI CSV export."""
    if HAS_SCI_STACK and DUCKDB_PATH.exists():
        con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
        try:
            df = con.execute(
                f"SELECT * FROM mart_daily_ncpi WHERE date >= DATE '{REOPENING_DATE}' ORDER BY date"
            ).fetchdf()
            df["date"] = df["date"].astype(str)
            return df.to_dict(orient="records")
        finally:
            con.close()

    csv_path = PBI_EXPORT_DIR / "fact_daily_border_flow.csv"
    if not csv_path.exists():
        from src.warehouse.sqlite_compat import build_sqlite_warehouse

        conn = build_sqlite_warehouse()
        conn.close()

    rows: list[dict[str, object]] = []
    with csv_path.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["date"] < REOPENING_DATE:
                continue
            rows.append(
                {
                    "date": r["date"],
                    "day_of_week": int(r["day_of_week"]),
                    "is_weekend": int(r["is_weekend"]),
                    "is_hk_long_weekend": int(r["is_hk_long_weekend"]),
                    "is_mainland_golden_week": int(r["is_mainland_golden_week"]),
                    "is_mega_event": int(r["is_mega_event"]),
                    "is_heavy_rain": int(r["is_heavy_rain"]),
                    "typhoon_t8_plus": int(r["typhoon_t8_plus"]),
                    "black_rainstorm": int(r["black_rainstorm"]),
                    "northbound_res_dep": float(r["northbound_res_dep"]),
                    "longhaul_res_dep": float(r["longhaul_res_dep"]),
                    "mainland_vis_arr": float(r["mainland_vis_arr"]),
                    "total_vis_arr": float(r["total_vis_arr"]),
                    "ncpi_raw": float(r["ncpi_raw"]),
                }
            )
    return rows


def _build_design_row(
    r: dict[str, object],
    t_idx: int,
    include_weather: bool = True,
    include_golden_week: bool = True,
) -> list[float]:
    dow = int(r["day_of_week"])
    row = [
        1.0,
        float(t_idx) / 30.0,
        1.0 if dow == 2 else 0.0,
        1.0 if dow == 3 else 0.0,
        1.0 if dow == 4 else 0.0,
        1.0 if dow == 5 else 0.0,
        1.0 if dow == 6 else 0.0,
        1.0 if dow == 7 else 0.0,
        float(r["is_mega_event"]),
    ]
    if include_golden_week:
        row.append(float(r["is_mainland_golden_week"]))
    if include_weather:
        row.extend(
            [
                float(r["is_heavy_rain"]),
                float(r["typhoon_t8_plus"]),
                float(r["black_rainstorm"]),
            ]
        )
    return row


def _estimate_shock_statsmodels(
    subset: list[dict[str, object]],
    spec: dict[str, str],
) -> dict[str, object]:
    """Fit statsmodels UnobservedComponents counterfactual or OLS-HAC ITS break."""
    df = pd.DataFrame(subset)
    df["t_idx"] = np.arange(len(df), dtype=float)
    metric = spec["metric"]
    w_start = spec["window_start"]
    w_end = spec["window_end"]
    is_weather_shock = spec["shock_id"] == "severe_weather_t8_black_rain"

    pre_df = df[df["date"] < w_start].copy()
    post_df = df[(df["date"] >= w_start) & (df["date"] <= w_end)].copy()

    if spec["method_hint"] == "its_policy_break":
        # Interrupted Time Series (level + post-slope break controlling for DOW, Golden Week & weather)
        df["post"] = (df["date"] >= w_start).astype(float)
        t0 = float(df.loc[df["post"] == 1.0, "t_idx"].min())
        df["post_time"] = np.maximum(0.0, df["t_idx"] - t0) * df["post"]
        dow_dummies = pd.get_dummies(df["day_of_week"], prefix="dow", drop_first=True, dtype=float)
        exog = pd.concat(
            [
                pd.DataFrame(
                    {
                        "const": 1.0,
                        "time_trend": df["t_idx"] / 30.0,
                        "post_level": df["post"],
                        "post_slope": df["post_time"] / 30.0,
                        "golden_week": df["is_mainland_golden_week"].astype(float),
                        "heavy_rain": df["is_heavy_rain"].astype(float),
                        "t8_or_black": (
                            (df["typhoon_t8_plus"] + df["black_rainstorm"]) > 0
                        ).astype(float),
                    },
                    index=df.index,
                ),
                dow_dummies,
            ],
            axis=1,
        )
        ols_res = sm.OLS(df[metric].astype(float), exog).fit(cov_type="HAC", cov_kwds={"maxlags": 7})
        cf_exog = exog.copy()
        cf_exog["post_level"] = 0.0
        cf_exog["post_slope"] = 0.0
        cf_pred = ols_res.predict(cf_exog)
        df["counterfactual"] = cf_pred
        se_level = float(ols_res.bse["post_level"])
        p_val = float(ols_res.pvalues["post_level"])
        method_used = "statsmodels_ols_hac_its"
        post_actual = df.loc[df["post"] == 1.0, metric].astype(float).values
        post_cf = df.loc[df["post"] == 1.0, "counterfactual"].astype(float).values
        daily_eff = post_actual - post_cf
        avg_eff = float(np.mean(daily_eff))
        ci_half = 1.645 * max(se_level, float(np.std(daily_eff, ddof=1) / math.sqrt(len(daily_eff))))
    else:
        # Unobserved Components (Local Linear Trend + Weekly Seasonal) trained on pre-shock window
        exog_cols = ["is_mega_event"]
        if not is_weather_shock:
            exog_cols.extend(["is_heavy_rain", "typhoon_t8_plus", "black_rainstorm"])
        pre_exog = pre_df[exog_cols].astype(float).values
        post_exog = post_df[exog_cols].astype(float).values

        ucm = UnobservedComponents(
            pre_df[metric].astype(float).values,
            level="local linear trend",
            seasonal=7,
            exog=pre_exog,
        )
        fit = ucm.fit(disp=False, maxiter=200)
        fc = fit.get_forecast(steps=len(post_df), exog=post_exog)
        cf_mean = np.asarray(fc.predicted_mean, dtype=float)
        cf_se = np.asarray(fc.se_mean, dtype=float)

        df["counterfactual"] = np.concatenate(
            [np.asarray(fit.fittedvalues, dtype=float), cf_mean]
        )
        post_actual = post_df[metric].astype(float).values
        post_cf = cf_mean
        daily_eff = post_actual - post_cf
        avg_eff = float(np.mean(daily_eff))
        se_avg = float(np.sqrt(np.mean(cf_se**2)) / math.sqrt(max(1, len(post_df))))
        ci_half = 1.645 * se_avg
        z_stat = avg_eff / max(1e-6, se_avg)
        p_val = math.erfc(abs(z_stat) / math.sqrt(2.0))
        method_used = "statsmodels_ucm_bsts"

    avg_actual = float(np.mean(post_actual))
    avg_cf = float(np.mean(post_cf))
    cum_eff = float(np.sum(post_actual - post_cf))
    pct_eff = 100.0 * avg_eff / max(1.0, abs(avg_cf))

    series_rows = []
    for _, row in df.tail(min(len(df), 90)).iterrows():
        act = float(row[metric])
        cf = float(row["counterfactual"])
        in_win = w_start <= str(row["date"]) <= w_end
        series_rows.append(
            {
                "date": str(row["date"]),
                "actual": round(act, 1),
                "counterfactual": round(cf, 1),
                "ci_90_low": round(cf - ci_half, 1),
                "ci_90_high": round(cf + ci_half, 1),
                "in_shock_window": int(in_win),
            }
        )

    return {
        "shock_id": spec["shock_id"],
        "title": spec["title"],
        "category": spec["category"],
        "metric": metric,
        "metric_label": spec["metric_label"],
        "window_start": w_start,
        "window_end": w_end,
        "shock_days": int(len(post_actual)),
        "method": method_used,
        "daily_avg_actual": round(avg_actual, 1),
        "daily_avg_counterfactual": round(avg_cf, 1),
        "daily_avg_effect": round(avg_eff, 1),
        "cumulative_effect": round(cum_eff, 1),
        "pct_effect": round(pct_eff, 2),
        "ci_90_low": round(avg_eff - ci_half, 1),
        "ci_90_high": round(avg_eff + ci_half, 1),
        "p_value": round(p_val, 5),
        "narrative": spec["narrative"],
        "daily_series": series_rows,
    }


def _estimate_shock_offline(
    subset: list[dict[str, object]],
    spec: dict[str, str],
) -> dict[str, object]:
    """Pure-Python HAC OLS counterfactual / ITS estimator for offline environments."""
    metric = spec["metric"]
    w_start = spec["window_start"]
    w_end = spec["window_end"]
    include_wx = spec["shock_id"] != "severe_weather_t8_black_rain"
    include_gw = spec["shock_id"] != "mainland_golden_week"

    if spec["method_hint"] == "its_policy_break":
        # Full-window Interrupted Time Series regression with post-policy level shift
        X_all = []
        y_all = []
        for idx, r in enumerate(subset):
            base = _build_design_row(
                r, idx, include_weather=include_wx, include_golden_week=include_gw
            )
            post_flag = 1.0 if str(r["date"]) >= w_start else 0.0
            X_all.append(base + [post_flag])
            y_all.append(float(r[metric]))
        res = fit_ols_hac(X_all, y_all, maxlags=7, ridge_alpha=0.05)
        beta = res["beta"]
        se_post = float(res["se"][-1])
        p_val = float(res["p_values"][-1])
        rmse = float(res["rmse"])

        all_series = []
        post_actuals: list[float] = []
        post_cfs: list[float] = []
        for idx, r in enumerate(subset):
            x_cf = X_all[idx][:-1] + [0.0]
            cf = sum(b * x for b, x in zip(beta, x_cf))
            act = float(r[metric])
            in_win = w_start <= str(r["date"]) <= w_end
            if in_win:
                post_actuals.append(act)
                post_cfs.append(cf)
            all_series.append(
                {
                    "date": str(r["date"]),
                    "actual": round(act, 1),
                    "counterfactual": round(cf, 1),
                    "ci_90_low": round(cf - 1.645 * rmse, 1),
                    "ci_90_high": round(cf + 1.645 * rmse, 1),
                    "in_shock_window": int(in_win),
                }
            )
        effs = [a - c for a, c in zip(post_actuals, post_cfs)]
        avg_act = sum(post_actuals) / len(post_actuals)
        avg_cf = sum(post_cfs) / len(post_cfs)
        avg_eff = sum(effs) / len(effs)
        cum_eff = sum(effs)
        ci_half = 1.645 * max(se_post, rmse / math.sqrt(max(1, len(effs))))
        pct_eff = 100.0 * avg_eff / max(1.0, abs(avg_cf))
    else:
        pre = [r for r in subset if str(r["date"]) < w_start]
        X_pre = [
            _build_design_row(r, i, include_weather=include_wx, include_golden_week=include_gw)
            for i, r in enumerate(pre)
        ]
        y_pre = [float(r[metric]) for r in pre]
        res = fit_ols_hac(X_pre, y_pre, maxlags=7, ridge_alpha=0.1)
        beta = res["beta"]
        rmse = float(res["rmse"])

        all_series = []
        post_actuals = []
        post_cfs = []
        for idx, r in enumerate(subset):
            x_row = _build_design_row(
                r, idx, include_weather=include_wx, include_golden_week=include_gw
            )
            cf = sum(b * x for b, x in zip(beta, x_row))
            act = float(r[metric])
            in_win = w_start <= str(r["date"]) <= w_end
            if in_win:
                post_actuals.append(act)
                post_cfs.append(cf)
            all_series.append(
                {
                    "date": str(r["date"]),
                    "actual": round(act, 1),
                    "counterfactual": round(cf, 1),
                    "ci_90_low": round(cf - 1.645 * rmse, 1),
                    "ci_90_high": round(cf + 1.645 * rmse, 1),
                    "in_shock_window": int(in_win),
                }
            )

        effs = [a - c for a, c in zip(post_actuals, post_cfs)]
        avg_act = sum(post_actuals) / len(post_actuals)
        avg_cf = sum(post_cfs) / len(post_cfs)
        avg_eff = sum(effs) / len(effs)
        cum_eff = sum(effs)
        se_avg = rmse / math.sqrt(max(1, len(effs)))
        ci_half = 1.645 * se_avg
        z_stat = avg_eff / max(1e-6, se_avg)
        p_val = math.erfc(abs(z_stat) / math.sqrt(2.0))
        pct_eff = 100.0 * avg_eff / max(1.0, abs(avg_cf))

    return {
        "shock_id": spec["shock_id"],
        "title": spec["title"],
        "category": spec["category"],
        "metric": metric,
        "metric_label": spec["metric_label"],
        "window_start": w_start,
        "window_end": w_end,
        "shock_days": len(post_actuals),
        "method": "offline_ols_hac_its",
        "daily_avg_actual": round(avg_act, 1),
        "daily_avg_counterfactual": round(avg_cf, 1),
        "daily_avg_effect": round(avg_eff, 1),
        "cumulative_effect": round(cum_eff, 1),
        "pct_effect": round(pct_eff, 2),
        "ci_90_low": round(avg_eff - ci_half, 1),
        "ci_90_high": round(avg_eff + ci_half, 1),
        "p_value": round(p_val, 5),
        "narrative": spec["narrative"],
        "daily_series": all_series[-90:],
    }


def run_daily_causal_shocks(output_dir: Path = MODEL_DIR) -> list[dict[str, object]]:
    """Run all 4 flagship Hong Kong causal shock case studies and save JSON/CSV artifacts."""
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = _load_daily_rows()

    results: list[dict[str, object]] = []
    for spec in SHOCK_CASE_STUDIES:
        subset = [
            r for r in rows if spec["pre_start"] <= str(r["date"]) <= spec["window_end"]
        ]
        if len(subset) < 20:
            continue
        if HAS_SCI_STACK:
            res = _estimate_shock_statsmodels(subset, spec)
        else:
            res = _estimate_shock_offline(subset, spec)
        results.append(res)

    json_path = output_dir / "daily_causal_shocks.json"
    json_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    # Flat summary CSV for Power BI star schema
    PBI_EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    csv_cols = [
        "shock_id",
        "title",
        "category",
        "metric",
        "metric_label",
        "window_start",
        "window_end",
        "shock_days",
        "method",
        "daily_avg_actual",
        "daily_avg_counterfactual",
        "daily_avg_effect",
        "cumulative_effect",
        "pct_effect",
        "ci_90_low",
        "ci_90_high",
        "p_value",
    ]
    for dest in (output_dir / "daily_causal_shocks.csv", PBI_EXPORT_DIR / "fact_causal_shocks.csv"):
        with dest.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=csv_cols)
            writer.writeheader()
            for r in results:
                writer.writerow({k: r[k] for k in csv_cols})

    return results


if __name__ == "__main__":
    shocks = run_daily_causal_shocks()
    for s in shocks:
        print(
            f"[{s['shock_id']}] {s['method']} | daily_effect={s['daily_avg_effect']:+,.1f} "
            f"({s['pct_effect']:+.1f}%, p={s['p_value']:.4f})"
        )
