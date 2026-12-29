"""Live fetcher and parser for C&SD Web Table JSON APIs (Retail Sales & Visitor Arrivals)."""

from __future__ import annotations

import csv
import json
import urllib.request
from collections import defaultdict
from pathlib import Path

from src.config import CSD_OUTLET_PATTERNS, ENDPOINTS, SNAPSHOT_DIR


def _fetch_json(url: str, timeout: int = 40) -> dict:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "hk-retail-leakage-engine/0.1 (+C&SD-OpenData)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _parse_period_ym(period: str) -> str | None:
    """Convert C&SD monthly period (e.g. '202405' or '2024-05') to 'YYYY-MM'."""
    p = period.strip().replace("-", "")
    if len(p) == 6 and p.isdigit():
        return f"{p[:4]}-{p[4:6]}"
    return None


def _map_outlet_category(desc: str) -> str | None:
    low = desc.lower()
    if "all retail" in low or "total" in low:
        return "All Retail Outlets"
    for pattern, canonical in CSD_OUTLET_PATTERNS:
        if pattern in low:
            return canonical
    return None


def _safe_float(val: object) -> float | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(",", "")
    if not s or s in ("-", "N.A.", "NA", "@"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def fetch_csd_retail(
    output_path: Path | None = None,
    min_year_month: str = "2018-01",
    timeout: int = 45,
) -> Path:
    """Fetch C&SD tables 620-67001, 620-67002, and 620-67003 and merge to canonical CSV."""
    dest = output_path or (SNAPSHOT_DIR / "csd_retail_monthly.csv")
    dest.parent.mkdir(parents=True, exist_ok=True)

    # Key: (year_month, retail_category) -> metrics dict
    merged: dict[tuple[str, str], dict[str, float | None]] = defaultdict(
        lambda: {"sales_value_hkd_m": None, "value_index": None, "volume_index": None}
    )

    # 1. Total retail sales (620-67001)
    total_json = _fetch_json(ENDPOINTS["csd_retail_total"], timeout=timeout)
    for rec in total_json.get("dataSet", []):
        if rec.get("freq") != "M":
            continue
        ym = _parse_period_ym(str(rec.get("period", "")))
        if not ym or ym < min_year_month:
            continue
        fig = _safe_float(rec.get("figure"))
        if fig is None:
            continue
        sv_desc = str(rec.get("svDesc", "")).lower()
        key = (ym, "All Retail Outlets")
        if "value" in sv_desc and "index" not in sv_desc and "%" not in sv_desc:
            merged[key]["sales_value_hkd_m"] = fig
        elif "value index" in sv_desc and "%" not in sv_desc:
            merged[key]["value_index"] = fig
        elif "volume index" in sv_desc and "%" not in sv_desc:
            merged[key]["volume_index"] = fig

    # 2. Value & value index by outlet type (620-67002)
    val_json = _fetch_json(ENDPOINTS["csd_retail_value_by_outlet"], timeout=timeout)
    for rec in val_json.get("dataSet", []):
        if rec.get("freq") != "M":
            continue
        ym = _parse_period_ym(str(rec.get("period", "")))
        if not ym or ym < min_year_month:
            continue
        fig = _safe_float(rec.get("figure"))
        if fig is None:
            continue
        outlet_desc = " ".join(
            str(v)
            for k, v in rec.items()
            if k.lower().endswith("desc") and k != "svDesc"
        )
        cat = _map_outlet_category(outlet_desc)
        if not cat:
            continue
        sv_desc = str(rec.get("svDesc", "")).lower()
        key = (ym, cat)
        if "index" in sv_desc and "%" not in sv_desc:
            merged[key]["value_index"] = fig
        elif "value" in sv_desc and "%" not in sv_desc:
            merged[key]["sales_value_hkd_m"] = fig

    # 3. Volume index by outlet type (620-67003)
    vol_json = _fetch_json(ENDPOINTS["csd_retail_volume_by_outlet"], timeout=timeout)
    for rec in vol_json.get("dataSet", []):
        if rec.get("freq") != "M":
            continue
        ym = _parse_period_ym(str(rec.get("period", "")))
        if not ym or ym < min_year_month:
            continue
        fig = _safe_float(rec.get("figure"))
        if fig is None:
            continue
        outlet_desc = " ".join(
            str(v)
            for k, v in rec.items()
            if k.lower().endswith("desc") and k != "svDesc"
        )
        cat = _map_outlet_category(outlet_desc)
        if not cat:
            continue
        sv_desc = str(rec.get("svDesc", "")).lower()
        if "index" in sv_desc and "%" not in sv_desc:
            merged[(ym, cat)]["volume_index"] = fig

    rows = []
    for (ym, cat), vals in sorted(merged.items()):
        if vals["sales_value_hkd_m"] is None and vals["volume_index"] is None:
            continue
        rows.append(
            {
                "year_month": ym,
                "retail_category": cat,
                "sales_value_hkd_m": round(vals["sales_value_hkd_m"] or 0.0, 2),
                "value_index": round(vals["value_index"] or 0.0, 2),
                "volume_index": round(vals["volume_index"] or 0.0, 2),
            }
        )

    if len(rows) < 50:
        raise RuntimeError(f"C&SD retail payload unexpectedly small: {len(rows)} rows")

    with dest.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "year_month",
                "retail_category",
                "sales_value_hkd_m",
                "value_index",
                "volume_index",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
    return dest


def fetch_csd_tourism(
    output_path: Path | None = None,
    min_year_month: str = "2018-01",
    timeout: int = 45,
) -> Path:
    """Fetch C&SD visitor arrivals (650-80001) and overnight/same-day split (650-80005)."""
    dest = output_path or (SNAPSHOT_DIR / "csd_tourism_monthly.csv")
    dest.parent.mkdir(parents=True, exist_ok=True)

    monthly: dict[str, dict[str, float]] = defaultdict(
        lambda: {
            "total_visitors": 0.0,
            "mainland_visitors": 0.0,
            "other_visitors": 0.0,
            "overnight_visitors": 0.0,
            "sameday_visitors": 0.0,
            "avg_length_of_stay_nights": 3.2,
        }
    )

    arr_json = _fetch_json(ENDPOINTS["csd_visitor_arrivals"], timeout=timeout)
    for rec in arr_json.get("dataSet", []):
        if rec.get("freq") != "M":
            continue
        ym = _parse_period_ym(str(rec.get("period", "")))
        if not ym or ym < min_year_month:
            continue
        fig = _safe_float(rec.get("figure"))
        if fig is None:
            continue
        dim_desc = " ".join(
            str(v)
            for k, v in rec.items()
            if k.lower().endswith("desc") and k != "svDesc"
        ).lower()
        if "total" in dim_desc:
            monthly[ym]["total_visitors"] = fig
        elif "mainland" in dim_desc:
            monthly[ym]["mainland_visitors"] = fig

    los_json = _fetch_json(ENDPOINTS["csd_visitor_length_of_stay"], timeout=timeout)
    for rec in los_json.get("dataSet", []):
        if rec.get("freq") != "M":
            continue
        ym = _parse_period_ym(str(rec.get("period", "")))
        if not ym or ym < min_year_month:
            continue
        fig = _safe_float(rec.get("figure"))
        if fig is None:
            continue
        desc = " ".join(
            str(v) for k, v in rec.items() if k.lower().endswith("desc")
        ).lower()
        if "overnight" in desc and "night" not in desc:
            monthly[ym]["overnight_visitors"] = fig
        elif "same-day" in desc or "same day" in desc:
            monthly[ym]["sameday_visitors"] = fig
        elif "length of stay" in desc or "nights" in desc:
            monthly[ym]["avg_length_of_stay_nights"] = fig

    rows = []
    for ym, vals in sorted(monthly.items()):
        total = vals["total_visitors"]
        mainland = vals["mainland_visitors"]
        other = max(0.0, total - mainland)
        ov = vals["overnight_visitors"]
        sd = vals["sameday_visitors"]
        if (ov + sd) > 0:
            ov_share = ov / (ov + sd)
        else:
            ov_share = 0.50
        rows.append(
            {
                "year_month": ym,
                "total_visitors": int(round(total)),
                "mainland_visitors": int(round(mainland)),
                "other_visitors": int(round(other)),
                "overnight_share": round(ov_share, 4),
                "sameday_share": round(1.0 - ov_share, 4),
                "avg_length_of_stay_nights": round(vals["avg_length_of_stay_nights"], 2),
            }
        )

    if len(rows) < 24:
        raise RuntimeError(f"C&SD tourism payload unexpectedly small: {len(rows)} rows")

    with dest.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "year_month",
                "total_visitors",
                "mainland_visitors",
                "other_visitors",
                "overnight_share",
                "sameday_share",
                "avg_length_of_stay_nights",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
    return dest
