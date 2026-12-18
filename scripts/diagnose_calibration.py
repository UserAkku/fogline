"""Is the current season a calibration problem or a threshold problem?

Two different failures look the same on the page:
  - calibration drift: the model says 80% and fog happens 40% of the time
  - threshold sensitivity: the model is right that visibility collapses, but it
    stops at 1.1 km instead of crossing the 1,000 m line it is scored against

This prints the evidence for each, per season, and never changes a threshold.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import metrics  # noqa: E402
from core.dataset import FEATURES  # noqa: E402
from core.forecast import load_bundle  # noqa: E402
from core.model import train  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    bundle = load_bundle(os.path.join(ROOT, "data", "model"))
    model = bundle["heads"]["fog_1000m"]
    threshold = bundle["meta"]["thresholds"]["fog_1000m"]
    data = json.load(open(os.path.join(ROOT, "data", "samples.json"), encoding="utf-8"))
    rows = data["issue_hours"]["16"]

    print(f"operating threshold {threshold:.2f} (chosen on training folds, untouched here)\n")
    for season in ("2025", "2026"):
        season_rows = [r for r in rows if r["date"][:4] == season]
        if not season_rows:
            continue
        probs = [model.predict_proba(r["features"]) for r in season_rows]
        labels = [r["fog"] for r in season_rows]
        print(f"== December {season}: {len(season_rows)} mornings, {sum(labels)} below 1,000 m")
        print(f"   Brier {metrics.brier(probs, labels):.3f}  AUC {metrics.auc(probs, labels):.3f}")
        flagged = [(r, p) for r, p in zip(season_rows, probs) if p >= threshold]
        hits = [(r, p) for r, p in flagged if r["fog"]]
        print(f"   flagged {len(flagged)}, of which fogged {len(hits)} "
              f"(precision {len(hits) / max(1, len(flagged)):.2f})")
        misses = [(r, p) for r, p in flagged if not r["fog"]]
        if misses:
            print("   flagged but no fog - how close did it get?")
            for r, p in sorted(misses, key=lambda x: x[0]["morning_min_km"]):
                print(f"     {r['date']}  p={p:.2f}  min vis {r['morning_min_km'] * 1000:.0f} m")
        # calibration in the band that matters
        band = [(p, y) for p, y in zip(probs, labels) if p >= 0.7]
        if band:
            print(f"   when it said 70%+, fog happened {sum(y for _, y in band)}/{len(band)} times "
                  f"({sum(y for _, y in band) / len(band):.0%}, mean predicted "
                  f"{sum(p for p, _ in band) / len(band):.0%})")
        print()

    # Would a different label have made this season look right? Report, do not adopt.
    print("== same features, different label thresholds (train 2023-24, test each season)")
    train_rows = [r for r in rows if r["date"][:4] in ("2023", "2024")]
    for vis in (1000, 1500, 2000):
        y_tr = [1 if r["morning_min_km"] * 1000 < vis else 0 for r in train_rows]
        m, _ = train(FEATURES, [r["features"] for r in train_rows], y_tr)
        line = [f"label <{vis} m:"]
        for season in ("2025", "2026"):
            season_rows = [r for r in rows if r["date"][:4] == season]
            y = [1 if r["morning_min_km"] * 1000 < vis else 0 for r in season_rows]
            p = [m.predict_proba(r["features"]) for r in season_rows]
            line.append(f"{season} base {sum(y)}/{len(y)} Brier {metrics.brier(p, y):.3f} AUC {metrics.auc(p, y):.3f}")
        print("   " + "  |  ".join(line))


if __name__ == "__main__":
    main()
