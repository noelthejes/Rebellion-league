"""One pass of the league robot. GitHub Actions runs this every ~15 minutes.

Each pass:
  1. reads admin commands from the #league-admin channel
  2. reads new results from each division's results channel
  3. checks ✅ / ❌ reactions on reported results
  4. auto-confirms results nobody disputed in time
  5. makes the daily post when its time has passed
  6. rebuilds the league website in docs/
"""
from __future__ import annotations

import logging
import os
import re
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import json

import export as X
import jobs as J
import league as L
import render as R
import vision as V

log = logging.getLogger("league")

CONFIRM, DISPUTE = "✅", "❌"
CHANNEL = re.compile(r"<#(\d+)>")
USER = re.compile(r"<@!?(\d+)>")
TIME = re.compile(r"\b([01]\d|2[0-3]):([0-5]\d)\b")

HELP = """**League admin commands** (type them here in #league-admin)
`!create 2nd Division #fixtures #results 18:00` new division (time optional, UK time)
`!add 2nd Division @player1 @player2 …` add players (before the season starts)
`!remove 2nd Division @player` remove a player (before the season starts)
`!start 2nd Division` make the fixtures and post matchday 1 straight away
`!set 2nd Division time 19:30` change the daily post time
`!set 2nd Division promote 10` / `relegate 2` / `perday 2` / `season Season 2`
`!result @home 3-1 @away` enter or fix a result (add `md 5` to correct an older one)
`!forfeit @winner @loser` 3-0 to the winner
`!postnow 2nd Division` do today's post right now
`!autoregister 2nd Division on` everyone who joins the server is added automatically (before kick-off)
`!sync` add new server members now (needs Server Members Intent)
`!status` what's set up
You can leave out the division name while there's only one division."""


def display_name(user: dict) -> str:
    member = user.get("member") or {}
    return member.get("nick") or user.get("global_name") or user["username"]


def avatar_url(user: dict) -> str | None:
    h = user.get("avatar")
    if not h:
        return None
    ext = "gif" if str(h).startswith("a_") else "png"
    return f"https://cdn.discordapp.com/avatars/{user['id']}/{h}.{ext}?size=128"


IMAGE_EXT = {"image/png": "png", "image/jpeg": "jpg", "image/jpg": "jpg", "image/webp": "webp"}


def images_in(message: dict):
    out = []
    for a in message.get("attachments", []):
        ct = (a.get("content_type") or "").split(";")[0]
        if ct in IMAGE_EXT:
            out.append((a["url"], ct))
    return out


class Runner:
    def __init__(self, conn, api, tz: ZoneInfo, now: datetime | None = None,
                 auto_confirm_hours: float = 24, site_dir: str = "docs", downloader=None, vision=None):
        self.conn, self.api, self.tz = conn, api, tz
        self.now = now or datetime.now(tz)
        self.auto_hours = auto_confirm_hours
        self.site_dir = site_dir
        if downloader is None:
            from discord_rest import download as downloader
        self.download = downloader
        self.vision = vision if vision is not None else (V.read_screenshot if V.enabled() else None)

    # ------------------------------------------------------------------
    def find_admin_channel(self):
        cid = os.environ.get("ADMIN_CHANNEL_ID") or L.meta_get(self.conn, "admin_channel_id")
        gid = L.meta_get(self.conn, "guild_id")
        if cid and gid:
            return int(cid), int(gid)
        for g in self.api.guilds():
            for ch in self.api.channels(g["id"]):
                if ch.get("type") == 0 and ch["name"] == "league-admin":
                    L.meta_set(self.conn, "admin_channel_id", ch["id"])
                    L.meta_set(self.conn, "guild_id", g["id"])
                    # start reading from now, ignore older chat
                    L.meta_set(self.conn, f"cursor:{ch['id']}", self.api.latest_message_id(ch["id"]))
                    self.api.send(ch["id"], "👋 League bot connected. Type `!help` to see what I can do. "
                                            "I check messages every 15 minutes or so.")
                    return int(ch["id"]), int(g["id"])
        log.warning("No #league-admin channel found yet")
        return None, None

    def new_messages(self, channel_id):
        key = f"cursor:{channel_id}"
        cursor = L.meta_get(self.conn, key)
        if cursor is None:
            L.meta_set(self.conn, key, self.api.latest_message_id(channel_id))
            return []
        msgs = [m for m in self.api.messages_after(channel_id, cursor)]
        if msgs:
            L.meta_set(self.conn, key, msgs[-1]["id"])
        return [m for m in msgs if not m["author"].get("bot")]

    # ------------------------------------------------------------------
    def run(self):
        admin_ch, guild_id = self.find_admin_channel()
        if admin_ch:
            for m in self.new_messages(admin_ch):
                if m["content"].strip().startswith("!"):
                    try:
                        reply = self.admin_command(m, guild_id)
                    except Exception as e:  # tell the admin instead of crashing the run
                        log.exception("command failed")
                        reply = f"⚠️ {e}"
                    for part in J.split_message(reply):
                        self.api.send(admin_ch, part, reply_to=m["id"])
        if guild_id:
            self.sync_members(guild_id)
        for div in self.conn.execute("SELECT * FROM divisions WHERE status = 'running'").fetchall():
            if div["results_channel_id"]:
                self.read_results(div)
        self.check_reactions()
        self.read_screenshots()
        for fid in L.auto_confirm_stale(self.conn, self.auto_hours):
            f = L.fixture(self.conn, fid)
            div = L.get_division(self.conn, f["division_id"])
            self.api.send(div["results_channel_id"],
                          f"✅ Auto-confirmed (no dispute in {self.auto_hours:g}h): {R.fixture_line(f, False)}")
        for div in J.due_divisions(self.conn, self.now):
            self.daily_post(div)

    def daily_post(self, div):
        for text in J.plan_daily_post(self.conn, div, self.now.date(), self.tz):
            for part in J.split_message(text):
                self.api.send(div["fixtures_channel_id"], part)

    # ------------------------------------------------------------------
    def read_results(self, div):
        ch = div["results_channel_id"]
        for m in self.new_messages(ch):
            author = int(m["author"]["id"])
            L.update_player_profile(self.conn, author, avatar=avatar_url(m["author"]))
            images = images_in(m)
            parsed = L.parse_result(m["content"], author)
            if not parsed:
                if images:  # a screenshot on its own: attach it to the player's latest match
                    f = L.recent_fixture_for_player(self.conn, div["id"], author)
                    if f:
                        self.save_images(f["id"], images, m)
                        self.api.react(ch, m["id"], "📸")
                continue
            out = L.report_result(self.conn, div["id"], author, parsed)
            if not out.ok:
                self.api.send(ch, f"🤔 {out.message}", reply_to=m["id"])
                continue
            if images:
                self.save_images(out.fixture_id, images, m)
            f = L.fixture(self.conn, out.fixture_id)
            msg = self.api.send(
                ch,
                f"📥 MD{f['matchday']}: **{f['home_name']} {f['home_goals']}–{f['away_goals']} {f['away_name']}**\n"
                f"<@{out.needs_confirmation_from}> tap {CONFIRM} to confirm or {DISPUTE} if it's wrong. "
                f"No answer in {self.auto_hours:g}h = confirmed.",
                reply_to=m["id"])
            L.set_report_message(self.conn, f["id"], int(msg["id"]))
            self.api.react(ch, msg["id"], CONFIRM)
            self.api.react(ch, msg["id"], DISPUTE)

    def save_images(self, fixture_id, images, message):
        os.makedirs(os.path.join(self.site_dir, "shots"), exist_ok=True)
        for url, ct in images[:4]:
            try:
                data = self.download(url)
            except Exception as e:
                log.warning("Could not download screenshot: %s", e)
                continue
            sid = L.add_screenshot(self.conn, fixture_id, "", int(message["id"]), int(message["author"]["id"]))
            rel = f"shots/m{fixture_id}-{sid}.{IMAGE_EXT[ct]}"
            with open(os.path.join(self.site_dir, rel), "wb") as fh:
                fh.write(data)
            self.conn.execute("UPDATE screenshots SET path = ? WHERE id = ?", (rel, sid))
            self.conn.commit()

    def read_screenshots(self, limit=12):
        """Ask the AI to read stats off new screenshots."""
        if not self.vision:
            return
        rows = self.conn.execute(
            "SELECT s.*, f.home_goals, f.away_goals, f.status AS fstatus FROM screenshots s "
            "JOIN fixtures f ON f.id = s.fixture_id WHERE s.status = 'new' AND s.path != '' "
            "ORDER BY s.id LIMIT ?", (limit,)).fetchall()
        for r in rows:
            if r["home_goals"] is None:
                continue
            path = os.path.join(self.site_dir, r["path"])
            try:
                data = open(path, "rb").read()
                ext = r["path"].rsplit(".", 1)[-1]
                mime = {"jpg": "image/jpeg", "webp": "image/webp"}.get(ext, "image/png")
                stats = V.orient(self.vision(data, mime), r["home_goals"], r["away_goals"])
            except V.VisionError as e:
                if "429" in str(e):  # free-tier limit: try again next run
                    log.warning("Gemini rate limit, will retry later")
                    return
                self.conn.execute("UPDATE screenshots SET status = 'failed', error = ? WHERE id = ?",
                                  (str(e)[:300], r["id"]))
                self.conn.commit()
                continue
            except FileNotFoundError:
                self.conn.execute("UPDATE screenshots SET status = 'failed', error = 'file missing' WHERE id = ?",
                                  (r["id"],))
                self.conn.commit()
                continue
            self.conn.execute("UPDATE screenshots SET status = 'read', stats = ? WHERE id = ?",
                              (json.dumps(stats), r["id"]))
            self.conn.commit()
            if not stats["score_matches"] and stats["screen_score"][0] is not None:
                f = L.fixture(self.conn, r["fixture_id"])
                admin = L.meta_get(self.conn, "admin_channel_id")
                if admin:
                    self.api.send(admin, f"🔎 Check MD{f['matchday']} {f['home_name']} vs {f['away_name']}: "
                                         f"recorded {f['home_goals']}–{f['away_goals']} but the screenshot looks like "
                                         f"{stats['screen_score'][0]}–{stats['screen_score'][1]}.")

    def sync_members(self, guild_id, force=False):
        divs = self.conn.execute("SELECT * FROM divisions WHERE status = 'setup' AND auto_register = 1 "
                                 "AND guild_id = ?", (guild_id,)).fetchall()
        if not divs and not force:
            return None
        try:
            members = self.api.guild_members(guild_id)
        except Exception as e:
            log.warning("Member list unavailable: %s", e)
            if not L.meta_get(self.conn, "warned_members_intent"):
                L.meta_set(self.conn, "warned_members_intent", 1)
                admin = L.meta_get(self.conn, "admin_channel_id")
                if admin:
                    self.api.send(admin, "⚠️ I can't see the member list yet. In the Discord Developer Portal → "
                                         "Bot, switch on **Server Members Intent** and save.")
            return None
        added = []
        for d in divs:
            for mem in members:
                u = mem["user"]
                if u.get("bot"):
                    continue
                uid = int(u["id"])
                user = dict(u, member=mem)
                if not L.player_by_discord(self.conn, d["id"], uid):
                    L.add_player(self.conn, d["id"], uid, display_name(user), avatar=avatar_url(u))
                    added.append((d, uid))
        for mem in members:
            u = mem["user"]
            if not u.get("bot"):
                L.update_player_profile(self.conn, int(u["id"]), name=display_name(dict(u, member=mem)),
                                        avatar=avatar_url(u))
        if added:
            for d in {a[0]["id"]: a[0] for a in added}.values():
                ids = [uid for dd, uid in added if dd["id"] == d["id"]]
                n = len(L.players(self.conn, d["id"]))
                msg = (f"🆕 Registered for **{d['name']}**: " + ", ".join(f"<@{i}>" for i in ids)
                       + f" ({n} players so far)")
                for part in J.split_message(msg):
                    self.api.send(d["fixtures_channel_id"], part)
        return added

    def check_reactions(self):
        rows = self.conn.execute(
            "SELECT f.id, f.report_message_id, d.results_channel_id FROM fixtures f "
            "JOIN divisions d ON d.id = f.division_id "
            "WHERE f.status = 'pending' AND f.report_message_id IS NOT NULL").fetchall()
        for r in rows:
            f = L.fixture(self.conn, r["id"])
            opponent = f["away_discord"] if f["reported_by"] == f["home_discord"] else f["home_discord"]
            ch, mid = r["results_channel_id"], r["report_message_id"]
            if opponent in self.api.reaction_users(ch, mid, DISPUTE):
                L.dispute_fixture(self.conn, f["id"])
                self.api.send(ch, f"⚠️ {f['home_name']} vs {f['away_name']} is disputed. "
                                  f"An admin will sort it out. Post screenshots here!")
                admin = L.meta_get(self.conn, "admin_channel_id")
                if admin:
                    self.api.send(admin, f"⚠️ Dispute: MD{f['matchday']} {f['home_name']} vs {f['away_name']} "
                                         f"(reported {f['home_goals']}–{f['away_goals']}). Settle with "
                                         f"`!result <@{f['home_discord']}> X-Y <@{f['away_discord']}>`")
            elif opponent in self.api.reaction_users(ch, mid, CONFIRM):
                L.confirm_fixture(self.conn, f["id"], opponent)
                self.api.send(ch, f"✅ Confirmed: {R.fixture_line(L.fixture(self.conn, f['id']), False)}")

    # ------------------------------------------------------------------
    def resolve_div(self, guild_id, name):
        name = name.strip()
        if name:
            div = L.find_division(self.conn, guild_id, name)
            if not div:
                raise ValueError(f"No division called **{name}**. Check `!status`.")
            return div
        divs = L.divisions_for_guild(self.conn, guild_id)
        if len(divs) == 1:
            return divs[0]
        if not divs:
            raise ValueError("No division yet. Start with `!create`.")
        raise ValueError("More than one division, please include its name: "
                         + ", ".join(d["name"] for d in divs))

    def admin_command(self, m, guild_id) -> str:
        text = m["content"].strip()
        cmd, _, rest = text.partition(" ")
        cmd = cmd.lower()
        users = {int(u["id"]): u for u in m.get("mentions", [])}
        user_ids = [int(x) for x in dict.fromkeys(USER.findall(rest))]
        name_part = re.split(r"<[@#]", rest)[0]
        c = self.conn

        if cmd == "!help":
            return HELP

        if cmd == "!status":
            divs = L.divisions_for_guild(c, guild_id, include_finished=True)
            if not divs:
                return "No divisions yet. Start with `!create 2nd Division #fixtures #results 18:00`."
            lines = []
            for d in divs:
                n = len(L.players(c, d["id"]))
                lines.append(f"**{d['name']}** · {d['season']} · {d['status']} · {n} players · posts at "
                             f"{d['post_time']} UK · fixtures <#{d['fixtures_channel_id']}> · results "
                             f"<#{d['results_channel_id']}> · promote {d['promote_count']} · relegate "
                             f"{d['relegate_count']}" + (f" · next matchday {d['next_matchday']}"
                                                         if d["status"] == "running" else ""))
            return "\n".join(lines)

        if cmd == "!create":
            chans = CHANNEL.findall(rest)
            if len(chans) < 2 or not name_part.strip():
                return "Use: `!create 2nd Division #fixtures #results 18:00`"
            t = TIME.search(rest)
            did = L.create_division(c, guild_id, name_part.strip(),
                                    fixtures_channel_id=int(chans[0]), results_channel_id=int(chans[1]),
                                    post_time=t.group(0) if t else "18:00")
            L.meta_set(c, f"cursor:{chans[1]}", self.api.latest_message_id(int(chans[1])))
            d = L.get_division(c, did)
            return (f"✅ Created **{d['name']}**. Daily post at {d['post_time']} UK in <#{chans[0]}>, "
                    f"results read from <#{chans[1]}>. Next: `!add {d['name']} @player1 @player2 …`")

        if cmd in ("!add", "!remove"):
            div = self.resolve_div(guild_id, name_part)
            if not user_ids:
                return f"Mention the players, e.g. `{cmd} {div['name']} @player`"
            done, problems = [], []
            for uid in user_ids:
                try:
                    if cmd == "!add":
                        L.add_player(c, div["id"], uid, display_name(users.get(uid, {"username": str(uid)})))
                    else:
                        L.remove_player(c, div["id"], uid)
                    done.append(f"<@{uid}>")
                except Exception as e:
                    problems.append(f"<@{uid}>: {'already added' if 'UNIQUE' in str(e) else e}")
            n = len(L.players(c, div["id"]))
            out = f"{'Added' if cmd == '!add' else 'Removed'} {', '.join(done) or 'nobody'}. " \
                  f"**{div['name']}** now has {n} players."
            if problems:
                out += "\n" + "\n".join(problems)
            return out

        if cmd == "!start":
            single = "single" in rest.lower()
            div = self.resolve_div(guild_id, name_part.replace("single", "").replace("Single", ""))
            n = L.start_season(c, div["id"], double=not single)
            self.daily_post(L.get_division(c, div["id"]))
            return f"🚀 **{div['name']}** started with {n} matchdays. Matchday 1 is posted in " \
                   f"<#{div['fixtures_channel_id']}>."

        if cmd == "!set":
            mt = re.match(r"(.*?)\b(time|promote|relegate|perday|season)\b\s*(.+)$", rest, re.I)
            if not mt:
                return "Use e.g. `!set 2nd Division time 19:30` (or promote / relegate / perday / season)"
            div = self.resolve_div(guild_id, mt.group(1))
            key, val = mt.group(2).lower(), mt.group(3).strip()
            field = {"time": "post_time", "promote": "promote_count", "relegate": "relegate_count",
                     "perday": "matchdays_per_post", "season": "season"}[key]
            if field.endswith("_count") or field == "matchdays_per_post":
                val = int(val)
            L.update_division(c, div["id"], **{field: val})
            return f"✅ {div['name']}: {key} set to {val}."

        if cmd == "!result":
            if len(user_ids) != 2:
                return "Use: `!result @home 3-1 @away` (add `md 5` to fix an older match)"
            sc = re.search(L.SCORE, rest)
            if not sc:
                return "I couldn't see a score like 3-1."
            md = re.search(r"\bmd\s*(\d+)", rest, re.I)
            div = self._division_with(guild_id, user_ids)
            ph, pa = (L.player_by_discord(c, div["id"], u) for u in user_ids)
            hg, ag = int(sc.group(1)), int(sc.group(2))
            if md:
                row = c.execute("SELECT id, home_id FROM fixtures WHERE division_id = ? AND matchday = ? AND "
                                "((home_id = ? AND away_id = ?) OR (home_id = ? AND away_id = ?))",
                                (div["id"], int(md.group(1)), ph["id"], pa["id"], pa["id"], ph["id"])).fetchone()
                if not row:
                    return "They don't play each other on that matchday."
                if row["home_id"] != ph["id"]:
                    hg, ag = ag, hg
                L.admin_set_result(c, row["id"], hg, ag, int(m["author"]["id"]))
                fid = row["id"]
            else:
                out = L.report_result(c, div["id"], int(m["author"]["id"]),
                                      L.ParsedResult(user_ids[0], user_ids[1], hg, ag), is_admin=True)
                if not out.ok:
                    return out.message
                fid = out.fixture_id
            f = L.fixture(c, fid)
            self.api.send(div["results_channel_id"], f"✅ Admin result: {R.fixture_line(f, False)}")
            return f"✅ Saved MD{f['matchday']}: {R.fixture_line(f, False)}"

        if cmd == "!forfeit":
            if len(user_ids) != 2:
                return "Use: `!forfeit @winner @loser`"
            div = self._division_with(guild_id, user_ids)
            out = L.report_result(c, div["id"], int(m["author"]["id"]),
                                  L.ParsedResult(user_ids[0], user_ids[1], 3, 0), is_admin=True)
            if not out.ok:
                return out.message
            c.execute("UPDATE fixtures SET note = 'forfeit' WHERE id = ?", (out.fixture_id,))
            c.commit()
            f = L.fixture(c, out.fixture_id)
            self.api.send(div["results_channel_id"], f"🏳️ Forfeit: {R.fixture_line(f, False)}")
            return f"✅ Forfeit saved: {R.fixture_line(f, False)}"

        if cmd == "!autoregister":
            on = "off" not in rest.lower()
            div = self.resolve_div(guild_id, re.sub(r"\b(on|off)\b", "", name_part, flags=re.I))
            c.execute("UPDATE divisions SET auto_register = ? WHERE id = ?", (1 if on else 0, div["id"]))
            c.commit()
            if on:
                added = self.sync_members(guild_id, force=True)
                extra = f" Added {len(added)} members now." if added else ""
                return (f"✅ Auto-registration is ON for **{div['name']}**. Everyone who joins the server is "
                        f"added until the season starts.{extra}")
            return f"✅ Auto-registration is OFF for **{div['name']}**."

        if cmd == "!sync":
            added = self.sync_members(guild_id, force=True)
            if added is None:
                return "Couldn't read the member list (see the message above), or no division has auto-registration on."
            return f"✅ Synced. {len(added)} new players added."

        if cmd == "!postnow":
            div = self.resolve_div(guild_id, name_part)
            if div["status"] == "setup":
                return "That division hasn't started yet. Use `!start`."
            self.daily_post(div)
            return f"✅ Posted in <#{div['fixtures_channel_id']}>."

        return "I don't know that one. Type `!help`."

    def _division_with(self, guild_id, user_ids):
        for d in L.divisions_for_guild(self.conn, guild_id):
            if all(L.player_by_discord(self.conn, d["id"], u) for u in user_ids):
                return d
        raise ValueError("Those players aren't in the same division.")


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    from discord_rest import Discord
    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        sys.exit("DISCORD_TOKEN secret is missing (Settings > Secrets and variables > Actions).")
    tz = ZoneInfo(os.environ.get("LEAGUE_TZ", "Europe/London"))
    # The league is stored as readable SQL text in the repo, so every change
    # shows up in the commit history (a free audit log).
    data_path = os.environ.get("LEAGUE_DATA", "data/league.sql")
    site_dir = os.environ.get("SITE_DIR", "docs")
    os.makedirs(os.path.dirname(data_path) or ".", exist_ok=True)
    conn = L.connect(":memory:")
    before = ""
    if os.path.exists(data_path):
        before = open(data_path, encoding="utf-8").read()
        conn.executescript("DROP TABLE IF EXISTS meta; DROP TABLE IF EXISTS screenshots; DROP TABLE IF EXISTS fixtures; "
                           "DROP TABLE IF EXISTS players; DROP TABLE IF EXISTS divisions;")
        conn.executescript(before)
        conn.executescript(L.SCHEMA)  # adds any tables introduced by an update
        L.migrate(conn)
    try:
        Runner(conn, Discord(token), tz, site_dir=site_dir,
               auto_confirm_hours=float(os.environ.get("AUTO_CONFIRM_HOURS", "24"))).run()
    finally:
        after = "\n".join(conn.iterdump()) + "\n"
        data_json = os.path.join(site_dir, "data.json")
        if after != before or not os.path.exists(data_json):
            with open(data_path, "w", encoding="utf-8") as fh:
                fh.write(after)
            X.write(conn, data_json, os.environ.get("SITE_TITLE", "Rebellion Tour"))
            log.info("League changed, data and website updated")


if __name__ == "__main__":
    main()
