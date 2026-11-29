"""The owner's time in the review: the page's beats while someone works on it and every save, one line each in the match's
`review_time.jsonl`, the measure "time spent correcting a match" is judged by (`benchmarks/review_time.py` sums it)."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

FILE = "review_time.jsonl"
TABS = ("names", "questions", "match")
# A beat covers at most this long: a page asleep (a laptop closed) sends a late one that counts no more.
BEAT_MAX_S = 30.0
_lock = threading.Lock()


def note(match: Path, event: dict) -> None:
    """`event` appended with the time; never raises (a lost line costs a measure, not the save)."""
    line = json.dumps({"t": round(time.time(), 1), **event}, ensure_ascii=False)
    try:
        with _lock, open(match / FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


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


def save_event(path: str, body: dict, status: int) -> dict:
    """What a save says of the owner's work: its path, its question and choice, the match tab's rallies checked or not
    and how many corrections it holds by kind (the whole set as it stands: two saves' difference is what was done between)."""
    changes = body.get("changes") if isinstance(body.get("changes"), dict) else None
    return {
        "save": path.strip("/"),
        **({"status": status} if status != 200 else {}),
        **{k: body[k] for k in ("id", "choice") if isinstance(body.get(k), (str, int))},
        **{k: body[k] for k in ("checked", "unchecked") if isinstance(body.get(k), list) and body[k]},
        **({"changes": {k: len(v) for k, v in changes.items() if isinstance(v, list)}} if changes else {}),
    }


def read(match: Path) -> list[dict]:
    try:
        lines = (match / FILE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def totals(events: list[dict]) -> dict:
    """Seconds by tab, waiting on a run apart; and the days worked."""
    by: dict[str, float] = {}
    days: set[str] = set()
    for e in events:
        if "beat" in e:
            key = "waiting" if e.get("busy") else e["tab"]
            by[key] = by.get(key, 0.0) + e["beat"]
            days.add(time.strftime("%Y-%m-%d", time.localtime(e["t"])))
    return {"seconds": round(sum(by.values())), "by": {k: round(v) for k, v in sorted(by.items())}, "days": sorted(days)}
