"""End-to-end: drive Runner with a fake Discord through setup and a full season."""
import os
import random
import sys
import tempfile
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import league as L  # noqa: E402
import run as RUN  # noqa: E402
import site_builder as S  # noqa: E402

TZ = ZoneInfo("Europe/London")
ADMIN, FIX, RES, GUILD, NOEL = 900, 901, 902, 1, 42
PLAYERS = list(range(100, 112))


class FakeDiscord:
    def __init__(self):
        self.next_id = 1000
        self.channels_msgs = {ADMIN: [], FIX: [], RES: []}
        self.reactions = {}  # (msg_id, emoji) -> [user ids]

    def _id(self):
        self.next_id += 1
        return str(self.next_id)

    def guilds(self):
        return [{"id": str(GUILD)}]

    def channels(self, gid):
        return [{"id": str(ADMIN), "name": "league-admin", "type": 0},
                {"id": str(FIX), "name": "fixtures", "type": 0},
                {"id": str(RES), "name": "results", "type": 0}]

    def post(self, ch, author, content, mentions=()):
        m = {"id": self._id(), "content": content, "author": {"id": str(author), "username": f"u{author}"},
             "mentions": [{"id": str(u), "username": f"user{u}", "global_name": f"Player{u}"} for u in mentions]}
        self.channels_msgs[int(ch)].append(m)
        return m

    def messages_after(self, ch, after):
        return [m for m in self.channels_msgs[int(ch)] if int(m["id"]) > int(after)]

    def latest_message_id(self, ch):
        msgs = self.channels_msgs[int(ch)]
        return int(msgs[-1]["id"]) if msgs else 0

    def reaction_users(self, ch, mid, emoji):
        return self.reactions.get((int(mid), emoji), [])

    def send(self, ch, content, reply_to=None):
        assert len(content) <= 2000
        m = {"id": self._id(), "content": content, "author": {"id": "1", "username": "bot", "bot": True},
             "mentions": []}
        self.channels_msgs[int(ch)].append(m)
        return m

    def react(self, ch, mid, emoji):
        pass

    def bot_texts(self, ch):
        return [m["content"] for m in self.channels_msgs[int(ch)] if m["author"].get("bot")]


def mention(u):
    return f"<@{u}>"


def test_full_flow():
    conn = L.connect(":memory:")
    api = FakeDiscord()
    t0 = datetime(2026, 12, 8, 9, 0, tzinfo=TZ)

    def tick(when):
        RUN.Runner(conn, api, TZ, now=when).run()

    tick(t0)  # discovers #league-admin
    assert "League bot connected" in api.bot_texts(ADMIN)[0]

    api.post(ADMIN, NOEL, "!create 2nd Division <#901> <#902> 18:00")
    api.post(ADMIN, NOEL, "!add " + " ".join(mention(u) for u in PLAYERS), mentions=PLAYERS)
    api.post(ADMIN, NOEL, "!set promote 10")
    api.post(ADMIN, NOEL, "!start")
    tick(t0 + timedelta(minutes=15))
    admin_out = "\n".join(api.bot_texts(ADMIN))
    assert "Created **2nd Division**" in admin_out
    assert "now has 12 players" in admin_out
    assert "started with 22 matchdays" in admin_out
    assert any("Matchday 1/22" in t for t in api.bot_texts(FIX))

    # a player reports, opponent confirms
    f = L.fixtures(conn, 1, 1)[0]
    h, a = f["home_discord"], f["away_discord"]
    api.post(RES, a, f"1-3 {mention(h)} gg")  # away player, own score first
    tick(t0 + timedelta(minutes=30))
    report = [m for m in api.channels_msgs[RES] if m["author"].get("bot")][-1]
    assert "3–1" in report["content"]
    api.reactions[(int(report["id"]), "✅")] = [h]
    tick(t0 + timedelta(minutes=45))
    assert L.fixture(conn, f["id"])["status"] == "confirmed"
    assert L.table(conn, 1)[0].discord_id == h

    # a dispute goes to admins, admin settles it
    f2 = L.fixtures(conn, 1, 1)[1]
    api.post(RES, f2["home_discord"], f"{mention(f2['home_discord'])} 5-0 {mention(f2['away_discord'])}")
    tick(t0 + timedelta(minutes=60))
    rep2 = [m for m in api.channels_msgs[RES] if m["author"].get("bot")][-1]
    api.reactions[(int(rep2["id"]), "❌")] = [f2["away_discord"]]
    tick(t0 + timedelta(minutes=75))
    assert L.fixture(conn, f2["id"])["status"] == "disputed"
    assert "Dispute" in api.bot_texts(ADMIN)[-1]
    api.post(ADMIN, NOEL, f"!result {mention(f2['home_discord'])} 2-2 {mention(f2['away_discord'])}",
             mentions=[f2["home_discord"], f2["away_discord"]])
    tick(t0 + timedelta(minutes=90))
    assert L.fixture(conn, f2["id"])["status"] == "confirmed"

    # outsider gets told off, random chat is ignored
    api.post(RES, 555, f"{mention(h)} 9-0 {mention(a)}")
    api.post(RES, h, "anyone on at 8?")
    tick(t0 + timedelta(minutes=105))
    assert "Only the two players" in api.bot_texts(RES)[-1] or "Both players" in api.bot_texts(RES)[-1]

    # play out the season: admin enters the rest, a tick each evening
    rng = random.Random(3)
    day = t0.replace(hour=18, minute=5)
    for i in range(24):
        for f in L.fixtures(conn, 1):
            if f["status"] != "confirmed" and f["matchday"] < L.get_division(conn, 1)["next_matchday"]:
                L.admin_set_result(conn, f["id"], rng.randint(0, 4), rng.randint(0, 4), NOEL)
        tick(day + timedelta(days=i))
    fix_out = "\n".join(api.bot_texts(FIX))
    assert "Matchday 22/22" in fix_out and "Champion" in fix_out
    for md in range(1, 23):
        assert fix_out.count(f"Matchday {md} results**") == 1
    # no double posting on the same day
    n = len(api.bot_texts(FIX))
    tick(day + timedelta(days=23, minutes=30))
    assert len(api.bot_texts(FIX)) == n

    out = tempfile.mkdtemp()
    S.build(conn, out)
    html = open(os.path.join(out, "index.html")).read()
    assert "Standings" in html and "Golden Boot" in html
    if os.environ.get("DUMP"):
        open(os.environ["DUMP"], "w").write(html)


def test_admin_help_and_errors():
    conn = L.connect(":memory:")
    api = FakeDiscord()
    now = datetime(2026, 12, 8, 9, 0, tzinfo=TZ)
    RUN.Runner(conn, api, TZ, now=now).run()
    api.post(ADMIN, NOEL, "!help")
    api.post(ADMIN, NOEL, "!start")
    api.post(ADMIN, NOEL, "!bogus")
    RUN.Runner(conn, api, TZ, now=now).run()
    t = api.bot_texts(ADMIN)
    assert "admin commands" in t[1] and "No division yet" in t[2] and "Type `!help`" in t[3]
