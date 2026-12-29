"""Live fetcher and normalizer for Hong Kong Immigration Department daily passenger traffic."""

from __future__ import annotations

import csv
import io
import urllib.request
from datetime import datetime
from pathlib import Path

from src.config import ENDPOINTS, SNAPSHOT_DIR


def _parse_immd_date(raw: str) -> str:
    raw = raw.strip()
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError(f"Unrecognized ImmD date format: {raw!r}")


def _parse_int(raw: str) -> int:
    cleaned = raw.strip().replace(",", "")
    if not cleaned or cleaned in ("-", "N.A.", "NA"):
        return 0
    return int(float(cleaned))


def normalize_immd_csv(raw_csv_text: str) -> list[dict[str, object]]:
    """Parse official ImmD CSV payload into canonical schema rows."""
    reader = csv.DictReader(io.StringIO(raw_csv_text.lstrip("\ufeff")))
    rows: list[dict[str, object]] = []
    for rec in reader:
        if not rec:
            continue
        date_raw = rec.get("Date") or rec.get("date") or ""
        if not date_raw.strip():
            continue
        cp = (rec.get("Control Point") or rec.get("control_point") or "").strip()
        direction = (
            rec.get("Arrival / Departure")
            or rec.get("Arrival/Departure")
            or rec.get("direction")
            or ""
        ).strip()
        if not cp or not direction:
            continue

        hk_res = _parse_int(
            rec.get("Hong Kong Residents") or rec.get("hk_residents") or "0"
        )
        ml_vis = _parse_int(
            rec.get("Mainland Visitors") or rec.get("mainland_visitors") or "0"
        )
        other_vis = _parse_int(
            rec.get("Other Visitors") or rec.get("other_visitors") or "0"
        )
        total = _parse_int(rec.get("Total") or rec.get("total") or "0")
        if total == 0 and (hk_res + ml_vis + other_vis) > 0:
            total = hk_res + ml_vis + other_vis

        rows.append(
            {
                "date": _parse_immd_date(date_raw),
                "control_point": cp,
                "direction": "Arrival" if direction.lower().startswith("arr") else "Departure",
                "hk_residents": hk_res,
                "mainland_visitors": ml_vis,
                "other_visitors": other_vis,
                "total_passengers": total,
            }
        )
    return rows


def fetch_immd_daily(
    output_path: Path | None = None,
    timeout: int = 30,
) -> Path:
    """Download and normalize official ImmD daily passenger traffic CSV."""
    dest = output_path or (SNAPSHOT_DIR / "immd_daily_passenger.csv")
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(
        ENDPOINTS["immd_daily_csv"],
        headers={"User-Agent": "hk-retail-leakage-engine/0.1 (+DATA.GOV.HK)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        text = resp.read().decode("utf-8-sig", errors="replace")

    rows = normalize_immd_csv(text)
    if len(rows) < 100:
        raise RuntimeError(f"ImmD payload unexpectedly small: {len(rows)} rows")

    fieldnames = [
        "date",
        "control_point",
        "direction",
        "hk_residents",
        "mainland_visitors",
        "other_visitors",
        "total_passengers",
    ]
    with dest.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return dest
