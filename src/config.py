"""Centralized configuration for the HK Cross-Border Flow & Retail Leakage Engine."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
SNAPSHOT_DIR = DATA_DIR / "snapshots"
REFERENCE_DIR = DATA_DIR / "reference"
WAREHOUSE_DIR = DATA_DIR / "warehouse"
MODEL_DIR = DATA_DIR / "models"
SQL_DIR = ROOT_DIR / "sql"
PBI_EXPORT_DIR = ROOT_DIR / "exports" / "powerbi"
DUCKDB_PATH = WAREHOUSE_DIR / "hk_retail.duckdb"
MANIFEST_PATH = SNAPSHOT_DIR / "manifest.json"

# Regime boundary dates
PRE_COVID_START = "2018-01-01"
PRE_COVID_END = "2019-12-31"
COVID_CLOSED_START = "2020-01-01"
REOPENING_DATE = "2023-02-06"
SHENZHEN_IVS_RESUMPTION_DATE = "2024-12-01"

# Official Hong Kong government open data endpoints
ENDPOINTS = {
    "immd_daily_csv": (
        "https://www.immd.gov.hk/opendata/eng/transport/"
        "immigration_clearance/statistics_on_daily_passenger_traffic.csv"
    ),
    "csd_retail_total": (
        "https://www.censtatd.gov.hk/api/get.php?id=620-67001&lang=en&full_series=1"
    ),
    "csd_retail_value_by_outlet": (
        "https://www.censtatd.gov.hk/api/get.php?id=620-67002&lang=en&full_series=1"
    ),
    "csd_retail_volume_by_outlet": (
        "https://www.censtatd.gov.hk/api/get.php?id=620-67003&lang=en&full_series=1"
    ),
    "csd_visitor_arrivals": (
        "https://www.censtatd.gov.hk/api/get.php?id=650-80001&lang=en&full_series=1"
    ),
    "csd_visitor_length_of_stay": (
        "https://www.censtatd.gov.hk/api/get.php?id=650-80005&lang=en&full_series=1"
    ),
    "ckan_hotel_occupancy": (
        "https://data.gov.hk/en-data/api/3/action/package_show"
        "?id=hk-cstb-cstb_tc-tc-hotel-room-occupancy-rate"
    ),
    "ckan_hko_daily_rainfall": (
        "https://data.gov.hk/en-data/api/3/action/package_show"
        "?id=hk-hko-rss-daily-total-rainfall"
    ),
    "hko_daily_mean_temp": (
        "https://data.weather.gov.hk/weatherAPI/opendata/opendata.php"
        "?dataType=CLMTEMP&station=HKO&rformat=csv"
    ),
}


@dataclass(frozen=True)
class NCPIWeights:
    """HKTB-calibrated daily spending weights for the Net Consumption Pressure Index.

    Weights express relative daily Hong Kong retail/F&B spending contribution per
    person-trip normalized to 1.0 = one overnight visitor arrival-day:
      - overnight_visitor:  +1.00 (HKTB avg ~HK$6,500/trip across ~3.2 nights)
      - sameday_visitor:    +0.28 (HKTB avg ~HK$1,300/same-day visit)
      - northbound_res:     -0.35 (displaced weekend local retail/F&B spend in Shenzhen/GBA)
      - longhaul_res:       -0.65 (multi-day overseas holiday consumption leakage)
    """

    overnight_visitor: float = 1.00
    sameday_visitor: float = 0.28
    northbound_resident: float = 0.35
    longhaul_resident: float = 0.65


DEFAULT_NCPI_WEIGHTS = NCPIWeights()

# Canonical ImmD control point corridor classification
CONTROL_POINT_CORRIDORS: dict[str, tuple[str, str]] = {
    "Lo Wu": ("land_rail_northbound", "Rail"),
    "Lok Ma Chau Spur Line": ("land_rail_northbound", "Rail"),
    "Lok Ma Chau": ("land_rail_northbound", "Land Road"),
    "Shenzhen Bay": ("land_rail_northbound", "Land Road"),
    "Express Rail Link West Kowloon": ("land_rail_northbound", "High-Speed Rail"),
    "Heung Yuen Wai": ("land_rail_northbound", "Land Road"),
    "Hong Kong-Zhuhai-Macao Bridge": ("land_rail_northbound", "Bridge"),
    "Man Kam To": ("land_rail_northbound", "Land Road"),
    "Sha Tau Kok": ("land_rail_northbound", "Land Road"),
    "Airport": ("air_sea_longhaul", "Air"),
    "Kai Tak Cruise Terminal": ("air_sea_longhaul", "Sea"),
    "Macau Ferry Terminal": ("air_sea_longhaul", "Sea"),
    "China Ferry Terminal": ("air_sea_longhaul", "Sea"),
    "Harbour Control": ("air_sea_longhaul", "Sea"),
    "Tuen Mun Ferry Terminal": ("air_sea_longhaul", "Sea"),
}

# Canonical C&SD retail outlet categories used across warehouse, models & UI
RETAIL_CATEGORIES: tuple[str, ...] = (
    "Supermarkets",
    "Food, Alcohol & Tobacco",
    "Department Stores",
    "Apparel & Footwear",
    "Consumer Durables & Electronics",
    "Jewellery, Watches & Luxury",
    "Medicines & Cosmetics",
)

# Mapping substrings from official C&SD 620-67002 / 620-67003 outlet descriptions
CSD_OUTLET_PATTERNS: list[tuple[str, str]] = [
    ("supermarket", "Supermarkets"),
    ("food, alcoholic drinks and tobacco", "Food, Alcohol & Tobacco"),
    ("department store", "Department Stores"),
    ("wearing apparel", "Apparel & Footwear"),
    ("footwear", "Apparel & Footwear"),
    ("electrical goods", "Consumer Durables & Electronics"),
    ("consumer durable", "Consumer Durables & Electronics"),
    ("jewellery, watches and clocks", "Jewellery, Watches & Luxury"),
    ("medicines and cosmetics", "Medicines & Cosmetics"),
]


def ensure_directories() -> None:
    """Create expected project data and export directories if missing."""
    for path in (
        SNAPSHOT_DIR,
        REFERENCE_DIR,
        WAREHOUSE_DIR,
        MODEL_DIR,
        PBI_EXPORT_DIR,
    ):
        path.mkdir(parents=True, exist_ok=True)
