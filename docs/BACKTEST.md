# Fogline backtest

Generated 2026-12-18T01:38:21+00:00 from `reports/backtest.json`. Data: Iowa Environmental Mesonet, as-reported METAR for VIDP (Delhi IGI).

- Train: December 2023, 2024 (61 mornings)
- Test: December 2025 (31 mornings), never seen in training
- Issue hour: 16:00 IST, 12-18 hours before the 04:00-10:00 IST window
- Split is by season, never random, and no feature uses anything later than the issue hour.

## fog: prevailing visibility below 1,000 m

31 scored mornings, 19 fogged, base rate 0.613.

| Model | Brier | Brier skill | AUC | Precision | Recall |
|---|---|---|---|---|---|
| **Fogline** | 0.1246 | 0.493 | 0.934 | 0.842 | 0.842 |
| climatology | 0.2457 | — | 0.5 | 0.613 | 1.0 |
| persistence | 0.1613 | — | 0.838 | 0.889 | 0.842 |
| physics_rule | 0.2165 | — | 0.789 | 1.0 | 0.579 |

**Detection by severity band** (flagged at the operating threshold)

| Observed visibility | Mornings | Flagged | Detection rate |
|---|---|---|---|
| 0-200 m | 7 | 7 | 1.0 |
| 200-300 m | 1 | 1 | 1.0 |
| 300-550 m | 5 | 5 | 1.0 |
| 550-1000 m | 6 | 3 | 0.5 |
| 1000 m and above | 12 | 3 | 0.25 |

**Reliability**

| Predicted bin | n | Mean predicted | Observed rate |
|---|---|---|---|
| 0-20% | 1 | 0.001 | 0.0 |
| 20-40% | 2 | 0.27 | 0.0 |
| 40-60% | 8 | 0.479 | 0.25 |
| 60-80% | 3 | 0.646 | 0.333 |
| 80-100% | 17 | 0.944 | 0.941 |

## low-visibility procedures: visibility below 550 m

31 scored mornings, 13 fogged, base rate 0.419.

| Model | Brier | Brier skill | AUC | Precision | Recall |
|---|---|---|---|---|---|
| **Fogline** | 0.1038 | 0.613 | 0.962 | 0.8 | 0.923 |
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
| 0-20% | 15 | 0.063 | 0.0 |
| 20-40% | 3 | 0.297 | 0.333 |
| 40-60% | 6 | 0.507 | 1.0 |
| 60-80% | 7 | 0.716 | 0.857 |

## hourly fog probability (visibility below 1,000 m at that hour)

402 scored hours, 175 fogged, base rate 0.435.

| Model | Brier | Brier skill | AUC | Precision | Recall |
|---|---|---|---|---|---|
| **Fogline** | 0.1036 | 0.588 | 0.937 | 0.852 | 0.886 |

**Reliability**

| Predicted bin | n | Mean predicted | Observed rate |
|---|---|---|---|
| 0-20% | 202 | 0.041 | 0.074 |
| 20-40% | 31 | 0.296 | 0.452 |
| 40-60% | 28 | 0.51 | 0.714 |
| 60-80% | 29 | 0.724 | 0.862 |
| 80-100% | 112 | 0.94 | 0.902 |

**Skill by lead time**

| Lead time | n | Brier | AUC | Precision | Recall |
|---|---|---|---|---|---|
| 6-10h after issue | 62 | 0.1081 | 0.954 | 0.909 | 0.833 |
| 10-14h after issue | 123 | 0.0896 | 0.952 | 0.873 | 0.906 |
| 14-18h after issue | 124 | 0.0807 | 0.949 | 0.913 | 0.955 |
| 18-23h after issue | 93 | 0.1496 | 0.886 | 0.667 | 0.75 |

## seven-morning outlook, run on archived Open-Meteo forecast inputs

31 scored mornings, 19 fogged, base rate 0.613.

| Model | Brier | Brier skill | AUC | Precision | Recall |
|---|---|---|---|---|---|
| **Fogline** | 0.1038 | 0.578 | 0.961 | 0.783 | 0.947 |

**Reliability**

| Predicted bin | n | Mean predicted | Observed rate |
|---|---|---|---|
| 0-20% | 5 | 0.12 | 0.2 |
| 20-40% | 3 | 0.353 | 0.0 |
| 40-60% | 2 | 0.489 | 0.0 |
| 60-80% | 5 | 0.715 | 0.4 |
| 80-100% | 16 | 0.939 | 1.0 |

## What each block of features earns

| Feature block | Features | Brier | AUC |
|---|---|---|---|
| persistence_only | 1 | 0.2238 | 0.862 |
| physics_only | 14 | 0.1195 | 0.934 |
| full | 15 | 0.1246 | 0.934 |

The difference between the full model and the physics-only variant is inside the bootstrap confidence interval, so this repo does not claim persistence helps. The pre-registered feature set was kept.

## Issue hour ablation

| Issue hour | Head | Brier | AUC | Brier skill |
|---|---|---|---|---|
| 18:00 IST | fog_1000m | 0.1228 | 0.93 | 0.5 |
| 18:00 IST | lvp_550m | 0.1606 | 0.923 | 0.401 |

## Coefficients (standardised)

**fog_1000m**

| Feature | Weight |
|---|---|
| vis_eve_km | -1.559 |
| impaired_eve | 1.015 |
| calm_frac | 0.661 |
| night_hours | 0.599 |
| cloud_base_eve | 0.47 |
| dewp_eve | 0.435 |
| spread_trend | 0.407 |
| spread_eve | -0.329 |
| dec_day | 0.321 |
| wind_max_eve | -0.297 |
| wind_eve | 0.275 |
| cloud_oktas_eve | 0.113 |
| prev_morning_km | -0.099 |
| spread_min_eve | 0.076 |
| temp_eve | 0.002 |

**lvp_550m**

| Feature | Weight |
|---|---|
| prev_morning_km | -0.931 |
| vis_eve_km | -0.818 |
| wind_eve | -0.808 |
| temp_eve | 0.722 |
| dewp_eve | 0.638 |
| dec_day | 0.621 |
| spread_trend | 0.612 |
| night_hours | 0.525 |
| calm_frac | 0.323 |
| impaired_eve | 0.315 |
| cloud_oktas_eve | 0.307 |
| cloud_base_eve | 0.261 |
| spread_min_eve | -0.24 |
| spread_eve | -0.137 |
| wind_max_eve | 0.09 |
