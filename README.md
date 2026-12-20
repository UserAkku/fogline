# Fogline

**Will the fog eat your flight?**

[![Licence](https://img.shields.io/badge/licence-MIT-111111?style=flat-square)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-45%20passing-111111?style=flat-square)](#run-it)
[![Live](https://img.shields.io/badge/live-deployed%20on%20AWS-111111?style=flat-square)](https://fogline.akhileshkumar.in)
[![Demo](https://img.shields.io/badge/demo-2%3A34%20on%20YouTube-111111?style=flat-square)](https://youtu.be/I8PiLjLbomA)
[![Short demo](https://img.shields.io/badge/short%20demo-1%3A42%20site%20only-111111?style=flat-square)](https://youtu.be/1pNjMtV5RFE)

Delhi's December fog rarely cancels flights. It can delay them for six hours, in a queue you cannot see from the terminal. Fogline forecasts the one thing a traveller can still change: which departure to book.

It issues a probability at **16:00 IST** for the next morning's **04:00-10:00 IST** departure window at **IGI (VIDP)** — 12 to 18 hours ahead — from three Decembers of METAR history and a physics-informed model, and turns it into a decision rather than a dashboard.

![Fogline, the deployed site](docs/readme-hero.png)

*The deployed page, captured on 20 December 2026: one probability, the same route at two departures, and the sentence that decides between them. The small numbers are per departure; the large one is fog at any point in the window.*

## What a judge can check in a minute

| Claim | Number | Where to verify it |
|---|---|---|
| Held-out Brier, December 2025 (31 mornings the model never saw) | **0.114** | [`reports/backtest.json`](reports/backtest.json), `heads.fog_1000m.derived.test_2025.brier` |
| Held-out AUC | **0.934** | same file, `.auc` |
| Fogged mornings caught | **17 of 19** | same file, `.at_threshold.tp` and `.fog_mornings` |
| False alarms on the held-out season | **4** | same file, `.at_threshold.fp` |
| This season so far (17 mornings, misses included) | **0.2329 Brier, 0.771 AUC** | same file, `heads.fog_1000m.derived.holdout_2026` |
| Unit tests | **45 passing** | `python3 -m unittest discover -s tests` |
| The deployed API answers | [`/api/forecast`](https://i8e3edofg8.execute-api.ap-south-1.amazonaws.com/prod/api/forecast) | open it; the JSON carries the model fingerprint |
| The demo | **2:34, unlisted** | https://youtu.be/I8PiLjLbomA |
| A shorter walkthrough, site only, no AWS panel | **1:42, unlisted** | https://youtu.be/1pNjMtV5RFE |

## What Winter Hacks asked for

| Requirement | Where it is met | Evidence |
|---|---|---|
| A public repository | this repository, MIT licensed | [`LICENSE`](LICENSE) |
| Built inside 17-20 December 2026 | every commit dated 18-20 December, the first at 18 Dec 07:10 IST | [`/commits/main`](../../commits/main) |
| Runs on AWS | SAM stack in `ap-south-1`: EventBridge, two Lambdas, DynamoDB, API Gateway, S3 | [`infra/template.yaml`](infra/template.yaml), the live API above |
| AWS shown in the demo, not only named in the write-up | API response, CloudWatch lines and the DynamoDB item from 1:56 to 2:34 | https://youtu.be/I8PiLjLbomA?t=116 |
| Demo video under three minutes, on YouTube | 2:34, unlisted | https://youtu.be/I8PiLjLbomA |
| A write-up: problem, build, where AWS fits | `SUBMISSION.md` | [`SUBMISSION.md`](SUBMISSION.md) |
| AI coding tools listed | Claude (Anthropic) as the coding agent, ChatGPT (GPT-6.3 Astra) for the review | [Built with AI coding tools](#built-with-ai-coding-tools) |
| Third-party work credited, with a licence | every dependency, font and data source | [`THIRD_PARTY.md`](THIRD_PARTY.md) |


## The decision it makes

| Question | Answer it gives |
|---|---|
| Will the morning be fogged in? | One probability, calibrated, with the operating threshold shown |
| Which of two departures is safer? | on the replay morning, 06:00 at 100% against 14:00 at 6% — "book the afternoon" |
| When will it be worst? | An hourly curve from 18:00 to 12:00, with what the airport actually reported at each past hour |
| Is next week bad? | Seven mornings from a second model, trained and validated on archived forecast inputs |
| Why this number? | The four terms that moved it most, in plain language |
| Does the model actually work? | A held-out backtest against three baselines, with confidence intervals, on the page |

## Does it work?

![The backtest panel on the deployed page](docs/readme-backtest.png)

*The held-out season and this one, side by side, on the deployed page. Every number is read from `reports/backtest.json` at render time.*

Trained on **December 2023 + December 2024** (61 mornings). Tested on **December 2025** (31 mornings), a season the model never saw. Split by season, never random.

| Model | Brier | Brier skill vs climatology | AUC | Precision | Recall |
|---|---|---|---|---|---|
| **Fogline, model head** | **0.126** | **+0.49** | **0.934** | **0.78** | **0.95** |
| Climatology (train base rate) | 0.246 | — | 0.500 | 0.61 | 1.00 |
| Persistence (yesterday's morning) | 0.161 | — | 0.838 | 0.89 | 0.84 |
| Hand-set radiation-fog screen | 0.217 | — | 0.789 | 1.00 | 0.58 |

This table compares the model head, like for like with the baselines. The headline the page shows is the derived one: Brier 0.114, skill +0.54, precision 0.81, recall 0.90. Of the 19 mornings in December 2025 that fogged, the combined headline caught 17. The two it missed and the four mornings it flagged that stayed clear are listed on the page, each with the visibility that morning actually reached.

The headline is not a separate model: it is the hourly curve combined over the window (`1 - prod(1 - p_hour)`), calibrated once on the training seasons, and floored at the most likely single hour so it can never sit below its own curve. A second head predicts low-visibility procedures (below 550 m): Brier 0.106, AUC 0.957, and at its 0.30 threshold it catches 12 of 13 with 3 false alarms.

Everything above is regenerated from `reports/backtest.json` by `make backtest`; the long form is in [`docs/BACKTEST.md`](docs/BACKTEST.md).

### This season, next to the held-out one

| Season | Mornings | Fogged | Brier | AUC | Flags that were right | Caught |
|---|---|---|---|---|---|---|
| December 2025 (held out) | 31 | 19 | 0.114 | 0.934 | 81% | 17 of 19 |
| December 2026 to date | 17 | 7 | 0.233 | 0.771 | 64% | 7 of 7 |

This month it flagged 11 mornings: all 7 that fogged, and 4 that did not. Three of those four stopped at 1.0–1.1 km, right at the line, so part of the gap is threshold sensitivity and part is calibration drift; the fourth reached 1.7 km. Two of the four were issued above 97%, which is the top band being overconfident rather than a coin flip. The fix is recalibration on a full season at season end, not on 17 mornings and not a lowered threshold. The same features against a 1,500 m label score Brier 0.083 / AUC 0.935 (Dec 2025) and 0.125 / 0.970 (Dec 2026), which is why the product keeps the standard 1,000 m fog definition instead of shopping for a kinder threshold.

### What is honest about it

- **Leakage, and what it cost.** Until 19 December the evening feature window ran to 16:59, so a 16:30 report could feed a forecast issued at 16:00. That is future data and it was ours. The window now ends at 16:00 sharp, with a regression test that a 16:30 observation cannot change the feature vector. Retraining on the strict cutoff moved December 2025 from Brier 0.112 to 0.114 and this season from 0.242 to 0.233, with the same 17 of 19 mornings caught. Every number on this page is from the corrected run.
- **No TAF leakage.** Every feature is something an observer could have read at 16:00 IST. The backtest is METAR-only.
- **No accuracy theatre.** A 61% base rate makes "90% accurate" meaningless, so the repo reports Brier skill, AUC with a bootstrap interval, precision and recall at an operating threshold chosen on training data only.
- **Ablations are published, including the one that failed.** The previous morning's visibility adds nothing measurable (AUC 0.934 with or without it); the repo keeps the pre-registered feature set and says so.
- **The live season runs hotter than the backtest, and the page says so first.** See the table above: 0.233 Brier on this month against 0.114 held out, with the misses named in `reports/backtest.json` under `holdout_2026`. A model that only reports its best season is a brochure.
- **It forecasts the airport, not your airline.** Fog probability is not a delay guarantee.

## How it works

```
Aviation Weather Center ──┐
                          ├─► EventBridge (hourly) ─► Lambda ingest ─► DynamoDB (observations)
IEM METAR archive ────────┘                                    └────► S3 (raw METAR archive)

EventBridge (16:00 IST) ─► Lambda predict ─► model ─► DynamoDB (issued forecast)
                                   │
API Gateway ─► Lambda predict ─────┴─► JSON ─► the site on S3 website hosting, fronted by CloudFront
```

| Service | What it actually does here |
|---|---|
| **EventBridge** | Fires the hourly ingest and the 16:00 IST issue. The schedule is the product: a forecast nobody issued at the right hour is a chart. |
| **Lambda** | Parses METAR, builds the feature vector, runs the model and serves the API. Standard library only, so cold starts stay short. |
| **DynamoDB** | Observations keyed by station + timestamp with a 45-day TTL, and issued forecasts keyed by station + target date so a later page view reads the same number. |
| **S3** | The raw METAR archive (every report the ingest saw) and the model artifact. The archive is what makes the backtest reproducible. |
| **API Gateway (HTTP API)** | `/api/forecast`, `/api/backtest`, `/api/health`. |
| **S3 website hosting** | Still the origin: the bucket serves the site, and CloudFront terminates TLS in front of that S3 website endpoint. The page opens over HTTPS at `https://fogline.akhileshkumar.in` on any device, with a free ACM wildcard certificate for `*.akhileshkumar.in`, and plain HTTP redirects to HTTPS. CloudFront caches the static files for five minutes; the forecast number itself is fetched live from the API, which sends `no-store`. |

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

`make test` runs 45 tests. Forty-one need nothing but Python; the four that cover the trainer need NumPy, which `make setup` installs. The Lambda handlers and everything they import run on the standard library alone.

Requires Python 3.10+ and numpy (training only). No API keys: the METAR sources are public.

## Deploy it

```bash
AWS_REGION=ap-south-1 ./infra/deploy.sh
```

Needs the AWS CLI and the SAM CLI. It builds the stack, publishes the site to S3, points it at the API through `web/config.js`, and prints both URLs. On the free tier this fits inside Lambda's and DynamoDB's always-free allowances; at this volume the only line items that can accrue are S3 storage and requests.

## Data

- **METAR history and live reports:** Iowa Environmental Mesonet (`mesonet.agron.iastate.edu`) and the Aviation Weather Center data API (`aviationweather.gov`), both free and public.
- **Outlook inputs:** Open-Meteo forecast and historical-forecast APIs (https://open-meteo.com/), used under CC BY 4.0 (https://open-meteo.com/en/license). The outlook model reads their archived forecast fields and aggregates them into the evening feature vector; the data itself is unmodified.

No proprietary data, no paid APIs, no scraped personal information.

## Third-party components

- **numpy** (BSD-3-Clause), training only.
- **AWS SAM CLI and boto3** (Apache-2.0), build and deploy.
- **Playwright** (Apache-2.0), used to record the demo video and nothing else; not a runtime dependency.
- **Google Fonts:** Instrument Serif, Inter and JetBrains Mono, SIL Open Font License 1.1, linked from `web/index.html`.
- **Data:** Iowa Environmental Mesonet and the Aviation Weather Center data API (public, US Government work); Open-Meteo under CC BY 4.0, attributed above.

The generated `data/samples.json` in this repository predates the last change to the dataset builder. The raw METAR archive and `scripts/build_dataset.py` are both committed, so `make train` regenerates it exactly.

## What is genuinely new here

Fog forecasting is not new and Delhi's fog has been modelled for decades. What is not common in a student hackathon — or in most weather apps — is the combination: a **held-out, season-split backtest with baselines and confidence intervals**, an **explicit decision** instead of a dashboard, and a page that **shows where the model is wrong**. The honest version of this idea is more interesting than a 99%-accurate claim, and it is the part that survives a judge asking "how do you know".

## Limits

- One airport, one season, 61 training mornings. The confidence intervals are wide and published.
- Radiation fog is not the only fog; advection and aerosol effects are not modelled directly.
- The outlook model is a planning aid: it was validated on archived forecast inputs, but a seven-day forecast is not a booking signal.
- Not affiliated with DIAL, IGI, or any airline.

## Built with AI coding tools

The code, the tests and the demo were written with **Claude (Anthropic)** used as the coding agent, directed by the author. **ChatGPT (GPT-6.3 Astra)** was used for an independent review of this submission against the event's judging criteria. No other AI coding tools were used. Every library, dataset and data source is listed above, and all of them are open or public.

MIT licensed. Built for Winter Hacks 2026 (Bharat Builds Tour, AWS Builder Center).

