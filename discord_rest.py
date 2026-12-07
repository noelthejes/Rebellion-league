"""Tiny Discord REST client (no gateway connection, standard library only)."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://discord.com/api/v10"


class Discord:
    def __init__(self, token: str):
        self.headers = {
            "Authorization": f"Bot {token}",
            "Content-Type": "application/json",
            "User-Agent": "DiscordBot (league-bot, 1.0)",
        }

    def _req(self, method, path, body=None, tries=5):
        data = json.dumps(body).encode() if body is not None else None
        for _ in range(tries):
            req = urllib.request.Request(API + path, data=data, method=method, headers=self.headers)
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    raw = r.read()
                    return json.loads(raw) if raw else None
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    wait = float(json.loads(e.read() or b"{}").get("retry_after", 1))
                    time.sleep(wait + 0.2)
                    continue
                raise RuntimeError(f"Discord {method} {path} -> {e.code}: {e.read()[:300]!r}") from None
        raise RuntimeError(f"Discord {method} {path}: rate limited too many times")

    # reading
    def guilds(self):
        return self._req("GET", "/users/@me/guilds")

    def channels(self, guild_id):
        return self._req("GET", f"/guilds/{guild_id}/channels")

    def messages_after(self, channel_id, after_id):
        """All messages after after_id, oldest first."""
        out = []
        cursor = int(after_id or 0)
        while True:
            batch = self._req("GET", f"/channels/{channel_id}/messages?limit=100&after={cursor}")
            if not batch:
                break
            batch.sort(key=lambda m: int(m["id"]))
            out += batch
            cursor = int(batch[-1]["id"])
            if len(batch) < 100:
                break
        return out

    def latest_message_id(self, channel_id):
        b = self._req("GET", f"/channels/{channel_id}/messages?limit=1")
        return int(b[0]["id"]) if b else 0

    def reaction_users(self, channel_id, message_id, emoji):
        e = urllib.parse.quote(emoji)
        return [int(u["id"]) for u in
                self._req("GET", f"/channels/{channel_id}/messages/{message_id}/reactions/{e}?limit=100")]

    def guild_members(self, guild_id):
        """Needs the Server Members Intent switched on for the bot."""
        out, after = [], 0
        while True:
            batch = self._req("GET", f"/guilds/{guild_id}/members?limit=1000&after={after}")
            out += batch
            if len(batch) < 1000:
                return out
            after = batch[-1]["user"]["id"]

    # writing
    def send(self, channel_id, content, reply_to=None):
        body = {"content": content, "allowed_mentions": {"parse": ["users"], "replied_user": False}}
        if reply_to:
            body["message_reference"] = {"message_id": str(reply_to), "fail_if_not_exists": False}
        return self._req("POST", f"/channels/{channel_id}/messages", body)

    def react(self, channel_id, message_id, emoji):
        e = urllib.parse.quote(emoji)
        self._req("PUT", f"/channels/{channel_id}/messages/{message_id}/reactions/{e}/@me")
        time.sleep(0.3)


def download(url: str, max_bytes: int = 8_000_000) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "DiscordBot (league-bot, 1.0)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise RuntimeError("Image too large")
    return data
