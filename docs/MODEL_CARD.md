# Model card — Fogline visibility model

## What it is

A calibrated logistic regression that answers one question: **standing at 16:00 IST, what is the probability that visibility at Delhi IGI (VIDP) drops below a threshold at some point in tomorrow's 04:00-10:00 IST window?**

Three heads share one feature builder:

| Head | Target | Use |
|---|---|---|
| `fog_1000m` | visibility below 1,000 m somewhere in the window | the reference head; the headline is now derived from the hourly curve (see below) |
| `lvp_550m` | visibility below 550 m in the window | "will low-visibility procedures bite" |
| `hourly_1000m` | visibility below 1,000 m at a specific hour | the hourly curve |
| `outlook_1000m` | the same target as the headline, but from forecast inputs | the seven-morning planning strip |

## Training data

- **Source:** Iowa Environmental Mesonet as-reported METAR for VIDP, three seasons plus the current one (Dec 2023, Dec 2024, Dec 2025, Dec 2026 to date).
- **Unit:** one sample per morning. Features come from 12:00-16:00 IST the day before; the label comes from 04:00-10:00 IST on the target morning.
- **Size:** 61 training mornings (Dec 2023 + Dec 2024), 31 test mornings (Dec 2025), 17 live-check mornings (Dec 2026).
- **Excluded:** no TAF, no satellite, no aerosol or AQI data, no flight data. Everything is METAR-only, which is what makes the backtest leakage-free.

## Features

Dewpoint spread at issue, its evening minimum, the moistening rate after noon, temperature, dewpoint, wind speed, the evening's strongest wind, the share of calm hours, cloud cover and base, prevailing visibility, whether mist or haze was already reported, night length from solar geometry, the previous morning's visibility, and the day of December.

## How the headline is produced

`P(fog at some point in the window)` is `1 - prod(1 - p_hour)` over the 04:00-10:00 hours from the hourly head, Platt-calibrated once on the training seasons, then floored at the most likely single hour so it can never fall below its own curve. The separate window head is still computed as an internal cross-check but is no longer serialised to the client: it is not the number on the page, and shipping it beside the real headline invited exactly the misreading it caused, where the two disagreed in a way that was arithmetically impossible. The payload carries `model_version`, a fingerprint of the model artifacts, so any number served can be matched to the model that produced it.

## Performance (December 2025, held out, for the number shown)

| Head | Brier | Brier skill | AUC | Precision | Recall |
|---|---|---|---|---|---|
| headline (derived) | 0.112 | +0.54 | 0.939 | 0.81 | 0.90 |
| `fog_1000m` (reference head) | 0.125 | +0.49 | 0.934 (0.832-0.996) | 0.84 | 0.84 |
| `lvp_550m` | 0.104 | +0.61 | 0.962 (0.883-1.000) | 0.80 | 0.92 |
| `hourly_1000m` | 0.104 | +0.59 | 0.937 (0.913-0.958) | 0.85 | 0.89 |
| `outlook_1000m` | 0.104 | +0.58 | 0.961 | 0.78 | 0.95 |

Detection by severity, `fog_1000m`: every morning below 550 m was flagged (13/13); every morning below 300 m was flagged (8/8); 3 of 6 mornings in the 550-1,000 m band were flagged; 3 of 12 clear mornings were flagged.

On December 2026 to date (17 mornings, not used for training or tuning) the headline scores Brier 0.242 and AUC 0.743 — worse than the held-out season, catching all 7 fogged mornings with 4 false alarms. In the 70%+ band it delivered 67% against a mean predicted 83%, i.e. calibration drift, and 3 of the 4 false alarms stopped at 1.0–1.1 km, i.e. sensitivity around the 1,000 m line. The correct remedy is recalibration on a complete season, not a threshold change mid-season. Treat the December 2025 numbers as an optimistic estimate, not a promise.

## Calibration

Platt scaling fitted on five-fold out-of-fold predictions from the training seasons only. The test-season reliability table is in `docs/BACKTEST.md`; the top bin (predicted 0.94) observed 0.94. Mid-range bins over-predict (predicted 0.48, observed 0.25 with n=8), so a 50% reading should be read as "possible", not "coin flip".

## Intended use

Deciding which departure to book, and understanding why the morning is risky. It is a planning aid for an individual traveller.

## Out of scope

- Flight-level predictions. Fog probability is not a delay or cancellation probability; airline operations, aircraft capability and slot management all intervene.
- Any airport other than VIDP, and any month other than December.
- Safety-critical or operational aviation decisions. This is not an aviation weather product and is not approved for operational use.
- Real-time nowcasting: the product's cadence is one issue a day at 16:00 IST.

## Ethical notes

No personal data is processed. The only inputs are public weather reports. The known bias is optimism in the first weeks of a new season (see the 2026 live check), which is why every published number carries its sample size and interval.

## Maintenance

`make train` rebuilds every artifact from the raw archive; `reports/backtest.json` is the single source of truth for every number shown on the site. Re-run the backtest at the end of each season and update the card.
