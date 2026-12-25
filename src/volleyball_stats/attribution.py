"""Contact attribution: the player track that touched the ball at each typed contact.

The toucher is the track of the contact's side (actions.py; a block's side is the blocker's) whose
box is nearest to the ball at the contact frame, in box heights so near and far players compare.
A contact played above the head (serve, attack, block) may lie up to an arm above the box: the
detector leaves the blurred hitting arm out. A track the detector drops for a few frames around the
contact (blur, a teammate in front) stays a candidate, its box interpolated over the gap, unless its
feet stand clearly on the other side of the net then: a track that swapped players across the net.
For the same reason a track of the other side whose feet stand well inside the contact's side is a
candidate. A ball inside two boxes goes to the bigger one, the player nearer the camera. Floor and
net contacts have no player. For touches below the head, `by_wrists` then reorders the candidates
near the ball by the players' wrists (pose); on footage of `ranker.MIN_HEIGHT` rows or more, the learned order (`ranker`)
reorders those of every touch by their whole pose instead. Two candidates about as near the ball make the pick a
doubt, asked in the review. See benchmarks/attribution/README.md for the numbers behind the constants.

    uv run python -m volleyball_stats.attribution ACTIONS_CSV PLAYERS_CSV --fps FPS [--out DIR]
"""

import argparse
import csv
import gc
import json
from collections.abc import Callable
from pathlib import Path

import numpy as np

from volleyball_stats import contacts, decode, files, jobs, ranker, tables
from volleyball_stats.actions import LATE_FLIGHT_S, POSE_MODEL, Typed
from volleyball_stats.court import Calibration
from volleyball_stats.players import Row

NO_PLAYER = {"floor", "net"}
ABOVE_HEAD = {"serve", "attack", "block"}
# Box heights the ball may be above an above-the-head toucher's box.
REACH = 0.5
# Seconds a track may be missing on each side of the contact frame and stay a candidate.
GAP_S = 0.17
# A candidate whose feet stand over SIDE_M meters past the net on the other side at the contact
# frame is out: its track kept the side of the player it followed first.
SIDE_M = 0.5
# A track of the other side whose feet stand over CROSS_M meters inside the contact's side at the
# contact frame is a candidate: it swapped players at the net (first ASPOM match: 4 more of the 135
# touches answered right).
CROSS_M = 1.0
# A next candidate under DOUBT box heights farther from the ball than the toucher makes a doubt.
DOUBT = 0.05
# A touch whose nearest candidate stands over FAR box heights from the ball is none: the ball
# changing course with no player at it, mostly out of the frame and back (first ASPOM match: 16 of
# the 22 touches the review said were none, none of the 116 it confirmed).
FAR = 0.5
# A touch with the ball at FEET or lower of its nearest candidate's box height is a bounce beside
# them (first ASPOM match, checked rallies: 7 false, no real one; at 0.85, 8 and 4).
FEET = 0.9
# Touches below the head (`ranker.BELOW_HEAD`, `by_wrists`): a candidate whose wrists (pose keypoints over WRIST_CONF, of
# the pose box overlapping the track's by WRIST_IOU or more, frames t-1..t+1) all stand over
# WRIST_VETO box heights from the ball goes last; among the others within WRIST_MARGIN box heights
# of the nearest, the one whose wrists come nearest to the ball wins (`wrist_order`).
WRIST_VETO, WRIST_MARGIN, WRIST_CONF, WRIST_IOU = 0.4, 0.2, 0.7, 0.5
# Metres from the ball's 3D place beyond which a candidate's distance says no more (`court_metres`).
COURT_MAX_M = 6.0
# The pose model sees a square of POSE_CROP frame heights around the ball.
POSE_CROP = 0.74

Box = tuple[float, float, float, float]
Candidate = tuple[float, float, int]


def read_players(path: Path, share: Callable[[float], None] = lambda _: None) -> list[Row]:
    """Rows of a CSV written by players.write_csv; the share of the file read told as it goes."""
    try:
        t = tables.players(path, share)
    except ValueError:
        with open(path, encoding="utf-8") as f:
            return [
                Row(int(r["frame"]), int(r["track"]), tuple(float(r[k]) for k in ("x1", "y1", "x2", "y2")), float(r["conf"]),
                    (float(r["feet_x"]), float(r["feet_y"])), (float(r["court_x"]), float(r["court_y"])), r["team"])
                for r in csv.DictReader(f)
            ]
    column = lambda name: t[name].tolist()  # noqa: E731
    # Millions of rows, none ever garbage: collecting while they are made took 3.5 s of 5.5 (18 Nov).
    collecting = gc.isenabled()
    gc.disable()
    try:
        return list(map(Row, column("frame"), column("track"), zip(*map(column, ("x1", "y1", "x2", "y2"))), column("conf"), zip(column("feet_x"), column("feet_y")), zip(column("court_x"), column("court_y")), column("team")))
    finally:
        if collecting:
            gc.enable()


def distance(ball: tuple[float, float], box: Box, reach: float = 0.0) -> float:
    """Ball to box in box heights, 0 inside; the box reaches `reach` heights above its top."""
    x1, y1, x2, y2 = box
    h = y2 - y1
    return float(np.hypot(max(0, x1 - ball[0], ball[0] - x2), max(0, y1 - reach * h - ball[1], ball[1] - y2))) / h


def box_at(boxes: dict[int, Box], frame: int, gap: int) -> Box | None:
    """A track's box at `frame`: its own, else interpolated between its nearest boxes within `gap`
    frames, else the nearest one; None when it has none that close."""
    if frame in boxes:
        return boxes[frame]
    before = next((f for f in range(frame - 1, frame - gap - 1, -1) if f in boxes), None)
    after = next((f for f in range(frame + 1, frame + gap + 1) if f in boxes), None)
    if before is None or after is None:
        return boxes.get(before if after is None else after)
    a, b = np.array(boxes[before]), np.array(boxes[after])
    return tuple((a + (b - a) * (frame - before) / (after - before)).tolist())


def tracks(rows: list[Row]) -> dict[int, tuple[str, dict[int, Box]]]:
    """Track -> (team, frame -> box)."""
    out: dict[int, tuple[str, dict[int, Box]]] = {}
    for r in rows:
        out.setdefault(r.track, (r.team, {}))[1][r.frame] = r.box
    return out


def court_x(xs: dict[int, float], frame: int, gap: int) -> float | None:
    """A track's feet court x at `frame`, else at its nearest frame within `gap`."""
    for d in range(gap + 1):
        for f in (frame - d, frame + d):
            if f in xs:
                return xs[f]
    return None


def ranked(typed: list[Typed], rows: list[Row], fps: float) -> list[list[Candidate]]:
    """Each contact's candidates, nearest first: (distance with the reach, plain distance, track);
    none for the floor and the net. Equal distances go to the bigger box: a ball inside two boxes
    is mostly the front player's (first ASPOM match: 93 of the 135 touches answered right, against
    85 for the track number)."""
    by_track, gap = tracks(rows), round(GAP_S * fps)
    feet: dict[int, dict[int, float]] = {}
    for r in rows:
        feet.setdefault(r.track, {})[r.frame] = r.court[0]
    out = []
    # Scans every track per contact, O(tracks × contacts); index the tracks by frame if a
    # whole match is slow.
    for frame, x, y, kind, side in typed:
        reach = REACH if kind in ABOVE_HEAD else 0.0
        found = []
        # Feet court x times `inward` is positive inside the contact's side.
        inward = -1 if side == "left" else 1
        for track, (team, boxes) in by_track.items():
            box = None if kind in NO_PLAYER else box_at(boxes, frame, gap)
            if box is None:
                continue
            at = court_x(feet[track], frame, gap)
            if (at is None or at * inward >= -SIDE_M) if team == side else (at is not None and at * inward > CROSS_M):
                found.append((distance((x, y), box, reach), distance((x, y), box), box[1] - box[3], track))
        out.append([(d, plain, track) for d, plain, _, track in sorted(found)])
    return out


def wrist_distance(ball: tuple[float, float], box: Box, poses: list[list[tuple[Box, np.ndarray]]]) -> float | None:
    """Box heights from the ball to the nearest confident wrist of the pose detection matching `box`
    in each of `poses`' frames (box, 17 keypoints x, y, confidence); None when none is seen."""
    found = []
    for frame in poses:
        overlaps = [ranker.iou(box, b) for b, _ in frame]
        if overlaps and max(overlaps) >= WRIST_IOU:
            points = frame[int(np.argmax(overlaps))][1][[9, 10]]
            found += [float(np.hypot(px - ball[0], py - ball[1])) for px, py, conf in points if conf >= WRIST_CONF]
    return min(found) / (box[3] - box[1]) if found else None


def court_metres(place: np.ndarray | None, frame: int, found: list[Candidate], feet: dict[int, dict[int, tuple[float, float]]], gap: int) -> dict[int, float]:
    """Each candidate's metres on the court from the ball's `place` (`ball3d.flight_places`) over the
    nearest one's, at most COURT_MAX_M; 0 when the place or a candidate's feet are not known."""
    if place is None:
        return {c[2]: 0.0 for c in found}
    apart = {}
    for c in found:
        at = next((feet[c[2]][f] for d in range(gap + 1) for f in (frame - d, frame + d) if f in feet.get(c[2], {})), None)
        apart[c[2]] = None if at is None else float(np.hypot(at[0] - place[0], at[1] - place[1]))
    nearest = min((d for d in apart.values() if d is not None), default=0.0)
    return {k: 0.0 if d is None else min(d - nearest, COURT_MAX_M) for k, d in apart.items()}


def feet_on_court(rows: list[Row]) -> dict[int, dict[int, tuple[float, float]]]:
    """Track -> frame -> feet on the court."""
    out: dict[int, dict[int, tuple[float, float]]] = {}
    for r in rows:
        out.setdefault(r.track, {})[r.frame] = r.court
    return out


def by_wrists(
    video: Path,
    typed: list[Typed],
    candidates: list[list[Candidate]],
    rows: list[Row],
    fps: float,
    cache: Path | None = None,
    learned: dict | None = None,
    places: dict[int, np.ndarray] | None = None,
    widths: dict[int, float] | None = None,
    calibration: Calibration | None = None,
    share: jobs.Share = jobs.quiet,
    sure: dict[int, float] | None = None,
    ball: np.ndarray | None = None,
) -> list[list[Candidate]]:
    """`candidates` reordered by the wrists for touches below the head (see WRIST_VETO), or, with a
    `learned` ranker (ranker.py), every touch's by its scores, the ball's 3D `places` by frame and
    its `widths` in the picture (ballsize.py, with the `calibration`) and its track (`ball`, contacts.read_track) among them; YOLO pose on a crop
    around the ball, kept in `cache` (JSON, by frame and ball place) for the next runs. First ASPOM
    match: 97 -> 104 of the 135 touches answered. The share of the frames the poses need read is told to `share` as it goes.
    With a `learned` ranker, `sure` gets each ranked touch's first candidate's softmax share, by frame (`ranker.sure`)."""
    by_track, gap = tracks(rows), round(GAP_S * fps)
    kept = json.loads(cache.read_text(encoding="utf-8")) if cache and cache.exists() else {}
    posed = lambda kind, found: len(found) >= 2 and (learned is not None or kind in ranker.BELOW_HEAD)  # noqa: E731
    wanted = [(frame, x, y) for (frame, x, y, kind, _), found in zip(typed, candidates) if posed(kind, found) and f"{frame}:{x}:{y}" not in kept]
    if wanted:
        from volleyball_stats.tools import yolo

        YOLO = yolo()
        kept.update(poses_of(YOLO(str(POSE_MODEL)), video, wanted, share))
        if cache:
            files.write_text(cache, json.dumps(kept, separators=(",", ":")))
    else:
        share(1.0)
    if learned is None:
        out = []
        for (frame, x, y, kind, _), found in zip(typed, candidates):
            if posed(kind, found):
                poses = read_poses(kept, frame, x, y)
                found = wrist_order(found, {c[2]: wrist_distance((x, y), box_at(by_track[c[2]][1], frame, gap), poses) for c in found})
            out.append(found)
        return out
    out = []
    for (frame, *_), found, columns in zip(typed, candidates, features(typed, candidates, rows, fps, kept, places, widths, calibration, ball)):
        if columns is not None:
            scored = ranker.scores(learned, columns)
            if sure is not None:
                sure[frame] = ranker.sure(scored)
            found = [found[k] for k in np.argsort(-scored, kind="stable")]
        out.append(found)
    return out


def read_poses(kept: dict[str, list], frame: int, x: int, y: int) -> list[list[tuple[Box, np.ndarray]]]:
    """The poses `by_wrists` keeps of a touch, by frame."""
    return [[(tuple(b), np.array(k)) for b, k in f] for f in kept.get(f"{frame}:{x}:{y}", [])]


def features(
    typed: list[Typed], candidates: list[list[Candidate]], rows: list[Row], fps: float, kept: dict[str, list],
    places: dict[int, np.ndarray] | None = None, widths: dict[int, float] | None = None, calibration: Calibration | None = None, ball: np.ndarray | None = None,
) -> list[np.ndarray | None]:
    """What the learned order reads of each touch's candidates (`ranker.features` then `ranker.body`, a row each), None
    with fewer than two: `kept` the poses, the rest as `by_wrists` takes it."""
    from volleyball_stats import ballsize

    by_track, gap = tracks(rows), round(GAP_S * fps)
    feet = feet_on_court(rows) if places or widths else {}
    depth = ballsize.Depth(calibration, feet, gap) if widths and calibration is not None else None
    moves = [round(s * fps) for s in ranker.MOVES_S]
    out: list[np.ndarray | None] = []
    for (frame, x, y, kind, side), found in zip(typed, candidates):
        if len(found) < 2:
            out.append(None)
            continue
        poses = read_poses(kept, frame, x, y)
        boxes = {c[2]: box_at(by_track[c[2]][1], frame, gap) for c in found}
        tallest = max(b[3] - b[1] for b in boxes.values())
        metres = court_metres((places or {}).get(frame), frame, found, feet, gap)
        sized = depth.misfits(widths.get(frame), x, y, frame, kind, [c[2] for c in found]) if depth else None
        speeds = ball_speeds(ball, frame, fps)
        out.append(np.array([
            [
                *ranker.features((x, y), kind, c, found[0][0], k, boxes[c[2]], tallest, wrist_distance((x, y), boxes[c[2]], poses), by_track[c[2]][0] == side, (frame - min(by_track[c[2]][1])) / fps, metres[c[2]], sized and sized[c[2]]),
                *ranker.body((x, y), boxes[c[2]], poses, speeds, [by_track[c[2]][1].get(frame + m) for m in moves]),
            ]
            for k, c in enumerate(found)
        ]))
    return out


def ball_speeds(ball: np.ndarray | None, frame: int, fps: float) -> np.ndarray:
    """The `ball`'s pixels over ranker.SPEED_OVER_S before the touch at `frame`, then after it; 0 where it is not seen."""
    out, window = np.zeros((2, 2)), round(ranker.SPEED_S * fps)
    for k, (a, b) in enumerate([(frame - window, frame), (frame + 1, frame + 1 + window)]) if ball is not None else ():
        frames = np.arange(max(0, a), min(len(ball), b))
        found = contacts.fit_velocity(frames, ball[frames]) if len(frames) else None
        if found:
            out[k] = found[0] * fps * ranker.SPEED_OVER_S
    return out


def poses_of(model, video: Path, wanted: list[tuple[int, int, int]], share: jobs.Share = jobs.quiet) -> dict[str, list]:
    """The poses round the ball (`poses_in`) of each (frame, ball x, y) in `wanted` on its frame and those either side, by
    "frame:x:y", the video read in one pass, the share of its frames told to `share`."""
    touches, size = sorted(set(wanted)), decode.size(video)
    squares: dict[int, list[decode.Box]] = {}
    whose: dict[int, list[str]] = {}
    for frame, x, y in touches:
        for f in range(max(0, frame - 1), frame + 2):
            squares.setdefault(f, []).append(square(x, y, *size))
            whose.setdefault(f, []).append(f"{frame}:{x}:{y}")
    out: dict[str, list] = {f"{frame}:{x}:{y}": [] for frame, x, y in touches}
    seen = jobs.every(len(squares), share)
    for done, (frame, parts) in enumerate(decode.crops(video, squares)):
        for key, (x0, y0, _, _), part in zip(whose[frame], squares[frame], parts):
            out[key].append(poses_in(model, part, x0, y0))
        seen(done)
    share(1.0)
    return out


def square(x: int, y: int, width: int, height: int) -> decode.Box:
    """The part of a `width` x `height` frame around the ball (`x`, `y`) the poses are read on."""
    side = min(round(POSE_CROP * height), width, height)
    x0, y0 = min(max(0, x - side // 2), width - side), min(max(0, y - side // 2), height - side)
    return x0, y0, x0 + side, y0 + side


def poses_in(model, part: np.ndarray, x0: int, y0: int) -> list[tuple[list[float], list[list[float]]]]:
    """YOLO pose on the `part` of a frame at (`x0`, `y0`): its boxes and 17 keypoints (x, y,
    confidence), in the frame's pixels."""
    result = model.predict(part, imgsz=1280, conf=0.1, verbose=False)[0]
    keypoints = result.keypoints.data.cpu().numpy() + np.array([x0, y0, 0])
    boxes = result.boxes.xyxy.cpu().numpy() + np.array([x0, y0, x0, y0])
    return [(np.round(b, 1).tolist(), np.round(k, 2).tolist()) for b, k in zip(boxes, keypoints)]


def wrist_order(found: list[Candidate], wrists: dict[int, float | None]) -> list[Candidate]:
    """`found` (nearest first) with the candidates whose wrists all stand over WRIST_VETO from the
    ball last, and the others within WRIST_MARGIN of the nearest of them by their wrists' distance,
    those with none seen after; unless the ball lies inside that nearest box and its wrists are not
    seen (hands above the head, out of the box)."""
    kept = [c for c in found if wrists[c[2]] is None or wrists[c[2]] <= WRIST_VETO]
    if not kept:
        return found
    close = [c for c in kept if c[0] - kept[0][0] <= WRIST_MARGIN]
    if close[0][0] > 0 or wrists[close[0][2]] is not None:
        close.sort(key=lambda c: (wrists[c[2]] is None, wrists[c[2]] or 0.0, c[0]))
    return close + [c for c in kept if c not in close] + [c for c in found if c not in kept]


def unreached(typed: list[Typed], rows: list[Row], fps: float, crossings: list[int] | None = None) -> set[int]:
    """Frames of the contacts typed as touches with candidates, none within FAR of the ball or with
    the ball at the nearest one's feet; not a serve whose ball then crosses the net (`crossings`
    within LATE_FLIGHT_S), whose server may stand out of the frame."""
    by_track, gap = tracks(rows), round(GAP_S * fps)
    flight = LATE_FLIGHT_S * fps

    def at_feet(t: Typed, track: int) -> bool:
        box = box_at(by_track[track][1], t[0], gap)
        return box is not None and t[2] >= box[1] + FEET * (box[3] - box[1])

    def sent_over(t: Typed) -> bool:
        return t[3] == "serve" and any(t[0] < c <= t[0] + flight for c in crossings or [])

    return {t[0] for t, c in zip(typed, ranked(typed, rows, fps)) if c and not sent_over(t) and (c[0][0] > FAR or at_feet(t, c[0][2]))}


def gap_to_next(candidates: list[Candidate]) -> float | None:
    """Box heights between the toucher's distance to the ball and the next candidate's; None alone."""
    return candidates[1][0] - candidates[0][0] if len(candidates) > 1 else None


def attribute(typed: list[Typed], rows: list[Row], fps: float) -> list[int | None]:
    """The track that touched each contact, None for the floor, the net or no candidate."""
    return [c[0][2] if c else None for c in ranked(typed, rows, fps)]


def main() -> None:
    parser = argparse.ArgumentParser(description="Attribute each typed contact to a player track.")
    parser.add_argument("actions", type=Path, help="frame,x,y,type,side CSV from actions.py")
    parser.add_argument("players", type=Path, help="Player tracks CSV from players.py")
    parser.add_argument("--fps", type=float, required=True)
    parser.add_argument("--out", type=Path, default=Path("outputs"))
    args = parser.parse_args()

    typed = [(int(r["frame"]), int(r["x"]), int(r["y"]), r["type"], r["side"]) for r in files.read_csv(args.actions)]
    found = attribute(typed, read_players(args.players), args.fps)
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{args.actions.stem.removesuffix('_actions')}_attribution.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["frame", "x", "y", "type", "side", "track"], *([*t, "" if k is None else k] for t, k in zip(typed, found))])
    print(f"{sum(k is not None for k in found)}/{len(typed)} contacts attributed -> {path}")


if __name__ == "__main__":
    main()
