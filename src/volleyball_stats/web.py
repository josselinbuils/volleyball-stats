"""The match page: a static site built from the pipeline's outputs, index.html + data.js + the video.

    uv run python -m volleyball_stats.web outputs/matches/VIDEO --video VIDEO --court COURT_JSON [--club N] [--footage MODE] [--pictures] [--out DIR] [--copy-video] [--theme NAME]

The page (site/, built from web/ with `npm run build` and copied as is) reads the match from data.js,
a script rather than fetched JSON so it opens from the disk by double-clicking index.html, and the
players' positions from a file per 5 minutes (positions/N.js), which it loads as the replay reaches them. Every
path is relative: the site directory serves as plain static files. The page holds no footage by
default (`--footage none`): its moments replay on the top view of the court. `--footage full` adds
the video. The cards show a silhouette, the `--club` team's
players (both teams' with `--club both`) their picture with `--pictures`. MATCH/page.json remembers these choices: a later build
without them keeps them, a flag changes only its own (`--no-pictures` takes the pictures off). The video is symlinked unless --copy-video, for hosting; a
poster frame stands in for it until it plays. Teams (names, colours,
sets, the match's date and title, the sets' final scores) come from teams.json, written by match.py
--players, with each player's identity for the whole match (identities.csv) and the score
(points.csv); a teams.json from before the date takes the video's recording date. --theme picks a
theme from branding/NAME/brand.json (logo, colours), `none` for the neutral one; by default the app's club.
"""

import argparse
import base64
from copy import deepcopy
import functools
import hashlib
import html
import json
import os
import shutil
import struct
from collections.abc import Callable, Iterable, Iterator
from typing import BinaryIO
from pathlib import Path

import cv2
import numpy as np

from volleyball_stats import club_settings, decode, defense, files, framing, icon, jobs, jumps, likeness, rallies, tables, timeline, timeouts, video_copies
from volleyball_stats.ball3d import LOWEST_NET_M, court_off, fit_touches, measure, touch_places
from volleyball_stats.speech import TOUCHES, voice_index
from volleyball_stats.actions import LEAD_S, UNDER_PX, player_under
from volleyball_stats.attribution import GAP_S, NO_PLAYER, box_at
from volleyball_stats.court import LENGTH, WIDTH, Calibration, zone
from volleyball_stats.identity import finder, leftovers, named, on_court, read_identities, read_names
from volleyball_stats.points import NEXT_S, ends_set, landing
from volleyball_stats.teams import match_end, parse_colour, parse_date, recording_date

TEMPLATE = Path(__file__).with_name("site")
# The shape of data.js the page's code reads: raised when a field goes or changes its type (`web/src/lib/dataFormat.test.ts` fails until it is), a
# page online built with another then keeps the code it was built with (`matches.share_code`); a new field needs none,
# the page reading it with a fallback. A page without it: 1.
FORMAT = 1
# What is drawn on the video, beside the page: the ball's places and the automatic zoom's camera.
VIDEO_JS = "video.js"
# The club, edited in the app (club_settings.py): the default theme.
CLUB = "club"
# Player positions are kept every STEP_S seconds over the whole video, to the centimetre.
STEP_S = 0.1
# A player is on the court with their feet within SERVE_M behind an end line (serving) and SIDE_M
# outside a sideline; the bench stands farther.
SERVE_M, SIDE_M = 3.0, 1.0
# The ball's place in the picture during the rallies, every BALL_STEP_S, for the video's zoom on it and its trail; a
# frame in between too where a straight line between those two would miss the ball by BALL_CORNER of the picture's
# width: a touch's corner (about half the ball; 0.003 to 0.006 add 15% to 7% of samples on the Avia match).
BALL_STEP_S = 0.08
BALL_CORNER = 0.004
POSTER_WIDTH = 800
# What the page shows of the video: nothing or all of it.
FOOTAGE = ("none", "full")
# Video files a previous build may have left in the site folder, by lowercase extension.
# The club logo shows at most 64 px tall: kept at twice that for sharp high-density screens, never enlarged.
LOGO_PX = 128
LOGO_QUALITY = 90
# The seconds of players' positions in one file the page loads, and how long a player missing from a few samples
# stays where they were last seen (the page's `playersAt`).
POSITIONS_S, HOLD_S = 300, 0.5
# How the page's players move (`natural_motion`, `benchmarks/players/motion.py`): over OUTLIER_M from the median of OUTLIER_S
# either side is noise, a hole up to FILL_S at under FILL_M_S is filled while the team has under TEAM_ON_COURT, then a Gaussian of SMOOTH_S.
OUTLIER_M, OUTLIER_S, FILL_S, FILL_M_S, SMOOTH_S, TEAM_ON_COURT = 0.5, 0.5, 5.0, 7.0, 0.2, 6
# How finely the page's files place a player, fine enough for a walk to stay even between samples (`docs/history.md`).
POSITION_CM = 2
# The touches that lose a serve, an attack or a block coming at them: not a serve, nor an attack of their own; nor the
# ball they let fall (`missed`).
LOSING_TOUCHES = ("pass", "set", "relance", "block", "dig", "missed")
# What the review adds without a touch of the ball, a fault of its player each: a playing fault (net, centre line,
# rotation) and a ball they should have played, untouched (`missed`).
NO_BALL = ("fault", "missed")
# A sponsor's picture on the 3D view's boards, in pixels tall.
SPONSOR_PX = 160


def track_feet(track: int, frame: int, players: dict[int, list[dict]], gap: int) -> tuple[float, float] | None:
    """Court feet of `track` at `frame`, interpolated over a detection gap of up to `gap` frames on
    each side as attribution.py does; None when the track has no row that close."""
    feet = {f: (float(p["court_x"]), float(p["court_y"])) for f in range(frame - gap, frame + gap + 1) for p in players.get(f, []) if int(p["track"]) == track}
    return box_at(feet, frame, gap)


def spot(kind: str, ball: tuple[float, float], boxes: np.ndarray, feet: np.ndarray, calibration: Calibration, reach: float) -> tuple[float, float] | None:
    """Court position of a contact without an attributed player: the ball's floor projection for a
    floor contact, exact for a ball on the floor; otherwise the feet of the player under the ball,
    among the player boxes nearest to it horizontally (`reach` pixels at least) the one whose top
    is nearest to it. A far player behind the near one, or a block, can take the touch."""
    if kind == "floor":
        return tuple(calibration.to_court(np.array([ball], float))[0].tolist())
    if not len(boxes):
        return None
    gap = np.maximum(0, np.maximum(boxes[:, 0] - ball[0], ball[0] - boxes[:, 2]))
    return tuple(feet[player_under(ball, boxes, max(reach, gap.min()))].tolist())


def zone_cells() -> list[dict]:
    """The 12 zone rectangles of the court, numbered by `zone` at their center."""
    cells = []
    for x0, x1 in ((-9, -3), (-3, 0), (0, 3), (3, 9)):
        for y0 in (-4.5, -1.5, 1.5):
            cells.append({"zone": zone((x0 + x1) / 2, y0 + 1.5), "x": x0, "y": y0, "w": x1 - x0, "h": 3})
    return cells


def result(contact: dict, after: dict | None, played: bool = False) -> str:
    """Outcome of a contact from the next one of its rally, the landing judged as the score's
    (`points.landing`): "point" when that is the ball landing in the court on the other side of the
    net, or at the foot of the net after a block (the attacker sent it there); "error" when it lands
    on the contact's side, out, at the foot of the net or in the net; "play" otherwise, for the
    floor and net contacts themselves, and when a touch is `played` after that landing in the rally:
    no landing then (a serve brushing the net on its way over, a floor taken for a low touch)."""
    if contact["type"] in NO_PLAYER or after is None or after["type"] not in NO_PLAYER or played:
        return "play"
    where = landing(after["x"], after["y"]) if after["type"] == "floor" and after["x"] is not None else None
    if where == "net" and contact["type"] == "block":
        return "point"
    return "point" if where == "in" and after["side"] != contact["side"] else "error"


def settle(found: list[dict], winners: list[int | None]) -> None:
    """Each rally's last touch, in `found` (the page's contacts), a point when its team won the rally
    (`winners`, by rally), else a fault: the points step also weighs the next serve, where a landing
    alone leaves half the rallies of the first ASPOM match to nobody."""
    last = {c["rally"]: c for c in found if c["type"] not in NO_PLAYER}
    for rally, c in last.items():
        if winners[rally] is not None and c["team"] is not None:
            c["result"] = "point" if winners[rally] == c["team"] else "error"


# The player a (track, frame) shows on the page, None without a track; or the identity (team,
# number) said instead.
Who = Callable[..., int | None]


def contacts(typed: list[dict], windows: list[tuple[int, int]], players: dict[int, list[dict]], fps: float, calibration: Calibration, reach: float, who: Who = lambda track, *_: track, said: dict[int, tuple[int, int]] | None = None) -> list[dict]:
    """The page's contacts from the actions CSV rows: time, type, side, team (None without teams),
    rally index, court position, zone, result and the attributed track's player (`who`), or the
    identity the review `said` touched it (by frame). A contact with a track is placed at that
    player's feet, else by `spot`. `players` holds the player CSV rows by frame."""
    lead, gap = round(LEAD_S * fps), round(GAP_S * fps)
    out: list[dict] = []
    for row in typed:
        frame, kind = int(row["frame"]), row["type"]
        rally = rallies.rally_of(frame, windows, lead)
        here = players.get(frame, [])
        boxes = np.array([[float(p[k]) for k in ("x1", "y1", "x2", "y2")] for p in here]).reshape(-1, 4)
        feet = np.array([[float(p["court_x"]), float(p["court_y"])] for p in here]).reshape(-1, 2)
        # A floor contact after the floor one is a dead ball's, anywhere in the air.
        dead = kind == "floor" and bool(out) and out[-1]["rally"] == rally and out[-1]["type"] == "floor"
        track = int(row["track"]) if row.get("track") else None
        # A server nobody was seen as, told by their team's order (`servers`): out of the picture, wherever that is.
        away = (int(row["team"]), int(row["identity"])) if track is None and row.get("team") and row.get("identity") else None
        xy = None
        if not dead:
            xy = track_feet(track, frame, players, gap) if track is not None else None
            xy = xy or (spot(kind, (float(row["x"]), float(row["y"])), boxes, feet, calibration, reach) if row["x"] != "" and not away else None)
        out.append({
            "t": round(frame / fps, 2),
            # The exact frame: the answers name touches by it, which `t` may miss by one.
            "f": frame,
            "type": kind,
            "side": row["side"],
            "team": int(row["team"]) if row.get("team") else None,
            "rally": rally,
            "x": None if xy is None else round(xy[0], 2),
            "y": None if xy is None else round(xy[1], 2),
            "zone": None if xy is None else zone(*xy),
            "person": who(track, frame, (said or {}).get(frame) or away),
        })
    for k, contact in enumerate(out):
        rest = [c for c in out[k + 1 :] if c["rally"] == contact["rally"]]
        contact["result"] = result(contact, rest[0] if rest else None, any(c["type"] not in NO_PLAYER for c in rest[1:]))
    return out


def ended(windows: list[tuple[int, int]], ends: list[dict]) -> list[tuple[int, int]]:
    """`windows` ending where the review said (`ends`: their start and end frames)."""
    by_start = {e["start"]: e["end"] for e in ends}
    return [(start, by_start.get(start, end)) for start, end in windows]


def crossed(row: dict, said: tuple[int, int] | None) -> dict:
    """An actions CSV row the review gave a player of the other team (`said`): theirs, on the other
    side, without its track (one of the other team)."""
    if said is None or not row.get("team") or int(row["team"]) == said[0]:
        return row
    return {**row, "team": str(said[0]), "side": "right" if row["side"] == "left" else "left", "track": "", "identity": ""}


# How far from an added touch the ball's place is looked for.
ADDED_NEAR_S = 1.0
# How far from an added touch a contact the pipeline found is that touch: one of the same team, a
# floor or net contact (a touch near the floor). An attack and its block, 0.2 s apart, are two teams'.
ADDED_SAME_S, ADDED_FLOOR_S = 0.4, 0.2


def said_on(match: Path, kind: str, field: str) -> set[int]:
    """The rallies, by key, whose last answer of `kind` says `field`."""
    return {start for start, said in {a["start"]: a[field] for a in answers(match, kind)}.items() if said}


def said_players(match: Path) -> dict[int, str | int]:
    """The player the review's last `touch` answer named on each touch, by frame: their name, which
    a rerun keeps, else their identity; none for a touch it said is no touch."""
    last = {a["frame"]: a for a in answers(match, "touch")}
    return {frame: a.get("name") or a["identity"] for frame, a in last.items() if a["identity"] is not None}


def said_types(match: Path) -> dict[int, str]:
    """The type the review's last `action` answer giving one gave each touch, by frame."""
    return {a["frame"]: a["type"] for a in answers(match, "action") if "type" in a}


def said_teams(match: Path) -> dict[int, int]:
    """The team the review's last `touch` answer on each touch gave it, by frame."""
    return {a["frame"]: a["team"] for a in answers(match, "touch")}


def with_added(
    windows: list[tuple[int, int]], rows: list[dict], typed: list[dict], added: list[dict], ball: Path, near: int, same: int = 0, floor: int = 0, lead: int = 0, said: dict[int, int] | None = None, kinds: dict[int, str] | None = None, named: dict[int, str | int] | None = None
) -> tuple[list[tuple[int, int]], list[dict]]:
    """The rally windows and actions CSV rows `typed` with the touches the review added (`added`
    answers: the window's start, frame, team, type): a row each, at the ball's place seen nearest it
    under `near` frames (none when unseen), on its team's side of the rally (rallies.csv's `rows`);
    a window ending before a touch added to it lasts to it, one starting after it (a serve the rally
    missed) starts at it. One in a window gone or at a frame already found is left out; a row found
    within `same` frames of one, of its team, or within `floor` frames, a floor or net, is that touch
    found again (a rerun) and goes, the added touch taking its window (started `lead` frames early):
    a rerun moves the windows the answers named. A touch's team and type are those the review gave it
    (`said`, `kinds`, by frame), else its own. A playing fault or a ball let fall is no touch of the ball: none goes for it.
    A block and another touch are two: the same player may play the ball again right after their block.
    So are two touches the review names (`named`, by frame) different players of: a double block."""
    starts = {start: k for k, (start, _) in enumerate(windows)}
    known = {int(r["frame"]) for r in typed}
    # A touch added twice: the last answer's.
    added = list({a["frame"]: a for a in added}.values())
    # A row at a frame the review gave is that touch: an older answer near it does not take it.
    given = {a["frame"] for a in added}
    added = [a for a in added if a["start"] in starts and a["frame"] not in known]
    if not added:
        return windows, typed

    def same_touch(r: dict, a: dict) -> bool:
        apart = abs(int(r["frame"]) - a["frame"])
        if a["type"] in NO_BALL or int(r["frame"]) in given:
            return False
        if r["type"] in NO_PLAYER:
            return apart <= floor
        one, other = (named or {}).get(int(r["frame"])), (named or {}).get(a["frame"])
        if one is not None and other is not None and one != other:
            return False
        kind_of = (kinds or {}).get
        if (kind_of(int(r["frame"]), r["type"]) == "block") != (kind_of(a["frame"], a["type"]) == "block"):
            return False
        return str((said or {}).get(int(r["frame"]), r.get("team"))) == str(a["team"]) and apart <= same

    # Each added touch's window: the one its answer named when it opens it (in its lead) or holds the
    # row it replaces, else that of this row, else the one named.
    window = {}
    for a in added:
        named_window = starts[a["start"]]
        found = [int(r["frame"]) for r in typed if same_touch(r, a)]
        holding = [k for k, (start, end) in enumerate(windows) for f in found if start - lead <= f <= end]
        opens = a["start"] - lead <= a["frame"] < a["start"]
        window[a["frame"]] = holding[0] if holding and not opens and named_window not in holding else named_window
    typed = [r for r in typed if not any(same_touch(r, a) for a in added)]
    windows = list(windows)
    places = ball_near(ball, [a["frame"] for a in added], near)
    new = []
    for a in added:
        k = window[a["frame"]]
        windows[k] = (min(windows[k][0], a["frame"]), max(windows[k][1], a["frame"]))
        left = rows[k].get("left") or 1
        x, y = places.get(a["frame"], ("", ""))
        new.append({"frame": str(a["frame"]), "x": x, "y": y, "type": a["type"], "side": "left" if int(left) == a["team"] else "right", "track": "", "gap": "", "team": str(a["team"]), "identity": ""})
    return windows, sorted(typed + new, key=lambda r: int(r["frame"]))


def ball_near(path: Path, frames: list[int], near: int) -> dict[int, tuple[str, str]]:
    """The ball's place (x, y as in ball.csv) seen nearest each of `frames`, under `near` frames from it."""
    # A ball frame near two touches counts for both.
    wanted: dict[int, list[int]] = {}
    for f in frames:
        for d in range(-near, near + 1):
            wanted.setdefault(f + d, []).append(f)
    best: dict[int, tuple[int, str, str]] = {}
    if path.exists() and wanted:
        for frame, (x, y) in tables.seen(path, lambda at: np.isin(at, np.fromiter(wanted, np.int64, len(wanted)))).items():
            for want in wanted[frame]:
                if want not in best or abs(frame - want) < best[want][0]:
                    best[want] = (abs(frame - want), tables.text(x), tables.text(y))
    return {f: (x, y) for f, (_, x, y) in best.items()}


def receivers(found: list[dict], typed: list[dict], players: dict[int, list[dict]], who: Who = lambda track, *_: track, said: dict[int, tuple[int, int] | None] | None = None) -> None:
    """Each ace of `found` (the page's contacts, from actions CSV rows `typed`) gets the player who
    missed it (`receiver`): the identity the review `said` (by the serve's frame), None when it said
    no one; else the nearest to where it lands in its rally on the other side; unknown (no key)
    without such a landing or a player there, or when a reception touched it. A player said of the serve's own team means no serve:
    a window starting late took their touch for one; it becomes their missed reception. One the review says a player let
    fall (`missed`) is theirs: no receiver to add."""
    said = said or {}
    let_fall = {c["rally"] for c in found if c["type"] == "missed"}
    for k, (contact, after) in enumerate(zip(found, found[1:] + [None])):
        if contact["type"] != "serve" or contact["result"] != "point" or contact["rally"] in let_fall:
            continue
        frame = int(typed[k]["frame"])
        if frame in said and said[frame] is not None and said[frame][0] == contact["team"]:
            contact.update(type="pass", result="error", person=who(None, frame, said[frame]))
        elif frame in said:
            contact["receiver"] = None if said[frame] is None else who(None, frame, said[frame])
        # A reception touched and missed is a fault of its own: no receiver to add.
        elif after and after["rally"] == contact["rally"] and after["side"] != contact["side"] and after["type"] in NO_PLAYER:
            at = int(typed[k + 1]["frame"])
            found_by = receiver(after, players.get(at, []), lambda track: who(track, at))
            if found_by is not None:
                contact["receiver"] = found_by


def partnered(found: list[dict], typed: list[dict], said: dict[int, tuple[int, int] | None], who: Who) -> None:
    """The faults of `found` (from actions CSV rows `typed`) the review shares with a second player (`said`, the identity by
    the fault's frame, None for no one): `partner`, that player's key. The statistics count the fault for both, once for the
    team (the owner's rule, 18 Nov)."""
    for contact, row in zip(found, typed):
        frame = int(row["frame"])
        if said.get(frame) is not None and contact["result"] == "error" and contact["type"] not in NO_PLAYER:
            partner = who(None, frame, said[frame])
            if partner != contact.get("person"):
                contact["partner"] = partner


def receiver(landing: dict, here: list[dict], who: Callable[[int], int | None]) -> int | None:
    """The player who missed an ace: on the side it lands on, the nearest to where it lands.

    The nearest player, not the one whose zone it was; None without a landing position.
    """
    if landing["x"] is None:
        return None
    mine = [p for p in here if (float(p["court_x"]) < 0) == (landing["x"] < 0)]
    if not mine:
        return None
    nearest = min(mine, key=lambda p: np.hypot(float(p["court_x"]) - landing["x"], float(p["court_y"]) - landing["y"]))
    return who(int(nearest["track"]))


def player_samples(t: dict[str, np.ndarray], step: int, frame_count: int, who: Who = lambda track, _: track) -> list[list[float]]:
    """The players' court feet every `step` frames of the video, from frame 0, each sample a flat
    [player, x, y, ...] list rounded to the centimetre, `who` naming the player of a track at a frame (`t`: players.csv's
    columns, `tables`)."""
    samples: list[list[float]] = [[] for _ in range(-(-frame_count // step))]
    kept = (t["frame"] % step == 0) & (t["frame"] // step < len(samples))
    for frame, track, x, y in zip(*(t[k][kept].tolist() for k in ("frame", "track", "court_x", "court_y"))):
        samples[frame // step] += [who(track, frame), round(x, 2), round(y, 2)]
    return samples


def playing_time(samples: list[list[float]], step: int, windows: list[tuple[int, int]], sets: list[int], fps: float) -> dict[int, dict[str, float]]:
    """Seconds each player stood on the court during the rallies (`windows`, of `sets`), by set, from
    the samples every `step` frames (`player_samples`)."""
    out: dict[int, dict[str, float]] = {}
    for (start, end), number in zip(windows, sets):
        for k in range(-(-start // step), min(end // step + 1, len(samples))):
            sample = samples[k]
            for p, x, y in zip(sample[::3], sample[1::3], sample[2::3]):
                if p is not None and abs(x) <= LENGTH / 2 + SERVE_M and abs(y) <= WIDTH / 2 + SIDE_M:
                    by_set = out.setdefault(int(p), {})
                    by_set[str(number)] = by_set.get(str(number), 0.0) + step / fps
    return {p: {s: round(v, 1) for s, v in by_set.items()} for p, by_set in out.items()}


# A player on the court under BRIEF_S of rally time in a set is a tracking slip there (first ASPOM
# match: 0.1-13 s, against 85 s for the shortest substitution).
BRIEF_S = 30.0


def brief(found: list[dict], typed: list[dict], table: dict[int, dict], times: dict[int, dict[str, float]], said: dict, missed: dict) -> None:
    """The touches and missed aces of `found` (the page's contacts, from actions CSV rows `typed`)
    that a numbered player of `table` on the court under BRIEF_S of their set (`times`) took are
    nobody's known, marked `brief` for the review to ask, unless the review `said` the touch's player
    (by frame) or the ace's receiver (`missed`). Nothing without players' times."""
    if not times:
        return
    slip = lambda p, number: p is not None and table[p]["number"] is not None and times.get(p, {}).get(str(number), 0.0) < BRIEF_S  # noqa: E731
    for contact, row in zip(found, typed):
        frame = int(row["frame"])
        if frame not in said and slip(contact["person"], contact["set"]):
            contact.update(person=None, brief=True)
        if frame not in missed and slip(contact.get("receiver"), contact["set"]):
            del contact["receiver"]


def unjoined(table: dict[int, dict], scraps: set[tuple[int, int]]) -> None:
    """The players of `table` the review shows no card for (`scraps`, identity.leftovers) lose
    their number: tracks that are no identified player on the whole page, an earlier answer naming
    one too, so nothing on it names a player the review cannot show."""
    for person in table.values():
        if (person["team"], person["number"]) in scraps:
            person["number"] = None


def people(track_team: dict[int, int], identities: list[tuple[int, int, int, int, int]], names: dict[tuple[int, int], dict] | None = None) -> tuple[Who, dict[int, dict]]:
    """The page's players, keyed 0, 1, ... as they are first asked for: one per identity
    (identities.csv's rows) with its team, number and the name and jersey number the user gave it
    (`names`, by (team, identity)), one per track without identity, with its team and no number;
    and `who`, the key of the player a track shows at a frame, or of the identity `said` instead."""
    names = names or {}
    find = finder(identities)
    keys: dict[tuple, int] = {}
    table: dict[int, dict] = {}

    def who(track: int | None, frame: int, said: tuple[int, int] | None = None) -> int | None:
        if track is None and said is None:
            return None
        found = said or find(track, frame)
        name = ("identity", *found) if found else ("track", track)
        if name not in keys:
            keys[name] = len(keys)
            given = names.get(found, {}) if found else {}
            table[keys[name]] = {"team": found[0] if found else track_team.get(track, 1), "number": found[1] if found else None, "jersey": given.get("jersey"), "name": given.get("name")}
        return keys[name]

    return who, table


def hand_edited(parse: Callable[[str], str | None], text: str, kind: str) -> str:
    """A date or colour of teams.json, which the owner may edit by hand, as `parse` writes it;
    ValueError when `parse` cannot read it: the page would break on it."""
    found = parse(str(text))
    if found is None:
        raise ValueError(f"teams.json: {text!r} is not {kind}")
    return found


def read_teams(match: Path) -> dict | None:
    """teams.json of a match run with --players, None without it."""
    path = match / "teams.json"
    return files.read_json(path)


def club_file(name: str) -> Path | None:
    """The file of the club of the theme `name`: the app's (CLUB) or branding/NAME/brand.json; None for `none` and for the
    app's until it has one."""
    own = club_settings.FOLDER / club_settings.FILE
    if name == "none" or (name == CLUB and not club_settings.read(club_settings.FOLDER)):
        return None
    path = own if name == CLUB else club_settings.THEMES / name / club_settings.THEME_FILE
    if not path.exists():
        themes = sorted(p.parent.name for p in club_settings.THEMES.glob(f"*/{club_settings.THEME_FILE}"))
        raise SystemExit(f"Unknown theme {name!r}: available themes are {', '.join([CLUB, *themes, 'none'])}")
    return path


def icon_colours(name: str) -> tuple[str, str]:
    """The colours of the pages' icon for the theme `name`: its club's, the app's own without one."""
    path = club_file(name)
    if path is None:
        return icon.DEFAULT
    data = json.loads(path.read_text(encoding="utf-8"))
    return icon.colours({"logo": data.get("logo"), "accent": data.get("light", {}).get("accent")}, path.parent)


def club_page(name: str, site: Path) -> dict | None:
    """The club as the pages show it: the app's (CLUB, none until it has one) or the theme branding/NAME/brand.json,
    with its icon in its colours (`favicon`), its logo copied into the site's club/, and its sponsors from sponsors/sponsors.json beside it (git-ignored under
    branding/: brands stay off the repository) with their pictures inlined (the 3D view paints them, which a file:// page
    cannot do from a file); None for `none`."""
    path = club_file(name)
    if path is None:
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    data["favicon"] = icon.favicon(icon_colours(name))
    if data.get("logo"):
        (site / "club").mkdir(parents=True, exist_ok=True)
        logo = club_picture(path.parent / data["logo"])
        if logo.shape[0] > LOGO_PX:
            logo = cv2.resize(logo, (round(logo.shape[1] * LOGO_PX / logo.shape[0]), LOGO_PX), interpolation=cv2.INTER_AREA)
        target = site / "club" / f"{Path(data['logo']).stem}.webp"
        files.write_image(target, logo, [cv2.IMWRITE_WEBP_QUALITY, LOGO_QUALITY])
        data["logo"] = f"club/{target.name}"
    sponsors = path.parent / "sponsors"
    data["sponsors"] = files.read_json(sponsors / "sponsors.json", [])
    # A sponsor without a logo shows as text.
    for sponsor in (s for s in data["sponsors"] if s.get("logo")):
        picture = club_picture(sponsors / sponsor["logo"])
        picture = cv2.resize(picture, (round(picture.shape[1] * SPONSOR_PX / picture.shape[0]), SPONSOR_PX), interpolation=cv2.INTER_AREA)
        sponsor["logo"] = "data:image/webp;base64," + base64.b64encode(cv2.imencode(".webp", picture, [cv2.IMWRITE_WEBP_QUALITY, LOGO_QUALITY])[1]).decode()
    return data


def club_picture(path: Path) -> np.ndarray:
    """The club's or a sponsor's picture; RuntimeError naming it when it is missing or unreadable."""
    picture = files.read_image(path, cv2.IMREAD_UNCHANGED)
    if picture is None:
        raise RuntimeError(f"unreadable picture: {path.name}")
    return picture


def poster(video: Path, frame: int, path: Path) -> bool:
    """Writes `frame` as a POSTER_WIDTH pixels wide WebP; False when the video has no such frame."""
    stat = video.stat()
    picture = poster_picture(video, frame, (stat.st_size, stat.st_mtime_ns))
    if picture is not None:
        path.write_bytes(picture)
    return picture is not None


@functools.lru_cache(maxsize=4)
def poster_picture(video: Path, frame: int, stamp: tuple[int, int]) -> bytes | None:
    """`poster`'s WebP, kept for the next build of the pages: a review's applies rarely move its frame, and decoding it
    takes a second. `stamp` tells a video written again."""
    from volleyball_stats.decode import frame_at

    image = frame_at(video, frame)
    if image is None:
        return None
    height, width = image.shape[:2]
    image = cv2.resize(image, (POSTER_WIDTH, round(height * POSTER_WIDTH / width)), interpolation=cv2.INTER_AREA)
    return cv2.imencode(".webp", image, [cv2.IMWRITE_WEBP_QUALITY, 65])[1].tobytes()


def touched(match: Path, given: dict[tuple[int, int], dict], kind: str = "touch") -> dict[int, tuple[int, int] | None]:
    """The touches the review's answers settle, by frame: the player's (team, identity), found by
    the name `given` them (it outlives the identities' numbers), else by number; None for no touch.
    With `kind` "receiver", the aces' receivers by the serve's frame, None for no one; "partner", the second player a fault
    is shared with, by the fault's frame."""
    said = answers(match, kind)
    plain = lambda name: (name or "").strip().casefold()  # noqa: E731
    by_name = {(team, plain(g["name"])): (team, number) for (team, number), g in given.items() if g.get("name")}
    return {t["frame"]: None if t["identity"] is None else by_name.get((t["team"], plain(t.get("name"))), (t["team"], t["identity"])) for t in said}


# The answers a build of each match leaves out, by id (`review_page`'s `leave_out`).
_LEFT_OUT: dict[Path, frozenset[str]] = {}


def answers(match: Path, kind: str) -> list[dict]:
    """The review's answers of `kind` in identity_answers.json, but those a build leaves out (`review_page`); said of a rally
    since split or already joined, on the rallies as they now are (`on_parts`, `ends_said`)."""
    data = files.read_json(match / files.ANSWERS, {})
    out = _LEFT_OUT.get(match.resolve()) or ()
    log = [e for e in data.get("log", []) if e.get("id") not in out]
    moves = kind in ("pinned", "locked", "join", "end") and any(e.get("split") or e.get("join") for e in log)
    if kind == "log" or not (out or moves):
        return data.get(kind, [])
    if moves and (match / "rallies.csv").exists():
        rows = files.read_csv(match / "rallies.csv")
        log = on_parts(log, files.read_windows(match / "rallies.csv"))
        if kind == "end":
            return ends_said(log, rows)
    return [x for e in log for x in e.get(kind, [])]


def started(rallies: list[dict], found: list[dict]) -> None:
    """Each rally starting at its first touch in `found` (its serve, as the review left them: one removed moves it), never
    before the one before ends; one without a touch keeps its window's start."""
    first: dict[int, float] = {}
    for c in found:
        if c["type"] not in NO_PLAYER:
            first[c["rally"]] = min(first.get(c["rally"], c["t"]), c["t"])
    for k, rally in enumerate(rallies):
        if k in first:
            rally["start"] = round(max(first[k], rallies[k - 1]["end"] if k else 0.0), 2)


# A checked rally ends where its last action's ball lands, at most this long after the action. On the four matches
# (18 Nov) the first landing after it came 1.1 s after it at the median, 90% within 2.85 s, the later ones mostly
# bounces; the ends found ran up to 17 s past it. The editor's CLOSE_S.
CLOSE_S = 2.5


def closed(rallies: list[dict], found: list[dict], checked: set[int], within: float = CLOSE_S) -> None:
    """Each rally of `checked` (keys) ending with its last action: where its ball first lands after it, at most `within`
    later, at once after a playing fault; never later than it ended. One without an action keeps its end."""
    by: dict[int, list[dict]] = {}
    for c in found:
        by.setdefault(c["rally"], []).append(c)
    for k, rally in enumerate(rallies):
        touches = sorted(by.get(k, []), key=lambda c: c["t"])
        last = next((c for c in reversed(touches) if c["type"] not in NO_PLAYER), None)
        if rally["key"] not in checked or last is None:
            continue
        lands = next((c["t"] for c in touches if c["type"] in NO_PLAYER and c["t"] >= last["t"]), None)
        end = last["t"] if last["type"] == "fault" else min(lands if lands is not None else last["t"] + within, last["t"] + within)
        rally["end"] = round(min(rally["end"], max(end, last["t"])), 2)


def served_next(rallies: list[dict], found: list[dict], within: float = NEXT_S) -> None:
    """Each rally won by the team serving the next one of its set (the sideout rule), when that
    serve (the page's `found` contacts, the review's added serves among them) comes under `within`
    seconds after it."""
    serves: dict[int, int] = {}
    for c in found:
        if c["type"] == "serve" and c.get("team") and c["rally"] not in serves:
            serves[c["rally"]] = c["team"]
    for k, (rally, after) in enumerate(zip(rallies, rallies[1:])):
        if after["set"] == rally["set"] and after["start"] - rally["end"] <= within and k + 1 in serves:
            rally["winner"] = serves[k + 1]


def rewon(rallies: list[dict], winners: dict[int, int]) -> None:
    """`rallies`' winners the review gave (`winners`, by their `key`), then each set's running score
    counted from its rallies' winners: the score the page shows adds up with the winners it shows
    (first ASPOM match, 1 Nov: 9 points off the given scores, against 11 for points.csv's, which
    adds the rallies it thinks were missed)."""
    for rally in rallies:
        if rally["key"] in winners:
            rally["winner"] = winners[rally["key"]]
    counted(rallies)


def followed(rallies: list[dict], found: list[dict], redo: frozenset[int] | set[int] = frozenset(), wrong: frozenset[int] | set[int] = frozenset()) -> None:
    """`rallies`' winners from their last touch in `found` (the page's contacts, the review's
    results included): a point for its team, a fault for the other's; one whose last touch is in
    play, or without a touch, keeps its own. The score follows the actions (the owner's rule, 1 Nov).
    A rally to replay (`redo`, by `key`) gives nobody a point: no winner, its touches in play. One the
    referee got wrong (`wrong`, by `key`) keeps the winner given, the team that got the point: its last
    touch says what really happened."""
    replayed = {k for k, rally in enumerate(rallies) if rally.get("key") in redo}
    for c in found:
        # A playing fault or a ball let fall is a fault, whatever the rally's winner said; nothing counts in a replayed rally.
        if c["rally"] in replayed and c["type"] not in NO_PLAYER:
            c["result"] = "play"
        elif c["type"] in NO_BALL:
            c["result"] = "error"
    for k in replayed:
        rallies[k].update(winner=None, redo=True)
    called = {k for k, rally in enumerate(rallies) if rally.get("key") in wrong and k not in replayed and rally["winner"]}
    for k in called:
        rallies[k]["wrongCall"] = True
    last = {c["rally"]: c for c in found if c["type"] not in NO_PLAYER and c.get("team") and c["rally"] not in replayed | called}
    for k, c in last.items():
        if c["result"] in ("point", "error"):
            rallies[k]["winner"] = c["team"] if c["result"] == "point" else 3 - c["team"]
    counted(rallies)


def counted(rallies: list[dict]) -> None:
    """Each set's running score after each of `rallies`, from their winners; none without any."""
    # Without teams, no winner and no score.
    if not any(rally["winner"] for rally in rallies):
        return
    score: dict[int, list[int]] = {}
    for rally in rallies:
        running = score.setdefault(rally["set"], [0, 0])
        if rally["winner"]:
            running[rally["winner"] - 1] += 1
        rally["score"] = list(running)


def wrong_measures(said: list[dict]) -> set[tuple[str, int]]:
    """The readings the review said wrong (`wrong` answers: a record's report answered "Fausse", `review_questions.records`), as
    (the contact's key, its frame)."""
    return {(w["key"], int(w["frame"])) for w in said}


def unmeasured(found: list[dict], wrong: set[tuple[str, int]], fps: float) -> None:
    """The `wrong` readings (key, frame) taken off the contacts of `found`: no trophy, card or film shows them."""
    for c in found:
        frame = c.get("f", round(c["t"] * fps))
        for key in [key for key, at in wrong if at == frame]:
            c.pop(key, None)


# A reading far from its player's own (from OWN_FROM of them) or from everyone's is left out: the owner's rule (15 Nov),
# a trophy or a card never shows one. Far: over FAR_OWN, or FAR_ALL, times the readings' spread (1.4826 times their
# median distance to their median), that spread at least the measure's own noise (MEASURES' floor; a reach's contact
# frame +-2 moves it 0.12 m). On the three matches: 1 serve speed of 322, 7 attack speeds of 312, 8 jumps of 340,
# 10 reaches of 381.
MEASURES = {"speed": ("serve", 3.0), "attackSpeed": ("attack", 5.0), "jump": ("attack", 0.06), "reach": ("attack", 0.2)}
OWN_FROM, FAR_OWN, FAR_ALL = 5, 3.0, 4.5


def unlikely(found: list[dict]) -> None:
    """The readings of `found` far from their player's others or from everyone's taken off (MEASURES)."""

    def spread(values: np.ndarray, floor: float) -> float:
        return max(1.4826 * float(np.median(np.abs(values - np.median(values)))), floor)

    for key, (kind, floor) in MEASURES.items():
        read = [c for c in found if c["type"] == kind and c.get(key) is not None and c.get("person") is not None]
        if not read:
            continue
        everyone = np.array([c[key] for c in read], float)
        middle, wide = float(np.median(everyone)), spread(everyone, floor)
        by: dict[int, list[float]] = {}
        for c in read:
            by.setdefault(c["person"], []).append(c[key])
        own = {p: (float(np.median(v)), spread(np.array(v, float), floor)) for p, v in by.items() if len(v) >= OWN_FROM}
        for c in read:
            mine = own.get(c["person"])
            if abs(c[key] - middle) > FAR_ALL * wide or (mine and abs(c[key] - mine[0]) > FAR_OWN * mine[1]):
                c.pop(key)
                if key == "jump":
                    # Read on the same flight.
                    for other in ("late", "drift", "air"):
                        c.pop(other, None)


def settled_scores(given: list[str | None], rallies: list[dict], checked: set[int]) -> list[str | None]:
    """Each set's final score ("25-21", team 1 first): as given, else its running score once every rally of it is
    checked in the review; None for the rest, a set the recording cuts short among them."""
    sets = sorted({rally["set"] for rally in rallies})
    out = list(given) + [None] * (max(sets, default=0) - len(given))
    for number in sets:
        played = [k for k, rally in enumerate(rallies) if rally["set"] == number]
        last = rallies[played[-1]].get("score")
        if not out[number - 1] and last and all(rallies[k]["key"] in checked for k in played) and ends_set({"rallies": rallies}, played[-1]):
            out[number - 1] = "-".join(map(str, last))
    return out


def acted(found: list[dict], typed: list[dict], fixes: dict[int, dict]) -> None:
    """The touches of `found` (from actions CSV rows `typed`) given the type and result the review
    gave (`fixes`, by frame)."""
    for contact, row in zip(found, typed):
        contact.update(fixes.get(int(row["frame"]), {}))


def credited(found: list[dict], typed: list[dict]) -> None:
    """The statistics' reading of a rally's end, over labels that stay what happened (the owner's rule, 4 Nov): a serve, attack or
    block in play the other team's next touch, the rally's last, loses counts as a point, and an attack blocked for a point as a
    fault. `result` is that reading, `label` what such a touch keeps for the review (`labelled`)."""
    touches = [(c, int(row["frame"])) for c, row in zip(found, typed) if c["type"] not in NO_PLAYER]
    last = {c["rally"]: id(c) for c, _ in touches}
    for (a, _), (b, _) in zip(touches, touches[1:]):
        if a["result"] != "play" or b["rally"] != a["rally"] or last[b["rally"]] != id(b) or b["team"] in (None, a["team"]):
            continue
        if a["type"] in ("serve", "attack", "block") and b["type"] in LOSING_TOUCHES and b["result"] == "error":
            a.update(result="point", label="play")
        elif a["type"] == "attack" and b["type"] == "block" and b["result"] == "point":
            a.update(result="error", label="play")


def blamed(found: list[dict], typed: list[dict], causes: dict[int, int | None]) -> None:
    """The faults the review puts on a teammate (`causes`: the fault's frame to the frame of that teammate's earlier touch
    in the rally, None for nobody else): `cause` on the fault, that touch's frame. The statistics count the fault for
    that touch's player and no longer for the one who made it (the owner's rule, 13 Nov); the labels stay what happened."""
    at = {int(row["frame"]): c for c, row in zip(found, typed)}
    for frame, c in at.items():
        on = at.get(causes.get(frame))
        if (
            on is not None and c["result"] == "error" and labelled(c) == "error" and c["type"] not in NO_PLAYER
            and on["rally"] == c["rally"] and on["t"] < c["t"] and on["type"] not in (*NO_PLAYER, *NO_BALL) and on.get("team") and on["team"] == c.get("team")
        ):
            c["cause"] = causes[frame]


def labelled(contact: dict) -> str | None:
    """What a page's touch holds for the review, before the statistics' reading (`credited`)."""
    return contact.get("label", contact.get("result"))


def split_at(windows: list[tuple[int, int]], frames: list[int]) -> list[tuple[int, int, int | None]]:
    """`windows` (start, end) with a rally starting at each of `frames` (the review's `split`
    answers), each with the index of the window it comes from: one inside a window ends it the
    frame before; one between two is a rally the pipeline missed (None), ending there until the
    touches added to it carry it on (`with_added`)."""
    out: list[tuple[int, int, int | None]] = [(a, b, k) for k, (a, b) in enumerate(windows)]
    for f in sorted(set(frames)):
        k = next((n for n, (a, b, _) in enumerate(out) if a <= f <= b), None)
        if k is None:
            out.insert(sum(a < f for a, _, _ in out), (f, f, None))
        elif out[k][0] < f:
            a, b, origin = out[k]
            out[k : k + 1] = [(a, f - 1, origin), (f, b, origin)]
    return out


def on_parts(log: list[dict], windows: list[tuple[int, int]]) -> list[dict]:
    """The answers' `log` with what was said of a rally of `windows` before the review split it: it joins the next one, or
    ends, by its last part; the touches locked and the winner pinned were its parts' together, they go."""
    out: list[dict] = []
    frames: list[int] = []
    for entry in log:
        if new := [a["frame"] for a in entry.get("split", [])]:
            cuts = {a: [f for f in new if a < f <= b] for a, b, _ in split_at(windows, frames)}
            part = lambda a, until=float("inf"): {**a, "start": max((f for f in cuts.get(a["start"], []) if f <= until), default=a["start"])}  # noqa: B023, E731
            for k, e in enumerate(out):
                moved = {kind: [a for a in e[kind] if not cuts.get(a["start"])] for kind in ("pinned", "locked") if kind in e}
                if "join" in e:
                    moved["join"] = [part(a) for a in e["join"]]
                if "end" in e:
                    moved["end"] = [part(a, a["end"]) for a in e["end"]]
                out[k] = {**e, **moved}
            frames += new
        out.append(entry)
    return out


def ends_said(log: list[dict], rows: list[dict]) -> list[dict]:
    """The `end` answers of `log` (`on_parts`), one given on rallies (rallies.csv's `rows`) already joined on each of them:
    `merge_rallies` takes the latest of their ends."""
    out: list[dict] = []
    joined: set[int] = set()
    frames: list[int] = []
    for entry in log:
        frames += [a["frame"] for a in entry.get("split", [])]
        if entry.get("end"):
            first = joined_to(split_rallies(rows, [{}] * len(rows), frames)[0], joined)
            for a in entry["end"]:
                out += [{**a, "start": k} for k, one in first.items() if one == a["start"]] or [a]
        joined |= {a["start"] for a in entry.get("join", [])}
    return out


def split_rallies(rows: list[dict], scores: list[dict], frames: list[int]) -> tuple[list[dict], list[dict]]:
    """rallies.csv's and points.csv's rows split by the review's `split` answers (`split_at`): a
    rally cut in two keeps its point on its second part; a missed rally takes the set and sides of
    the one before it (else after) and no point (`served_next` and the review give its winner)."""
    pieces = split_at([(int(r["start_frame"]), int(r["end_frame"])) for r in rows], frames)
    out_rows, out_scores = [], []
    for n, (a, b, origin) in enumerate(pieces):
        near = origin if origin is not None else next((o for _, _, o in reversed(pieces[:n]) if o is not None), None)
        near = near if near is not None else next((o for _, _, o in pieces[n:] if o is not None), None)
        out_rows.append({**(rows[near] if near is not None else {}), "start_frame": str(a), "end_frame": str(b)})
        last = origin is not None and (n + 1 == len(pieces) or pieces[n + 1][2] != origin)
        out_scores.append(scores[origin] if last else {})
    return out_rows, out_scores


def rally_table(match: Path) -> tuple[list[dict], list[dict]]:
    """rallies.csv's and points.csv's rows ({} each without it), split by the review's answers."""
    rows = files.read_csv(match / "rallies.csv")
    scores = files.read_csv(match / "points.csv") if (match / "points.csv").exists() else [{}] * len(rows)
    return split_rallies(rows, scores, [a["frame"] for a in answers(match, "split")])


def no_rallies(match: Path, fps: float) -> set[int]:
    """Start frames of the rally windows the review's answers say are no rally (no play), and of
    those after the end of the match."""
    said = {r["start"] for r in answers(match, "rally") if not r["play"]}
    end = match_end(match)
    return said if end is None else said | {int(r["start_frame"]) for r in rally_table(match)[0] if int(r["start_frame"]) >= end * fps}


def merge_rallies(windows: list[tuple[int, int]], rows: list[dict], scores: list[dict], merged: set[int]) -> tuple[list, list, list]:
    """The rally windows, rallies.csv's and points.csv's rows with each rally of `merged` (by its
    start in rallies.csv) joined to the next one of its set: its start and row, the next's end and
    point; each later score of the set less the point the first gave."""
    out: tuple[list, list, list] = ([], [], [])
    current, lost, join = None, [0, 0], False
    for window, row, point in zip(windows, rows, scores):
        if row.get("set") != current:
            current, lost, join = row.get("set"), [0, 0], False
        if point.get("score_1"):
            point = {**point, "score_1": str(int(point["score_1"]) - lost[0]), "score_2": str(int(point["score_2"]) - lost[1])}
        if join:
            out[0][-1], out[2][-1] = (out[0][-1][0], max(out[0][-1][1], window[1])), point
        else:
            for part, value in zip(out, (window, row, point)):
                part.append(value)
        join = int(row["start_frame"]) in merged
        if join and point.get("winner"):
            lost[int(point["winner"]) - 1] += 1
    return out


def joined_to(rows: list[dict], merged: set[int]) -> dict[int, int]:
    """Each of rallies.csv's `rows`, by its start, with the start of the rally it is one with once those of `merged` are
    joined to the next one of their set (`merge_rallies`)."""
    out: dict[int, int] = {}
    before = None
    for row in rows:
        start = int(row["start_frame"])
        out[start] = out[int(before["start_frame"])] if before and int(before["start_frame"]) in merged and before.get("set") == row.get("set") else start
        before = row
    return out


def drop_rallies(windows: list[tuple[int, int]], rows: list[dict], scores: list[dict], actions: list[dict], gone: set[int], lead: int) -> tuple[list, list, list, list]:
    """The rally windows, rallies.csv's and points.csv's rows and actions.csv's but the rallies of
    `gone` (by their start in rallies.csv) and their contacts (from `lead` frames before them), each
    later score of their set less the points they gave."""
    kept: tuple[list, list, list] = ([], [], [])
    current, lost, out = None, [0, 0], []
    for window, row, point in zip(windows, rows, scores):
        if row.get("set") != current:
            current, lost = row.get("set"), [0, 0]
        if int(row["start_frame"]) in gone:
            out.append(window)
            if point.get("winner"):
                lost[int(point["winner"]) - 1] += 1
            continue
        if point.get("score_1"):
            point = {**point, "score_1": str(int(point["score_1"]) - lost[0]), "score_2": str(int(point["score_2"]) - lost[1])}
        for part, value in zip(kept, (window, row, point)):
            part.append(value)
    return *kept, [r for r in actions if not any(a - lead <= int(r["frame"]) <= b for a, b in out)]


def match_data(match: Path, video: Path, calibration: Calibration, share: jobs.Share = jobs.quiet) -> tuple[dict, dict | None]:
    """data.js's match and the player positions, None without player tracks; the share of players.csv read told as it
    goes."""
    cap = cv2.VideoCapture(str(video))
    fps, frame_count, height = cap.get(cv2.CAP_PROP_FPS), int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    cap.release()
    rally_rows, scores = rally_table(match)
    windows = [(int(r["start_frame"]), int(r["end_frame"])) for r in rally_rows]
    actions = files.read_csv(match / "actions.csv")
    gap = round(GAP_S * fps)
    teams = read_teams(match)
    with_teams = bool(teams) and (match / "tracks.csv").exists()
    identities = read_identities(match / "identities.csv") if with_teams and (match / "identities.csv").exists() else []
    given = named(identities, read_names(match))
    # The touches the review added come in; those it says are none (the ball out of sight, taken
    # for a touch) go, those it gives the other team change sides.
    # The rallies end where the review says; touches past an end go.
    lead = round(LEAD_S * fps)
    # A rally checked in the review is locked: its touches come back (a rerun may lose one) and no
    # other comes in but those the review adds.
    locks = {a["start"]: a["touches"] for a in answers(match, "locked")}
    added = answers(match, "added")
    kept = [{"start": start, **t} for start, touches in locks.items() if touches for t in touches]
    windows, actions = with_added(
        ended(windows, answers(match, "end")), rally_rows, actions, kept + added, match / "ball.csv", round(ADDED_NEAR_S * fps), round(ADDED_SAME_S * fps), round(ADDED_FLOOR_S * fps), lead, said_teams(match), said_types(match), said_players(match)
    )
    allowed = {t["frame"] for t in kept} | {a["frame"] for a in added}
    shut = [(a - lead, b) for (a, b), row in zip(windows, rally_rows) if locks.get(int(row["start_frame"]))]
    # The ball's floor and net contacts stay: the lock holds the players' touches.
    actions = [r for r in actions if r["type"] in NO_PLAYER or int(r["frame"]) in allowed or not any(a <= int(r["frame"]) <= b for a, b in shut)]
    scores = scores if with_teams else [{}] * len(windows)
    # Two windows it says are one rally become one.
    joined = {a["start"] for a in answers(match, "join")}
    whole = joined_to(rally_rows, joined)
    windows, rally_rows, scores = merge_rallies(windows, rally_rows, scores, joined)
    said = touched(match, given)
    actions = [crossed(r, said.get(int(r["frame"]))) for r in actions if said.get(int(r["frame"]), ()) is not None and any(a - lead <= int(r["frame"]) <= b for a, b in windows)]
    # And the windows it says are no rally (warm-up, a ball thrown back).
    windows, rally_rows, scores, actions = drop_rallies(windows, rally_rows, scores, actions, no_rallies(match, fps), round(LEAD_S * fps))
    # The player rows around the touches place them.
    near = {f for row in actions for f in range(int(row["frame"]) - gap, int(row["frame"]) + gap + 1)}
    track_team = {int(r["track"]): int(r["team"]) for r in files.read_csv(match / "tracks.csv")} if with_teams else {}
    teams = teams if with_teams else None
    who, table = people(track_team, identities, given)
    by_frame: dict[int, list[dict]] = {}

    step = max(1, round(STEP_S * fps))

    samples = []
    if (match / "players.csv").exists():
        t = tables.players(match / "players.csv", share)
        at = np.flatnonzero(np.isin(t["frame"], np.fromiter(near, dtype=np.int64, count=len(near))))
        # The rows around the touches place them.
        for values in zip(*(t[k][at].tolist() for k in tables.PLAYERS)):
            by_frame.setdefault(values[0], []).append(dict(zip(tables.PLAYERS, values)))
        if not with_teams:
            # Without teams, tracks are grouped by their side of the net: 1 left, 2 right.
            tracks, first = np.unique(t["track"], return_index=True)
            for k in np.argsort(first, kind="stable").tolist():
                track_team.setdefault(int(tracks[k]), 1 if t["team"][first[k]] == "left" else 2)
        samples = player_samples(t, step, frame_count, who)
    found = contacts(actions, windows, by_frame, fps, calibration, UNDER_PX * height / 720, who, said)
    rallies = []
    for (start, end), row, point in zip(windows, rally_rows, scores):
        rallies.append({
            # What the review's answers name it by: its start in rallies.csv, which an added serve moves.
            "key": int(row["start_frame"]),
            "start": round(start / fps, 2),
            # Where its window starts, which names its automatic reports: `started` moves its start.
            "window": round(start / fps, 2),
            "end": round(end / fps, 2),
            "set": int(row.get("set") or 1),
            "left": int(row["left"]) if row.get("left") else None,
            "winner": int(point["winner"]) if point.get("winner") else None,
            "score": [int(point["score_1"]), int(point["score_2"])] if point.get("score_1") else None,
        })
    for contact in found:
        contact["set"] = rallies[contact["rally"]]["set"]
    from volleyball_stats.review_answers import checked

    started(rallies, found)
    if teams:
        served_next(rallies, found)
    # After the sideout rule, which reads the ends found.
    closed(rallies, found, set(checked(answers(match, "log"))))
    # A rally checked in the review keeps the winner it showed then (joined to others, that of the part checked last); one
    # the review gives wins.
    pins = {whole.get(a["start"], a["start"]): a["winner"] for a in answers(match, "pinned")}
    rewon(rallies, {**pins, **{a["start"]: a["winner"] for a in answers(match, "winner")}})
    wrong = said_on(match, "referee", "wrong")
    # The referee got it wrong: the last touch is what really happened, the other team won it.
    settle(found, [3 - r["winner"] if r["winner"] and r["key"] in wrong else r["winner"] for r in rallies])
    said_actions = answers(match, "action")
    # An answer about a fault's cause alone leaves the touch's type and result as said before.
    acted(found, actions, {a["frame"]: {k: a[k] for k in ("type", "result") if k in a} for a in said_actions if "type" in a or "result" in a})
    credited(found, actions)
    blamed(found, actions, {a["frame"]: a["cause"] for a in said_actions if "cause" in a})
    followed(rallies, found, said_on(match, "redo", "redo"), wrong)
    missed = touched(match, given, "receiver")
    receivers(found, actions, by_frame, who, missed)
    partnered(found, actions, touched(match, given, "partner"), who)
    times = playing_time(samples, step, windows, [r["set"] for r in rallies], fps)
    unjoined(table, leftovers(on_court(identities, fps), given))
    brief(found, actions, table, times, said, missed)
    if with_teams:
        jumped(found, table, finder(identities), by_frame, match, video, calibration, fps)
    stop = match_end(match)
    data = {
        "name": video.stem,
        "aliases": files.aliases(match),
        "video": video.name,
        "fps": round(fps, 3),
        "duration": round(frame_count / fps, 2),
        "end": match_end(match),
        "teams": teams and [{"name": t["name"], "colour": hand_edited(parse_colour, t["colour"], "a colour (#rrggbb or a name such as white, rouge, navy)") if t["colour"] else t["jersey"]} for t in teams["teams"]],
        "date": teams and (hand_edited(parse_date, teams["date"], "a date (dd/mm/yyyy or yyyy-mm-dd)") if teams.get("date") else recording_date(video)),
        "title": teams and teams.get("title"),
        "rallies": rallies,
        "contacts": found,
        "zones": zone_cells(),
        "scores": teams and settled_scores(teams.get("scores") or [], rallies, set(checked(answers(match, "log")))),
        # The timeouts found or given, in seconds, those past the end given left out; sets come with teams.
        "timeouts": [
            {"start": round(t["start"] / fps, 2), "end": round(t["end"] / fps, 2), "team": t["team"]}
            for t in (timeouts.shown(match, fps) if teams else [])
            if stop is None or t["start"] / fps < stop
        ],
    }
    for p, seconds in times.items():
        if p in table:
            table[p]["seconds"] = {n: v for n, v in seconds.items() if v >= BRIEF_S}
    data["people"] = table
    fitted = fit_touches(found, match / "ball.csv", calibration, fps)
    net = (teams or {}).get("net") or LOWEST_NET_M
    if court_off(fitted, fps, net):
        # Left out without a word; the app telling the court is to place again, and placing it on a match already
        # run, is the upgrade.
        fitted = fitted._replace(rallies=[])
        for c in found:
            for k in ("jump", "drift"):
                c.pop(k, None)
    data["ball3d"] = touch_places(fitted)
    measure(fitted, fps, net)
    unmeasured(found, wrong_measures(answers(match, "wrong")), fps)
    unlikely(found)
    return data, {"step": step, "samples": samples} if any(samples) else None


# A close call: half the court's length and width to the lines' outer edges (the lines are in), the ball's radius (a ball
# touching the line is in), how near a line a landing is close.
HALF_X, HALF_Y, BALL_R, NEAR_M = 9.0, 4.5, 0.105, 0.4


def outside(x: float, y: float) -> tuple[float, str]:
    """How far a ball centred on (x, y) lands outside the court (negative inside), and the line it is told against
    ("end" or "side"): the one it is past, else the nearest."""
    dx, dy = abs(x) - HALF_X, abs(y) - HALF_Y
    if dx > 0 or dy > 0:
        return float(np.hypot(max(0.0, dx), max(0.0, dy))), "end" if dx >= dy else "side"
    return (dx, "end") if dx >= dy else (dy, "side")


def line_calls(data: dict) -> list[dict]:
    """The rallies of `data` whose ball lands near a line on the other side from its last touch, within CLOSE_S of it, by time; with a
    wrong call, any such landing. In or out from who won the point (the other team on a wrong call), the measured mark
    kept where it says the same; a close landing where it does not is left out. The page shows them on the video, whose
    camera zooms on their bounce (`framing.camera`)."""
    by_rally: dict[int, list[dict]] = {}
    for c in data["contacts"]:
        if c["type"] not in NO_BALL:
            by_rally.setdefault(c["rally"], []).append(c)
    out = []
    for k, rally in enumerate(data["rallies"]):
        played = by_rally.get(k, [])
        hits = [c for c in played if c["type"] in TOUCHES]
        if not rally.get("winner") or rally.get("redo") or not hits:
            continue
        hit = hits[-1]
        # The first bounce: the next ones, and those of a ball sent back, tell nothing.
        land = next((c for c in played if c["type"] == "floor" and hit["t"] < c["t"] <= hit["t"] + CLOSE_S), None)
        if land is None or None in (land["x"], land["y"], hit["x"]) or np.sign(land["x"]) == np.sign(hit["x"]):
            continue
        group = (data.get("teams") and hit.get("team")) or (1 if hit["side"] == "left" else 2)
        won = 3 - rally["winner"] if rally.get("wrongCall") else rally["winner"]
        is_in = won == group
        by, line = outside(land["x"], land["y"])
        agrees = (by <= BALL_R) == is_in
        if rally.get("wrongCall") or (agrees and abs(by) <= NEAR_M):
            out.append({"rally": k, "t": land["t"], "in": is_in, "wrongCall": bool(rally.get("wrongCall")), "mark": {"x": land["x"], "y": land["y"], "line": line} if agrees else None})
    return sorted(out, key=lambda c: c["t"])


def ball_track(match: Path, size: tuple[int, int], fps: float, times: np.ndarray | None = None) -> dict:
    """video.js's ball: the ball's place where it is seen in the rallies (their lead included), every BALL_STEP_S and
    at the corners between (BALL_CORNER), as flat [seconds, x, y, ...] samples, x and y fractions of the picture. The
    seconds are each frame's real ones (`times`, ball_path.frame_times), which the video plays it at: a frame's number drifts
    from them by a few frames over a match, and the trail drawn on the video would leave the ball; without them, the
    frame's number over `fps`."""
    lead, step = round(LEAD_S * fps), max(1, round(BALL_STEP_S * fps))
    rows, _ = rally_table(match)
    windows = ended([(int(r["start_frame"]), int(r["end_frame"])) for r in rows], answers(match, "end"))
    windows = [(start - lead, end) for start, end in merge_rallies(windows, rows, [{}] * len(rows), {a["start"] for a in answers(match, "join")})[0]]
    def inside(at: np.ndarray) -> np.ndarray:
        found = np.zeros(len(at), dtype=bool)
        for a, b in windows:
            found |= (at >= a) & (at <= b)
        return found

    seen = {frame: (x / size[0], y / size[1]) for frame, (x, y) in tables.seen(match / "ball.csv", inside).items()}

    def kept(frame: int) -> bool:
        before = frame - frame % step
        if before == frame:
            return True
        a, b = seen.get(before), seen.get(before + step)
        if a is None or b is None:
            return False
        share = (frame - before) / step
        off = [a[k] + (b[k] - a[k]) * share - seen[frame][k] for k in (0, 1)]
        return float(np.hypot(off[0], off[1] * size[1] / size[0])) > BALL_CORNER

    samples: list[float] = []
    for frame in sorted(seen):
        if kept(frame):
            seconds = float(times[frame]) if times is not None and frame < len(times) else frame / fps
            samples += [round(seconds, 3), round(seen[frame][0], 3), round(seen[frame][1], 3)]
    return {"samples": samples}


def natural_motion(samples: list[list[float]], seconds: float, teams: dict[int, int]) -> list[list[float]]:
    """The samples the page moves players with, `seconds` apart, each person's places as `player_samples` gives them without
    the tracker's noise: far off those around them (a box cut short, the feet of a jump), then filled across a short
    hole they could have walked while their team (`teams`, by person) has under TEAM_ON_COURT there, the players seen longest
    first, else another track holds that body and it would show twice; then smoothed, looking both ways so nothing lags."""
    rows = np.array([v for flat in samples for v in flat], float).reshape(-1, 3)
    at = np.repeat(np.arange(len(samples)), [len(flat) // 3 for flat in samples])
    # By person, in the order they come, then by sample.
    people, came, of = np.unique(rows[:, 0], return_index=True, return_inverse=True)
    order = np.argsort(of, kind="stable")
    ends = np.cumsum(np.bincount(of, minlength=len(people)))
    tracks = {int(people[i]): order[end - size : end] for i, end, size in ((i, ends[i], ends[i] - (ends[i - 1] if i else 0)) for i in np.argsort(came))}
    half = round(OUTLIER_S / seconds)
    reach = round(3 * SMOOTH_S / seconds)
    weights = np.exp(-0.5 * (np.arange(-reach, reach + 1) * seconds / SMOOTH_S) ** 2)
    spans: dict[int, tuple[int, np.ndarray]] = {}
    standing: dict[int, np.ndarray] = {team: np.zeros(len(samples), int) for team in set(teams.values())}
    for person, places in tracks.items():
        first = at[places[0]]
        span = np.full((at[places[-1]] - first + 1, 2), np.nan)
        span[at[places] - first] = rows[places, 1:]
        known = np.flatnonzero(np.isfinite(span[:, 0]))
        padded = np.pad(span, ((half, half), (0, 0)), constant_values=np.nan)
        around = [np.lib.stride_tricks.sliding_window_view(padded[:, axis], 2 * half + 1) for axis in (0, 1)]
        off = np.maximum(*(np.abs(span[known, axis] - medians(around[axis][known])) for axis in (0, 1))) > OUTLIER_M
        span[known[off]] = np.nan
        spans[person] = first, span
        if person in teams:
            standing[teams[person]][first + np.flatnonzero(np.isfinite(span[:, 0]))] += 1
    for person in sorted(spans, key=lambda person: -len(np.unique(at[tracks[person]]))):
        first, span = spans[person]
        count = standing.get(teams.get(person))
        known = np.flatnonzero(np.isfinite(span[:, 0]))
        for a, b in zip(known, known[1:]):
            hole = (b - a) * seconds
            if b - a < 2 or hole > FILL_S or np.hypot(*(span[b] - span[a])) / hole > FILL_M_S:
                continue
            if count is not None:
                if (count[first + a + 1 : first + b] >= TEAM_ON_COURT).any():
                    continue
                count[first + a + 1 : first + b] += 1
            span[a + 1 : b] = span[a] + (span[b] - span[a]) * ((np.arange(a + 1, b) - a)[:, None] / (b - a))
    out: list[list[float]] = [[] for _ in samples]
    for person, (first, span) in spans.items():
        there = np.isfinite(span[:, 0])
        spread = lambda values: np.convolve(values, weights)[reach : reach + len(span)]  # noqa: E731
        share = spread(there.astype(float))
        smooth = np.stack([spread(np.nan_to_num(span[:, axis])) / np.maximum(share, 1e-9) for axis in (0, 1)], 1)
        for k, x, y in zip((first + np.flatnonzero(there)).tolist(), *smooth[there].T.tolist()):
            out[k] += (person, round(x, 2), round(y, 2))
    return out


def medians(values: np.ndarray) -> np.ndarray:
    """The median of each row's numbers, its NaN left out (one number at least): `np.nanmedian`, three times faster on
    short rows."""
    ordered, count = np.sort(values, axis=1), np.isfinite(values).sum(axis=1)
    row = np.arange(len(values))
    return (ordered[row, (count - 1) // 2] + ordered[row, count // 2]) / 2


def position_files(players: dict, fps: float) -> list[str]:
    """`positions/N.js`'s contents, each POSITIONS_S of the players' positions the page loads as it plays them
    (`unpackFile`): its samples' count, then per person the runs of samples they are away and there, in turn, and their
    moves since their last position in the file, in POSITION_CM."""
    every = round(POSITIONS_S * fps / players["step"])
    samples = players["samples"]
    files = []
    for n, start in enumerate(range(0, len(samples), every)):
        chunk = samples[start : start + every]
        by_person: dict[int, dict[int, tuple[float, float]]] = {}
        for k, flat in enumerate(chunk):
            for person, x, y in zip(flat[0::3], flat[1::3], flat[2::3]):
                by_person.setdefault(person, {})[k] = (x, y)
        columns = []
        for person, places in sorted(by_person.items()):
            runs, xs, ys = [], [], []
            there, run = False, 0
            was_x, was_y = 0, 0
            for k in range(len(chunk)):
                if (k in places) != there:
                    runs.append(run)
                    there, run = not there, 0
                run += 1
                if k in places:
                    x, y = round(places[k][0] * 100 / POSITION_CM), round(places[k][1] * 100 / POSITION_CM)
                    xs.append(x - was_x)
                    ys.append(y - was_y)
                    was_x, was_y = x, y
            columns.append([person, [*runs, run] if there else runs, xs, ys])
        files.append(f"window.MATCH_POSITIONS({n},{json.dumps([len(chunk), columns], separators=(',', ':'))});\n")
    return files


def places_at(players: dict, t: float, fps: float, back: int) -> dict[int, tuple[float, float]]:
    """Each player's place at `t`, or their last one up to `back` samples before."""
    at = round(t * fps / players["step"])
    seen: dict[int, tuple[float, float]] = {}
    for flat in reversed(players["samples"][max(0, at - back) : at + 1]) if at < len(players["samples"]) else ():
        for person, x, y in zip(flat[0::3], flat[1::3], flat[2::3]):
            seen.setdefault(person, (x, y))
    return seen


def with_landings(contacts: list[dict], players: dict, fps: float) -> list[dict]:
    """`contacts` with, on each ball landing in after a point, the players' positions then in `around`: the
    stats' balls dropped between two players read them, without the positions' files. As the page's `playersAt`,
    a player missing from a few samples stays where they were last seen for up to HOLD_S."""
    back = round(HOLD_S * fps / players["step"])
    out = []
    for k, c in enumerate(contacts):
        before = contacts[k - 1] if k else None
        if c["type"] != "floor" or c.get("x") is None or c.get("y") is None or not before or before["rally"] != c["rally"] or before["result"] != "point":
            out.append(c)
            continue
        seen = places_at(players, c["t"], fps, back)
        out.append({**c, "around": [v for person, (x, y) in seen.items() for v in (person, x, y)]})
    return out


def jumped(found: list[dict], table: dict[int, dict], find: Callable, by_frame: dict[int, list[dict]], match: Path, video: Path, calibration: Calibration, fps: float) -> None:
    """Writes on each attack its player's jump where `jumps.measure` finds one: `late`, the ms from the flight's top to
    the hit, `air` its takeoff and landing in seconds from the touch, `jump` its height (from the flight time) and `drift`
    how far it carried towards the net, in metres. The attacker's track is the one showing their identity at the contact; the
    poses stay in jumps.json, the tracks' rows around each attack in jumps_rows.npz."""
    attacks = []
    for c in found:
        person = table.get(c["person"]) if c["type"] == "attack" and c["person"] is not None else None
        if person is None or person["number"] is None:
            continue
        track = next((int(r["track"]) for r in by_frame.get(c["f"], []) if find(int(r["track"]), c["f"]) == (person["team"], person["number"])), None)
        if track is not None:
            attacks.append((c, track))
    if not attacks:
        return
    pairs = [(c["f"], t) for c, t in attacks]
    rows = jumps.attack_rows(match / "players.csv", pairs, fps, match / "jumps_rows.npz")
    poses = jumps.pose_all(video, pairs, rows, fps, match / "jumps.json")
    ball = jumps.read_ball(match / "ball.csv", {f for c, _ in attacks for f in jumps.window(c["f"], fps)}) if (match / "ball.csv").exists() else {}
    for c, t in attacks:
        got = jumps.measure(c["f"], rows[(c["f"], t)], poses[f"{c['f']}:{t}"], calibration, fps, ball)
        if got is None:
            continue
        c["late"] = got["late"]
        # The 3D figure jumps around the touch: a flight not holding it (the touch's frame off the hit) keeps the default.
        if got["takeoff"] < c["f"] < got["landing"]:
            c["air"] = [round((got["takeoff"] - c["f"]) / fps, 2), round((got["landing"] - c["f"]) / fps, 2)]
        c["jump"] = got["height"]
        if got["drift_m"] is not None:
            c["drift"] = got["drift_m"]


def other_half(c: dict, rallies: list[dict], players: dict, fps: float, people: dict, back: int) -> dict[int, tuple[float, float]] | None:
    """The players of the team across the net from touch `c` in their half then, (depth, across) in their frame: metres
    from the net and toward their right as they face it; None without teams."""
    left = rallies[c["rally"]]["left"]
    if not left:
        return None
    # They face the net from the other half: on the right half their right is the far sideline.
    sign = 1 if c["side"] == "left" else -1
    team = 3 - left if sign > 0 else left
    seen = places_at(players, c["t"], fps, back)
    return {person: (sign * x, -sign * y) for person, (x, y) in seen.items() if (people.get(person) or people.get(str(person)) or {}).get("team") == team and sign * x > 0}


def defended(contacts: list[dict], rallies: list[dict], players: dict, fps: float, people: dict) -> list[dict]:
    """`contacts` with, on each attack, where it was hit in `hit` [depth, across], its `block` (1 or 2
    blockers, `defense.doubled`) and the other half's defenders then in `defense`, flat [person, depth, across, position,
    ...], in metres from the net and toward the defenders' right: the positions the perimeter's (`defense.assign`), the
    owner's system, which the page keeps in every system; a defender left over has none. The players held as in
    `with_landings`."""
    back = round(HOLD_S * fps / players["step"])
    out = []
    for k, c in enumerate(contacts):
        here = other_half(c, rallies, players, fps, people, back) if c["type"] == "attack" and c.get("x") is not None and c.get("y") is not None else None
        if here is None:
            out.append(c)
            continue
        start, _, _ = defense.flight(contacts, k)
        double = defense.doubled(here)
        found = defense.assign(defense.layout("perimeter", start[1], double), here)
        flat = [round(v, 1) for person, (_, _, p) in found.items() for v in (person, *here[person], p)]
        out.append({**c, "hit": [round(v, 1) for v in start], "block": 2 if double else 1, **({"defense": flat} if found else {})})
    return out


def received(contacts: list[dict], rallies: list[dict], players: dict, fps: float, people: dict) -> list[dict]:
    """`contacts` with, on each serve, the receiving team's players at the hit in `receive`, flat [person, depth, across,
    ...] in their frame as `defended`'s. The players held as in `with_landings`."""
    back = round(HOLD_S * fps / players["step"])
    out = []
    for c in contacts:
        here = other_half(c, rallies, players, fps, people, back) if c["type"] == "serve" else None
        out.append({**c, "receive": [round(v, 1) for person, place in here.items() for v in (person, *place)]} if here else c)
    return out


def linked(source: Path, target: Path) -> None:
    """`target` the same file as `source`, taking no room (a hard link), else a copy keeping its date."""
    target.unlink(missing_ok=True)
    try:
        os.link(source, target)
    except OSError:
        shutil.copy2(source, target)


# film.HIGHLIGHTS: the match's film among the players'.
FILM_HIGHLIGHTS = "*"


def film_keys(people: dict) -> dict[tuple[int, str], str]:
    """Each named player's (team, name) and their film's key: the name, with its team ("2:Thomas") when both teams have it."""
    named = dict.fromkeys((q.get("team"), q["name"]) for q in people.values() if q.get("name"))
    both = {n for t, n in named if t in (1, 2) and (3 - t, n) in named}
    return {(t, n): f"{t}:{n}" if n in both else n for t, n in named}


def copy_films(films: Path | None, site: Path, names: set[str] = frozenset()) -> dict[str, str]:
    """The films of the folder `films`, the match's and those of the players `names`, in SITE/films/, unchanged ones left there,
    by name their addresses. A film of a name no longer on the page (a renamed player's) is deleted from `films` too."""
    target = site / "films"
    manifest = films / "manifest.json" if films else None
    made = json.loads(manifest.read_text(encoding="utf-8")) if manifest and manifest.exists() else {}
    kept = {name: e for name, e in made.items() if name in names or name == FILM_HIGHLIGHTS}
    if kept != made:
        for e in made.values():
            if e["file"] not in {k["file"] for k in kept.values()}:
                (films / e["file"]).unlink(missing_ok=True)
        files.write_text(manifest, json.dumps(kept, indent=1, ensure_ascii=False) + "\n")
    made = {name: e for name, e in kept.items() if (films / e["file"]).exists()}
    if not made:
        shutil.rmtree(target, ignore_errors=True)
        return {}
    target.mkdir(exist_ok=True)
    for path in target.iterdir():
        if path.name not in {e["file"] for e in made.values()}:
            path.unlink()
    for e in made.values():
        source, copied = films / e["file"], target / e["file"]
        if not copied.exists() or copied.stat().st_mtime != source.stat().st_mtime or copied.stat().st_size != source.stat().st_size:
            linked(source, copied)
    return {name: f"films/{e['file']}?v={e['hash']}" for name, e in made.items()}


# One point of a video's byte index every this many seconds of it.
INDEX_S = 10.0


def mp4_boxes(f: BinaryIO, start: int, end: int) -> Iterator[tuple[bytes, int, int]]:
    """The boxes of the open MP4 file `f` between `start` and `end`: their kind, where their content starts and ends."""
    at = start
    while at + 8 <= end:
        f.seek(at)
        size, kind = struct.unpack(">I4s", f.read(8))
        head = 8
        if size == 1:
            size, head = struct.unpack(">Q", f.read(8))[0], 16
        elif size == 0:
            size = end - at
        if size < head:
            return
        yield kind, at + head, at + size
        at += size


def frames_index(path: Path) -> list[list[float]] | None:
    """Where the MP4 file at `path` holds its video: [time (s), share of the file] every INDEX_S, from its first chunk to
    its last; None without a video track. Chromium places what it loaded of a video at that byte's share of the file in
    its timeline: the page reads it back through this."""
    size = path.stat().st_size
    with open(path, "rb") as f:
        def child(kind: bytes, start: int, end: int) -> tuple[int, int] | None:
            return next(((a, b) for k, a, b in mp4_boxes(f, start, end) if k == kind), None)

        def table(box: tuple[int, int], skip: int, dtype: str, width: int) -> np.ndarray:
            f.seek(box[0] + 4)
            count = struct.unpack(">I", f.read(4))[0]
            f.seek(box[0] + 8 + skip)
            return np.frombuffer(f.read(count * width * np.dtype(dtype).itemsize), dtype).reshape(count, width).astype(np.int64)

        moov = child(b"moov", 0, size)
        for kind, a, b in mp4_boxes(f, *moov) if moov else []:
            mdia = child(b"mdia", a, b) if kind == b"trak" else None
            hdlr = mdia and child(b"hdlr", *mdia)
            if not hdlr:
                continue
            f.seek(hdlr[0] + 8)
            if f.read(4) != b"vide":
                continue
            mdhd = child(b"mdhd", *mdia)
            f.seek(mdhd[0])
            f.seek(mdhd[0] + (20 if f.read(1)[0] else 12))
            timescale = struct.unpack(">I", f.read(4))[0]
            stbl = child(b"stbl", *child(b"minf", *mdia))
            deltas = table(child(b"stts", *stbl), 0, ">u4", 2)
            to_chunk = table(child(b"stsc", *stbl), 0, ">u4", 3)
            stco, co64 = child(b"stco", *stbl), child(b"co64", *stbl)
            offsets = table(stco, 0, ">u4", 1)[:, 0] if stco else table(co64, 0, ">u8", 1)[:, 0]
            times = np.concatenate([[0], np.cumsum(np.repeat(deltas[:, 1], deltas[:, 0]))]) / timescale
            # Samples in each chunk, from the runs of chunks sharing a count.
            per_chunk = np.zeros(len(offsets), np.int64)
            for (first, count, _), following in zip(to_chunk, [*to_chunk[1:, 0], len(offsets) + 1]):
                per_chunk[first - 1 : following - 1] = count
            starts = times[np.minimum(np.cumsum(per_chunk) - per_chunk, len(times) - 1)]
            kept = sorted({*np.unique(np.floor(starts / INDEX_S), return_index=True)[1].tolist(), len(starts) - 1})
            return [[round(float(starts[k]), 2), round(float(offsets[k]) / size, 8)] for k in kept]
    return None


@functools.cache
def built(template: Path) -> dict[str, tuple[bytes, int]]:
    """The files of a page's build, `template`, with their dates, read once: a build made while the app runs waits for its
    restart, its server's code and its page's always the same version's."""
    return {p.relative_to(template).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns) for p in template.rglob("*") if p.is_file()}


def lay(template: Path, folder: Path) -> None:
    """`template`'s files (`built`) in `folder`, over those there."""
    for name, (content, date) in built(template).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        os.utime(path, ns=(date, date))


def write_site(data: dict, players: dict | None, video: Path | None, site: Path, copy: bool, ball: dict | None = None, small: Path | None = None, voice: dict | None = None, films: Path | None = None, pieces: list[list[float]] | None = None) -> None:
    """The page, data.js, the positions' files, the touches' 3D places in ball3d.js, which the 3D view loads, the commentary's `voice` (`speech.voice_index`) and, unless `video` is None, the video,
    its `small` copy the page plays in a small player, its poster, a frame from the middle of the first rally, and
    `ball`: the ball's places and the automatic zoom's camera in video.js, which the page loads to draw on the video and
    zoom it (the source; the copies come cut by it). With `pieces` (`timeline.py`) the video plays the match shorter: the
    data, the ball and the positions on its time, `voice` already so."""
    site.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(site / "assets", ignore_errors=True)
    lay(TEMPLATE, site)
    # A previous build's footage goes, whatever the case of its name: the page may now hold none.
    for old in site.iterdir():
        if old.name == "poster.webp" or old.suffix.lower() in files.VIDEOS:
            old.unlink()
    first = data["rallies"][0] if data["rallies"] else {"start": 0, "end": 0}
    data = {**data, "video": video and video.name}
    if video and small:
        data["small"] = small.name
    index = {p.name: points for p in filter(None, (video, video and small)) if (points := frames_index(p))}
    if index:
        data["index"] = index
    middle = (first["start"] + first["end"]) / 2
    if pieces:
        middle = float(timeline.to_copy(pieces, np.array([middle]))[0])
    if video and poster(video, int(np.searchsorted(decode.timestamps(video), middle)), site / "poster.webp"):
        data["poster"] = versioned(site / "poster.webp")
    (site / "players.js").unlink(missing_ok=True)
    shutil.rmtree(site / "positions", ignore_errors=True)
    if players and "natural" not in players:
        # Kept in `players` for the next page built from them (`build`'s `made`): the same teams, the same motion.
        players["natural"] = natural_motion(players["samples"], players["step"] / data["fps"], {int(person): q["team"] for person, q in (data.get("people") or {}).items()})
    moving = players and {**{k: v for k, v in players.items() if k != "natural"}, "samples": players["natural"]}
    # On the shorter video's time, a sample of the match for each of its own.
    positions = position_files(timeline.retimed_positions(moving, data["fps"], pieces) if pieces else moving, data["fps"]) if moving else []
    if positions:
        (site / "positions").mkdir()
        for n, content in enumerate(positions):
            (site / "positions" / f"{n}.js").write_text(content, encoding="utf-8")
        data["positions"] = {"step": players["step"], "every": round(POSITIONS_S * data["fps"] / players["step"]), "files": len(positions), "cm": POSITION_CM}
        data["contacts"] = with_landings(data.get("contacts", []), players, data["fps"])
        if data.get("teams"):
            data["contacts"] = defended(data["contacts"], data["rallies"], moving, data["fps"], data.get("people") or {})
            data["contacts"] = received(data["contacts"], data["rallies"], moving, data["fps"], data.get("people") or {})
            data["defense"] = {"modes": list(defense.MODES), **defense.table()}
    if pieces:
        data = timeline.retimed(data, pieces)
        if ball:
            seen = timeline.retimed_ball(np.array(ball["samples"], dtype=float).reshape(-1, 3), pieces)
            ball = {**ball, "samples": [round(float(v), 3) for v in seen.ravel()]}
    # ball.js: its name until 16 Nov.
    for old in ("ball.js", VIDEO_JS):
        (site / old).unlink(missing_ok=True)
    video_js = video and ball and f"window.MATCH_VIDEO = {json.dumps(ball, separators=(',', ':'))};\n"
    if video_js:
        (site / VIDEO_JS).write_text(video_js, encoding="utf-8")
    (site / "ball3d.js").unlink(missing_ok=True)
    places = data.pop("ball3d", None)
    places_js = f"window.MATCH_BALL3D = {json.dumps(places, separators=(',', ':'))};\n" if places else ""
    if places_js:
        (site / "ball3d.js").write_text(places_js, encoding="utf-8")
    if places_js:
        data["ball3d"] = True
    shutil.rmtree(site / "voice", ignore_errors=True)
    voice_js = ""
    if voice:
        (site / "voice").mkdir()
        for clip in {row[1] for row in voice["lines"]} | set(voice["replay"].values()):
            shutil.copy2(voice["folder"] / clip, site / "voice" / clip)
        voice_js = f"window.MATCH_VOICE = {json.dumps({'lines': voice['lines'], 'replay': voice['replay']}, separators=(',', ':'), ensure_ascii=False)};\n"
        (site / "voice" / "index.js").write_text(voice_js, encoding="utf-8")
        data["voice"] = True
    # Real footage: only beside a page that has the video, which the hosted one keeps behind its password.
    shown_films = copy_films(films if video else None, site, set(film_keys(data.get("people", {})).values()))
    if shown_films:
        data["films"] = shown_films
    data["format"] = FORMAT
    write_data(site, data)
    # Copied with their dates: an upload skips the unchanged ones.
    for kept in filter(None, (video, video and small)):
        if copy:
            linked(kept, site / kept.name)
        else:
            try:
                (site / kept.name).symlink_to(kept.resolve())
            except OSError:
                # Windows lets only an administrator or its developer mode make one.
                linked(kept, site / kept.name)


def version(site: Path, data: dict) -> str:
    """data.js's `v` for `data` (without it): its content and the files the page at `site` loads by it. The unhashed scripts
    load with it in their URL: a host or CDN caching them by URL serves each build its own. Not the code: online it is named
    by its content (`matches.share_code`), the review's server has the browser ask for it each time."""
    loaded = [site / "positions" / f"{n}.js" for n in range((data.get("positions") or {}).get("files", 0))]
    loaded += [site / VIDEO_JS, site / "ball3d.js", site / "voice" / "index.js"]
    # As read back from data.js: renew_code finds the same.
    text = json.dumps(json.loads(json.dumps(data)), sort_keys=True) + "".join(p.read_text(encoding="utf-8") for p in loaded if p.exists())
    return hashlib.sha256(text.encode()).hexdigest()[:10]


def write_data(site: Path, data: dict) -> None:
    """data.js holding `data` with its `v`, and the page loading it under that address."""
    data["v"] = version(site, data)
    text = f"window.MATCH = {json.dumps(data, separators=(',', ':'), ensure_ascii=False)};\n"
    # Its date kept when it stays: an upload skips it.
    if not (site / "data.js").exists() or (site / "data.js").read_text(encoding="utf-8") != text:
        (site / "data.js").write_text(text, encoding="utf-8")
    page = built(TEMPLATE)["index.html"][0].decode("utf-8").replace('src="data.js"', f'src="data.js?v={data["v"]}"')
    if data.get("videoPage"):
        # Its head goes there before anything shows when the browser holds the videos' key.
        page = page.replace("<html ", f'<html data-video-page="{html.escape(data["videoPage"])}" ', 1)
    (site / "index.html").write_text(page, encoding="utf-8")


def page_data(site: Path) -> dict | None:
    """The data.js of the page at `site`, None without one."""
    return files.read_js(site / "data.js")


def renew_code(site: Path) -> None:
    """The hosted page at `site` with the page's code as built now (TEMPLATE), its data as it is: a change of the page's
    code alone reaches it without building its data again (`matches.upload_all`), its data.js as it was."""
    data = page_data(site)
    data.pop("v", None)
    shutil.rmtree(site / "assets", ignore_errors=True)
    lay(TEMPLATE, site)
    write_data(site, data)
    (site / "review-app.js").unlink(missing_ok=True)


def versioned(path: Path, folder: str = "") -> str:
    """`path`'s address beside the page with its content's hash: the host lets browsers keep it for
    good, a new picture getting a new address."""
    v = hashlib.sha256(path.read_bytes()).hexdigest()[:10]
    return f"{folder}/{path.name}?v={v}" if folder else f"{path.name}?v={v}"


def build(
    match: Path,
    video: Path,
    court: Path,
    site: Path,
    copy: bool = False,
    theme: str = CLUB,
    footage: str = "none",
    club: int | str | None = None,
    pictured: set[int] = frozenset(),
    pictures: bool = True,
    light: Path | None = None,
    link: str | None = None,
    feedback: str | None = None,
    small: Path | None = None,
    review: bool = False,
    share: jobs.Share = jobs.quiet,
    made: tuple[dict, dict | None] | None = None,
) -> dict:
    """The match page in `site` with the `footage` FOOTAGE says (`club` the user's team) and the
    pictures of the `pictured` teams' players; `light` a lighter copy of `video` on its timeline for
    the page to play with the full footage, `small` a 720p one played in a small player, and `link`, on a page without footage, where the same
    page with it is (behind a password); `feedback` where viewers report what is wrong in a moment
    (none: they are not asked); `review` keeps the review's screens (review-app.js) beside it; `made` the match's data
    (`computed`) when another page took it already; returns data.js's match. The share done told as it goes (`share`). ValueError for `light` or `small`
    without the video."""
    if (light or small) and footage != "full":
        raise ValueError("--light-video and --small-video go with --footage full")
    # Its parts' shares of the time, measured on the second match (15 Nov): players.csv read for the samples, the rest of
    # the data, the pictures, the ball, the zoom's views, the files written.
    part = jobs.parts(share, {"rows": 3.6, "data": 3.5, "photos": 2.0 if pictures else 0.0, "ball": 1.5, "views": 1.7, "write": 4.1})
    if made:
        # The players' positions only read below.
        data, players = deepcopy(made[0]), made[1]
    else:
        data, players = computed(match, video, court, part("rows"))
    part("data")(1.0)
    from volleyball_stats.pictures import PHOTO_SHOWN, kept_photos, photos

    shown = footage == "full"
    if pictures:
        shutil.rmtree(site / "players", ignore_errors=True)
        photos(match, video, data["people"], site / "players", pictured, match / PHOTO_SHOWN if review else None)
    else:
        kept_photos(data["people"], site, match, ("photo",), match / PHOTO_SHOWN if review else None)
    # The looks the review made and corrected; only beside the video (the hosted one behind its password).
    if not review:
        for person in data["people"].values():
            person.pop("look", None)
        kept_photos(data["people"], match / "review", match, ("look",))
    elif not pictures:
        # The looks from the card pictures kept: no new picture needed (a few seconds, each parsed once).
        likeness.dress(match, data["people"], {key: site / p["photo"].split("?")[0] for key, p in data["people"].items() if p.get("photo") and (site / p["photo"].split("?")[0]).exists()})
    hide_looks(data["people"], shown)
    part("photos")(1.0)
    # The logo's folder, and the one older builds named brand/.
    for folder in ("club", "brand"):
        shutil.rmtree(site / folder, ignore_errors=True)
    data["club"] = club_page(theme, site)
    data["videoPage"] = None if shown else link
    data["feedback"] = feedback
    ball = None
    if shown and (match / "ball.csv").exists():
        from volleyball_stats.ball_path import frame_times

        ball = ball_track(match, decode.size(video), data["fps"], frame_times(video))
    part("ball")(1.0)
    if shown and (match / "players.csv").exists():
        samples = np.array(ball["samples"] if ball else [], dtype=float).reshape(-1, 3)
        data["views"] = framing.views(framing.read_boxes(match / "players.csv", decode.size(video), data["fps"]), data["rallies"], [c for c in data["contacts"] if c["type"] not in NO_PLAYER], samples)
    pieces = None
    if shown:
        # The automatic zoom: the copies are cut by the camera recorded with them (`zoomed`), on their own shorter time
        # (`timeline.py`), which the page draws on them with; on the source (the review's page) the page zooms by the
        # camera of the views now.
        made = video_copies.recorded(match, light) if light else None
        data["lineCalls"] = line_calls(data)
        seen = np.array((ball or {}).get("samples", []), dtype=float).reshape(-1, 3)
        if made:
            camera, pieces = made["camera"], made["map"]
        else:
            camera = framing.camera_spans(framing.camera(data.get("views", []), seen, data["duration"], framing.bounces(data["lineCalls"], seen, data["rallies"])))
        ball = {**(ball or {"samples": []}), "camera": camera}
        data["zoomed"] = made is not None
    part("views")(1.0)
    # The commentary placed on the time the video plays, none of it over a cut, which fades the sound out.
    voice = voice_index(match, timeline.retimed(data, pieces), tuple(at + side * timeline.CUT_FADE_S for at in timeline.cuts(pieces) for side in (-1, 1))) if pieces else voice_index(match, data)
    write_site(data, players, (light or video) if shown else None, site, copy, ball, small, voice, match / "films", pieces)
    part("write")(1.0)
    if not review:
        (site / "review-app.js").unlink(missing_ok=True)
    return data


def computed(match: Path, video: Path, court: Path, share: jobs.Share = jobs.quiet) -> tuple[dict, dict | None]:
    """`match_data` for `build`, the court checked against the video: computed once for the pages of a match (`made`)."""
    calibration = Calibration.load(court)
    calibration.check(decode.size(video))
    return match_data(match, video, calibration, share)


# The review's page's inputs when it was last built (`review_inputs`), in its folder.
BUILT_FROM = "built_from.txt"
# The answers the review's page was built with, by id, in its folder: it shows the corrections of later ones over it.
SHOWN = "shown.json"
# The match's files no page reads: the pages and pictures made from it, and what the review server writes beside them
# (review.STALE_PHOTOS, review.TIMINGS, backup.STATE, hosted.HOSTED and HOSTED_PAGE, review_server.FEEDBACK, review_time.FILE,
# review.COMMENTS and APPLIED, review_answers.ABSENT and PRESENT, film.PICKS, ball_path.BALL_CACHE, learn.HISTORY): a review session's own files would rebuild its page at every open.
NOT_READ = {"review", "site", "crops", "before-rerun", "photo_moments", "photos_stale", "review_timings.json", ".sync.json", "hosted.json", "hosted_page.json", "feedback.log"}
NOT_READ |= {"review_time.jsonl", "rally_comments.json", "identity_applied.json", "absent_names.json", "present_names.json", "highlight_picks.json", "film_ball.json", "learn.json"}


def stamped(paths: Iterable[Path]) -> str:
    """The files of `paths`, folders with all they hold, with their sizes and times."""
    lines = []
    for path in paths:
        for file in sorted(path.rglob("*")) if path.is_dir() else [path]:
            try:
                if "__pycache__" not in file.parts and not file.name.endswith(".tmp") and file.is_file():
                    stat = file.stat()
                    lines.append(f"\n{file}\t{stat.st_size}\t{stat.st_mtime_ns}")
            except FileNotFoundError:
                # Removed since listed.
                continue
    return "".join(lines)


@functools.cache
def code_stamp() -> str:
    """This code's and its page's files, read once as `built`: a page an app still on its start's version builds after an
    update is that version's, made again by the next start."""
    return stamped([Path(__file__).parent])


def review_inputs(match: Path, video: Path, court: Path, theme: str) -> str:
    """What the review's page of `match` is built from, as a stamp of the files' sizes and times: the match's (but
    NOT_READ), the other matches' looks (`likeness.chosen`), the video, the court, the club and its themes, and this code with
    the page's (`code_stamp`)."""
    paths = [*(p for p in match.iterdir() if p.name not in NOT_READ), *match.parent.glob(f"*/{likeness.CHOICES}"), video, court]
    paths += [club_settings.FOLDER, club_settings.THEMES]
    return hashlib.sha256((theme + stamped(paths) + code_stamp()).encode()).hexdigest()


def review_kept(match: Path, video: Path, court: Path, theme: str) -> bool:
    """Whether the review's page of `match` was built from the files it would be built from now (`review_inputs`)."""
    built = match / "review" / BUILT_FROM
    return (match / "review" / "data.js").exists() and built.exists() and built.read_text(encoding="utf-8") == review_inputs(match, video, court, theme)


def review_page(
    match: Path, video: Path, court: Path, theme: str = CLUB, pictures: bool = True, share: jobs.Share = jobs.quiet, leave_out: frozenset[str] = frozenset()
) -> dict:
    """The review's own page in MATCH/review/, with the video and every picture: the published one
    stays as it was built. Without `pictures`, each player keeps their last one (`pictures.refresh_photos`). Built without
    the answers `leave_out` (their ids), the answers it was built with recorded (SHOWN)."""
    from volleyball_stats.review_answers import log_of

    site = match / "review"
    inputs = review_inputs(match, video, court, theme)
    with_ids = [e["id"] for e in log_of(match) if e["id"] not in leave_out]
    # Gone while it builds: a build stopped half-way is never kept.
    (site / BUILT_FROM).unlink(missing_ok=True)
    _LEFT_OUT[match.resolve()] = leave_out
    try:
        data = build(match, video, court, site, theme=theme, footage="full", pictured={1, 2}, feedback="feedback", pictures=pictures, review=True, share=share)
    finally:
        _LEFT_OUT.pop(match.resolve(), None)
    site.mkdir(parents=True, exist_ok=True)
    files.write_text(site / SHOWN, json.dumps(with_ids))
    files.write_text(site / BUILT_FROM, inputs)
    return data


def shown(match: Path, log: list[dict]) -> set[str]:
    """The answers of `log` the review's page of `match` was built with, by id (SHOWN), those applied since too; all of them
    for a page built before that record."""
    ids = {e["id"] for e in log}
    built = files.read_json(match / "review" / SHOWN, None)
    if not isinstance(built, list):
        return ids
    return (set(built) | {e["id"] for e in log if e.get("applied", True)}) & ids


def hide_looks(people: dict[int, dict], shown: bool) -> None:
    """`people` without their looks (hair, skin: taken from the video) on a page without the video (the open hosted one):
    the video goes online behind its password only."""
    if not shown:
        for person in people.values():
            person.pop("look", None)


def patch_people(site: Path, people: dict) -> None:
    """The page at `site` showing `people`, its data.js under a new address."""
    data = page_data(site)
    old = data.pop("v")
    data["people"] = people
    new = version(site, data)
    if new == old:
        return
    files.write_text(site / "data.js", f"window.MATCH = {json.dumps({**data, 'v': new}, separators=(',', ':'), ensure_ascii=False)};\n")
    index = site / "index.html"
    files.write_text(index, index.read_text(encoding="utf-8").replace(f"data.js?v={old}", f"data.js?v={new}"))


def publish(match: Path, video: Path, court: Path, theme: str, given: dict, site: Path | None = None, share: jobs.Share = jobs.quiet, made: tuple[dict, dict | None] | None = None) -> tuple[dict, dict]:
    """The page to publish, MATCH/site/ built with page.json's choices, those `given` (not None)
    replacing theirs and saved back, or `site` (to host) with only those `given`: no footage nor
    pictures unless asked, from the data `made` when given (`build`); returns data.js's match and the choices. ValueError for a choice needing a
    club without one, or a court calibrated on another video."""
    path = match / "page.json"
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() and site is None else {}
    settings = {"footage": "none", "club": None, "pictures": False, "copy": False, "light": None, "small": None, "link": None, "feedback": None, **saved}
    settings.update({k: v for k, v in given.items() if v is not None})
    # A page saved with a blur, an option since removed, shows no video.
    if settings["footage"] not in FOOTAGE:
        settings["footage"] = "none"
    if settings["club"] is None and settings["pictures"]:
        raise ValueError("--pictures needs --club 1, 2 or both")
    if site is None:
        path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    pictured = ({1, 2} if settings["club"] == "both" else {settings["club"]}) if settings["pictures"] else set()
    light = Path(settings["light"]) if settings["light"] else None
    small = Path(settings["small"]) if settings["small"] else None
    data = build(match, video, court, site or match / "site", settings["copy"], theme, settings["footage"], settings["club"], pictured, light=light, link=settings["link"], feedback=settings["feedback"], small=small, share=share, made=made)
    return data, settings


def main() -> None:
    themes = sorted(p.parent.name for p in club_settings.THEMES.glob(f"*/{club_settings.THEME_FILE}"))
    parser = argparse.ArgumentParser(description="Build the static match page from the pipeline's outputs.")
    parser.add_argument("match", type=Path, help="The match's outputs directory (outputs/matches/VIDEO)")
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--court", type=Path, required=True, help="Court calibration JSON the match was run with")
    parser.add_argument("--out", type=Path, help="Site directory (default: MATCH/site)")
    parser.add_argument("--footage", choices=FOOTAGE, help="What the page shows of the video (default: the previous build's, none with --out: the court's top view replays the moments)")
    parser.add_argument("--club", type=lambda v: v if v == "both" else int(v), choices=(1, 2, "both"), help="Your team, 1 or 2 (team 1 is on the left at the first rally), or both (two teams of your club)")
    parser.add_argument("--pictures", action=argparse.BooleanOptionalAction, help="Your team's players' pictures on their cards (needs --club)")
    parser.add_argument("--copy-video", action=argparse.BooleanOptionalAction, help="Copy the video instead of symlinking it, for hosting")
    parser.add_argument("--light-video", type=Path, help="A lighter copy of --video on its timeline (e.g. 1440p) for the page to play with --footage full; the data still come from --video")
    parser.add_argument("--small-video", type=Path, help="A 720p H.264 copy of --video on its timeline that the page plays while its player is small (not full screen, no zoom on the ball)")
    parser.add_argument("--feedback", help="Where viewers report what is wrong in a moment (e.g. /volleyball/feedback, the hosting's nginx keeps them); none asks nothing")
    parser.add_argument("--video-page", help="On a page without the video, a link to the same page with it, behind a password (e.g. video/)")
    parser.add_argument("--theme", default=CLUB, help=f"Club theme: {CLUB} (the app's), one of branding/NAME/brand.json ({', '.join(themes)}) or none (default: {CLUB})")
    args = parser.parse_args()
    try:
        data, settings = publish(args.match, args.video, args.court, args.theme, {"footage": args.footage, "club": args.club, "pictures": args.pictures, "copy": args.copy_video, "light": args.light_video and str(args.light_video), "small": args.small_video and str(args.small_video), "link": args.video_page, "feedback": args.feedback}, args.out)
    except ValueError as error:
        parser.error(str(error))
    site = args.out or args.match / "site"
    sizes = ", ".join(f"{name} {(site / name).stat().st_size / 1e3:.0f} KB" for name in ("data.js",) if (site / name).exists())
    shown = {"none": "no video", "full": "video"}[settings["footage"]]
    print(f"{len(data['contacts'])} contacts, {len(data['rallies'])} rallies, {sizes}, {shown}{', pictures' if settings['pictures'] else ''} -> {site / 'index.html'}")


if __name__ == "__main__":
    main()
