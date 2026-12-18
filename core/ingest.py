"""Live METAR ingestion.

Primary source is the Aviation Weather Center data API (free, no key). The raw
text is parsed by the same parser used on the archive, so a live reading and a
historical reading go through identical code.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import urllib.request

from .metar import IST, Observation, parse

AWC = "https://aviationweather.gov/api/data/metar?ids={station}&format=raw&hours={hours}"
IEM = ("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station={station}"
       "&data=metar&year1={y1}&month1={m1}&day1={d1}&year2={y2}&month2={m2}&day2={d2}"
       "&tz=UTC&format=onlycomma&latlon=no&missing=M&trace=T&direct=no&report_type=3")


def _ts_from_group(raw: str, now: dt.datetime) -> dt.datetime | None:
    """METAR times carry day-of-month only; anchor them to the current month."""
    for tok in raw.split():
        if len(tok) == 7 and tok.endswith("Z") and tok[:6].isdigit():
            day, hour, minute = int(tok[:2]), int(tok[2:4]), int(tok[4:6])
            for month_offset in (0, -1, 1):
                year, month = now.year, now.month + month_offset
                while month < 1:
                    month += 12
                    year -= 1
                while month > 12:
                    month -= 12
                    year += 1
                try:
                    cand = dt.datetime(year, month, day, hour, minute, tzinfo=dt.timezone.utc)
                except ValueError:
                    continue
                if abs((now - cand).total_seconds()) < 36 * 3600:
                    return cand
    return None


def fetch_awc(station: str = "VIDP", hours: int = 60, timeout: int = 25) -> list[Observation]:
    url = AWC.format(station=station, hours=hours)
    req = urllib.request.Request(url, headers={"User-Agent": "fogline/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        text = r.read().decode("utf-8", "replace")
    now = dt.datetime.now(dt.timezone.utc)
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("METAR "):
            line = line[6:].strip()
        if not line or not line.startswith(station):
            continue
        ts = _ts_from_group(line, now)
        if ts is None:
            continue
        out.append(parse(line, ts, station))
    out.sort(key=lambda o: o.ts)
    return out


def fetch_iem(station: str = "VIDP", days: int = 4, timeout: int = 40) -> list[Observation]:
    now = dt.datetime.now(dt.timezone.utc)
    start = now - dt.timedelta(days=days)
    url = IEM.format(station=station, y1=start.year, m1=start.month, d1=start.day,
                     y2=now.year, m2=now.month, d2=now.day)
    req = urllib.request.Request(url, headers={"User-Agent": "fogline/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        text = r.read().decode("utf-8", "replace")
    out = []
    for i, line in enumerate(text.splitlines()):
        if i == 0 or "," not in line:
            continue
        parts = line.split(",", 2)
        if len(parts) < 3:
            continue
        try:
            ts = dt.datetime.strptime(parts[1], "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc)
        except ValueError:
            continue
        out.append(parse(parts[2], ts, station))
    out.sort(key=lambda o: o.ts)
    return out


def fetch_live(station: str = "VIDP", cache_path: str | None = None) -> tuple[list[Observation], str]:
    """Live observations plus which source answered."""
    errors = []
    for name, fn in (("aviationweather.gov", lambda s: fetch_awc(s, hours=60)),
                     ("iem", lambda s: fetch_iem(s, days=4))):
        try:
            obs = fn(station)
            if obs:
                if cache_path:
                    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
                    with open(cache_path, "w", encoding="utf-8") as fh:
                        json.dump({"source": name, "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                                   "raw": [{"ts": o.ts.isoformat(), "raw": o.raw} for o in obs]}, fh, indent=1)
                return obs, name
            errors.append(f"{name}: no rows")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{name}: {exc}")
    if cache_path and os.path.exists(cache_path):
        cached = json.load(open(cache_path, encoding="utf-8"))
        obs = [parse(r["raw"], dt.datetime.fromisoformat(r["ts"]), station) for r in cached["raw"]]
        return obs, f"cache ({cached['source']}, {cached['fetched_at']}; live fetch failed: {'; '.join(errors)})"
    raise RuntimeError("no METAR source answered: " + "; ".join(errors))


def ist_now() -> dt.datetime:
    return dt.datetime.now(IST)
