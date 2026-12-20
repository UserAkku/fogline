# Third-party components, licences and attribution

Fogline is MIT licensed (see `LICENSE`). Everything it depends on, and where it came from.

## Runtime dependencies

None at inference. Both Lambda handlers and everything they import use the Python standard library only, so the deployment package carries no third-party code. Training is the exception: `scripts/train.py`, `scripts/derive_window.py` and the four tests that cover the trainer need NumPy, which `make setup` installs.

## Build, training and recording

| Component | Licence | Used for |
|---|---|---|
| numpy | BSD-3-Clause | training and the backtest only, never at request time |
| boto3 | Apache-2.0 | deployment scripts and the Lambda storage adapters |
| AWS SAM CLI | Apache-2.0 | building and deploying the stack |
| Playwright | Apache-2.0 | recording the demo video, nothing else; not a runtime dependency |

## Fonts

`web/index.html` links three families from Google Fonts, each under the SIL Open Font License 1.1:

- Instrument Serif
- Inter
- JetBrains Mono

The font files are served by Google Fonts, not vendored into this repository.

## Data

| Source | What it provides | Terms |
|---|---|---|
| Iowa Environmental Mesonet (`mesonet.agron.iastate.edu`) | the METAR archive the model trains on and the backtest replays | free, public |
| Aviation Weather Center data API (`aviationweather.gov`) | live METAR for the hourly ingest | free, public, US Government work |
| Open-Meteo (`open-meteo.com`) | archived forecast fields for the seven-morning outlook | CC BY 4.0, https://open-meteo.com/en/license |

**Open-Meteo attribution.** The outlook model uses Open-Meteo's forecast and historical-forecast APIs under CC BY 4.0. The data is unmodified; the only transformation is the aggregation of hourly fields into the evening feature vector described in `scripts/train_outlook.py`. Attribution: weather data by Open-Meteo.com, licensed CC BY 4.0.

## What is ours

The METAR parser, the feature window, the model and its calibration, the backtest, the two Lambda handlers, the SAM template, the front end, the demo recording script and this write-up were written for this project. No code was copied from another project, and no dataset beyond the three public sources above is used.
