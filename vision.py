"""Reads eFootball match result screenshots with Google's Gemini (free tier).

Set the GEMINI_API_KEY secret to switch it on. Without it, screenshots are
still saved and shown on the website, just without the extracted stats.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request

STAT_KEYS = ["possession", "shots", "shots_on_target", "fouls", "offsides", "corners", "free_kicks",
             "passes", "successful_passes", "crosses", "interceptions", "tackles", "saves"]

PROMPT = """This is a screenshot from the football video game eFootball, usually the match result
or match stats screen. Read it carefully and answer with JSON only, using exactly this shape:
{
 "is_match_result": true,
 "left":  {"team": "", "user": "", "score": 0},
 "right": {"team": "", "user": "", "score": 0},
 "penalties": null,
 "stats": {"possession": [0,0], "shots": [0,0], "shots_on_target": [0,0], "fouls": [0,0],
           "offsides": [0,0], "corners": [0,0], "free_kicks": [0,0], "passes": [0,0],
           "successful_passes": [0,0], "crosses": [0,0], "interceptions": [0,0], "tackles": [0,0],
           "saves": [0,0]},
 "scorers": [{"side": "left", "player": "", "minute": 0}],
 "player_of_the_match": null
}
Rules: each stats pair is [left team, right team]. Use null for any number you cannot see
(do not guess). "user" is the player's online name if shown. "penalties" is [left, right] if
the match went to a shoot-out. If this is not an eFootball match screen, set is_match_result
to false."""


class VisionError(Exception):
    pass


def enabled() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY"))


def read_screenshot(image: bytes, mime: str = "image/png") -> dict:
    key = os.environ["GEMINI_API_KEY"]
    model = os.environ.get("GEMINI_MODEL", "gemini-flash-latest")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "contents": [{"parts": [
            {"text": PROMPT},
            {"inline_data": {"mime_type": mime, "data": base64.b64encode(image).decode()}},
        ]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
    }
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            out = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise VisionError(f"Gemini {e.code}: {e.read()[:300]!r}") from None
    try:
        text = out["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text)
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        raise VisionError(f"Unexpected Gemini answer: {str(out)[:300]}") from e


def _num(v):
    try:
        return None if v is None else float(v) if "." in str(v) else int(v)
    except (TypeError, ValueError):
        return None


def orient(raw: dict, home_goals: int, away_goals: int) -> dict:
    """Turn left/right into home/away using the confirmed score.

    eFootball shows the home side on the left, but players sometimes swap,
    so if the score only fits the other way round we flip it.
    """
    if not raw.get("is_match_result", True):
        raise VisionError("Not an eFootball match screen")
    left, right = raw.get("left") or {}, raw.get("right") or {}
    ls, rs = _num(left.get("score")), _num(right.get("score"))
    flip = (ls, rs) == (away_goals, home_goals) and (ls, rs) != (home_goals, away_goals)
    matches = (ls, rs) in ((home_goals, away_goals), (away_goals, home_goals))
    h, a = (right, left) if flip else (left, right)
    stats = {}
    for k in STAT_KEYS:
        pair = (raw.get("stats") or {}).get(k)
        if isinstance(pair, list) and len(pair) == 2:
            l_, r_ = _num(pair[0]), _num(pair[1])
            stats[k] = [r_, l_] if flip else [l_, r_]
    scorers = []
    for s in raw.get("scorers") or []:
        side = s.get("side")
        if side not in ("left", "right"):
            continue
        is_home = (side == "left") != flip
        scorers.append({"side": "home" if is_home else "away", "player": str(s.get("player") or "")[:40],
                        "minute": _num(s.get("minute"))})
    pens = raw.get("penalties")
    if isinstance(pens, list) and len(pens) == 2:
        pens = [_num(pens[1]), _num(pens[0])] if flip else [_num(pens[0]), _num(pens[1])]
    else:
        pens = None
    return {
        "home_team": str(h.get("team") or "")[:40], "away_team": str(a.get("team") or "")[:40],
        "home_user": str(h.get("user") or "")[:40], "away_user": str(a.get("user") or "")[:40],
        "screen_score": [_num(h.get("score")), _num(a.get("score"))],
        "score_matches": matches, "penalties": pens, "stats": stats, "scorers": scorers,
        "potm": (str(raw.get("player_of_the_match"))[:40] if raw.get("player_of_the_match") else None),
    }


def merge(stat_list: list[dict]) -> dict | None:
    """Combine several screenshots of one match (e.g. result + stats pages)."""
    if not stat_list:
        return None
    out = dict(stat_list[0])
    out["stats"] = {}
    for s in stat_list:
        for k, v in (s.get("stats") or {}).items():
            if v and any(x is not None for x in v) and k not in out["stats"]:
                out["stats"][k] = v
        for f in ("home_team", "away_team", "home_user", "away_user", "potm"):
            if not out.get(f) and s.get(f):
                out[f] = s[f]
        if not out.get("scorers") and s.get("scorers"):
            out["scorers"] = s["scorers"]
    return out
