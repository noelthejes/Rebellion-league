"""League engine: divisions, fixtures, results and tables.

Pure Python + SQLite, no Discord code here, so it can be tested on its own
and reused if the league ever moves platform.
"""
from __future__ import annotations

import random
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS divisions (
    id INTEGER PRIMARY KEY,
    guild_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    season TEXT NOT NULL DEFAULT 'Season 1',
    fixtures_channel_id INTEGER,
    results_channel_id INTEGER,
    post_time TEXT NOT NULL DEFAULT '18:00',      -- HH:MM, league timezone
    matchdays_per_post INTEGER NOT NULL DEFAULT 1,
    promote_count INTEGER NOT NULL DEFAULT 0,      -- top N highlighted green
    relegate_count INTEGER NOT NULL DEFAULT 0,     -- bottom N highlighted red
    status TEXT NOT NULL DEFAULT 'setup',          -- setup | running | finished
    next_matchday INTEGER NOT NULL DEFAULT 1,      -- next matchday to announce
    last_post_date TEXT,                           -- YYYY-MM-DD of last daily post
    recapped_through INTEGER NOT NULL DEFAULT 0,   -- last matchday whose results were posted
    champion_announced INTEGER NOT NULL DEFAULT 0,
    UNIQUE (guild_id, name, season)
);
CREATE TABLE IF NOT EXISTS players (
    id INTEGER PRIMARY KEY,
    division_id INTEGER NOT NULL REFERENCES divisions(id),
    discord_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    team TEXT,
    UNIQUE (division_id, discord_id)
);
CREATE TABLE IF NOT EXISTS fixtures (
    id INTEGER PRIMARY KEY,
    division_id INTEGER NOT NULL REFERENCES divisions(id),
    matchday INTEGER NOT NULL,
    home_id INTEGER NOT NULL REFERENCES players(id),
    away_id INTEGER NOT NULL REFERENCES players(id),
    home_goals INTEGER,
    away_goals INTEGER,
    status TEXT NOT NULL DEFAULT 'scheduled',  -- scheduled | pending | confirmed | disputed
    reported_by INTEGER,                       -- discord id of reporter
    report_message_id INTEGER,                 -- bot message awaiting confirmation
    reported_at TEXT,
    confirmed_at TEXT,
    note TEXT
);
CREATE TABLE IF NOT EXISTS screenshots (
    id INTEGER PRIMARY KEY,
    fixture_id INTEGER NOT NULL REFERENCES fixtures(id),
    path TEXT NOT NULL,                 -- relative to the website folder
    message_id INTEGER,
    uploaded_by INTEGER,
    status TEXT NOT NULL DEFAULT 'new', -- new | read | failed | skipped
    stats TEXT,                         -- JSON, oriented home/away
    error TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


MIGRATIONS = [
    ("players", "avatar", "ALTER TABLE players ADD COLUMN avatar TEXT"),
    ("divisions", "auto_register", "ALTER TABLE divisions ADD COLUMN auto_register INTEGER NOT NULL DEFAULT 0"),
    ("divisions", "tier", "ALTER TABLE divisions ADD COLUMN tier INTEGER"),
]


def migrate(conn):
    """Add columns introduced after the first release to an existing database."""
    for table, col, ddl in MIGRATIONS:
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
        if cols and col not in cols:
            conn.execute(ddl)
    conn.commit()


def meta_get(conn, key, default=None):
    r = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return r["value"] if r else default


def meta_set(conn, key, value):
    conn.execute("INSERT INTO meta (key, value) VALUES (?, ?) "
                 "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))
    conn.commit()

POINTS_WIN, POINTS_DRAW, POINTS_LOSS = 3, 1, 0


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: str = "league.db") -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    migrate(conn)
    return conn


# --------------------------------------------------------------------------
# Divisions and players
# --------------------------------------------------------------------------

def create_division(conn, guild_id, name, season="Season 1", **settings) -> int:
    cols = ["guild_id", "name", "season"] + list(settings)
    vals = [guild_id, name, season] + list(settings.values())
    cur = conn.execute(
        f"INSERT INTO divisions ({', '.join(cols)}) VALUES ({', '.join('?' * len(vals))})",
        vals,
    )
    conn.commit()
    return cur.lastrowid


ALLOWED_SETTINGS = {
    "fixtures_channel_id", "results_channel_id", "post_time", "matchdays_per_post",
    "promote_count", "relegate_count", "season",
}


def update_division(conn, division_id, **settings):
    bad = set(settings) - ALLOWED_SETTINGS
    if bad:
        raise ValueError(f"Unknown setting(s): {', '.join(bad)}")
    if "post_time" in settings and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", settings["post_time"]):
        raise ValueError("post_time must be HH:MM (24h)")
    for k, v in settings.items():
        conn.execute(f"UPDATE divisions SET {k} = ? WHERE id = ?", (v, division_id))
    conn.commit()


def get_division(conn, division_id):
    return conn.execute("SELECT * FROM divisions WHERE id = ?", (division_id,)).fetchone()


def find_division(conn, guild_id, name):
    return conn.execute(
        "SELECT * FROM divisions WHERE guild_id = ? AND lower(name) = lower(?) "
        "ORDER BY id DESC LIMIT 1", (guild_id, name)).fetchone()


def divisions_for_guild(conn, guild_id, include_finished=False):
    q = "SELECT * FROM divisions WHERE guild_id = ?"
    if not include_finished:
        q += " AND status != 'finished'"
    return conn.execute(q + " ORDER BY id", (guild_id,)).fetchall()


def division_for_results_channel(conn, channel_id):
    return conn.execute(
        "SELECT * FROM divisions WHERE results_channel_id = ? AND status = 'running'",
        (channel_id,)).fetchone()


def add_player(conn, division_id, discord_id, name, team=None, avatar=None) -> int:
    div = get_division(conn, division_id)
    if div["status"] != "setup":
        raise ValueError("Players can only be added before the season starts.")
    cur = conn.execute(
        "INSERT INTO players (division_id, discord_id, name, team, avatar) VALUES (?, ?, ?, ?, ?)",
        (division_id, discord_id, name, team, avatar))
    conn.commit()
    return cur.lastrowid


def remove_player(conn, division_id, discord_id):
    div = get_division(conn, division_id)
    if div["status"] != "setup":
        raise ValueError("Players can only be removed before the season starts.")
    conn.execute("DELETE FROM players WHERE division_id = ? AND discord_id = ?",
                 (division_id, discord_id))
    conn.commit()


def players(conn, division_id):
    return conn.execute("SELECT * FROM players WHERE division_id = ? ORDER BY name",
                        (division_id,)).fetchall()


def player_by_discord(conn, division_id, discord_id):
    return conn.execute("SELECT * FROM players WHERE division_id = ? AND discord_id = ?",
                        (division_id, discord_id)).fetchone()


# --------------------------------------------------------------------------
# Fixture generation (circle method, double round robin)
# --------------------------------------------------------------------------

def round_robin(player_ids, double=True, seed=None):
    """Return a list of matchdays, each a list of (home, away) pairs.

    Uses the circle method so everyone plays once per matchday. With an odd
    number of players one player rests each matchday. Home/away alternates so
    nobody gets long runs at home. The second half mirrors the first with
    home and away swapped.
    """
    ids = list(player_ids)
    rng = random.Random(seed)
    rng.shuffle(ids)
    if len(ids) % 2:
        ids.append(None)  # bye
    n = len(ids)
    rounds = []
    for r in range(n - 1):
        pairs = []
        for i in range(n // 2):
            a, b = ids[i], ids[n - 1 - i]
            if a is None or b is None:
                continue
            # alternate orientation to balance home/away
            if (i == 0 and r % 2 == 1) or (i > 0 and i % 2 == 1):
                a, b = b, a
            pairs.append((a, b))
        rounds.append(pairs)
        ids = [ids[0]] + [ids[-1]] + ids[1:-1]
    if double:
        rounds += [[(b, a) for a, b in rnd] for rnd in rounds]
    return rounds


def start_season(conn, division_id, double=True, seed=None) -> int:
    div = get_division(conn, division_id)
    if div["status"] != "setup":
        raise ValueError("Season already started.")
    ps = players(conn, division_id)
    if len(ps) < 2:
        raise ValueError("Need at least 2 players.")
    rounds = round_robin([p["id"] for p in ps], double=double, seed=seed)
    for md, pairs in enumerate(rounds, start=1):
        for h, a in pairs:
            conn.execute(
                "INSERT INTO fixtures (division_id, matchday, home_id, away_id) VALUES (?, ?, ?, ?)",
                (division_id, md, h, a))
    conn.execute("UPDATE divisions SET status = 'running', next_matchday = 1 WHERE id = ?",
                 (division_id,))
    conn.commit()
    return len(rounds)


FIXTURE_SELECT = """
SELECT f.*, h.name AS home_name, h.discord_id AS home_discord,
       a.name AS away_name, a.discord_id AS away_discord
FROM fixtures f
JOIN players h ON h.id = f.home_id
JOIN players a ON a.id = f.away_id
"""


def fixtures(conn, division_id, matchday=None):
    q = FIXTURE_SELECT + " WHERE f.division_id = ?"
    args = [division_id]
    if matchday is not None:
        q += " AND f.matchday = ?"
        args.append(matchday)
    return conn.execute(q + " ORDER BY f.matchday, f.id", args).fetchall()


def fixture(conn, fixture_id):
    return conn.execute(FIXTURE_SELECT + " WHERE f.id = ?", (fixture_id,)).fetchone()


def total_matchdays(conn, division_id) -> int:
    r = conn.execute("SELECT MAX(matchday) FROM fixtures WHERE division_id = ?",
                     (division_id,)).fetchone()
    return r[0] or 0


def player_fixtures(conn, division_id, player_id, open_only=True):
    q = FIXTURE_SELECT + " WHERE f.division_id = ? AND (f.home_id = ? OR f.away_id = ?)"
    if open_only:
        q += " AND f.status != 'confirmed'"
    return conn.execute(q + " ORDER BY f.matchday", (division_id, player_id, player_id)).fetchall()


# --------------------------------------------------------------------------
# Reading results from chat messages
# --------------------------------------------------------------------------

MENTION = r"<@!?(\d+)>"
SCORE = r"(\d{1,2})\s*[-–:x]\s*(\d{1,2})"


@dataclass
class ParsedResult:
    first_discord: int     # player whose score is written first
    second_discord: int
    first_goals: int
    second_goals: int


def parse_result(text: str, author_id: int) -> ParsedResult | None:
    """Read a result out of a chat message.

    Accepted shapes (mentions are Discord @mentions):
      @Home 3-1 @Away
      @Home 3 - 1 @Away (extra words around it are fine)
      3-1 @Opponent        -> author's score first
      3-1 vs @Opponent     -> author's score first
    Returns None if the message does not look like a result.
    """
    mentions = [int(m) for m in re.findall(MENTION, text)]
    score = re.search(SCORE, text)
    if not score:
        return None
    g1, g2 = int(score.group(1)), int(score.group(2))
    # Two distinct mentions: order of appearance decides who scored what.
    distinct = list(dict.fromkeys(mentions))
    if len(distinct) >= 2:
        return ParsedResult(distinct[0], distinct[1], g1, g2)
    if len(distinct) == 1 and distinct[0] != author_id:
        # "3-1 @Opponent": the author is implied, score is author-first,
        # unless the mention sits before the score ("@Opp 1-3 me").
        mention_pos = re.search(MENTION, text).start()
        if mention_pos < score.start():
            return ParsedResult(distinct[0], author_id, g1, g2)
        return ParsedResult(author_id, distinct[0], g1, g2)
    return None


@dataclass
class ReportOutcome:
    ok: bool
    message: str
    fixture_id: int | None = None
    needs_confirmation_from: int | None = None  # discord id


def report_result(conn, division_id, author_discord, parsed: ParsedResult,
                  is_admin=False) -> ReportOutcome:
    p1 = player_by_discord(conn, division_id, parsed.first_discord)
    p2 = player_by_discord(conn, division_id, parsed.second_discord)
    if not p1 or not p2:
        return ReportOutcome(False, "Both players must be in this division.")
    if not is_admin and author_discord not in (parsed.first_discord, parsed.second_discord):
        return ReportOutcome(False, "Only the two players (or an admin) can report this match.")
    # Earliest unconfirmed fixture between the two, either orientation.
    f = conn.execute(
        "SELECT * FROM fixtures WHERE division_id = ? AND status != 'confirmed' AND "
        "((home_id = ? AND away_id = ?) OR (home_id = ? AND away_id = ?)) "
        "ORDER BY matchday LIMIT 1",
        (division_id, p1["id"], p2["id"], p2["id"], p1["id"])).fetchone()
    if not f:
        return ReportOutcome(False, f"No open fixture between {p1['name']} and {p2['name']}.")
    if f["home_id"] == p1["id"]:
        hg, ag = parsed.first_goals, parsed.second_goals
    else:
        hg, ag = parsed.second_goals, parsed.first_goals
    if is_admin:
        _confirm(conn, f["id"], hg, ag, author_discord, note="admin")
        return ReportOutcome(True, "confirmed", f["id"])
    opponent = parsed.second_discord if author_discord == parsed.first_discord else parsed.first_discord
    conn.execute(
        "UPDATE fixtures SET home_goals = ?, away_goals = ?, status = 'pending', "
        "reported_by = ?, reported_at = ? WHERE id = ?",
        (hg, ag, author_discord, now_iso(), f["id"]))
    conn.commit()
    return ReportOutcome(True, "pending", f["id"], needs_confirmation_from=opponent)


def _confirm(conn, fixture_id, hg, ag, by, note=None):
    conn.execute(
        "UPDATE fixtures SET home_goals = ?, away_goals = ?, status = 'confirmed', "
        "reported_by = COALESCE(reported_by, ?), confirmed_at = ?, note = ? WHERE id = ?",
        (hg, ag, by, now_iso(), note, fixture_id))
    conn.commit()
    _maybe_finish(conn, fixture_id)


def confirm_fixture(conn, fixture_id, by_discord, note=None):
    f = fixture(conn, fixture_id)
    _confirm(conn, fixture_id, f["home_goals"], f["away_goals"], by_discord, note)


def dispute_fixture(conn, fixture_id):
    conn.execute("UPDATE fixtures SET status = 'disputed' WHERE id = ?", (fixture_id,))
    conn.commit()


def set_report_message(conn, fixture_id, message_id):
    conn.execute("UPDATE fixtures SET report_message_id = ? WHERE id = ?", (message_id, fixture_id))
    conn.commit()


def fixture_by_report_message(conn, message_id):
    row = conn.execute("SELECT id FROM fixtures WHERE report_message_id = ?", (message_id,)).fetchone()
    return fixture(conn, row["id"]) if row else None


def admin_set_result(conn, fixture_id, hg, ag, by, note="admin"):
    _confirm(conn, fixture_id, hg, ag, by, note)


def reset_fixture(conn, fixture_id):
    conn.execute(
        "UPDATE fixtures SET home_goals = NULL, away_goals = NULL, status = 'scheduled', "
        "reported_by = NULL, report_message_id = NULL, reported_at = NULL, "
        "confirmed_at = NULL, note = NULL WHERE id = ?", (fixture_id,))
    conn.execute("UPDATE divisions SET status = 'running' WHERE id = "
                 "(SELECT division_id FROM fixtures WHERE id = ?) AND status = 'finished'",
                 (fixture_id,))
    conn.commit()


def auto_confirm_stale(conn, older_than_hours=24) -> list[int]:
    """Confirm pending results nobody disputed in time. Returns fixture ids."""
    rows = conn.execute(
        "SELECT id, reported_at FROM fixtures WHERE status = 'pending'").fetchall()
    done = []
    now = datetime.now(timezone.utc)
    for r in rows:
        age = now - datetime.fromisoformat(r["reported_at"])
        if age.total_seconds() >= older_than_hours * 3600:
            confirm_fixture(conn, r["id"], by_discord=None, note="auto-confirmed")
            done.append(r["id"])
    return done


def _maybe_finish(conn, fixture_id):
    div_id = conn.execute("SELECT division_id FROM fixtures WHERE id = ?", (fixture_id,)).fetchone()[0]
    open_count = conn.execute(
        "SELECT COUNT(*) FROM fixtures WHERE division_id = ? AND status != 'confirmed'",
        (div_id,)).fetchone()[0]
    if open_count == 0:
        conn.execute("UPDATE divisions SET status = 'finished' WHERE id = ?", (div_id,))
        conn.commit()


# --------------------------------------------------------------------------
# Table, form and streaks
# --------------------------------------------------------------------------

@dataclass
class Row:
    player_id: int
    name: str
    discord_id: int
    p: int = 0
    w: int = 0
    d: int = 0
    l: int = 0
    gf: int = 0
    ga: int = 0
    form: list = field(default_factory=list)  # oldest -> newest, 'W'/'D'/'L'

    @property
    def gd(self):
        return self.gf - self.ga

    @property
    def pts(self):
        return self.w * POINTS_WIN + self.d * POINTS_DRAW + self.l * POINTS_LOSS


def table(conn, division_id, up_to_matchday=None) -> list[Row]:
    rows = {p["id"]: Row(p["id"], p["name"], p["discord_id"]) for p in players(conn, division_id)}
    q = "SELECT * FROM fixtures WHERE division_id = ? AND status = 'confirmed'"
    args = [division_id]
    if up_to_matchday is not None:
        q += " AND matchday <= ?"
        args.append(up_to_matchday)
    played = conn.execute(q + " ORDER BY matchday, confirmed_at, id", args).fetchall()
    for f in played:
        h, a = rows[f["home_id"]], rows[f["away_id"]]
        hg, ag = f["home_goals"], f["away_goals"]
        for me, gf, ga in ((h, hg, ag), (a, ag, hg)):
            me.p += 1
            me.gf += gf
            me.ga += ga
            if gf > ga:
                me.w += 1; me.form.append("W")
            elif gf == ga:
                me.d += 1; me.form.append("D")
            else:
                me.l += 1; me.form.append("L")
    # Tiebreak (guess, confirm with Noel): points, goal difference, goals for, name
    return sorted(rows.values(), key=lambda r: (-r.pts, -r.gd, -r.gf, r.name.lower()))


def streak(form: list[str]):
    """Return (kind, length) of the current run, e.g. ('W', 4)."""
    if not form:
        return None, 0
    last = form[-1]
    n = 0
    for x in reversed(form):
        if x != last:
            break
        n += 1
    return last, n


def unbeaten_run(form):
    n = 0
    for x in reversed(form):
        if x == "L":
            break
        n += 1
    return n


# --------------------------------------------------------------------------
# Screenshots and match stats
# --------------------------------------------------------------------------

def add_screenshot(conn, fixture_id, path, message_id=None, uploaded_by=None) -> int:
    cur = conn.execute(
        "INSERT INTO screenshots (fixture_id, path, message_id, uploaded_by, created_at) VALUES (?, ?, ?, ?, ?)",
        (fixture_id, path, message_id, uploaded_by, now_iso()))
    conn.commit()
    return cur.lastrowid


def screenshots_for(conn, fixture_id):
    return conn.execute("SELECT * FROM screenshots WHERE fixture_id = ? ORDER BY id", (fixture_id,)).fetchall()


def recent_fixture_for_player(conn, division_id, discord_id, hours=48):
    """The latest reported fixture of this player, for a screenshot sent on its own."""
    p = player_by_discord(conn, division_id, discord_id)
    if not p:
        return None
    rows = conn.execute(
        "SELECT * FROM fixtures WHERE division_id = ? AND (home_id = ? OR away_id = ?) "
        "AND status IN ('pending', 'confirmed', 'disputed') AND reported_at IS NOT NULL "
        "ORDER BY reported_at DESC LIMIT 1", (division_id, p["id"], p["id"])).fetchall()
    if not rows:
        return None
    age = datetime.now(timezone.utc) - datetime.fromisoformat(rows[0]["reported_at"])
    return rows[0] if age.total_seconds() <= hours * 3600 else None


def update_player_profile(conn, discord_id, name=None, avatar=None):
    if name:
        conn.execute("UPDATE players SET name = ? WHERE discord_id = ?", (name, discord_id))
    if avatar is not None:
        conn.execute("UPDATE players SET avatar = ? WHERE discord_id = ?", (avatar, discord_id))
    conn.commit()
