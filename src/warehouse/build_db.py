"""Build the DuckDB analytical warehouse from SQL scripts and export Power BI star-schema tables."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import duckdb

from src.config import DUCKDB_PATH, PBI_EXPORT_DIR, ROOT_DIR, SQL_DIR, ensure_directories

SQL_PIPELINE_FILES = (
    "01_load_raw.sql",
    "02_staging_views.sql",
    "03_mart_ncpi_and_leakage.sql",
)

PBI_STAR_TABLES: dict[str, str] = {
    "dim_date": "dim_date",
    "dim_control_point": "dim_control_point",
    "dim_retail_category": "dim_retail_category",
    "fact_daily_border_flow": "mart_daily_ncpi",
    "fact_monthly_retail_ncpi": "mart_monthly_retail_panel",
    "fact_checkpoint_mix": "mart_checkpoint_mix",
}


def run_quality_checks(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Run SQL data quality assertions against built DuckDB marts."""
    counts: dict[str, int] = {}
    for tbl in (
        "dim_date",
        "dim_control_point",
        "dim_retail_category",
        "stg_border_daily",
        "stg_retail_monthly",
        "mart_daily_ncpi",
        "mart_monthly_retail_panel",
        "mart_checkpoint_mix",
    ):
        n = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        if n <= 0:
            raise AssertionError(f"Warehouse table {tbl} is empty!")
        counts[tbl] = int(n)

    null_ncpi = con.execute(
        "SELECT COUNT(*) FROM mart_daily_ncpi WHERE ncpi_raw IS NULL OR date IS NULL"
    ).fetchone()[0]
    if null_ncpi != 0:
        raise AssertionError(f"Found {null_ncpi} NULL ncpi_raw/date rows in mart_daily_ncpi")

    neg_flows = con.execute(
        "SELECT COUNT(*) FROM mart_daily_ncpi WHERE northbound_res_dep < 0 OR total_vis_arr < 0"
    ).fetchone()[0]
    if neg_flows != 0:
        raise AssertionError(f"Found {neg_flows} negative passenger counts in mart_daily_ncpi")

    post_months = con.execute(
        "SELECT COUNT(DISTINCT year_month) FROM mart_monthly_retail_panel WHERE regime = 'post_reopening'"
    ).fetchone()[0]
    if post_months < 12:
        raise AssertionError(f"Expected >=12 post-reopening months, found {post_months}")

    return counts


def export_powerbi_tables(
    con: duckdb.DuckDBPyConnection,
    export_dir: Path = PBI_EXPORT_DIR,
) -> list[Path]:
    """Export star-schema tables as both Parquet (recommended for Power BI) and CSV."""
    export_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    available_tables = {
        r[0]
        for r in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
        ).fetchall()
    }

    export_map = dict(PBI_STAR_TABLES)
    if "mart_causal_shocks" in available_tables:
        export_map["fact_causal_shocks"] = "mart_causal_shocks"
    if "mart_category_elasticity" in available_tables:
        export_map["fact_category_elasticity"] = "mart_category_elasticity"

    for pbi_name, src_table in export_map.items():
        if src_table not in available_tables:
            continue
        pq_path = export_dir / f"{pbi_name}.parquet"
        csv_path = export_dir / f"{pbi_name}.csv"
        con.execute(f"COPY {src_table} TO '{pq_path.as_posix()}' (FORMAT PARQUET)")
        con.execute(f"COPY {src_table} TO '{csv_path.as_posix()}' (HEADER, DELIMITER ',')")
        written.extend([pq_path, csv_path])

    return written


def build_warehouse(
    db_path: Path = DUCKDB_PATH,
    export_only: bool = False,
) -> dict[str, int]:
    """Execute SQL pipeline in DuckDB, validate quality checks, and export Power BI tables."""
    ensure_directories()
    prev_cwd = Path.cwd()
    os.chdir(ROOT_DIR)
    try:
        con = duckdb.connect(str(db_path))
        try:
            if not export_only:
                for sql_file in SQL_PIPELINE_FILES:
                    sql_text = (SQL_DIR / sql_file).read_text(encoding="utf-8")
                    con.execute(sql_text)
            counts = run_quality_checks(con)
            exported = export_powerbi_tables(con)
            print(f"DuckDB warehouse ready at {db_path} ({len(exported)} Power BI files exported).")
            return counts
        finally:
            con.close()
    finally:
        os.chdir(prev_cwd)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build DuckDB warehouse and export Power BI tables.")
    parser.add_argument(
        "--export-only",
        action="store_true",
        help="Skip SQL rebuild and only re-export existing DuckDB marts to Power BI files.",
    )
    args = parser.parse_args()
    counts = build_warehouse(export_only=args.export_only)
    for tbl, n in counts.items():
        print(f"  {tbl:28s}: {n:>7,d} rows")


if __name__ == "__main__":
    main()
