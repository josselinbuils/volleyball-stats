"""The owner's time in the review, per match, from its `review_time.jsonl` (`volleyball_stats.review_time`): by tab, by
rally, each kind of fix with what it cost and the input it came by, the videos moved back and slowed, the questions'
answers by kind; then the fixes per checked rally, match after match (the pipeline better or worse, held out as it came).

    uv run python benchmarks/review_time/summary.py [MATCH ...]     # every match with a time log, without one
"""

from __future__ import annotations

import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from volleyball_stats import review_answers, review_time

MATCHES = Path("outputs/matches")
# An answer's time is the time since the save before it, less the owner away or a run waited on: the beats worked meanwhile
# and this, the length of one.
BEAT_S = 10
# The fixes, by what they correct.
GROUPS = {"player": ("player", "partner"), "type": ("type",), "touch": ("add", "remove", "restore"), "result": ("result", "cause", "winner", "replay", "wrongCall"),
          "rally": ("start", "end", "endBack", "join", "noPlay", "restoreRally", "timeout")}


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
    rows += fixes(events) + changed(events) + video(events) + answers(events) + naming(events)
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


def changed(events: list[dict]) -> list[str]:
    """What the fixes changed (logged since 6 Dec): the commonest from -> to by kind, and the touches added whose guessed
    type was changed after."""
    moves: dict[str, Counter] = defaultdict(Counter)
    for e in events:
        if "fix" in e and "was" in e and "to" in e and e["fix"] != "player":
            moves[e["fix"]][f"{e['was']} -> {e['to']}"] += 1
    added = {e["frame"] for e in events if e.get("fix") == "add" and "frame" in e}
    if not moves and not added:
        return []
    rows = [""] + [f"- {what}: " + ", ".join(f"{m} {n}" for m, n in done.most_common(5)) for what, done in moves.items()]
    if added:
        retyped = {e["frame"] for e in events if e.get("fix") == "type" and e.get("frame") in added}
        named = {e["frame"] for e in events if e.get("fix") == "player" and e.get("frame") in added}
        rows.append(f"- Touches added {len(added)}: type changed after {len(retyped)}, player {len(named)}")
    return rows


def video(events: list[dict]) -> list[str]:
    seeks = [e for e in events if e.get("video") == "seek" and "from" in e and "at" in e]
    back = [e for e in seeks if e["at"] < e["from"] - 0.5]
    steps = sum(e.get("n", 1) for e in seeks if abs(e["at"] - e["from"]) < 1)
    rates = Counter(e.get("rate") for e in events if e.get("video") == "rate")
    if not seeks and not rates:
        return []
    return ["", f"Video: {sum(e.get('video') == 'pause' for e in events)} pauses, {len(back)} times back ({sum(e['from'] - e['at'] for e in back):.0f} s rewound), "
            f"{steps} frame steps, owner's speeds {dict(rates) or 'never changed'}"]


def answers(events: list[dict]) -> list[str]:
    """The questions' answers by kind (their id's prefix), each its time worked since the save before it."""
    by: dict[str, list[float]] = defaultdict(list)
    worked = [e for e in review_time.beats(events) if not e.get("busy")]
    last = None
    for e in events:
        if "save" not in e:
            continue
        kind = str(e.get("id", "")).split(":")[0]
        if e["save"] == "answer" and last is not None and kind not in ("edit", "report", ""):
            by[kind].append(min(e["t"] - last, sum(b["beat"] for b in worked if last < b["t"] <= e["t"]) + BEAT_S))
        last = e["t"]
    if not by:
        return []
    rows = ["", "| question | answers | median s | total |", "|---|---|---|---|"]
    rows += [f"| {k} | {len(v)} | {median(v):.0f} | {clock(sum(v))} |" for k, v in sorted(by.items(), key=lambda kv: -sum(kv[1]))]
    # Touch questions by why they were asked (logged since 9 Dec): a kind kept 95% of the time fixes little the Match tab won't.
    why = defaultdict(list)
    for e in events:
        if e.get("save") == "answer" and "reason" in e:
            why[e["reason"]].append(e.get("kept"))
    if why:
        rows += ["", "| touch asked as | answers | proposal kept | none proposed |", "|---|---|---|---|"]
        rows += [f"| {k} | {len(v)} | {sum(x is True for x in v)} | {sum(x is None for x in v)} |" for k, v in sorted(why.items(), key=lambda kv: -len(kv[1]))]
    return rows


def naming(events: list[dict]) -> list[str]:
    """The names tab: each apply (its answers, its seconds, the cards it left without a name); the pictures marked, the
    player picked by their rank in the list with the chance shown (how often the likeliest was right); the names given."""
    rows = []
    applies = [e for e in events if "applied" in e]
    if applies:
        rows += ["", "| apply | answers | s | cards | unnamed | scattered pieces |", "|---|---|---|---|---|---|"]
        rows += [f"| {time.strftime('%d %b %H:%M', time.localtime(e['t']))} | {e.get('answers')} | {e.get('s')} | {e.get('cards')} | {e.get('unnamed')} | {e.get('scattered')} |" for e in applies]
    odd = [e for e in events if e.get("save") == "odd" and "act" in e]
    if odd:
        acts = Counter(e["act"] for e in odd)
        picks = [e for e in odd if e["act"] == "pick"]
        ranks = Counter("unlisted" if e.get("rank", -1) < 0 else e["rank"] + 1 for e in picks)
        rows.append(f"\nPictures: {acts['mark']} marked, {acts['unmark']} unmarked, {len(picks)} players picked "
                    f"({', '.join(f'{k}: {v}' for k, v in sorted(ranks.items(), key=lambda kv: str(kv[0])))} by rank in the list), "
                    f"{sum(e.get('rest') == 0 for e in odd)} saves with every picture marked")
        for low, high in ((0.0, 0.5), (0.5, 0.8), (0.8, 0.95), (0.95, 1.01)):
            band = [e for e in picks if "chance" in e and low <= e["chance"] < high]
            if band:
                rows.append(f"- likeliest shown {low:.0%}-{min(high, 1):.0%}: picked first {sum(e['rank'] == 0 for e in band)}/{len(band)}")
    hows = Counter(e["how"] for e in events if e.get("save") == "name" and "how" in e)
    if hows:
        rows.append(f"\nNames: {', '.join(f'{k} {v}' for k, v in hows.most_common())}")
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
