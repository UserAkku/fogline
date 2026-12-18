"""Night length for VIDP, used as a physical feature (long nights cool faster)."""
from __future__ import annotations

import math
from datetime import date

LAT = 28.5562
LON = 77.0849


def _declination(doy: int) -> float:
    return -23.44 * math.cos(math.radians(360.0 / 365.0 * (doy + 10)))


def daylight_hours(d: date) -> float:
    """Standard sunrise-equation day length (geometric, no refraction)."""
    dec = math.radians(_declination(d.timetuple().tm_yday))
    lat = math.radians(LAT)
    cos_h = -math.tan(lat) * math.tan(dec)
    cos_h = max(-1.0, min(1.0, cos_h))
    return 2 * math.degrees(math.acos(cos_h)) / 15.0


def night_hours(d: date) -> float:
    return round(24.0 - daylight_hours(d), 2)
