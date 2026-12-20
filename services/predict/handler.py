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

import logging

from core.fingerprint import model_version as _fingerprint
from core.forecast import build_forecast, data_health, load_bundle, load_climatology, pick_target
from core.ingest import ist_now
from core.outlook import build_outlook
from core.store import DynamoObservations

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATION_ICAO = os.environ.get("STATION", "VIDP")
_bundle = None

logger = logging.getLogger("fogline")
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))


def model_version() -> str:
    """A fingerprint of the artifacts, so a stored issue can be checked.

    Without this, a stored prediction outlives the model that made it and the
    API keeps serving yesterday's number with today's code.
    """
    return _fingerprint(ROOT)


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


def _pred_table():
    """The issued-forecast table, or None when it is not configured."""
    name = os.environ.get("PRED_TABLE")
    if not name:
        return None
    try:
        import boto3

        return boto3.resource("dynamodb", region_name=os.environ.get("AWS_REGION")).Table(name)
    except Exception:  # noqa: BLE001 - a missing table must not take the API down
        return None


def _store_prediction(forecast: dict) -> bool:
    """Record the issue so a later page view reads the same number."""
    table = _pred_table()
    if table is None:
        return False
    try:
        table.put_item(Item={
            "station": forecast["station"]["icao"],
            "target_date": forecast["target"]["date"],
            "issued_at": forecast["issue"]["ts"],
            "prob_fog": str(round(forecast["morning"]["prob_fog"], 4)),
            "prob_lvp": str(round(forecast["morning"]["prob_lvp"], 4))
            if forecast["morning"].get("prob_lvp") is not None else "none",
            "band": forecast["morning"]["band"],
            "lead_hours": str(forecast["issue"]["lead_hours_to_window"]),
            "health": forecast["health"]["state"],
            "model_version": model_version(),
            "window": forecast["target"]["window"],
            # The whole issued forecast, not just the headline: a later page
            # view must show the curve that belongs to the published number.
            "snapshot": json.dumps(forecast, separators=(",", ":")),
        })
        return True
    except Exception:  # noqa: BLE001
        return False


def _published(forecast: dict):
    """If an issue is already stored for this target, prefer it over recomputing."""
    table = _pred_table()
    if table is None:
        return None
    try:
        res = table.get_item(Key={"station": forecast["station"]["icao"],
                                  "target_date": forecast["target"]["date"]})
        item = res.get("Item")
        if not item:
            return None
        if item.get("model_version") != model_version():
            # Written by a different model: recompute instead of trusting it.
            return None
        raw = item.get("snapshot")
        if not raw:
            # Older rows carry only the headline. Without the curve that made
            # it, serving it would put one computation beside another.
            return None
        try:
            return json.loads(raw)
        except Exception:  # noqa: BLE001
            return None
    except Exception:  # noqa: BLE001
        return None


def _forecast():
    obs = _observations()
    if not obs:
        raise RuntimeError("no observations in the table yet: run the ingest function")
    clim = load_climatology(os.path.join(ROOT, "data", "climatology.json"))
    forecast = build_forecast(obs, _model(), ist_now(), clim, source="aws")
    published = _published(forecast)
    if published:
        # Return the issued snapshot whole, so the headline and the curve on
        # the page always come from the same computation. Only the live feed
        # state and the render time are refreshed.
        out = dict(published)
        out["health"] = forecast["health"]
        # "Now at the airport" is live state, not part of the issued number.
        # Frozen at issue time it told a reader the airport was reporting
        # 15:00 conditions while health said the feed was current at 19:00.
        out["current"] = forecast.get("current", out.get("current"))
        out["generated_at"] = forecast["generated_at"]
        out["source"] = "aws (published issue)"
        out["published"] = {"issued_at": published.get("issue", {}).get("ts"),
                            "model_version": model_version()}
        return out
    return forecast


def _json(status: int, payload: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
        "body": json.dumps(payload, default=str),
    }


def _route(event: dict) -> str | None:
    """The request path, whichever API Gateway payload shape arrives.

    HTTP API payload 2.0 puts it in requestContext.http.path and rawPath;
    payload 1.0 (and REST APIs) put it in path. Reading all three is the
    difference between answering the request and falling through to the
    scheduled branch.
    """
    ctx = event.get("requestContext") or {}
    http = ctx.get("http") or {}
    route = http.get("path") or event.get("rawPath") or event.get("path")
    # Payload 1.0 puts the stage in the path ("/prod/api/health"); the routes
    # below are written without it, so drop it before matching.
    stage = ctx.get("stage")
    if route and stage and route.startswith("/" + stage + "/"):
        route = route[len(stage) + 1:]
    return route


def handler(event, context):  # noqa: ARG001
    route = _route(event)
    if route in ("/api/forecast", "/forecast"):
        try:
            forecast = _forecast()
        except Exception as exc:  # noqa: BLE001
            return _json(503, {"error": str(exc)})
        asked = (event.get("queryStringParameters") or {}).get("date")
        if asked and asked != forecast["target"]["date"]:
            # One issue is published at a time. Answering a request for another
            # morning with this morning's number would be a quiet lie.
            return _json(404, {
                "error": f"no issued forecast for {asked}",
                "issued_for": forecast["target"]["date"],
                "note": "Fogline publishes one forecast at 16:00 IST each day, for the next morning.",
            })
        outlook = []
        try:
            outlook = build_outlook(_model(), days=7)
        except Exception as exc:  # noqa: BLE001
            forecast["outlook_error"] = str(exc)
        with open(os.path.join(ROOT, "reports", "backtest.json"), encoding="utf-8") as fh:
            backtest = json.load(fh)
        m = forecast["morning"]
        logger.info(
            "request route=%s station=%s source=%s headline=%.3f band=%s peak_hour=%s "
            "obs_age_min=%s model=%s",
            route, forecast["station"]["icao"], forecast["source"], m["prob_fog"], m["band"],
            m.get("peak_hour"), forecast["health"]["age_minutes"], model_version(),
        )
        return _json(200, {
            "forecast": forecast,
            "model_version": model_version(),
            "outlook": outlook,
            "outlook_backtest": backtest["heads"].get("outlook_1000m"),
            "backtest": backtest,
        })
    if route in ("/api/backtest", "/backtest"):
        with open(os.path.join(ROOT, "reports", "backtest.json"), encoding="utf-8") as fh:
            return _json(200, json.load(fh))
    if route == "/api/health":
        now = ist_now()
        payload = {
            "ok": True,
            "time": dt.datetime.now(dt.timezone.utc).isoformat(),
            "model_version": model_version(),
        }
        try:
            obs = _observations()
            latest = obs[-1] if obs else None
            payload["feed"] = data_health(latest, now, "")
            payload["observations"] = len(obs)
        except Exception as exc:  # noqa: BLE001
            payload["ok"] = False
            payload["feed"] = {"state": "unavailable", "note": f"observations unreadable: {exc}"}
        try:
            target = pick_target(now)
            published = _published({"station": {"icao": STATION_ICAO},
                                    "target": {"date": target.isoformat()}})
            if published:
                payload["issued"] = {
                    "target_date": published.get("target", {}).get("date"),
                    "issued_at": published.get("issue", {}).get("ts"),
                    "prob_fog": published.get("morning", {}).get("prob_fog"),
                }
            else:
                payload["issued"] = None
        except Exception as exc:  # noqa: BLE001
            payload["issued"] = None
            payload["issue_error"] = str(exc)
        return _json(200, payload)

    if route not in (None, ""):
        # An HTTP request we do not serve: say so instead of issuing a forecast.
        return _json(404, {"error": f"no route for {route}"})

    # EventBridge: the scheduled evening issue. This is the write that makes the
    # 16:00 number the one everybody sees later.
    forecast = _forecast()
    stored = _store_prediction(forecast)
    m = forecast["morning"]
    logger.info(
        "issue target=%s headline=%.3f band=%s peak_hour=%s model=%s stored=%s lead_h=%.1f",
        forecast["target"]["date"], m["prob_fog"], m["band"], m.get("peak_hour"),
        model_version(), stored, forecast["issue"]["lead_hours_to_window"],
    )
    return {"issued": forecast["issue"]["ts"], "target": forecast["target"]["date"],
            "prob_fog": forecast["morning"]["prob_fog"], "stored": stored,
            "model_version": model_version()}
