"""Build the daily sample table from cached METAR history."""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.dataset import (  # noqa: E402
    FEATURES,
    HOURLY_FEATURES,
    build_hourly_samples,
    build_samples,
    load_observations,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    obs = load_observations(os.path.join(ROOT, "data", "raw"))
    payload = {"features": FEATURES, "hourly_features": HOURLY_FEATURES,
               "issue_hours": {}, "hourly": {}}
    for issue_hour in (16, 18):
        samples = build_samples(obs, issue_hour=issue_hour)
        # Keep December days only: that is the fog season this model is for.
        payload["issue_hours"][str(issue_hour)] = [s for s in samples if s["date"][5:7] == "12"]
        hourly = build_hourly_samples(obs, issue_hour=issue_hour)
        payload["hourly"][str(issue_hour)] = [r for r in hourly if r["date"][5:7] == "12"]
    out = os.path.join(ROOT, "data", "samples.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1)
    samples = payload["issue_hours"]["16"]
    by_season: dict[str, list[int]] = {}
    for s in samples:
        by_season.setdefault(s["date"][:4], []).append(s["fog"])
    print(f"{len(samples)} December samples -> {out}")
    for year, labels in sorted(by_season.items()):
        print(f"  {year}: {len(labels)} days, {sum(labels)} fog mornings ({100 * sum(labels) / len(labels):.0f}%)")
    # Fog frequency by local hour (all 24 hours) from raw December observations,
    # used where the model's 12-18 h curve does not reach.
    from collections import defaultdict
    tally = defaultdict(lambda: [0, 0])
    for o in obs:
        local = o.ist()
        if local.month != 12 or o.vis_m is None:
            continue
        tally[local.hour][1] += 1
        tally[local.hour][0] += 1 if o.vis_m < 1000 else 0
    clim = {str(h): {"observations": v[1], "fog": v[0],
                     "rate": round(v[0] / v[1], 3) if v[1] else 0.0}
            for h, v in sorted(tally.items())}
    with open(os.path.join(ROOT, "data", "climatology.json"), "w", encoding="utf-8") as fh:
        json.dump({"by_local_hour": clim,
                   "source": "every December METAR in the archive for VIDP (Dec 2023, 2024, 2025, 2026 to date)"},
                  fh, indent=1)
    hourly = payload["hourly"]["16"]
    print(f"{len(hourly)} hourly rows ({sum(r['fog'] for r in hourly)} fogged hours)")


if __name__ == "__main__":
    main()
