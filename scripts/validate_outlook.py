"""Does the seven-morning outlook hold up?

The outlook runs the trained model on forecast inputs instead of observations.
That is a different task, so it gets its own test: archived Open-Meteo forecasts
for December 2025, scored against the same observed fog labels as the main model.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import metrics  # noqa: E402
from core.forecast import load_bundle  # noqa: E402
from core.outlook import HOURLY, LAT, LON, features_from_series, series_from_payload  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://historical-forecast-api.open-meteo.com/v1/forecast"


def main() -> None:
    bundle = load_bundle(os.path.join(ROOT, "data", "model"))
    clamp = bundle["meta"].get("feature_range")
    q = {"latitude": LAT, "longitude": LON, "hourly": HOURLY,
         "start_date": "2025-12-01", "end_date": "2025-12-31", "timezone": "Asia/Kolkata"}
    url = API + "?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={"User-Agent": "fogline/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        payload = json.loads(r.read().decode("utf-8"))
    series = series_from_payload(payload["hourly"])

    samples = json.load(open(os.path.join(ROOT, "data", "samples.json"), encoding="utf-8"))["issue_hours"]["16"]
    observed = {s["date"]: s for s in samples if s["date"][:4] == "2025"}
    probs, labels, rows = [], [], []
    for date_str, sample in sorted(observed.items()):
        day = dt.date.fromisoformat(date_str)
        feats = features_from_series(series, day, clamp)
        if feats is None:
            continue
        p = bundle["heads"]["fog_1000m"].predict_proba(feats)
        probs.append(p)
        labels.append(sample["fog"])
        rows.append({"date": date_str, "prob": round(p, 3),
                     "observed_min_km": sample["morning_min_km"], "fog": sample["fog"]})
    threshold = bundle["meta"]["thresholds"]["fog_1000m"]
    out = {
        "source": "Open-Meteo historical forecast API, archived forecasts for VIDP, December 2025",
        "n": len(labels),
        "fog_mornings": sum(labels),
        "brier": metrics.brier(probs, labels),
        "auc": metrics.auc(probs, labels),
        "at_threshold": metrics.prf(probs, labels, threshold),
        "per_day": rows,
    }
    path = os.path.join(ROOT, "reports", "outlook-validation.json")
    json.dump(out, open(path, "w", encoding="utf-8"), indent=1)
    print(f"outlook on archived Dec 2025 forecasts: n={out['n']} fog={out['fog_mornings']} "
          f"Brier={out['brier']:.3f} AUC={out['auc']:.3f} "
          f"precision={out['at_threshold']['precision']:.2f} recall={out['at_threshold']['recall']:.2f}")


if __name__ == "__main__":
    main()
