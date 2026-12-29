"""Zero-dependency core verification suite runnable in offline environments and CI."""

from __future__ import annotations

import csv
import json
import unittest

from src.config import (
    MANIFEST_PATH,
    MODEL_DIR,
    PBI_EXPORT_DIR,
    RETAIL_CATEGORIES,
    SNAPSHOT_DIR,
)
from src.ingest.fetch_immd import normalize_immd_csv
from src.models.category_elasticity import run_category_elasticity
from src.models.daily_causal_shocks import run_daily_causal_shocks
from src.models.offline_math import fit_ols_hac
from src.models.simulator import simulate_store_scenario
from src.warehouse.sqlite_compat import build_sqlite_warehouse


class TestOfflineCore(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.conn = build_sqlite_warehouse(db_path=":memory:", export_csv_dir=PBI_EXPORT_DIR)
        cls.shocks = run_daily_causal_shocks(output_dir=MODEL_DIR)
        cls.elasticities = run_category_elasticity(output_dir=MODEL_DIR)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.conn.close()

    def test_snapshot_manifest_and_files_exist(self) -> None:
        self.assertTrue(MANIFEST_PATH.exists())
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        self.assertIn(manifest["data_mode"], ("calibrated_demo", "official_live", "partial_live"))
        for fname in (
            "immd_daily_passenger.csv",
            "csd_retail_monthly.csv",
            "csd_tourism_monthly.csv",
            "hotel_occupancy_monthly.csv",
            "hko_weather_daily.csv",
        ):
            self.assertTrue((SNAPSHOT_DIR / fname).exists(), f"Missing snapshot {fname}")

    def test_immd_csv_parser_handles_dd_mm_yyyy_and_commas(self) -> None:
        sample = (
            "Date,Control Point,Arrival / Departure,Hong Kong Residents,Mainland Visitors,Other Visitors,Total\n"
            '01-10-2024,Lo Wu,Departure,"112,345","18,200","1,100","131,645"\n'
            '2024-10-01,Airport,Arrival,"24,000","9,500","12,300","45,800"\n'
        )
        rows = normalize_immd_csv(sample)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["date"], "2024-10-01")
        self.assertEqual(rows[0]["hk_residents"], 112345)
        self.assertEqual(rows[1]["direction"], "Arrival")

    def test_sql_windowed_ncpi_and_corridor_separation(self) -> None:
        # Verify zero nulls and positive non-zero northbound vs long-haul flows post-reopening
        row = self.conn.execute(
            """
            SELECT
                COUNT(*),
                SUM(CASE WHEN ncpi_raw IS NULL THEN 1 ELSE 0 END),
                AVG(northbound_res_dep),
                AVG(longhaul_res_dep),
                AVG(CASE WHEN is_fri_to_sun = 1 THEN northbound_res_dep END),
                AVG(CASE WHEN is_fri_to_sun = 0 THEN northbound_res_dep END)
            FROM mart_daily_ncpi
            WHERE regime = 'post_reopening'
            """
        ).fetchone()
        n_days, n_nulls, avg_nb, avg_lh, wknd_nb, wkdy_nb = row
        self.assertGreaterEqual(n_days, 1000)
        self.assertEqual(n_nulls, 0)
        self.assertGreater(avg_nb, avg_lh * 3.0)  # Land/rail northbound dominates long-haul air/sea
        self.assertGreater(wknd_nb, wkdy_nb * 1.25)  # Strong Fri-Sun northbound leakage pattern

    def test_sql_monthly_panel_has_precovid_benchmarks(self) -> None:
        row = self.conn.execute(
            """
            SELECT COUNT(*), AVG(precovid_sales_recovery_ratio)
            FROM mart_monthly_retail_panel
            WHERE regime = 'post_reopening' AND retail_category = 'All Retail Outlets'
            """
        ).fetchone()
        self.assertGreaterEqual(row[0], 36)
        self.assertIsNotNone(row[1])
        self.assertGreater(row[1], 0.5)
        self.assertLess(row[1], 1.5)

    def test_ols_hac_recovers_known_linear_relationship(self) -> None:
        X = [[1.0, float(i), float((i % 3) == 0)] for i in range(1, 51)]
        y = [2.5 + 1.4 * x[1] - 0.8 * x[2] for x in X]
        res = fit_ols_hac(X, y, maxlags=2)
        self.assertAlmostEqual(res["beta"][0], 2.5, places=4)
        self.assertAlmostEqual(res["beta"][1], 1.4, places=4)
        self.assertAlmostEqual(res["beta"][2], -0.8, places=4)
        self.assertGreater(res["r2"], 0.999)

    def test_four_flagship_causal_shocks_have_expected_signs(self) -> None:
        by_id = {s["shock_id"]: s for s in self.shocks}
        self.assertEqual(len(by_id), 4)
        # Easter/Ching Ming increases northbound resident departures
        self.assertGreater(by_id["easter_ching_ming_exodus"]["daily_avg_effect"], 0)
        # Golden Week boosts NCPI strongly positive
        self.assertGreater(by_id["mainland_golden_week"]["daily_avg_effect"], 0)
        # Shenzhen IVS multiple-entry resumption lifts Mainland visitor arrivals
        self.assertGreater(by_id["shenzhen_ivs_resumption"]["daily_avg_effect"], 0)
        # Super Typhoon Saola + Black Rain suppresses visitor arrivals
        self.assertLess(by_id["severe_weather_t8_black_rain"]["daily_avg_effect"], 0)

    def test_category_elasticity_hierarchy(self) -> None:
        by_cat = {e["retail_category"]: e for e in self.elasticities}
        for cat in RETAIL_CATEGORIES:
            self.assertIn(cat, by_cat)
            self.assertGreater(by_cat[cat]["r2"], 0.5)
        # Supermarkets suffer stronger negative northbound leakage than luxury/cosmetics tourist offset
        self.assertLess(by_cat["Supermarkets"]["nb_leakage_elasticity"], 0)
        self.assertGreater(
            by_cat["Jewellery, Watches & Luxury"]["inbound_vis_elasticity"],
            by_cat["Supermarkets"]["inbound_vis_elasticity"],
        )
        self.assertGreater(
            by_cat["Medicines & Cosmetics"]["inbound_vis_elasticity"],
            by_cat["Supermarkets"]["inbound_vis_elasticity"],
        )

    def test_simulator_directionality_and_ci_bounds(self) -> None:
        lookup = {str(e["retail_category"]): e for e in self.elasticities}

        # 1. Supermarkets on 4-Day Easter Exodus -> negative sales impact
        sup_easter = simulate_store_scenario(
            "Supermarkets",
            "4-Day Easter / Ching Ming Exodus",
            "Clear / Mild Weather",
            elasticity_lookup=lookup,
        )
        self.assertLess(sup_easter.predicted_sales_pct, 0)
        self.assertLess(sup_easter.ci_90_low_pct, sup_easter.predicted_sales_pct)
        self.assertGreater(sup_easter.ci_90_high_pct, sup_easter.predicted_sales_pct)
        self.assertLessEqual(sup_easter.recommended_shift_staff, sup_easter.baseline_shift_staff)

        # 2. Jewellery on Mainland Golden Week -> strong positive sales & staffing uplift
        jew_gw = simulate_store_scenario(
            "Jewellery, Watches & Luxury",
            "Mainland Golden Week (Labour / National Day)",
            "Clear / Mild Weather",
            elasticity_lookup=lookup,
        )
        self.assertGreater(jew_gw.predicted_sales_pct, 10.0)
        self.assertGreater(jew_gw.recommended_shift_staff, jew_gw.baseline_shift_staff)

        # 3. Typhoon Signal No. 8+ -> steep physical retail drop & skeleton roster
        wx_t8 = simulate_store_scenario(
            "Department Stores",
            "Regular Weekend (Fri-Sun)",
            "Typhoon Signal No. 8+ / Black Rainstorm",
            elasticity_lookup=lookup,
        )
        self.assertLess(wx_t8.predicted_sales_pct, -25.0)
        self.assertLess(wx_t8.recommended_shift_staff, wx_t8.baseline_shift_staff)

    def test_powerbi_star_schema_exports_exist_and_populated(self) -> None:
        expected_csvs = (
            "dim_date.csv",
            "dim_control_point.csv",
            "dim_retail_category.csv",
            "fact_daily_border_flow.csv",
            "fact_monthly_retail_ncpi.csv",
            "fact_checkpoint_mix.csv",
            "fact_causal_shocks.csv",
            "fact_category_elasticity.csv",
        )
        for fname in expected_csvs:
            p = PBI_EXPORT_DIR / fname
            self.assertTrue(p.exists(), f"Missing Power BI export {fname}")
            with p.open("r", encoding="utf-8") as f:
                rows = list(csv.reader(f))
            self.assertGreater(len(rows), 1, f"Power BI export {fname} has no data rows")
        self.assertTrue((PBI_EXPORT_DIR / "measures.dax").exists())
        self.assertTrue((PBI_EXPORT_DIR / "POWERBI_GUIDE.md").exists())

    def test_bilingual_i18n_coverage(self) -> None:
        from src.i18n import (
            CATEGORY_ZH,
            PERIOD_ZH,
            POLICY_ZH,
            SHOCK_ZH,
            UI_TEXT,
            WEATHER_ZH,
            localize_playbook,
            t,
        )
        from src.models.simulator import PERIOD_BORDER_SHOCKS, POLICY_REGIMES, WEATHER_SHOCKS

        self.assertEqual(set(UI_TEXT["en"].keys()), set(UI_TEXT["zh_HK"].keys()))
        for cat in RETAIL_CATEGORIES:
            self.assertIn(cat, CATEGORY_ZH)
        for per in PERIOD_BORDER_SHOCKS:
            self.assertIn(per, PERIOD_ZH)
        for wx in WEATHER_SHOCKS:
            self.assertIn(wx, WEATHER_ZH)
        for pol in POLICY_REGIMES:
            self.assertIn(pol, POLICY_ZH)
        for s in self.shocks:
            self.assertIn(s["shock_id"], SHOCK_ZH)
        self.assertNotEqual(t("page_title", "en"), t("page_title", "zh_HK"))
        self.assertNotEqual(
            localize_playbook("Typhoon Signal No. 8+ / Black Rainstorm", -40.0, "en"),
            localize_playbook("Typhoon Signal No. 8+ / Black Rainstorm", -40.0, "zh_HK"),
        )


if __name__ == "__main__":
    unittest.main()
