import os
import sys
from collections import Counter
from itertools import combinations

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import league as L  # noqa: E402
import render as R  # noqa: E402


def new_div(n=12):
    conn = L.connect(":memory:")
    d = L.create_division(conn, 1, "2nd Division", promote_count=10)
    for i in range(n):
        L.add_player(conn, d, 1000 + i, f"Player{i}")
    return conn, d


def test_double_round_robin_12():
    rounds = L.round_robin(range(12), double=True, seed=1)
    assert len(rounds) == 22
    for rnd in rounds:
        assert len(rnd) == 6
        flat = [p for m in rnd for p in m]
        assert len(set(flat)) == 12  # everyone plays once per matchday
    pairs = Counter((h, a) for rnd in rounds for h, a in rnd)
    for a, b in combinations(range(12), 2):
        assert pairs[(a, b)] == 1 and pairs[(b, a)] == 1  # home and away once each
    homes = Counter(h for rnd in rounds for h, _ in rnd)
    assert all(v == 11 for v in homes.values())


def test_odd_players_get_a_rest():
    rounds = L.round_robin(range(11), double=False, seed=2)
    assert len(rounds) == 11
    assert all(len(r) == 5 for r in rounds)


def test_parse_result_shapes():
    me, opp = 1, 2
    p = L.parse_result("<@1> 3-1 <@2>", me)
    assert (p.first_discord, p.second_discord, p.first_goals, p.second_goals) == (1, 2, 3, 1)
    p = L.parse_result("gg <@2> 0 : 2 <@1> close one", me)
    assert (p.first_discord, p.second_discord, p.first_goals, p.second_goals) == (2, 1, 0, 2)
    p = L.parse_result("won 4-2 vs <@!2>", me)
    assert (p.first_discord, p.second_discord, p.first_goals, p.second_goals) == (1, 2, 4, 2)
    p = L.parse_result("<@2> 1-3", me)  # mention before score: their score first
    assert (p.first_discord, p.second_discord, p.first_goals, p.second_goals) == (2, 1, 1, 3)
    assert L.parse_result("anyone free at 9?", me) is None
    assert L.parse_result("<@2> you ready?", me) is None


def test_report_confirm_and_table():
    conn, d = new_div(4)
    L.start_season(conn, d, seed=3)
    f = L.fixtures(conn, d, 1)[0]
    home, away = f["home_discord"], f["away_discord"]
    # away player reports with their own score first
    out = L.report_result(conn, d, away, L.parse_result(f"2-5 <@{home}>", away))
    assert out.ok and out.needs_confirmation_from == home
    f2 = L.fixture(conn, out.fixture_id)
    assert (f2["home_goals"], f2["away_goals"], f2["status"]) == (5, 2, "pending")
    assert L.table(conn, d)[0].p == 0  # pending results don't count yet
    L.confirm_fixture(conn, out.fixture_id, home)
    t = L.table(conn, d)
    assert t[0].discord_id == home and t[0].pts == 3 and t[0].gd == 3
    assert t[-1].discord_id == away and t[-1].form == ["L"]


def test_outsider_cannot_report():
    conn, d = new_div(4)
    L.start_season(conn, d, seed=3)
    f = L.fixtures(conn, d, 1)[0]
    p = L.parse_result(f"<@{f['home_discord']}> 1-0 <@{f['away_discord']}>", 999)
    assert not L.report_result(conn, d, 999, p).ok
    assert L.report_result(conn, d, 999, p, is_admin=True).ok


def test_full_simulated_season_finishes():
    import random
    conn, d = new_div(12)
    n = L.start_season(conn, d, seed=4)
    rng = random.Random(5)
    for md in range(1, n + 1):
        for f in L.fixtures(conn, d, md):
            L.admin_set_result(conn, f["id"], rng.randint(0, 5), rng.randint(0, 5), 1)
    assert L.get_division(conn, d)["status"] == "finished"
    t = L.table(conn, d)
    assert all(r.p == 22 for r in t)
    assert sum(r.gf for r in t) == sum(r.ga for r in t)
    text = R.table_text(conn, d)
    assert "↑" in text and len(text) < 2000
    assert R.matchday_fixtures_text(conn, d, 1)


def test_two_divisions_independent():
    conn = L.connect(":memory:")
    d1 = L.create_division(conn, 1, "1st Division", results_channel_id=10)
    d2 = L.create_division(conn, 1, "2nd Division", results_channel_id=20)
    for i in range(10):
        L.add_player(conn, d1, 100 + i, f"A{i}")
    for i in range(12):
        L.add_player(conn, d2, 200 + i, f"B{i}")
    L.start_season(conn, d1)
    L.start_season(conn, d2)
    assert L.total_matchdays(conn, d1) == 18 and L.total_matchdays(conn, d2) == 22
    assert L.division_for_results_channel(conn, 20)["id"] == d2
    # a 1st-division pair can't report in the 2nd division
    p = L.parse_result("<@100> 1-0 <@101>", 100)
    assert not L.report_result(conn, d2, 100, p).ok


def test_auto_confirm():
    conn, d = new_div(4)
    L.start_season(conn, d)
    f = L.fixtures(conn, d, 1)[0]
    L.report_result(conn, d, f["home_discord"],
                    L.parse_result(f"1-1 <@{f['away_discord']}>", f["home_discord"]))
    assert L.auto_confirm_stale(conn, older_than_hours=24) == []
    assert L.auto_confirm_stale(conn, older_than_hours=0) == [f["id"]]
