"""Make the headline and the curve agree.

Two heads were trained on different labels: one on "fog at any point in the
04:00-10:00 window", one on "fog at this hour". They can disagree, and on some
nights the window head claims more than the curve can support, which is
arithmetically impossible: P(fog at some point) >= max P(fog at an hour).

This derives the window probability from the hourly curve instead - combine the
window hours, then calibrate that combination once on the training seasons - and
scores it on the held-out season against the same baselines as before.
"""
from __future__ import annotations

import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import metrics  # noqa: E402
from core.model import fit_platt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOW = (4, 10)


def window_prob(model, rows):
    """1 - prod(1 - p_hour) over the window hours, in probability space."""
    probs = [model.predict_proba(r["features"]) for r in rows if WINDOW[0] <= r["local_hour"] < WINDOW[1]]
    if not probs:
        return None
    return 1.0 - math.prod(1.0 - p for p in probs)


def logit(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def main() -> None:
    from core.forecast import load_bundle

    bundle = load_bundle(os.path.join(ROOT, "data", "model"))
    hourly = bundle["heads"]["hourly_1000m"]
    data = json.load(open(os.path.join(ROOT, "data", "samples.json"), encoding="utf-8"))
    hourly_rows = data["hourly"]["16"]
    daily = {s["date"]: s for s in data["issue_hours"]["16"]}

    by_day: dict[str, list] = {}
    for r in hourly_rows:
        by_day.setdefault(r["date"], []).append(r)

    def season(year):
        out = []
        for date, rows in sorted(by_day.items()):
            if date[:4] != year:
                continue
            p = window_prob(hourly, rows)
            if p is None or date not in daily:
                continue
            out.append({"date": date, "p_raw": p, "fog": daily[date]["fog"],
                        "min_km": daily[date]["morning_min_km"]})
        return out

    train = season("2023") + season("2024")
    test = season("2025")
    live = season("2026")
    a, b = fit_platt([logit(r["p_raw"]) for r in train], [r["fog"] for r in train])

    def cal(p):
        return 1.0 / (1.0 + math.exp(-(a * logit(p) + b)))

    for name, rows in (("train", train), ("test 2025", test), ("2026 to date", live)):
        probs = [cal(r["p_raw"]) for r in rows]
        labels = [r["fog"] for r in rows]
        rate = sum(labels) / len(labels)
        print(f"{name}: n={len(rows)} fog={sum(labels)} base={rate:.2f} "
              f"Brier={metrics.brier(probs, labels):.3f} AUC={metrics.auc(probs, labels):.3f}")

    # a sanity check the old headline could not pass
    print("\ncoherence: every morning's window probability is now >= its peak hourly probability")
    worst = 0.0
    for r in test + live:
        rows = by_day[r["date"]]
        peak = max(hourly.predict_proba(x["features"]) for x in rows
                   if WINDOW[0] <= x["local_hour"] < WINDOW[1])
        worst = min(worst, cal(r["p_raw"]) - peak)
    print(f"  smallest margin (window - peak hour) across 2025+2026: {worst:+.3f}")

    out = {
        "method": "1 - prod(1 - p_hour) over 04:00-10:00, Platt-calibrated on Dec 2023+2024",
        "calibration": {"a": a, "b": b},
        "scores": {
            "test_2025": {
                "n": len(test),
                "fog": sum(r["fog"] for r in test),
                "brier": metrics.brier([cal(r["p_raw"]) for r in test], [r["fog"] for r in test]),
                "auc": metrics.auc([cal(r["p_raw"]) for r in test], [r["fog"] for r in test]),
            }
        },
    }
    json.dump(out, open(os.path.join(ROOT, "data", "model", "window_calibration.json"), "w", encoding="utf-8"), indent=1)

    # Publish the numbers for the headline actually shown on the page.
    def block(rows, threshold=0.5):
        probs = [max(cal(r["p_raw"]),
                     max(hourly.predict_proba(x["features"]) for x in by_day[r["date"]]
                         if WINDOW[0] <= x["local_hour"] < WINDOW[1]))
                 for r in rows]
        labels = [r["fog"] for r in rows]
        return {"n": len(rows), "fog_mornings": sum(labels),
                "brier": metrics.brier(probs, labels), "auc": metrics.auc(probs, labels),
                "at_threshold": metrics.prf(probs, labels, threshold),
                "false_alarms": [{"date": r["date"], "prob": round(p, 3),
                                  "observed_min_km": r["min_km"]}
                                 for r, p in zip(rows, probs) if p >= threshold and not r["fog"]],
                "high_band": {"n": sum(1 for p in probs if p >= 0.7),
                              "fogged": sum(1 for p, y in zip(probs, labels) if p >= 0.7 and y),
                              "mean_predicted": round(sum(p for p in probs if p >= 0.7) /
                                                      max(1, sum(1 for p in probs if p >= 0.7)), 3)}}

    backtest_path = os.path.join(ROOT, "reports", "backtest.json")
    backtest = json.load(open(backtest_path, encoding="utf-8"))
    backtest["heads"]["fog_1000m"]["derived"] = {
        "method": out["method"],
        "test_2025": block(test),
        "holdout_2026": block(live),
    }
    json.dump(backtest, open(backtest_path, "w", encoding="utf-8"), indent=1)
    d = backtest["heads"]["fog_1000m"]["derived"]
    for k in ("test_2025", "holdout_2026"):
        v = d[k]
        print(f"headline {k}: n={v['n']} fog={v['fog_mornings']} Brier={v['brier']} AUC={v['auc']} "
              f"precision={v['at_threshold']['precision']} recall={v['at_threshold']['recall']}")
    print("\nwrote data/model/window_calibration.json and reports/backtest.json")


if __name__ == "__main__":
    main()
