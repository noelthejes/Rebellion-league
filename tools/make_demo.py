"""Builds docs/demo-data.json: a made-up half-played season for previewing the site (?demo)."""
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import export as X  # noqa: E402
import league as L  # noqa: E402

NAMES = ["Rebel_Noel", "ArjunFC", "SamTheWall", "Rahul10", "JibinJ", "AlexNine", "VishnuV", "TomCat",
         "AbhiStorm", "KevinK", "AjayX", "BenGoal", "AkhilA7", "Midhun", "JerinJ", "BasilB",
         "NikhilN", "Sree", "AnandFC", "Rohit_R"]
FOOTBALLERS = ["Mbappé", "Haaland", "Vinícius Jr", "Kane", "Salah", "Bellingham", "Messi", "Ronaldo",
               "Lewandowski", "Osimhen", "Rodrygo", "Saka", "Musiala", "Neymar", "Lautaro"]


def main(out="docs/demo-data.json", played_mds=13):
    rng = random.Random(7)
    conn = L.connect(":memory:")
    d = L.create_division(conn, 1, "2nd Division", promote_count=12)
    for i, n in enumerate(NAMES):
        L.add_player(conn, d, 9000 + i, n)
    L.start_season(conn, d, seed=11)
    skill = {p["id"]: rng.uniform(0.6, 1.6) for p in L.players(conn, d)}
    squads = {p["id"]: rng.sample(FOOTBALLERS, 4) for p in L.players(conn, d)}
    for md in range(1, played_mds + 1):
        for f in L.fixtures(conn, d, md):
            hs, as_ = skill[f["home_id"]] * 1.1, skill[f["away_id"]]
            hg = min(7, int(rng.expovariate(1 / (2.0 * hs / as_ ** .5))))
            ag = min(7, int(rng.expovariate(1 / (1.8 * as_ / hs ** .5))))
            if md == played_mds and rng.random() < .3:
                L.report_result(conn, d, f["home_discord"], L.ParsedResult(f["home_discord"], f["away_discord"], hg, ag))
                continue
            L.admin_set_result(conn, f["id"], hg, ag, 1)
            if rng.random() < .8:
                ph = max(28, min(72, int(50 + 12 * (hs - as_) + rng.gauss(0, 6))))
                sh, sa = hg + rng.randint(3, 12), ag + rng.randint(2, 10)
                pas_h, pas_a = int(ph * 2.6 + rng.randint(-15, 15)), int((100 - ph) * 2.6 + rng.randint(-15, 15))
                stats = {"possession": [ph, 100 - ph], "shots": [sh, sa],
                         "shots_on_target": [hg + rng.randint(0, max(0, sh - hg) // 2), ag + rng.randint(0, max(0, sa - ag) // 2)],
                         "passes": [pas_h, pas_a], "successful_passes": [int(pas_h * rng.uniform(.74, .9)), int(pas_a * rng.uniform(.72, .9))],
                         "tackles": [rng.randint(5, 20), rng.randint(5, 20)], "saves": [rng.randint(0, 6), rng.randint(0, 6)],
                         "fouls": [rng.randint(0, 8), rng.randint(0, 8)], "corners": [rng.randint(0, 9), rng.randint(0, 9)],
                         "offsides": [rng.randint(0, 3), rng.randint(0, 3)], "interceptions": [rng.randint(3, 15), rng.randint(3, 15)]}
                scorers = sorted([{"side": "home", "player": rng.choice(squads[f["home_id"]]), "minute": rng.randint(2, 90)} for _ in range(hg)]
                                 + [{"side": "away", "player": rng.choice(squads[f["away_id"]]), "minute": rng.randint(2, 90)} for _ in range(ag)],
                                 key=lambda s: s["minute"])
                a = {"home_team": "", "away_team": "", "home_user": "", "away_user": "", "screen_score": [hg, ag],
                     "score_matches": True, "penalties": None, "stats": stats, "scorers": scorers,
                     "potm": (scorers[0]["player"] if scorers else rng.choice(squads[f["home_id"]]))}
                sid = L.add_screenshot(conn, f["id"], "")
                conn.execute("UPDATE screenshots SET status='read', stats=? WHERE id=?", (json.dumps(a), sid))
    conn.execute("UPDATE divisions SET next_matchday = ? WHERE id = ?", (played_mds + 1, d))
    conn.commit()
    data = X.build(conn, "Rebellion Tour")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main(*sys.argv[1:2])
