"""Orchestrate live official HK open data downloads or verified snapshot preparation."""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path

from src.config import ENDPOINTS, MANIFEST_PATH, REFERENCE_DIR, SNAPSHOT_DIR, ensure_directories
from src.ingest.calendar_builder import build_reference_files
from src.ingest.fetch_csd import fetch_csd_retail, fetch_csd_tourism
from src.ingest.fetch_immd import fetch_immd_daily
from src.ingest.fetch_tourism_weather import fetch_hko_weather_daily, fetch_hotel_occupancy
from src.ingest.generate_demo_snapshots import generate_all_snapshots


def _count_csv_rows(path: Path) -> int:
    if not path.exists():
        return 0
    with path.open("r", encoding="utf-8") as f:
        return sum(1 for _ in csv.reader(f)) - 1


def run_ingestion(mode: str = "snapshot", strict: bool = False) -> dict:
    """Run data ingestion in either 'live' or 'snapshot' mode."""
    ensure_directories()
    build_reference_files(REFERENCE_DIR)

    if mode == "snapshot":
        required = [
            SNAPSHOT_DIR / "immd_daily_passenger.csv",
            SNAPSHOT_DIR / "csd_retail_monthly.csv",
            SNAPSHOT_DIR / "csd_tourism_monthly.csv",
            SNAPSHOT_DIR / "hotel_occupancy_monthly.csv",
            SNAPSHOT_DIR / "hko_weather_daily.csv",
            MANIFEST_PATH,
        ]
        if not all(p.exists() for p in required):
            generate_all_snapshots()
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    # Live mode: fetch each official HK government feed independently
    tasks = [
        ("immd_daily_passenger", fetch_immd_daily),
        ("csd_retail_monthly", fetch_csd_retail),
        ("csd_tourism_monthly", fetch_csd_tourism),
        ("hotel_occupancy_monthly", fetch_hotel_occupancy),
        ("hko_weather_daily", fetch_hko_weather_daily),
    ]

    succeeded: list[str] = []
    failed: dict[str, str] = {}
    for name, fn in tasks:
        try:
            out_path = fn()
            succeeded.append(name)
            print(f"[LIVE OK] {name} -> {out_path} ({_count_csv_rows(out_path)} rows)")
        except Exception as exc:  # noqa: BLE001
            failed[name] = f"{type(exc).__name__}: {exc}"
            print(f"[LIVE WARN] {name} failed: {failed[name]}")
            if strict:
                raise

    if len(succeeded) == len(tasks):
        data_mode = "official_live"
    elif succeeded:
        data_mode = "partial_live"
    else:
        print("[FALLBACK] All live endpoints unreachable; ensuring calibrated offline snapshots exist.")
        if not MANIFEST_PATH.exists():
            generate_all_snapshots()
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    manifest = {
        "data_mode": data_mode,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "live_succeeded": succeeded,
        "live_failed": failed,
        "row_counts": {
            "immd_daily_passenger": _count_csv_rows(SNAPSHOT_DIR / "immd_daily_passenger.csv"),
            "csd_retail_monthly": _count_csv_rows(SNAPSHOT_DIR / "csd_retail_monthly.csv"),
            "csd_tourism_monthly": _count_csv_rows(SNAPSHOT_DIR / "csd_tourism_monthly.csv"),
            "hotel_occupancy_monthly": _count_csv_rows(SNAPSHOT_DIR / "hotel_occupancy_monthly.csv"),
            "hko_weather_daily": _count_csv_rows(SNAPSHOT_DIR / "hko_weather_daily.csv"),
        },
        "official_sources": ENDPOINTS,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest HK border, retail, tourism, and weather data.")
    parser.add_argument(
        "--mode",
        choices=("live", "snapshot"),
        default="snapshot",
        help="Use 'live' to pull official DATA.GOV.HK/C&SD/HKO APIs, or 'snapshot' for local cache.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail immediately if any live endpoint cannot be downloaded.",
    )
    args = parser.parse_args()
    manifest = run_ingestion(mode=args.mode, strict=args.strict)
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
