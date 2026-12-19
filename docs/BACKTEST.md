# Fogline backtest

Generated 2026-12-19T11:55:59+00:00 from `reports/backtest.json`. Data: Iowa Environmental Mesonet, as-reported METAR for VIDP (Delhi IGI).

- Train: December 2023, 2024 (61 mornings)
- Test: December 2025 (31 mornings), never seen in training
- Issue hour: 16:00 IST, 12-18 hours before the 04:00-10:00 IST window
- Split is by season, never random, and no feature uses anything later than the issue hour.

## fog: prevailing visibility below 1,000 m

31 scored mornings, 19 fogged, base rate 0.613.

| Model | Brier | Brier skill | AUC | Precision | Recall |
|---|---|---|---|---|---|
| **Fogline** | 0.1259 | 0.488 | 0.934 | 0.783 | 0.947 |
| climatology | 0.2457 | — | 0.5 | 0.613 | 1.0 |
| persistence | 0.1613 | — | 0.838 | 0.889 | 0.842 |
| physics_rule | 0.2165 | — | 0.789 | 1.0 | 0.579 |

**Detection by severity band** (flagged at the operating threshold)

| Observed visibility | Mornings | Flagged | Detection rate |
|---|---|---|---|
| 0-200 m | 7 | 7 | 1.0 |
| 200-300 m | 1 | 1 | 1.0 |
| 300-550 m | 5 | 5 | 1.0 |
| 550-1000 m | 6 | 5 | 0.833 |
| 1000 m and above | 12 | 5 | 0.417 |

**Reliability**

| Predicted bin | n | Mean predicted | Observed rate |
|---|---|---|---|
| 0-20% | 1 | 0.001 | 0.0 |
| 20-40% | 2 | 0.275 | 0.0 |
| 40-60% | 8 | 0.475 | 0.25 |
| 60-80% | 3 | 0.66 | 0.333 |
| 80-100% | 17 | 0.942 | 0.941 |

## low-visibility procedures: visibility below 550 m

31 scored mornings, 13 fogged, base rate 0.419.

| Model | Brier | Brier skill | AUC | Precision | Recall |
|---|---|---|---|---|---|
| **Fogline** | 0.1056 | 0.606 | 0.957 | 0.8 | 0.923 |
| climatology | 0.2682 | — | 0.5 | 0.0 | 0.0 |
| persistence | 0.1613 | — | 0.829 | 0.833 | 0.769 |
| physics_rule | 0.1132 | — | 0.857 | 0.909 | 0.769 |

**Detection by severity band** (flagged at the operating threshold)

| Observed visibility | Mornings | Flagged | Detection rate |
|---|---|---|---|
| 0-200 m | 7 | 6 | 0.857 |
| 200-300 m | 1 | 1 | 1.0 |
| 300-550 m | 5 | 5 | 1.0 |
| 550-1000 m | 6 | 3 | 0.5 |
| 1000 m and above | 12 | 0 | 0.0 |

**Reliability**

| Predicted bin | n | Mean predicted | Observed rate |
|---|---|---|---|
| 0-20% | 15 | 0.065 | 0.0 |
| 20-40% | 3 | 0.283 | 0.333 |
| 40-60% | 6 | 0.517 | 1.0 |
| 60-80% | 7 | 0.69 | 0.857 |

## hourly fog probability (visibility below 1,000 m at that hour)

402 scored hours, 175 fogged, base rate 0.435.

| Model | Brier | Brier skill | AUC | Precision | Recall |
|---|---|---|---|---|---|
| **Fogline** | 0.1021 | 0.594 | 0.937 | 0.836 | 0.903 |

**Reliability**

| Predicted bin | n | Mean predicted | Observed rate |
|---|---|---|---|
| 0-20% | 200 | 0.041 | 0.065 |
| 20-40% | 32 | 0.291 | 0.469 |
| 40-60% | 27 | 0.505 | 0.741 |
| 60-80% | 30 | 0.718 | 0.867 |
| 80-100% | 113 | 0.938 | 0.894 |

**Skill by lead time**

| Lead time | n | Brier | AUC | Precision | Recall |
|---|---|---|---|---|---|
| 6-10h after issue | 62 | 0.1058 | 0.958 | 0.909 | 0.833 |
| 10-14h after issue | 123 | 0.0873 | 0.954 | 0.862 | 0.943 |
| 14-18h after issue | 124 | 0.0807 | 0.95 | 0.875 | 0.955 |
| 18-23h after issue | 93 | 0.1478 | 0.889 | 0.676 | 0.781 |

## What each block of features earns

| Feature block | Features | Brier | AUC |
|---|---|---|---|
| persistence_only | 1 | 0.2238 | 0.862 |
| physics_only | 14 | 0.1221 | 0.934 |
| full | 15 | 0.1259 | 0.934 |

The difference between the full model and the physics-only variant is inside the bootstrap confidence interval, so this repo does not claim persistence helps. The pre-registered feature set was kept.

## Issue hour ablation

| Issue hour | Head | Brier | AUC | Brier skill |
|---|---|---|---|---|
| 18:00 IST | fog_1000m | 0.1177 | 0.93 | 0.521 |
| 18:00 IST | lvp_550m | 0.1599 | 0.923 | 0.404 |

## Coefficients (standardised)

**fog_1000m**

| Feature | Weight |
|---|---|
| vis_eve_km | -1.536 |
| impaired_eve | 1.022 |
| calm_frac | 0.649 |
| night_hours | 0.612 |
| cloud_base_eve | 0.453 |
| dewp_eve | 0.341 |
| spread_trend | 0.334 |
| dec_day | 0.321 |
| spread_min_eve | -0.26 |
| spread_eve | -0.217 |
| wind_max_eve | -0.171 |
| wind_eve | 0.16 |
| cloud_oktas_eve | 0.094 |
| prev_morning_km | -0.09 |
| temp_eve | 0.088 |

**lvp_550m**

| Feature | Weight |
|---|---|
| wind_eve | -0.987 |
| prev_morning_km | -0.942 |
| vis_eve_km | -0.773 |
| temp_eve | 0.67 |
| dewp_eve | 0.642 |
| dec_day | 0.639 |
| spread_trend | 0.595 |
| night_hours | 0.477 |
| impaired_eve | 0.278 |
| cloud_oktas_eve | 0.27 |
| cloud_base_eve | 0.248 |
| spread_eve | -0.165 |
| spread_min_eve | -0.153 |
| calm_frac | 0.069 |
| wind_max_eve | -0.015 |
