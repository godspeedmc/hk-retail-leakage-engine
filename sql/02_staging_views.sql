-- Step 2: Build conformed dimensions and normalized staging views.

CREATE OR REPLACE TABLE dim_date AS
SELECT
    c.date,
    c.year,
    c.month,
    c.year_month,
    c.day_of_week,
    c.day_name,
    c.is_weekend,
    c.is_fri_to_sun,
    c.is_hk_public_holiday,
    c.hk_holiday_name,
    c.hk_holiday_streak_days,
    c.is_hk_long_weekend,
    c.is_easter_ching_ming_window,
    c.is_mainland_golden_week,
    c.golden_week_name,
    c.is_mega_event,
    c.mega_event_name,
    c.regime,
    c.is_post_shenzhen_ivs,
    CASE
        WHEN c.is_mainland_golden_week = 1 THEN 'Mainland Golden Week'
        WHEN c.is_easter_ching_ming_window = 1 THEN '4-Day Easter / Ching Ming'
        WHEN c.is_hk_long_weekend = 1 THEN '3-Day HK Long Weekend'
        WHEN c.is_mega_event = 1 THEN 'Mega-Event Day'
        WHEN c.is_fri_to_sun = 1 THEN 'Regular Fri-Sun'
        ELSE 'Regular Weekday'
    END AS day_profile
FROM raw_calendar_events c;

CREATE OR REPLACE TABLE dim_control_point AS
SELECT DISTINCT
    control_point,
    CASE
        WHEN control_point IN (
            'Lo Wu',
            'Lok Ma Chau Spur Line',
            'Lok Ma Chau',
            'Shenzhen Bay',
            'Express Rail Link West Kowloon',
            'Heung Yuen Wai',
            'Hong Kong-Zhuhai-Macao Bridge',
            'Man Kam To',
            'Sha Tau Kok'
        ) THEN 'land_rail_northbound'
        WHEN control_point IN (
            'Airport',
            'Kai Tak Cruise Terminal',
            'Macau Ferry Terminal',
            'China Ferry Terminal',
            'Harbour Control',
            'Tuen Mun Ferry Terminal'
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

CREATE OR REPLACE TABLE dim_retail_category AS
SELECT
    retail_category,
    CASE
        WHEN retail_category IN ('Supermarkets', 'Food, Alcohol & Tobacco') THEN 'Local Necessity & F&B'
        WHEN retail_category IN ('Department Stores', 'Apparel & Footwear', 'Consumer Durables & Electronics') THEN 'Mixed Local / Discretionary'
        WHEN retail_category IN ('Jewellery, Watches & Luxury', 'Medicines & Cosmetics') THEN 'Tourism-Levered'
        ELSE 'Aggregate'
    END AS demand_archetype,
    CASE WHEN retail_category = 'All Retail Outlets' THEN 1 ELSE 0 END AS is_aggregate
FROM (
    SELECT DISTINCT retail_category FROM raw_csd_retail_monthly
);

-- Pivot daily ImmD arrivals and departures by (date, control_point)
CREATE OR REPLACE TABLE stg_border_daily AS
SELECT
    r.date,
    strftime(r.date, '%Y-%m') AS year_month,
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
JOIN dim_control_point cp
    ON r.control_point = cp.control_point
GROUP BY 1, 2, 3, 4, 5;

-- Monthly C&SD retail enriched with 2018-2019 pre-COVID same-month benchmark & YoY %
CREATE OR REPLACE TABLE stg_retail_monthly AS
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
    JOIN dim_retail_category c
        ON r.retail_category = c.retail_category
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
    LAG(b.sales_value_hkd_m, 12) OVER (
        PARTITION BY b.retail_category ORDER BY b.year_month
    ) AS prev_year_sales_hkd_m,
    ROUND(
        100.0 * (b.sales_value_hkd_m - LAG(b.sales_value_hkd_m, 12) OVER (
            PARTITION BY b.retail_category ORDER BY b.year_month
        )) / NULLIF(LAG(b.sales_value_hkd_m, 12) OVER (
            PARTITION BY b.retail_category ORDER BY b.year_month
        ), 0),
        2
    ) AS yoy_sales_pct,
    ROUND(
        100.0 * (b.volume_index - LAG(b.volume_index, 12) OVER (
            PARTITION BY b.retail_category ORDER BY b.year_month
        )) / NULLIF(LAG(b.volume_index, 12) OVER (
            PARTITION BY b.retail_category ORDER BY b.year_month
        ), 0),
        2
    ) AS yoy_volume_pct,
    ROUND(p.precovid_avg_sales_hkd_m, 2) AS precovid_avg_sales_hkd_m,
    ROUND(p.precovid_avg_volume_index, 2) AS precovid_avg_volume_index,
    ROUND(b.sales_value_hkd_m / NULLIF(p.precovid_avg_sales_hkd_m, 0), 4) AS precovid_sales_recovery_ratio,
    ROUND(b.volume_index / NULLIF(p.precovid_avg_volume_index, 0), 4) AS precovid_volume_recovery_ratio
FROM base b
LEFT JOIN precovid_bench p
    ON b.retail_category = p.retail_category
    AND b.month = p.month;
