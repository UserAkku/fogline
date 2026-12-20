"""The Lambda entry points, exercised without AWS.

These catch the deployment-day failures that unit tests on core/ cannot see:
a handler path that does not import, a route that returns the wrong shape, or
an environment variable the function cannot live without.
"""
import datetime as dt
import importlib
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.metar import IST, parse  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def synth_obs(now):
    out = []
    start = now.replace(minute=0, second=0, microsecond=0) - dt.timedelta(hours=40)
    for i in range(41):
        local = start + dt.timedelta(hours=i)
        vis = 500 if 4 <= local.hour < 9 else 2200
        ts = local.astimezone(dt.timezone.utc)
        raw = (f"VIDP {ts:%d%H%M}Z 27005KT {vis:04d} BR NSC "
               f"{int(12 + local.hour % 8):02d}/{int(8 + local.hour % 6):02d} Q1015 NOSIG")
        out.append(parse(raw, ts))
    return out


class PredictHandlerTests(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime.now(IST)
        os.environ.setdefault("OBS_TABLE", "test-observations")
        self.mod = importlib.import_module("services.predict.handler")

    def test_forecast_route_returns_200_and_the_contract(self):
        with mock.patch.object(self.mod, "_observations", return_value=synth_obs(self.now)), \
             mock.patch.object(self.mod, "build_outlook", return_value=[]):
            event = {"requestContext": {"http": {"path": "/api/forecast"}}}
            res = self.mod.handler(event, None)
        self.assertEqual(res["statusCode"], 200)
        import json
        body = json.loads(res["body"])
        for key in ("forecast", "outlook", "backtest"):
            self.assertIn(key, body)
        self.assertIn("health", body["forecast"])
        self.assertIn("prob_fog", body["forecast"]["morning"])

    def test_payload_v1_shape_is_routed_too(self):
        """A REST/HTTP payload 1.0 event carries path/httpMethod, not rawPath."""
        with mock.patch.object(self.mod, "_observations", return_value=synth_obs(self.now)), \
             mock.patch.object(self.mod, "build_outlook", return_value=[]):
            event = {"path": "/api/forecast", "httpMethod": "GET", "version": "1.0"}
            res = self.mod.handler(event, None)
        self.assertEqual(res["statusCode"], 200)
        self.assertIn("forecast", __import__("json").loads(res["body"]))

    def test_stage_prefixed_path_is_routed(self):
        """Payload 1.0 with a named stage sends "/prod/api/health"."""
        res = self.mod.handler({"path": "/prod/api/health", "httpMethod": "GET",
                                "requestContext": {"stage": "prod"}}, None)
        self.assertEqual(res["statusCode"], 200)
        self.assertIn("ok", __import__("json").loads(res["body"]))

    def test_unknown_route_is_404_not_a_forecast(self):
        res = self.mod.handler({"path": "/nope", "httpMethod": "GET"}, None)
        self.assertEqual(res["statusCode"], 404)

    def test_health_route(self):
        res = self.mod.handler({"rawPath": "/api/health"}, None)
        self.assertEqual(res["statusCode"], 200)

    def test_health_reports_how_old_the_feed_is(self):
        """A judge asking /api/health must learn whether the number is current."""
        with mock.patch.object(self.mod, "_observations", return_value=synth_obs(self.now)):
            res = self.mod.handler({"rawPath": "/api/health"}, None)
        body = json.loads(res["body"])
        self.assertEqual(res["statusCode"], 200)
        self.assertTrue(body["ok"])
        self.assertEqual(body["feed"]["state"], "fresh")
        self.assertIsInstance(body["feed"]["age_minutes"], int)
        self.assertIn("last_observation", body["feed"])
        self.assertIn("issued", body)

    def test_health_says_so_when_the_observations_are_unreadable(self):
        with mock.patch.object(self.mod, "_observations", side_effect=RuntimeError("table gone")):
            res = self.mod.handler({"rawPath": "/api/health"}, None)
        body = json.loads(res["body"])
        self.assertEqual(res["statusCode"], 200)
        self.assertFalse(body["ok"])
        self.assertEqual(body["feed"]["state"], "unavailable")

    def test_forecast_for_another_date_is_404_not_this_morning(self):
        """One issue is published at a time; answering another date would be a lie."""
        with mock.patch.object(self.mod, "_observations", return_value=synth_obs(self.now)), \
             mock.patch.object(self.mod, "build_outlook", return_value=[]):
            event = {"rawPath": "/api/forecast", "queryStringParameters": {"date": "2099-01-01"}}
            res = self.mod.handler(event, None)
        body = json.loads(res["body"])
        self.assertEqual(res["statusCode"], 404)
        self.assertIn("issued_for", body)

    def test_missing_observations_is_a_503_not_a_crash(self):
        with mock.patch.object(self.mod, "_observations", return_value=[]):
            res = self.mod.handler({"rawPath": "/api/forecast"}, None)
        self.assertEqual(res["statusCode"], 503)
        self.assertIn("error", __import__("json").loads(res["body"]))

    def test_scheduled_event_returns_an_issue_summary(self):
        with mock.patch.object(self.mod, "_observations", return_value=synth_obs(self.now)), \
             mock.patch.object(self.mod, "build_outlook", return_value=[]):
            out = self.mod.handler({"source": "aws.events"}, None)
        self.assertIn("prob_fog", out)
        self.assertIn("target", out)


class LoggingTests(unittest.TestCase):
    """The AWS proof beat reads these lines on camera, so they must exist."""

    def setUp(self):
        os.environ.setdefault("OBS_TABLE", "test-observations")
        self.mod = importlib.import_module("services.predict.handler")

    def test_request_logs_one_readable_line(self):
        with mock.patch.object(self.mod, "_observations", return_value=synth_obs(dt.datetime.now(IST))), \
             mock.patch.object(self.mod, "build_outlook", return_value=[]), \
             self.assertLogs("fogline", level="INFO") as logs:
            self.mod.handler({"path": "/api/forecast", "httpMethod": "GET"}, None)
        line = [m for m in logs.output if "route=/api/forecast" in m][0]
        self.assertIn("headline=", line)
        self.assertIn("model=", line)

    def test_issue_logs_one_readable_line(self):
        with mock.patch.object(self.mod, "_observations", return_value=synth_obs(dt.datetime.now(IST))), \
             mock.patch.object(self.mod, "build_outlook", return_value=[]), \
             mock.patch.object(self.mod, "_store_prediction", return_value=True), \
             self.assertLogs("fogline", level="INFO") as logs:
            self.mod.handler({"source": "aws.events"}, None)
        line = [m for m in logs.output if "issue target=" in m][0]
        self.assertIn("stored=True", line)
        self.assertIn("model=", line)


class IngestHandlerTests(unittest.TestCase):
    def test_ingest_writes_what_it_fetched(self):
        os.environ.setdefault("OBS_TABLE", "test-observations")
        mod = importlib.import_module("services.ingest.handler")
        obs = synth_obs(dt.datetime.now(IST))
        fake_store = mock.MagicMock()
        fake_store.put_many.return_value = len(obs)
        with mock.patch.object(mod, "fetch_live", return_value=(obs, "test")), \
             mock.patch.object(mod, "DynamoObservations", return_value=fake_store):
            out = mod.handler({}, None)
        self.assertEqual(out["ingested"], len(obs))
        self.assertEqual(out["source"], "test")
        fake_store.put_many.assert_called_once()


if __name__ == "__main__":
    unittest.main()


class PublishedIssueTests(unittest.TestCase):
    """A stored issue must not outlive the model that produced it."""

    def setUp(self):
        self.now = dt.datetime.now(IST)
        os.environ.setdefault("OBS_TABLE", "test-observations")
        self.mod = importlib.import_module("services.predict.handler")

    def test_a_stored_issue_from_another_model_is_ignored(self):
        fake_table = mock.MagicMock()
        fake_table.get_item.return_value = {"Item": {
            "prob_fog": "0.534", "issued_at": "2026-12-18T16:00:00+05:30",
            "band": "elevated", "model_version": "deadbeef0000"}}
        with mock.patch.object(self.mod, "_pred_table", return_value=fake_table):
            self.assertIsNone(self.mod._published({"station": {"icao": "VIDP"},
                                                   "target": {"date": "2026-12-19"}}))

    def test_a_stored_issue_from_this_model_is_used_whole(self):
        snapshot = {"station": {"icao": "VIDP"},
                    "target": {"date": "2026-12-19", "window": "04:00-10:00 IST"},
                    "issue": {"ts": "2026-12-18T16:00:00+05:30"},
                    "morning": {"prob_fog": 0.42, "band": "elevated"},
                    "curve": [{"hour": "04:00", "prob": 0.2}]}
        fake_table = mock.MagicMock()
        fake_table.get_item.return_value = {"Item": {
            "prob_fog": "0.42", "issued_at": "2026-12-18T16:00:00+05:30",
            "band": "elevated", "model_version": self.mod.model_version(),
            "snapshot": json.dumps(snapshot)}}
        with mock.patch.object(self.mod, "_pred_table", return_value=fake_table):
            got = self.mod._published({"station": {"icao": "VIDP"}, "target": {"date": "2026-12-19"}})
        self.assertEqual(got, snapshot)
        self.assertEqual(got["curve"][0]["prob"], 0.2)

    def test_a_published_issue_still_shows_the_airport_now(self):
        """The issued number is frozen; the "now at the airport" panel is not."""
        snapshot = {"station": {"icao": "VIDP"},
                    "target": {"date": "2026-12-19", "window": "04:00-10:00 IST"},
                    "issue": {"ts": "2026-12-18T16:00:00+05:30"},
                    "morning": {"prob_fog": 0.42, "band": "elevated"},
                    "current": {"label": "15:00 IST", "vis_km": 1.2},
                    "curve": [{"hour": "04:00", "prob": 0.2}]}
        with mock.patch.object(self.mod, "_observations", return_value=synth_obs(self.now)), \
             mock.patch.object(self.mod, "build_outlook", return_value=[]), \
             mock.patch.object(self.mod, "_published", return_value=snapshot):
            res = self.mod.handler({"rawPath": "/api/forecast"}, None)
        body = json.loads(res["body"])["forecast"]
        self.assertEqual(body["morning"]["prob_fog"], 0.42)
        self.assertNotEqual(body["current"]["label"], "15:00 IST")

    def test_a_headline_without_its_curve_is_ignored(self):
        # Older rows stored only prob_fog and band. Serving that number beside
        # a freshly computed curve is the contradiction this guards against.
        fake_table = mock.MagicMock()
        fake_table.get_item.return_value = {"Item": {
            "prob_fog": "0.42", "issued_at": "2026-12-18T16:00:00+05:30",
            "band": "elevated", "model_version": self.mod.model_version()}}
        with mock.patch.object(self.mod, "_pred_table", return_value=fake_table):
            self.assertIsNone(self.mod._published({"station": {"icao": "VIDP"},
                                                   "target": {"date": "2026-12-19"}}))

    def test_the_stored_issue_carries_the_version(self):
        fake_table = mock.MagicMock()
        with mock.patch.object(self.mod, "_pred_table", return_value=fake_table):
            self.mod._store_prediction({
                "station": {"icao": "VIDP"},
                "target": {"date": "2026-12-19", "window": "04:00-10:00 IST"},
                "issue": {"ts": "2026-12-18T16:00:00+05:30", "lead_hours_to_window": 12.0},
                "morning": {"prob_fog": 0.37, "prob_lvp": None, "band": "low"},
                "health": {"state": "fresh"},
            })
        item = fake_table.put_item.call_args.kwargs["Item"]
        self.assertEqual(item["model_version"], self.mod.model_version())
