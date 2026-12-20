# Fogline — Winter Hacks 2026 submission

**Will the fog eat your flight?** A 12–18 hour fog forecast for Delhi IGI (VIDP) that ends in a booking decision instead of a dashboard.

Repo: https://github.com/UserAkku/fogline · Live site: https://fogline.akhileshkumar.in · Demo video (2:34, unlisted): https://youtu.be/I8PiLjLbomA
Shorter walkthrough (1:42, unlisted, site only, no AWS panel): https://youtu.be/1pNjMtV5RFE

---

## 1. Idea and impact

Delhi's December fog rarely cancels a flight. It can delay it for six hours, in a queue you cannot see from the terminal, and the cost lands on a person who booked the 06:00 because it was cheapest. Weather apps answer "what is the weather". None answers the question a traveller actually has at 16:00 the day before: **which of these two departures is less likely to be eaten?**

Fogline forecasts visibility at the airport for the next morning's 04:00–10:00 departure window, 12–18 hours ahead, and prints one recommendation: on the replay morning, 06:00 at 100% against 14:00 at 6%, book the afternoon.

Why this is not an AQI dashboard:

- The output is a decision with a cost attached, not a chart to interpret.
- The claim is falsifiable and tested against a season the model never saw.
- The page publishes where the model is wrong, including four false alarms on the held-out season, five this season, and a live season that runs hotter than the backtest.

Who it helps: anyone flying out of Delhi in December, and the person booking for a family. It also gives a traveller something to say to an airline desk: a probability with a date and a threshold, not a feeling.

## 2. Built on AWS

Every service does a job that would be missing without it. The deployment is a single SAM stack (`infra/template.yaml`) and one command (`./infra/deploy.sh`).

| Service | The job it does |
|---|---|
| **EventBridge** | Two schedules: hourly METAR ingest, and the 16:00 IST issue. The schedule is the product — a forecast issued at the wrong hour is just a chart. |
| **Lambda** (×2) | `ingest` parses METAR and writes observations; `predict` builds features, runs the model, stores the issued forecast and serves the API. Standard library only, so cold starts stay short. |
| **DynamoDB** | `fogline-observations` (station + timestamp, 45-day TTL) and `fogline-predictions` (station + target date). The predictions table is what makes a later page view show the same number that was issued at 16:00. |
| **S3** | The raw METAR archive — every report the ingest saw — and the model artifact. The archive is what makes the backtest reproducible instead of a claim. |
| **API Gateway (HTTP API)** | `/api/forecast`, `/api/backtest`, `/api/health`. The health route reports how old the last observation is, so a judge can check the feed is current without reading the page. |
| **S3 static website hosting** | Still the origin: the bucket serves the site. CloudFront sits in front of that S3 website endpoint and terminates TLS, so the page opens over HTTPS at https://fogline.akhileshkumar.in on any device, with a free ACM wildcard certificate for *.akhileshkumar.in. Plain HTTP redirects to HTTPS. |

The demo video shows the API request, the Lambda execution log and the DynamoDB write, not a slide naming AWS.

**Deployed:** stack live in `ap-south-1` on account 916521377893, deployed from this repo with `./infra/deploy.sh`. Site: https://fogline.akhileshkumar.in — CloudFront terminating TLS in front of the S3 website origin at fogline-web-916521377893-prod.s3-website.ap-south-1.amazonaws.com · API: https://i8e3edofg8.execute-api.ap-south-1.amazonaws.com/prod/api/forecast. The video's AWS beat is this stack, not a local run.

## 3. Design and usability

The page is one screen of judgement, in the order a traveller needs it:

1. The number, the window it refers to, and the sentence that tells you what to do.
2. The same route at two departure times, with the recommendation written out.
3. An hourly curve, with what the airport actually reported at every past hour underneath the forecast.
4. A seven-morning planning strip, in bands, with the band's held-out hit rate.
5. The backtest, including what got caught and what got missed.
6. The four factors that moved this forecast, in plain language.

Design decisions worth naming: no purple gradients and no dashboard chrome; type does the work; the probability is the largest object on the page and the risk colour is the only saturated colour; the state of the data is always visible (a stale feed says so in a banner and dims the number rather than hiding the problem). It works at 1440 and at 390 pixels wide.

## 4. Execution

- **Real data, real model.** Three Decembers of as-reported METAR from the Iowa Environmental Mesonet, plus live reports from the Aviation Weather Center.
- **No leakage.** Features come from 12:00–16:00 IST the day before; the label from 04:00–10:00 IST on the target morning. The split is by season, never random, and the backtest is METAR-only.
- **Numbers with baselines, held-out season first.** December 2025 (31 mornings, never seen): the derived headline scores Brier 0.114, skill +0.54 over climatology, precision 0.81, recall 0.90. The model head behind it, which is what the baselines are compared against like for like, scores Brier 0.126, AUC 0.934, precision 0.78, recall 0.95, against 0.246 for climatology, 0.161 for persistence and 0.217 for a fitted dewpoint screen. Of the 19 mornings that fogged, it caught 17, and the four mornings it flagged that stayed clear are listed on the page with the visibility each morning actually reached.
- **And this season, stated next to it rather than buried.** December 2026 to date: 17 mornings, 7 fogged, Brier 0.233, AUC 0.771. It flagged 11 mornings: it caught all seven that fogged and raised four false alarms, all four listed on the page with the visibility each morning actually reached. Two of the four were issued above 97%, which is the top band being overconfident rather than a coin flip. A judge can check that against today's METAR rather than take the held-out season on trust.
- **The headline and the curve cannot contradict each other.** The window probability is derived from the hourly curve rather than from a second model: the hours are combined, the combination is calibrated once on the training seasons, and the result is floored at the most likely single hour. An earlier build had two heads trained on different labels, and on 19 December they disagreed by a factor of six — a window probability of 53% over a curve that never passed 9%, which is arithmetically impossible. That build is not the one deployed.
- **Leakage, found and fixed before submission.** Until 19 December the evening feature window ran to 16:59, so a 16:30 report could feed a forecast issued at 16:00. That is future data. The window now ends at 16:00 sharp and a regression test asserts that a 16:30 observation cannot change the feature vector. Retraining on the strict cutoff moved December 2025 from Brier 0.112 to 0.114 and this season from 0.242 to 0.233, with the same 17 of 19 mornings caught. Every number in this document is from the corrected run.
- **Diagnosis, not a cosmetic fix.** Three of this season's four false alarms stopped at 1.0–1.1 km, right at the line, and the fourth reached 1.7 km, so part of the gap is threshold sensitivity around 1,000 m. The rest is calibration drift: two of the four were issued above 97%. The right fix is recalibration on a full season at season end, not on 17 mornings and not a lower threshold to make today's number look better. For the record, the same features scored against a 1,500 m label give Brier 0.083 / AUC 0.935 on December 2025 and 0.125 / 0.970 on December 2026 — which is exactly why changing the label after seeing the season would be threshold shopping, so the product keeps the standard 1,000 m fog definition.
- **Published weakness in the feature set.** The previous morning's visibility adds nothing measurable (AUC 0.934 with or without it) and the repo says so.
- **Engineering.** 45 unit tests over the parser, the feature window (including a test that a 19:00 fog bank cannot leak into a 16:00 feature vector), the model, the decision logic and both Lambda handlers. Infrastructure as code. One command to train, one to serve, one to deploy.
- **Failure behaviour.** If the feed dies, the page says how old the last report is, dims the number and calls it the last issued forecast rather than a current one. It is built and tested, and it is not in the demo cut.

## 5. Demo video

2 minutes 34 seconds, shot in one pass, narrated, shot list in [`DEMO.md`](DEMO.md). It opens on the 6 AM versus 2 PM dilemma, with the replay disclosed on screen for the whole opening shot, and the answer is legible at twelve seconds (the voice lands it at eighteen). It then proves the AWS path on the deployed stack: the live API response, the CloudWatch issue and request lines, and the DynamoDB item, all carrying the same model fingerprint. Those sixteen seconds are captured AWS output rendered over the recording, verbatim from `video/aws-panel.json`, not a continuous screen capture; the shot list in `DEMO.md` documents the method. The video was recorded before the leakage fix, so its backtest panel shows the pre-fix held-out Brier of 0.112; the site and the repo now show 0.114. It closes on the deployed site and the repo. The stale-feed state exists in the product and is described above, but it is not in this cut. A second, shorter cut exists: 1 minute 42 seconds, unlisted, the deployed site only with the author's voiceover, recorded 20 December 2026 against the corrected build, so its backtest panel reads 0.114. It is a site walkthrough and not a substitute for the 2:34 cut above: it has no AWS panel and no replay disclosure. https://youtu.be/1pNjMtV5RFE

## AI coding tools used

The code, the tests and the demo were written with **Claude (Anthropic)** used as the coding agent, directed by the author. **ChatGPT (GPT-6.3 Astra)** was used for an independent review of this submission against the judging criteria. No other AI coding tools were used; every library and data source is open or public and credited in the README.

---

## What is genuinely new

Fog forecasting is not new; Delhi's fog has been modelled for decades. What is uncommon is the combination: a season-split held-out backtest with confidence intervals and published baselines, a decision rather than a dashboard, and a page that shows its own misses. The honest version is the part that survives a judge asking "how do you know".

## Limits

One airport, one season, 61 training mornings. The label is visibility below 1,000 m from any cause, which in a Delhi December is nearly always radiation fog; advection and aerosol effects are not modelled directly. It forecasts the airport, not an airline's operations: fog probability is not a delay guarantee. The seven-morning outlook was validated on archived forecast inputs and is a planning aid, not a booking signal. Not affiliated with DIAL, IGI or any airline. The generated `data/samples.json` in the repository predates the last change to the dataset builder; the raw METAR archive and the builder are both committed, so `make train` regenerates it.

MIT licensed. Data: Iowa Environmental Mesonet, Aviation Weather Center, Open-Meteo.

