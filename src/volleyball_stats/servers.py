"""The server nobody was seen as, from the order each team serves in. A server the camera does not hold leaves the serve to the player
nearest the ball, a teammate on the court: they are told by where they stand (`unseen`) and the serve goes, without a track, to the
one whose turn it is (`settle`): within a set the six of a team serve in turn.
"""

import itertools
from collections import Counter
from collections.abc import Sequence
from typing import NamedTuple

import numpy as np

from volleyball_stats.actions import LEAD_S
from volleyball_stats.attribution import REACH, distance

# A server stands at least this far from the net or has the ball at hand, within OFF of their height: the reviewed serves given to
# someone closer to the net and farther from it were another's 29 times of 33 (25 Dec, seven matches).
BACK_M, OFF = 8.0, 0.1
# How long before or after the serve a player is still seen by their nearest box.
NEAR_S = 0.17
# A team's order is looked for among this many of its players in a set (its six and who came on), with as many turns at least.
PLAYERS, SIX, TURNS = 8, 6, 6
# How often a serve seen is the player's it is said to be, and a turn is told twice, or one or two are missed.
RIGHT, MISSED = 0.9, 0.03


class Serve(NamedTuple):
    """A serve found: its frame, team, set and server (their number), None when nobody was seen as."""

    frame: int
    team: int
    set: int
    who: int | None


def unseen(ball: tuple[float, float], box: tuple, court: tuple[float, float]) -> bool:
    """Whether the player taken for the server is not: on the court, the ball out of reach."""
    return abs(court[0]) < BACK_M and distance(ball, box, REACH) >= OFF


def turns(serves: Sequence[Serve]) -> dict[tuple[int, int], list[list[Serve]]]:
    """Each set and team's turns to serve, in time order: its serves until the other team's."""
    out: dict[tuple[int, int], list[list[Serve]]] = {}
    last = None
    for s in sorted(serves, key=lambda s: s.frame):
        mine = out.setdefault((s.set, s.team), [])
        if last != (s.set, s.team):
            mine.append([])
        mine[-1].append(s)
        last = s.set, s.team
    return out


def in_order(looks: Sequence[np.ndarray]) -> list[int]:
    """Who serves at each turn, as a column of `looks` (each turn's serves by the players, log shares), by the likeliest order of six."""
    players = looks[0].shape[1]
    told = np.array([x.sum(0) for x in looks])
    orders = np.array([(0, *rest) for rest in itertools.permutations(range(1, players), SIX - 1)])
    # From one turn to the next: the same place in the order told again, the next one, one or two missed.
    step = np.log([MISSED, 1 - 3 * MISSED, MISSED, MISSED])
    here = told[:, orders]
    best, came = here[0], []
    for row in here[1:]:
        ways = np.stack([np.roll(best, k, axis=1) + step[k] for k in range(len(step))])
        came.append(ways.argmax(0))
        best = ways.max(0) + row
    order, place = np.unravel_index(int(best.argmax()), best.shape)
    places = [int(place)]
    for ways in reversed(came):
        places.append((places[-1] - int(ways[order, places[-1]])) % SIX)
    return [int(orders[order, p]) for p in reversed(places)]


def told(serves: Sequence[Serve]) -> dict[int, int]:
    """The server (their number) of each serve nobody was seen as, by its frame, where its team's order in the set tells them."""
    out = {}
    for rows in turns(serves).values():
        known = [who for who, _ in Counter(s.who for row in rows for s in row if s.who).most_common(PLAYERS)]
        if len(known) < SIX or len(rows) < TURNS or all(s.who for row in rows for s in row):
            continue

        def look(who: int | None) -> np.ndarray:
            if who not in known:
                return np.zeros(len(known))
            return np.log(np.where(np.array(known) == who, RIGHT, (1 - RIGHT) / (len(known) - 1)))

        for row, server in zip(rows, in_order([np.array([look(s.who) for s in row]) for row in rows])):
            out.update({s.frame: known[server] for s in row if not s.who})
    return out


def settle(rows: list[dict], boxes, windows: Sequence[tuple[int, int]], sets: Sequence[int], fps: float) -> None:
    """The first serve of each rally in `rows` (actions.csv's): when nobody was seen serving it (`boxes`, `identity.Boxes`), without its track, by the player
    the order tells, else by nobody known."""
    lead, near = round(LEAD_S * fps), round(NEAR_S * fps)
    serves, mine = [], {}
    for (start, end), number in zip(windows, sets):
        row = next((r for r in rows if r["type"] == "serve" and start - lead <= int(r["frame"]) <= end), None)
        if row is None or row["team"] in ("", None):
            continue
        frame = int(row["frame"])
        at = boxes.at(int(row["track"]), frame, near) if row["track"] not in ("", None) else None
        if at is None or (row["x"] not in ("", None) and unseen((float(row["x"]), float(row["y"])), *at)):
            row.update({k: "" for k in ("track", "gap", "sure", "identity") if k in row})
        mine[frame] = row
        serves.append(Serve(frame, int(row["team"]), number, int(row["identity"]) if row["identity"] not in ("", "0", 0, None) and row["track"] not in ("", None) else None))
    for frame, who in told(serves).items():
        if mine[frame]["track"] == "":
            mine[frame]["identity"] = who
