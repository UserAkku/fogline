# Fogline

**Will the fog eat your flight?**

Delhi's December fog does not cancel flights. It delays them for six hours, in a queue you cannot see from the terminal. Fogline forecasts the one thing a traveller can still change: which departure to book.

It issues a probability at **16:00 IST** for the next morning's **04:00-10:00 IST** departure window at **IGI (VIDP)** — 12 to 18 hours ahead — from three Decembers of METAR history and a physics-informed model, and turns it into a decision rather than a dashboard.

![Fogline](docs/screenshot.png)

## The decision it makes

| Question | Answer it gives |
|---|---|
| Will the morning be fogged in? | One probability, calibrated, with the operating threshold shown |
| Which of two departures is safer? | 06:00 at 100% against 14:00 at 6% — "book the afternoon" |
| When will it be worst? | An hourly curve from 18:00 to 12:00, with what the airport actually reported at each past hour |
| Is next week bad? | Seven mornings from a second model, trained and validated on archived forecast inputs |
| Why this number? | The four terms that moved it most, in plain language |
| Does the model actually work? | A held-out backtest against three baselines, with confidence intervals, on the page |

## Does it work?

Trained on **December 2023 + December 2024** (61 mornings). Tested on **December 2025** (31 mornings), a season the model never saw. Split by season, never random.

| Model | Brier | Brier skill vs climatology | AUC | Precision | Recall |
|---|---|---|---|---|---|
| **Fogline** | **0.112** | **+0.54** | **0.939** | **0.81** | **0.90** |
| Climatology (train base rate) | 0.246 | — | 0.500 | 0.61 | 1.00 |
| Persistence (yesterday's morning) | 0.161 | — | 0.838 | 0.89 | 0.84 |
| Hand-set radiation-fog screen | 0.217 | — | 0.789 | 1.00 | 0.58 |

Of the 13 mornings in December 2025 that went below 550 m, the model flagged 12. Of the seven that went below 200 m — the mornings that actually wreck a schedule — it flagged all seven. It also flagged three clear mornings, and the page says so.

The headline is not a separate model: it is the hourly curve combined over the window (`1 - prod(1 - p_hour)`), calibrated once on the training seasons, and floored at the most likely single hour so it can never sit below its own curve. A second head predicts low-visibility procedures (below 550 m): Brier 0.104, AUC 0.962, and at its 0.28 threshold it catches 12 of 13 with 3 false alarms.

Everything above is regenerated from `reports/backtest.json` by `make backtest`; the long form is in [`docs/BACKTEST.md`](docs/BACKTEST.md).

### This season, next to the held-out one

| Season | Mornings | Fogged | Brier | AUC | Flags that were right | Caught |
|---|---|---|---|---|---|---|
| December 2025 (held out) | 31 | 19 | 0.112 | 0.939 | 81% | 17 of 19 |
| December 2026 to date | 17 | 7 | 0.242 | 0.743 | 58% | 7 of 7 |

When it said 70% or more this month, fog arrived on 5 of 8 mornings against a mean predicted 92% — it is running hot. Four of the five false alarms stopped at 1.0–1.1 km, right at the line, so part of the gap is threshold sensitivity and part is calibration drift. The fix is recalibration on a full season at season end, not on 17 mornings and not a lowered threshold. The same features against a 1,500 m label score Brier 0.083 / AUC 0.935 (Dec 2025) and 0.125 / 0.970 (Dec 2026), which is why the product keeps the standard 1,000 m fog definition instead of shopping for a kinder threshold.

### What is honest about it

- **No TAF leakage.** Every feature is something an observer could have read at 16:00 IST. The backtest is METAR-only.
- **No accuracy theatre.** A 61% base rate makes "90% accurate" meaningless, so the repo reports Brier skill, AUC with a bootstrap interval, precision and recall at an operating threshold chosen on training data only.
- **Ablations are published, including the one that failed.** The previous morning's visibility adds nothing measurable (AUC 0.934 with or without it); the repo keeps the pre-registered feature set and says so.
- **The live season runs hotter than the backtest, and the page says so first.** See the table above: 0.249 Brier on this month against 0.125 held out, with the misses named in `reports/backtest.json` under `holdout_2026`. A model that only reports its best season is a brochure.
- **It forecasts the airport, not your airline.** Fog probability is not a delay guarantee.

## How it works

```
Aviation Weather Center ──┐
                          ├─► EventBridge (hourly) ─► Lambda ingest ─► DynamoDB (observations)
IEM METAR archive ────────┘                                    └────► S3 (raw METAR archive)

EventBridge (16:00 IST) ─► Lambda predict ─► model ─► DynamoDB (issued forecast)
                                   │
API Gateway ─► Lambda predict ─────┴─► JSON ─► the site on S3 website hosting
```

| Service | What it actually does here |
|---|---|
| **EventBridge** | Fires the hourly ingest and the 16:00 IST issue. The schedule is the product: a forecast nobody issued at the right hour is a chart. |
| **Lambda** | Parses METAR, builds the feature vector, runs the model and serves the API. Standard library only, so cold starts stay short. |
| **DynamoDB** | Observations keyed by station + timestamp with a 45-day TTL, and issued forecasts keyed by station + target date so a later page view reads the same number. |
| **S3** | The raw METAR archive (every report the ingest saw) and the model artifact. The archive is what makes the backtest reproducible. |
| **API Gateway (HTTP API)** | `/api/forecast`, `/api/backtest`, `/api/health`. |
| **S3 website hosting** | Serves the site itself. CloudFront is not in the deployed path: the account was still in verification, so new distributions were refused. The HTTPS variant is kept on the `cloudfront-https` branch for when that clears. |

Deployment is one command: `./infra/deploy.sh` (SAM). Everything runs locally too — `make train && make serve` — with no AWS account, which is how it was developed.

## The model

A calibrated logistic regression on 15 features, chosen because a judge can ask "why this number?" and get an answer that is not a shrug:

- **Dewpoint spread** at issue, its minimum over the evening, and how fast the air moistened after noon
- **Wind** at issue, the evening's strongest, and the share of calm hours
- **Cloud** cover and base (clear skies radiate heat away faster)
- **Visibility and weather already present** (mist or haze at 16:00 is the strongest single term)
- **Night length** from solar geometry at 28.56°N — the physical driver of radiative cooling
- **Season position** and the previous morning's visibility

Trained with IRLS and L2, calibrated with Platt scaling on out-of-fold predictions, exported as JSON so inference needs nothing but `math`. Coefficients, the reliability table and the feature-block ablations are all in [`docs/BACKTEST.md`](docs/BACKTEST.md).

## Repo layout

```
core/            METAR parser, feature builder, model, metrics, forecast, outlook, storage adapters
scripts/         fetch_metar.py · build_dataset.py · train.py · train_outlook.py · serve.py · render_backtest.py
services/        ingest/handler.py · predict/handler.py   (Lambda entry points)
infra/           template.yaml (SAM) · deploy.sh
web/             index.html · styles.css · app.js  (no framework, no build step)
data/            raw METAR cache · samples.json · model/heads.json · climatology.json
reports/         backtest.json · outlook-validation.json
docs/            BACKTEST.md · MODEL_CARD.md · screenshot.png
tests/           unit tests for the parser, the features, the model, the decision logic and both Lambda handlers
```

## Run it

```bash
make train     # fetch METAR history, rebuild samples, train both models, render the backtest
make serve     # http://127.0.0.1:8000
make test      # unit tests
```

Requires Python 3.10+ and numpy (training only). No API keys: the METAR sources are public.

## Deploy it

```bash
AWS_REGION=ap-south-1 ./infra/deploy.sh
```

Needs the AWS CLI and the SAM CLI. It builds the stack, publishes the site to S3, points it at the API through `web/config.js`, and prints both URLs. On the free tier this fits inside Lambda's and DynamoDB's always-free allowances; at this volume the only line items that can accrue are S3 storage and requests.

## Data

- **METAR history and live reports:** Iowa Environmental Mesonet (`mesonet.agron.iastate.edu`) and the Aviation Weather Center data API (`aviationweather.gov`), both free and public.
- **Outlook inputs:** Open-Meteo forecast and historical-forecast APIs, free for non-commercial use.

No proprietary data, no paid APIs, no scraped personal information.

## What is genuinely new here

Fog forecasting is not new and Delhi's fog has been modelled for decades. What is not common in a student hackathon — or in most weather apps — is the combination: a **held-out, season-split backtest with baselines and confidence intervals**, an **explicit decision** instead of a dashboard, and a page that **shows where the model is wrong**. The honest version of this idea is more interesting than a 99%-accurate claim, and it is the part that survives a judge asking "how do you know".

## Limits

- One airport, one season, 61 training mornings. The confidence intervals are wide and published.
- Radiation fog is not the only fog; advection and aerosol effects are not modelled directly.
- The outlook model is a planning aid: it was validated on archived forecast inputs, but a seven-day forecast is not a booking signal.
- Not affiliated with DIAL, IGI, or any airline.

## Built with AI coding tools

The code, the tests and the demo were written with **Claude (Anthropic)** used as the coding agent, directed by the author, who read and ran every change. **ChatGPT (GPT-6.3 Astra)** was used for an independent review of this submission against the event's judging criteria. No other AI coding tools were used. Every library, dataset and data source is listed above, and all of them are open or public.

MIT licensed. Built for Winter Hacks 2026 (Bharat Builds Tour, AWS Builder Center).
