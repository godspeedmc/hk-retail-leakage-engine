"""Build curated 2018-2027 Hong Kong & Mainland calendar and severe weather reference CSVs."""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

from src.config import REFERENCE_DIR, REOPENING_DATE, SHENZHEN_IVS_RESUMPTION_DATE

# Selected statutory Hong Kong public holidays (2018-2027)
HK_PUBLIC_HOLIDAYS: dict[str, str] = {
    # 2018
    "2018-01-01": "New Year's Day",
    "2018-02-16": "Lunar New Year Day 1",
    "2018-02-17": "Lunar New Year Day 2",
    "2018-02-19": "Lunar New Year Day 4",
    "2018-03-30": "Good Friday",
    "2018-03-31": "Day following Good Friday",
    "2018-04-02": "Easter Monday",
    "2018-04-05": "Ching Ming Festival",
    "2018-05-01": "Labour Day",
    "2018-05-22": "Buddha's Birthday",
    "2018-06-18": "Tuen Ng Festival",
    "2018-07-02": "HKSAR Establishment Day",
    "2018-09-25": "Day following Mid-Autumn Festival",
    "2018-10-01": "National Day",
    "2018-10-17": "Chung Yeung Festival",
    "2018-12-25": "Christmas Day",
    "2018-12-26": "Boxing Day",
    # 2019
    "2019-01-01": "New Year's Day",
    "2019-02-05": "Lunar New Year Day 1",
    "2019-02-06": "Lunar New Year Day 2",
    "2019-02-07": "Lunar New Year Day 3",
    "2019-04-05": "Ching Ming Festival",
    "2019-04-19": "Good Friday",
    "2019-04-20": "Day following Good Friday",
    "2019-04-22": "Easter Monday",
    "2019-05-01": "Labour Day",
    "2019-05-13": "Buddha's Birthday",
    "2019-06-07": "Tuen Ng Festival",
    "2019-07-01": "HKSAR Establishment Day",
    "2019-09-14": "Day following Mid-Autumn Festival",
    "2019-10-01": "National Day",
    "2019-10-07": "Chung Yeung Festival",
    "2019-12-25": "Christmas Day",
    "2019-12-26": "Boxing Day",
    # 2021
    "2021-01-01": "New Year's Day",
    "2021-02-12": "Lunar New Year Day 1",
    "2021-02-13": "Lunar New Year Day 2",
    "2021-02-15": "Lunar New Year Day 4",
    "2021-04-02": "Good Friday",
    "2021-04-03": "Day following Good Friday",
    "2021-04-05": "Easter Monday / Ching Ming",
    "2021-04-06": "Day following Ching Ming",
    "2021-05-01": "Labour Day",
    "2021-05-19": "Buddha's Birthday",
    "2021-06-14": "Tuen Ng Festival",
    "2021-07-01": "HKSAR Establishment Day",
    "2021-09-22": "Day following Mid-Autumn Festival",
    "2021-10-01": "National Day",
    "2021-10-14": "Chung Yeung Festival",
    "2021-12-25": "Christmas Day",
    "2021-12-27": "First weekday after Christmas",
    # 2022
    "2022-01-01": "New Year's Day",
    "2022-02-01": "Lunar New Year Day 1",
    "2022-02-02": "Lunar New Year Day 2",
    "2022-02-03": "Lunar New Year Day 3",
    "2022-04-05": "Ching Ming Festival",
    "2022-04-15": "Good Friday",
    "2022-04-16": "Day following Good Friday",
    "2022-04-18": "Easter Monday",
    "2022-05-02": "Day following Labour Day",
    "2022-05-09": "Day following Buddha's Birthday",
    "2022-06-03": "Tuen Ng Festival",
    "2022-07-01": "HKSAR Establishment Day",
    "2022-09-12": "Second day following Mid-Autumn",
    "2022-10-01": "National Day",
    "2022-10-04": "Chung Yeung Festival",
    "2022-12-26": "Boxing Day",
    "2022-12-27": "Second weekday after Christmas",
    # 2023
    "2023-01-02": "Day following New Year's Day",
    "2023-01-23": "Lunar New Year Day 2",
    "2023-01-24": "Lunar New Year Day 3",
    "2023-01-25": "Lunar New Year Day 4",
    "2023-04-05": "Ching Ming Festival",
    "2023-04-07": "Good Friday",
    "2023-04-08": "Day following Good Friday",
    "2023-04-10": "Easter Monday",
    "2023-05-01": "Labour Day",
    "2023-05-26": "Buddha's Birthday",
    "2023-06-22": "Tuen Ng Festival",
    "2023-07-01": "HKSAR Establishment Day",
    "2023-09-30": "Day following Mid-Autumn Festival",
    "2023-10-02": "Day following National Day",
    "2023-10-23": "Chung Yeung Festival",
    "2023-12-25": "Christmas Day",
    "2023-12-26": "Boxing Day",
    # 2024
    "2024-01-01": "New Year's Day",
    "2024-02-10": "Lunar New Year Day 1",
    "2024-02-12": "Lunar New Year Day 3",
    "2024-02-13": "Lunar New Year Day 4",
    "2024-03-29": "Good Friday",
    "2024-03-30": "Day following Good Friday",
    "2024-04-01": "Easter Monday",
    "2024-04-04": "Ching Ming Festival",
    "2024-05-01": "Labour Day",
    "2024-05-15": "Buddha's Birthday",
    "2024-06-10": "Tuen Ng Festival",
    "2024-07-01": "HKSAR Establishment Day",
    "2024-09-18": "Day following Mid-Autumn Festival",
    "2024-10-01": "National Day",
    "2024-10-11": "Chung Yeung Festival",
    "2024-12-25": "Christmas Day",
    "2024-12-26": "Boxing Day",
    # 2025
    "2025-01-01": "New Year's Day",
    "2025-01-29": "Lunar New Year Day 1",
    "2025-01-30": "Lunar New Year Day 2",
    "2025-01-31": "Lunar New Year Day 3",
    "2025-04-04": "Ching Ming Festival",
    "2025-04-18": "Good Friday",
    "2025-04-19": "Day following Good Friday",
    "2025-04-21": "Easter Monday",
    "2025-05-01": "Labour Day",
    "2025-05-05": "Buddha's Birthday",
    "2025-05-31": "Tuen Ng Festival",
    "2025-07-01": "HKSAR Establishment Day",
    "2025-10-01": "National Day",
    "2025-10-07": "Day following Mid-Autumn Festival",
    "2025-10-29": "Chung Yeung Festival",
    "2025-12-25": "Christmas Day",
    "2025-12-26": "Boxing Day",
    # 2026
    "2026-01-01": "New Year's Day",
    "2026-02-17": "Lunar New Year Day 1",
    "2026-02-18": "Lunar New Year Day 2",
    "2026-02-19": "Lunar New Year Day 3",
    "2026-04-03": "Good Friday",
    "2026-04-04": "Day following Good Friday",
    "2026-04-06": "Day following Ching Ming",
    "2026-04-07": "Day following Easter Monday",
    "2026-05-01": "Labour Day",
    "2026-05-25": "Day following Buddha's Birthday",
    "2026-06-19": "Tuen Ng Festival",
    "2026-07-01": "HKSAR Establishment Day",
    "2026-09-26": "Day following Mid-Autumn Festival",
    "2026-10-01": "National Day",
    "2026-10-19": "Day following Chung Yeung Festival",
    "2026-12-25": "Christmas Day",
    "2026-12-26": "Boxing Day",
    # 2027
    "2027-01-01": "New Year's Day",
    "2027-02-06": "Lunar New Year Day 1",
    "2027-02-08": "Lunar New Year Day 3",
    "2027-02-09": "Lunar New Year Day 4",
    "2027-03-26": "Good Friday",
    "2027-03-27": "Day following Good Friday",
    "2027-03-29": "Easter Monday",
    "2027-04-05": "Ching Ming Festival",
    "2027-05-01": "Labour Day",
    "2027-05-13": "Buddha's Birthday",
    "2027-06-09": "Tuen Ng Festival",
    "2027-07-01": "HKSAR Establishment Day",
    "2027-09-16": "Day following Mid-Autumn Festival",
    "2027-10-01": "National Day",
    "2027-10-08": "Chung Yeung Festival",
    "2027-12-25": "Christmas Day",
    "2027-12-27": "First weekday after Christmas",
}

# Mainland China Golden Week date ranges (inclusive)
MAINLAND_GOLDEN_WEEKS: list[tuple[str, str, str]] = [
    ("2018-02-15", "2018-02-21", "CNY Golden Week"),
    ("2018-10-01", "2018-10-07", "National Day Golden Week"),
    ("2019-02-04", "2019-02-10", "CNY Golden Week"),
    ("2019-05-01", "2019-05-04", "Labour Day Golden Week"),
    ("2019-10-01", "2019-10-07", "National Day Golden Week"),
    ("2021-02-11", "2021-02-17", "CNY Golden Week"),
    ("2021-05-01", "2021-05-05", "Labour Day Golden Week"),
    ("2021-10-01", "2021-10-07", "National Day Golden Week"),
    ("2022-01-31", "2022-02-06", "CNY Golden Week"),
    ("2022-04-30", "2022-05-04", "Labour Day Golden Week"),
    ("2022-10-01", "2022-10-07", "National Day Golden Week"),
    ("2023-01-21", "2023-01-27", "CNY Golden Week"),
    ("2023-04-29", "2023-05-03", "Labour Day Golden Week"),
    ("2023-09-29", "2023-10-06", "Mid-Autumn & National Day Golden Week"),
    ("2024-02-10", "2024-02-17", "CNY Golden Week"),
    ("2024-05-01", "2024-05-05", "Labour Day Golden Week"),
    ("2024-10-01", "2024-10-07", "National Day Golden Week"),
    ("2025-01-28", "2025-02-04", "CNY Golden Week"),
    ("2025-05-01", "2025-05-05", "Labour Day Golden Week"),
    ("2025-10-01", "2025-10-08", "National Day & Mid-Autumn Golden Week"),
    ("2026-02-15", "2026-02-23", "CNY Golden Week"),
    ("2026-05-01", "2026-05-05", "Labour Day Golden Week"),
    ("2026-10-01", "2026-10-07", "National Day Golden Week"),
    ("2027-02-06", "2027-02-12", "CNY Golden Week"),
    ("2027-05-01", "2027-05-05", "Labour Day Golden Week"),
    ("2027-10-01", "2027-10-07", "National Day Golden Week"),
]

# Signature Hong Kong mega-events & fireworks weekends (post-reopening focus)
MEGA_EVENTS: dict[str, str] = {
    "2023-03-31": "HK Sevens & Art Basel",
    "2023-04-01": "HK Sevens & Art Basel",
    "2023-04-02": "HK Sevens",
    "2023-10-01": "National Day Fireworks",
    "2023-12-31": "NYE Victoria Harbour Fireworks",
    "2024-03-28": "Art Basel HK",
    "2024-03-29": "Art Basel HK",
    "2024-04-05": "HK Sevens",
    "2024-04-06": "HK Sevens",
    "2024-04-07": "HK Sevens",
    "2024-05-01": "Labour Day Harbour Pyrotechnics",
    "2024-10-01": "National Day Fireworks",
    "2024-12-31": "NYE Victoria Harbour Fireworks",
    "2025-03-01": "Kai Tak Sports Park Grand Opening",
    "2025-03-28": "HK Sevens at Kai Tak Sports Park",
    "2025-03-29": "HK Sevens at Kai Tak Sports Park",
    "2025-03-30": "HK Sevens at Kai Tak Sports Park",
    "2025-04-08": "Coldplay Kai Tak Stadium Concert",
    "2025-04-09": "Coldplay Kai Tak Stadium Concert",
    "2025-04-11": "Coldplay Kai Tak Stadium Concert",
    "2025-04-12": "Coldplay Kai Tak Stadium Concert",
    "2025-10-01": "National Day Fireworks",
    "2025-11-09": "15th National Games HK Co-Host",
    "2025-11-15": "15th National Games HK Co-Host",
    "2025-12-31": "NYE Victoria Harbour Fireworks",
    "2026-03-27": "Art Basel & HK Sevens Kai Tak",
    "2026-03-28": "Art Basel & HK Sevens Kai Tak",
    "2026-03-29": "HK Sevens Kai Tak",
    "2026-05-01": "Golden Week Harbour Drone & Fireworks",
    "2026-10-01": "National Day Fireworks",
}

# Historical HKO T8+ Tropical Cyclone and Black Rainstorm warning days
SEVERE_WEATHER_SIGNALS: list[tuple[str, int, int, str]] = [
    # (date, typhoon_t8_plus, black_rainstorm, event_name)
    ("2018-09-16", 1, 0, "Super Typhoon Mangkhut (T10)"),
    ("2021-10-08", 0, 1, "Black Rainstorm / Lionrock"),
    ("2021-10-09", 1, 0, "Tropical Storm Lionrock (T8)"),
    ("2021-10-12", 1, 0, "Typhoon Kompasu (T8)"),
    ("2021-10-13", 1, 0, "Typhoon Kompasu (T8)"),
    ("2022-07-01", 1, 0, "Typhoon Chaba (T8)"),
    ("2022-07-02", 1, 0, "Typhoon Chaba (T8)"),
    ("2022-08-24", 1, 0, "Severe Tropical Storm Ma-on (T8)"),
    ("2022-08-25", 1, 0, "Severe Tropical Storm Ma-on (T8)"),
    ("2022-11-02", 1, 0, "Severe Tropical Storm Nalgae (T8)"),
    ("2023-07-17", 1, 0, "Typhoon Talim (T8)"),
    ("2023-09-01", 1, 0, "Super Typhoon Saola (T10)"),
    ("2023-09-02", 1, 0, "Super Typhoon Saola (T8)"),
    ("2023-09-07", 0, 1, "Record Black Rainstorm (Haikui Trough)"),
    ("2023-09-08", 0, 1, "Record Black Rainstorm (Haikui Trough)"),
    ("2023-10-08", 1, 1, "Typhoon Koinu (T9 & Black Rain)"),
    ("2023-10-09", 1, 1, "Typhoon Koinu (T8 & Black Rain)"),
    ("2024-09-05", 1, 0, "Super Typhoon Yagi (T8)"),
    ("2024-09-06", 1, 0, "Super Typhoon Yagi (T8)"),
    ("2024-11-13", 1, 0, "Tropical Storm Toraji (T8)"),
    ("2024-11-14", 1, 0, "Tropical Storm Toraji (T8)"),
    ("2025-07-20", 1, 1, "Typhoon Wipha (T10 & Rainstorm)"),
    ("2025-08-05", 0, 1, "Summer Black Rainstorm Warning"),
    ("2025-09-24", 1, 0, "Super Typhoon Ragasa (T10)"),
    ("2026-08-15", 1, 0, "August T8 Typhoon Event"),
    ("2026-09-12", 0, 1, "September Black Rainstorm Event"),
]


def _in_golden_week(d: date) -> tuple[int, str]:
    ds = d.isoformat()
    for start_s, end_s, label in MAINLAND_GOLDEN_WEEKS:
        if start_s <= ds <= end_s:
            return 1, label
    return 0, ""


def _compute_long_weekend_lengths(start: date, end: date) -> dict[str, int]:
    """Return consecutive non-working day streak length for every Sat/Sun/HK holiday."""
    days: list[date] = []
    cur = start
    while cur <= end:
        days.append(cur)
        cur += timedelta(days=1)

    off_flags = [
        (d.weekday() >= 5) or (d.isoformat() in HK_PUBLIC_HOLIDAYS) for d in days
    ]
    streak_len: dict[str, int] = {}
    i = 0
    n = len(days)
    while i < n:
        if not off_flags[i]:
            streak_len[days[i].isoformat()] = 0
            i += 1
            continue
        j = i
        while j < n and off_flags[j]:
            j += 1
        length = j - i
        for k in range(i, j):
            streak_len[days[k].isoformat()] = length
        i = j
    return streak_len


def build_reference_files(output_dir: Path = REFERENCE_DIR) -> tuple[Path, Path]:
    """Generate hk_calendar_events.csv and hko_severe_weather_signals.csv."""
    output_dir.mkdir(parents=True, exist_ok=True)
    cal_path = output_dir / "hk_calendar_events.csv"
    wx_path = output_dir / "hko_severe_weather_signals.csv"

    start = date(2018, 1, 1)
    end = date(2027, 12, 31)
    streaks = _compute_long_weekend_lengths(start, end)

    with cal_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "date",
                "year",
                "month",
                "year_month",
                "day_of_week",
                "day_name",
                "is_weekend",
                "is_fri_to_sun",
                "is_hk_public_holiday",
                "hk_holiday_name",
                "hk_holiday_streak_days",
                "is_hk_long_weekend",
                "is_easter_ching_ming_window",
                "is_mainland_golden_week",
                "golden_week_name",
                "is_mega_event",
                "mega_event_name",
                "regime",
                "is_post_shenzhen_ivs",
            ]
        )
        cur = start
        while cur <= end:
            ds = cur.isoformat()
            dow = cur.weekday()  # 0=Mon .. 6=Sun
            is_weekend = 1 if dow >= 5 else 0
            is_fri_to_sun = 1 if dow >= 4 else 0
            hk_hol_name = HK_PUBLIC_HOLIDAYS.get(ds, "")
            is_hk_hol = 1 if hk_hol_name else 0
            streak = streaks[ds]
            is_long_wknd = 1 if streak >= 3 else 0
            is_easter_cm = (
                1
                if (
                    is_long_wknd
                    and cur.month in (3, 4)
                    and (
                        "Good Friday" in hk_hol_name
                        or "Easter" in hk_hol_name
                        or "Ching Ming" in hk_hol_name
                        or (cur.month == 3 and cur.day >= 26)
                        or (cur.month == 4 and cur.day <= 22)
                    )
                )
                else 0
            )
            is_gw, gw_name = _in_golden_week(cur)
            mega_name = MEGA_EVENTS.get(ds, "")
            is_mega = 1 if mega_name else 0
            if ds < "2020-01-01":
                regime = "pre_covid"
            elif ds < REOPENING_DATE:
                regime = "covid_closed"
            else:
                regime = "post_reopening"
            is_post_ivs = 1 if ds >= SHENZHEN_IVS_RESUMPTION_DATE else 0

            writer.writerow(
                [
                    ds,
                    cur.year,
                    cur.month,
                    f"{cur.year:04d}-{cur.month:02d}",
                    dow + 1,
                    cur.strftime("%a"),
                    is_weekend,
                    is_fri_to_sun,
                    is_hk_hol,
                    hk_hol_name,
                    streak,
                    is_long_wknd,
                    is_easter_cm,
                    is_gw,
                    gw_name,
                    is_mega,
                    mega_name,
                    regime,
                    is_post_ivs,
                ]
            )
            cur += timedelta(days=1)

    with wx_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["date", "typhoon_t8_plus", "black_rainstorm", "event_name"])
        for row in SEVERE_WEATHER_SIGNALS:
            writer.writerow(row)

    return cal_path, wx_path


if __name__ == "__main__":
    cal, wx = build_reference_files()
    print(f"Wrote reference files: {cal}, {wx}")
