"""Builds the public league website as static HTML files (for GitHub Pages)."""
from __future__ import annotations

import hashlib
import html
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import league as L

CSS = """
:root{--bg:#07080d;--panel:#10131c;--panel2:#161a26;--line:#232838;--text:#eef1f8;--muted:#8a93a8;
--gold:#f6c343;--silver:#c9d1e0;--bronze:#d98b4f;--accent:#ff3d5a;--accent2:#7b5cff;
--w:#22c55e;--d:#eab308;--l:#ef4444;--promo:#22c55e;--releg:#ef4444}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;font-family:Inter,system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--text)}
a{color:inherit}
.display{font-family:'Bebas Neue',Impact,'Arial Narrow',sans-serif;letter-spacing:.04em;font-weight:400}
.hero{position:relative;overflow:hidden;padding:42px 18px 30px;text-align:center;
background:radial-gradient(1200px 400px at 50% -80px,rgba(255,61,90,.35),transparent 60%),
radial-gradient(800px 300px at 90% 0,rgba(123,92,255,.35),transparent 60%),linear-gradient(180deg,#0d0f18,#07080d)}
.hero:before{content:"";position:absolute;inset:0;background:repeating-linear-gradient(115deg,rgba(255,255,255,.025) 0 2px,transparent 2px 22px)}
.crest{position:relative;width:74px;height:84px;margin:0 auto 10px;display:grid;place-items:center;font-size:2rem;
background:linear-gradient(160deg,var(--accent),var(--accent2));clip-path:polygon(50% 0,100% 14%,100% 62%,50% 100%,0 62%,0 14%);
box-shadow:0 10px 40px rgba(255,61,90,.4)}
.hero h1{position:relative;margin:0;font-size:clamp(2.6rem,9vw,4.6rem);line-height:.95}
.hero h1 span{background:linear-gradient(90deg,#fff,#ffb3c0 50%,#b9a8ff);-webkit-background-clip:text;background-clip:text;color:transparent}
.hero .sub{position:relative;margin-top:8px;color:var(--muted);font-size:.95rem;text-transform:uppercase;letter-spacing:.18em}
.progress{position:relative;max-width:420px;margin:18px auto 0}
.bar{height:8px;border-radius:99px;background:#1b2030;overflow:hidden}
.bar i{display:block;height:100%;background:linear-gradient(90deg,var(--accent),var(--accent2));border-radius:99px}
.progress small{display:block;margin-top:6px;color:var(--muted)}
.strip{position:relative;display:grid;grid-template-columns:repeat(4,1fr);gap:8px;max-width:760px;margin:22px auto 0}
.strip div{background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.07);border-radius:14px;padding:10px 6px}
.strip b{display:block;font-size:1.6rem}.strip span{color:var(--muted);font-size:.72rem;text-transform:uppercase;letter-spacing:.1em}
nav{position:sticky;top:0;z-index:5;display:flex;gap:6px;justify-content:center;flex-wrap:wrap;padding:10px;
background:rgba(7,8,13,.85);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
nav a{text-decoration:none;padding:7px 14px;border-radius:99px;font-size:.85rem;color:var(--muted);border:1px solid var(--line)}
nav a:hover{color:var(--text);border-color:#3a4260}
main{max-width:980px;margin:0 auto;padding:18px 14px 50px}
section{margin-top:34px;scroll-margin-top:70px}
h2{font-size:2rem;margin:0 0 14px;display:flex;align-items:center;gap:10px}
h2:after{content:"";flex:1;height:2px;background:linear-gradient(90deg,var(--line),transparent)}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:14px}
.av{flex:none;display:inline-grid;place-items:center;width:34px;height:34px;border-radius:50%;font-weight:800;font-size:.8rem;color:#fff;
box-shadow:inset 0 -3px 0 rgba(0,0,0,.25)}
.av.lg{width:64px;height:64px;font-size:1.3rem}
.podium{display:grid;grid-template-columns:1fr 1.15fr 1fr;gap:10px;align-items:end}
.pod{text-align:center;border-radius:18px;padding:16px 8px 14px;background:var(--panel);border:1px solid var(--line);position:relative}
.pod .rank{font-size:2.6rem;line-height:1}.pod .nm{font-weight:800;margin-top:8px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pod .pts{font-size:2rem}.pod small{color:var(--muted)}
.p1{border-color:rgba(246,195,67,.6);background:linear-gradient(180deg,rgba(246,195,67,.18),var(--panel) 70%);padding-top:24px}
.p1 .rank{color:var(--gold)}.p2 .rank{color:var(--silver)}.p3 .rank{color:var(--bronze)}
.p1:before{content:"👑";position:absolute;top:-16px;left:50%;transform:translateX(-50%);font-size:1.6rem}
.tbl{width:100%;border-collapse:separate;border-spacing:0 4px;font-size:.9rem}
.tbl th{color:var(--muted);font-weight:600;font-size:.72rem;text-transform:uppercase;letter-spacing:.08em;padding:4px 6px;text-align:center}
.tbl td{background:var(--panel2);padding:8px 6px;text-align:center}
.tbl td:first-child{border-radius:10px 0 0 10px}.tbl td:last-child{border-radius:0 10px 10px 0}
.tbl .pl{text-align:left}.pl>div{display:flex;align-items:center;gap:9px;font-weight:700}
.tbl .pos{font-weight:800;width:44px}.mv{display:block;font-size:.62rem;font-weight:700}
.up{color:var(--w)}.dn{color:var(--l)}.eq{color:#4b5470}
.tbl tr.z-promo td:first-child{box-shadow:inset 4px 0 var(--promo)}.tbl tr.z-releg td:first-child{box-shadow:inset 4px 0 var(--releg)}
.tbl tr.top td{background:#231e12}
.tbl .ptsc{font-weight:800;font-size:1.05rem}
.cut td{background:none!important;padding:2px!important}.cut div{border-top:1px dashed var(--promo);color:var(--promo);font-size:.68rem;
text-transform:uppercase;letter-spacing:.12em;text-align:right;padding-top:2px}
.cut.rel div{border-color:var(--releg);color:var(--releg)}
.f{display:inline-grid;place-items:center;width:19px;height:19px;border-radius:5px;font-size:.62rem;font-weight:800;margin:0 1px;color:#0b0d12}
.fW{background:var(--w)}.fD{background:var(--d)}.fL{background:var(--l);color:#fff}
.legend{display:flex;gap:16px;flex-wrap:wrap;color:var(--muted);font-size:.78rem;margin-top:8px}
.legend i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px;vertical-align:-1px}
.mdh{display:flex;justify-content:space-between;align-items:baseline;margin:18px 0 8px}
.mdh .display{font-size:1.5rem}.mdh small{color:var(--muted)}
.matches{display:grid;grid-template-columns:repeat(auto-fill,minmax(310px,1fr));gap:8px}
.match{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:8px;background:var(--panel2);border:1px solid var(--line);
border-radius:14px;padding:10px}
.match .side{display:flex;align-items:center;gap:8px;min-width:0;font-weight:700}
.match .side span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.match .away{flex-direction:row-reverse;text-align:right}
.score{font-family:'Bebas Neue',Impact,sans-serif;font-size:1.5rem;letter-spacing:.06em;padding:2px 12px;border-radius:10px;background:#0b0d14;min-width:72px;text-align:center}
.score.vs{font-size:1rem;color:var(--muted)}.win{color:var(--w)}.match .dim{opacity:.55}
.tag{grid-column:1/-1;text-align:center;font-size:.7rem;color:var(--muted);margin-top:-2px}
details{margin-top:6px}summary{cursor:pointer;color:var(--muted);padding:10px 0;font-size:.9rem}
.awards{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px}
.award{position:relative;overflow:hidden;border-radius:16px;padding:14px;background:var(--panel);border:1px solid var(--line)}
.award .ic{font-size:1.8rem}.award .t{color:var(--muted);font-size:.72rem;text-transform:uppercase;letter-spacing:.12em;margin-top:6px}
.award .v{font-weight:800;font-size:1.15rem;margin-top:2px}.award .s{color:var(--muted);font-size:.82rem}
.award:after{content:"";position:absolute;right:-30px;top:-30px;width:110px;height:110px;border-radius:50%;
background:radial-gradient(circle,rgba(123,92,255,.25),transparent 70%)}
.players{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px}
.card{border-radius:18px;padding:14px;background:linear-gradient(160deg,var(--panel2),var(--panel));border:1px solid var(--line)}
.card .hd{display:flex;align-items:center;gap:12px}.card .hd b{display:block;font-size:1.05rem}.card .hd small{color:var(--muted)}
.card .nums{display:grid;grid-template-columns:repeat(4,1fr);gap:4px;margin-top:12px;text-align:center}
.card .nums b{display:block;font-size:1.15rem}.card .nums span{font-size:.66rem;color:var(--muted);text-transform:uppercase}
.card .fm{margin-top:10px}
.empty{color:var(--muted);text-align:center;padding:24px}
footer{color:var(--muted);text-align:center;font-size:.8rem;padding:24px 10px 40px}
.divlist{display:grid;gap:12px;max-width:640px;margin:30px auto}
.divlist a{display:block;text-decoration:none;padding:18px;border-radius:18px;background:var(--panel);border:1px solid var(--line)}
.divlist b{font-size:1.6rem}
@media(max-width:640px){.hide-s{display:none}.strip{grid-template-columns:repeat(2,1fr)}
.tbl{font-size:.82rem}.tbl td{padding:7px 3px}.av{width:28px;height:28px;font-size:.7rem}.podium{gap:6px}
.pod .pts{font-size:1.5rem}.av.lg{width:50px;height:50px;font-size:1rem}}
"""

FONT = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
        '<link href="https://fonts.googleapis.com/css2?family=Bebas+Neue&family=Inter:wght@400;600;700;800&display=swap" rel="stylesheet">')


def esc(s):
    return html.escape(str(s))


def page(title, body):
    return (f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title>
<meta property="og:title" content="{esc(title)}"><meta name="theme-color" content="#07080d">
{FONT}<style>{CSS}</style></head><body>{body}</body></html>""")


def initials(name):
    parts = [p for p in str(name).replace("_", " ").split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    return str(name)[:2].upper()


def avatar(name, size=""):
    h = int(hashlib.md5(str(name).encode()).hexdigest(), 16)
    hue, hue2 = h % 360, (h // 360) % 360
    return (f'<span class="av {size}" style="background:linear-gradient(135deg,hsl({hue} 75% 52%),'
            f'hsl({hue2} 70% 38%))">{esc(initials(name))}</span>')


def form_html(form):
    return "".join(f'<span class="f f{x}">{x}</span>' for x in form[-5:]) or '<span class="eq">–</span>'


# --------------------------------------------------------------------------

def hero(conn, div, site_title):
    did = div["id"]
    total = L.total_matchdays(conn, did)
    fx = L.fixtures(conn, did)
    done = [f for f in fx if f["status"] == "confirmed"]
    goals = sum(f["home_goals"] + f["away_goals"] for f in done)
    rows = L.table(conn, did)
    leader = rows[0].name if rows and rows[0].p else "–"
    pct = int(100 * len(done) / len(fx)) if fx else 0
    if div["status"] == "setup":
        prog = f"<small>Pre-season · {len(rows)} players signed up</small>"
    else:
        announced = min(total, max(0, div["next_matchday"] - 1))
        prog = (f'<div class="bar"><i style="width:{pct}%"></i></div>'
                f"<small>Matchday {announced} of {total} · {len(done)}/{len(fx)} matches played</small>")
    return f"""<header class="hero"><div class="crest">⚽</div>
<h1 class="display"><span>{esc(site_title)}</span></h1>
<div class="sub">{esc(div['name'])} · {esc(div['season'])}</div>
<div class="progress">{prog}</div>
<div class="strip"><div><b class="display">{len(rows)}</b><span>Players</span></div>
<div><b class="display">{len(done)}</b><span>Matches</span></div>
<div><b class="display">{goals}</b><span>Goals</span></div>
<div><b class="display">{f'{goals / len(done):.1f}' if done else '–'}</b><span>Goals / game</span></div></div>
<p class="sub" style="margin-top:14px">👑 Leader: <b style="color:var(--gold)">{esc(leader)}</b></p></header>"""


def podium(rows):
    if len(rows) < 3 or not rows[0].p:
        return ""
    order = [(rows[1], "p2", "2"), (rows[0], "p1", "1"), (rows[2], "p3", "3")]
    cards = "".join(
        f'<div class="pod {c}"><div class="rank display">{n}</div>{avatar(r.name, "lg")}'
        f'<div class="nm">{esc(r.name)}</div><div class="pts display">{r.pts} PTS</div>'
        f'<small>{r.w}W {r.d}D {r.l}L · GD {r.gd:+d}</small></div>' for r, c, n in order)
    return f'<div class="podium" style="margin-bottom:16px">{cards}</div>'


def table_section(conn, div):
    did = div["id"]
    rows = L.table(conn, did)
    played_mds = conn.execute("SELECT MAX(matchday) FROM fixtures WHERE division_id = ? AND status = 'confirmed'",
                              (did,)).fetchone()[0] or 0
    prev = {r.player_id: i for i, r in enumerate(L.table(conn, did, played_mds - 1), 1)} if played_mds > 1 else {}
    n = len(rows)
    pc, rc = div["promote_count"], div["relegate_count"]
    out = ['<div class="panel" style="overflow-x:auto"><table class="tbl"><tr><th>#</th><th style="text-align:left">Player</th>'
           '<th>P</th><th class="hide-s">W</th><th class="hide-s">D</th><th class="hide-s">L</th>'
           '<th class="hide-s">GF</th><th class="hide-s">GA</th><th>GD</th><th>Pts</th><th class="hide-s">Form</th></tr>']
    for i, r in enumerate(rows, 1):
        mv = '<span class="mv eq">•</span>'
        if r.player_id in prev and r.p:
            d = prev[r.player_id] - i
            if d > 0:
                mv = f'<span class="mv up">▲{d}</span>'
            elif d < 0:
                mv = f'<span class="mv dn">▼{-d}</span>'
        cls = []
        if pc and i <= pc:
            cls.append("z-promo")
        if rc and i > n - rc:
            cls.append("z-releg")
        if i == 1 and r.p:
            cls.append("top")
        out.append(f'<tr class="{" ".join(cls)}"><td class="pos">{i}{mv}</td>'
                   f'<td class="pl"><div>{avatar(r.name)}<span>{esc(r.name)}</span></div></td>'
                   f'<td>{r.p}</td><td class="hide-s">{r.w}</td><td class="hide-s">{r.d}</td><td class="hide-s">{r.l}</td>'
                   f'<td class="hide-s">{r.gf}</td><td class="hide-s">{r.ga}</td><td>{r.gd:+d}</td>'
                   f'<td class="ptsc">{r.pts}</td><td class="hide-s">{form_html(r.form)}</td></tr>')
        if pc and i == pc and i < n:
            out.append('<tr class="cut"><td colspan="11"><div>▲ Promotion zone</div></td></tr>')
        if rc and i == n - rc and i > 0:
            out.append('<tr class="cut rel"><td colspan="11"><div>▼ Relegation zone</div></td></tr>')
    out.append("</table>")
    leg = []
    if pc:
        leg.append(f'<span><i style="background:var(--promo)"></i>Top {pc} promoted</span>')
    if rc:
        leg.append(f'<span><i style="background:var(--releg)"></i>Bottom {rc} relegated</span>')
    leg.append('<span>▲▼ change since last matchday</span>')
    out.append(f'<div class="legend">{"".join(leg)}</div></div>')
    return "".join(out)


def match_card(f):
    hg, ag = f["home_goals"], f["away_goals"]
    tag = ""
    hcls = acls = ""
    if f["status"] == "confirmed":
        score = f'<span class="score">{hg} – {ag}</span>'
        if hg > ag:
            hcls, acls = "win", "dim"
        elif ag > hg:
            hcls, acls = "dim", "win"
        if f["note"] == "forfeit":
            tag = '<div class="tag">Forfeit</div>'
    elif f["status"] == "pending":
        score = f'<span class="score">{hg} – {ag}</span>'
        tag = '<div class="tag">⏳ Waiting for confirmation</div>'
    elif f["status"] == "disputed":
        score = '<span class="score vs">⚠️</span>'
        tag = '<div class="tag">Disputed · admin deciding</div>'
    else:
        score = '<span class="score vs">VS</span>'
    return (f'<div class="match"><div class="side {hcls}">{avatar(f["home_name"])}<span>{esc(f["home_name"])}</span></div>'
            f'{score}<div class="side away {acls}">{avatar(f["away_name"])}<span>{esc(f["away_name"])}</span></div>{tag}</div>')


def matchday_block(md, fx, label=""):
    return (f'<div class="mdh"><span class="display">Matchday {md}</span><small>{label}</small></div>'
            f'<div class="matches">{"".join(match_card(f) for f in fx)}</div>')


def awards(conn, div):
    rows = [r for r in L.table(conn, div["id"]) if r.p]
    fx = [f for f in L.fixtures(conn, div["id"]) if f["status"] == "confirmed"]
    if not rows:
        return '<div class="panel empty">Awards appear after the first results. 🏆</div>'
    cs = {}
    for f in fx:
        if f["away_goals"] == 0:
            cs[f["home_name"]] = cs.get(f["home_name"], 0) + 1
        if f["home_goals"] == 0:
            cs[f["away_name"]] = cs.get(f["away_name"], 0) + 1
    items = []
    a = max(rows, key=lambda r: (r.gf, -r.p))
    items.append(("⚽", "Golden Boot attack", a.name, f"{a.gf} goals · {a.gf / a.p:.1f} per game"))
    d = min(rows, key=lambda r: (r.ga / r.p, -r.p))
    items.append(("🧱", "Iron Wall defence", d.name, f"{d.ga} conceded in {d.p}"))
    if cs:
        k = max(cs, key=cs.get)
        items.append(("🧤", "Clean sheet king", k, f"{cs[k]} clean sheets"))
    hot = max(rows, key=lambda r: L.streak(r.form)[1] if L.streak(r.form)[0] == "W" else 0)
    k, n = L.streak(hot.form)
    if k == "W" and n >= 2:
        items.append(("🔥", "On fire", hot.name, f"{n} wins in a row"))
    unb = max(rows, key=lambda r: L.unbeaten_run(r.form))
    if L.unbeaten_run(unb.form) >= 3:
        items.append(("🛡️", "Unbeaten run", unb.name, f"{L.unbeaten_run(unb.form)} games without defeat"))
    if fx:
        big = max(fx, key=lambda f: (abs(f["home_goals"] - f["away_goals"]), f["home_goals"] + f["away_goals"]))
        items.append(("💥", "Biggest win", f'{big["home_name"]} {big["home_goals"]}–{big["away_goals"]} {big["away_name"]}',
                      f'Matchday {big["matchday"]}'))
        gf = max(fx, key=lambda f: f["home_goals"] + f["away_goals"])
        items.append(("🎆", "Goal fest", f'{gf["home_name"]} {gf["home_goals"]}–{gf["away_goals"]} {gf["away_name"]}',
                      f'{gf["home_goals"] + gf["away_goals"]} goals · Matchday {gf["matchday"]}'))
    dr = max(rows, key=lambda r: r.d)
    if dr.d >= 3:
        items.append(("🤝", "Draw specialist", dr.name, f"{dr.d} draws"))
    return '<div class="awards">' + "".join(
        f'<div class="award"><div class="ic">{i}</div><div class="t">{esc(t)}</div><div class="v">{esc(v)}</div>'
        f'<div class="s">{esc(s)}</div></div>' for i, t, v, s in items) + "</div>"


def player_cards(conn, div):
    rows = L.table(conn, div["id"])
    out = []
    for i, r in enumerate(rows, 1):
        win_rate = f"{100 * r.w / r.p:.0f}%" if r.p else "–"
        out.append(f'<div class="card"><div class="hd">{avatar(r.name, "lg")}<div><b>{esc(r.name)}</b>'
                   f'<small>#{i} · {r.pts} pts</small></div></div>'
                   f'<div class="nums"><div><b>{r.p}</b><span>Played</span></div><div><b>{win_rate}</b><span>Win %</span></div>'
                   f'<div><b>{r.gf}</b><span>Scored</span></div><div><b>{r.ga}</b><span>Conceded</span></div></div>'
                   f'<div class="fm">{form_html(r.form)}</div></div>')
    return '<div class="players">' + "".join(out) + "</div>"


def division_body(conn, div, site_title, show_back=False, stamp=""):
    did = div["id"]
    by_md = {}
    for f in L.fixtures(conn, did):
        by_md.setdefault(f["matchday"], []).append(f)
    announced = min(max(by_md or [0]), max(0, div["next_matchday"] - 1))
    rows = L.table(conn, did)

    parts = [hero(conn, div, site_title)]
    nav = ['<a href="#table">Table</a>', '<a href="#fixtures">Fixtures</a>', '<a href="#results">Results</a>',
           '<a href="#awards">Awards</a>', '<a href="#players">Players</a>']
    if show_back:
        nav.insert(0, '<a href="index.html">← Divisions</a>')
    parts.append(f'<nav>{"".join(nav)}</nav><main>')

    parts.append(f'<section id="table"><h2 class="display">Standings</h2>{podium(rows)}{table_section(conn, div)}</section>')

    # fixtures: current open matchday(s) plus the next two
    parts.append('<section id="fixtures"><h2 class="display">Fixtures</h2>')
    current = [md for md in sorted(by_md) if md <= announced and any(f["status"] != "confirmed" for f in by_md[md])]
    upcoming = [md for md in sorted(by_md) if md > announced]
    if not by_md:
        parts.append('<div class="panel empty">Fixtures appear when the season kicks off.</div>')
    for md in current:
        parts.append(matchday_block(md, by_md[md], "🟢 Live now"))
    for md in upcoming[:2]:
        parts.append(matchday_block(md, by_md[md], "Coming up"))
    if len(upcoming) > 2:
        parts.append('<details><summary>Show all remaining fixtures</summary>'
                     + "".join(matchday_block(md, by_md[md]) for md in upcoming[2:]) + "</details>")
    if by_md and not current and not upcoming:
        parts.append('<div class="panel empty">All matches played. What a season! 🏆</div>')
    parts.append("</section>")

    parts.append('<section id="results"><h2 class="display">Results</h2>')
    done_mds = [md for md in sorted(by_md, reverse=True) if any(f["status"] == "confirmed" for f in by_md[md])]
    if not done_mds:
        parts.append('<div class="panel empty">No results yet.</div>')
    for md in done_mds[:2]:
        parts.append(matchday_block(md, [f for f in by_md[md] if f["status"] == "confirmed"]))
    if len(done_mds) > 2:
        parts.append('<details><summary>Show older results</summary>' + "".join(
            matchday_block(md, [f for f in by_md[md] if f["status"] == "confirmed"]) for md in done_mds[2:])
            + "</details>")
    parts.append("</section>")

    parts.append(f'<section id="awards"><h2 class="display">Awards race</h2>{awards(conn, div)}</section>')
    parts.append(f'<section id="players"><h2 class="display">Players</h2>{player_cards(conn, div)}</section>')
    parts.append(f'</main><footer>Last updated {esc(stamp)} UK time · new results appear within about 15 minutes'
                 f'<br>Report results in Discord: <code>@Home 2-1 @Away</code></footer>')
    return "".join(parts)


def build(conn, outdir="docs", site_title="Rebellion League"):
    """Write the static website: index.html plus one page per division."""
    os.makedirs(outdir, exist_ok=True)
    open(os.path.join(outdir, ".nojekyll"), "w").close()
    divs = conn.execute("SELECT * FROM divisions ORDER BY id").fetchall()
    stamp = datetime.now(ZoneInfo("Europe/London")).strftime("%a %d %b, %H:%M")
    for d in divs:
        _write(outdir, f"division-{d['id']}.html",
               page(f"{d['name']} · {site_title}", division_body(conn, d, site_title, len(divs) > 1, stamp)))
    if len(divs) == 1:
        index = page(site_title, division_body(conn, divs[0], site_title, False, stamp))
    else:
        items = "".join(
            f'<a href="division-{d["id"]}.html"><b class="display">{esc(d["name"])}</b><br>'
            f'<span style="color:var(--muted)">{esc(d["season"])} · {len(L.players(conn, d["id"]))} players · '
            f'{esc(d["status"])}</span></a>' for d in divs)
        if not items:
            items = '<div class="panel empty">The season hasn\'t started yet. Check back soon! ⚽</div>'
        index = page(site_title, f'<header class="hero"><div class="crest">⚽</div><h1 class="display">'
                                 f'<span>{esc(site_title)}</span></h1><div class="sub">Choose a division</div></header>'
                                 f'<main><div class="divlist">{items}</div></main>')
    _write(outdir, "index.html", index)


def _write(outdir, name, text):
    with open(os.path.join(outdir, name), "w", encoding="utf-8") as fh:
        fh.write(text)
