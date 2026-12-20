# Fogline — demo, shot list for the cut that exists

The recorded video is `fogline-demo-final.mp4`, 2:34, one pass, narrated. This file describes that cut, so a re-record reproduces it instead of inventing a new one.

A second, shorter cut exists: **1:42, unlisted, site only**. It is a screen walkthrough of the deployed page with the author's own voiceover, recorded 20 December 2026 against the corrected build, and it carries no AWS panel and no replay disclosure. The 2:34 cut described below remains the full record.

https://youtu.be/1pNjMtV5RFE

**Hard rules from the event:** the video has to show someone *using* the product and has to show AWS doing the work. So the AWS beat is on screen with real output, not a slide naming services.

Two sources, and the video says which is which on screen:

- **0:00 – 1:56** is the archived replay, served locally with `FOGLINE_DEMO_AT=2025-12-14T16:30:00 FOGLINE_DEMO_SOURCE=raw`. That gives a complete past morning, the issue of 14 December 2025 for the morning of 15 December 2025, which is a season the model never saw. The opening caption states the replay and holds it for the whole shot.
- **1:56 – 2:34** is the deployed stack in `ap-south-1`: the live API response, the CloudWatch lines, the DynamoDB item, and the deployed page.

---

## Before you hit record

- The replay server is up: `FOGLINE_DEMO_AT=2025-12-14T16:30:00 FOGLINE_DEMO_SOURCE=raw python3 scripts/serve.py --port 8200`.
- The stack is live and its URLs are in `web/config.js`. The AWS beat takes `--api-url` and `--live-url` from there.
- Narration timings are in `video/vo-timings.json`; `video/record.py --timings` makes each caption hold for its own clip plus 0.35 s, so the picture waits for the voice.
- The AWS beat text is `video/aws-panel.json`, verbatim output only. Nothing typed by hand goes in it.
- Browser zoom 110%, one window, no other tabs, notifications off.

---

## 0:00 – 0:10 · The dilemma, with the replay disclosed

**On screen:** the top of the page, then the compare panel: `06:00 — 100%`, `14:00 — 6%`. Caption, held for the whole shot: `Replay: the issue of 14 December 2025, for the morning of 15 December 2025.`

**Say:** "Replay: the issue of 14 December 2025, for the morning of 15 December 2025."

## 0:10 – 0:18 · The stake

**On screen:** the compare panel and the decision card.

**Say:** "Same route. Same price. One of these mornings gets eaten by fog."

## 0:18 – 0:25 · The recommendation

**On screen:** the decision card and **Book the afternoon.** The answer is legible on screen at twelve seconds; the voice lands it here.

**Say:** "06:00 or 14:00? Fogline says the afternoon, twelve hours before the airport knows."

## 0:25 – 0:40 · What it actually is

**On screen:** `MONDAY 15 DECEMBER · 04:00–10:00 IST`, the number, `ISSUED 14 Dec, 15:30 IST`, `LEAD TIME 12.5 h before the window`, and the current airport report.

**Say:** "One probability, for the morning departure window at IGI, issued at four in the afternoon the day before. Not a weather app, a booking decision with a timestamp on it. And what the airport is reporting right now."

## 0:40 – 1:11 · The curve, and what the airport really did

**On screen:** the hourly chart. Point at the dotted line (the window number, fog at any point, not at one hour), then the grey numbers under the axis, which are what VIDP actually reported at those hours.

**Say:** "Hour by hour, so you can see when it closes in and when it lifts. The grey numbers are what VIDP actually reported at those hours. The dotted line is the window number: fog at any point, not at one hour."

## 1:11 – 1:41 · Does it work, both seasons

**On screen:** the backtest panel. Point at `0.1123` held out, then `0.2423` for this season, then the baselines row, the severity rows and the calibration table.

**Say:** "Held out: December 2025, a season the model never saw, Brier 0.112. And this season, misses included: 0.242. It caught all seven fogged mornings. Every morning below 200 metres was flagged, and the false alarms are printed too."

Numbers the panel shows, all from `reports/backtest.json`:

- Held out, the derived headline: 31 mornings, Brier 0.1123, AUC 0.939, 17 of 19 caught, 4 false alarms.
- This season to date: 17 mornings, Brier 0.2423, AUC 0.743, 7 of 7 caught, 5 false alarms.
- The hourly head at its 0.62 threshold, which is what the severity rows and the baselines table use: Brier 0.1246, AUC 0.934, 84% / 84%. Severity: 8 of 8 below 300 m, 13 of 13 below 550 m, 3 of 6 in the 550 to 1,000 m band, and 3 of 12 clear mornings flagged.

## 1:41 – 1:56 · Why this number

**On screen:** the factor cards. Read two of them out.

**Say:** "It is a calibrated logistic regression, so every probability decomposes. Moistening rate, night length, wind, dewpoint. No black box, no invented confidence."

## 1:56 – 2:12 · AWS, doing the work

**On screen:** the terminal panel, drawn over the live API response, with the API URL in the corner. Three blocks, all verbatim:

1. `CloudWatch · /aws/lambda/fogline-predict-prod`, the issue line and the request line two seconds apart.
2. `Response · GET /api/forecast`, the morning block and the root `model_version`.
3. `DynamoDB · fogline-predictions-prod`, the stored item for VIDP / 2026-12-19.

**Say:** "The deployed API: API Gateway, the predict Lambda, reading what the hourly ingest wrote to DynamoDB. Same code, same model artifact, running in ap-south-1."

The three blocks carry the same `model_version`, so the log line, the response and the row can be matched by eye.

## 2:12 – 2:34 · The deployed site, and the close

**On screen:** the deployed site on tonight's issue: `37%`, `06:00 — 8%`, `14:00 — 6%`.

**Say:** "The same page, deployed, on tonight's issue: risk is low, and the two departures are a wash. Fogline doesn't change the weather. It changes which flight you book. github.com/UserAkku/fogline, the backtest, the model and every number on this page are public."

---

## What must be visible to satisfy the rules

- [x] Someone using the product (the click-through and the scroll are the use)
- [x] AWS named *and* shown working: CloudWatch lines, the live API response, the DynamoDB item
- [x] The deployed site, at its real URL (`fogline-web-916521377893-prod.s3-website.ap-south-1.amazonaws.com`)
- [x] The replay disclosed on screen for the whole opening shot
- [x] Under three minutes (2:34)

## What this cut does not contain

The stale-feed beat (feed down, banner, dimmed number, recovery) was in an earlier shot list and is not in this cut: there is no narration line for it. If it goes back in, it needs its own line and a re-record, and it belongs after the deployed-site beat so the viewer has already seen the number working normally.

