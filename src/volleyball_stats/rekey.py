"""The review's answers moved onto the rally windows of a pipeline rerun: the answers name rallies by
their rallies.csv start (`rally`, `added`, `join`, `winner`, `end`, the rallies checked) and the
automatic reports by their page start, which a rerun moves. Each old rally goes to the new window it
overlaps most; one overlapping none keeps its key (the page then leaves its answers out). They name touches by their frame,
which a rerun moves too: each goes to the touch found again near it (`retouched`).

    uv run python -m volleyball_stats.rekey outputs/matches/VIDEO --before BACKUP/rallies.csv --page-before BACKUP/review-data.js --video VIDEO --court COURT_JSON
"""

import argparse
import shutil
from pathlib import Path

from volleyball_stats import files, rallies, review, review_answers, review_questions, scoreboard, web
from volleyball_stats.court import Calibration

Window = tuple[int, int]
# A touch found again by a rerun is within this of where it was.
SAME_TOUCH_S = 0.24
# The answers that name a touch, by its frame, and the questions whose id does.
ON_TOUCH, ASKED = ("touch", "action", "receiver", "partner", "wrong"), ("touch", "receiver")


def overlaps(before: list[Window], after: list[Window], lead: int) -> dict[int, int]:
    """Each window of `before` (by index) to the window of `after` it overlaps most, `lead` frames
    before each start included."""
    out = {}
    for k, (a, b) in enumerate(before):
        best = max(((min(b, d) - max(a - lead, c - lead), j) for j, (c, d) in enumerate(after)), default=(0, None))
        if best[0] > 0:
            out[k] = best[1]
    return out


def added_rallies(page: dict, before: list[Window]) -> dict[int, Window]:
    """The page's rallies no window of `before` starts (those the review split off or added between
    two windows): key -> the frames the page showed them on."""
    starts = {a for a, _ in before}
    return {r["key"]: (round(r["start"] * page["fps"]), round(r["end"] * page["fps"])) for r in page["rallies"] if r["key"] not in starts}


def found(added: dict[int, Window], before: list[Window], after: list[Window], lead: int) -> dict[int, int]:
    """The rallies of `added` that a new window of `after`, overlapping no window of `before`, covers:
    key -> that window's start. The pipeline now finds the rally the review had added."""
    def overlap(x: Window, y: Window) -> bool:
        return min(x[1], y[1]) - max(x[0], y[0]) + lead > 0

    out = {}
    for key, extent in added.items():
        new = next((w for w in after if overlap(extent, w) and not any(overlap(old, w) for old in before)), None)
        if new is not None:
            out[key] = new[0]
    return out


def halves(log: list[dict], before: list[Window], after: list[Window], lead: int, adopted: dict[int, int] | None = None) -> tuple[list[Window], list[Window], set[int]]:
    """`before` and `after` cut where the answers' `log` split a rally, each part a rally of its own, and the splits that go: the
    pipeline now parts the rally there itself, the two parts most on two windows of `after`."""
    frames = sorted({a["frame"] for e in log for a in e.get("split", [])} - set(adopted or {}))
    parts = [(a, b) for a, b, k in web.split_at(before, frames) if k is not None]
    to, index = overlaps(parts, after, lead), {a: n for n, (a, _) in enumerate(parts)}
    # A split between two windows is a rally the review added: no part of `before` starts there.
    gone = {f for f in frames if (n := index.get(f)) and n in to and n - 1 in to and to[n] != to[n - 1]}
    return parts, [(a, b) for a, b, k in web.split_at(after, [f for f in frames if f in index and f not in gone]) if k is not None], gone


def moved(log: list[dict], before: list[Window], after: list[Window], lead: int, adopted: dict[int, int] | None = None) -> list[dict]:
    """The answers' `log` with their rally starts moved from `before`'s windows to `after`'s; a join
    between two old windows now in one goes. What the answers say of a whole rally (no play, its
    winner, its end) moves only onto a window that is mostly that rally: a false window joined to
    the rally before it is no reason to drop that rally; it goes when another rally now starts where that one did. A rally
    the review added that the pipeline now finds (`adopted`, from `found`) moves whole onto its window, and the split that
    made it goes. A rally the review split moves part by part (`halves`). Several now one stay checked, with all their touches,
    when each was; else that rally is to check again."""
    adopted = adopted or {}
    # The splits that go take with them which answers came before them.
    log = web.on_parts(log, before)
    before, after, gone = halves(log, before, after, lead, adopted)
    to = overlaps(before, after, lead)
    starts = {s: after[to[k]][0] for k, (s, _) in enumerate(before) if k in to} | adopted

    def mostly(k: int) -> bool:
        (a, b), (c, d) = before[k], after[to[k]]
        return 2 * (min(b, d) - max(a, c) + lead) >= d - c + lead

    whole = {s: after[to[k]][0] for k, (s, _) in enumerate(before) if k in to and mostly(k)} | adopted
    index = {s: k for k, (s, _) in enumerate(before)}
    now = {s for s, _ in after}

    def old(start: int) -> int:
        # The review saved its rally questions' answers `lead` frames after the window's start until 1 Nov.
        return start - lead if start not in index and start not in adopted and start - lead in index else start

    def key(start: int, moves: dict[int, int] = starts) -> int:
        return moves.get(old(start), old(start))

    def another(start: int) -> bool:
        return old(start) in index and old(start) not in whole and old(start) in now

    def joined(start: int) -> bool:
        k = index.get(start)
        return k is not None and k + 1 < len(before) and to.get(k) is not None and to.get(k) == to.get(k + 1)

    def entry(e: dict) -> dict:
        e = dict(e)
        if "added" in e:
            e["added"] = [{**a, "start": key(a["start"])} for a in e["added"]]
        for kind in ("rally", "winner", "pinned", "end", "redo", "referee"):
            if kind in e:
                e[kind] = [{**a, "start": key(a["start"], whole)} for a in e[kind] if not another(a["start"])]
        if "locked" in e:
            e["locked"] = [{**a, "start": key(a["start"])} for a in e["locked"]]
        if "join" in e:
            e["join"] = [{**a, "start": key(a["start"])} for a in e["join"] if not joined(a["start"])]
        for kind in ("checked", "unchecked"):
            if kind in e:
                e[kind] = sorted({key(s) for s in e[kind]})
        # What a rally was when last checked, by its frames: a rerun moves them.
        e.pop("was", None)
        if "split" in e:
            e["split"] = [a for a in e["split"] if a["frame"] not in adopted and a["frame"] not in gone]
        return e

    # The last lock of a rally is the one the page shows (`web.match_data`): several moved onto one window would hide the others' touches.
    locks = {a["start"]: a["touches"] or [] for e in log for a in e.get("locked", [])}
    unplayed = {s for s, play in {a["start"]: a["play"] for e in log for a in e.get("rally", [])}.items() if not play}
    done, parts = set(review_answers.checked(log)), {}
    joins = {a["start"] for e in log for a in e.get("join", [])}
    for k, (s, _) in enumerate(before):
        # A rally the review joined to the one before it is checked with it, under that one's lock.
        if k and before[k - 1][0] in joins & done:
            done.add(s)
        if k in to:
            parts.setdefault(after[to[k]][0], []).append(s)
    again = []
    for new, olds in parts.items():
        real = [s for s in olds if s not in unplayed]
        if len(real) < 2 or not done & set(real):
            continue
        if done >= set(real):
            again.append({"id": "lock", "choice": "locked", "locked": [{"start": new, "touches": [t for s in real for t in locks.get(s, [])]}], "applied": True})
        else:
            again.append({"id": "unlock", "choice": "unlocked", "locked": [{"start": new, "touches": None}], "unchecked": [new], "applied": True})
    return [*(entry(e) for e in log), *again]


def followed(before: list[dict], after: list[dict], named: set[int], given: set[int], near: int) -> dict[int, int]:
    """Where each touch the answers name (`named`, frames) that `after` (actions.csv's rows) no longer has at its frame now is: the
    nearest one new in `after`, one for one, under `near` frames from it, those of its side first. Not onto a frame the review
    itself `given`."""
    old, new = {int(r["frame"]): r["side"] for r in before}, {int(r["frame"]): r["side"] for r in after}
    free = {f: side for f, side in new.items() if f not in old and f not in given}
    pairs = sorted((side != old[a], abs(a - b), a, b) for a in named & (old.keys() - new.keys() - given) for b, side in free.items() if abs(a - b) <= near)
    to: dict[int, int] = {}
    for _, _, a, b in pairs:
        if a not in to and b not in to.values():
            to[a] = b
    return to


def retouched(log: list[dict], before: list[dict], after: list[dict], windows: list[Window], lead: int, near: int) -> list[dict]:
    """The answers' `log` with the touches they name (by their frames in actions.csv's rows `before` the rerun) named where the rows
    `after` it have them (`followed`). One the review gave a player or a type that the rerun no longer finds is a touch all
    the same: it becomes one the review added, in its rally of `windows`. The touches the review added, and those of a rally
    checked (`locked`), stay where they are: the page shows them there."""
    # The rallies as the answers split them.
    windows = [(a, b) for a, b, _ in web.split_at(windows, sorted({a["frame"] for e in log for a in e.get("split", [])}))]
    locks = {a["start"]: a["touches"] or [] for e in log for a in e.get("locked", [])}
    given = {a["frame"] for e in log for a in e.get("added", [])} | {t["frame"] for touches in locks.values() for t in touches}
    who = {a["frame"]: a for e in log for a in e.get("touch", [])}
    kind = {a["frame"]: a["type"] for e in log for a in e.get("action", []) if "type" in a}
    named = {a["frame"] for e in log for k in ON_TOUCH for a in e.get(k, [])} | {a["cause"] for e in log for a in e.get("action", []) if a.get("cause")}
    to = followed(before, after, named, given, near)
    held = {int(r["frame"]) for r in after} | given
    lost = {}
    for row in before:
        frame, said = int(row["frame"]), who.get(int(row["frame"]))
        rally, team, what = rallies.rally_of(frame, windows, lead), said["team"] if said else row.get("team"), kind.get(frame, row["type"])
        real = said["identity"] is not None if said else frame in kind
        if frame not in held and frame not in to and real and rally is not None and team and what not in web.NO_PLAYER:
            lost[frame] = {"start": windows[rally][0], "frame": frame, "team": int(team), "type": what}

    def renamed(qid: str) -> str:
        asked, _, frame = qid.partition(":")
        return f"{asked}:{to[int(frame)]}" if asked in ASKED and frame.isdigit() and int(frame) in to else qid

    def entry(e: dict) -> dict:
        e = {**e, "id": renamed(e["id"])} if "id" in e else dict(e)
        for k in ON_TOUCH:
            if k in e:
                again = [lost.pop(a["frame"]) for a in e[k] if a["frame"] in lost]
                e[k] = [{**a, "frame": to.get(a["frame"], a["frame"]), **({"cause": to.get(a["cause"], a["cause"])} if a.get("cause") else {})} for a in e[k]]
                if again:
                    e["added"] = [*e.get("added", []), *again]
        return e

    return [entry(e) for e in log]


def renamed_reports(before: dict, after: dict, texts: dict[int, list[str]] | None = None, crossed: list[int] | None = None) -> dict[str, str]:
    """The automatic reports' keys of page `before` (its data.js MATCH) to those of
    page `after` (`web.match_data`'s): the same reason on the rally it overlaps most. Those read off the score board's
    `texts` and the ball's net crossings (`crossed`) with them."""
    def windows(page: dict) -> list[Window]:
        return [(round(r["start"] * 100), round(r["end"] * 100)) for r in page["rallies"]]

    def reports(page: dict) -> dict[tuple[str, int], str]:
        """Each report's key by its reason and rally."""
        # All the rallies as checked: a set played over is told of those alone.
        out = review_questions.unusual(page, {r.get("key") for r in page["rallies"]})
        out += review_questions.board_still(page, texts) if texts else []
        out += review_questions.not_over(page, crossed) if crossed is not None else []
        # A report sits at its rally's start or end, one on a touch inside it.
        edges = {t: k for k, r in enumerate(page["rallies"]) for t in (r["start"], r["end"])}
        inside = lambda t: next((k for k, r in enumerate(page["rallies"]) if r["start"] <= t <= r["end"]), None)  # noqa: E731
        return {(r["kind"], k): r["key"] for r in out if (k := edges.get(r["time"], inside(r["time"]))) is not None}

    # `unusual` reads a page as data.js holds it: people by str, where `match_data` has int.
    after = {**after, "people": {str(p): q for p, q in (after.get("people") or {}).items()}}
    to = overlaps(windows(before), windows(after), 0)
    new = reports(after)
    return {key: new[kind, to[k]] for (kind, k), key in reports(before).items() if k in to and (kind, to[k]) in new}


def with_reports(log: list[dict], keys: dict[str, str]) -> list[dict]:
    """The answers' `log` with the report keys in its ids renamed by `keys`."""
    def renamed(qid: str) -> str:
        if not qid.startswith("report:"):
            return qid
        return "report:" + "+".join(keys.get(k, k) for k in qid.removeprefix("report:").split("+"))

    return [{**e, "id": renamed(e["id"])} for e in log]


def moved_comments(comments: dict[int, str], before: list[Window], after: list[Window], lead: int, adopted: dict[int, int] | None = None) -> dict[int, str]:
    """The review's `comments` (by rally key) moved from `before`'s windows to `after`'s: two landing
    on one window are joined; one on no window of `before` (a rally the review started) stays, but
    on its window when the pipeline now finds it (`adopted`)."""
    adopted = adopted or {}
    to = overlaps(before, after, lead)
    index = {s: k for k, (s, _) in enumerate(before)}
    out: dict[int, str] = {}
    for key, text in sorted(comments.items()):
        k = index.get(key)
        new = after[to[k]][0] if k in to else adopted.get(key, key)
        out[new] = f"{out[new]}\n{text}" if new in out else text
    return out


def carry(match: Path, old: list[Window], page_before: dict | None, lead: int, touches: Path | None = None, fps: float = 50.0) -> None:
    """The answers and the comments of `match` moved from the rally windows `old`, a page `page_before` of then, onto those of
    its rallies.csv; from the `touches` of then (their actions.csv), onto those of its own."""
    new, path = files.read_windows(match / "rallies.csv"), match / files.ANSWERS
    adopted = found(added_rallies(page_before, old), old, new, lead) if page_before else {}
    log = review_answers.load_log(path)
    if path.exists():
        log = moved(log, old, new, lead, adopted)
        if touches and touches.exists():
            log = retouched(log, files.read_csv(touches), files.read_csv(match / "actions.csv"), new, lead, round(SAME_TOUCH_S * fps))
        review_answers.save(path, log)
    if (match / review.COMMENTS).exists():
        parts, cut, _ = halves(log, old, new, lead, adopted)
        review.write_comments(match, moved_comments(review.read_comments(match), parts, cut, lead, adopted))


def carry_reports(match: Path, video: Path, court: Path, page_before: dict) -> int:
    """The automatic reports answered on `page_before` named as on the page the match now gives, its answers moved (`carry`):
    how many of its reports have a new name."""
    path, calibration = match / files.ANSWERS, Calibration.load(court)
    if not path.exists():
        return 0
    page, _ = web.match_data(match, video, calibration)
    keys = renamed_reports(page_before, page, scoreboard.load(match), review_questions.crossings(match, calibration, page_before["fps"]))
    review_answers.save(path, with_reports(review_answers.load_log(path), keys))
    return len(keys)


def main() -> None:
    parser = argparse.ArgumentParser(description="Move the review's answers onto the rally windows of a pipeline rerun.")
    parser.add_argument("match", type=Path)
    parser.add_argument("--before", type=Path, required=True, help="rallies.csv before the rerun")
    parser.add_argument("--page-before", type=Path, required=True, help="The review page's data.js before the rerun")
    parser.add_argument("--touches-before", type=Path, help="actions.csv before the rerun: the answers on its touches move too")
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--court", type=Path, required=True)
    args = parser.parse_args()
    shutil.copy2(args.match / files.ANSWERS, args.match / "identity_answers.before-rekey.json")
    page_before = files.read_js(args.page_before)
    carry(args.match, files.read_windows(args.before), page_before, round(web.LEAD_S * page_before["fps"]), args.touches_before, page_before["fps"])
    print(f"{carry_reports(args.match, args.video, args.court, page_before)} automatic reports renamed")


if __name__ == "__main__":
    main()
