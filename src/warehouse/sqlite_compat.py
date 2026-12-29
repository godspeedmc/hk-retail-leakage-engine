"""Zero-dependency SQLite verification runner mirroring the DuckDB SQL marts.

Used by `tests/test_offline_core.py` (and offline environments without DuckDB installed)
to execute identical window-function SQL logic against `data/snapshots/` and export
CSV star-schema tables to `exports/powerbi/`.
"""

from __future__ import annotations

import csv
import math
import sqlite3
from pathlib import Path

from src.config import PBI_EXPORT_DIR, REFERENCE_DIR, SNAPSHOT_DIR, ensure_directories

SQLITE_TRANSFORM_SQL = """
DROP TABLE IF EXISTS dim_date;
CREATE TABLE dim_date AS
SELECT
    date,
    year,
    month,
    year_month,
    day_of_week,
    day_name,
    is_weekend,
    is_fri_to_sun,
    is_hk_public_holiday,
    hk_holiday_name,
    hk_holiday_streak_days,
    is_hk_long_weekend,
    is_easter_ching_ming_window,
    is_mainland_golden_week,
    golden_week_name,
    is_mega_event,
    mega_event_name,
    regime,
    is_post_shenzhen_ivs,
    CASE
        WHEN is_mainland_golden_week = 1 THEN 'Mainland Golden Week'
        WHEN is_easter_ching_ming_window = 1 THEN '4-Day Easter / Ching Ming'
        WHEN is_hk_long_weekend = 1 THEN '3-Day HK Long Weekend'
        WHEN is_mega_event = 1 THEN 'Mega-Event Day'
        WHEN is_fri_to_sun = 1 THEN 'Regular Fri-Sun'
        ELSE 'Regular Weekday'
    END AS day_profile
FROM raw_calendar_events;

DROP TABLE IF EXISTS dim_control_point;
CREATE TABLE dim_control_point AS
SELECT DISTINCT
    control_point,
    CASE
        WHEN control_point IN (
            'Lo Wu', 'Lok Ma Chau Spur Line', 'Lok Ma Chau', 'Shenzhen Bay',
            'Express Rail Link West Kowloon', 'Heung Yuen Wai',
            'Hong Kong-Zhuhai-Macao Bridge', 'Man Kam To', 'Sha Tau Kok'
        ) THEN 'land_rail_northbound'
        WHEN control_point IN (
            'Airport', 'Kai Tak Cruise Terminal', 'Macau Ferry Terminal',
            'China Ferry Terminal', 'Harbour Control', 'Tuen Mun Ferry Terminal'
        ) THEN 'air_sea_longhaul'
        ELSE 'other'
    END AS corridor_group,
    CASE
        WHEN control_point IN ('Lo Wu', 'Lok Ma Chau Spur Line') THEN 'Rail'
        WHEN control_point = 'Express Rail Link West Kowloon' THEN 'High-Speed Rail'
        WHEN control_point = 'Hong Kong-Zhuhai-Macao Bridge' THEN 'Bridge'
        WHEN control_point IN ('Shenzhen Bay', 'Heung Yuen Wai', 'Lok Ma Chau', 'Man Kam To', 'Sha Tau Kok') THEN 'Land Road'
        WHEN control_point = 'Airport' THEN 'Air'
        ELSE 'Sea'
    END AS transport_mode
FROM raw_immd_daily;

DROP TABLE IF EXISTS dim_retail_category;
CREATE TABLE dim_retail_category AS
SELECT DISTINCT
    retail_category,
    CASE
        WHEN retail_category IN ('Supermarkets', 'Food, Alcohol & Tobacco') THEN 'Local Necessity & F&B'
        WHEN retail_category IN ('Department Stores', 'Apparel & Footwear', 'Consumer Durables & Electronics') THEN 'Mixed Local / Discretionary'
        WHEN retail_category IN ('Jewellery, Watches & Luxury', 'Medicines & Cosmetics') THEN 'Tourism-Levered'
        ELSE 'Aggregate'
    END AS demand_archetype,
    CASE WHEN retail_category = 'All Retail Outlets' THEN 1 ELSE 0 END AS is_aggregate
FROM raw_csd_retail_monthly;

DROP TABLE IF EXISTS stg_border_daily;
CREATE TABLE stg_border_daily AS
SELECT
    r.date,
    SUBSTR(r.date, 1, 7) AS year_month,
    r.control_point,
    cp.corridor_group,
    cp.transport_mode,
    SUM(CASE WHEN r.direction = 'Arrival' THEN r.hk_residents ELSE 0 END) AS hk_res_arr,
    SUM(CASE WHEN r.direction = 'Departure' THEN r.hk_residents ELSE 0 END) AS hk_res_dep,
    SUM(CASE WHEN r.direction = 'Departure' THEN r.hk_residents ELSE 0 END)
        - SUM(CASE WHEN r.direction = 'Arrival' THEN r.hk_residents ELSE 0 END) AS hk_res_net_outbound,
    SUM(CASE WHEN r.direction = 'Arrival' THEN r.mainland_visitors ELSE 0 END) AS mainland_vis_arr,
    SUM(CASE WHEN r.direction = 'Departure' THEN r.mainland_visitors ELSE 0 END) AS mainland_vis_dep,
    SUM(CASE WHEN r.direction = 'Arrival' THEN r.mainland_visitors ELSE 0 END)
        - SUM(CASE WHEN r.direction = 'Departure' THEN r.mainland_visitors ELSE 0 END) AS mainland_vis_net_inbound,
    SUM(CASE WHEN r.direction = 'Arrival' THEN r.other_visitors ELSE 0 END) AS other_vis_arr,
    SUM(CASE WHEN r.direction = 'Departure' THEN r.other_visitors ELSE 0 END) AS other_vis_dep,
    SUM(CASE WHEN r.direction = 'Arrival' THEN r.other_visitors ELSE 0 END)
        - SUM(CASE WHEN r.direction = 'Departure' THEN r.other_visitors ELSE 0 END) AS other_vis_net_inbound,
    SUM(r.total_passengers) AS total_crossings
FROM raw_immd_daily r
JOIN dim_control_point cp ON r.control_point = cp.control_point
GROUP BY 1, 2, 3, 4, 5;

DROP TABLE IF EXISTS stg_retail_monthly;
CREATE TABLE stg_retail_monthly AS
WITH base AS (
    SELECT
        r.year_month,
        CAST(SUBSTR(r.year_month, 1, 4) AS INTEGER) AS year,
        CAST(SUBSTR(r.year_month, 6, 2) AS INTEGER) AS month,
        r.retail_category,
        c.demand_archetype,
        c.is_aggregate,
        r.sales_value_hkd_m,
        r.value_index,
        r.volume_index,
        CASE
            WHEN r.year_month < '2020-01' THEN 'pre_covid'
            WHEN r.year_month < '2023-02' THEN 'covid_closed'
            ELSE 'post_reopening'
        END AS regime
    FROM raw_csd_retail_monthly r
    JOIN dim_retail_category c ON r.retail_category = c.retail_category
),
precovid_bench AS (
    SELECT
        retail_category,
        month,
        AVG(sales_value_hkd_m) AS precovid_avg_sales_hkd_m,
        AVG(volume_index) AS precovid_avg_volume_index
    FROM base
    WHERE year IN (2018, 2019)
    GROUP BY 1, 2
)
SELECT
    b.year_month,
    b.year,
    b.month,
    b.retail_category,
    b.demand_archetype,
    b.is_aggregate,
    b.regime,
    b.sales_value_hkd_m,
    b.value_index,
    b.volume_index,
    LAG(b.sales_value_hkd_m, 12) OVER (PARTITION BY b.retail_category ORDER BY b.year_month) AS prev_year_sales_hkd_m,
    ROUND(
        100.0 * (b.sales_value_hkd_m - LAG(b.sales_value_hkd_m, 12) OVER (PARTITION BY b.retail_category ORDER BY b.year_month))
        / NULLIF(LAG(b.sales_value_hkd_m, 12) OVER (PARTITION BY b.retail_category ORDER BY b.year_month), 0),
        2
    ) AS yoy_sales_pct,
    ROUND(
        100.0 * (b.volume_index - LAG(b.volume_index, 12) OVER (PARTITION BY b.retail_category ORDER BY b.year_month))
        / NULLIF(LAG(b.volume_index, 12) OVER (PARTITION BY b.retail_category ORDER BY b.year_month), 0),
        2
    ) AS yoy_volume_pct,
    ROUND(p.precovid_avg_sales_hkd_m, 2) AS precovid_avg_sales_hkd_m,
    ROUND(p.precovid_avg_volume_index, 2) AS precovid_avg_volume_index,
    ROUND(b.sales_value_hkd_m / NULLIF(p.precovid_avg_sales_hkd_m, 0), 4) AS precovid_sales_recovery_ratio,
    ROUND(b.volume_index / NULLIF(p.precovid_avg_volume_index, 0), 4) AS precovid_volume_recovery_ratio
FROM base b
LEFT JOIN precovid_bench p
    ON b.retail_category = p.retail_category AND b.month = p.month;

DROP TABLE IF EXISTS mart_daily_ncpi;
CREATE TABLE mart_daily_ncpi AS
WITH daily_agg AS (
    SELECT
        b.date,
        b.year_month,
        SUM(CASE WHEN b.corridor_group = 'land_rail_northbound' THEN b.hk_res_dep ELSE 0 END) AS northbound_res_dep,
        SUM(CASE WHEN b.corridor_group = 'land_rail_northbound' THEN b.hk_res_arr ELSE 0 END) AS northbound_res_arr,
        SUM(CASE WHEN b.corridor_group = 'land_rail_northbound' THEN b.hk_res_net_outbound ELSE 0 END) AS northbound_res_net_out,
        SUM(CASE WHEN b.corridor_group = 'air_sea_longhaul' THEN b.hk_res_dep ELSE 0 END) AS longhaul_res_dep,
        SUM(CASE WHEN b.corridor_group = 'air_sea_longhaul' THEN b.hk_res_arr ELSE 0 END) AS longhaul_res_arr,
        SUM(CASE WHEN b.corridor_group = 'air_sea_longhaul' THEN b.hk_res_net_outbound ELSE 0 END) AS longhaul_res_net_out,
        SUM(b.mainland_vis_arr) AS mainland_vis_arr,
        SUM(b.other_vis_arr) AS other_vis_arr,
        SUM(b.mainland_vis_arr + b.other_vis_arr) AS total_vis_arr,
        SUM(b.mainland_vis_net_inbound + b.other_vis_net_inbound) AS total_vis_net_in,
        SUM(b.total_crossings) AS total_crossings
    FROM stg_border_daily b
    GROUP BY 1, 2
),
enriched AS (
    SELECT
        d.date,
        d.year_month,
        cal.year,
        cal.month,
        cal.day_of_week,
        cal.day_name,
        cal.is_weekend,
        cal.is_fri_to_sun,
        cal.is_hk_public_holiday,
        cal.hk_holiday_name,
        cal.is_hk_long_weekend,
        cal.is_easter_ching_ming_window,
        cal.is_mainland_golden_week,
        cal.golden_week_name,
        cal.is_mega_event,
        cal.mega_event_name,
        cal.regime,
        cal.is_post_shenzhen_ivs,
        cal.day_profile,
        COALESCE(wx.rainfall_mm, 0.0) AS rainfall_mm,
        COALESCE(wx.mean_temp_c, 23.0) AS mean_temp_c,
        COALESCE(wx.is_heavy_rain, 0) AS is_heavy_rain,
        COALESCE(wx.typhoon_t8_plus, 0) AS typhoon_t8_plus,
        COALESCE(wx.black_rainstorm, 0) AS black_rainstorm,
        d.northbound_res_dep,
        d.northbound_res_arr,
        d.northbound_res_net_out,
        d.longhaul_res_dep,
        d.longhaul_res_arr,
        d.longhaul_res_net_out,
        d.mainland_vis_arr,
        d.other_vis_arr,
        d.total_vis_arr,
        d.total_vis_net_in,
        d.total_crossings,
        COALESCE(t.overnight_share, 0.49) AS overnight_share,
        COALESCE(t.sameday_share, 0.51) AS sameday_share,
        ROUND(d.total_vis_arr * COALESCE(t.overnight_share, 0.49), 1) AS est_overnight_vis_arr,
        ROUND(d.total_vis_arr * COALESCE(t.sameday_share, 0.51), 1) AS est_sameday_vis_arr,
        ROUND((1.00 * d.total_vis_arr * COALESCE(t.overnight_share, 0.49)) + (0.28 * d.total_vis_arr * COALESCE(t.sameday_share, 0.51)), 2) AS weighted_inbound_vis,
        ROUND((0.35 * d.northbound_res_dep) + (0.65 * d.longhaul_res_dep), 2) AS weighted_outbound_leakage
    FROM daily_agg d
    JOIN dim_date cal ON d.date = cal.date
    LEFT JOIN raw_hko_weather_daily wx ON d.date = wx.date
    LEFT JOIN raw_csd_tourism_monthly t ON d.year_month = t.year_month
),
with_ncpi AS (
    SELECT
        *,
        ROUND(weighted_inbound_vis - weighted_outbound_leakage, 2) AS ncpi_raw,
        ROUND(weighted_inbound_vis / NULLIF(weighted_outbound_leakage, 0), 4) AS tourism_offset_ratio,
        AVG(CASE WHEN is_fri_to_sun = 0 AND is_hk_public_holiday = 0 THEN northbound_res_dep END) OVER (
            ORDER BY date ROWS BETWEEN 28 PRECEDING AND 1 PRECEDING
        ) AS trailing_28d_weekday_nb_baseline
    FROM enriched
)
SELECT
    *,
    ROUND(
        CASE
            WHEN is_fri_to_sun = 1 OR is_hk_public_holiday = 1
                THEN MAX(0.0, northbound_res_dep - COALESCE(trailing_28d_weekday_nb_baseline, northbound_res_dep))
            ELSE 0.0
        END,
        1
    ) AS weekend_excess_nb_leakage,
    ROUND(AVG(ncpi_raw) OVER (ORDER BY date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2) AS ncpi_7d_ma,
    ROUND(AVG(ncpi_raw) OVER (ORDER BY date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW), 2) AS ncpi_30d_ma,
    ROUND(AVG(northbound_res_dep) OVER (ORDER BY date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1) AS northbound_res_dep_7d_ma,
    ROUND(AVG(total_vis_arr) OVER (ORDER BY date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1) AS total_vis_arr_7d_ma,
    ROUND(SUM(northbound_res_dep) OVER (ORDER BY date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW), 0) AS northbound_res_dep_30d_sum,
    LAG(ncpi_raw, 7) OVER (ORDER BY date) AS ncpi_lag_7d,
    LAG(ncpi_raw, 364) OVER (ORDER BY date) AS ncpi_lag_52w
FROM with_ncpi
ORDER BY date;

DROP TABLE IF EXISTS mart_monthly_retail_panel;
CREATE TABLE mart_monthly_retail_panel AS
WITH monthly_border AS (
    SELECT
        year_month,
        COUNT(*) AS observed_days,
        SUM(northbound_res_dep) AS monthly_nb_res_dep,
        SUM(CASE WHEN is_fri_to_sun = 1 OR is_hk_public_holiday = 1 THEN northbound_res_dep ELSE 0 END) AS monthly_wknd_nb_res_dep,
        SUM(weekend_excess_nb_leakage) AS monthly_excess_wknd_nb_leakage,
        SUM(longhaul_res_dep) AS monthly_lh_res_dep,
        SUM(mainland_vis_arr) AS monthly_ml_vis_arr,
        SUM(other_vis_arr) AS monthly_other_vis_arr,
        SUM(total_vis_arr) AS monthly_total_vis_arr,
        SUM(weighted_inbound_vis) AS monthly_weighted_inbound_vis,
        SUM(weighted_outbound_leakage) AS monthly_weighted_outbound_leakage,
        SUM(ncpi_raw) AS monthly_ncpi_sum,
        AVG(ncpi_raw) AS monthly_ncpi_avg,
        SUM(rainfall_mm) AS monthly_rainfall_mm,
        AVG(mean_temp_c) AS monthly_mean_temp_c,
        SUM(is_heavy_rain) AS heavy_rain_days,
        SUM(typhoon_t8_plus) AS typhoon_t8_days,
        SUM(black_rainstorm) AS black_rain_days,
        SUM(is_hk_long_weekend) AS hk_long_weekend_days,
        SUM(is_mainland_golden_week) AS mainland_golden_week_days,
        SUM(is_mega_event) AS mega_event_days,
        MAX(is_post_shenzhen_ivs) AS is_post_shenzhen_ivs
    FROM mart_daily_ncpi
    GROUP BY 1
)
SELECT
    r.year_month,
    r.year,
    r.month,
    r.retail_category,
    r.demand_archetype,
    r.is_aggregate,
    r.regime,
    r.sales_value_hkd_m,
    r.value_index,
    r.volume_index,
    r.yoy_sales_pct,
    r.yoy_volume_pct,
    r.precovid_avg_sales_hkd_m,
    r.precovid_avg_volume_index,
    r.precovid_sales_recovery_ratio,
    r.precovid_volume_recovery_ratio,
    h.hotel_occupancy_pct,
    t.overnight_share,
    t.avg_length_of_stay_nights,
    b.observed_days,
    b.monthly_nb_res_dep,
    b.monthly_wknd_nb_res_dep,
    b.monthly_excess_wknd_nb_leakage,
    b.monthly_lh_res_dep,
    b.monthly_ml_vis_arr,
    b.monthly_other_vis_arr,
    b.monthly_total_vis_arr,
    ROUND(b.monthly_weighted_inbound_vis, 1) AS monthly_weighted_inbound_vis,
    ROUND(b.monthly_weighted_outbound_leakage, 1) AS monthly_weighted_outbound_leakage,
    ROUND(b.monthly_ncpi_sum, 1) AS monthly_ncpi_sum,
    ROUND(b.monthly_ncpi_avg, 2) AS monthly_ncpi_avg,
    ROUND(b.monthly_weighted_inbound_vis / NULLIF(b.monthly_weighted_outbound_leakage, 0), 4) AS monthly_tourism_offset_ratio,
    ROUND(b.monthly_rainfall_mm, 1) AS monthly_rainfall_mm,
    ROUND(b.monthly_mean_temp_c, 2) AS monthly_mean_temp_c,
    b.heavy_rain_days,
    b.typhoon_t8_days,
    b.black_rain_days,
    ROUND(COALESCE(b.typhoon_t8_days, 0) * 1.4 + COALESCE(b.black_rain_days, 0) * 1.1 + COALESCE(b.heavy_rain_days, 0) * 0.18, 3) AS weather_shock_score,
    b.hk_long_weekend_days,
    b.mainland_golden_week_days,
    b.mega_event_days,
    COALESCE(b.is_post_shenzhen_ivs, CASE WHEN r.year_month >= '2024-12' THEN 1 ELSE 0 END) AS is_post_shenzhen_ivs,
    CASE WHEN r.volume_index > 0 THEN LN(r.volume_index) ELSE NULL END AS ln_volume_index,
    CASE WHEN r.sales_value_hkd_m > 0 THEN LN(r.sales_value_hkd_m) ELSE NULL END AS ln_sales_hkd_m,
    CASE WHEN b.monthly_nb_res_dep > 0 AND b.observed_days > 0 THEN LN(b.monthly_nb_res_dep * 1.0 / b.observed_days) ELSE NULL END AS ln_nb_res_dep,
    CASE WHEN b.monthly_weighted_inbound_vis > 0 AND b.observed_days > 0 THEN LN(b.monthly_weighted_inbound_vis * 1.0 / b.observed_days) ELSE NULL END AS ln_weighted_inbound_vis,
    CASE WHEN b.monthly_lh_res_dep > 0 AND b.observed_days > 0 THEN LN(b.monthly_lh_res_dep * 1.0 / b.observed_days) ELSE NULL END AS ln_lh_res_dep
FROM stg_retail_monthly r
LEFT JOIN monthly_border b ON r.year_month = b.year_month
LEFT JOIN raw_hotel_occupancy_monthly h ON r.year_month = h.year_month
LEFT JOIN raw_csd_tourism_monthly t ON r.year_month = t.year_month
ORDER BY r.retail_category, r.year_month;

DROP TABLE IF EXISTS mart_checkpoint_mix;
CREATE TABLE mart_checkpoint_mix AS
WITH monthly_cp AS (
    SELECT
        b.year_month,
        b.control_point,
        b.corridor_group,
        b.transport_mode,
        SUM(b.hk_res_dep) AS hk_res_dep,
        SUM(CASE WHEN cal.is_fri_to_sun = 1 OR cal.is_hk_public_holiday = 1 THEN b.hk_res_dep ELSE 0 END) AS wknd_hk_res_dep,
        SUM(b.mainland_vis_arr + b.other_vis_arr) AS vis_arr,
        SUM(b.total_crossings) AS total_crossings
    FROM stg_border_daily b
    JOIN dim_date cal ON b.date = cal.date
    GROUP BY 1, 2, 3, 4
),
with_shares AS (
    SELECT
        *,
        ROUND(100.0 * hk_res_dep / NULLIF(SUM(hk_res_dep) OVER (PARTITION BY year_month), 0), 2) AS share_hk_res_dep_pct,
        ROUND(100.0 * vis_arr / NULLIF(SUM(vis_arr) OVER (PARTITION BY year_month), 0), 2) AS share_vis_arr_pct
    FROM monthly_cp
)
SELECT
    *,
    ROUND(share_hk_res_dep_pct - LAG(share_hk_res_dep_pct, 12) OVER (PARTITION BY control_point ORDER BY year_month), 2) AS yoy_res_share_shift_pp
FROM with_shares
ORDER BY year_month, hk_res_dep DESC;
"""


def _load_csv_into_sqlite(
    con: sqlite3.Connection,
    table_name: str,
    csv_path: Path,
    col_types: dict[str, str],
) -> int:
    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames or []
        col_defs = ", ".join(f'"{c}" {col_types.get(c, "TEXT")}' for c in cols)
        con.execute(f"DROP TABLE IF EXISTS {table_name}")
        con.execute(f"CREATE TABLE {table_name} ({col_defs})")
        placeholders = ", ".join("?" for _ in cols)
        batch = []
        for row in reader:
            vals = []
            for c in cols:
                raw = row[c]
                t = col_types.get(c, "TEXT")
                if raw == "" or raw is None:
                    vals.append(None if t != "TEXT" else "")
                elif t == "INTEGER":
                    vals.append(int(float(raw)))
                elif t == "REAL":
                    vals.append(float(raw))
                else:
                    vals.append(raw)
            batch.append(vals)
        con.executemany(f"INSERT INTO {table_name} VALUES ({placeholders})", batch)
        return len(batch)


def build_sqlite_warehouse(
    db_path: Path | str = ":memory:",
    export_csv_dir: Path | None = PBI_EXPORT_DIR,
) -> sqlite3.Connection:
    """Build SQLite analytical marts mirroring DuckDB SQL and optionally export Power BI CSVs."""
    ensure_directories()
    con = sqlite3.connect(str(db_path))
    con.create_function("LN", 1, lambda x: math.log(x) if x and x > 0 else None)

    _load_csv_into_sqlite(
        con,
        "raw_immd_daily",
        SNAPSHOT_DIR / "immd_daily_passenger.csv",
        {
            "hk_residents": "INTEGER",
            "mainland_visitors": "INTEGER",
            "other_visitors": "INTEGER",
            "total_passengers": "INTEGER",
        },
    )
    _load_csv_into_sqlite(
        con,
        "raw_csd_retail_monthly",
        SNAPSHOT_DIR / "csd_retail_monthly.csv",
        {"sales_value_hkd_m": "REAL", "value_index": "REAL", "volume_index": "REAL"},
    )
    _load_csv_into_sqlite(
        con,
        "raw_csd_tourism_monthly",
        SNAPSHOT_DIR / "csd_tourism_monthly.csv",
        {
            "total_visitors": "INTEGER",
            "mainland_visitors": "INTEGER",
            "other_visitors": "INTEGER",
            "overnight_share": "REAL",
            "sameday_share": "REAL",
            "avg_length_of_stay_nights": "REAL",
        },
    )
    _load_csv_into_sqlite(
        con,
        "raw_hotel_occupancy_monthly",
        SNAPSHOT_DIR / "hotel_occupancy_monthly.csv",
        {"hotel_occupancy_pct": "REAL"},
    )
    _load_csv_into_sqlite(
        con,
        "raw_hko_weather_daily",
        SNAPSHOT_DIR / "hko_weather_daily.csv",
        {
            "rainfall_mm": "REAL",
            "mean_temp_c": "REAL",
            "is_heavy_rain": "INTEGER",
            "typhoon_t8_plus": "INTEGER",
            "black_rainstorm": "INTEGER",
        },
    )
    _load_csv_into_sqlite(
        con,
        "raw_calendar_events",
        REFERENCE_DIR / "hk_calendar_events.csv",
        {
            "year": "INTEGER",
            "month": "INTEGER",
            "day_of_week": "INTEGER",
            "is_weekend": "INTEGER",
            "is_fri_to_sun": "INTEGER",
            "is_hk_public_holiday": "INTEGER",
            "hk_holiday_streak_days": "INTEGER",
            "is_hk_long_weekend": "INTEGER",
            "is_easter_ching_ming_window": "INTEGER",
            "is_mainland_golden_week": "INTEGER",
            "is_mega_event": "INTEGER",
            "is_post_shenzhen_ivs": "INTEGER",
        },
    )

    con.executescript(SQLITE_TRANSFORM_SQL)
    con.commit()

    if export_csv_dir is not None:
        export_csv_dir.mkdir(parents=True, exist_ok=True)
        export_map = {
            "dim_date": "dim_date",
            "dim_control_point": "dim_control_point",
            "dim_retail_category": "dim_retail_category",
            "fact_daily_border_flow": "mart_daily_ncpi",
            "fact_monthly_retail_ncpi": "mart_monthly_retail_panel",
            "fact_checkpoint_mix": "mart_checkpoint_mix",
        }
        for out_name, tbl in export_map.items():
            cur = con.execute(f"SELECT * FROM {tbl}")
            headers = [d[0] for d in cur.description]
            with (export_csv_dir / f"{out_name}.csv").open("w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(headers)
                writer.writerows(cur.fetchall())

    return con


if __name__ == "__main__":
    conn = build_sqlite_warehouse()
    for tbl in ("dim_date", "mart_daily_ncpi", "mart_monthly_retail_panel", "mart_checkpoint_mix"):
        cnt = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        print(f"  {tbl:28s}: {cnt:>6,d} rows")
    conn.close()
