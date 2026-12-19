"""Record the Fogline demo with Playwright: real page, real scrolling, captions.

Usage:
  python3 record.py --url http://127.0.0.1:8000 --out /downloads/fogline-demo.webm [--seconds N]

The captions carry the narration, so the file works muted; the narration script
is in DEMO.md for whoever records the voice.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

from playwright.sync_api import sync_playwright

CURSOR_JS = """
(() => {
  const c = document.createElement('div');
  c.id = 'fg-cursor';
  Object.assign(c.style, {
    position: 'fixed', left: '0', top: '0', width: '16px', height: '16px',
    border: '2px solid rgba(237,240,241,.9)', borderRadius: '50%',
    background: 'rgba(228,87,46,.55)', pointerEvents: 'none', zIndex: 99999,
    transform: 'translate(-50%,-50%)', transition: 'width .12s, height .12s',
    boxShadow: '0 0 0 6px rgba(228,87,46,.12)'
  });
  document.body.appendChild(c);
  window.__fgMove = (x, y) => { c.style.left = x + 'px'; c.style.top = y + 'px'; };
  const cap = document.createElement('div');
  cap.id = 'fg-caption';
  Object.assign(cap.style, {
    position: 'fixed', left: '0', right: '0', bottom: '0', padding: '22px 48px 26px',
    background: 'linear-gradient(to top, rgba(6,7,8,.96), rgba(6,7,8,.82) 60%, rgba(6,7,8,0))',
    color: '#EDF0F1', font: '400 21px/1.45 Inter, system-ui, sans-serif',
    letterSpacing: '.01em', zIndex: 99998, opacity: '0', transition: 'opacity .25s'
  });
  document.body.appendChild(cap);
  window.__fgCaption = (t) => {
    cap.textContent = t || '';
    cap.style.opacity = t ? '1' : '0';
  };
})();
"""


def smooth_scroll(page, target, ms=900):
    page.evaluate(
        """([target, ms]) => new Promise((res) => {
            const start = window.scrollY, delta = target - start, t0 = performance.now();
            const ease = (t) => t < .5 ? 2*t*t : -1 + (4 - 2*t)*t;
            function step(now) {
                const p = Math.min(1, (now - t0) / ms);
                window.scrollTo(0, start + delta * ease(p));
                if (p < 1) requestAnimationFrame(step); else res();
            }
            requestAnimationFrame(step);
        })""",
        [target, ms],
    )


def to(page, selector, offset=-120, ms=900):
    y = page.evaluate(
        "([sel, off]) => { const el = document.querySelector(sel);"
        " if (!el) return null; return Math.max(0, el.getBoundingClientRect().top + window.scrollY + off); }",
        [selector, offset],
    )
    if y is not None:
        smooth_scroll(page, y, ms)


def point(page, selector, dx=0, dy=0):
    box = page.evaluate(
        """([sel, dx, dy]) => {
            const el = document.querySelector(sel);
            if (!el) return null;
            const r = el.getBoundingClientRect();
            return [r.left + r.width/2 + dx, r.top + r.height/2 + dy];
        }""",
        [selector, dx, dy],
    )
    if box:
        page.mouse.move(box[0], box[1], steps=18)


def inject_panel(page, data):
    """A terminal panel with the real AWS output, in place of a raw JSON dump."""
    page.evaluate(
        """(data) => {
            const old = document.getElementById('fg-term');
            if (old) old.remove();
            const wrap = document.createElement('div');
            wrap.id = 'fg-term';
            Object.assign(wrap.style, {
                position: 'fixed', left: '0', right: '0', top: '0', bottom: '0', zIndex: 99990,
                background: '#0A0B0C', padding: '56px 76px 104px', display: 'flex',
                flexDirection: 'column', gap: '24px', overflow: 'hidden', boxSizing: 'border-box'
            });
            const head = document.createElement('div');
            head.textContent = data.head || '';
            Object.assign(head.style, { position: 'absolute', left: '76px', top: '44px',
                font: '400 11px/1 ui-monospace, monospace',
                letterSpacing: '.18em', textTransform: 'uppercase', color: '#6E7A80' });
            wrap.appendChild(head);
            const body = document.createElement('div');
            Object.assign(body.style, { display: 'flex', flexDirection: 'column',
                justifyContent: 'center', gap: '24px', flex: '1 1 auto', minHeight: '0' });
            wrap.appendChild(body);
            (data.blocks || []).forEach((b) => {
                const blk = document.createElement('div');
                Object.assign(blk.style, { borderLeft: '2px solid rgba(228,87,46,.55)', paddingLeft: '18px' });
                const lab = document.createElement('div');
                lab.textContent = b.label;
                Object.assign(lab.style, { font: '400 11px/1 ui-monospace, monospace',
                    letterSpacing: '.16em', textTransform: 'uppercase', color: '#E4572E', marginBottom: '9px' });
                const txt = document.createElement('div');
                // The tokens a judge should match by eye get the accent colour.
                // The tokens a judge should match by eye get the accent colour.
                const marks = (data.highlight || []).filter(Boolean);
                let pieces = [{ t: b.text, hit: false }];
                marks.forEach((m) => {
                    const next = [];
                    pieces.forEach((p) => {
                        if (p.hit) { next.push(p); return; }
                        p.t.split(m).forEach((seg, i) => {
                            if (i > 0) next.push({ t: m, hit: true });
                            if (seg) next.push({ t: seg, hit: false });
                        });
                    });
                    pieces = next;
                });
                pieces.forEach((p) => {
                    const span = document.createElement('span');
                    span.textContent = p.t;
                    if (p.hit) span.style.color = '#E4572E';
                    txt.appendChild(span);
                });
                Object.assign(txt.style, { color: '#D6DBDD', whiteSpace: 'pre-wrap', wordBreak: 'break-word', tabSize: '2' });
                blk.appendChild(lab); blk.appendChild(txt);
                body.appendChild(blk);
            });
            document.body.appendChild(wrap);
            const chip = document.createElement('div');
            chip.textContent = data.url || '';
            Object.assign(chip.style, { position: 'fixed', right: '28px', bottom: '112px', zIndex: 99991,
                font: '400 12px/1 ui-monospace, monospace', color: '#9AA5AA',
                background: 'rgba(255,255,255,.04)', border: '1px solid rgba(255,255,255,.09)',
                padding: '9px 12px', borderRadius: '3px' });
            document.body.appendChild(chip);
            // Readable first: shrink only until the three blocks fit the frame.
            let fs = 17;
            const fits = () => body.scrollHeight <= body.clientHeight + 4;
            wrap.style.font = '400 17px/1.55 ui-monospace, monospace';
            while (!fits() && fs > 11.5) {
                fs -= 0.5;
                wrap.style.font = '400 ' + fs + 'px/1.55 ui-monospace, monospace';
            }
        }""",
        data,
    )


CAPTIONS: list[dict] = []
T0 = [0.0]
TIMINGS: list[float] = []
_PAD = 0.35


def caption(page, text, hold=0.0):
    # When narration durations are supplied, the picture waits for the voice
    # instead of the voice being squeezed into the picture.
    if TIMINGS and len(CAPTIONS) < len(TIMINGS):
        hold = TIMINGS[len(CAPTIONS)] + _PAD
    # Wall clock, not performance.now(): that resets on every navigation and the
    # late captions would come out starting at zero.
    start = time.time() - T0[0]
    page.evaluate("(t) => window.__fgCaption(t)", text)
    if hold:
        page.wait_for_timeout(int(hold * 1000))
    end = time.time() - T0[0]
    if text:
        CAPTIONS.append({"start": round(start, 2), "end": round(end, 2), "text": text})


def build(page, url, api_url=None, live_url=None, limit=None, aws_panel=None):
    """The shot list from DEMO.md, in order, with the narration as captions."""
    t0 = time.time()

    def left():
        return None if limit is None else max(0.0, limit - (time.time() - t0))

    def wait(sec):
        if limit is not None:
            sec = min(sec, left() or 0)
        page.wait_for_timeout(int(sec * 1000))

    T0[0] = time.time()
    page.goto(url, wait_until="domcontentloaded")
    page.wait_for_selector("#prob-num", timeout=30000)
    page.evaluate(CURSOR_JS)
    wait(2.5)

    # 0:00 the dilemma, with the replay disclosed for the whole shot
    caption(page, "Replay: the issue of 14 December 2025, for the morning of 15 December 2025.", 3.2)
    to(page, "#decision", -140, 1100)
    wait(0.5)
    point(page, "#compare .compare__row:nth-child(2)")
    caption(page, "Same route. Same price. One of these mornings gets eaten by fog.", 3.5)

    # 0:15 the recommendation
    point(page, "#compare-call")
    caption(page, "06:00 or 14:00? Fogline says the afternoon — twelve hours before the airport knows.", 4.0)

    # 0:25 the decision card
    to(page, "#decision", -60, 900)
    point(page, "#prob-num", 40, 0)
    caption(page, "One probability, for the 04:00–10:00 departure window at IGI.", 4.0)
    point(page, "#fact-issue")
    caption(page, "Issued at 16:00 the day before, stamped with its lead time.", 4.0)
    point(page, "#fact-now")
    caption(page, "And what the airport is reporting right now.", 3.5)

    # 0:45 the curve
    to(page, "#curve-panel", -80, 1200)
    point(page, ".chart svg")
    caption(page, "Hour by hour, so you can see when it closes in and when it lifts.", 5.0)
    point(page, ".chart .obs")
    caption(page, "The grey numbers are what VIDP actually reported at those hours.", 5.0)
    point(page, ".chart .axis")
    caption(page, "The dotted line is the window number: fog at any point, not at one hour.", 5.0)

    # 1:05 departures
    to(page, ".panel:nth-of-type(3)", -80, 1000)
    point(page, "#departures .row:nth-child(2)")
    caption(page, "Where the model reaches, it answers. Where it doesn't, three Decembers of archive do.", 5.0)
    point(page, "#departures .row:nth-child(4)")
    caption(page, "14:00 sits outside the fog window entirely: six percent, from the archive.", 4.0)

    # 1:25 the backtest, both seasons
    to(page, "#seasons", -100, 1200)
    point(page, "#seasons .season:nth-child(1) .season__num")
    caption(page, "Held out: December 2025, a season the model never saw. Brier 0.112.", 5.0)
    point(page, "#seasons .season:nth-child(2) .season__num")
    caption(page, "And this season, misses included: 0.242. It caught all seven fogged mornings.", 5.5)
    to(page, "#severity", -160, 1000)
    point(page, "#severity .sev:nth-child(1)")
    caption(page, "Every morning below 200 metres was flagged. The false alarms are printed too.", 5.0)
    point(page, "#reliability")
    caption(page, "Predicted against observed, bin by bin. The middle bins over-forecast, and it says so.", 5.0)

    # 2:05 why
    to(page, ".panel:nth-of-type(6)", -80, 1000)
    point(page, "#why li:nth-child(1)")
    caption(page, "It is a calibrated logistic regression, so every probability decomposes.", 4.5)
    point(page, "#why li:nth-child(2)")
    caption(page, "Moistening rate, night length, wind, dewpoint — no black box, no invented confidence.", 4.5)

    # 2:20 AWS, live
    if api_url:
        page.goto(api_url, wait_until="domcontentloaded")
        page.evaluate(CURSOR_JS)
        if aws_panel:
            inject_panel(page, aws_panel)
        else:
            page.evaluate("window.scrollBy(0, 260)")
        caption(page, "The deployed API: API Gateway, the predict Lambda, reading what the hourly ingest wrote to DynamoDB.", 6.0)
        caption(page, "Same code, same model artifact, running in ap-south-1.", 4.0)

    # 2:35 the deployed site, tonight's issue
    if live_url:
        page.goto(live_url, wait_until="domcontentloaded")
        page.wait_for_selector("#prob-num", timeout=30000)
        # The page fetches its forecast; do not narrate over a loading state.
        page.wait_for_function(
            "() => { const n = document.querySelector('#prob-num');"
            " const d = document.querySelector('#departures');"
            " return n && n.textContent.trim() !== '—' && n.textContent.trim() !== ''"
            " && d && d.children.length > 1; }", timeout=30000)
        page.evaluate(CURSOR_JS)
        page.evaluate("window.scrollTo(0, 0)")
        caption(page, "The same page, deployed, on tonight's issue: risk is low, and the two departures are a wash.", 6.0)

    # close
    caption(page, "Fogline doesn't change the weather. It changes which flight you book.", 5.0)
    caption(page, "github.com/UserAkku/fogline — the backtest, the model and every number on this page are public.", 5.0)
    caption(page, "")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--out", default="/downloads/fogline-demo.webm")
    ap.add_argument("--api-url", default=None, help="deployed API URL for the AWS beat")
    ap.add_argument("--live-url", default=None, help="deployed site URL for the closing beat")
    ap.add_argument("--aws-panel", default=None, help="JSON with the real AWS outputs for the deployed-API beat")
    ap.add_argument("--timings", default=None, help="JSON list of narration durations, one per caption")
    ap.add_argument("--seconds", type=float, default=None, help="stop after N seconds (dry runs)")
    args = ap.parse_args()

    if args.timings:
        import json as _json

        TIMINGS.extend(float(x) for x in _json.load(open(args.timings, encoding="utf-8")))
        print(f"narration durations loaded: {len(TIMINGS)} clips, {sum(TIMINGS):.1f} s")

    aws_panel = json.load(open(args.aws_panel, encoding="utf-8")) if args.aws_panel else None

    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)
    tmp_dir = "/tmp/fogline-video"
    os.makedirs(tmp_dir, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--force-color-profile=srgb"])
        ctx = browser.new_context(viewport={"width": 1600, "height": 900},
                                  record_video_dir=tmp_dir,
                                  record_video_size={"width": 1600, "height": 900})
        page = ctx.new_page()
        page.on("console", lambda m: None)
        build(page, args.url, args.api_url, args.live_url, args.seconds, aws_panel)
        page.evaluate("window.__fgCaption('')")
        page.wait_for_timeout(600)
        video = page.video
        ctx.close()
        path = video.path()
        browser.close()

    os.replace(path, args.out)
    timeline_path = os.path.splitext(args.out)[0] + "-captions.json"
    with open(timeline_path, "w", encoding="utf-8") as fh:
        json.dump(CAPTIONS, fh, indent=1)
    for c in CAPTIONS:
        print(f"{c['start']:6.2f} - {c['end']:6.2f}  {c['text']}")
    print(json.dumps({"video": args.out, "bytes": os.path.getsize(args.out)}))


if __name__ == "__main__":
    main()
