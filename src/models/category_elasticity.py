"""Monthly Retail Category Leakage & Tourism Elasticity Engine.

Estimates post-reopening (2023-03 onward) log-log category elasticities across Hong Kong
C&SD retail outlet types using:
  1. OLS with Newey-West HAC standard errors (inference: 90% CIs, p-values, R^2).
  2. TimeSeriesSplit cross-validated Ridge regression (out-of-sample predictive stability).
"""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

from src.config import DUCKDB_PATH, MODEL_DIR, PBI_EXPORT_DIR, RETAIL_CATEGORIES
from src.models.offline_math import fit_ols_hac

try:
    import duckdb
    import numpy as np
    import pandas as pd
    import statsmodels.api as sm
    from sklearn.linear_model import RidgeCV
    from sklearn.model_selection import TimeSeriesSplit
    from sklearn.preprocessing import StandardScaler

    HAS_SCI_STACK = True
except ImportError:
    HAS_SCI_STACK = False

FEATURE_NAMES = (
    "intercept",
    "ln_nb_res_dep",
    "ln_weighted_inbound_vis",
    "ln_lh_res_dep",
    "weather_shock_score",
    "is_jan_peak",
    "is_feb_peak",
    "is_summer_dip",
    "is_nov_peak",
    "is_dec_peak",
)


def _load_monthly_panel() -> list[dict[str, object]]:
    if HAS_SCI_STACK and DUCKDB_PATH.exists():
        con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
        try:
            df = con.execute(
                """
                SELECT *
                FROM mart_monthly_retail_panel
                WHERE regime = 'post_reopening'
                  AND year_month >= '2023-03'
                  AND ln_volume_index IS NOT NULL
                  AND ln_nb_res_dep IS NOT NULL
                ORDER BY retail_category, year_month
                """
            ).fetchdf()
            return df.to_dict(orient="records")
        finally:
            con.close()

    csv_path = PBI_EXPORT_DIR / "fact_monthly_retail_ncpi.csv"
    if not csv_path.exists():
        from src.warehouse.sqlite_compat import build_sqlite_warehouse

        conn = build_sqlite_warehouse()
        conn.close()

    rows: list[dict[str, object]] = []
    with csv_path.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["regime"] != "post_reopening" or r["year_month"] < "2023-03":
                continue
            if not r["ln_volume_index"] or not r["ln_nb_res_dep"]:
                continue
            rows.append(
                {
                    "year_month": r["year_month"],
                    "month": int(r["month"]),
                    "retail_category": r["retail_category"],
                    "demand_archetype": r["demand_archetype"],
                    "sales_value_hkd_m": float(r["sales_value_hkd_m"]),
                    "volume_index": float(r["volume_index"]),
                    "precovid_volume_recovery_ratio": float(
                        r["precovid_volume_recovery_ratio"] or 1.0
                    ),
                    "weather_shock_score": float(r["weather_shock_score"] or 0.0),
                    "ln_volume_index": float(r["ln_volume_index"]),
                    "ln_nb_res_dep": float(r["ln_nb_res_dep"]),
                    "ln_weighted_inbound_vis": float(r["ln_weighted_inbound_vis"]),
                    "ln_lh_res_dep": float(r["ln_lh_res_dep"]),
                }
            )
    return rows


def _design_matrix(cat_rows: list[dict[str, object]]) -> tuple[list[list[float]], list[float]]:
    X: list[list[float]] = []
    y: list[float] = []
    for r in cat_rows:
        mo = int(r["month"])
        X.append(
            [
                1.0,
                float(r["ln_nb_res_dep"]),
                float(r["ln_weighted_inbound_vis"]),
                float(r["ln_lh_res_dep"]),
                float(r["weather_shock_score"]),
                1.0 if mo == 1 else 0.0,
                1.0 if mo == 2 else 0.0,
                1.0 if mo in (6, 7) else 0.0,
                1.0 if mo == 11 else 0.0,
                1.0 if mo == 12 else 0.0,
            ]
        )
        y.append(float(r["ln_volume_index"]))
    return X, y


def _fit_category_sci(cat: str, cat_rows: list[dict[str, object]]) -> dict[str, object]:
    X_list, y_list = _design_matrix(cat_rows)
    X_df = pd.DataFrame(X_list, columns=list(FEATURE_NAMES))
    y_arr = np.asarray(y_list, dtype=float)

    ols_res = sm.OLS(y_arr, X_df).fit(cov_type="HAC", cov_kwds={"maxlags": 2})

    # TimeSeriesSplit RidgeCV for out-of-sample stability check
    X_feat = X_df.drop(columns=["intercept"]).values
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_feat)
    n_splits = min(4, max(2, len(y_arr) // 10))
    tscv = TimeSeriesSplit(n_splits=n_splits)
    ridge = RidgeCV(alphas=np.logspace(-2, 2, 25), cv=tscv)
    ridge.fit(X_scaled, y_arr)
    ridge_coefs = ridge.coef_ / np.where(scaler.scale_ > 0, scaler.scale_, 1.0)
    ridge_pred = ridge.predict(X_scaled)
    ridge_rmse = float(np.sqrt(np.mean((y_arr - ridge_pred) ** 2)))

    # Out-of-sample walk-forward RMSE
    oos_sq_errs = []
    for tr_idx, te_idx in tscv.split(X_feat):
        sc = StandardScaler()
        x_tr = sc.fit_transform(X_feat[tr_idx])
        x_te = sc.transform(X_feat[te_idx])
        mdl = RidgeCV(alphas=np.logspace(-2, 2, 15))
        mdl.fit(x_tr, y_arr[tr_idx])
        preds = mdl.predict(x_te)
        oos_sq_errs.extend((y_arr[te_idx] - preds) ** 2)
    oos_rmse = float(np.sqrt(np.mean(oos_sq_errs))) if oos_sq_errs else ridge_rmse

    b_nb = float(ols_res.params["ln_nb_res_dep"])
    se_nb = float(ols_res.bse["ln_nb_res_dep"])
    b_vis = float(ols_res.params["ln_weighted_inbound_vis"])
    se_vis = float(ols_res.bse["ln_weighted_inbound_vis"])
    b_lh = float(ols_res.params["ln_lh_res_dep"])
    se_lh = float(ols_res.bse["ln_lh_res_dep"])
    b_wx = float(ols_res.params["weather_shock_score"])
    se_wx = float(ols_res.bse["weather_shock_score"])

    avg_sales = float(np.mean([float(r["sales_value_hkd_m"]) for r in cat_rows]))
    avg_rec = float(np.mean([float(r["precovid_volume_recovery_ratio"]) for r in cat_rows]))

    return {
        "retail_category": cat,
        "demand_archetype": str(cat_rows[0]["demand_archetype"]),
        "method": "statsmodels_hac_ols_and_ridge_cv",
        "n_months": len(cat_rows),
        "avg_monthly_sales_hkd_m": round(avg_sales, 1),
        "precovid_recovery_ratio": round(avg_rec, 3),
        "nb_leakage_elasticity": round(b_nb, 4),
        "nb_leakage_se": round(se_nb, 4),
        "nb_leakage_p_value": round(float(ols_res.pvalues["ln_nb_res_dep"]), 5),
        "nb_leakage_ci90_low": round(b_nb - 1.645 * se_nb, 4),
        "nb_leakage_ci90_high": round(b_nb + 1.645 * se_nb, 4),
        "inbound_vis_elasticity": round(b_vis, 4),
        "inbound_vis_se": round(se_vis, 4),
        "inbound_vis_p_value": round(float(ols_res.pvalues["ln_weighted_inbound_vis"]), 5),
        "inbound_vis_ci90_low": round(b_vis - 1.645 * se_vis, 4),
        "inbound_vis_ci90_high": round(b_vis + 1.645 * se_vis, 4),
        "longhaul_elasticity": round(b_lh, 4),
        "longhaul_se": round(se_lh, 4),
        "weather_shock_elasticity": round(b_wx, 4),
        "weather_shock_se": round(se_wx, 4),
        "ridge_nb_elasticity": round(float(ridge_coefs[0]), 4),
        "ridge_vis_elasticity": round(float(ridge_coefs[1]), 4),
        "r2": round(float(ols_res.rsquared), 4),
        "adj_r2": round(float(ols_res.rsquared_adj), 4),
        "oos_cv_rmse": round(oos_rmse, 4),
    }


def _fit_category_offline(cat: str, cat_rows: list[dict[str, object]]) -> dict[str, object]:
    X_list, y_list = _design_matrix(cat_rows)
    ols = fit_ols_hac(X_list, y_list, maxlags=2, ridge_alpha=0.0)
    ridge = fit_ols_hac(X_list, y_list, maxlags=2, ridge_alpha=0.25)

    beta = ols["beta"]
    se = ols["se"]
    pvals = ols["p_values"]
    r_beta = ridge["beta"]

    avg_sales = sum(float(r["sales_value_hkd_m"]) for r in cat_rows) / len(cat_rows)
    avg_rec = sum(float(r["precovid_volume_recovery_ratio"]) for r in cat_rows) / len(cat_rows)

    return {
        "retail_category": cat,
        "demand_archetype": str(cat_rows[0]["demand_archetype"]),
        "method": "offline_hac_ols_and_ridge",
        "n_months": len(cat_rows),
        "avg_monthly_sales_hkd_m": round(avg_sales, 1),
        "precovid_recovery_ratio": round(avg_rec, 3),
        "nb_leakage_elasticity": round(float(beta[1]), 4),
        "nb_leakage_se": round(float(se[1]), 4),
        "nb_leakage_p_value": round(float(pvals[1]), 5),
        "nb_leakage_ci90_low": round(float(beta[1] - 1.645 * se[1]), 4),
        "nb_leakage_ci90_high": round(float(beta[1] + 1.645 * se[1]), 4),
        "inbound_vis_elasticity": round(float(beta[2]), 4),
        "inbound_vis_se": round(float(se[2]), 4),
        "inbound_vis_p_value": round(float(pvals[2]), 5),
        "inbound_vis_ci90_low": round(float(beta[2] - 1.645 * se[2]), 4),
        "inbound_vis_ci90_high": round(float(beta[2] + 1.645 * se[2]), 4),
        "longhaul_elasticity": round(float(beta[3]), 4),
        "longhaul_se": round(float(se[3]), 4),
        "weather_shock_elasticity": round(float(beta[4]), 4),
        "weather_shock_se": round(float(se[4]), 4),
        "ridge_nb_elasticity": round(float(r_beta[1]), 4),
        "ridge_vis_elasticity": round(float(r_beta[2]), 4),
        "r2": round(float(ols["r2"]), 4),
        "adj_r2": round(float(ols["adj_r2"]), 4),
        "oos_cv_rmse": round(float(ridge["rmse"]), 4),
    }


def run_category_elasticity(output_dir: Path = MODEL_DIR) -> list[dict[str, object]]:
    """Estimate retail leakage & tourism elasticities for all canonical C&SD outlet categories."""
    output_dir.mkdir(parents=True, exist_ok=True)
    panel = _load_monthly_panel()
    by_cat: dict[str, list[dict[str, object]]] = defaultdict(list)
    for r in panel:
        by_cat[str(r["retail_category"])].append(r)

    ordered_cats = list(RETAIL_CATEGORIES) + ["All Retail Outlets"]
    results: list[dict[str, object]] = []
    for cat in ordered_cats:
        cat_rows = by_cat.get(cat, [])
        if len(cat_rows) < 12:
            continue
        if HAS_SCI_STACK:
            res = _fit_category_sci(cat, cat_rows)
        else:
            res = _fit_category_offline(cat, cat_rows)
        results.append(res)

    # Sort non-aggregate categories by northbound leakage exposure (most negative first)
    non_agg = sorted(
        [r for r in results if r["retail_category"] != "All Retail Outlets"],
        key=lambda x: float(x["nb_leakage_elasticity"]),
    )
    agg = [r for r in results if r["retail_category"] == "All Retail Outlets"]
    ordered_results = non_agg + agg

    (output_dir / "category_elasticities.json").write_text(
        json.dumps(ordered_results, indent=2), encoding="utf-8"
    )

    PBI_EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    cols = list(ordered_results[0].keys()) if ordered_results else []
    for dest in (
        output_dir / "category_elasticities.csv",
        PBI_EXPORT_DIR / "fact_category_elasticity.csv",
    ):
        with dest.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=cols)
            writer.writeheader()
            writer.writerows(ordered_results)

    return ordered_results


if __name__ == "__main__":
    elasts = run_category_elasticity()
    for e in elasts:
        print(
            f"{e['retail_category']:34s} | NB_elast={e['nb_leakage_elasticity']:+.3f} "
            f"| Vis_elast={e['inbound_vis_elasticity']:+.3f} | R2={e['r2']:.3f}"
        )
