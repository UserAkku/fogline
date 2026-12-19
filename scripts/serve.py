"""Local API + static site.

The routes here mirror the API Gateway routes in infra/template.yaml exactly, so
what runs on your laptop is the same contract the Lambda serves.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.fingerprint import model_version  # noqa: E402
from core.forecast import build_forecast, load_bundle, load_climatology  # noqa: E402
from core.ingest import fetch_live, ist_now  # noqa: E402
from core.outlook import build_outlook  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
CACHE_TTL = 300
_cache: dict[str, tuple[float, dict]] = {}
_lock = threading.Lock()


def _cached(key: str, builder):
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_TTL:
            return hit[1]
    value = builder()
    with _lock:
        _cache[key] = (time.time(), value)
    return value


def _feed_down_observations(shift_minutes: int):
    """Demo switch: pretend the feed died and hand back the last cached reports.

    Used to show the stale-state card on camera without waiting hours for a real
    outage. Off unless FOGLINE_FEED_DOWN is set.
    """
    import datetime as dt
    import json as _json

    from core.metar import parse

    path = os.path.join(ROOT, "data", "live", "latest.json")
    rows = _json.load(open(path, encoding="utf-8"))["raw"]
    shift = dt.timedelta(minutes=shift_minutes)
    obs = [parse(r["raw"], dt.datetime.fromisoformat(r["ts"]) - shift) for r in rows]
    return obs, f"cached (feed down, shifted {shift_minutes} min for the demo)"


def _now():
    """Pinned clock for demo replays: FOGLINE_DEMO_AT=2026-12-18T07:00:00.

    Replaying a real past issue is not the same as inventing one: the same code
    runs on the same archived observations, and the recording says so on screen.
    """
    import datetime as _dt

    from core.metar import IST

    pinned = os.environ.get("FOGLINE_DEMO_AT")
    if not pinned:
        return ist_now()
    return _dt.datetime.fromisoformat(pinned).replace(tzinfo=IST)


def forecast_payload() -> dict:
    bundle = load_bundle(os.path.join(ROOT, "data", "model"))
    clim = load_climatology(os.path.join(ROOT, "data", "climatology.json"))
    if os.environ.get("FOGLINE_DEMO_AT"):
        # A replay needs deeper history than the live feed keeps (AWC serves ~36 h).
        if os.environ.get("FOGLINE_DEMO_SOURCE") == "raw":
            from core.dataset import load_observations

            obs = load_observations(os.path.join(ROOT, "data", "raw"))
            # Nothing after the pinned moment: a replay must not see the future.
            cutoff = _now().astimezone(dt.timezone.utc)
            obs = [o for o in obs if o.ts <= cutoff]
            source = "archived METAR (replay)"
        else:
            from core.ingest import fetch_iem

            obs = fetch_iem(days=7)
            source = "IEM archive (replay)"
        # Judge the replay as of its own last report, not against today's clock.
        if obs:
            import datetime as _dt

            from core.metar import IST as _IST

            latest = obs[-1].ist()
            # Present the page as of the last report the archive holds.
            now_override = latest + _dt.timedelta(minutes=1)
    elif os.environ.get("FOGLINE_FEED_DOWN"):
        obs, source = _feed_down_observations(int(os.environ.get("FOGLINE_DEMO_SHIFT_MINUTES", "0")))
    else:
        obs, source = fetch_live(cache_path=os.path.join(ROOT, "data", "live", "latest.json"))
    now = locals().get("now_override") or _now()
    forecast = build_forecast(obs, bundle, now, clim, source)
    backtest = json.load(open(os.path.join(ROOT, "reports", "backtest.json"), encoding="utf-8"))
    outlook = []
    try:
        outlook = build_outlook(bundle, days=7)
    except Exception as exc:  # noqa: BLE001
        forecast["outlook_error"] = str(exc)
    return {
        "forecast": forecast,
        "model_version": model_version(ROOT),
        "outlook": outlook,
        "outlook_backtest": backtest["heads"].get("outlook_1000m"),
        "backtest": backtest,
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "fogline/1.0"

    def log_message(self, fmt, *args):  # quieter logs
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def _json(self, obj, status=200):
        body = json.dumps(obj, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path):
        if not os.path.isfile(path):
            self.send_error(404, "not found")
            return
        ext = os.path.splitext(path)[1].lower()
        ctype = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".js": "application/javascript; charset=utf-8", ".svg": "image/svg+xml",
                 ".json": "application/json", ".png": "image/png"}.get(ext, "application/octet-stream")
        with open(path, "rb") as fh:
            body = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0]
        try:
            if path in ("/api/forecast", "/forecast"):
                return self._json(_cached("forecast", forecast_payload))
            if path in ("/api/backtest", "/backtest"):
                return self._json(json.load(open(os.path.join(ROOT, "reports", "backtest.json"), encoding="utf-8")))
            if path == "/api/health":
                return self._json({"ok": True, "time": dt.datetime.now(dt.timezone.utc).isoformat()})
            if path == "/" or path == "":
                return self._file(os.path.join(WEB, "index.html"))
            return self._file(os.path.join(WEB, path.lstrip("/")))
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            return self._json({"error": str(exc)}, status=500)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Fogline on http://{args.host}:{args.port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
