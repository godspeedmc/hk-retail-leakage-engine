# Hong Kong Cross-Border Flow & Retail Leakage Engine

An end-to-end **Retail & Consumer Analytics** engineering and econometric engine analyzing Hong Kong's post-reopening northbound resident consumption shift versus inbound visitor retail offset — combining **Python data ingestion**, a **DuckDB pure-SQL analytical warehouse**, **two-tier causal inference & elasticity models (`statsmodels` + `scikit-learn`)**, a **4-tab Streamlit executive simulator**, and a **Power BI star-schema export pack**.

Designed for retail conglomerates, F&B groups, mall operators, and consumer brands operating in Hong Kong.

---

## Architecture

```mermaid
flowchart LR
    subgraph Sources["Hong Kong Open Data (DATA.GOV.HK)"]
        IMMD["ImmD Daily Passenger CSV"]
        CSD["C&SD Web Table JSON API<br/>(620-67001/02/03, 650-80001/05)"]
        CSTB["CSTB / HKTB Hotel Occupancy"]
        HKO["HKO Historical Weather & Signals"]
        CAL["HK & Mainland Holiday / Mega-Event Calendar"]
    end

    subgraph Ingest["Step 1: Python Ingestion"]
        FETCH["src/ingest/fetch_all.py"]
        SNAP["data/snapshots/<br/>(+ manifest.json provenance)"]
    end

    subgraph Warehouse["Step 2: DuckDB Pure-SQL Warehouse"]
        RAW["raw_* tables"]
        STG["dim_* & stg_* views"]
        MART["mart_daily_ncpi<br/>mart_monthly_retail_panel<br/>mart_checkpoint_mix"]
    end

    subgraph Models["Step 3: Two-Tier Econometrics"]
        SHOCK["Daily UCM / ITS Event Studies<br/>(4 Flagship HK Shocks)"]
        ELAST["Monthly HAC OLS + RidgeCV<br/>(Category Leakage Elasticities)"]
        SIM["Store-Profile What-If Simulator<br/>(90% CI + Roster & Stock Math)"]
    end

    subgraph BI["Step 4: BI & Store Operations"]
        ST["Streamlit 4-Tab Executive App"]
        PBI["Power BI Star-Schema Pack<br/>(Parquet/CSV + DAX Measures)"]
    end

    Sources --> FETCH --> SNAP --> RAW --> STG --> MART
    MART --> SHOCK & ELAST
    SHOCK & ELAST --> SIM --> ST
    MART & SHOCK & ELAST --> PBI
```

---

## Key Analytical Findings *(Calibrated Demo Snapshot — Refreshable to Live DATA.GOV.HK)*

> **Data Provenance Transparency**: Committed snapshots in `data/snapshots/` carry an explicit `manifest.json` provenance tag (`"data_mode": "calibrated_demo"` by default so the entire repo runs offline in seconds). Running `make fetch-live` (or triggering the GitHub Actions **CI & Live Data Refresh** workflow) replaces them with live official government feeds and flips the badge to `"official_live"`.

### 1. Four Flagship Hong Kong Causal Shock Studies (Daily UCM / ITS)

| Case Study | Metric Analyzed | Daily Causal Effect | % Impact | p-value |
| :--- | :--- | ---: | ---: | ---: |
| **Easter & Ching Ming 4-Day Exodus (2024)** | Northbound HK Resident Departures (Land/Rail) | `+45,209/day` | `+21.7%` | `< 0.0001` |
| **Mainland National Day Golden Week (Oct 2024)** | Daily Net Consumption Pressure Index (NCPI) | `+72,354/day` | Net Positive Flip | `< 0.0001` |
| **Shenzhen Multiple-Entry IVS Resumption (Dec 1, 2024)** | Daily Mainland Visitor Arrivals (ITS Break) | `+10,195/day` | `+8.7%` | `< 0.0001` |
| **Super Typhoon Saola & Record Black Rain (Sep 2023)** | Total Daily Visitor Arrivals | `-34,376/day` | `-29.4%` | `< 0.0001` |

### 2. Retail Category Leakage vs. Inbound Tourism Elasticity (Post-Reopening Panel)

| C&SD Retail Outlet Category | Demand Archetype | Northbound Leakage Elasticity | Inbound Visitor Elasticity | Model $R^2$ |
| :--- | :--- | ---: | ---: | ---: |
| **Supermarkets** | Local Necessity & F&B | `-0.488` | `+0.100` | `0.935` |
| **Food, Alcohol & Tobacco** | Local Necessity & F&B | `-0.296` | `+0.115` | `0.938` |
| **Department Stores** | Mixed Local / Discretionary | `-0.190` | `+0.178` | `0.960` |
| **Apparel & Footwear** | Mixed Local / Discretionary | `-0.498` | `+0.364` | `0.981` |
| **Consumer Durables & Electronics** | Mixed Local / Discretionary | `-0.163` | `+0.152` | `0.941` |
| **Medicines & Cosmetics** | Tourism-Levered | `-0.328` | `+0.472` | `0.978` |
| **Jewellery, Watches & Luxury** | Tourism-Levered | `-0.328` | `+0.515` | `0.977` |
| **All Retail Outlets** | Aggregate | `-0.348` | `+0.294` | `0.990` |

---

## Methodology & SQL Showcase

### Composite Net Consumption Pressure Index (NCPI)

Implemented in [`sql/03_mart_ncpi_and_leakage.sql`](sql/03_mart_ncpi_and_leakage.sql), NCPI separates **Land/Rail Northbound Resident Outbound** (Lo Wu, Lok Ma Chau Spur Line, Shenzhen Bay, West Kowloon HSR, Heung Yuen Wai, HZMB) from **Air/Sea Long-Haul Outbound** (Airport, Ferry/Cruise Terminals) and weights daily inbound visitors by HKTB overnight vs. same-day per-capita spending ratios:

$$\text{NCPI}_t = 1.00 \cdot \text{Vis}^{\text{overnight}}_t + 0.28 \cdot \text{Vis}^{\text{sameday}}_t - 0.35 \cdot \text{Res}^{\text{northbound}}_t - 0.65 \cdot \text{Res}^{\text{longhaul}}_t$$

SQL window functions compute trailing 7-day & 30-day moving averages, 52-week `LAG()` comparisons, regime-normalized z-scores, and **Weekend Excess Northbound Leakage** above the trailing 28-day weekday baseline:

```sql
AVG(CASE WHEN is_fri_to_sun = 0 AND is_hk_public_holiday = 0 THEN northbound_res_dep END) OVER (
    ORDER BY date ROWS BETWEEN 28 PRECEDING AND 1 PRECEDING
) AS trailing_28d_weekday_nb_baseline
```

### Resolving the Daily-Border vs. Monthly-Retail Granularity Gap

1. **Daily Layer** (`src/models/daily_causal_shocks.py`): Fits `statsmodels` Unobserved Components (`local linear trend` + 7-day seasonal + weather/event controls) and HAC Interrupted Time Series regressions on `mart_daily_ncpi` (`~1,400` post-reopening days).
2. **Monthly Layer** (`src/models/category_elasticity.py`): Aggregates daily flows to **daily-average monthly rates** (`monthly_flow / observed_days`, preventing 28-day February vs. 31-day March collinearity), estimating log-log category elasticities with **Newey-West HAC standard errors** (`maxlags=2`) and **TimeSeriesSplit RidgeCV** out-of-sample validation.
3. **Operations Layer** (`src/models/simulator.py`): Propagates shock multipliers, blended HAC/Ridge elasticities, and parameter uncertainty into 90% revenue prediction intervals, shift roster headcount deltas, and perishable inventory adjustments.

---

## Data Dictionary & Official Open Data Sources

| Dataset | Official Source | Granularity | Key Fields |
| :--- | :--- | :--- | :--- |
| **Daily Passenger Traffic** | [ImmD / DATA.GOV.HK](https://data.gov.hk/en-data/dataset/hk-immd-set5-statistics-daily-passenger-traffic) | Daily x Control Point | `hk_residents`, `mainland_visitors`, `other_visitors`, `direction` |
| **Retail Sales by Outlet Type** | [C&SD Tables 620-67001 / 02 / 03](https://www.censtatd.gov.hk/en/web_table.html?id=620-67002) | Monthly x Outlet Type | `sales_value_hkd_m`, `value_index`, `volume_index` |
| **Visitor Stays & Hotel Occupancy** | [C&SD 650-80001 / 05 & CSTB](https://data.gov.hk/en-data/dataset/hk-cstb-cstb_tc-tc-hotel-room-occupancy-rate) | Monthly | `overnight_share`, `sameday_share`, `hotel_occupancy_pct` |
| **Weather & Severe Warnings** | [HKO Open Data API](https://www.hko.gov.hk/en/cis/climat.htm) | Daily | `rainfall_mm`, `mean_temp_c`, `typhoon_t8_plus`, `black_rainstorm` |
| **HK/Mainland Calendar & Events** | Curated (`data/reference/hk_calendar_events.csv`) | Daily (2018–2027) | `is_hk_long_weekend`, `is_mainland_golden_week`, `is_mega_event`, `is_post_shenzhen_ivs` |

---

## Quickstart

```bash
# 1. Clone & install dependencies
git clone https://github.com/godspeedmc/hk-retail-leakage-engine.git
cd hk-retail-leakage-engine
make install

# 2. Build DuckDB warehouse, run causal/elasticity models & export Power BI Parquet/CSV pack
make all

# (Optional) Pull live official DATA.GOV.HK, C&SD, CSTB, and HKO feeds before rebuilding:
make fetch-live && make all

# 3. Launch the interactive 4-tab bilingual Streamlit app (EN / 繁體中文) & Store What-If Simulator
make app

# (Or open docs/index.html directly in any browser for the zero-install static bilingual preview)

# 4. Run automated test suites
make test          # Full DuckDB + statsmodels + scikit-learn pytest suite
make test-offline  # Zero-dependency stdlib SQLite + math core verification
```

---

## Repository Structure

```text
hk-retail-leakage-engine/
├── app/
│   └── streamlit_app.py              # 4-tab bilingual (EN / 繁體中文) dashboard & What-If Simulator
├── docs/
│   └── index.html                    # Self-contained bilingual HTML dashboard (GitHub Pages ready)
├── data/
│   ├── reference/                    # Curated 2018-2027 HK/Mainland holiday, event & T8+ calendars
│   ├── snapshots/                    # Cached CSV snapshots + manifest.json provenance metadata
│   ├── models/                       # Fitted causal shocks & category elasticity JSON/CSV artifacts
│   └── warehouse/                    # Local DuckDB database file (gitignored, built via `make warehouse`)
├── exports/powerbi/
│   ├── POWERBI_GUIDE.md              # Star-schema ER diagram & Power BI Desktop setup guide
│   ├── measures.dax                  # Production DAX measures (NCPI, Recovery %, What-If Simulator)
│   └── *.csv / *.parquet             # Conformed dim_* and fact_* star-schema tables
├── sql/
│   ├── 01_load_raw.sql               # DuckDB raw CSV ingestion
│   ├── 02_staging_views.sql          # Dimensions, pivoted daily flows, 2018-19 pre-COVID benchmarks
│   └── 03_mart_ncpi_and_leakage.sql  # Windowed NCPI, monthly retail panel, checkpoint mix shift
├── src/
│   ├── config.py                     # Endpoints, NCPI spend weights, corridor & category taxonomy
│   ├── i18n.py                       # English / Hong Kong Traditional Chinese translation catalog
│   ├── ingest/                       # Official live fetchers (ImmD, C&SD, CSTB, HKO) & demo generator
│   ├── warehouse/                    # DuckDB pipeline builder + zero-dep SQLite verification mirror
│   └── models/                       # Daily UCM/ITS shocks, monthly HAC/Ridge elasticities & simulator
├── tests/
│   ├── test_offline_core.py          # Zero-dependency stdlib verification suite
│   └── test_full_pipeline.py         # Full DuckDB + statsmodels + pytest integration suite
├── .github/workflows/
│   └── ci_and_refresh.yml            # Automated CI & scheduled/manual live DATA.GOV.HK refresh
├── Makefile
├── pyproject.toml
└── requirements.txt
```
