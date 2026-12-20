/* Fogline front end: no framework, no build step. It renders exactly what the
   API returns and refuses to invent a number that is not in the payload. */
const $ = (sel) => document.querySelector(sel);
const pct = (p) => (p == null ? "—" : Math.round(p * 100));
const fmt = (p) => (p == null ? "—" : (p * 100).toFixed(1) + "%");

function band(p) {
  if (p == null) return "clear";
  if (p >= 0.7) return "hot";
  if (p >= 0.45) return "warm";
  return "clear";
}

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

const API_BASE = (window.FOGLINE_CONFIG && window.FOGLINE_CONFIG.apiBase) || "";

async function load() {
  const res = await fetch(API_BASE + "/api/forecast", { cache: "no-store" });
  if (!res.ok) throw new Error("forecast unavailable: " + res.status);
  return res.json();
}

function renderDecision(data) {
  const f = data.forecast;
  const p = f.morning.prob_fog;
  const station = f.station || {};
  $("#target-label").textContent =
    `${f.target.label} · ${station.city || "Delhi"} IGI (${station.icao || "VIDP"}) · ${f.target.window}`;
  $("#prob-num").textContent = pct(p);
  $("#prob-num").style.color = p >= 0.7 ? "var(--signal)" : "var(--fog)";
  $("#verdict").textContent = (f.health && f.health.state !== "fresh")
    ? "On the last issued forecast: " + f.morning.verdict.charAt(0).toLowerCase() + f.morning.verdict.slice(1)
    : f.morning.verdict;

  // A live recompute is not an issue. Saying "Issued 16:00" over a number the
  // API just recomputed would claim a stored forecast that does not exist.
  const recomputed = !f.published;
  $("#fact-issue").textContent = recomputed
    ? `observations through ${f.issue.label}`
    : f.issue.label;
  const issueKey = $("#fact-issue-k");
  if (issueKey) issueKey.textContent = recomputed ? "Recomputed from" : "Forecast made";
  $("#fact-lead").textContent = `${f.issue.lead_hours_to_window} h before the window` +
    (f.issue.outside_envelope ? " (outside the validated range)" : "");
  $("#fact-lvp").textContent = f.morning.prob_lvp == null ? "—" :
    `${pct(f.morning.prob_lvp)}%`;
  const health = f.health || { state: "fresh", note: "" };
  const banner = $("#state-banner");
  const stamp = $("#prob-stamp");
  banner.hidden = health.state === "fresh";
  if (health.state !== "fresh") {
    banner.textContent = (health.state === "stale" ? "STALE FEED · " : "NO CURRENT FORECAST · ") + (health.note || "");
    banner.classList.toggle("state--dead", health.state === "unavailable");
    $("#prob-num").classList.add("is-old");
    stamp.hidden = false;
    stamp.textContent = `last issued ${f.issue.label}`;
  } else {
    $("#prob-num").classList.remove("is-old");
    stamp.hidden = !recomputed;
    if (recomputed) {
      // The daily issue lands at 16:00 IST; before that the page recomputes.
      stamp.textContent = "recomputed now · not an issued forecast";
    }
  }

  const c = f.current;
  $("#fact-now").textContent = c.vis_km == null ? "no recent report" :
    `${c.vis_km} km · ${c.temp_c}°C / ${c.dew_c}°C · ${c.wind_kt} kt`;
  $("#live-line").textContent = c.age_minutes == null ? "live METAR" :
    `METAR ${c.label}`;

  // The headline is fog at any point in the window; these are per departure.
  const dep = Object.fromEntries(f.departures.map((d) => [d.time, d]));
  const m = dep["06:00"]?.prob;
  const a = dep["14:00"]?.prob;
  const plain = $("#answer-plain");
  if (m != null && a != null) {
    plain.textContent =
      `Per departure on the same morning: 06:00 is at ${pct(m)}%, 14:00 at ${pct(a)}%. ` +
      `The fog that grounds the morning is usually gone by early afternoon.`;
  } else {
    plain.textContent = "";
  }
}

function renderChart(data) {
  const f = data.forecast;
  const curve = f.curve || [];
  const host = $("#chart");
  host.innerHTML = "";
  if (!curve.length) {
    host.appendChild(el("p", "fine", "No curve available for this issue."));
    return;
  }
  // The SVG scales to its container, so a 1000-wide viewBox on a 390 phone
  // renders 9px labels at 3.5px. Draw at the width we actually have.
  const hostW = host.clientWidth || 1000;
  const narrow = hostW < 640;
  const W = narrow ? 430 : 1000, H = narrow ? 300 : 320;
  const L = narrow ? 30 : 46, R = 10, T = 18, B = narrow ? 74 : 62;
  const iw = W - L - R, ih = H - T - B;
  const x = (i) => L + (curve.length === 1 ? 0 : (i / (curve.length - 1)) * iw);
  const y = (p) => T + ih - p * ih;
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Hourly fog probability");

  // departure window band
  const winStart = curve.findIndex((c) => c.ts.slice(0, 10) === f.target.date && c.ts.slice(11, 13) === "04");
  const winEnd = curve.findIndex((c) => c.ts.slice(0, 10) === f.target.date && c.ts.slice(11, 13) === "10");
  if (winStart >= 0 && winEnd >= 0) {
    const rect = document.createElementNS(ns, "rect");
    rect.setAttribute("x", x(winStart));
    rect.setAttribute("y", T);
    rect.setAttribute("width", Math.max(4, x(winEnd) - x(winStart)));
    rect.setAttribute("height", ih);
    rect.setAttribute("class", "winband");
    svg.appendChild(rect);
    const t = document.createElementNS(ns, "text");
    t.setAttribute("x", x(winStart) + 6);
    t.setAttribute("y", T + ih - 10);
    t.setAttribute("class", "axis");
    t.textContent = narrow ? "04:00–10:00" : "YOUR DEPARTURE WINDOW · 04:00–10:00";
    svg.appendChild(t);
  }

  [0.25, 0.5, 0.75, 1].forEach((g) => {
    const line = document.createElementNS(ns, "line");
    line.setAttribute("x1", L); line.setAttribute("x2", W - R);
    line.setAttribute("y1", y(g)); line.setAttribute("y2", y(g));
    line.setAttribute("class", "grid");
    svg.appendChild(line);
    const lab = document.createElementNS(ns, "text");
    lab.setAttribute("x", L - 8); lab.setAttribute("y", y(g) - 6);
    lab.setAttribute("text-anchor", "end");
    lab.setAttribute("class", "axis");
    lab.textContent = `${g * 100}%`;
    svg.appendChild(lab);
  });

  const line = curve.map((c, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(c.prob).toFixed(1)}`).join(" ");
  const area = `${line} L${x(curve.length - 1).toFixed(1)},${T + ih} L${x(0).toFixed(1)},${T + ih} Z`;
  const grad = document.createElementNS(ns, "linearGradient");
  grad.setAttribute("id", "fade");
  grad.setAttribute("x1", "0"); grad.setAttribute("y1", "0");
  grad.setAttribute("x2", "0"); grad.setAttribute("y2", "1");
  [["0%", "rgba(237,240,241,.28)"], ["100%", "rgba(237,240,241,0)"]].forEach(([o, c]) => {
    const s = document.createElementNS(ns, "stop");
    s.setAttribute("offset", o); s.setAttribute("stop-color", c);
    grad.appendChild(s);
  });
  const defs = document.createElementNS(ns, "defs");
  defs.appendChild(grad);
  svg.appendChild(defs);

  const ap = document.createElementNS(ns, "path");
  ap.setAttribute("d", area); ap.setAttribute("fill", "url(#fade)");
  svg.appendChild(ap);
  const lp = document.createElementNS(ns, "path");
  lp.setAttribute("d", line); lp.setAttribute("fill", "none");
  lp.setAttribute("stroke", "#EDF0F1"); lp.setAttribute("stroke-width", "1.6");
  svg.appendChild(lp);

  curve.forEach((c, i) => {
    if (c.prob >= 0.62) {
      const dot = document.createElementNS(ns, "circle");
      dot.setAttribute("cx", x(i)); dot.setAttribute("cy", y(c.prob));
      dot.setAttribute("r", 2.4); dot.setAttribute("fill", "#E4572E");
      svg.appendChild(dot);
    }
  });

  // the headline number, drawn where it belongs
  if (f.morning.prob_fog != null) {
    const yp = y(f.morning.prob_fog);
    const ref = document.createElementNS(ns, "line");
    ref.setAttribute("x1", L); ref.setAttribute("x2", W - R);
    ref.setAttribute("y1", yp); ref.setAttribute("y2", yp);
    ref.setAttribute("stroke", "#E4572E");
    ref.setAttribute("stroke-width", "1");
    ref.setAttribute("stroke-dasharray", "2 5");
    ref.setAttribute("opacity", ".75");
    svg.appendChild(ref);
    const rl = document.createElementNS(ns, "text");
    rl.setAttribute("x", W - R); rl.setAttribute("y", narrow ? yp + 16 : yp - 8);
    rl.setAttribute("text-anchor", "end");
    rl.setAttribute("class", "axis");
    rl.setAttribute("fill", "#E4572E");
    rl.textContent = `${Math.round(f.morning.prob_fog * 100)}% — fog at any point in the window`;
    svg.appendChild(rl);
  }

  // the worst single hour, so the headline and the curve cannot read as a contradiction
  const inWindow = curve.filter((c) => c.ts.slice(0, 10) === f.target.date
    && Number(c.ts.slice(11, 13)) >= 4 && Number(c.ts.slice(11, 13)) < 10);
  if (inWindow.length) {
    const peak = inWindow.reduce((a, b) => (b.prob > a.prob ? b : a));
    const px = x(curve.indexOf(peak));
    const py = y(peak.prob);
    const dot = document.createElementNS(ns, "circle");
    dot.setAttribute("cx", px); dot.setAttribute("cy", py);
    dot.setAttribute("r", 3.4); dot.setAttribute("fill", "#EDF0F1");
    svg.appendChild(dot);
    const tag = document.createElementNS(ns, "text");
    tag.setAttribute("x", px); tag.setAttribute("y", narrow ? py - 12 : py + 20);
    tag.setAttribute("text-anchor", "middle");
    tag.setAttribute("class", "obs");
    tag.textContent = `worst hour ${peak.hour} · ${Math.round(peak.prob * 100)}%`;
    svg.appendChild(tag);
  }

  // x labels every third hour, plus what the airport actually reported
  curve.forEach((c, i) => {
    if (i % 3 !== 0 && i !== curve.length - 1) return;
    const lab = document.createElementNS(ns, "text");
    lab.setAttribute("x", x(i)); lab.setAttribute("y", T + ih + 20);
    lab.setAttribute("text-anchor", i === 0 ? "start" : i === curve.length - 1 ? "end" : "middle");
    lab.setAttribute("class", "axis");
    lab.textContent = c.hour;
    svg.appendChild(lab);
    if (c.observed_vis_km != null) {
      const o = document.createElementNS(ns, "text");
      o.setAttribute("x", x(i)); o.setAttribute("y", T + ih + 36);
      o.setAttribute("text-anchor", i === 0 ? "start" : i === curve.length - 1 ? "end" : "middle");
      o.setAttribute("class", "obs");
      o.textContent = `${c.observed_vis_km} km`;
      svg.appendChild(o);
    }
  });
  const obsLabel = document.createElementNS(ns, "text");
  obsLabel.setAttribute("x", L); obsLabel.setAttribute("y", T + ih + 52);
  obsLabel.setAttribute("class", "obs");
  obsLabel.textContent = "GREY NUMBERS: WHAT VIDP ACTUALLY REPORTED AT THAT HOUR";
  svg.appendChild(obsLabel);

  host.appendChild(svg);
  chartData = data;

  // One sentence that says what the shape means, computed from the curve.
  const lede = $("#curve-lede");
  if (lede && inWindow.length) {
    const peak = inWindow.reduce((a, b) => (b.prob > a.prob ? b : a));
    const after = curve.filter((c) => c.ts.slice(0, 10) === f.target.date
      && Number(c.ts.slice(11, 13)) >= Number(peak.hour.slice(0, 2)));
    const calm = after.find((c) => c.prob < 0.2);
    lede.textContent =
      `The chance the visibility sits below 1,000 m at each hour. It peaks at ${peak.hour} (${Math.round(peak.prob * 100)}%)` +
      (calm ? ` and is back under 20% by ${calm.hour}. ` : ". ") +
      `The shaded band is the 04:00–10:00 window the number at the top of the page refers to.`;
  }

  const threshold = f.morning.threshold;
  $("#curve-note").textContent =
    `Dots mark hours at or above the flag threshold (${Math.round(threshold * 100)}%, chosen on training data). ` +
    `Forecast issued ${f.issue.label}.`;
}

function renderDepartures(data) {
  const host = $("#departures");
  host.innerHTML = "";
  const head = el("div", "row row--head");
  ["Departure", "Fog chance", "", "How this was made"].forEach((t) => head.appendChild(el("span", null, t)));
  host.appendChild(head);
  data.forecast.departures.forEach((d) => {
    const row = el("div", "row");
    row.appendChild(el("span", "row__k", d.time + " IST"));
    row.appendChild(el("span", "row__v", pct(d.prob) + "%"));
    const meter = el("span", "meter is-" + (d.prob >= 0.6 ? "hot" : d.prob >= 0.3 ? "warm" : "clear"));
    const i = el("i");
    i.style.width = `${Math.max(2, pct(d.prob))}%`;
    meter.appendChild(i);
    row.appendChild(meter);
    row.appendChild(el("span", "tag tag--model",
      d.source === "model" ? "model" : "December history"));
    host.appendChild(row);
  });
  const note = $("#departures-note");
  if (note) {
    note.textContent =
      "Model rows are this morning's forecast for that hour. December-history rows are the share of hours " +
      "with fog at that time across the three Decembers in the archive (2023–25); the hourly model stops at the " +
      "end of the departure window, so it has nothing to say about the afternoon.";
  }
}

function renderOutlook(data) {
  const host = $("#outlook");
  host.innerHTML = "";
  if (!data.outlook || !data.outlook.length) {
    host.appendChild(el("p", "fine", "Outlook unavailable: the forecast feed did not answer."));
    $("#outlook-note").textContent = "";
    return;
  }
  (data.outlook || []).forEach((d) => {
    const cell = el("div", "day is-" + band(d.prob_fog));
    const parts = d.label.split(" ");
    cell.appendChild(el("span", "day__name", parts[0]));
    cell.appendChild(el("span", "day__date", parts[1] + " " + parts[2]));
    const word = d.prob_fog >= 0.7 ? "high" : d.prob_fog >= 0.45 ? "elevated" : d.prob_fog >= 0.2 ? "low" : "minimal";
    cell.appendChild(el("span", "day__word", word));
    host.appendChild(cell);
  });
  const o = data.outlook_backtest;
  const m = o && (o.model || o);
  if (!m || !m.at_threshold) {
    $("#outlook-note").textContent = "Outlook bands are not shown without a validation behind them.";
    return;
  }
  const at = m.at_threshold;
  $("#outlook-note").textContent =
    `Bands, not percentages: on December 2025 archived forecasts the high band was right on ${at.tp} of ${at.tp + at.fn} fogged mornings, ` +
    `with ${at.fp} false alarms (AUC ${m.auc}, Brier ${m.brier}; the season's base rate was ${o.base_rate}). ` +
    `Delhi fogs in on most December mornings, so a week of high is a real reading, not a stuck gauge.`;
}

function renderSeasons(data) {
  const host = $("#seasons");
  host.innerHTML = "";
  const b = data.backtest && data.backtest.heads && data.backtest.heads.fog_1000m;
  if (!b) return;
  const d = b.derived || null;
  const heldSrc = d ? d.test_2025 : null;
  const held = {
    title: "December 2025 · held out",
    note: "the season the model never saw",
    brier: heldSrc ? heldSrc.brier : b.model.brier,
    auc: heldSrc ? heldSrc.auc : b.model.auc,
    n: heldSrc ? heldSrc.n : b.n,
    fog: heldSrc ? heldSrc.fog_mornings : b.fog_mornings,
    pr: heldSrc ? heldSrc.at_threshold : b.model.at_threshold,
    false_alarms: heldSrc ? heldSrc.false_alarms : null,
  };
  const live = (d && d.holdout_2026) || b.holdout_2026;
  const cards = [held];
  if (live) {
    cards.push({
      title: "December 2026 · this season",
      note: "every morning so far, misses included",
      brier: live.brier, auc: live.auc,
      n: live.n, fog: live.fog_mornings, pr: live.at_threshold, live: true,
      false_alarms: live.false_alarms || null,
    });
  }
  // Lead the section with the plain claim, taken from the same numbers.
  const claim = $("#works-claim");
  if (claim && held.pr) {
    const fa = held.false_alarms ? held.false_alarms.length : null;
    claim.textContent =
      `Last December, the season the model never saw, it caught ${held.pr.tp} of ${held.pr.tp + held.pr.fn} foggy mornings` +
      (fa != null ? ` and raised ${fa} false alarms` : "") +
      `. Both seasons are below, misses included.`;
  }
  cards.forEach((c) => {
    const card = el("div", "season" + (c.live ? " is-live" : ""));
    card.appendChild(el("p", "season__title", c.title));
    card.appendChild(el("p", "season__note", c.note));
    const row = el("div", "season__brier");
    row.appendChild(el("span", "season__num", String(c.brier)));
    row.appendChild(el("span", "season__cap", "Brier"));
    card.appendChild(row);
    const facts = [
      ["Mornings", `${c.n}, ${c.fog} fogged`],
      ["AUC", String(c.auc)],
      ["Flagged right", `${Math.round(c.pr.precision * 100)}% of flags were fog`],
      ["Caught", `${c.pr.tp} of ${c.pr.tp + c.pr.fn}`],
    ];
    facts.forEach(([k, v]) => {
      const line = el("div", "season__fact");
      line.appendChild(el("span", "season__k", k));
      line.appendChild(el("span", "season__v", v));
      card.appendChild(line);
    });
    if (c.live && live.high_band && live.high_band.n) {
      card.appendChild(el("p", "season__extra",
        `When it said 70%+, fog arrived on ${live.high_band.fogged} of ${live.high_band.n} mornings (it meant ${Math.round(live.high_band.mean_predicted * 100)}%).`));
    }
    if (c.false_alarms && c.false_alarms.length) {
      const near = c.false_alarms.filter((f) => f.observed_min_km <= 1.1).length;
      card.appendChild(el("p", "season__extra",
        `${near} of the ${c.false_alarms.length} false alarms stopped at 1.0-1.1 km, right at the line.`));
      const day = (iso) => {
        const [, m, d] = iso.split("-");
        return `${Number(d)} ${["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][Number(m) - 1]}`;
      };
      const list = c.false_alarms
        .map((f) => `${day(f.date)} ${f.observed_min_km} km (said ${Math.round(f.prob * 100)}%)`)
        .join(" · ");
      card.appendChild(el("p", "season__extra", `Flagged, stayed clear: ${list}.`));
    }
    host.appendChild(card);
  });
}

function renderBacktest(data) {
  const b = data.backtest && data.backtest.heads && data.backtest.heads.fog_1000m;
  if (!b) {
    $("#backtest-table").appendChild(el("p", "fine", "Backtest file missing from the API payload."));
    return;
  }
  const host = $("#backtest-table");
  host.innerHTML = "";
  const head = el("div", "row row--head row--backtest");
  ["Model", "Brier", "AUC", "Precision / recall"].forEach((t) => head.appendChild(el("span", null, t)));
  host.appendChild(head);
  const rows = [
    ["Fogline", b.model],
    ["Climatology (train base rate)", b.baselines.climatology],
    ["Persistence (yesterday's morning)", b.baselines.persistence],
    ["Hand-set dewpoint rule", b.baselines.physics_rule],
  ];
  rows.forEach(([name, m], i) => {
    const row = el("div", "row row--backtest" + (i === 0 ? " is-model" : ""));
    row.appendChild(el("span", "row__k", name));
    row.appendChild(el("span", "row__v", String(m.brier)));
    row.appendChild(el("span", "row__v", String(m.auc)));
    const pr = m.at_threshold;
    row.appendChild(el("span", "row__v", `${Math.round(pr.precision * 100)}% / ${Math.round(pr.recall * 100)}%`));
    host.appendChild(row);
  });

  const sev = $("#severity");
  sev.innerHTML = "";
  b.severity_detection.forEach((s) => {
    const row = el("div", "sev");
    row.appendChild(el("span", null, s.band));
    const bar = el("span", "sev__bar");
    const i = el("i");
    i.style.width = `${Math.round(s.detection_rate * 100)}%`;
    bar.appendChild(i);
    row.appendChild(bar);
    row.appendChild(el("span", null, `${s.flagged}/${s.mornings}`));
    sev.appendChild(row);
  });

  const rel = $("#reliability");
  rel.innerHTML = "";
  b.reliability.forEach((r) => {
    const row = el("div", "rel2");
    row.appendChild(el("span", "rel2__bin", `${r.bin} (${r.n})`));
    const track = el("span", "rel2__track");
    const pred = el("i", "rel2__tick");
    pred.style.left = `${r.mean_predicted * 100}%`;
    const obs = el("i", "rel2__dot");
    obs.style.left = `${r.observed_rate * 100}%`;
    track.appendChild(pred);
    track.appendChild(obs);
    row.appendChild(track);
    row.appendChild(el("span", "rel2__nums",
      `${Math.round(r.mean_predicted * 100)}% → ${Math.round(r.observed_rate * 100)}%`));
    rel.appendChild(row);
  });

  const ci = b.model.auc_95ci || [];
  $("#backtest-note").textContent =
    `December 2025: ${b.n} mornings, ${b.fog_mornings} with fog (${Math.round(b.base_rate * 100)}%). ` +
    `Brier ${b.model.brier}, skill ${b.model.brier_skill_vs_climatology >= 0 ? "+" : ""}${b.model.brier_skill_vs_climatology} over climatology, ` +
    `AUC ${b.model.auc} (95% CI ${ci[0]}–${ci[1]}). ` +
    `Calibration dots: hollow = predicted, filled = observed, per probability bin. ` +
    `This table scores the hourly model head, which is what the baselines are compared against; ` +
    `the number at the top of the page is the window probability derived from the hourly curve, ` +
    `scored on the season cards above.`;
}

function renderWhy(data) {
  const host = $("#why");
  host.innerHTML = "";
  const rows = (data.forecast && data.forecast.why) || [];
  if (!rows.length) {
    host.appendChild(el("li", null, "No factor breakdown for this issue."));
    return;
  }
  rows.forEach((w) => {
    const li = el("li");
    li.appendChild(el("span", "w-label", w.label));
    li.appendChild(el("span", "w-value", w.value));
    const dir = el("span", "w-dir" + (w.direction === "raises" ? " up" : ""),
      `${w.direction} the risk · weight ${w.weight}`);
    li.appendChild(dir);
    host.appendChild(li);
  });
}

function guard(name, fn) {
  try {
    fn();
  } catch (err) {
    // A broken panel must not take the page down with it, and an exception
    // string is never something a traveller should read.
    console.error("fogline: " + name + " failed", err);
  }
}

let chartData = null;
let resizeTimer = null;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    if (chartData) guard("chart", () => renderChart(chartData));
  }, 200);
});

(async function init() {
  let data;
  try {
    data = await load();
  } catch (err) {
    console.error("fogline: forecast request failed", err);
    $("#prob-num").textContent = "—";
    $("#verdict").textContent = "No forecast available right now: the forecast API did not answer. Reload the page to try again; the model, the backtest and the numbers are in the repository.";
    $("#target-label").textContent = "forecast unavailable";
    return;
  }
  guard("decision", () => renderDecision(data));
  guard("chart", () => renderChart(data));
  guard("departures", () => renderDepartures(data));
  guard("outlook", () => renderOutlook(data));
  guard("seasons", () => renderSeasons(data));
  guard("backtest", () => renderBacktest(data));
  guard("why", () => renderWhy(data));
  guard("footer", () => {
    const f = data.forecast;
    $("#foot-src").textContent = f.published
      ? `issued ${f.issue.label} · source ${f.source}`
      : `recomputed from observations through ${f.issue.label} · no stored issue`;
  });
})();
