"""The owner's time in the review, per match, from its `review_time.jsonl` (`volleyball_stats.review_time`): by tab, by
rally, each kind of fix with what it cost and the input it came by, the videos moved back and slowed, the questions'
answers by kind; then the fixes per checked rally, match after match (the pipeline better or worse, held out as it came).

    uv run python benchmarks/review_time/summary.py [MATCH ...]     # every match with a time log, without one
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from volleyball_stats import review_answers, review_time

MATCHES = Path("outputs/matches")
# An answer's time is the time since the save before it, up to this (the owner away meanwhile).
ANSWER_MAX_S = 300
# The fixes, by what they correct.
GROUPS = {"player": ("player", "partner"), "type": ("type",), "touch": ("add", "remove", "restore"), "result": ("result", "cause", "winner", "replay", "wrongCall"),
          "rally": ("start", "end", "endBack", "join", "noPlay", "restoreRally")}


def clock(seconds: float) -> str:
    m = round(seconds / 60)
    return f"{m // 60} h {m % 60:02d}" if m >= 60 else f"{m} min"


def summary(match: Path) -> str:
    events = review_time.read(match)
    total = review_time.totals(events)
    rows = [f"## {match.name}", "", f"Worked {clock(total['seconds'])} over {len(total['days'])} day(s) ({', '.join(total['days'])})."]
    rows += [f"- {k}: {clock(v)}" for k, v in total["by"].items()]
    per: dict[int, float] = {}
    for e in events:
        if "beat" in e and e["tab"] == "match" and not e.get("busy") and e.get("rally") is not None:
            per[e["rally"]] = per.get(e["rally"], 0.0) + e["beat"]
    if per:
        times = sorted(per.values())
        rows.append(f"- Match tab: {len(per)} rallies seen, median {median(times):.0f} s a rally, the slowest tenth from {times[int(len(times) * 0.9)]:.0f} s")
    saves = [e for e in events if "save" in e]
    checks = sum(len(e.get("checked", [])) for e in saves)
    rows.append(f"- Saves {len(saves)}, rallies checked {checks}, applies {sum(e['save'] == 'apply' for e in saves)}")
    rows += fixes(events) + video(events) + answers(events)
    return "\n".join(rows) + "\n"


def fixes(events: list[dict]) -> list[str]:
    """Each kind of fix: how many, the median seconds since the fix or pause before it, the share made by key."""
    by: dict[str, list[dict]] = defaultdict(list)
    for e in events:
        if "fix" in e:
            by[e["fix"]].append(e)
    if not by:
        return []
    rows = ["", "| fix | n | median s | total | by key |", "|---|---|---|---|---|"]
    for what, done in sorted(by.items(), key=lambda kv: -sum(e.get("since", 0) for e in kv[1])):
        since = [e["since"] for e in done if "since" in e]
        rows.append(f"| {what} | {len(done)} | {median(since):.1f} | {clock(sum(since))} | {sum(e.get('by') == 'key' for e in done) / len(done):.0%} |" if since else f"| {what} | {len(done)} | | | |")
    return rows


def video(events: list[dict]) -> list[str]:
    seeks = [e for e in events if e.get("video") == "seek" and "from" in e and "at" in e]
    back = [e for e in seeks if e["at"] < e["from"] - 0.5]
    steps = sum(e.get("n", 1) for e in seeks if abs(e["at"] - e["from"]) < 1)
    rates = Counter(e.get("rate") for e in events if e.get("video") == "rate")
    if not seeks and not rates:
        return []
    return ["", f"Video: {sum(e.get('video') == 'pause' for e in events)} pauses, {len(back)} times back ({sum(e['from'] - e['at'] for e in back):.0f} s rewound), "
            f"{steps} frame steps, speeds {dict(rates) or 'never changed'}"]


def answers(events: list[dict]) -> list[str]:
    """The questions' answers by kind (their id's prefix), each its time since the save before it."""
    by: dict[str, list[float]] = defaultdict(list)
    last = None
    for e in events:
        if "save" not in e:
            continue
        kind = str(e.get("id", "")).split(":")[0]
        if e["save"] == "answer" and last is not None and kind not in ("edit", "report", ""):
            by[kind].append(min(e["t"] - last, ANSWER_MAX_S))
        last = e["t"]
    if not by:
        return []
    rows = ["", "| question | answers | median s | total |", "|---|---|---|---|"]
    rows += [f"| {k} | {len(v)} | {median(v):.0f} | {clock(sum(v))} |" for k, v in sorted(by.items(), key=lambda kv: -sum(kv[1]))]
    return rows


def per_rally(matches: list[Path]) -> str:
    """The fixes per checked rally, match after match, by what they correct."""
    rows = ["## Fixes per checked rally", "", "| match | rallies | " + " | ".join(GROUPS) + " | all |", "|---|---|" + "---|" * (len(GROUPS) + 1)]
    for match in matches:
        done = Counter(e["fix"] for e in review_time.read(match) if "fix" in e)
        log = match / "identity_answers.json"
        n = len(set(review_answers.checked(review_answers.load_log(log)))) if log.exists() else 0
        if not done or not n:
            continue
        counts = [sum(done[k] for k in kinds) for kinds in GROUPS.values()]
        rows.append(f"| {match.name} | {n} | " + " | ".join(f"{c / n:.2f}" for c in counts) + f" | {sum(counts) / n:.2f} |")
    return "\n".join(rows) + "\n" if len(rows) > 4 else ""


def main(names: list[str]) -> None:
    matches = [MATCHES / n for n in names] if names else sorted(m for m in MATCHES.iterdir() if (m / review_time.FILE).exists())
    if not matches:
        print("No review time measured yet.")
    for match in matches:
        print(summary(match))
    if matches:
        print(per_rally(matches))


if __name__ == "__main__":
    main(sys.argv[1:])
