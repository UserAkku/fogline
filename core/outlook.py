"""Seven-morning outlook.

The model was validated on observations, not on forecast inputs, so this panel
is labelled as an outlook rather than a forecast. It runs the same weights on
Open-Meteo's hourly forecast for VIDP: temperature, dewpoint, wind, cloud and
visibility at 16:00 local, which is exactly the feature set the model expects.
"""
from __future__ import annotations

import datetime as dt
import json
import urllib.parse
import urllib.request

from .solar import night_hours

API = "https://api.open-meteo.com/v1/forecast"
HOURLY = "temperature_2m,dew_point_2m,wind_speed_10m,cloud_cover,visibility"
LAT, LON = 28.5562, 77.0849


def fetch_hourly(days: int = 9, timeout: int = 25) -> dict:
    q = {
        "latitude": LAT, "longitude": LON, "hourly": HOURLY,
        "timezone": "Asia/Kolkata", "forecast_days": days,
    }
    url = API + "?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={"User-Agent": "fogline/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def series_from_payload(hourly: dict) -> dict[str, dict]:
    return _index(hourly)


def _index(hourly: dict) -> dict[str, dict]:
    out = {}
    for i, t in enumerate(hourly["time"]):
        out[t] = {
            "temp": hourly["temperature_2m"][i],
            "dew": hourly["dew_point_2m"][i],
            "wind_kmh": hourly["wind_speed_10m"][i],
            "cloud": hourly["cloud_cover"][i],
            "vis_m": hourly["visibility"][i],
        }
    return out


def features_from_series(series: dict[str, dict], day: dt.date, clamp: dict | None = None) -> dict | None:
    prev = day - dt.timedelta(days=1)
    eve = [series.get(f"{prev.isoformat()}T{h:02d}:00") for h in (12, 13, 14, 15, 16)]
    eve = [e for e in eve if e and e["temp"] is not None and e["dew"] is not None]
    if len(eve) < 3:
        return None
    at_issue = eve[-1]
    spreads = [round(e["temp"] - e["dew"], 1) for e in eve]
    winds = [e["wind_kmh"] / 1.852 for e in eve if e["wind_kmh"] is not None]
    morning = [series.get(f"{prev.isoformat()}T{h:02d}:00") for h in range(4, 10)]
    morning_vis = [m["vis_m"] for m in morning if m and m["vis_m"] is not None]
    feats = {
        "spread_eve": spreads[-1],
        "spread_min_eve": min(spreads),
        "spread_trend": round(spreads[-1] - spreads[0], 1),
        "temp_eve": at_issue["temp"],
        "dewp_eve": at_issue["dew"],
        "wind_eve": round(winds[-1], 1) if winds else 0.0,
        "wind_max_eve": round(max(winds), 1) if winds else 0.0,
        "calm_frac": round(sum(1 for w in winds if w <= 3) / len(winds), 3) if winds else 1.0,
        "cloud_oktas_eve": round((at_issue["cloud"] or 0) / 100 * 8),
        # Open-Meteo has no cloud-base field; use the model's capped default.
        "cloud_base_eve": 12000.0,
        "vis_eve_km": round((at_issue["vis_m"] or 5000) / 1000, 2),
        "impaired_eve": 1.0 if (at_issue["vis_m"] or 9999) < 3000 else 0.0,
        "night_hours": night_hours(day),
        "prev_morning_km": round(min(morning_vis) / 1000, 2) if morning_vis else 5.0,
        "dec_day": float(day.day),
    }
    if clamp:
        for k, (lo, hi) in clamp.items():
            if k in feats and isinstance(feats[k], (int, float)):
                feats[k] = max(lo, min(hi, feats[k]))
    return feats


def build_outlook(bundle: dict, days: int = 7, now: dt.datetime | None = None) -> list[dict]:
    series = series_from_payload(fetch_hourly(days + 2)["hourly"])
    clamp = None
    now = now or dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30)))
    rows = []
    for offset in range(1, days + 1):
        day = (now + dt.timedelta(days=offset)).date()
        feats = features_from_series(series, day, clamp)
        if feats is None:
            continue
        head = bundle["heads"].get("outlook_1000m") or bundle["heads"]["fog_1000m"]
        p = head.predict_proba(feats)
        # No LVP head here: it was trained on METAR features, so running it on
        # forecast inputs would be a number without a validation behind it.
        pl = None
        rows.append({
            "date": day.isoformat(),
            "label": day.strftime("%a %d %b"),
            "prob_fog": round(p, 3),
            "prob_lvp": round(pl, 3) if pl is not None else None,
        })
    return rows
