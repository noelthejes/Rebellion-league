"""Turns league data into Discord-ready text (no Discord dependency)."""
from __future__ import annotations

import league as L

FORM_EMOJI = {"W": "🟩", "D": "🟨", "L": "🟥"}


def table_text(conn, division_id) -> str:
    div = L.get_division(conn, division_id)
    rows = L.table(conn, division_id)
    n = len(rows)
    lines = [f"{'#':>2}  {'Player':<14}{'P':>3}{'W':>3}{'D':>3}{'L':>3}{'GF':>4}{'GA':>4}{'GD':>5}{'Pts':>5}  Form"]
    for i, r in enumerate(rows, start=1):
        mark = " "
        if div["promote_count"] and i <= div["promote_count"]:
            mark = "↑"
        elif div["relegate_count"] and i > n - div["relegate_count"]:
            mark = "↓"
        lines.append(
            f"{i:>2}{mark} {r.name[:14]:<14}{r.p:>3}{r.w:>3}{r.d:>3}{r.l:>3}"
            f"{r.gf:>4}{r.ga:>4}{r.gd:>+5}{r.pts:>5}  {''.join(r.form[-5:])}")
    title = f"🏆 **{div['name']} · {div['season']}** table"
    legend = []
    if div["promote_count"]:
        legend.append(f"↑ top {div['promote_count']} promotion")
    if div["relegate_count"]:
        legend.append(f"↓ bottom {div['relegate_count']} relegation")
    out = title + "\n```\n" + "\n".join(lines) + "\n```\n"
    legend.append("Form = last 5, newest on the right")
    out += "_" + " · ".join(legend) + "_"
    return out


def fixture_line(f, mention=True) -> str:
    h = f"<@{f['home_discord']}>" if mention else f["home_name"]
    a = f"<@{f['away_discord']}>" if mention else f["away_name"]
    if f["status"] == "confirmed":
        return f"{f['home_name']} **{f['home_goals']}–{f['away_goals']}** {f['away_name']}"
    if f["status"] == "pending":
        return f"{f['home_name']} {f['home_goals']}–{f['away_goals']} {f['away_name']} ⏳ awaiting confirmation"
    if f["status"] == "disputed":
        return f"{f['home_name']} vs {f['away_name']} ⚠️ disputed, admin to decide"
    return f"🏠 {h} vs {a} ✈️"


def matchday_fixtures_text(conn, division_id, matchday, deadline_text=None) -> str:
    div = L.get_division(conn, division_id)
    total = L.total_matchdays(conn, division_id)
    fx = L.fixtures(conn, division_id, matchday)
    lines = [f"📅 **{div['name']} · Matchday {matchday}/{total}**"]
    lines += [fixture_line(f) for f in fx]
    resting = _resting(conn, division_id, fx)
    if resting:
        lines.append(f"😴 Resting: {', '.join(resting)}")
    if deadline_text:
        lines.append(f"\n⏰ Deadline: {deadline_text}")
    lines.append("📝 Report in the results channel like: `@Home 2-1 @Away` "
                 "(or `2-1 @Opponent`, your score first). Your opponent confirms with ✅.")
    return "\n".join(lines)


def _resting(conn, division_id, fx):
    if not fx:
        return []
    playing = {f["home_id"] for f in fx} | {f["away_id"] for f in fx}
    return [p["name"] for p in L.players(conn, division_id) if p["id"] not in playing]


def matchday_results_text(conn, division_id, matchday) -> str:
    div = L.get_division(conn, division_id)
    fx = L.fixtures(conn, division_id, matchday)
    lines = [f"📊 **{div['name']} · Matchday {matchday} results**"]
    lines += [fixture_line(f, mention=False) for f in fx]
    return "\n".join(lines)


def highlights_text(conn, division_id, matchday) -> str:
    """Small talking points to keep the chat lively."""
    rows = L.table(conn, division_id)
    fx = [f for f in L.fixtures(conn, division_id, matchday) if f["status"] == "confirmed"]
    bits = []
    if fx:
        big = max(fx, key=lambda f: (abs(f["home_goals"] - f["away_goals"]),
                                     f["home_goals"] + f["away_goals"]))
        margin = abs(big["home_goals"] - big["away_goals"])
        if margin >= 3:
            winner = big["home_name"] if big["home_goals"] > big["away_goals"] else big["away_name"]
            bits.append(f"💥 Biggest win: {winner} ({big['home_name']} "
                        f"{big['home_goals']}–{big['away_goals']} {big['away_name']})")
        goals = max(fx, key=lambda f: f["home_goals"] + f["away_goals"])
        if goals["home_goals"] + goals["away_goals"] >= 6:
            bits.append(f"🎆 Goal fest: {goals['home_name']} {goals['home_goals']}–"
                        f"{goals['away_goals']} {goals['away_name']}")
    for r in rows:
        kind, n = L.streak(r.form)
        if kind == "W" and n >= 3:
            bits.append(f"🔥 {r.name} has won {n} in a row")
        elif kind == "L" and n >= 3:
            bits.append(f"🥶 {r.name} has lost {n} in a row, can they turn it around?")
    unbeaten = [r for r in rows if r.p >= 5 and r.l == 0]
    for r in unbeaten:
        bits.append(f"🛡️ {r.name} is still unbeaten after {r.p} games")
    if rows and rows[0].p:
        leader = rows[0]
        gap = leader.pts - rows[1].pts if len(rows) > 1 else 0
        bits.append(f"👑 {leader.name} tops the table on {leader.pts} pts"
                    + (f", {gap} clear" if gap else ", level on points with 2nd"))
    if not bits:
        return ""
    return "✨ **Talking points**\n" + "\n".join(bits)


def overdue_text(conn, division_id, up_to_matchday) -> str:
    rows = [f for f in L.fixtures(conn, division_id)
            if f["matchday"] <= up_to_matchday and f["status"] in ("scheduled", "disputed")]
    if not rows:
        return ""
    lines = ["⚠️ **Still to play / sort out**"]
    for f in rows:
        lines.append(f"MD{f['matchday']}: <@{f['home_discord']}> vs <@{f['away_discord']}>"
                     + (" (disputed)" if f["status"] == "disputed" else ""))
    return "\n".join(lines)
