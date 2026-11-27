#!/usr/bin/env python3
"""The Shipwright dashboard: one local page built from what the hooks and the CLI record. Standard library only; nothing leaves the machine.

    shipwright dashboard [KEY] [--since YYYY-MM-DD] [--no-open]     write $SHIPWRIGHT_HOME/dashboard.html and open it
    shipwright dashboard [KEY] --live [--port N]                    serve it on 127.0.0.1 with the live runs refreshed every 15 seconds

Six panels: live runs, run summary, the items of a run, where the time went, the weakest steps, and plugin versions compared per ticket kind.
Charts are inline SVG drawn here; the page fetches nothing. A number that was not measured says so instead of showing 0. The live server answers
only on 127.0.0.1 (and refuses other Host headers), and stops after 3 hours with no run moving."""

from __future__ import annotations

import html
import json
import os
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import health  # noqa: E402
import telemetry  # noqa: E402
from common import home  # noqa: E402

REFRESH_S = 15
IDLE_HOURS = 3.0
NA = '<span class="na" title="not recorded for this run">not measured</span>'
BUCKETS = (("model_working", "model working"), ("tools", "tools and gates"), ("agents", "background agents"), ("waiting_on_you", "waiting on you"),
           ("stalled", "stalled"))      # the heartbeat puts each second in exactly one of these


def e(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def money(v) -> str:
    return NA if v is None else "$%.2f" % v


def _vkey(v: str) -> tuple:
    try:
        return (1,) + tuple(int(x) for x in v.split("."))
    except (ValueError, AttributeError):
        return (0,)


def bar(parts: list, width: int = 400, height: int = 14) -> str:
    """A stacked bar as inline SVG: parts are (label, value, css class). An empty or all-zero list draws nothing."""
    tot = sum(max(0.0, float(v)) for _, v, _ in parts)
    if not tot:
        return ""
    x, out = 0.0, []
    for label, v, cls in parts:
        w = width * max(0.0, float(v)) / tot
        if w <= 0:
            continue
        out.append('<rect class="%s" x="%.1f" y="0" width="%.1f" height="%d"><title>%s: %s</title></rect>' % (e(cls), x, w, height, e(label), e(_num(v))))
        x += w
    return '<svg class="bar" viewBox="0 0 %d %d" preserveAspectRatio="none" role="img">%s</svg>' % (width, height, "".join(out))


def spark(values: list, width: int = 90, height: int = 20) -> str:
    """A small line across versions; fewer than two measured points draws nothing."""
    pts = [(i, v) for i, v in enumerate(values) if v is not None]
    if len(pts) < 2:
        return ""
    lo, hi = min(v for _, v in pts), max(v for _, v in pts)
    span, n = (hi - lo) or 1.0, max(1, len(values) - 1)
    xy = " ".join("%.1f,%.1f" % (width * i / n, height - 2 - (height - 4) * (v - lo) / span) for i, v in pts)
    return '<svg class="spark" viewBox="0 0 %d %d" role="img"><polyline points="%s"/></svg>' % (width, height, xy)


def _num(v) -> str:
    return "%.0f" % v if isinstance(v, float) else str(v)


def _ended(r: dict) -> str:
    e_, b = r.get("ended") or {}, r.get("breakdown")
    if e_.get("pr"):
        return "PR"
    if b and b.get("started") and len(b["done"]) == len(b["started"]):
        c = _criteria(r)
        # complete only when the whole ticket was checked on the stack with criteria passing there; built is not verified (0.20.2 rule)
        return "complete" if b.get("verified") and c and c[0] else "all items built, not verified"
    if e_.get("blocked") or (b and b.get("blocked")):
        return "blocked"
    if b:
        return "%d of %d items done" % (len(b["done"]), len(b["started"]))
    return "stopped at item %s" % (e_.get("current") or "?")


def _items(r: dict) -> int:
    b = r.get("breakdown")
    if b and b.get("started"):
        return len(b["started"])
    work = [k for k in (r.get("work") or {}) if " " in k]
    return len(work) or 1


def _run_usd(r: dict):
    if r.get("work") and any(w.get("usd") is not None for w in r["work"].values()):
        return round(sum(w.get("usd") or 0 for w in r["work"].values()), 2)
    return r.get("dollars")


def _criteria(r: dict):
    c = (r.get("weak") or {}).get("criteria") or {}
    return (c.get("passed", 0), c["total"]) if c.get("total") else None


def work_phase_minutes(rows: list) -> dict:
    """Minutes per piece of work and phase from one session's phase_entered events: {work: {phase: minutes}}."""
    out, last = defaultdict(lambda: defaultdict(float)), {}
    rows = sorted(rows, key=lambda r: r.get("ts", ""))
    for r in rows:
        if r["event"] == "phase_entered":
            k = r.get("item") or r.get("key") or "?"
            if k in last:
                out[k][last[k][0]] += max(0.0, telemetry._ts(r) - last[k][1]) / 60
            last[k] = (r.get("phase") or "?", telemetry._ts(r))
    end = telemetry._ts(rows[-1]) if rows else 0
    for k, (ph, t0) in last.items():
        if ph not in ("done", "finished"):
            out[k][ph] += max(0.0, end - t0) / 60
    return {k: dict(v) for k, v in out.items()}


# ---------------------------------------------------------------- panels

def panel_live(live: list, by_session: dict, now: float) -> str:
    if not live:
        return '<p class="muted">No Shipwright run in the last %d hours.</p>' % health.KEEP_HOURS
    rows = []
    for r in live:
        cur = r.get("now") or {}
        run = by_session.get(r.get("session"))
        since = (now - float(cur["since"])) / 60 if cur.get("since") else None
        waits = health.live_waits(r, now)
        rows.append('<tr class="%s"><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            "run-stalled" if r["state"] == "stalled" else "", e(r["state"]), e(Path(r.get("cwd") or "").name or "?"),
            e(cur.get("work")) or NA, (e(cur.get("phase")) + (" (%.0f min)" % since if since is not None else "")) if cur.get("phase") else NA,
            e("; ".join("%s %s" % (w.get("kind"), w.get("what")) for w in waits)) or "-", money(_run_usd(run)) if run else NA, e(r.get("detail"))))
    return ('<table><tr><th>state</th><th>folder</th><th>work</th><th>phase</th><th>waits on</th><th>cost so far</th><th>detail</th></tr>%s</table>'
            % "".join(rows))


def panel_summary(rs: list) -> str:
    if not rs:
        return '<p class="muted">No runs recorded.</p>'
    out = []
    for r in reversed(rs):
        c = _criteria(r)
        out.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            e(r["key"]), e(r.get("kind")) or NA, e(r.get("v")) or "unversioned", e((r.get("start") or "").replace("T", " ")[:16]),
            "%.0f" % r["minutes"] if r.get("minutes") is not None else NA, money(_run_usd(r)), e(_items(r)),
            "%d of %d" % c if c else NA, e(_ended(r))))
    return ("<table><tr><th>ticket</th><th>kind</th><th>version</th><th>start (UTC)</th><th>minutes</th><th>cost (est.)</th><th>items</th>"
            "<th>criteria on the stack</th><th>ended</th></tr>%s</table>" % "".join(out))


def panel_items(r: dict, minutes: dict) -> str:
    if not r:
        return '<p class="muted">No run to show.</p>'
    work = r.get("work") or {}
    done = (r.get("breakdown") or {}).get("done") or {}
    mine = lambda k: k == r["key"] or k.startswith(r["key"] + " ")  # noqa: E731 - a session may have worked other tickets too
    keys = sorted({k for k in set(work) | set(minutes) if mine(k)} | {"%s %s" % (r["key"], wi) for wi in done}, key=lambda k: (len(k), k))
    if not keys:
        return '<p class="muted">%s: no cost or phase marks recorded (runs before 0.20.9 have none).</p>' % e(r["key"])
    phases = sorted({p for k in keys for p in (minutes.get(k) or {})})
    cls = {p: "p%d" % (i % 8) for i, p in enumerate(phases)}
    out = []
    for k in keys:
        w, m = work.get(k) or {}, minutes.get(k) or {}
        d = done.get(k.split(" ")[-1]) if " " in k else None
        mins = sum(m.values()) if m else (float(d["minutes"]) if d and d.get("minutes") is not None else None)   # older runs: the item's own minutes
        out.append("<tr><td>%s</td><td>%s</td><td>%s</td><td class=\"wide\">%s</td><td>%s</td></tr>" % (
            e(k), "%.0f" % mins if mins is not None else NA, money(w.get("usd")) if w else NA,
            bar([(p, v, cls[p]) for p, v in sorted(m.items())]) or NA,
            e("%s of %s passed, %s unverified" % (d.get("passed"), d.get("criteria"), d.get("unverified"))) if d else "-"))
    legend = " ".join('<span class="key %s"></span>%s' % (cls[p], e(p)) for p in phases)
    return ("<p class=\"muted\">%s, session %s. Phases by minutes.</p><p class=\"legend\">%s</p><table><tr><th>work</th><th>minutes</th><th>cost (est.)</th>"
            "<th>phases</th><th>criteria</th></tr>%s</table>" % (e(r["key"]), e(r["session"][:8]), legend, "".join(out)))


def panel_time(rs: list) -> str:
    shown = [r for r in reversed(rs)][:12]
    if not shown:
        return '<p class="muted">No runs recorded.</p>'
    out = []
    for r in shown:
        s = r.get("time_split") or {}
        tot = sum(s.get(k, 0) for k, _ in BUCKETS)
        out.append("<tr><td>%s %s</td><td>%s</td><td class=\"wide\">%s</td></tr>" % (
            e(r["key"]), e(r["session"][:8]), "%.0f" % (tot / 60) if tot else NA, bar([(label, s.get(k, 0), k) for k, label in BUCKETS]) or NA))
    legend = " ".join('<span class="key %s"></span>%s' % (k, label) for k, label in BUCKETS)
    return '<p class="legend">%s</p><table><tr><th>run</th><th>minutes</th><th>split</th></tr>%s</table>' % (legend, "".join(out))


def panel_weak(rs: list) -> str:
    lines = telemetry.weakest(rs, top=5)[1:]
    if not lines:
        return '<p class="muted">Nothing recorded yet.</p>'
    rows = []
    for ln in lines:
        label, _, val = ln.strip().partition(": ")
        rows.append("<tr><th>%s</th><td>%s</td></tr>" % (e(label), e(val)))
    return '<table class="kv">%s</table>' % "".join(rows)


MEASURES = (("runs", "runs"), ("min_item", "median minutes per item"), ("usd_item", "median cost per item"), ("holds_item", "Stop-hook holds per item"),
            ("denials_item", "guard denials per item"), ("gate_fails", "gate failures per run"), ("verified", "criteria verified on the stack"),
            ("complete", "runs ended complete or with a PR"))


def versions(rs: list) -> dict:
    """{kind: {version: {measure: value}}}: never mixes ticket kinds. None where nothing was measured."""
    by = defaultdict(lambda: defaultdict(list))
    for r in rs:
        by[r.get("kind") or "kind not recorded"][r.get("v") or "unversioned"].append(r)
    out = {}
    for kind, vs in by.items():
        out[kind] = {}
        for v, group in vs.items():
            def med(xs):
                xs = [x for x in xs if x is not None]
                return round(statistics.median(xs), 2) if xs else None
            crit = [_criteria(r) for r in group]
            crit = [c for c in crit if c]
            out[kind][v] = {
                "runs": len(group),
                "min_item": med([r["minutes"] / _items(r) if r.get("minutes") is not None else None for r in group]),
                "usd_item": med([_run_usd(r) / _items(r) if _run_usd(r) is not None else None for r in group]),
                "holds_item": med([r.get("stop_blocked", 0) / _items(r) for r in group]),
                "denials_item": med([len(r.get("guard_denied") or []) / _items(r) for r in group]),
                "gate_fails": med([sum(g["fails"] for g in ((r.get("weak") or {}).get("gates") or {}).values()) for r in group]),
                "verified": round(sum(c[0] for c in crit) / sum(c[1] for c in crit), 2) if crit else None,
                "complete": round(sum(1 for r in group if _ended(r) in ("PR", "complete")) / len(group), 2),
            }
    return out


def panel_versions(rs: list) -> str:
    vs = versions(rs)
    if not vs:
        return '<p class="muted">No runs recorded.</p>'
    out = []
    for kind in sorted(vs):
        order = sorted(vs[kind], key=_vkey)
        head = "".join("<th>%s</th>" % e(v) for v in order)
        body = []
        for k, label in MEASURES:
            vals = [vs[kind][v][k] for v in order]
            pct = k in ("verified", "complete")
            cells = "".join("<td>%s</td>" % (NA if x is None else ("%d%%" % round(100 * x) if pct else ("$%.2f" % x if k == "usd_item" else _num(x))))
                            for x in vals)
            body.append("<tr><th>%s</th>%s<td>%s</td></tr>" % (e(label), cells, spark(vals)))
        out.append("<h3>%s</h3><table><tr><th></th>%s<th>trend</th></tr>%s</table>" % (e(kind), head, "".join(body)))
    return "".join(out)


CSS = """
:root{--bg:#fbfaf7;--fg:#22211f;--muted:#6f6b64;--line:#e4e0d8;--card:#ffffff;--red:#b3261e;--redbg:#fbe9e7;
--c0:#3b6fb6;--c1:#d08a2e;--c2:#2f8f6b;--c3:#b3261e;--c4:#7a5ab8;--c5:#5e8c2a;--c6:#c2577f;--c7:#4c8d9e}
@media (prefers-color-scheme: dark){:root{--bg:#1b1a18;--fg:#ece9e2;--muted:#a39e94;--line:#38352f;--card:#24221f;--red:#f2867b;--redbg:#3a2220;
--c0:#7ea6e0;--c1:#e6a957;--c2:#5cc29b;--c3:#f2867b;--c4:#a98be0;--c5:#97c25a;--c6:#e48cb0;--c7:#7fc0d0}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{max-width:1100px;margin:0 auto;padding:24px 16px}h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:0 0 10px}h3{font-size:14px;margin:14px 0 6px}
section{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px;margin:16px 0;overflow-x:auto}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:5px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-weight:600;color:var(--muted)}td.wide{min-width:220px;width:40%}.muted,.na{color:var(--muted)}.na{font-style:italic}
tr.run-stalled td{background:var(--redbg);color:var(--red)}svg.bar{width:100%;height:14px;display:block;border-radius:3px}
svg.spark{width:90px;height:20px}svg.spark polyline{fill:none;stroke:var(--c0);stroke-width:1.5}
.legend{font-size:12px;color:var(--muted)}.key{display:inline-block;width:10px;height:10px;border-radius:2px;margin:0 4px 0 10px;vertical-align:-1px}
.p0,.model_working{fill:var(--c0);background:var(--c0)}.p1,.tools{fill:var(--c1);background:var(--c1)}.p2,.waiting_on_you{fill:var(--c2);background:var(--c2)}
.p3,.stalled{fill:var(--c3);background:var(--c3)}.p4,.agents{fill:var(--c4);background:var(--c4)}.p5{fill:var(--c5);background:var(--c5)}
.p6{fill:var(--c6);background:var(--c6)}.p7{fill:var(--c7);background:var(--c7)}table.kv th{width:30%}
"""


def build(key: str = "", since: str = "", now: float = None, live_mode: bool = False) -> str:
    now = now or time.time()
    rows = telemetry._all_rows(since)
    rs = [r for r in telemetry.runs(rows) if not key or r["key"] == key]
    by_session = {r["session"]: r for r in rs}
    pick = next((r for r in reversed(rs) if r.get("work")), rs[-1] if rs else None)
    minutes = work_phase_minutes([x for x in rows if pick and x.get("session") == pick["session"]]) if pick else {}
    live = [r for r in health.runs(now)]
    script = ("<script>setInterval(function(){fetch('/live').then(function(r){return r.text()}).then(function(t){document.getElementById('live').innerHTML=t})"
              ".catch(function(){})},%d000)</script>" % REFRESH_S) if live_mode else ""
    note = ("refreshes every %d seconds" % REFRESH_S) if live_mode else "a snapshot; `shipwright dashboard --live` refreshes it"
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Shipwright dashboard</title><style>%s</style></head><body><main>
<h1>Shipwright dashboard%s</h1><p class="muted">Built %s from %s. Costs are estimates from list prices. Nothing on this page left the machine.</p>
<section><h2>Live runs <span class="muted">(%s)</span></h2><div id="live">%s</div></section>
<section><h2>Run summary</h2>%s</section>
<section><h2>Items of a run</h2>%s</section>
<section><h2>Where the time went</h2>%s</section>
<section><h2>Weakest steps</h2>%s</section>
<section><h2>Versions</h2><p class="muted">Each plugin version on the same kind of ticket; kinds are never mixed.</p>%s</section>
</main>%s</body></html>""" % (
        CSS, (": " + e(key)) if key else "", e(time.strftime("%Y-%m-%d %H:%M", time.localtime(now))), e(home() / "telemetry"), note,
        panel_live(live, by_session, now), panel_summary(rs), panel_items(pick, minutes), panel_time(rs), panel_weak(rs), panel_versions(rs), script)


def live_fragment(key: str = "", since: str = "", now: float = None) -> str:
    now = now or time.time()
    rs = [r for r in telemetry.runs(telemetry._all_rows(since)) if not key or r["key"] == key]
    return panel_live(health.runs(now), {r["session"]: r for r in rs}, now)


# ---------------------------------------------------------------- the live server

def make_server(port: int = 0, key: str = "", since: str = ""):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code: int, body: str, ctype: str = "text/html; charset=utf-8") -> None:
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            port_ = self.server.server_address[1]
            if (self.headers.get("Host") or "") not in ("127.0.0.1:%d" % port_, "localhost:%d" % port_):
                return self._send(403, "only 127.0.0.1", "text/plain")          # another site pointing a name at this machine gets nothing
            path = self.path.split("?")[0]
            try:
                if path == "/":
                    return self._send(200, build(key, since, live_mode=True))
                if path == "/live":
                    return self._send(200, live_fragment(key, since))
                if path == "/live.json":
                    return self._send(200, json.dumps([{k: r.get(k) for k in ("session", "state", "detail", "cwd", "now", "last_at")} for r in health.runs()]),
                                      "application/json")
            except Exception as ex:  # noqa: BLE001 - a bad record shows as an error, never stops the server
                return self._send(500, "error: %s" % e(ex), "text/plain")
            return self._send(404, "not found", "text/plain")

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(port: int, key: str, since: str, idle_hours: float = IDLE_HOURS, srv=None, open_page: bool = True) -> int:
    srv = srv or make_server(port, key, since)
    url = "http://127.0.0.1:%d/" % srv.server_address[1]
    print("dashboard at %s (Ctrl-C stops it; it stops by itself after %g hours with no run moving)" % (url, idle_hours), flush=True)
    if open_page:
        _open(url)
    srv.timeout = 30
    started = time.time()
    try:
        while True:
            srv.handle_request()
            rs = health.runs()
            last = max([float(r.get("last_at") or 0) for r in rs] + [started])
            if time.time() - last > idle_hours * 3600:
                return 0
    except KeyboardInterrupt:
        return 0
    finally:
        srv.server_close()


def _open(target: str) -> None:
    if os.environ.get("SHIPWRIGHT_NO_OPEN"):
        return
    try:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def main(a: list) -> int:
    def arg(flag, default=""):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default
    vals = {arg("--since"), arg("--port")}
    key = next((x for x in a if not x.startswith("--") and x not in vals), "")
    if "--live" in a:
        try:
            port = int(arg("--port", "0") or 0)
        except ValueError:
            raise ValueError("--port takes a number")
        return serve(port, key, arg("--since"), open_page="--no-open" not in a)
    t0 = time.time()
    page = home() / "dashboard.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(build(key, arg("--since")))
    print("dashboard written to %s in %.1fs" % (page, time.time() - t0))
    if "--no-open" not in a:
        _open(str(page))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
