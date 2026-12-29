"""Full-stack pytest integration tests for DuckDB, statsmodels, scikit-learn, and Streamlit."""

from __future__ import annotations

import importlib
from pathlib import Path

import duckdb
import pytest

from src.config import DUCKDB_PATH, MODEL_DIR, PBI_EXPORT_DIR
from src.models.run_models import run_all_models
from src.warehouse.build_db import build_warehouse


@pytest.fixture(scope="module")
def built_pipeline() -> dict[str, int]:
    counts = build_warehouse(db_path=DUCKDB_PATH)
    run_all_models()
    return counts


def test_duckdb_warehouse_tables_and_window_metrics(built_pipeline: dict[str, int]) -> None:
    assert built_pipeline["mart_daily_ncpi"] >= 1500
    assert built_pipeline["mart_monthly_retail_panel"] >= 500
    assert built_pipeline["mart_checkpoint_mix"] >= 500

    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    try:
        z_stats = con.execute(
            """
            SELECT COUNT(*), AVG(ncpi_zscore), MAX(ncpi_30d_ma)
            FROM mart_daily_ncpi
            WHERE regime = 'post_reopening' AND ncpi_zscore IS NOT NULL
            """
        ).fetchone()
        assert z_stats[0] > 1000
        assert abs(z_stats[1]) < 1.5
        assert z_stats[2] is not None

        # Verify model tables synced into DuckDB
        assert con.execute("SELECT COUNT(*) FROM mart_causal_shocks").fetchone()[0] == 4
        assert con.execute("SELECT COUNT(*) FROM mart_category_elasticity").fetchone()[0] == 8
    finally:
        con.close()


def test_statsmodels_and_ridge_methods_used(built_pipeline: dict[str, int]) -> None:
    import json

    shocks = json.loads((MODEL_DIR / "daily_causal_shocks.json").read_text(encoding="utf-8"))
    elasts = json.loads((MODEL_DIR / "category_elasticities.json").read_text(encoding="utf-8"))

    assert len(shocks) == 4
    assert all(s["method"].startswith("statsmodels_") for s in shocks)

    assert len(elasts) == 8
    assert all(e["method"] == "statsmodels_hac_ols_and_ridge_cv" for e in elasts)
    assert all(0.0 < e["oos_cv_rmse"] < 0.25 for e in elasts)


def test_powerbi_parquet_exports_exist(built_pipeline: dict[str, int]) -> None:
    expected_parquets = (
        "dim_date.parquet",
        "dim_control_point.parquet",
        "dim_retail_category.parquet",
        "fact_daily_border_flow.parquet",
        "fact_monthly_retail_ncpi.parquet",
        "fact_checkpoint_mix.parquet",
        "fact_causal_shocks.parquet",
        "fact_category_elasticity.parquet",
    )
    for fname in expected_parquets:
        p = PBI_EXPORT_DIR / fname
        assert p.exists() and p.stat().st_size > 100, f"Invalid Parquet export: {p}"


def test_streamlit_app_imports_cleanly(built_pipeline: dict[str, int]) -> None:
    mod = importlib.import_module("app.streamlit_app")
    assert hasattr(mod, "main")
    assert hasattr(mod, "render_simulator")
