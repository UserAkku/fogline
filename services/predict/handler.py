"""Forecast API and the scheduled evening issue.

One function, two entry points, because they run the same code:
  - HTTP (API Gateway) for the site
  - EventBridge at 10:30 UTC (16:00 IST) for the daily issue, which also
    stores the prediction so later arrivals read a consistent number.
"""
from __future__ import annotations

import datetime as dt
import json
import os

from core.forecast import build_forecast, load_bundle, load_climatology
from core.ingest import ist_now
from core.outlook import build_outlook
from core.store import DynamoObservations

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_bundle = None


def _model():
    global _bundle
    if _bundle is None:
        _bundle = load_bundle(os.path.join(ROOT, "data", "model"))
    return _bundle


def _observations():
    store = DynamoObservations(
        os.environ["OBS_TABLE"],
        os.environ.get("ARCHIVE_BUCKET"),
        os.environ.get("AWS_REGION"),
    )
    return store.recent(hours=72)


def _forecast():
    obs = _observations()
    if not obs:
        raise RuntimeError("no observations in the table yet: run the ingest function")
    clim = load_climatology(os.path.join(ROOT, "data", "climatology.json"))
    return build_forecast(obs, _model(), ist_now(), clim, source="aws")


def _json(status: int, payload: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
        "body": json.dumps(payload, default=str),
    }


def handler(event, context):  # noqa: ARG001
    route = (event.get("requestContext") or {}).get("http", {}).get("path") or event.get("rawPath")
    if route in ("/api/forecast", "/forecast"):
        try:
            forecast = _forecast()
        except Exception as exc:  # noqa: BLE001
            return _json(503, {"error": str(exc)})
        outlook = []
        try:
            outlook = build_outlook(_model(), days=7)
        except Exception as exc:  # noqa: BLE001
            forecast["outlook_error"] = str(exc)
        with open(os.path.join(ROOT, "reports", "backtest.json"), encoding="utf-8") as fh:
            backtest = json.load(fh)
        return _json(200, {
            "forecast": forecast,
            "outlook": outlook,
            "outlook_backtest": backtest["heads"].get("outlook_1000m"),
            "backtest": backtest,
        })
    if route in ("/api/backtest", "/backtest"):
        with open(os.path.join(ROOT, "reports", "backtest.json"), encoding="utf-8") as fh:
            return _json(200, json.load(fh))
    if route == "/api/health":
        return _json(200, {"ok": True, "time": dt.datetime.now(dt.timezone.utc).isoformat()})

    # EventBridge: the scheduled evening issue.
    forecast = _forecast()
    return {"issued": forecast["issue"]["ts"], "target": forecast["target"]["date"],
            "prob_fog": forecast["morning"]["prob_fog"]}
