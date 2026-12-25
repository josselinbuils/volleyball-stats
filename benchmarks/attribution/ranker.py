"""Train the learned candidate order (volleyball_stats.ranker) on the review's touch answers of the
matches given and the labelled school clips, score it with each match held out in turn (FOLDS fits at most, several
matches together past it; each set with fewer matches than FOLDS) against the rule (attribution.by_wrists without it), then write the weights fit
on everything (`--write`: to src/volleyball_stats/attribution_ranker.json, or the path given; the app's "Réanalyser"
gives the outputs folder's learned/ranker.json). The app's training is also told from the weights in place on the newest
match new to them (`NEW`, `trainings.settle`): it replaces nothing when it clearly loses to them there, and the ones of
before come back when those in place do.

    uv run --group bench python benchmarks/attribution/ranker.py outputs/matches/2026-10-29-aspom-1-vs-aspom-2:data/matches/2026-10-29-aspom-1-vs-aspom-2/2026-10-29-aspom-1-vs-aspom-2.mp4:outputs/matches/2026-10-29-aspom-1-vs-aspom-2/court.json [--clips side_club side_long side_holdout] [--write]

The poses are kept in outputs/benchmarks/ranker/ (first run: about a second per touch). Run by the app's update
(`learn.train`), it tells its share done (`jobs.tell`): the touches read, weighted by what is not kept yet, then the fits.
"""

import argparse
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import bench  # noqa: E402

from volleyball_stats import actions, attribution, ball3d, ballsize, contacts, decode, files, identity, jobs, ranker, trainings  # noqa: E402
from volleyball_stats.court import Calibration  # noqa: E402

CACHE = Path("outputs/benchmarks/ranker")
# VB_NO_WIDTH=1: the features without the ball's width, to compare.
NO_WIDTH = bool(os.environ.get("VB_NO_WIDTH"))
# What its share weighs, in seconds on the M4 (10 Dec): a match's tables read and its features made, a touch's ball
# width and its poses where none is kept yet (`work`; 0.6 and 1 s through a whole match, 2.2 s a pose for a touch here
# and there), a school clip, and the fits by match.
READ_S, WIDTH_S, POSE_S, CLIP_S, FITS_S = 6.0, 0.7, 1.5, 0.5, 4.0
# The fits held out, at most: the training does not grow with the square of the matches.
FOLDS = 5
# A match's held-out scores, in its folder (`learn.RANKER`).
SUMMARY = "ranker.json"
# Its name in the trainings' history.
NAME = "order"
# A match is new to an order with this many touches it was not fit on (a review goes on over several trainings): fewer
# tell two orders apart by chance only. The order in place may have been fit on the match's other touches,
# which hardly favours it (fit on a whole match it credits no more of it: 873 of 957 against 877 without, 12 Dec); told
# on the new touches alone if it comes to matter.
NEW = 100


def candidates_features(
    video: Path, typed: list, rows: list, fps: float, cache: Path, places: dict | None = None, widths: dict | None = None, calibration: Calibration | None = None, ball: np.ndarray | None = None, share: jobs.Share = jobs.quiet
) -> tuple[list, list, list]:
    """Each touch's candidates, their columns as by_wrists reads them (the ball's `widths` with the `calibration`, its track),
    and the rule's order; the share of the poses made told to `share`."""
    found = attribution.ranked(typed, rows, fps)
    # The poses of every touch with two candidates or more, kept for the next runs.
    attribution.by_wrists(video, typed, found, rows, fps, cache, learned={"w": [0.0], "mean": [0.0], "std": [1.0]}, share=share)
    rule = attribution.by_wrists(video, typed, found, rows, fps, cache)
    kept = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    return found, attribution.features(typed, found, rows, fps, kept, places, widths, calibration, ball), rule


def answered(match: Path) -> tuple[list, dict, list]:
    """A match's touches answered in its review as actions.csv types them, who each answer names, and identities.csv's table."""
    rows_csv = {int(r["frame"]): r for r in files.read_csv(match / "actions.csv")}
    answers = json.loads((match / "identity_answers.json").read_text(encoding="utf-8"))
    table = identity.read_identities(match / "identities.csv")
    given = identity.named(table, identity.read_names(match))
    by_name = {(team, g["name"]): n for (team, n), g in given.items() if g.get("name")}
    last = {a["frame"]: a for a in answers["touch"] if a["frame"] in rows_csv and a["identity"] is not None}
    truth = {f: (a["team"], by_name.get((a["team"], a.get("name")), a["identity"])) for f, a in last.items()}
    return [(f, int(rows_csv[f]["x"]), int(rows_csv[f]["y"]), rows_csv[f]["type"], rows_csv[f]["side"]) for f in sorted(truth)], truth, table


def sized(court: Path | None) -> bool:
    """Whether the ball's width (ballsize.py) is among a match's features: with a lens."""
    return bool(court and Calibration.load(court).lens and not NO_WIDTH)


def new(cache: Path, typed: list) -> int:
    """How many touches of `typed` have nothing kept in `cache` (by frame and ball place) yet."""
    kept = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    return sum(f"{t[0]}:{t[1]}:{t[2]}" not in kept for t in typed)


def seeded(match: Path) -> None:
    """The ball widths and the poses the match's own analysis kept, by the same frame and ball place, put in CACHE beside those
    there: reading a match's again took 8 min."""
    for own, name in ((ballsize.FILE, "widths"), ("wrists.json", "wrists")):
        path = CACHE / f"{match.name}_{name}.json"
        found, kept = files.read_json(match / own, {}), files.read_json(path, {})
        if found.keys() - kept.keys():
            files.write_text(path, json.dumps({**found, **kept}, separators=(",", ":")))


def work(match: Path, court: Path | None = None) -> dict[str, float]:
    """`from_match`'s parts and what each weighs: mostly the touches whose ball width or poses are still to make."""
    typed = answered(match)[0]
    return {
        "read": READ_S,
        "widths": WIDTH_S * new(CACHE / f"{match.name}_widths.json", [t for t in typed if t[3] not in ("floor", "net")]) if sized(court) else 0.0,
        "poses": POSE_S * new(CACHE / f"{match.name}_wrists.json", typed),
    }


def from_match(match: Path, video: Path, court: Path | None = None, share: jobs.Share = jobs.quiet) -> list[dict]:
    """The answered touches of a match: group "MATCH set N"; with its `court`, the ball's 3D places
    are among the features. Its share done (`work`) told to `share` as it goes."""
    fps = decode.fps(video)
    typed, truth, table = answered(match)
    part = jobs.parts(share, work(match, court))
    rows = attribution.read_players(match / "players.csv")
    windows = files.read_windows(match / "rallies.csv")
    every = [(int(r["frame"]), int(r["x"]), int(r["y"]), r["type"], r["side"]) for r in files.read_csv(match / "actions.csv")]
    calibration = Calibration.load(court) if court else None
    places = ball3d.flight_places(every, windows, round(actions.LEAD_S * fps), match / "ball.csv", calibration, fps) if court else None
    part("read")(1.0)
    # The ball's width with a lens: kept beside the poses.
    widths = ballsize.widths(video, typed, match / "ball.csv", fps, CACHE / f"{match.name}_widths.json", part("widths")) if sized(court) else None
    found, feats, rule = candidates_features(video, typed, rows, fps, CACHE / f"{match.name}_wrists.json", places, widths, calibration, contacts.read_track(match / "ball.csv"), part("poses"))
    by_track = defaultdict(list)
    for r in table:
        by_track[r[0]].append(r)
    sets = [(int(r["start_frame"]), r["set"]) for r in files.read_csv(match / "rallies.csv")]
    out = []
    for t, c, x, ru in zip(typed, found, feats, rule):
        if not c:
            continue
        right = [identity.lookup(by_track[k[2]], k[2], t[0]) == truth[t[0]] for k in c]
        group = f"{match.name} set {max((s for s0, s in sets if s0 - round(fps) <= t[0]), default='1')}"
        out.append({"group": group, "frame": t[0], "tracks": [k[2] for k in c], "x": x, "right": right, "rule": ru[0][2]})
    return out


def from_clip(clip: str, share: jobs.Share = jobs.quiet) -> list[dict]:
    """The labelled touches of a school clip (the attribution bench's `truth`); the share of their poses made told to `share`."""
    fps = bench.FPS
    cal = bench.calibration()
    rows = attribution.read_players(Path(f"outputs/benchmarks/players/{clip}_players.csv"))
    touchers = bench.load_touchers(Path(f"benchmarks/attribution/ground_truth/{clip}.csv"))
    ball = contacts.read_track(Path(f"outputs/benchmarks/ball/{clip}_ball.csv"))
    filled = contacts.interpolate(ball)
    typed = []
    for rally in bench.load_contacts(Path(f"benchmarks/contacts/ground_truth/{clip}.csv")):
        given = [(f, round(filled[f, 0]), round(filled[f, 1])) for f in rally["contacts"]]
        typed += [(f, x, y, rally["contacts"][f], side) for f, x, y, _, side in actions.classify_rally(given, rally["net"], fps, bench.NET_X, cal)]
    typed = [t for t in typed if touchers[t[0]]["toucher"] != "none" and t[3] not in attribution.NO_PLAYER]
    found, feats, rule = candidates_features(Path(f"data/benchmarks/{clip}.mp4"), typed, rows, fps, CACHE / f"{clip}_wrists.json", ball=ball, share=share)
    by_track, gap = attribution.tracks(rows), round(attribution.GAP_S * fps)
    out = []
    for t, c, x, ru in zip(typed, found, feats, rule):
        if c:
            right = [bench.matches(attribution.box_at(by_track[k[2]][1], t[0], gap), touchers[t[0]]) for k in c]
            out.append({"group": clip, "tracks": [k[2] for k in c], "x": x, "right": right, "rule": ru[0][2]})
    return out


def pick(model: dict, d: dict) -> int:
    return 0 if d["x"] is None else int(np.argmax(ranker.scores(model, d["x"])))


def trainable(data: list[dict]) -> list[tuple[np.ndarray, int]]:
    return [(d["x"], d["right"].index(True)) for d in data if d["x"] is not None and any(d["right"])]


def credited(model: dict | None, test: list[dict]) -> list[bool]:
    """Whether each touch of `test` is credited right by `model`, by the rule without one."""
    return [bool(d["right"][pick(model, d) if model else d["tracks"].index(d["rule"])]) for d in test]


def folds(data: list[dict], names: list[str]) -> list[set[str]]:
    """The groups of `data` held out together, FOLDS times at most: whole matches (of `names`) with enough of them, so that
    nothing of a match tells its own score, else sets; a school clip with the matches it falls with."""
    of = lambda g: next((n for n in names if g.startswith(f"{n} set ")), g) if len(names) >= FOLDS else g  # noqa: E731
    units = sorted({of(d["group"]) for d in data})
    return [{d["group"] for d in data if of(d["group"]) in units[k::FOLDS]} for k in range(min(FOLDS, len(units)))]


def own(d: dict, folder: Path) -> bool:
    """Whether the touch `d` is of the match in `folder`."""
    return d["group"].startswith(f"{folder.name} set ")


def fit_on(folder: Path) -> int:
    """The touches of this match the order in place was fit on, as its summary says (all of them for one written
    before it said)."""
    found = files.read_json(folder / SUMMARY, {})
    return found.get("fit", found.get("touches", 0))


def settled(folders: list[Path], data: list[dict], write: Path, passed: bool) -> bool | None:
    """`trainings.settle` on the newest match new to the order in place (NEW), whole: the rule, today's fit without it,
    the weights in place and the ones kept aside, the latter back when the former clearly lose to them. Whether today's
    training may replace them; None with nothing to tell it on (no such match, or no other to learn from)."""
    held = next((f for f in reversed(folders) if sum(own(d, f) for d in data) - fit_on(f) >= NEW), None)
    if not held or len(folders) < 2:
        return None
    test, rest = [d for d in data if own(d, held)], trainable([d for d in data if not own(d, held)])
    if not rest:
        return None
    outputs = files.root(held)
    read = lambda path: json.loads(path.read_text(encoding="utf-8"))  # noqa: E731
    right = {"new": credited(ranker.fit(rest), test), "current": credited(read(ranker.weights(held)), test)}
    aside = trainings.previous(outputs, NAME) / write.name
    if aside.exists():
        right["previous"] = credited(read(aside), test)
    none = sum(credited(None, test))
    print(f"{held.name} held out whole: of {len(test)}, rule {none}, " + ", ".join(f"{k} {sum(v)}" for k, v in right.items()))
    return trainings.settle(outputs, NAME, write.parent, held.name, none, right, passed)


def held_orders(folders: list[Path], data: list[dict], to: Path) -> None:
    """Each match's order fit without any of its touches, in TO/MATCH.json."""
    to.mkdir(parents=True, exist_ok=True)
    for folder in folders:
        if rest := trainable([d for d in data if not own(d, folder)]):
            (to / f"{folder.name}.json").write_text(json.dumps(ranker.fit(rest)) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("matches", nargs="*", help="MATCH_DIR:VIDEO[:COURT_JSON], answered in the review (`;` between them on Windows, whose paths hold a `:`)")
    parser.add_argument("--clips", nargs="*", default=["side_club", "side_long", "side_holdout"])
    parser.add_argument("--write", nargs="?", const=ranker.WEIGHTS, type=Path, metavar="PATH", help=f"Write the weights fit on everything to PATH, else {ranker.WEIGHTS}")
    parser.add_argument("--held", type=Path, metavar="DIR", help="Write each match's order fit without it to DIR/MATCH.json (the corrections benchmark's --order)")
    parser.add_argument("--if-better", action="store_true", help="With --write, only when the matches' held-out touches gain on the rule")
    parser.add_argument("--summaries", action="store_true", help="Write each match's held-out scores in its folder's ranker.json (JSON: touches, rule, learned, kept, fit: its touches the weights were fit on)")
    args = parser.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    given = [tuple(map(Path, m.split(os.pathsep))) for m in args.matches]
    folders = [m[0] for m in given]
    for folder in folders:
        seeded(folder)
    # The school clips' tables are their benchmarks': an install without them learns from its matches only.
    clips = [c for c in args.clips if all(Path(f"outputs/benchmarks/{kind}/{c}_{kind}.csv").exists() for kind in ("players", "ball"))]
    # In a terminal its lines are enough.
    part = jobs.parts(
        jobs.quiet if sys.stdout.isatty() else jobs.tell,
        {**{m[0].name: sum(work(m[0], *m[2:]).values()) for m in given}, **{c: CLIP_S for c in clips}, "fits": FITS_S * len(given)},
    )
    data = [d for m in given for d in from_match(*m, share=part(m[0].name))] + [d for c in clips for d in from_clip(c, part(c))]
    if args.held:
        held_orders(folders, data, args.held)
    total, matches = [0, 0, 0], [0, 0, 0]
    each = {f.name: [0, 0, 0] for f in folders}
    held = folds(data, [f.name for f in folders])
    fitted = jobs.every(len(held), part("fits"), 1)
    for k, names in enumerate(held):
        rest = trainable([d for d in data if d["group"] not in names])
        # A single set answered: nothing else to learn from, nothing held out, the weights kept as they are.
        model = ranker.fit(rest) if rest else None
        for g in sorted(names) if model else ():
            test = [d for d in data if d["group"] == g]
            rule, learned = sum(credited(None, test)), sum(credited(model, test))
            print(f"{g:24} {len(test):4} touches: rule {rule:4}, learned {learned:4}")
            total = [total[0] + len(test), total[1] + rule, total[2] + learned]
            # The school clips are 720p: the model runs on the matches' footage only.
            if g not in clips:
                matches = [matches[0] + len(test), matches[1] + rule, matches[2] + learned]
            for name, found in each.items():
                if g.startswith(f"{name} set "):
                    found[:] = [found[0] + len(test), found[1] + rule, found[2] + learned]
        fitted(k)
    print(f"{'held out, all':24} {total[0]:4} touches: rule {total[1]:4}, learned {total[2]:4}")
    kept = bool(args.write) and (not args.if_better or matches[2] > matches[1])
    # The app's training: its weights are the ones its matches' analysis reads.
    if args.write and args.if_better and folders and args.write.resolve() == (files.root(folders[0]) / ranker.LEARNED).resolve():
        told = settled(folders, data, args.write, kept)
        kept = kept if told is None else told
        # The one in use: an older linear one gives way to the code's (`ranker.weights`), nothing to come back to.
        if kept and told and ranker.weights(folders[0]).resolve() == args.write.resolve():
            trainings.keep([args.write], trainings.previous(files.root(folders[0]), NAME))
    if kept:
        args.write.parent.mkdir(parents=True, exist_ok=True)
        args.write.write_text(json.dumps({**ranker.fit(trainable(data)), "touches": len(trainable(data))}) + "\n", encoding="utf-8")
        print(f"{args.write} written")
    elif args.write:
        print(f"{args.write} kept: no gain on the rule held out ({matches[2]} against {matches[1]} of {matches[0]}), or clearly worse than it on a match it never saw")
    if args.summaries:
        for folder in folders:
            found = each[folder.name]
            (folder / SUMMARY).write_text(json.dumps({"touches": found[0], "rule": found[1], "learned": found[2], "kept": kept, "fit": sum(own(d, folder) for d in data) if kept else fit_on(folder)}) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
