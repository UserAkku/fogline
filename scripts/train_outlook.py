"""A second, separately validated model for the seven-morning outlook.

The outlook runs on forecast inputs (Open-Meteo) rather than observations, which
is a different job: forecast dewpoints and winds are smoother than METAR, and
Open-Meteo's visibility field is not comparable to Delhi's reported prevailing
visibility. So it gets its own training run on archived forecasts, its own
feature set (no visibility, no cloud base) and its own backtest.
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
from core.model import train  # noqa: E402
from core.outlook import HOURLY, LAT, LON, features_from_series, series_from_payload  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://historical-forecast-api.open-meteo.com/v1/forecast"
TRAIN_YEARS = ("2023", "2024")
TEST_YEAR = "2025"
# No visibility-derived features: Open-Meteo's forecast visibility is a global
# model field in kilometres, not a METAR prevailing visibility in Delhi haze, and
# mixing the two spaces produced a feature the model could not use honestly.
FEATURES = ["spread_eve", "spread_min_eve", "spread_trend", "temp_eve", "dewp_eve",
            "wind_eve", "wind_max_eve", "calm_frac", "cloud_oktas_eve", "night_hours",
            "dec_day"]


def archived(year: int) -> dict:
    cache = os.path.join(ROOT, "data", "raw", f"openmeteo-{year}-12.json")
    if os.path.exists(cache) and os.path.getsize(cache) > 1000:
        return json.load(open(cache, encoding="utf-8"))
    q = {"latitude": LAT, "longitude": LON, "hourly": HOURLY,
         "start_date": f"{year}-11-25", "end_date": f"{year}-12-31", "timezone": "Asia/Kolkata"}
    url = API + "?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={"User-Agent": "fogline/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        payload = json.loads(r.read().decode("utf-8"))
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    json.dump(payload, open(cache, "w", encoding="utf-8"))
    return payload


def main() -> None:
    samples = json.load(open(os.path.join(ROOT, "data", "samples.json"), encoding="utf-8"))["issue_hours"]["16"]
    observed = {s["date"]: s for s in samples}
    rows = []
    for year in ("2023", "2024", "2025", "2026"):
        payload = archived(int(year))
        series = series_from_payload(payload["hourly"])
        for date_str, sample in sorted(observed.items()):
            if date_str[:4] != year:
                continue
            feats = features_from_series(series, dt.date.fromisoformat(date_str))
            if feats is None:
                continue
            rows.append({"date": date_str, "features": feats, "fog": sample["fog"],
                         "morning_min_km": sample["morning_min_km"]})
    train_rows = [r for r in rows if r["date"][:4] in TRAIN_YEARS]
    test_rows = [r for r in rows if r["date"][:4] == TEST_YEAR]
    y_tr = [r["fog"] for r in train_rows]
    y_te = [r["fog"] for r in test_rows]
    model, oof = train(FEATURES, [r["features"] for r in train_rows], y_tr)
    threshold = metrics.best_threshold(oof["oof_prob"], y_tr)
    probs = [model.predict_proba(r["features"]) for r in test_rows]
    rate = sum(y_tr) / len(y_tr)
    result = {
        "label": "seven-morning outlook, run on archived Open-Meteo forecast inputs",
        "features": FEATURES,
        "n": len(test_rows),
        "fog_mornings": sum(y_te),
        "base_rate": round(sum(y_te) / len(y_te), 3),
        "train_base_rate": round(rate, 3),
        "train": {"seasons": list(TRAIN_YEARS), "days": len(train_rows), "base_rate": round(rate, 3)},
        "test": {"season": TEST_YEAR, "days": len(test_rows), "fog_mornings": sum(y_te),
                 "base_rate": round(sum(y_te) / len(y_te), 3)},
        "threshold_chosen_on_train_oof": threshold,
        "model": {
            "brier": metrics.brier(probs, y_te),
            "brier_skill_vs_climatology": metrics.brier_skill(probs, y_te, [rate] * len(y_te)),
            "auc": metrics.auc(probs, y_te),
            "at_threshold": metrics.prf(probs, y_te, threshold),
        },
        "reliability": metrics.reliability(probs, y_te),
        "per_day": [{"date": r["date"], "prob": round(p, 3), "fog": r["fog"],
                     "observed_min_km": r["morning_min_km"]} for r, p in zip(test_rows, probs)],
    }
    heads_path = os.path.join(ROOT, "data", "model", "heads.json")
    heads = json.load(open(heads_path, encoding="utf-8"))
    heads["outlook_1000m"] = model.to_dict()
    json.dump(heads, open(heads_path, "w", encoding="utf-8"), indent=1)
    meta_path = os.path.join(ROOT, "data", "model", "meta.json")
    meta = json.load(open(meta_path, encoding="utf-8"))
    meta.setdefault("thresholds", {})["outlook_1000m"] = threshold
    json.dump(meta, open(meta_path, "w", encoding="utf-8"), indent=1)
    backtest_path = os.path.join(ROOT, "reports", "backtest.json")
    backtest = json.load(open(backtest_path, encoding="utf-8"))
    backtest["heads"]["outlook_1000m"] = result
    json.dump(backtest, open(backtest_path, "w", encoding="utf-8"), indent=1)
    print(f"outlook model: train {len(train_rows)} days, test {len(test_rows)} days "
          f"({sum(y_te)} fog)\n  Brier {result['model']['brier']:.3f} "
          f"(BSS {result['model']['brier_skill_vs_climatology']:+.3f}) "
          f"AUC {result['model']['auc']:.3f}\n  at {threshold:.2f}: "
          f"precision {result['model']['at_threshold']['precision']:.2f} "
          f"recall {result['model']['at_threshold']['recall']:.2f}")
    print("  reliability:", result["reliability"])


if __name__ == "__main__":
    main()
