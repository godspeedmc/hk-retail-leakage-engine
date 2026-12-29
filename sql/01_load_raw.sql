-- Step 1: Load raw snapshot and reference CSVs into DuckDB tables.
-- Paths are resolved relative to the repository root when executed via src/warehouse/build_db.py.

CREATE OR REPLACE TABLE raw_immd_daily AS
SELECT
    CAST(date AS DATE) AS date,
    TRIM(control_point) AS control_point,
    TRIM(direction) AS direction,
    CAST(hk_residents AS BIGINT) AS hk_residents,
    CAST(mainland_visitors AS BIGINT) AS mainland_visitors,
    CAST(other_visitors AS BIGINT) AS other_visitors,
    CAST(total_passengers AS BIGINT) AS total_passengers
FROM read_csv_auto('data/snapshots/immd_daily_passenger.csv', header = TRUE);

CREATE OR REPLACE TABLE raw_csd_retail_monthly AS
SELECT
    TRIM(year_month) AS year_month,
    TRIM(retail_category) AS retail_category,
    CAST(sales_value_hkd_m AS DOUBLE) AS sales_value_hkd_m,
    CAST(value_index AS DOUBLE) AS value_index,
    CAST(volume_index AS DOUBLE) AS volume_index
FROM read_csv_auto('data/snapshots/csd_retail_monthly.csv', header = TRUE);

CREATE OR REPLACE TABLE raw_csd_tourism_monthly AS
SELECT
    TRIM(year_month) AS year_month,
    CAST(total_visitors AS BIGINT) AS total_visitors,
    CAST(mainland_visitors AS BIGINT) AS mainland_visitors,
    CAST(other_visitors AS BIGINT) AS other_visitors,
    CAST(overnight_share AS DOUBLE) AS overnight_share,
    CAST(sameday_share AS DOUBLE) AS sameday_share,
    CAST(avg_length_of_stay_nights AS DOUBLE) AS avg_length_of_stay_nights
FROM read_csv_auto('data/snapshots/csd_tourism_monthly.csv', header = TRUE);

CREATE OR REPLACE TABLE raw_hotel_occupancy_monthly AS
SELECT
    TRIM(year_month) AS year_month,
    CAST(hotel_occupancy_pct AS DOUBLE) AS hotel_occupancy_pct
FROM read_csv_auto('data/snapshots/hotel_occupancy_monthly.csv', header = TRUE);

CREATE OR REPLACE TABLE raw_hko_weather_daily AS
SELECT
    CAST(date AS DATE) AS date,
    CAST(rainfall_mm AS DOUBLE) AS rainfall_mm,
    CAST(mean_temp_c AS DOUBLE) AS mean_temp_c,
    CAST(is_heavy_rain AS INTEGER) AS is_heavy_rain,
    CAST(typhoon_t8_plus AS INTEGER) AS typhoon_t8_plus,
    CAST(black_rainstorm AS INTEGER) AS black_rainstorm
FROM read_csv_auto('data/snapshots/hko_weather_daily.csv', header = TRUE);

CREATE OR REPLACE TABLE raw_calendar_events AS
SELECT
    CAST(date AS DATE) AS date,
    CAST(year AS INTEGER) AS year,
    CAST(month AS INTEGER) AS month,
    TRIM(year_month) AS year_month,
    CAST(day_of_week AS INTEGER) AS day_of_week,
    TRIM(day_name) AS day_name,
    CAST(is_weekend AS INTEGER) AS is_weekend,
    CAST(is_fri_to_sun AS INTEGER) AS is_fri_to_sun,
    CAST(is_hk_public_holiday AS INTEGER) AS is_hk_public_holiday,
    COALESCE(TRIM(hk_holiday_name), '') AS hk_holiday_name,
    CAST(hk_holiday_streak_days AS INTEGER) AS hk_holiday_streak_days,
    CAST(is_hk_long_weekend AS INTEGER) AS is_hk_long_weekend,
    CAST(is_easter_ching_ming_window AS INTEGER) AS is_easter_ching_ming_window,
    CAST(is_mainland_golden_week AS INTEGER) AS is_mainland_golden_week,
    COALESCE(TRIM(golden_week_name), '') AS golden_week_name,
    CAST(is_mega_event AS INTEGER) AS is_mega_event,
    COALESCE(TRIM(mega_event_name), '') AS mega_event_name,
    TRIM(regime) AS regime,
    CAST(is_post_shenzhen_ivs AS INTEGER) AS is_post_shenzhen_ivs
FROM read_csv_auto('data/reference/hk_calendar_events.csv', header = TRUE);

CREATE OR REPLACE TABLE raw_severe_weather AS
SELECT
    CAST(date AS DATE) AS date,
    CAST(typhoon_t8_plus AS INTEGER) AS typhoon_t8_plus,
    CAST(black_rainstorm AS INTEGER) AS black_rainstorm,
    TRIM(event_name) AS event_name
FROM read_csv_auto('data/reference/hko_severe_weather_signals.csv', header = TRUE);
