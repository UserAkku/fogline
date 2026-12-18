"""Turn observations into the decision a traveller actually needs."""
from __future__ import annotations

import datetime as dt
import json
import math
import os

from .dataset import evening_features
from .metar import IST, Observation
from .model import LogisticModel

STATION = {
    "icao": "VIDP",
    "name": "Delhi Indira Gandhi International",
    "city": "Delhi",
    "lat": 28.5562,
    "lon": 77.0849,
}
WINDOW = (4, 10)
DEPARTURES = [(6, 0), (9, 0), (14, 0), (20, 0)]


def load_bundle(model_dir: str) -> dict:
    with open(os.path.join(model_dir, "heads.json"), encoding="utf-8") as fh:
        heads = {k: LogisticModel.from_dict(v) for k, v in json.load(fh).items()}
    with open(os.path.join(model_dir, "meta.json"), encoding="utf-8") as fh:
        meta = json.load(fh)
    return {"heads": heads, "meta": meta,
            "window_calibration": load_window_calibration(model_dir)}


def load_window_calibration(model_dir: str) -> dict:
    path = os.path.join(model_dir, "window_calibration.json")
    if not os.path.exists(path):
        return {}
    return json.load(open(path, encoding="utf-8")).get("calibration", {})


def _logit(p: float) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def window_from_curve(curve: list[dict], calibration: dict, target_date: str) -> tuple[float, float] | None:
    """P(fog at any point in the window), from the hourly curve.

    Combining the hours assumes independence, which over-states a correlated
    event, so the combination is Platt-calibrated on the training seasons and
    then floored at the most likely single hour: the window probability can
    never be lower than its own peak hour.
    """
    hours = [c["prob"] for c in curve
             if c["ts"][:10] == target_date and WINDOW[0] <= int(c["ts"][11:13]) < WINDOW[1]]
    if not hours:
        return None
    combined = 1.0
    for p in hours:
        combined *= (1.0 - p)
    combined = 1.0 - combined
    a = calibration.get("a", 1.0)
    b = calibration.get("b", 0.0)
    calibrated = 1.0 / (1.0 + math.exp(-(a * _logit(combined) + b)))
    return calibrated, max(hours)


def load_climatology(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    return json.load(open(path, encoding="utf-8")).get("by_local_hour", {})


def _band(p: float) -> str:
    if p >= 0.7:
        return "high"
    if p >= 0.45:
        return "elevated"
    if p >= 0.2:
        return "low"
    return "minimal"


def _verdict(p: float) -> str:
    if p >= 0.7:
        return "Expect fog. Move the departure if the ticket allows it."
    if p >= 0.45:
        return "Fog is plausible. A later departure is meaningfully safer."
    if p >= 0.2:
        return "Mostly clear. Watch the evening update before you lock a seat."
    return "Clear. Fog is unlikely in this window."


def pick_target(now: dt.datetime) -> dt.date:
    """Today's morning while it is still the morning, otherwise tomorrow's.

    The evening issue lands at 16:00, which is 12 h before the next window, so
    either branch keeps the forecast inside the 12-18 h envelope it was
    validated on.
    """
    if now.hour < WINDOW[1]:
        return now.date()
    return (now + dt.timedelta(days=1)).date()


def issue_for_target(obs: list[Observation], target: dt.date, issue_hour: int = 16):
    """Evening features for a target morning, walking back if the evening is missing."""
    for back in range(0, 3):
        prev_day = target - dt.timedelta(days=1) - dt.timedelta(days=back)
        feats, at_issue = evening_features(obs, prev_day, issue_hour)
        if feats is not None:
            return feats, at_issue, back
    return None, None, None


def _curve(obs, bundle, feats, at_issue, target, now):
    hourly = bundle["heads"].get("hourly_1000m")
    if hourly is None:
        return []
    issue_local = at_issue.ist().replace(minute=0, second=0, microsecond=0)
    issue_local = issue_local.replace(hour=bundle["meta"].get("issue_hour_ist", 16))
    out = []
    start = issue_local + dt.timedelta(hours=2)
    end = dt.datetime.combine(target, dt.time(12, 0), tzinfo=IST)
    cursor = start
    observed = {o.ist().replace(minute=0, second=0, microsecond=0): o for o in obs if o.vis_m is not None}
    while cursor <= end:
        offset = (cursor - issue_local).total_seconds() / 3600.0
        row = dict(feats)
        row["hour_offset"] = max(2.0, min(22.0, offset))
        row["local_hour_sin"] = round(math.sin(2 * math.pi * cursor.hour / 24), 4)
        row["local_hour_cos"] = round(math.cos(2 * math.pi * cursor.hour / 24), 4)
        o = observed.get(cursor)
        out.append({
            "ts": cursor.isoformat(),
            "hour": cursor.strftime("%H:%M"),
            "day": cursor.strftime("%a %d %b"),
            "prob": round(hourly.predict_proba(row), 3),
            "observed_vis_km": round(o.vis_m / 1000, 2) if o and o.vis_m is not None else None,
            "observed_weather": " ".join(o.weather) if o else None,
        })
        cursor += dt.timedelta(hours=1)
    return out


def _departures(curve, clim, target):
    by_hour = {int(c["ts"][11:13]): c for c in curve if c["ts"][:10] == target.isoformat()}
    out = []
    for hour, minute in DEPARTURES:
        c = by_hour.get(hour)
        if c is not None:
            prob, source = c["prob"], "model"
        else:
            rate = clim.get(str(hour), {}).get("rate")
            prob, source = (rate if rate is not None else None), "climatology"
        out.append({
            "time": f"{hour:02d}:{minute:02d}",
            "prob": prob,
            "source": source,
            "band": _band(prob) if prob is not None else "unknown",
        })
    return out


def _why(model: LogisticModel, feats: dict, limit: int = 4):
    labels = {
        "spread_eve": "dewpoint spread at issue",
        "spread_min_eve": "driest moment of the evening",
        "spread_trend": "moistening rate after noon",
        "temp_eve": "evening temperature",
        "dewp_eve": "evening dewpoint",
        "wind_eve": "evening wind",
        "wind_max_eve": "strongest evening wind",
        "calm_frac": "share of calm evening hours",
        "cloud_oktas_eve": "evening cloud cover",
        "cloud_base_eve": "lowest evening cloud base",
        "vis_eve_km": "evening visibility",
        "impaired_eve": "mist already present",
        "night_hours": "length of the night",
        "prev_morning_km": "yesterday morning's visibility",
        "dec_day": "position in the fog season",
    }
    units = {
        "spread_eve": " °C", "spread_min_eve": " °C", "spread_trend": " °C", "temp_eve": " °C",
        "dewp_eve": " °C", "wind_eve": " kt", "wind_max_eve": " kt", "calm_frac": "%",
        "cloud_oktas_eve": "/8", "cloud_base_eve": " ft", "vis_eve_km": " km",
        "impaired_eve": "", "night_hours": " h", "prev_morning_km": " km", "dec_day": "",
    }
    def _fmt(name, value):
        if not isinstance(value, (int, float)):
            return str(value)
        if name == "calm_frac":
            return f"{round(value * 100)}%"
        if name == "impaired_eve":
            return "yes" if value else "no"
        return f"{value:g}{units.get(name, '')}"
    rows = []
    for name, contribution in model.contributions(feats)[:limit]:
        value = feats.get(name)
        rows.append({
            "feature": name,
            "label": labels.get(name, name),
            "value": _fmt(name, value),
            "direction": "raises" if contribution > 0 else "lowers",
            "weight": round(contribution, 2),
        })
    return rows


FRESH_MINUTES = 90        # beyond this the live feed is late
DEAD_MINUTES = 360        # beyond this there is no current forecast at all


def data_health(latest: Observation | None, now: dt.datetime, issue_label: str) -> dict:
    """How much the answer can be trusted right now.

    A forecast built on a dead feed is not a forecast; the page has to say so
    instead of printing a number that looks live.
    """
    if latest is None:
        return {"state": "unavailable", "age_minutes": None, "last_observation": None,
                "last_good_issue": issue_label,
                "note": "No observations available."}
    age = round((now - latest.ist()).total_seconds() / 60)
    if age <= FRESH_MINUTES:
        state = "fresh"
        note = f"Live feed current: last report {latest.ist():%H:%M} IST."
    elif age <= DEAD_MINUTES:
        state = "stale"
        note = (f"Live feed is late: the last report is {latest.ist():%H:%M} IST, "
                f"{age // 60} h {age % 60:02d} m ago. This is the last issued forecast, not a current one.")
    else:
        state = "unavailable"
        note = (f"No current forecast: the feed has been down since {latest.ist():%d %b, %H:%M} IST. "
                f"The last issued forecast is shown for reference.")
    return {
        "state": state,
        "age_minutes": age,
        "last_observation": latest.ist().isoformat(),
        "last_good_issue": issue_label,
        "note": note,
        "fresh_minutes": FRESH_MINUTES,
        "dead_minutes": DEAD_MINUTES,
    }


def build_forecast(obs: list[Observation], bundle: dict, now: dt.datetime | None = None,
                   clim: dict | None = None, source: str = "live") -> dict:
    now = now or dt.datetime.now(IST)
    target = pick_target(now)
    feats, at_issue, back = issue_for_target(obs, target, bundle["meta"].get("issue_hour_ist", 16))
    if feats is None:
        raise RuntimeError("no evening observation available to build features from")
    heads = bundle["heads"]
    model_prob = heads["fog_1000m"].predict_proba(feats)
    lvp_prob = heads["lvp_550m"].predict_proba(feats) if "lvp_550m" in heads else None
    curve = _curve(obs, bundle, feats, at_issue, target, now)
    derived = window_from_curve(curve, bundle.get("window_calibration") or {}, target.isoformat())
    if derived is not None:
        calibrated, peak = derived
        morning_prob = max(calibrated, peak)
        headline_method = "hourly curve, calibrated, floored at the peak hour"
    else:
        morning_prob = model_prob
        headline_method = "window model"
    latest = obs[-1] if obs else None
    issue_local = at_issue.ist()
    window_start = dt.datetime.combine(target, dt.time(*WINDOW[:1]), tzinfo=IST)
    lead = round((window_start - issue_local).total_seconds() / 3600, 1)
    return {
        "station": STATION,
        "health": data_health(latest, now, issue_local.strftime("%d %b, %H:%M IST")),
        "generated_at": now.isoformat(),
        "source": source,
        "issue": {
            "ts": issue_local.isoformat(),
            "label": issue_local.strftime("%d %b, %H:%M IST"),
            "lead_hours_to_window": lead,
            "days_back": back,
            "validated_envelope": "12-18 h",
            "outside_envelope": not (11 <= lead <= 19),
        },
        "target": {
            "date": target.isoformat(),
            "label": target.strftime("%A %d %B"),
            "window": f"{WINDOW[0]:02d}:00-{WINDOW[1]:02d}:00 IST",
        },
        "morning": {
            "prob_fog": round(morning_prob, 3),
            "prob_window_model": round(model_prob, 3),
            "method": headline_method,
            "peak_hour": max((c["prob"] for c in curve
                              if c["ts"][:10] == target.isoformat()
                              and WINDOW[0] <= int(c["ts"][11:13]) < WINDOW[1]), default=None),
            "prob_lvp": round(lvp_prob, 3) if lvp_prob is not None else None,
            "band": _band(morning_prob),
            "verdict": _verdict(morning_prob),
            "threshold": bundle["meta"].get("thresholds", {}).get("fog_1000m"),
        },
        "curve": curve,
        "departures": _departures(curve, clim or {}, target),
        "why": _why(heads["fog_1000m"], feats),
        "features": feats,
        "current": {
            "ts": latest.ist().isoformat() if latest else None,
            "label": latest.ist().strftime("%H:%M IST") if latest else None,
            "vis_km": round(latest.vis_m / 1000, 2) if latest and latest.vis_m is not None else None,
            "weather": " ".join(latest.weather) if latest else None,
            "temp_c": latest.temp_c if latest else None,
            "dew_c": latest.dew_c if latest else None,
            "spread_c": latest.spread if latest else None,
            "wind_kt": latest.wind_kt if latest else None,
            "age_minutes": round((now - latest.ist()).total_seconds() / 60) if latest else None,
            "raw": latest.raw if latest else None,
        },
    }
