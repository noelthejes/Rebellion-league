"""Writes docs/data.json, which the website reads. All analysis happens in the browser."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import league as L
import vision as V


def build(conn, site_title="Rebellion League") -> dict:
    divisions = []
    for d in conn.execute("SELECT * FROM divisions ORDER BY id").fetchall():
        divisions.append({
            "id": d["id"], "name": d["name"], "season": d["season"], "status": d["status"],
            "promote": d["promote_count"], "relegate": d["relegate_count"],
            "next_matchday": d["next_matchday"], "total_matchdays": L.total_matchdays(conn, d["id"]),
            "post_time": d["post_time"], "matchdays_per_post": d["matchdays_per_post"],
            "auto_register": bool(d["auto_register"]),
        })
    players = [{"id": p["id"], "division_id": p["division_id"], "discord_id": str(p["discord_id"]),
                "name": p["name"], "avatar": p["avatar"]}
               for p in conn.execute("SELECT * FROM players ORDER BY id").fetchall()]
    shots = {}
    for s in conn.execute("SELECT * FROM screenshots ORDER BY id").fetchall():
        shots.setdefault(s["fixture_id"], []).append(s)
    fixtures = []
    for f in conn.execute("SELECT * FROM fixtures ORDER BY division_id, matchday, id").fetchall():
        ss = shots.get(f["id"], [])
        read = [json.loads(s["stats"]) for s in ss if s["status"] == "read" and s["stats"]]
        fixtures.append({
            "id": f["id"], "division_id": f["division_id"], "md": f["matchday"],
            "home": f["home_id"], "away": f["away_id"],
            "hg": f["home_goals"], "ag": f["away_goals"], "status": f["status"], "note": f["note"],
            "reported_at": f["reported_at"], "confirmed_at": f["confirmed_at"],
            "shots": [s["path"] for s in ss if s["path"]],
            "analysis": V.merge(read),
        })
    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "title": site_title, "divisions": divisions, "players": players, "fixtures": fixtures,
    }


def write(conn, path, site_title="Rebellion League"):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(build(conn, site_title), fh, ensure_ascii=False, separators=(",", ":"))
