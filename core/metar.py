"""Minimal, dependency-free parser for as-reported METAR text.

Only the groups Fogline needs are decoded: wind, prevailing visibility, RVR,
present weather, cloud layers, temperature/dewpoint and QNH. Unknown groups are
kept in the raw string so nothing is silently invented.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

CLOUD_OKTAS = {"SKC": 0, "NSC": 0, "NCD": 0, "CLR": 0, "FEW": 1, "SCT": 3, "BKN": 5, "OVC": 8}
# Weather codes that reduce visibility by scattering / suspension.
FOG_CODES = {"FG", "MIFG", "BCFG", "PRFG", "FZFG"}
MIST_CODES = {"BR"}
HAZE_CODES = {"HZ", "DU", "FU", "SA"}
PRECIP_CODES = {"RA", "DZ", "SN", "SG", "SHRA", "TSRA", "TS", "GR", "GS", "PL", "UP"}

_WIND = re.compile(r"^(\d{3}|VRB)(\d{2,3})(G(\d{2,3}))?(KT|MPS)$")
_VIS_M = re.compile(r"^(\d{4})$")
_VIS_SM = re.compile(r"^(\d{1,2})SM$")
_RVR = re.compile(r"^R(\d{2}[LRC]?)/([MP]?)(\d{4})(V([MP]?)(\d{4}))?$")
_CLOUD = re.compile(r"^(FEW|SCT|BKN|OVC)(\d{3})(CB|TCU)?$")
_TEMP = re.compile(r"^(M?\d{2})/(M?\d{2})?$")


@dataclass
class Observation:
    ts: datetime                 # UTC
    station: str
    raw: str
    wind_dir: float | None = None
    wind_kt: float | None = None
    gust_kt: float | None = None
    vis_m: int | None = None     # prevailing visibility in metres (9999 = 10 km or more)
    rvr_min_m: int | None = None
    weather: list[str] = field(default_factory=list)
    clouds: list[tuple[str, int]] = field(default_factory=list)  # (cover, height_ft)
    temp_c: float | None = None
    dew_c: float | None = None
    qnh: int | None = None

    # ---- derived helpers -------------------------------------------------
    @property
    def spread(self) -> float | None:
        if self.temp_c is None or self.dew_c is None:
            return None
        return round(self.temp_c - self.dew_c, 1)

    @property
    def oktas(self) -> int:
        if not self.clouds:
            return 0
        return max(CLOUD_OKTAS.get(c, 0) for c, _ in self.clouds)

    @property
    def lowest_cloud_ft(self) -> int | None:
        heights = [h for _, h in self.clouds]
        return min(heights) if heights else None

    @property
    def has_fog(self) -> bool:
        return any(w in FOG_CODES for w in self.weather)

    @property
    def has_mist(self) -> bool:
        return any(w in MIST_CODES for w in self.weather)

    @property
    def has_haze(self) -> bool:
        return any(w in HAZE_CODES for w in self.weather)

    @property
    def has_precip(self) -> bool:
        return any(w in PRECIP_CODES for w in self.weather)

    def ist(self) -> datetime:
        return self.ts.astimezone(IST)


def _num(tok: str) -> float:
    sign = -1 if tok.startswith("M") else 1
    return sign * float(tok.lstrip("M"))


def parse(raw: str, ts: datetime, station: str = "VIDP") -> Observation:
    """Parse one as-reported METAR. Never raises on odd groups; leaves them None."""
    obs = Observation(ts=ts, station=station, raw=raw)
    body = raw.replace("=", "").strip()
    if body.endswith("$"):
        body = body[:-1]
    toks = body.split()
    # Drop the station id and the ddhhmmZ group.
    idx = 0
    if toks and toks[0] == station:
        idx = 1
    if idx < len(toks) and re.match(r"^\d{6}Z$", toks[idx]):
        idx += 1
    if idx < len(toks) and toks[idx] in ("AUTO", "COR", "NIL"):
        idx += 1
    for tok in toks[idx:]:
        if tok in ("RMK",):
            break
        if tok in ("NOSIG", "TEMPO", "BECMG", "TL", "AT", "FM", "PROB30", "PROB40", "INTER"):
            continue
        m = _WIND.match(tok)
        if m:
            d, spd, _, gust, unit = m.groups()
            obs.wind_dir = None if d == "VRB" else float(d)
            mult = 1.0 if unit == "KT" else 1.94384
            obs.wind_kt = round(float(spd) * mult, 1)
            if gust:
                obs.gust_kt = round(float(gust) * mult, 1)
            continue
        if tok == "CAVOK":
            obs.vis_m = 9999
            continue
        if _VIS_M.match(tok) and obs.vis_m is None:
            obs.vis_m = int(tok)
            continue
        m = _VIS_SM.match(tok)
        if m and obs.vis_m is None:
            obs.vis_m = int(float(m.group(1)) * 1609.34)
            continue
        m = _RVR.match(tok)
        if m:
            val = int(m.group(3))
            if m.group(2) == "M":
                val = val  # "less than": use the reported value as the bound
            obs.rvr_min_m = val if obs.rvr_min_m is None else min(obs.rvr_min_m, val)
            continue
        m = _CLOUD.match(tok)
        if m:
            cover, h, _ = m.groups()
            obs.clouds.append((cover, int(h) * 100))
            continue
        if tok in CLOUD_OKTAS:
            obs.clouds.append((tok, 0))
            continue
        m = _TEMP.match(tok)
        if m:
            obs.temp_c = _num(m.group(1))
            if m.group(2):
                obs.dew_c = _num(m.group(2))
            continue
        if re.match(r"^Q\d{3,4}$", tok):
            obs.qnh = int(tok[1:])
            continue
        if re.match(r"^[+-]?[A-Z]{2,6}$", tok):
            obs.weather.append(tok.lstrip("+-"))
            continue
    return obs
