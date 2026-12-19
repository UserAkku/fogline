import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.dataset import build_hourly_samples, build_samples, evening_features  # noqa: E402
from core.metar import parse  # noqa: E402


def series(day: str, vis_by_hour: dict, temp=18.0, dew=9.0, wind=4):
    out = []
    base = dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc)
    for hour, vis in vis_by_hour.items():
        # local IST hour -> UTC
        ts = base + dt.timedelta(hours=hour - 5, minutes=-30)
        raw = f"VIDP {ts:%d%H%M}Z 2700{wind:02d}KT {vis:04d} BR NSC {int(temp):02d}/{int(dew):02d} Q1015 NOSIG"
        out.append(parse(raw, ts))
    return out


class DatasetTests(unittest.TestCase):
    def test_evening_features_ignore_anything_after_issue_hour(self):
        day = dt.date(2025, 12, 15)
        obs = series("2025-12-15", {12: 2000, 14: 1800, 16: 1500, 19: 400, 22: 200})
        feats, at_issue = evening_features(obs, day, 16)
        self.assertIsNotNone(feats)
        self.assertLessEqual(at_issue.ist().hour, 16)
        # a 19:00 fog bank must not leak into the 16:00 feature vector
        self.assertNotEqual(feats["vis_eve_km"], 0.4)

    def test_a_1630_report_cannot_enter_a_1600_forecast(self):
        # Regression: the evening window used to run to 16:59, so a 16:30
        # observation fed a forecast issued at 16:00. That is future data.
        day = dt.date(2025, 12, 15)
        base = series("2025-12-15", {12: 2000, 14: 1800, 15: 1700, 16: 1500})
        later = series("2025-12-15", {16: 900})
        # 16:30 IST, same hour, after the issue minute
        ts = dt.datetime(2025, 12, 15, 16, 30, tzinfo=dt.timezone(dt.timedelta(hours=5, minutes=30)))
        raw = f"VIDP {ts.astimezone(dt.timezone.utc):%d%H%M}Z 2700{4:02d}KT 0900 BR NSC 18/09 Q1015 NOSIG"
        later = [parse(raw, ts.astimezone(dt.timezone.utc))]
        with_later = evening_features(base + later, day, 16)
        without = evening_features(base, day, 16)
        self.assertEqual(with_later[0], without[0])
        self.assertEqual(with_later[1].ist().minute, 0)

    def test_label_uses_the_morning_window_only(self):
        obs = series("2025-12-14", {12: 2000, 14: 1800, 16: 1500})
        obs += series("2025-12-15", {2: 5000, 5: 300, 6: 200, 7: 400, 9: 800, 13: 5000})
        samples = build_samples(obs, issue_hour=16)
        day = [s for s in samples if s["date"] == "2025-12-15"]
        self.assertEqual(len(day), 1)
        self.assertEqual(day[0]["fog"], 1)
        self.assertAlmostEqual(day[0]["morning_min_km"], 0.2, places=3)

    def test_afternoon_fog_does_not_count_as_a_morning(self):
        obs = series("2025-12-14", {12: 2000, 14: 1800, 16: 1500})
        obs += series("2025-12-15", {5: 5000, 6: 4000, 7: 3000, 9: 5000, 15: 200})
        samples = build_samples(obs, issue_hour=16)
        day = [s for s in samples if s["date"] == "2025-12-15"][0]
        self.assertEqual(day["fog"], 0)

    def test_hourly_rows_carry_lead_time(self):
        obs = series("2025-12-14", {12: 2000, 14: 1800, 16: 1500})
        obs += series("2025-12-15", {2: 5000, 5: 300, 6: 200, 7: 400, 9: 800})
        rows = build_hourly_samples(obs, issue_hour=16)
        self.assertTrue(rows)
        for r in rows:
            self.assertGreaterEqual(r["features"]["hour_offset"], 2)
            self.assertLessEqual(r["features"]["hour_offset"], 22)


if __name__ == "__main__":
    unittest.main()
