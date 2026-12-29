# Power BI Semantic Model & Setup Guide

This export pack provides a clean **Star Schema** generated directly from the DuckDB analytical warehouse (`exports/powerbi/`). When you run `make all`, both `.parquet` (recommended for Power BI Desktop) and `.csv` versions are emitted.

## Star Schema Data Model

```mermaid
erDiagram
    dim_date ||--o{ fact_daily_border_flow : "date (1:1)"
    dim_date ||--o{ fact_monthly_retail_ncpi : "year_month (1:M)"
    dim_date ||--o{ fact_checkpoint_mix : "year_month (1:M)"
    dim_control_point ||--o{ fact_checkpoint_mix : "control_point (1:M)"
    dim_retail_category ||--o{ fact_monthly_retail_ncpi : "retail_category (1:M)"
    dim_retail_category ||--o{ fact_category_elasticity : "retail_category (1:1)"

    dim_date {
        date date PK
        string year_month
        string day_profile
        int is_hk_long_weekend
        int is_mainland_golden_week
        int is_mega_event
        string regime
    }
    dim_control_point {
        string control_point PK
        string corridor_group
        string transport_mode
    }
    dim_retail_category {
        string retail_category PK
        string demand_archetype
        int is_aggregate
    }
    fact_daily_border_flow {
        date date FK
        bigint northbound_res_dep
        bigint longhaul_res_dep
        bigint total_vis_arr
        double weighted_inbound_vis
        double weighted_outbound_leakage
        double ncpi_raw
        double ncpi_7d_ma
        double ncpi_30d_ma
    }
    fact_monthly_retail_ncpi {
        string year_month FK
        string retail_category FK
        double sales_value_hkd_m
        double volume_index
        double precovid_sales_recovery_ratio
        double hotel_occupancy_pct
        double monthly_ncpi_sum
    }
    fact_category_elasticity {
        string retail_category FK
        double nb_leakage_elasticity
        double inbound_vis_elasticity
        double r2
    }
    fact_causal_shocks {
        string shock_id PK
        string title
        double daily_avg_effect
        double cumulative_effect
        double p_value
    }
```

## Quick Import Steps (Power BI Desktop)

1. Open Power BI Desktop -> **Get Data -> Parquet** (or **Text/CSV**) and load all files from `exports/powerbi/`:
   - `dim_date`
   - `dim_control_point`
   - `dim_retail_category`
   - `fact_daily_border_flow`
   - `fact_monthly_retail_ncpi`
   - `fact_checkpoint_mix`
   - `fact_category_elasticity`
   - `fact_causal_shocks`
2. In **Model View**, mark `dim_date` as the official Date Table on column `date`.
3. Verify relationships:
   - `dim_date[date]` -> `fact_daily_border_flow[date]` (Single, One-to-One)
   - `dim_retail_category[retail_category]` -> `fact_monthly_retail_ncpi[retail_category]` (Single, One-to-Many)
   - `dim_retail_category[retail_category]` -> `fact_category_elasticity[retail_category]` (Single, One-to-One)
   - `dim_control_point[control_point]` -> `fact_checkpoint_mix[control_point]` (Single, One-to-Many)
   - For monthly facts (`fact_monthly_retail_ncpi`, `fact_checkpoint_mix`), add a bridge column `month_start_date = DATE(LEFT([year_month],4), RIGHT([year_month],2), 1)` and relate to `dim_date[date]`.
4. Create a blank table named `_Measures` and copy the DAX definitions from [`measures.dax`](./measures.dax).

## Recommended Report Pages

| Page | Visuals | Primary Tables |
| :--- | :--- | :--- |
| **1. Executive Overview** | KPI Cards (`NCPI`, `Tourism Offset Ratio`, `Pre-COVID Sales Recovery %`), Line Chart (Actual vs. 2018–19 Benchmark), Scatter Quadrant (Leakage vs. Tourism Elasticity) | `fact_monthly_retail_ncpi`, `fact_category_elasticity` |
| **2. Border Checkpoint Radar** | Combo Bar/Line (`ncpi_raw` + `ncpi_30d_ma`), 100% Stacked Area (`share_hk_res_dep_pct` by Control Point), Matrix Heatmap (`year` x `day_name`) | `fact_daily_border_flow`, `fact_checkpoint_mix` |
| **3. Causal Shocks & Store Simulator** | Clustered Bar (`fact_causal_shocks`), Power BI What-If Parameter Sliders (`Northbound Shock %`, `Inbound Visitor Shock %`, `Weekly Revenue HK$`) driving `Simulated Store Revenue Impact (HK$)` & `Recommended Shift Staff` | `fact_causal_shocks`, `fact_category_elasticity` |
