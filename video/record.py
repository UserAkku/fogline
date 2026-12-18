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


def caption(page, text, hold=0.0):
    page.evaluate("(t) => window.__fgCaption(t)", text)
    if hold:
        page.wait_for_timeout(int(hold * 1000))


def build(page, url, limit=None):
    """The shot list from DEMO.md, in order."""
    t0 = time.time()

    def left():
        return None if limit is None else max(0.0, limit - (time.time() - t0))

    def wait(sec):
        if limit is not None:
            sec = min(sec, left() or 0)
        page.wait_for_timeout(int(sec * 1000))

    page.goto(url, wait_until="domcontentloaded")
    page.wait_for_selector("#prob-num", timeout=30000)
    page.evaluate(CURSOR_JS)
    wait(2.0)

    # 1. the dilemma
    caption(page, "Same route. Same price. One of these mornings gets eaten by fog.", 3.0)
    to(page, "#decision", -140, 1100)
    wait(0.8)
    point(page, "#compare .compare__row:nth-child(2)")
    caption(page, "06:00 — or 14:00? Which one do you book?", 2.6)

    # 2. the recommendation
    point(page, "#compare-call")
    caption(page, "Fogline says the afternoon — twelve to eighteen hours before the airport knows.", 3.2)

    # 3. the decision card
    to(page, "#decision", -60, 900)
    point(page, "#prob-num", 40, 0)
    caption(page, "One probability, for the 04:00–10:00 departure window at IGI.", 3.0)
    point(page, "#fact-issue")
    caption(page, "Issued at 16:00 the day before, and stamped with its lead time.", 2.8)

    # 4. the curve
    to(page, "#curve-panel", -80, 1100)
    point(page, ".chart svg")
    caption(page, "Hour by hour, so you can see when it closes in and when it lifts.", 3.2)
    point(page, ".chart .obs")
    caption(page, "The grey numbers are what the airport actually reported at those hours.", 3.0)

    # 5. departures
    to(page, ".panel:nth-of-type(3)", -80, 1000)
    point(page, "#departures .row:nth-child(2)")
    caption(page, "Where the model reaches, it answers. Where it doesn't, three Decembers of archive do.", 3.2)

    # 6. backtest, both seasons
    to(page, "#seasons", -100, 1100)
    point(page, "#seasons .season:nth-child(1) .season__num")
    caption(page, "Held out: December 2025, a season the model never saw. Brier 0.125.", 3.0)
    point(page, "#seasons .season:nth-child(2) .season__num")
    caption(page, "And this season, misses included: 0.249. It caught all seven fogged mornings.", 3.4)
    to(page, "#severity", -160, 900)
    point(page, "#severity .sev:nth-child(1)")
    caption(page, "Every morning below 200 metres was flagged. The false alarms are printed too.", 3.2)

    # 7. why
    to(page, ".panel:nth-of-type(6)", -80, 900)
    point(page, "#why li:nth-child(1)")
    caption(page, "It is a calibrated logistic regression, so every probability decomposes.", 3.0)
    point(page, "#why li:nth-child(2)")
    caption(page, "Moistening rate, night length, wind, dewpoint — no black box.", 2.8)

    # 8. the API, in the browser
    page.evaluate("window.__fgCaption('')")
    return t0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--out", default="/downloads/fogline-demo.webm")
    ap.add_argument("--seconds", type=float, default=None, help="stop after N seconds (dry runs)")
    args = ap.parse_args()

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
        build(page, args.url, args.seconds)
        page.evaluate("window.__fgCaption('')")
        page.wait_for_timeout(600)
        video = page.video
        ctx.close()
        path = video.path()
        browser.close()

    os.replace(path, args.out)
    print(json.dumps({"video": args.out, "bytes": os.path.getsize(args.out)}))


if __name__ == "__main__":
    main()
