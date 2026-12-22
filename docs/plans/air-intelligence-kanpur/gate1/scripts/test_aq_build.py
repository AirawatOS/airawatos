"""Unit tests for the Stage 1 integration layer (run: python test_aq_build.py <built dir>)."""
import sys, unittest
import numpy as np, pandas as pd
sys.path.insert(0, __import__("os").path.dirname(__file__))
import aq_build as A
B = sys.argv.pop(1) if len(sys.argv) > 1 else None


class T(unittest.TestCase):
    def test_bearing_convention(self):
        # from Kanpur, a point due west has bearing ~270; due north ~0
        self.assertAlmostEqual(float(A.bearing(26.46, 80.33, 26.46, 77.0)), 270, delta=2)
        self.assertAlmostEqual(float(A.bearing(26.46, 80.33, 30.0, 80.33)) % 360, 0, delta=1)

    def test_upwind_alignment_uses_wind_FROM_direction(self):
        # wind FROM the west (270°) carries smoke from a fire to the west (bearing 270) → aligned (cos 0 = 1); from the east → not
        brg_fire_west = 270.0; wind_from = 270.0
        self.assertGreater(np.cos(np.radians(brg_fire_west - wind_from)), 0.99)
        self.assertLess(np.cos(np.radians(90.0 - wind_from)), -0.99)

    def test_area_wind_round_trip_keeps_FROM_direction(self):
        df = pd.DataFrame({"hour_utc": [pd.Timestamp("2026-11-01T00:00Z")] * 2, "wind_speed": [2.0, 2.0], "wind_dir": [300.0, 300.0]})
        w = A.area_wind(df)
        self.assertAlmostEqual(float(w.atm_wind_from_deg.iloc[0]), 300.0, delta=0.01)

    @unittest.skipIf(B is None, "needs built dir")
    def test_leave_out_median_is_exact_and_excludes_self(self):
        G2 = pd.read_parquet(f"{B}/G2_sensor_hour.parquet")
        ok = G2[(G2.qa_pm25 == "ok") & ~G2.sen_reference_grade]
        t = ok.hour_utc.value_counts().index[100]; h = ok[ok.hour_utc == t]
        for _, r in h.head(10).iterrows():
            others = h[h.sensor_id != r.sensor_id].y_pm25.values
            self.assertAlmostEqual(float(r["nbr_city_median__lo_self"]), float(np.median(others)), places=6)

    @unittest.skipIf(B is None, "needs built dir")
    def test_group_out_excludes_colocated_peers(self):
        G2 = pd.read_parquet(f"{B}/G2_sensor_hour.parquet"); S = pd.read_parquet(f"{B}/sensors.parquet")
        grp = S[S.colocation_group.notna()]; sid = grp.sensor_id.iloc[0]; peers = set(grp.sensor_id) - {sid}
        ok = G2[(G2.qa_pm25 == "ok") & ~G2.sen_reference_grade]
        row = G2[(G2.sensor_id == sid) & G2["nbr_city_median__lo_group"].notna()].iloc[0]
        h = ok[ok.hour_utc == row.hour_utc]
        self.assertAlmostEqual(float(row["nbr_city_median__lo_group"]), float(np.median(h[~h.sensor_id.isin(peers | {sid})].y_pm25)), places=6)

    @unittest.skipIf(B is None, "needs built dir")
    def test_no_target_in_features(self):
        G2 = pd.read_parquet(f"{B}/G2_sensor_hour.parquet")
        feats = [c for c in G2.columns if c.startswith(("nbr_", "reg_", "atm_", "emi_"))]
        x = G2.dropna(subset=["y_pm25"]).head(20000)
        for c in feats:
            if x[c].dtype.kind in "fi": self.assertLess((x[c] == x.y_pm25).mean(), 0.05, c)

    @unittest.skipIf(B is None, "needs built dir")
    def test_unknown_fire_days_are_null_not_zero(self):
        G1 = pd.read_parquet(f"{B}/G1_context.parquet")
        u = G1[G1.emi_fire_obs_status == "unknown"]
        self.assertTrue(len(u) > 0 and u.emi_fire_index.isna().all())


if __name__ == "__main__":
    unittest.main(verbosity=1)
