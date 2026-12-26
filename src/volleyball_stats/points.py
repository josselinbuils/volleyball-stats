"""Rally winners and the running score of each set, from how each rally ends.

A rally is lost by the side of the net the ball dies on. The last touch is the last contact that is
neither the floor nor the net. When the ball then lands (actions.py's floor contact), its floor
projection decides: in the court (the line is in) the side it lands on loses, out the side of the
last touch loses, at the foot of the net the side that sent it there. Without a landing, a ball that
crossed the net after the last touch and was not played again was not returned: the other side
loses; one that did not cross or died at the net loses for the side that sent it. A serve is a touch
like any other: into the net, out, or not returned (an ace). Faults the referee whistles (net
touch, foot fault, rotation) leave no trace in the ball's path.

The team serving the next rally won the previous one (the sideout rule). It only holds when the
next rally found is the next one played: a missed rally in between breaks it. `combine` weighs the
two; see benchmarks/points/README.md for the numbers. A set's last rally has no next one: the team
that won the set won it.

    uv run python -m volleyball_stats.points outputs/matches/VIDEO --fps FPS --court COURT_JSON

reads match.py's actions.csv, net.csv, rallies.csv and teams.json, and writes points.csv: each
rally's server, winner, reason and the score after it (team 1, team 2) in its set.
"""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from volleyball_stats import files, rallies
from volleyball_stats.actions import LEAD_S, NET_M, Typed
from volleyball_stats.court import LENGTH, WIDTH, Calibration
from volleyball_stats.teams import parse_score

# Meters outside a line within which a landing still counts as in: the calibration's error on the
# floor. One margin for the whole court; the far end, 20 px per metre, is the least sure.
IN_M = 0.3
# Seconds from a rally's end to the next serve under which no rally was missed in between. On the seven matches
# (19 Dec) the winners right: 932 of 973 at 25 s, 937 at 30, 938 from 35 to 40 and 940 without a limit (too few cases
# to tell; a 48 s gap held a missed rally on the first match).
NEXT_S = 40.0
NOT_TOUCHES = ("floor", "net")
# Points of the team ahead from which a set's last rally ended the set, its winner the team ahead; under
# it, the recording may have stopped mid-set. A set's 25, less the rallies missed (22 to 34 found on seven matches).
# A fifth set, to 15, keeps its last rally's own end unless its score is given.
SET_OVER = 18
# A set is played to 25, the fifth to 15, as one the given score ends at 15; a score is late from LATE_BY points short of it.
SET_POINTS, SHORT_SET, TIE_BREAK_SET, LATE_BY = 25, 15, 5, 5


def other(side: str) -> str:
    return "right" if side == "left" else "left"


def landing(x: float, y: float) -> str:
    """Where a ball landing at court (x, y) meters fell: "net" (at its foot), "in" (the line is in)
    or "out"."""
    if abs(x) <= NET_M:
        return "net"
    return "in" if abs(x) <= LENGTH / 2 + IN_M and abs(y) <= WIDTH / 2 + IN_M else "out"


def side_lost(typed: list[Typed], crossings: list[int], calibration: Calibration | None) -> tuple[str | None, str]:
    """The side ("left", "right") that lost a rally from its typed contacts and net crossings, and
    why: "in", "out", "net" (did not cross, or died at the net) or "over" (crossed, not played
    again), prefixed "serve_" when the ball was last sent by the serve; (None, "unknown") without
    any touch.

    Trailing touches at the net are the ball hitting the net or a block: the side that sent the ball
    there loses. A ball off the block and out without a landing seen counts for the
    blocker's side.
    """
    typed = sorted(typed)
    touches = [c for c in typed if c[3] not in NOT_TOUCHES]
    if not touches:
        return None, "unknown"
    court = {c[0]: calibration.to_court(np.array([c[1:3]], float))[0] for c in typed} if calibration else {}
    at_net = [c[0] in court and abs(court[c[0]][0]) <= NET_M for c in touches]
    sender = next((c for c, net in zip(reversed(touches), reversed(at_net)) if not net), touches[0])
    last = touches[-1]
    floor = next((c for c in typed if c[3] == "floor" and c[0] > last[0]), None)
    if floor and calibration is not None:
        where = landing(*court[floor[0]])
        if where == "net":
            return sender[4], "serve_net" if sender[3] == "serve" else "net"
        prefix = "serve_" if last[3] == "serve" else ""
        return (floor[4], prefix + "in") if where == "in" else (last[4], prefix + "out")
    prefix = "serve_" if sender[3] == "serve" else ""
    if at_net[-1]:
        return sender[4], prefix + "net"
    crossed = sum(last[0] < c for c in crossings) % 2
    return (other(last[4]), prefix + "over") if crossed else (last[4], prefix + "net")


def server_side(typed: list[Typed]) -> str | None:
    """Side of the rally's serve, None when no contact is typed serve."""
    return next((c[4] for c in sorted(typed) if c[3] == "serve"), None)


def team(side: str | None, left: int) -> int | None:
    """Team (1, 2) on `side` when `left` is on the left."""
    return None if side is None else left if side == "left" else 3 - left


def next_servers(servers: list[int | None], sets: list[int]) -> list[int | None]:
    """Per rally, the team serving the next rally of the same set; None for a set's last rally."""
    return [servers[k + 1] if k + 1 < len(servers) and sets[k + 1] == sets[k] else None for k in range(len(servers))]


def combine(ends: list[int | None], nexts: list[int | None], windows: list[tuple[int, int]], fps: float) -> list[tuple[int | None, int | None]]:
    """Per rally, its winner and the team credited with a rally missed between it and the next one.

    The end-of-rally winners (`ends`) and the next rallies' servers (`nexts`) mostly agree. When
    they differ and the next serve comes within NEXT_S, the end rule is wrong: the sideout rule
    decides. Later, a rally was likely missed in between: the end rule keeps this rally and the
    missed one goes to the next server. Without an end-of-rally winner, the next server.

    One missed rally at most per gap, and only one the other team won; a gap's length
    could count them.
    """
    out: list[tuple[int | None, int | None]] = []
    for k, (end, following) in enumerate(zip(ends, nexts)):
        if following is None or end == following:
            out.append((end, None))
        elif end is None or (windows[k + 1][0] - windows[k][1]) / fps <= NEXT_S:
            out.append((following, None))
        else:
            out.append((end, following))
    return out


def set_winners(found: list[tuple[int | None, int | None]], sets: list[int], given: list[str | None]) -> list[tuple[int | None, int | None]]:
    """`found` (`combine`'s), each set's last rally won by the set's winner: from its final score when
    `given` (teams.json's scores), else the team ahead before it, from SET_OVER points."""
    out = list(found)
    for k, number in enumerate(sets):
        if k + 1 < len(sets) and sets[k + 1] == number:
            continue
        final = parse_score((given[number - 1] if number <= len(given) else None) or "")
        before = [j for j in range(k) if sets[j] == number]
        one, two = map(int, final.split("-")) if final else (0, 0)
        if not final and before:
            one, two = running_score([found[j] for j in before], [number] * len(before))[-1]
            one, two = (one + (found[k - 1][1] == 1), two + (found[k - 1][1] == 2)) if max(one, two) >= SET_OVER else (0, 0)
        if one != two:
            out[k] = (1 if one > two else 2, None)
    return out


def target(number: int, given: str | None = None) -> int:
    """The points set `number` was played to: 15 in the fifth, or when its `given` final score ("15-9") ends at 15 two up or past
    it two apart; else 25, a recording cut short of the set's end included (the page's `targetOf`)."""
    final = parse_score(given or "")
    if number == TIE_BREAK_SET:
        return SHORT_SET
    lost, won = sorted(map(int, final.split("-"))) if final else (0, 0)
    short = won - lost >= 2 if won == SHORT_SET else SHORT_SET < won < SET_POINTS and won - lost == 2
    return SHORT_SET if short else SET_POINTS


def target_in(page: dict, number: int) -> int:
    """The points set `number` of the page's match was played to."""
    return target(number, _given(page, number))


def _given(page: dict, number: int) -> str | None:
    scores = page.get("scores") or []
    return scores[number - 1] if number <= len(scores) else None


def ends_set(page: dict, k: int) -> bool:
    """Whether the page's rally `k` ended its set: the next one is of another set or, the recording's last, its score is the
    set's given final one or a won set's; not a recording cut short (the page's `endsSet`)."""
    rallies = page["rallies"]
    number, score = rallies[k]["set"], rallies[k].get("score")
    if k + 1 < len(rallies):
        return rallies[k + 1]["set"] != number
    return bool(score) and ("-".join(map(str, score)) == _given(page, number) or max(score) >= target_in(page, number) and abs(score[0] - score[1]) >= 2)


def set_won(page: dict, k: int) -> tuple[int, list[int]] | None:
    """Who won the set the page's rally `k` ended, and its final score: the given one, else the rally's when it puts the
    rally's winner ahead (counted from winners not all checked, it may not: nobody is told to win then; the page's `setWon`)."""
    rally = page["rallies"][k]
    given = _given(page, rally["set"])
    score = [int(v) for v in given.split("-")] if given else rally.get("score")
    if not ends_set(page, k) or not score or score[0] == score[1]:
        return None
    winner = 1 if score[0] > score[1] else 2
    return (winner, score) if given or winner == rally.get("winner") else None


def is_late(page: dict, number: int, score: list[int], before: list[int]) -> bool:
    """Whether a point making `before` `score` in set `number` was played close, near the set's end."""
    return max(score) >= target_in(page, number) - LATE_BY and abs(score[0] - score[1]) <= 1 and abs(before[0] - before[1]) <= 1


def running_score(found: list[tuple[int | None, int | None]], sets: list[int]) -> list[tuple[int, int]]:
    """Score (team 1, team 2) after each rally, from 0-0 at each set's first rally, from `combine`'s
    winners and missed rallies; a rally without a winner leaves it."""
    out, score, current, missed = [], [0, 0], None, None
    for (winner, after), number in zip(found, sets):
        if number != current:
            score, current = [0, 0], number
        elif missed:
            score[missed - 1] += 1
        if winner:
            score[winner - 1] += 1
        out.append((score[0], score[1]))
        missed = after
    return out


def _finals(page: dict) -> dict[int, tuple[int, int]]:
    """Each set's final points by its number, team 1's first: as given (teams.json's "scores", None for a set not
    given), else from its last rally."""
    last = {r["set"]: tuple(r["score"]) for r in page.get("rallies") or [] if r.get("score")}
    given = {k: parse_score(s or "") for k, s in enumerate(page.get("scores") or [], 1)}
    return {n: tuple(map(int, given[n].split("-"))) if given.get(n) else last[n] for n in sorted(set(last) | {n for n, s in given.items() if s})}


def set_scores(page: dict) -> list[tuple[int, int]]:
    return list(_finals(page).values())


def won_sets(page: dict) -> tuple[int, int]:
    """The sets team 1 then team 2 won (the page's `setsWon`): neither a level one nor one the recording cuts short."""
    last = page["rallies"][-1]["set"] if page.get("rallies") else None
    over = [score for n, score in _finals(page).items() if n != last or _given(page, n) or ends_set({"rallies": [{"set": n, "score": score}]}, 0)]
    return sum(a > b for a, b in over), sum(b > a for a, b in over)


def set_drift(totals: dict[int, tuple[int, int]], given: list[str | None]) -> dict[int, tuple[int, int] | None]:
    """Per set, estimated (`totals`) minus given final score (teams.json's "25-21", team 1 first),
    team 1 then team 2; None when the set's score is not given."""
    out: dict[int, tuple[int, int] | None] = {}
    for number, (one, two) in totals.items():
        final = parse_score(given[number - 1] or "") if number <= len(given) else None
        a, b = map(int, final.split("-")) if final else (0, 0)
        out[number] = (one - a, two - b) if final else None
    return out


def by_rally(frames: list, windows: list[tuple[int, int]], lead: int) -> list[list]:
    """The items (frames, or tuples starting with their frame) of each rally window, started `lead`
    frames early as actions.classify's."""
    out: list[list] = [[] for _ in windows]
    for item in frames:
        frame = item[0] if isinstance(item, tuple) else item
        k = rallies.rally_of(frame, windows, lead)
        if k is not None:
            out[k].append(item)
    return out


def points(typed: list[Typed], crossings: list[int], windows: list[tuple[int, int]], lefts: list[int], sets: list[int], fps: float, calibration: Calibration | None, given: list[str | None] | None = None) -> list[dict]:
    """Per rally: its server, the end-of-rally winner and reason, the next rally's server, the
    winner, the team credited with a rally missed after it, its set and the score after it.
    `given`: the sets' final scores (teams.json's)."""
    lead = round(LEAD_S * fps)
    rallies = by_rally(typed, windows, lead)
    lost = [side_lost(r, c, calibration) for r, c in zip(rallies, by_rally(crossings, windows, lead))]
    servers = [team(server_side(r), left) for r, left in zip(rallies, lefts)]
    ends = [team(None if side is None else other(side), left) for (side, _), left in zip(lost, lefts)]
    nexts = next_servers(servers, sets)
    found = set_winners(combine(ends, nexts, windows, fps), sets, given or [])
    out = []
    for (_, reason), server, end, following, (winner, missed), number, score in zip(lost, servers, ends, nexts, found, sets, running_score(found, sets)):
        if winner is None:
            reason = "unknown"
        elif winner != end:
            reason = "next_serve" if winner == following else "set_end"
        out.append({"server": server, "end": end, "next": following, "winner": winner, "missed": missed, "reason": reason, "set": number, "score": score})
    return out


def write_points(path: Path, windows: list[tuple[int, int]], found: list[dict]) -> None:
    """points.csv: each rally's set, server, winner, reason and the score after it."""
    with files.replacing(path, newline="") as f:
        out = csv.writer(f)
        out.writerow(["start_frame", "end_frame", "set", "server", "winner", "reason", "score_1", "score_2"])
        for (start, end), p in zip(windows, found):
            out.writerow([start, end, p["set"], p["server"] or "", p["winner"] or "", p["reason"], *p["score"]])


def summary(found: list[dict], given: list[str | None]) -> list[str]:
    """One line per set: its estimated final score and, when `given` (teams.json's scores), the
    drift from it."""
    totals = {p["set"]: p["score"] for p in found}
    lines = []
    for number, drift in set_drift(totals, given).items():
        one, two = totals[number]
        lines.append(f"Set {number}: {one}-{two} estimated" + ("" if drift is None else f", {given[number - 1]} given, drift {drift[0]:+d} {drift[1]:+d}"))
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description="Find who won each rally and the running score.")
    parser.add_argument("match", type=Path, help="The match's outputs directory (outputs/matches/VIDEO)")
    parser.add_argument("--court", type=Path, help="Court calibration JSON the match was run with")
    parser.add_argument("--fps", type=float, required=True, help="The video's frame rate")
    args = parser.parse_args()

    rows = files.read_csv(args.match / "rallies.csv")
    windows = [(int(r["start_frame"]), int(r["end_frame"])) for r in rows]
    lefts = [int(r.get("left") or 1) for r in rows]
    sets = [int(r.get("set") or 1) for r in rows]
    typed = [(int(r["frame"]), int(r["x"]), int(r["y"]), r["type"], r["side"]) for r in files.read_csv(args.match / "actions.csv")]
    crossings = [int(r["frame"]) for r in files.read_csv(args.match / "net.csv")]
    calibration = Calibration.load(args.court) if args.court else None
    teams_path = args.match / "teams.json"
    given = json.loads(teams_path.read_text(encoding="utf-8")).get("scores") or [] if teams_path.exists() else []
    found = points(typed, crossings, windows, lefts, sets, args.fps, calibration, given)
    write_points(args.match / "points.csv", windows, found)
    print("\n".join(summary(found, given)))
    print(args.match / "points.csv")


if __name__ == "__main__":
    main()
