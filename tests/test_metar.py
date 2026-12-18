import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.metar import IST, parse  # noqa: E402


def obs(raw, when="2025-12-15 12:30"):
    ts = dt.datetime.strptime(when, "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc)
    return parse(raw, ts)


class MetarParseTests(unittest.TestCase):
    def test_fog_report(self):
        o = obs("VIDP 151230Z 00000KT 0050 R27/0400 FG VV002 08/08 Q1015 NOSIG")
        self.assertEqual(o.vis_m, 50)
        self.assertEqual(o.rvr_min_m, 400)
        self.assertTrue(o.has_fog)
        self.assertEqual(o.spread, 0.0)
        self.assertEqual(o.wind_kt, 0.0)

    def test_cavok_means_ten_km(self):
        o = obs("VIDP 151230Z 27005KT CAVOK 22/07 Q1015 NOSIG")
        self.assertEqual(o.vis_m, 9999)
        self.assertEqual(o.oktas, 0)

    def test_negative_temperatures(self):
        o = obs("VIDP 151230Z 09003KT 1500 BR NSC M01/M03 Q1020 NOSIG")
        self.assertEqual(o.temp_c, -1.0)
        self.assertEqual(o.dew_c, -3.0)
        self.assertEqual(o.spread, 2.0)

    def test_cloud_layers_and_base(self):
        o = obs("VIDP 151230Z 27005KT 3000 HZ SCT020 BKN080 18/09 Q1015 NOSIG")
        self.assertEqual(o.oktas, 5)
        self.assertEqual(o.lowest_cloud_ft, 2000)
        self.assertTrue(o.has_haze)

    def test_trend_groups_are_not_weather(self):
        o = obs("VIDP 151230Z 27005KT 2000 BR NSC 09/07 Q1015 TEMPO 1500 BR NOSIG")
        self.assertNotIn("NOSIG", o.weather)
        self.assertNotIn("TEMPO", o.weather)

    def test_missing_groups_do_not_raise(self):
        o = obs("VIDP 151230Z /////KT //// // ////// 09/07 Q1015")
        self.assertIsNone(o.vis_m)

    def test_ist_conversion(self):
        o = obs("VIDP 151230Z 27005KT 2000 BR NSC 09/07 Q1015 NOSIG")
        self.assertEqual(o.ist().hour, 18)


if __name__ == "__main__":
    unittest.main()
