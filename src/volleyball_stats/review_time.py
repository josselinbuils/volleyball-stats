"""The owner's time in the review: the page's beats while someone works on it, what they did (each fix with the input it came
by and its cost, the videos' plays, pauses, seeks and speeds: the page's `did.ts`) and every save, one line each in the
match's `review_time.jsonl`, the measure "time spent correcting a match" is judged by (`benchmarks/review_time/summary.py`)."""

from __future__ import annotations

import json
import math
import re
import threading
import time
from pathlib import Path

FILE = "review_time.jsonl"
TABS = ("names", "questions", "match", "rules")
# The tabs the review is worked in: the Progrès tab tells the time spent in each.
WORKED = ("names", "questions", "match")
# A beat covers at most this long: a page asleep (a laptop closed) sends a late one that counts no more.
BEAT_MAX_S = 30.0
# A question's clip loops on by itself: a beat of that tab counts this long after the last thing done there, as the page's
# do with no video playing (`beat.ts`, IDLE_S).
LOOP_IDLE_S = 60.0
ACTS = ("fix", "video")
INPUTS = ("key", "mouse", "touch")
# The page's clock is the machine's or a phone's on the local network: one further off than this is not trusted.
CLOCK_OFF_S = 3600.0
MAX_EVENTS = 500
# What a save tells of the click that made it (the page's): a picture marked, unmarked, the player picked or cleared, a whole card discarded; a name
# kept as proposed, a suggestion taken, another typed, one cleared.
SAVE_ACTS = ("mark", "unmark", "pick", "clear", "discard")
NAME_HOWS = ("proposed", "suggested", "typed", "cleared")
# Why a touch question is asked (`review_questions.doubtful`, an ace's receiver): its answers kept the proposal how often.
TOUCH_REASONS = ("unknown", "brief", "twice", "check", "close", "unsure", "ace")
_lock = threading.Lock()
_name = re.compile(r"[A-Za-z]{1,24}")
# A fix's values before and after (a type, a result, a player's key): short words only.
_value = re.compile(r"[\w:. -]{1,40}")


def note(match: Path, event: dict, at: float | None = None) -> None:
    """`event` appended with its time (`at`, else now); never raises (a lost line costs a measure, not the save)."""
    line = json.dumps({"t": round(time.time() if at is None else at, 1), **event}, ensure_ascii=False)
    try:
        with _lock, open(match / FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def beat_time(body: dict, now: float | None = None) -> float | None:
    """The page's time of a beat, held up on its way (the server busy), when its clock is trusted (CLOCK_OFF_S)."""
    now = time.time() if now is None else now
    t = _number(body.get("t"))
    return t if t is not None and abs(t - now) <= CLOCK_OFF_S else None


def beat(body: dict) -> dict:
    """A beat from the page: the seconds it covers, its tab, the match video's time and its rally on the match tab, whether a video plays
    and whether a run (an apply) is waited on. ValueError for one it cannot read."""
    seconds = float(body["s"])
    tab = body.get("tab")
    if not seconds > 0 or tab not in TABS:
        raise ValueError("bad beat")
    at = body.get("at")
    return {
        "beat": round(min(seconds, BEAT_MAX_S), 1),
        "tab": tab,
        **({"at": round(float(at), 2)} if at is not None else {}),
        **({"rally": int(body["rally"])} if body.get("rally") is not None else {}),
        **({"playing": True} if body.get("playing") else {}),
        **({"busy": True} if body.get("busy") else {}),
    }


def events(body: dict, now: float | None = None) -> list[tuple[float, dict]]:
    """What the page says was done (`did.ts`), as (time, line): the ones it cannot read left out."""
    now = time.time() if now is None else now
    tab = body.get("tab") if body.get("tab") in TABS else None
    out = []
    for e in body.get("events", [])[:MAX_EVENTS] if isinstance(body.get("events"), list) else []:
        if not isinstance(e, dict) or e.get("act") not in ACTS or not isinstance(e.get("what"), str) or not _name.fullmatch(e["what"]):
            continue
        t = _number(e.get("t"))
        line = {e["act"]: e["what"], **({"tab": tab} if tab else {})}
        if e.get("by") in INPUTS:
            line["by"] = e["by"]
        for k in ("since", "at", "from", "rate"):
            if _number(e.get(k)) is not None:
                line[k] = round(_number(e[k]), 2)
        for k in ("rally", "n", "frame"):
            if isinstance(e.get(k), int) and not isinstance(e[k], bool):
                line[k] = e[k]
        for k in ("was", "to"):
            if isinstance(e.get(k), str) and _value.fullmatch(e[k]):
                line[k] = e[k]
        out.append((t if t is not None and abs(t - now) <= CLOCK_OFF_S else now, line))
    return out


def _number(x) -> float | None:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def save_event(path: str, body: dict, status: int) -> dict:
    """What a save says of the owner's work: its path, its question and choice, the match tab's rallies checked or not
    and how many corrections it holds by kind (the whole set as it stands: two saves' difference is what was done between).
    A card's pictures marked: the card ("TEAM:IDENTITY"), how many marked and left, what the click did and, a player
    picked, their rank in the list (-1: not in it) and the chance it showed; a name: how it was given (`NAME_HOWS`), a
    suggestion's rank; a touch question's answer: why it was asked and whether it kept the player proposed ("kept", absent
    without a proposal)."""
    changes = body.get("changes") if isinstance(body.get("changes"), dict) else None
    owner = body.get("owner") if isinstance(body.get("owner"), dict) else {}
    card = f"{owner.get('team')}:{owner.get('identity')}" if all(isinstance(owner.get(k), int) for k in ("team", "identity")) else None
    if path == "/name" and all(isinstance(body.get(k), int) for k in ("team", "identity")):
        card = f"{body['team']}:{body['identity']}"
    chance = _number(body.get("chance"))
    return {
        "save": path.strip("/"),
        **({"status": status} if status != 200 else {}),
        **{k: body[k] for k in ("id", "choice") if isinstance(body.get(k), (str, int))},
        **{k: body[k] for k in ("checked", "unchecked") if isinstance(body.get(k), list) and body[k]},
        **({"changes": {k: len(v) for k, v in changes.items() if isinstance(v, list)}} if changes else {}),
        **({"card": card} if card else {}),
        **{k: len(body[k]) for k in ("odd", "rest") if path == "/odd" and isinstance(body.get(k), list)},
        **({"act": body["act"]} if body.get("act") in SAVE_ACTS else {}),
        **({"how": body["how"]} if body.get("how") in NAME_HOWS else {}),
        **({"rank": body["rank"]} if isinstance(body.get("rank"), int) and not isinstance(body["rank"], bool) else {}),
        **({"chance": round(chance, 3)} if chance is not None else {}),
        **({"reason": body["reason"]} if body.get("reason") in TOUCH_REASONS else {}),
        **({"kept": body.get("choice") == body["proposed"]} if isinstance(body.get("proposed"), str) else {}),
    }


def read(match: Path) -> list[dict]:
    try:
        lines = (match / FILE).read_text(encoding="utf-8").split("\n")
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def beats(events: list[dict]) -> list[dict]:
    """The beats someone worked in, in time: the page counts a video playing for 5 min without an input, a rally watched, but
    a question's clip looping on alone is the owner gone (LOOP_IDLE_S)."""
    out, acted = [], -math.inf
    for e in sorted(events, key=lambda e: e["t"]):
        if "beat" not in e:
            acted = e["t"]
        elif e["tab"] != "questions" or not e.get("playing") or e.get("busy") or e["t"] - acted <= LOOP_IDLE_S:
            out.append(e)
    return out


def totals(events: list[dict]) -> dict:
    """Seconds by tab, waiting on a run apart; and the days worked."""
    by: dict[str, float] = {}
    days: set[str] = set()
    for e in beats(events):
        key = "waiting" if e.get("busy") else e["tab"]
        by[key] = by.get(key, 0.0) + e["beat"]
        days.add(time.strftime("%Y-%m-%d", time.localtime(e["t"])))
    return {"seconds": round(sum(by.values())), "by": {k: round(v) for k, v in sorted(by.items())}, "days": sorted(days)}


def by_match(matches: Path) -> list[dict]:
    """Each reviewed match's seconds worked by tab (`WORKED`: a run waited on is none), the newest first."""
    found = []
    for match in sorted(matches.iterdir(), reverse=True) if matches.is_dir() else []:
        by = totals(read(match))["by"]
        if any(by.get(tab) for tab in WORKED):
            found.append({"match": match.name, "by": {tab: by.get(tab, 0) for tab in WORKED}})
    return found
