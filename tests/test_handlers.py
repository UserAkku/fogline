"""The Lambda entry points, exercised without AWS.

These catch the deployment-day failures that unit tests on core/ cannot see:
a handler path that does not import, a route that returns the wrong shape, or
an environment variable the function cannot live without.
"""
import datetime as dt
import importlib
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
