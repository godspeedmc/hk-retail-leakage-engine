"""Live fetchers for CSTB hotel occupancy (via DATA.GOV.HK CKAN) and HKO daily weather."""

from __future__ import annotations

import csv
import io
import json
import urllib.request
from pathlib import Path

from src.config import ENDPOINTS, REFERENCE_DIR, SNAPSHOT_DIR


def _http_get_text(url: str, timeout: int = 35) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "hk-retail-leakage-engine/0.1 (+DATA.GOV.HK)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8-sig", errors="replace")


def _discover_ckan_csv_url(ckan_url: str, keyword: str = "english", timeout: int = 30) -> str:
    payload = json.loads(_http_get_text(ckan_url, timeout=timeout))
    resources = payload.get("result", {}).get("resources", [])
    for res in resources:
        fmt = str(res.get("format", "")).lower()
        name = str(res.get("name", "")).lower()
        if "csv" in fmt and keyword in name and "monthly" in name:
            return str(res["url"])
    for res in resources:
        fmt = str(res.get("format", "")).lower()
        name = str(res.get("name", "")).lower()
        if "csv" in fmt and keyword in name:
            return str(res["url"])
    for res in resources:
        if "csv" in str(res.get("format", "")).lower():
            return str(res["url"])
    raise RuntimeError(f"No CSV resource discovered at {ckan_url}")


def fetch_hotel_occupancy(output_path: Path | None = None, timeout: int = 35) -> Path:
    """Download monthly Hong Kong hotel occupancy rate CSV via DATA.GOV.HK CKAN."""
    dest = output_path or (SNAPSHOT_DIR / "hotel_occupancy_monthly.csv")
    dest.parent.mkdir(parents=True, exist_ok=True)
    csv_url = _discover_ckan_csv_url(ENDPOINTS["ckan_hotel_occupancy"], timeout=timeout)
    text = _http_get_text(csv_url, timeout=timeout)

    reader = csv.DictReader(io.StringIO(text))
    rows: list[dict[str, object]] = []
    for rec in reader:
        if not rec:
            continue
        keys = {k.strip().lower(): (v or "").strip() for k, v in rec.items() if k}
        year = keys.get("year") or keys.get("yr")
        month = keys.get("month") or keys.get("mth")
        occ = (
            keys.get("hotel room occupancy rate (%)")
            or keys.get("occupancy rate (%)")
            or keys.get("occupancy rate")
            or keys.get("value")
        )
        if not year or not month or not occ:
            continue
        try:
            ym = f"{int(year):04d}-{int(month):02d}"
            occ_val = float(occ.replace("%", "").strip())
        except ValueError:
            continue
        rows.append({"year_month": ym, "hotel_occupancy_pct": round(occ_val, 2)})

    if len(rows) < 12:
        raise RuntimeError(f"Hotel occupancy payload unexpectedly small: {len(rows)} rows")

    rows.sort(key=lambda r: str(r["year_month"]))
    with dest.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["year_month", "hotel_occupancy_pct"])
        writer.writeheader()
        writer.writerows(rows)
    return dest


def _load_severe_signals() -> dict[str, tuple[int, int]]:
    signals_path = REFERENCE_DIR / "hko_severe_weather_signals.csv"
    out: dict[str, tuple[int, int]] = {}
    if not signals_path.exists():
        return out
    with signals_path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            out[row["date"]] = (int(row["typhoon_t8_plus"]), int(row["black_rainstorm"]))
    return out


def _parse_hko_ymd_csv(text: str, min_year: int = 2021) -> dict[str, float]:
    """Parse standard HKO daily climate CSV (Year, Month, Day, Value, Completeness)."""
    parsed: dict[str, float] = {}
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 4:
            continue
        if not (parts[0].isdigit() and parts[1].isdigit() and parts[2].isdigit()):
            continue
        yr, mo, dy = int(parts[0]), int(parts[1]), int(parts[2])
        if yr < min_year:
            continue
        val_raw = parts[3]
        if val_raw.lower() == "trace":
            val = 0.05
        else:
            try:
                val = float(val_raw)
            except ValueError:
                continue
        parsed[f"{yr:04d}-{mo:02d}-{dy:02d}"] = val
    return parsed


def fetch_hko_weather_daily(
    output_path: Path | None = None,
    min_year: int = 2021,
    timeout: int = 35,
) -> Path:
    """Download HKO daily mean temperature & rainfall and join severe warning flags."""
    dest = output_path or (SNAPSHOT_DIR / "hko_weather_daily.csv")
    dest.parent.mkdir(parents=True, exist_ok=True)

    temp_text = _http_get_text(ENDPOINTS["hko_daily_mean_temp"], timeout=timeout)
    temps = _parse_hko_ymd_csv(temp_text, min_year=min_year)

    rain_url = _discover_ckan_csv_url(
        ENDPOINTS["ckan_hko_daily_rainfall"], keyword="hko", timeout=timeout
    )
    rain_text = _http_get_text(rain_url, timeout=timeout)
    rains = _parse_hko_ymd_csv(rain_text, min_year=min_year)

    signals = _load_severe_signals()
    all_dates = sorted(set(temps.keys()) | set(rains.keys()))
    if len(all_dates) < 365:
        raise RuntimeError(f"HKO daily weather payload unexpectedly small: {len(all_dates)} days")

    rows = []
    for ds in all_dates:
        rain_mm = round(rains.get(ds, 0.0), 2)
        mean_c = round(temps.get(ds, 23.5), 1)
        t8, black_rain = signals.get(ds, (0, 0))
        rows.append(
            {
                "date": ds,
                "rainfall_mm": rain_mm,
                "mean_temp_c": mean_c,
                "is_heavy_rain": 1 if rain_mm >= 30.0 else 0,
                "typhoon_t8_plus": t8,
                "black_rainstorm": black_rain,
            }
        )

    with dest.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "date",
                "rainfall_mm",
                "mean_temp_c",
                "is_heavy_rain",
                "typhoon_t8_plus",
                "black_rainstorm",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
    return dest
