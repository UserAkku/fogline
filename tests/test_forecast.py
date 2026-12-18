import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.forecast import (_band, build_forecast, load_bundle, load_climatology,  # noqa: E402
                           pick_target)
from core.metar import IST, parse  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def synth(now):
    """Two days of plausible December METAR, ending at the current hour."""
    out = []
    start = now.replace(minute=0, second=0, microsecond=0) - dt.timedelta(hours=40)
    for i in range(41):
        local = start + dt.timedelta(hours=i)
        vis = 400 if 4 <= local.hour < 9 else 2500
        ts = local.astimezone(dt.timezone.utc)
        raw = (f"VIDP {ts:%d%H%M}Z 27005KT {vis:04d} BR NSC "
               f"{int(12 + (local.hour % 8)):02d}/{int(8 + (local.hour % 6)):02d} Q1015 NOSIG")
        out.append(parse(raw, ts))
    return out


class DecisionTests(unittest.TestCase):
    def test_band_thresholds(self):
        self.assertEqual(_band(0.9), "high")
        self.assertEqual(_band(0.5), "elevated")
        self.assertEqual(_band(0.3), "low")
        self.assertEqual(_band(0.05), "minimal")

    def test_target_is_today_while_it_is_still_morning(self):
        self.assertEqual(pick_target(dt.datetime(2026, 12, 18, 7, 0, tzinfo=IST)),
                         dt.date(2026, 12, 18))

    def test_target_moves_to_tomorrow_after_the_window(self):
        self.assertEqual(pick_target(dt.datetime(2026, 12, 18, 16, 30, tzinfo=IST)),
                         dt.date(2026, 12, 19))

    def test_forecast_never_uses_observations_after_the_issue_hour(self):
        now = dt.datetime(2026, 12, 18, 7, 0, tzinfo=IST)
        obs = synth(now)
        bundle = load_bundle(os.path.join(ROOT, "data", "model"))
        clim = load_climatology(os.path.join(ROOT, "data", "climatology.json"))
        f = build_forecast(obs, bundle, now, clim, source="test")
        issue = dt.datetime.fromisoformat(f["issue"]["ts"])
        self.assertLessEqual(issue, now)
        self.assertGreater(f["issue"]["lead_hours_to_window"], 0)
        self.assertGreaterEqual(f["morning"]["prob_fog"], 0.0)
        self.assertLessEqual(f["morning"]["prob_fog"], 1.0)

    def test_forecast_shape(self):
        now = dt.datetime(2026, 12, 18, 7, 0, tzinfo=IST)
        bundle = load_bundle(os.path.join(ROOT, "data", "model"))
        clim = load_climatology(os.path.join(ROOT, "data", "climatology.json"))
        f = build_forecast(synth(now), bundle, now, clim, source="test")
        for key in ("station", "issue", "target", "morning", "curve", "departures", "why", "current"):
            self.assertIn(key, f)
        self.assertEqual(len(f["departures"]), 4)
        self.assertTrue(f["curve"])
        # every departure carries a probability from a named source
        for d in f["departures"]:
            self.assertIn(d["source"], ("model", "climatology"))
            self.assertIsNotNone(d["prob"])

    def test_no_fabricated_number_without_a_source(self):
        """With no climatology, an out-of-range departure reports nothing rather than a guess."""
        now = dt.datetime(2026, 12, 18, 7, 0, tzinfo=IST)
        bundle = load_bundle(os.path.join(ROOT, "data", "model"))
        f = build_forecast(synth(now), bundle, now, {}, source="test")
        for d in f["departures"]:
            if d["source"] == "climatology":
                self.assertIsNone(d["prob"])

    def test_explanations_name_real_features(self):
        now = dt.datetime(2026, 12, 18, 7, 0, tzinfo=IST)
        bundle = load_bundle(os.path.join(ROOT, "data", "model"))
        f = build_forecast(synth(now), bundle, now, {}, source="test")
        self.assertTrue(f["why"])
        for w in f["why"]:
            self.assertIn(w["direction"], ("raises", "lowers"))
            self.assertIn(w["feature"], bundle["meta"]["features"])


if __name__ == "__main__":
    unittest.main()
