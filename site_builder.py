"""Builds the public league website as static HTML files (for GitHub Pages)."""
from __future__ import annotations

import html

import os
from datetime import datetime
from zoneinfo import ZoneInfo

import league as L

CSS = """
:root{--bg:#0d1117;--card:#161b22;--line:#30363d;--text:#e6edf3;--muted:#8b949e;
--acc:#f5b301;--w:#2ea043;--d:#d29922;--l:#da3633;--up:#1f6f3a;--down:#6e1f22}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
background:var(--bg);color:var(--text)}a{color:var(--acc);text-decoration:none}
header{padding:20px 16px;border-bottom:1px solid var(--line);text-align:center}
header h1{margin:0;font-size:1.6rem}header p{margin:4px 0 0;color:var(--muted)}
main{max-width:900px;margin:0 auto;padding:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin-bottom:16px}
h2{font-size:1.1rem;margin:0 0 10px}table{width:100%;border-collapse:collapse;font-size:.92rem}
th,td{padding:7px 5px;text-align:center;border-bottom:1px solid var(--line)}
th{color:var(--muted);font-weight:600}td.n{text-align:left;font-weight:600}
tr.up td:first-child{box-shadow:inset 4px 0 var(--w)}tr.down td:first-child{box-shadow:inset 4px 0 var(--l)}
.f{display:inline-block;width:20px;height:20px;line-height:20px;border-radius:4px;font-size:.7rem;
font-weight:700;margin:0 1px;color:#fff}.fW{background:var(--w)}.fD{background:var(--d)}.fL{background:var(--l)}
.m{display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid var(--line)}
.m span:first-child{flex:1;text-align:right}.m span:last-child{flex:1}
.s{min-width:70px;text-align:center;font-weight:700;background:#21262d;border-radius:6px;padding:2px 8px;margin:0 8px}
.muted{color:var(--muted);font-size:.85rem}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px}
.stat{background:#21262d;border-radius:10px;padding:10px}.stat b{display:block;font-size:1.05rem}
.md{color:var(--muted);font-size:.8rem;margin-top:10px}.scroll{overflow-x:auto}
@media(max-width:560px){.hide-s{display:none}}
"""


def page(title, body):
    return (f"""<!doctype html><html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title><style>{CSS}</style></head><body>{body}</body></html>""")


def esc(s):
    return html.escape(str(s))


def form_html(form):
    return "".join(f'<span class="f f{x}">{x}</span>' for x in form[-5:]) or '<span class="muted">–</span>'


def table_html(conn, div):
    rows = L.table(conn, div["id"])
    n = len(rows)
    out = ['<div class="scroll"><table><tr><th>#</th><th style="text-align:left">Player</th><th>P</th>'
           '<th class="hide-s">W</th><th class="hide-s">D</th><th class="hide-s">L</th>'
           '<th class="hide-s">GF</th><th class="hide-s">GA</th><th>GD</th><th>Pts</th><th>Form</th></tr>']
    for i, r in enumerate(rows, 1):
        cls = ""
        if div["promote_count"] and i <= div["promote_count"]:
            cls = "up"
        elif div["relegate_count"] and i > n - div["relegate_count"]:
            cls = "down"
        out.append(f'<tr class="{cls}"><td>{i}</td><td class="n">{esc(r.name)}</td><td>{r.p}</td>'
                   f'<td class="hide-s">{r.w}</td><td class="hide-s">{r.d}</td><td class="hide-s">{r.l}</td>'
                   f'<td class="hide-s">{r.gf}</td><td class="hide-s">{r.ga}</td><td>{r.gd:+d}</td>'
                   f'<td><b>{r.pts}</b></td><td>{form_html(r.form)}</td></tr>')
    out.append("</table></div>")
    legend = []
    if div["promote_count"]:
        legend.append(f'<span style="color:var(--w)">■</span> Promotion (top {div["promote_count"]})')
    if div["relegate_count"]:
        legend.append(f'<span style="color:var(--l)">■</span> Relegation (bottom {div["relegate_count"]})')
    if legend:
        out.append(f'<p class="muted">{" &nbsp; ".join(legend)}</p>')
    return "".join(out)


def match_html(f):
    if f["status"] == "confirmed":
        mid = f'{f["home_goals"]} – {f["away_goals"]}'
    elif f["status"] == "pending":
        mid = f'{f["home_goals"]} – {f["away_goals"]} ⏳'
    elif f["status"] == "disputed":
        mid = "⚠️"
    else:
        mid = "vs"
    return (f'<div class="m"><span>{esc(f["home_name"])}</span><span class="s">{mid}</span>'
            f'<span>{esc(f["away_name"])}</span></div>')


def stats_html(conn, div):
    rows = L.table(conn, div["id"])
    played = [r for r in rows if r.p]
    if not played:
        return '<p class="muted">Stats appear after the first results.</p>'
    fx = [f for f in L.fixtures(conn, div["id"]) if f["status"] == "confirmed"]
    cards = []
    att = max(played, key=lambda r: r.gf)
    cards.append(("⚽ Best attack", att.name, f"{att.gf} goals"))
    de = min(played, key=lambda r: r.ga / r.p)
    cards.append(("🧱 Best defence", de.name, f"{de.ga} conceded in {de.p}"))
    streaks = [(L.streak(r.form), r) for r in played]
    hot = max(streaks, key=lambda x: x[0][1] if x[0][0] == "W" else 0)
    if hot[0][0] == "W" and hot[0][1] >= 2:
        cards.append(("🔥 On fire", hot[1].name, f"{hot[0][1]} wins in a row"))
    unb = max(played, key=lambda r: L.unbeaten_run(r.form))
    if L.unbeaten_run(unb.form) >= 2:
        cards.append(("🛡️ Longest unbeaten run", unb.name, f"{L.unbeaten_run(unb.form)} games"))
    if fx:
        big = max(fx, key=lambda f: (abs(f["home_goals"] - f["away_goals"]), f["home_goals"] + f["away_goals"]))
        cards.append(("💥 Biggest win", f'{big["home_name"]} {big["home_goals"]}–{big["away_goals"]} {big["away_name"]}',
                      f'Matchday {big["matchday"]}'))
        goals = sum(f["home_goals"] + f["away_goals"] for f in fx)
        cards.append(("📈 Goals per game", f"{goals / len(fx):.2f}", f"{goals} goals in {len(fx)} matches"))
    return '<div class="grid">' + "".join(
        f'<div class="stat"><span class="muted">{t}</span><b>{esc(a)}</b><span class="muted">{esc(b)}</span></div>'
        for t, a, b in cards) + "</div>"


def division_body(conn, div, show_back=False, stamp=""):
    total = L.total_matchdays(conn, div["id"])
    announced = max(0, div["next_matchday"] - 1)
    all_fx = L.fixtures(conn, div["id"])
    by_md = {}
    for f in all_fx:
        by_md.setdefault(f["matchday"], []).append(f)
    parts = [f'<header><h1>🏆 {esc(div["name"])}</h1><p>{esc(div["season"])}'
             + (f' · Matchday {announced} of {total}' if total else " · Season not started yet")
             + '</p>' + ('<p><a href="index.html">All divisions</a></p>' if show_back else '')
             + '</header><main>']
    parts.append(f'<div class="card"><h2>Table</h2>{table_html(conn, div)}</div>')
    parts.append(f'<div class="card"><h2>Stats</h2>{stats_html(conn, div)}</div>')
    if announced:
        recent = [md for md in sorted(by_md, reverse=True) if md <= announced]
        parts.append('<div class="card"><h2>Results</h2>')
        for md in recent:
            parts.append(f'<div class="md">Matchday {md}</div>' + "".join(match_html(f) for f in by_md[md]))
        parts.append("</div>")
    upcoming = [md for md in sorted(by_md) if md > announced]
    if upcoming:
        parts.append('<div class="card"><h2>Coming up</h2>')
        for md in upcoming:
            parts.append(f'<div class="md">Matchday {md}</div>' + "".join(match_html(f) for f in by_md[md]))
        parts.append("</div>")
    parts.append(f'<p class="muted" style="text-align:center">Last updated {esc(stamp)} UK time · checks for new results about every 15 minutes</p></main>')
    return "".join(parts)


def build(conn, outdir="docs", site_title="Rebellion League"):
    """Write the static website: index.html plus one page per division."""
    os.makedirs(outdir, exist_ok=True)
    open(os.path.join(outdir, ".nojekyll"), "w").close()
    divs = conn.execute("SELECT * FROM divisions ORDER BY id DESC").fetchall()
    stamp = datetime.now(ZoneInfo("Europe/London")).strftime("%a %d %b, %H:%M")
    for d in divs:
        body = division_body(conn, d, len(divs) > 1, stamp)
        _write(outdir, f"division-{d['id']}.html", page(f"{d['name']} · {site_title}", body))
    if len(divs) == 1:
        index = page(site_title, division_body(conn, divs[0], False, stamp))
    else:
        items = "".join(
            f'<div class="card"><h2><a href="division-{d["id"]}.html">{esc(d["name"])}</a></h2>'
            f'<span class="muted">{esc(d["season"])} · {esc(d["status"])}</span></div>' for d in divs)
        index = page(site_title, f'<header><h1>🏆 {esc(site_title)}</h1></header><main>'
                     f'{items or "<p class=muted>The season hasn\'t started yet.</p>"}</main>')
    _write(outdir, "index.html", index)


def _write(outdir, name, text):
    with open(os.path.join(outdir, name), "w", encoding="utf-8") as fh:
        fh.write(text)
