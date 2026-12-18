"""Download raw METAR history for VIDP from the Iowa Environmental Mesonet archive.

IEM serves the as-reported METAR text (no re-analysis), free and without a key.
We cache the raw CSV under data/raw/ so the dataset build is reproducible offline.
"""
from __future__ import annotations

import argparse
import csv
import io
import os
import sys
import time
import urllib.parse
import urllib.request

BASE = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
STATION = "VIDP"


def fetch(year1, month1, day1, year2, month2, day2, out_path: str) -> int:
    q = {
        "station": STATION,
        "data": "metar",
        "year1": year1, "month1": month1, "day1": day1,
        "year2": year2, "month2": month2, "day2": day2,
        "tz": "UTC",
        "format": "onlycomma",
        "latlon": "no",
        "missing": "M",
        "trace": "T",
        "direct": "no",
        "report_type": "3",
    }
    url = BASE + "?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={"User-Agent": "fogline/1.0 (student hackathon project)"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                body = r.read().decode("utf-8", "replace")
            break
        except Exception as exc:  # noqa: BLE001
            if attempt == 3:
                raise
            print(f"  retry {attempt + 1} after {exc}", file=sys.stderr)
            time.sleep(3 * (attempt + 1))
    rows = list(csv.reader(io.StringIO(body)))
    if not rows or rows[0][:1] != ["station"]:
        raise SystemExit(f"unexpected response for {url}: {body[:200]}")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["station", "valid", "metar"])
        n = 0
        for row in rows[1:]:
            if len(row) < 3 or not row[2].strip():
                continue
            w.writerow([row[0], row[1], row[2].strip()])
            n += 1
    print(f"{out_path}: {n} observations")
    return n


RANGES = [
    # name, start, end -- generous shoulders so evening->morning pairs are never cut
    ("2023-24", (2023, 11, 15), (2024, 1, 15)),
    ("2024-25", (2024, 11, 15), (2025, 1, 15)),
    ("2025-26", (2025, 11, 15), (2026, 1, 15)),
    ("2026-season", (2026, 11, 15), (2026, 12, 18)),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None, help="fetch just one named range")
    args = ap.parse_args()
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "raw")
    for name, a, b in RANGES:
        if args.only and name != args.only:
            continue
        out = os.path.join(root, f"vidp-metar-{name}.csv")
        if os.path.exists(out) and os.path.getsize(out) > 10_000:
            print(f"{out}: cached")
            continue
        fetch(*a, *b, out)


if __name__ == "__main__":
    main()
