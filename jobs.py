"""The daily post: recap, talking points, table and today's fixtures.

Returns the messages to send so any front end (GitHub Actions runner or an
always-on bot) can deliver them.
"""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import league as L
import render as R


def deadline_text(div, today: date, tz: ZoneInfo) -> str:
    hh, mm = map(int, div["post_time"].split(":"))
    dl = datetime.combine(today + timedelta(days=div["matchdays_per_post"]),
                          datetime.min.time()).replace(hour=hh, minute=mm, tzinfo=tz)
    ts = int(dl.timestamp())
    return f"<t:{ts}:F> (<t:{ts}:R>)"


def plan_daily_post(conn, div, today: date, tz: ZoneInfo) -> list[str]:
    """Work out today's post for one division and record that it was made."""
    out: list[str] = []
    did = div["id"]
    total = L.total_matchdays(conn, did)
    nxt = div["next_matchday"]
    per = div["matchdays_per_post"]

    if nxt > 1:
        first_new = div["recapped_through"] + 1
        for md in range(first_new, nxt):
            out.append(R.matchday_results_text(conn, did, md))
        if first_new < nxt:
            hl = R.highlights_text(conn, did, nxt - 1)
            if hl:
                out.append(hl)
        od = R.overdue_text(conn, did, nxt - 1)
        if od:
            out.append(od)
        tbl = R.table_text(conn, did)
        site = os.environ.get("SITE_URL")
        if site:
            tbl += f"\n🌐 Full table, stats and fixtures: {site}"
        out.append(tbl)
        conn.execute("UPDATE divisions SET recapped_through = ? WHERE id = ?", (nxt - 1, did))

    if nxt <= total:
        last = min(total, nxt + per - 1)
        for md in range(nxt, last + 1):
            out.append(R.matchday_fixtures_text(conn, did, md, deadline_text(div, today, tz)))
        conn.execute("UPDATE divisions SET next_matchday = ? WHERE id = ?", (last + 1, did))
    elif L.get_division(conn, did)["status"] == "finished":
        top = L.table(conn, did)[0]
        out.append(f"🏆🏆🏆 **{div['name']} · {div['season']} is over! "
                   f"Champion: <@{top.discord_id}> with {top.pts} pts!** 🏆🏆🏆")
        conn.execute("UPDATE divisions SET champion_announced = 1 WHERE id = ?", (did,))
    else:
        out.append("All fixtures are out. Waiting on the last results before we crown a champion.")

    conn.execute("UPDATE divisions SET last_post_date = ? WHERE id = ?", (today.isoformat(), did))
    conn.commit()
    return out


def due_divisions(conn, now: datetime):
    """Divisions whose daily post time has passed today and haven't posted yet."""
    today = now.date().isoformat()
    hhmm = now.strftime("%H:%M")
    rows = conn.execute("SELECT * FROM divisions WHERE status IN ('running', 'finished') "
                        "AND champion_announced = 0").fetchall()
    return [d for d in rows if d["last_post_date"] != today and hhmm >= d["post_time"]]


def split_message(text: str, limit: int = 1900) -> list[str]:
    parts, chunk = [], ""
    for line in text.split("\n"):
        if len(chunk) + len(line) + 1 > limit:
            parts.append(chunk)
            chunk = ""
        chunk += line + "\n"
    if chunk.strip():
        parts.append(chunk)
    return parts
