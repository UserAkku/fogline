"""Turn hourly METAR observations into one sample per morning.

A sample is the decision a traveller actually faces: standing at 18:00 IST the
evening before, will the morning departure window be fogged in?

    features  <- observations from 14:00 to 18:00 IST on the evening before
    label     <- minimum prevailing visibility between 04:00 and 10:00 IST
"""
from __future__ import annotations

import csv
import datetime as dt
import glob
import os

from .metar import IST, Observation, parse
from .solar import night_hours

FOG_VIS_M = 1000          # WMO/ICAO fog threshold for prevailing visibility
ISSUE_HOUR = 18           # local time the forecast is issued
MORNING = (4, 10)         # local hours of the departure window

FEATURES = [
    "spread_eve",        # temperature-dewpoint spread at issue (C)
    "spread_min_eve",    # driest-air moment of the evening (C)
    "spread_trend",      # spread change 14:00 -> 18:00 (negative = moistening)
    "temp_eve",          # temperature at issue (C)
    "dewp_eve",          # dewpoint at issue (C)
    "wind_eve",          # wind speed at issue (kt)
    "wind_max_eve",      # strongest wind of the evening (kt)
    "calm_frac",         # share of evening obs with wind <= 3 kt
    "cloud_oktas_eve",   # max cloud cover of the evening (oktas)
    "cloud_base_eve",    # lowest cloud base (ft, capped)
    "vis_eve_km",        # prevailing visibility at issue (km)
    "impaired_eve",      # fog / mist / haze reported in the evening
    "night_hours",       # hours of darkness before sunrise
    "prev_morning_km",   # yesterday's morning minimum visibility (persistence)
    "dec_day",           # day of December: the season deepens through the month
]

# The hourly head adds where in the night we are predicting for.
HOURLY_FEATURES = ["hour_offset", "local_hour_sin", "local_hour_cos"] + FEATURES

FEATURE_LABELS = {
    "spread_eve": "dewpoint spread at 18:00",
    "spread_min_eve": "driest moment of the evening",
    "spread_trend": "how fast the air moistened after 14:00",
    "temp_eve": "evening temperature",
    "dewp_eve": "evening dewpoint",
    "wind_eve": "evening wind",
    "wind_max_eve": "strongest evening wind",
    "calm_frac": "share of calm evening hours",
    "cloud_oktas_eve": "evening cloud cover",
    "cloud_base_eve": "lowest evening cloud base",
    "vis_eve_km": "evening visibility",
    "impaired_eve": "mist or haze already present",
    "night_hours": "length of the night",
    "prev_morning_km": "yesterday morning's visibility",
    "dec_day": "position in the fog season",
}


def load_observations(raw_dir: str) -> list[Observation]:
    obs: dict[dt.datetime, Observation] = {}
    for path in sorted(glob.glob(os.path.join(raw_dir, "vidp-metar-*.csv"))):
        with open(path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                try:
                    ts = dt.datetime.strptime(row["valid"], "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc)
                except ValueError:
                    continue
                if ts in obs:
                    continue
                obs[ts] = parse(row["metar"], ts, row.get("station") or "VIDP")
    return [obs[k] for k in sorted(obs)]


def _window(obs: list[Observation], day: dt.date, h0: int, h1: int) -> list[Observation]:
    out = []
    for o in obs:
        local = o.ist()
        if local.date() == day and h0 <= local.hour < h1:
            out.append(o)
    return out


def _at_or_before(obs: list[Observation], day: dt.date, hour: int) -> Observation | None:
    best = None
    for o in obs:
        local = o.ist()
        if local.date() == day and local.hour < hour or (local.date() == day and local.hour == hour and local.minute == 0):
            best = o
    return best


def _morning_min_km(obs: list[Observation], day: dt.date) -> float | None:
    window = _window(obs, day, *MORNING)
    vis = [o.vis_m for o in window if o.vis_m is not None]
    if len(vis) < 3:
        return None
    return min(vis) / 1000.0


def evening_features(obs: list[Observation], prev_day: dt.date, issue_hour: int = ISSUE_HOUR):
    """Everything an observer could read between (issue_hour-4) and issue_hour."""
    # The issue happens at issue_hour:00 exactly, so the evening window is
    # [issue_hour - 4, issue_hour) plus the issue_hour:00 report itself. A
    # 16:30 report belongs to the future of a 16:00 forecast and must not
    # enter the feature vector.
    eve = _window(obs, prev_day, issue_hour - 4, issue_hour)
    at_issue = _at_or_before(obs, prev_day, issue_hour)
    if at_issue is None or at_issue.spread is None:
        return None, None
    if all(o.ts != at_issue.ts for o in eve):
        eve = eve + [at_issue]
    eve = [o for o in eve if o.vis_m is not None or o.spread is not None]
    if len(eve) < 2:
        return None, None
    spreads = [o.spread for o in eve if o.spread is not None]
    winds = [o.wind_kt for o in eve if o.wind_kt is not None]
    if not spreads:
        return None, None
    early = _window(obs, prev_day, issue_hour - 4, issue_hour - 3)
    spread_early = early[0].spread if early and early[0].spread is not None else spreads[0]
    cloud_base = at_issue.lowest_cloud_ft
    prev_km = _morning_min_km(obs, prev_day)
    return {
        "spread_eve": at_issue.spread,
        "spread_min_eve": min(spreads),
        "spread_trend": round(at_issue.spread - spread_early, 1),
        "temp_eve": at_issue.temp_c if at_issue.temp_c is not None else 15.0,
        "dewp_eve": at_issue.dew_c if at_issue.dew_c is not None else 10.0,
        "wind_eve": at_issue.wind_kt if at_issue.wind_kt is not None else 0.0,
        "wind_max_eve": max(winds) if winds else 0.0,
        "calm_frac": round(sum(1 for w in winds if w <= 3) / len(winds), 3) if winds else 1.0,
        "cloud_oktas_eve": float(at_issue.oktas),
        "cloud_base_eve": float(min(cloud_base, 12000)) if cloud_base is not None else 12000.0,
        "vis_eve_km": (at_issue.vis_m / 1000.0) if at_issue.vis_m is not None else 5.0,
        "impaired_eve": 1.0 if (at_issue.has_fog or at_issue.has_mist or at_issue.has_haze) else 0.0,
        "night_hours": night_hours(prev_day + dt.timedelta(days=1)),
        "prev_morning_km": prev_km if prev_km is not None else 5.0,
        "dec_day": float((prev_day + dt.timedelta(days=1)).day),
    }, at_issue


def build_hourly_samples(obs: list[Observation], issue_hour: int = ISSUE_HOUR,
                         last_hour: int = 12) -> list[dict]:
    """One row per (evening, forecast hour): the fog probability curve."""
    by_date: dict[dt.date, list[Observation]] = {}
    for o in obs:
        by_date.setdefault(o.ist().date(), []).append(o)
    rows = []
    for day in sorted(by_date):
        prev_day = day - dt.timedelta(days=1)
        feats, at_issue = evening_features(obs, prev_day, issue_hour)
        if feats is None:
            continue
        issue_local = at_issue.ist().replace(minute=0, second=0, microsecond=0)
        issue_local = issue_local.replace(hour=issue_hour) if issue_local.hour != issue_hour else issue_local
        for o in by_date[day]:
            local = o.ist()
            if o.vis_m is None:
                continue
            # 18:00 on the evening before through `last_hour` on the target day.
            if not (local.hour >= 18 or local.hour <= last_hour):
                continue
            if local.date() == prev_day and local.hour < 18:
                continue
            offset = (local.replace(minute=0, second=0, microsecond=0) - issue_local).total_seconds() / 3600.0
            if offset < 2 or offset > 22:
                continue
            row = dict(feats)
            row["hour_offset"] = round(offset, 1)
            row["local_hour_sin"] = round(__import__("math").sin(2 * 3.141592653589793 * local.hour / 24), 4)
            row["local_hour_cos"] = round(__import__("math").cos(2 * 3.141592653589793 * local.hour / 24), 4)
            rows.append({
                "date": day.isoformat(),
                "local_hour": local.hour,
                "hour_offset": row["hour_offset"],
                "features": row,
                "vis_m": o.vis_m,
                "fog": 1 if o.vis_m < FOG_VIS_M else 0,
            })
    return rows


def build_samples(obs: list[Observation], issue_hour: int = ISSUE_HOUR) -> list[dict]:
    by_date: dict[dt.date, list[Observation]] = {}
    for o in obs:
        by_date.setdefault(o.ist().date(), []).append(o)
    samples = []
    for day in sorted(by_date):
        morning_min = _morning_min_km(obs, day)
        if morning_min is None:
            continue
        prev_day = day - dt.timedelta(days=1)
        feats, at_issue = evening_features(obs, prev_day, issue_hour)
        if feats is None:
            continue
        samples.append({
            "date": day.isoformat(),
            "issue_ts": at_issue.ts.isoformat(),
            "features": feats,
            "morning_min_km": morning_min,
            "fog": 1 if morning_min * 1000 < FOG_VIS_M else 0,
        })
    return samples
