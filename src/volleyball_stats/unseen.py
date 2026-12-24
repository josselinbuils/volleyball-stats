"""The touches the ball's track misses or tells twice, read from how the players move.

A touch not shown is looked for where the rally tells one is missing: an attack after a set the other team
then plays or nothing follows, a serve before a rally's first reception, a set between a first touch and its attack too
long after. Their players move all the same: each player of the touch's side at each moment it can be at (how high their
head and feet are against what they are through it, their moves before and after, where they stand, the net's crossing,
the ball where seen) is scored by a small network per kind, the scores compared by a softmax over the players and moments.
The same network tells the real one of two sets, or of two attacks, running (`doubled`).
Trained by `benchmarks/actions/unseen.py` on the reviewed matches (unseen_touch.json beside this module).
"""

import bisect
import json
import os
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple

import numpy as np

from volleyball_stats import ranker, rallies
from volleyball_stats.actions import Typed
from volleyball_stats.attribution import Row
from volleyball_stats.court import Calibration

WEIGHTS = Path(__file__).with_name("unseen_touch.json")
# A folder of weights by match name to use instead (MATCH.json), fit without it, for a benchmark's copy of a match.
OVERRIDE = "UNSEEN_WEIGHTS"
# OVERRIDE's value for a benchmark's run without this step.
OFF = "off"
# The seconds from the touch that tells each kind is missing (after it for an attack, before it for the others) read,
# every STEP_S, and the seconds past a rally's end still read.
SPANS, STEP_S, PAST_S = {"attack": (0.5, 2.6), "serve": (0.6, 2.4), "set": (0.5, 2.6)}, 0.04, 1.0
# The seconds read round them, the share of those a track has to be seen on, the seconds before and after a moment its player is
# compared at, how far back its walk is read, and those its box is smoothed on.
AROUND_S, SEEN, MOVES_S, WALK_S, SMOOTH_S = 0.7, 0.05, (-0.5, -0.3, -0.16, 0.16, 0.3, 0.5), 0.4, 0.1
# The columns, and those of the ball (training hides them on most touches: one is missed where the ball is not seen).
COLUMNS, BALL = 35, slice(28, 32)
# A touch's moment is the one with the most of the softmax within NEAR_S; its player the one with the most within SAME_S.
NEAR_S, SAME_S = 0.1, 0.2
# How sure the moment has to be, by what tells of the missing touch: the other team's low touch after a set, the floor on its
# side, nothing more; a first touch then an attack of the same side LONG_S later or more; a reception first in its rally.
LOW, FIRST, LAST, LONG_S = {"pass", "dig", "relance"}, {"pass", "dig"}, {"attack", "relance"}, 2.4
# A set is at least AFTER_S after its side's first touch.
AFTER_S = 0.3
SURE = {"low": 0.5, "floor": 0.6, "end": 0.6, "long": 0.6, "reception": 0.5}
# Two sets or attacks of a side at most DOUBLE_S apart are one when the network puts DOUBLE of its softmax on one and at most
# HARDLY on the other; the second may be the side's next touch past AGAIN_S, as the same player's second in a row.
DOUBLE_S, AGAIN_S, DOUBLE, HARDLY = 1.1, 0.65, 0.7, 0.2


class Gap(NamedTuple):
    """A missing touch: its kind, what tells it is missing (SURE's), the contact that tells it and its track, the side that
    plays it, the first and last frames it can be at, and whether that contact and the next one are across the net."""

    kind: str
    tells: str
    told: Typed
    by: int | None
    side: str
    first: int
    last: int
    over: bool


def load(match: Path) -> dict | None:
    """The weights for the match folder `match`, None for a run without this step."""
    given = os.environ.get(OVERRIDE)
    if given == OFF:
        return None
    return json.loads((Path(given) / f"{match.name}.json" if given else WEIGHTS).read_text(encoding="utf-8"))


class Moments:
    """The players of a match as `columns` reads them."""

    def __init__(self, rows: list[Row], ball: np.ndarray, crossings: list[int], calibration: Calibration, fps: float) -> None:
        self.ball, self.crossings, self.calibration, self.fps = ball, sorted(crossings), calibration, fps
        seen: dict[int, list[Row]] = {}
        for r in rows:
            seen.setdefault(r.track, []).append(r)
        self.tracks = {}
        for k, found in seen.items():
            found = sorted(found, key=lambda r: r.frame)
            self.tracks[k] = (found[0].team, np.array([r.frame for r in found]), np.array([[*r.box, *r.court] for r in found], float))

    def columns(self, gap: Gap) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(columns, track, frame) of each player and moment the missing touch `gap` can be."""
        frame, u, v = gap.told[:3]
        first, last, side = gap.first, gap.last, gap.side
        empty = np.zeros((0, COLUMNS), np.float32), np.zeros(0, int), np.zeros(0, int)
        if last < first:
            return empty
        step, wide, smooth = (max(1, round(s * self.fps)) for s in (STEP_S, AROUND_S, SMOOTH_S / 2))
        moves, walk = [round(s * self.fps) for s in MOVES_S], round(WALK_S * self.fps)
        at, inward = np.arange(first, last + 1, step), -1 if side == "left" else 1
        around = np.arange(first - wide, last + wide)
        j = at - around[0]
        crossing = next((c for c in self.crossings if min(first, frame) < c <= max(last, frame) + self.fps), None)
        before = np.zeros(len(at)) if crossing is None else (crossing - at) / self.fps
        told_y = float(self.calibration.to_court(np.array([[u, v]], float))[0][1])
        ball = np.full((len(at), 2), np.nan)
        held = at < len(self.ball)
        ball[held] = self.ball[at[held]]
        shown = ~np.isnan(ball[:, 0])
        wait = np.abs(at - frame) / self.fps
        same = np.ones(len(at))
        out, who, when = [], [], []
        for k, (team, frames, values) in self.tracks.items():
            if team != side or frames[-1] < first or frames[0] > last:
                continue
            a, b = np.searchsorted(frames, [around[0], around[-1] + 1])
            if b - a < SEEN * len(around):
                continue
            box = values[a:b]
            h = np.median(box[:, 3] - box[:, 1])
            top, feet, middle, x, y = (np.interp(around, frames[a:b], c) for c in (box[:, 1], box[:, 3], (box[:, 0] + box[:, 2]) / 2, box[:, 4], box[:, 5]))
            top, feet = (np.convolve(np.pad(c, smooth, "edge"), np.ones(2 * smooth + 1) / (2 * smooth + 1), "valid") for c in (top, feet))
            moved = lambda c, by: c[np.clip(j + by, 0, len(c) - 1)]  # noqa: E731, B023
            dx, dy = (ball[:, 0] - middle[j]) / h, (ball[:, 1] - top[j]) / h
            out.append(np.nan_to_num(np.column_stack([
                (np.median(top) - top[j]) / h, (np.median(feet) - feet[j]) / h, *((moved(top, m) - top[j]) / h for m in moves), *((moved(feet, m) - feet[j]) / h for m in moves),
                (feet[j] - top[j]) / h, x[j] * inward / 9, np.abs(x[j]) / 9, y[j] / 9, (x[j] - moved(x, -walk)) * inward, (y[j] - told_y) / 9, wait, (wait - 1.3) ** 2, np.isin(at, frames[a:b]),
                same * (crossing is not None), np.clip(before, -1.5, 1.5), np.abs(np.clip(before - 0.16, -1, 1)) * (crossing is not None), same * gap.over, np.clip((last - at) / self.fps, 0, 2),
                shown, np.clip(dx, -3, 3), np.clip(dy, -3, 3), np.clip(np.hypot(dx, dy), 0, 4), same * h / 500, same * (k == gap.by), np.clip((at - first) / self.fps, 0, 2),
            ])))
            who.append(np.full(len(at), k))
            when.append(at)
        return (np.vstack(out).astype(np.float32), np.concatenate(who), np.concatenate(when)) if out else empty

    def height(self, track: int, frame: int) -> tuple[int, int]:
        """The top of a player's box at `frame`: where an unseen ball is put."""
        _, frames, values = self.tracks[track]
        return round(float(np.interp(frame, frames, (values[:, 0] + values[:, 2]) / 2))), round(float(np.interp(frame, frames, values[:, 1])))


def missing(typed: list[Typed], touchers: list[int | None], windows: list[tuple[int, int]], lead: int, fps: float) -> list[Gap]:
    """Where `typed` tells a touch is missing."""
    out = []
    for w, (start, end) in enumerate(windows):
        over = windows[w - 1][1] if w else -1
        # Past the rally's end, but not in the next one.
        past = min(end + round(PAST_S * fps), windows[w + 1][0] - lead - 1) if w + 1 < len(windows) else end + round(PAST_S * fps)
        played = [k for k, t in enumerate(typed) if start - lead <= t[0] <= end and t[3] != "net"]
        if played and typed[played[0]][3] == "pass":
            serve = before("serve", "reception", typed, touchers, played[0], None, fps)
            out.append(serve._replace(first=max(serve.first, over + 1)))
        for k, after in pairwise([*played, None]):
            kind, side = typed[k][3:]
            if kind == "set" and after is None:
                out.append(after_set("end", typed, touchers, k, past, fps))
            elif kind == "set" and typed[after][4] != side and typed[after][3] in LOW | {"floor"}:
                out.append(after_set("floor" if typed[after][3] == "floor" else "low", typed, touchers, k, typed[after][0], fps))
            elif kind in FIRST and after is not None and typed[after][4] == side and typed[after][3] in LAST and typed[after][0] - typed[k][0] >= LONG_S * fps:
                out.append(before("set", "long", typed, touchers, after, k, fps))
    return out


def after_set(tells: str, typed: list[Typed], touchers: list[int | None], k: int, end: int, fps: float) -> Gap:
    """The attack after the set `k`, at `end` at the latest."""
    a, b = (round(s * fps) for s in SPANS["attack"])
    return Gap("attack", tells, typed[k], touchers[k], typed[k][4], typed[k][0] + a, min(typed[k][0] + b, end), tells != "end")


def before(kind: str, tells: str, typed: list[Typed], touchers: list[int | None], k: int, previous: int | None, fps: float) -> Gap:
    """The set or the serve before the contact `k`, after the `previous` one."""
    a, b = (round(s * fps) for s in SPANS[kind])
    side = typed[k][4] if kind == "set" else "left" if typed[k][4] == "right" else "right"
    least = 0 if previous is None else typed[previous][0] + round(AFTER_S * fps)
    return Gap(kind, tells, typed[k], touchers[k], side, max(typed[k][0] - b, least, 0), typed[k][0] - a, kind == "serve")


def shares(model: dict, columns: np.ndarray) -> np.ndarray:
    """The softmax of the network's scores over a gap's players and moments."""
    s = ranker.scores(model, columns)
    p = np.exp(s - s.max())
    return p / p.sum()


def picked(model: dict, columns: np.ndarray, who: np.ndarray, when: np.ndarray, fps: float) -> tuple[int, int, float, float]:
    """The likeliest touch among a gap's `Moments.columns`: (frame, track, how sure its moment is, how sure its player is)."""
    p = shares(model, columns)
    frames = np.unique(when)
    near_each = np.array([p[np.abs(when - f) <= NEAR_S * fps].sum() for f in frames])
    frame = int(frames[near_each.argmax()])
    near = np.abs(when - frame) <= SAME_S * fps
    by_track = {int(k): float(p[near & (who == k)].sum()) for k in np.unique(who[near])}
    track = max(by_track, key=by_track.__getitem__)
    return frame, track, float(near_each.max()), by_track[track] / sum(by_track.values())


def doubled(typed: list[Typed], touchers: list[int | None], windows: list[tuple[int, int]], moments: Moments, lead: int, models: dict) -> list[int]:
    """The contacts of `typed` that are another one told twice: a second set before the attack, a second attack after the set,
    or the same player's second touch running, their team playing it next."""
    fps, out = moments.fps, []
    for start, end in windows:
        played = [k for k, t in enumerate(typed) if start - lead <= t[0] <= end and t[3] != "net"]
        for before_it, a, b, after in zip([None, *played], played, played[1:], [*played[2:], None]):
            (frame, _, _, kind, side), (later, _, _, again, other) = typed[a], typed[b]
            mine = lambda k: k is not None and typed[k][4] == side and typed[k][3] != "floor"  # noqa: B023, E731
            apart = (later - frame) / fps
            if side != other or apart > DOUBLE_S or a in out:
                continue
            gap = None
            if kind == again == "set" and mine(after) and typed[after][3] in LAST:
                gap = before("set", "", typed, touchers, after, before_it if mine(before_it) else None, fps)
            elif kind in LAST and again == "attack" and mine(before_it) and typed[before_it][3] == "set":
                over = after is not None and typed[after][4] != side
                gap = after_set("", typed, touchers, before_it, typed[after][0] if over else end + round(PAST_S * fps), fps)._replace(over=over)
            if gap:
                columns, _, when = moments.columns(gap)
                first, second = (shares(models[gap.kind], columns)[np.abs(when - f) <= NEAR_S * fps].sum() for f in (frame, later)) if len(columns) else (0, 0)
                if second >= DOUBLE and first <= HARDLY:
                    out.append(a)
                    continue
                if first >= DOUBLE and second <= HARDLY and apart <= AGAIN_S:
                    out.append(b)
                    continue
            if kind in FIRST | {"set"} and again != "floor" and touchers[a] is not None and touchers[a] == touchers[b] and apart <= AGAIN_S and mine(after):
                out.append(b)
    return out


def touches(typed: list[Typed], touchers: list[int | None], windows: list[tuple[int, int]], moments: Moments, lead: int, models: dict) -> list[tuple[Typed, int, float]]:
    """The touches missing from `typed`: (contact, track, how sure its player is), each at a frame no contact holds: the
    rally's order and the review's answers go by it."""
    fps, ball, out = moments.fps, moments.ball, []
    for gap in missing(typed, touchers, windows, lead, fps):
        columns, who, when = moments.columns(gap)
        free = ~np.isin(when, [t[0] for t in [*typed, *(found[0] for found in out)]])
        columns, who, when = columns[free], who[free], when[free]
        if not len(columns):
            continue
        frame, track, sure, whose = picked(models[gap.kind], columns, who, when, fps)
        if sure >= SURE[gap.tells]:
            seen = frame < len(ball) and not np.isnan(ball[frame, 0])
            x, y = (round(float(c)) for c in ball[frame]) if seen else moments.height(track, frame)
            out.append(((frame, x, y, gap.kind, gap.side), track, whose))
    return out


def completed(
    typed: list[Typed], touchers: list[int | None], gaps: list[float | None], sure: dict[int, float], windows: list[tuple[int, int]], moments: Moments, lead: int, models: dict
) -> tuple[list[Typed], list[int | None], list[float | None], list[tuple[int, int]]]:
    """The contacts with their touchers and gaps but those the ball's track tells twice (`doubled`), and with those it misses
    (`touches`), their rally reaching them; how sure each one's player is goes to `sure`, by frame."""
    twice = set(doubled(typed, touchers, windows, moments, lead, models))
    typed, touchers, gaps = ([x for k, x in enumerate(of) if k not in twice] for of in (typed, touchers, gaps))
    windows = list(windows)
    for contact, toucher, whose in touches(typed, touchers, windows, moments, lead, models):
        k = bisect.bisect([t[0] for t in typed], contact[0])
        typed.insert(k, contact)
        touchers.insert(k, toucher)
        gaps.insert(k, None)
        sure[contact[0]] = whose
        if rallies.rally_of(contact[0], windows, lead) is None:
            w = rallies.rally_of(typed[k + 1 if contact[3] == "serve" else k - 1][0], windows, lead)
            # A serve is `lead` before its rally's window at most, as the others.
            windows[w] = (min(contact[0] + lead, windows[w][0]), max(contact[0], windows[w][1]))
    return typed, touchers, gaps, windows
