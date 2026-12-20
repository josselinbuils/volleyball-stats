"""The review's answers moved onto the rally windows of a pipeline rerun: the answers name rallies by
their rallies.csv start (`rally`, `added`, `join`, `winner`, `end`, the rallies checked) and the
automatic reports by their page start, which a rerun moves. Each old rally goes to the new window it
overlaps most; one overlapping none keeps its key (the page then leaves its answers out).

    uv run python -m volleyball_stats.rekey outputs/matches/VIDEO --before BACKUP/rallies.csv --page-before BACKUP/review-data.js --video VIDEO --court COURT_JSON
"""

import argparse
import csv
import shutil
from pathlib import Path

from volleyball_stats import files, review, review_answers, review_questions, scoreboard, web
from volleyball_stats.court import Calibration

Window = tuple[int, int]


def read_windows(path: Path) -> list[Window]:
    with open(path, encoding="utf-8") as f:
        return [(int(r["start_frame"]), int(r["end_frame"])) for r in csv.DictReader(f)]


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


def moved(log: list[dict], before: list[Window], after: list[Window], lead: int, adopted: dict[int, int] | None = None) -> list[dict]:
    """The answers' `log` with their rally starts moved from `before`'s windows to `after`'s; a join
    between two old windows now in one goes. What the answers say of a whole rally (no play, its
    winner, its end) moves only onto a window that is mostly that rally: a false window joined to
    the rally before it is no reason to drop that rally. A rally the review added that the pipeline
    now finds (`adopted`, from `found`) moves whole onto its window, and the split that made it goes."""
    adopted = adopted or {}
    to = overlaps(before, after, lead)
    starts = {s: after[to[k]][0] for k, (s, _) in enumerate(before) if k in to} | adopted

    def mostly(k: int) -> bool:
        (a, b), (c, d) = before[k], after[to[k]]
        return 2 * (min(b, d) - max(a, c) + lead) >= d - c + lead

    whole = {s: after[to[k]][0] for k, (s, _) in enumerate(before) if k in to and mostly(k)} | adopted
    index = {s: k for k, (s, _) in enumerate(before)}

    def key(start: int, moves: dict[int, int] = starts) -> int:
        # The review saved its rally questions' answers `lead` frames after the window's start until 1 Nov.
        if start not in index and start not in adopted and start - lead in index:
            start -= lead
        return moves.get(start, start)

    def joined(start: int) -> bool:
        k = index.get(start)
        return k is not None and k + 1 < len(before) and to.get(k) is not None and to.get(k) == to.get(k + 1)

    def entry(e: dict) -> dict:
        e = dict(e)
        if "added" in e:
            e["added"] = [{**a, "start": key(a["start"])} for a in e["added"]]
        for kind in ("rally", "winner", "pinned", "end", "redo", "referee"):
            if kind in e:
                e[kind] = [{**a, "start": key(a["start"], whole)} for a in e[kind]]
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
            e["split"] = [a for a in e["split"] if a["frame"] not in adopted]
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


def carry(match: Path, old: list[Window], page_before: dict | None, lead: int) -> None:
    """The answers and the comments of `match` moved from the rally windows `old`, a page `page_before` of then, onto those of
    its rallies.csv."""
    new, path = read_windows(match / "rallies.csv"), match / files.ANSWERS
    adopted = found(added_rallies(page_before, old), old, new, lead) if page_before else {}
    if path.exists():
        review_answers.save(path, moved(review_answers.load_log(path), old, new, lead, adopted))
    if (match / review.COMMENTS).exists():
        review.write_comments(match, moved_comments(review.read_comments(match), old, new, lead, adopted))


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
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--court", type=Path, required=True)
    args = parser.parse_args()
    shutil.copy2(args.match / files.ANSWERS, args.match / "identity_answers.before-rekey.json")
    page_before = files.read_js(args.page_before)
    carry(args.match, read_windows(args.before), page_before, round(web.LEAD_S * page_before["fps"]))
    print(f"{carry_reports(args.match, args.video, args.court, page_before)} automatic reports renamed")


if __name__ == "__main__":
    main()
