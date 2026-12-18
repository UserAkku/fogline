# Fogline — three-minute demo, shot list

Recorded in one pass. Two screens: the site in a browser, and a terminal for the AWS beats. Target 2:50.

**Hard rules from the event:** the video has to show someone *using* the product and has to show AWS doing the work. So the AWS beats are on screen with real output, not a slide naming services.

---

## Before you hit record

- Deployed stack is live (`./infra/deploy.sh` prints the site and API URLs). Tab 1: the site. Tab 2: a terminal with `AWS_REGION` set and the stack name in a variable.
- Browser zoom 110%, one window, no other tabs, notifications off.
- Have the failing-ingest switch ready: `FOGLINE_FEED_DOWN=1` is the local demo switch; against the deployed stack, disable the EventBridge rule (`aws events disable-rule --name <ingest rule>`) or point the function at a bad station id. Whichever you use, say what you are doing.
- A real boarding pass or departure board on screen at 0:00 if you have one; otherwise the compare panel alone carries it.

---

## 0:00 – 0:08 · The dilemma

**On screen:** the top of the page, then a cut to the compare panel: `06:00 — 44%`, `14:00 — 6%`.

**Say:** "Same route. Same price. One of these mornings gets eaten by fog. Which one do you book?"

Do not explain the product yet. The viewer should feel the decision before they know what it is.

## 0:08 – 0:15 · The recommendation

**On screen:** the compare panel and the line **"Book the afternoon."** Hold it.

**Say:** "Fogline says the afternoon, and it says it twelve to eighteen hours before the airport knows."

The recommendation must land inside fifteen seconds. Everything after this is proof.

## 0:15 – 0:38 · What it actually is

**On screen:** scroll to the decision card. Point at the label: `FRIDAY 18 DECEMBER · 04:00–10:00 IST`, then the number, then `ISSUED 17 DEC, 16:00 IST · 12 h before the window`.

**Say:** "One probability, for the morning departure window at IGI, issued at four in the afternoon the day before. Not a weather app — a booking decision with a timestamp on it."

## 0:38 – 1:05 · The curve, and what the airport really did

**On screen:** the hourly chart. Point at the dotted line (`83% — fog at any point in the window`), then the grey numbers under the axis (`2.7 km`, `1.8 km`) — what VIDP actually reported at those hours.

**Say:** "Hour by hour, so you can see when it closes in and when it lifts. The grey numbers underneath are the real METAR reports — that is the model being checked on screen, every hour."

## 1:05 – 1:25 · Why this number

**On screen:** the four factor cards. Read two of them out.

**Say:** "It is a calibrated logistic regression, so every probability decomposes. Tonight the moistening rate after noon and the length of the night push the risk up; the calm evening hours and the low dewpoint pull it back. No black box, no invented confidence."

## 1:25 – 1:50 · Does it work

**On screen:** the backtest panel. Point at `7/7` under 0–200 m, `12 of 13` below 550 m, and the three false alarms in the 1000 m row. Then the baselines row.

**Say:** "Trained on December twenty-three and twenty-four, tested on December twenty-five, a season it never saw. Every morning below three hundred metres was flagged; twelve of the thirteen below five-fifty; three clear mornings were falsely flagged and they are printed right here. It beats climatology and persistence on Brier score, and the confidence intervals are on the page."

## 1:50 – 2:15 · AWS, doing the work

**On screen (terminal):** the live request, then the log, then the item.

```
curl -s "$API/api/forecast" | jq '{target: .forecast.target.label, p: .forecast.morning.prob_fog, health: .forecast.health.state}'
aws logs tail "/aws/lambda/fogline-predict-prod" --since 10m --format short
aws dynamodb get-item --table-name fogline-predictions-prod \
  --key '{"station":{"S":"VIDP"},"target_date":{"S":"2026-12-19"}}'
```

**Say:** "That request hit API Gateway, ran the predict Lambda, and read the observations the hourly EventBridge ingest wrote to DynamoDB. The forecast itself is stored, so the number you see at eight in the evening is the same number that was issued at four."

Show the EventBridge rule (`aws events list-rules`) for two seconds: "hourly ingest, and the sixteen-hundred issue."

## 2:15 – 2:40 · The failure beat

**On screen:** trigger the failure (disable the ingest rule, or start the local server with `FOGLINE_FEED_DOWN=1 FOGLINE_DEMO_SHIFT_MINUTES=200`). Reload the page.

Point at the banner: **"Live feed is late: the last report is 03:40 IST, 3 h 35 m ago. This is the last issued forecast, not a current one."** and the dimmed number with `LAST ISSUED 17 DEC, 15:40 IST`.

**Say:** "Any weather product can print a number. This one knows when it has stopped being true. The feed is dead, so the page says how dead, dims the number, and refuses to call it current."

Then restore (enable the rule / restart without the switch), reload, and show the banner gone and a fresh published prediction.

**Say:** "Feed back, forecast republished, same page."

## 2:40 – 2:50 · Close

**On screen:** the hero. Repo URL in the corner.

**Say:** "Fogline doesn't change the weather. It changes which flight you book. The repo, the backtest and every number on this page are public."

---

## What must be visible to satisfy the rules

- [ ] Someone using the product (the click-through and the scroll are the use)
- [ ] AWS named *and* shown working: API request → Lambda log → DynamoDB item
- [ ] The site is the deployed one, not a local file (`https://` in the address bar)
- [ ] Under three minutes total

## If the deployment is not live by Sunday

Record the same script against the local server, and say it in the first thirty seconds: "this is running locally, the stack deploys with one command, here is SAM building it" — then show `./infra/deploy.sh` running. Do not let the viewer discover it themselves.
