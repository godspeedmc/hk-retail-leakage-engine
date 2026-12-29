"""Run all causal shock & elasticity models, persist artifacts, and sync into DuckDB / Power BI."""

from __future__ import annotations

from src.config import DUCKDB_PATH, MODEL_DIR, PBI_EXPORT_DIR
from src.models.category_elasticity import run_category_elasticity
from src.models.daily_causal_shocks import run_daily_causal_shocks


def run_all_models() -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    shocks = run_daily_causal_shocks(output_dir=MODEL_DIR)
    elasticities = run_category_elasticity(output_dir=MODEL_DIR)

    # Sync model outputs back into DuckDB & Parquet Power BI exports if DuckDB is installed
    try:
        import duckdb

        if DUCKDB_PATH.exists():
            con = duckdb.connect(str(DUCKDB_PATH))
            try:
                shocks_csv = (MODEL_DIR / "daily_causal_shocks.csv").as_posix()
                elasts_csv = (MODEL_DIR / "category_elasticities.csv").as_posix()
                con.execute(
                    f"CREATE OR REPLACE TABLE mart_causal_shocks AS "
                    f"SELECT * FROM read_csv_auto('{shocks_csv}', header = TRUE)"
                )
                con.execute(
                    f"CREATE OR REPLACE TABLE mart_category_elasticity AS "
                    f"SELECT * FROM read_csv_auto('{elasts_csv}', header = TRUE)"
                )
                con.execute(
                    f"COPY mart_causal_shocks TO '{(PBI_EXPORT_DIR / 'fact_causal_shocks.parquet').as_posix()}' (FORMAT PARQUET)"
                )
                con.execute(
                    f"COPY mart_category_elasticity TO '{(PBI_EXPORT_DIR / 'fact_category_elasticity.parquet').as_posix()}' (FORMAT PARQUET)"
                )
            finally:
                con.close()
    except ImportError:
        pass

    print(
        f"Models complete: {len(shocks)} causal shock studies, "
        f"{len(elasticities)} retail category elasticity models."
    )
    return shocks, elasticities


if __name__ == "__main__":
    run_all_models()
