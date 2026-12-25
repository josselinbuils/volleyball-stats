"""Player identity: the player tracks linked into one identity per real player for the whole match,
numbered 1..N per team.

players.py's tracks break at occlusions and swap players where two cross (at the net, in the huddles
after a point). Each track is cut in the middle of every crowd episode, where its box lies under
another one, into segments that hold one player nearly always. A segment is described by a person
re-identification embedding (OSNet-AIN trained on MSMT17, whole box plus upper and lower halves)
averaged over its clearest boxes, then whitened within its team: teammates share the jersey and
differ in faint directions. Per team, segments are followed in time order and handed to identities
by an optimal assignment on the distance to each identity's prototype, under hard constraints: two
segments seen at the same time, or too far apart for the time between them, are never one player.
The names are then read again with what tells these players apart (`reread`).
Identities on court at the first serve are numbered by zone (1 back right, 2 front right, 3 front
middle, 4 front left, 5 back left, 6 back middle), the later ones by first appearance; a rerun keeps
the numbers of the previous identities.csv. See benchmarks/identity/README.md for the numbers behind
the constants.

    uv run python -m volleyball_stats.identity outputs/matches/VIDEO --video VIDEO [--squad N[,N]]

Reads players.csv, rallies.csv and actions.csv of a match run with --players and, when present,
identity_answers.json (the user's answers, hard constraints overriding the model), the previous
identities.csv, the embedding cache embeddings.npz and player_names.json (the names the user gave,
constraints too: one name one player). Writes identities.csv, identity_candidates.json and the
cache, and refreshes actions.csv's identity column: a rerun without new tracks takes seconds.
Jersey numbers, once read (4K footage), enter `identify` as `jerseys`: two numbers of a team are two
players.
"""

import argparse
import csv
import json
import math
from bisect import bisect_right
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from itertools import accumulate
from pathlib import Path

import cv2
import numpy as np

from volleyball_stats import decode, files, jobs, reread, servers, tables
from volleyball_stats.court import zone
from volleyball_stats.players import Row
from volleyball_stats.teams import match_end, side_bounds, side_group

REID = Path("models/osnet_ain_x1_0_msmt17.pth")
REID_GDRIVE_ID = "1SigwBE6mPdqiJMqhuIY4aqC7--5CsMal"
REID_SHA256 = "8a07e8da38946f7cee37f4561617bf8b6d2fe8f3a4027852893ea092e46d919f"
REID_SIZE = (128, 256)
MEAN, STD = np.array([0.485, 0.456, 0.406]), np.array([0.229, 0.224, 0.225])
# Weight of the box halves' embeddings next to the whole box's; three 512-d parts.
HALF, DIM = 0.7, 3 * 512
# A track is in a crowd where another box covers CROWD of its box or more; crowd frames up to
# CROWD_GAP apart are one episode, cut in its middle.
CROWD, CROWD_GAP = 0.3, 5
# Up to CROPS boxes per segment are embedded, the clear ones (covered less than CLEAR) first.
CROPS, CLEAR = 12, 0.1
# Crops embedded per `describe` call, a multiple of its batch, as the frames are read.
CHUNK = 16 * 64
# Segments of CORE_S seconds or more build the identities, the shorter ones join them after: the
# nearest identity free at that time, if nearer than FAR, else none (the free ones are those off
# court then, a sink for crowd pieces). Without FAR, on the first ASPOM match: 70.4% of the held-out
# answers kept against 71.1%; IDF1 0.895 / 0.806 against 0.895 / 0.818 on the school clips.
CORE_S, FAR = 5.0, 0.7
# A piece of a card said to be no one's joins a player nearer than LOOSE_FAR only.
LOOSE_FAR = 0.5
# A segment leans to its track's neighbouring pieces' identity by CONTINUITY, and to the named
# player whose card held it before (the one the user saw) by STAY. On the first ASPOM match, naming
# a second card of a player then joins the two (without STAY, another named player split instead)
# and 0.5% of the named time changes name across an apply against 5%.
CONTINUITY, STAY = 0.3, 0.2
# Principal components of a team's segment embeddings kept, whitened.
WHITEN = 32
# Share of each whitened direction's weight set by how well it tells apart the players the answers
# and names confirm (`sharpen`), the rest kept even. Held-out answers kept with the jersey numbers (5 Nov,
# benchmarks/identity/answers.py --sharpen): first ASPOM match 361/543 at 0, 404 at 0.5, 420 at 0.9, 412 at 1;
# second 211/333, 228, 230 and 220.
SHARPEN = 0.9
# A number is a team's when its pieces there hold OTHER_TEAM of its time or more: on the other team's it is a player standing on the
# wrong side or a partial read ("3" for 30). Second ASPOM match: #38 on 25 pieces of team 1; held-out answers 224 -> 230/333, first 420/543.
OTHER_TEAM = 1 / 3
# Segments starting within BATCH frames of each other share out the free identities; a new
# identity costs a distance of NEW.
BATCH, NEW = 90, 0.9
# Identities whose longest unit is shorter than LONGEST_S are no identity: their segments, crowd
# pieces left over, get no number.
LONGEST_S = 10.0
# A segment starting LINK_GAP_S or less after another ended cannot be the same player when its feet
# are farther than a run at RUN_SPEED m/s plus RUN_REACH m (feet of half-hidden boxes jump).
LINK_GAP_S, RUN_SPEED, RUN_REACH = 3.0, 8.0, 2.0
# Uncertainty of a decision taken by a distance gap g: exp(-g / GAP_SCALE). A contact weighs as much
# as CONTACT_S seconds of play in the ranking of the questions; QUESTIONS of each kind are kept.
GAP_SCALE, CONTACT_S, QUESTIONS = 0.1, 10.0, 50
# The first serve's positions are read within SERVE_S of the first rally's start.
SERVE_S = 1.0
# Players of a team on court in a rally; a break between two rallies longer than BREAK_S is a time-out or the end
# of a set, players leaving the court (`fill_in`).
ON_COURT, BREAK_S = 6, 30.0
# A team's lineup at a rally (`line_up`): its ON_COURT identities longest seen over the LINE_RALLIES rallies each side of it in the
# same set, each rally apart counting LINE_FADE of the one before, the pieces surer than LINE_SURE only; none when the last one is
# not seen LINE_CLEAR rallies more than the next. Two pieces may overlap by LINE_OVERLAP_S and still be one player.
LINE_RALLIES, LINE_FADE, LINE_SURE, LINE_CLEAR, LINE_OVERLAP_S = 10, 0.9, 0.5, 1.0, 0.5
NAMES = "player_names.json"
# A named player keeps the card they were named on and takes the pieces reading their jersey number (`kept_cards`).
KEEP_CARDS = True
# A piece said to be no player takes its whole track with it (`not_players`), but the pieces an answer ties to a player.
WHOLE_TRACK = True

Key = tuple[int, int]


class Boxes:
    """The players' boxes (players.csv's rows) as columns, by track then frame: their `track`, `frame`, `box` (x1, y1, x2,
    y2) and `court` place; from `attribution.read_players`' rows or the file's own columns (`tables.players`)."""

    def __init__(self, rows: "list[Row] | dict[str, np.ndarray]"):
        if isinstance(rows, dict):
            track, frame = rows["track"], rows["frame"]
            box, court = (np.stack([rows[k] for k in names], 1) for names in (("x1", "y1", "x2", "y2"), ("court_x", "court_y")))
        else:
            track, frame = (np.fromiter((getattr(r, k) for r in rows), np.int64, len(rows)) for k in ("track", "frame"))
            box, court = np.array([r.box for r in rows], float).reshape(-1, 4), np.array([r.court for r in rows], float).reshape(-1, 2)
        order = np.lexsort((frame, track))
        self.track, self.frame, self.box, self.court = track[order], frame[order], box[order], court[order]

    def at(self, track: int, frame: int, within: int) -> tuple[list[float], list[float]] | None:
        """A track's box and court place at `frame`, else at its nearest frame `within` that many."""
        a, b = np.searchsorted(self.track, [track, track + 1])
        if a == b:
            return None
        k = a + int(np.abs(self.frame[a:b] - frame).argmin())
        return (self.box[k].tolist(), self.court[k].tolist()) if abs(int(self.frame[k]) - frame) <= within else None

    def tracks(self) -> dict[int, slice]:
        """Each track's rows."""
        numbers, firsts = np.unique(self.track, return_index=True)
        return {t: slice(a, b) for t, a, b in zip(numbers.tolist(), firsts.tolist(), [*firsts[1:].tolist(), len(self.track)])}


def boxes_of(rows: "Boxes | list[Row]") -> Boxes:
    return rows if isinstance(rows, Boxes) else Boxes(rows)


def read_boxes(path: Path, share: jobs.Share = jobs.quiet) -> Boxes:
    """`Boxes` of players.csv; the share of the file read told as it goes."""
    try:
        return Boxes(tables.players(path, share))
    except ValueError:
        from volleyball_stats.attribution import read_players

        return Boxes(read_players(path, share))


@dataclass(eq=False)
class Segment:
    """A piece of a track between two crowd episodes: its frames, its feet on the court (x, y) and, from `split`, its `boxes`
    and the share of each under another one (`covered`); its team, its identity (0 for none) and the
    nearest other identity it could be (`runner_up`, 0 for none) with the confidence of the choice."""

    track: int
    frames: Sequence[int]
    feet: Sequence[tuple[float, float]]
    team: int = 0
    identity: int = 0
    runner_up: int = 0
    confidence: float = 1.0
    boxes: np.ndarray | None = None
    covered: np.ndarray | None = None

    @property
    def start(self) -> int:
        return int(self.frames[0])

    @property
    def end(self) -> int:
        return int(self.frames[-1])

    def box(self, frame: int) -> tuple[float, ...]:
        """Its box at `frame`, one of its own."""
        return tuple(self.boxes[int(np.searchsorted(self.frames, frame))].tolist())


# The boxes `covers` compares at once (frames x boxes x boxes): some 100 MB of numbers.
CROWD_CELLS = 4_000_000


def covers(boxes: Boxes, share: jobs.Share = jobs.quiet) -> np.ndarray:
    """Share of each box lying under another box of its frame, the most covering one (0: nobody covers it). The share of
    frames done told as it goes."""
    most = np.zeros(len(boxes.frame))
    if not len(most):
        return most
    order = np.argsort(boxes.frame, kind="stable")
    _, starts, of, sizes = np.unique(boxes.frame[order], return_index=True, return_inverse=True, return_counts=True)
    slot = np.arange(len(order)) - starts[of]
    placed = boxes.box[order]
    width = int(sizes.max())
    step, corner = max(1, CROWD_CELLS // width**2), np.arange(width)
    found = np.zeros(len(order))
    for a in range(0, len(starts), step):
        share(a / len(starts))
        lo, hi = starts[a], starts[a + step] if a + step < len(starts) else len(order)
        # Each frame's boxes side by side, the empty places far off the picture: they cover nothing.
        b = np.full((min(step, len(starts) - a), width, 4), -1e18)
        at = of[lo:hi] - a, slot[lo:hi]
        b[at] = placed[lo:hi]
        area = np.maximum((b[..., 2] - b[..., 0]) * (b[..., 3] - b[..., 1]), 1e-6)
        w = np.clip(np.minimum(b[:, :, None, 2], b[:, None, :, 2]) - np.maximum(b[:, :, None, 0], b[:, None, :, 0]), 0, None)
        h = np.clip(np.minimum(b[:, :, None, 3], b[:, None, :, 3]) - np.maximum(b[:, :, None, 1], b[:, None, :, 1]), 0, None)
        inter = w * h
        inter[:, corner, corner] = 0
        found[lo:hi] = (inter / area[..., None]).max(axis=2)[at]
    share(1.0)
    most[order] = found
    return most


def split(boxes: Boxes, cover: np.ndarray, cuts: dict[int, list[int]] | None = None, share: jobs.Share = jobs.quiet) -> list[Segment]:
    """Each track cut in the middle of each crowd episode (`cover`, its boxes' `covers`) and after its frames in `cuts`
    (where the user saw the tracked player change), sorted by start."""
    track, frame = boxes.track, boxes.frame
    if not len(track):
        return []
    crowd = np.flatnonzero(cover >= CROWD)
    # An episode starts where the track changes or CROWD_GAP frames went clear.
    first = np.ones(len(crowd), bool)
    first[1:] = (np.diff(track[crowd]) != 0) | (np.diff(frame[crowd]) > CROWD_GAP)
    last = np.append(first[1:], True)[: len(crowd)]
    given = [(t, f) for t, frames in (cuts or {}).items() for f in frames]
    ends = np.concatenate([(frame[crowd[first]] + frame[crowd[last]]) // 2, np.array([f for _, f in given], np.int64)])
    ended = np.concatenate([track[crowd[first]], np.array([t for t, _ in given], np.int64)])
    # A (track, frame) as one number, in the boxes' order.
    low, span = min(frame.min(), ends.min(initial=0)), max(frame.max(), ends.max(initial=0)) + 1
    key = lambda t, f: t * (span - low) + f - low  # noqa: E731
    piece = np.searchsorted(np.unique(key(ended, ends)), key(track, frame), "left")
    new = np.flatnonzero((np.diff(track) != 0) | (np.diff(piece) != 0)) + 1
    starts = [0, *new.tolist()]
    out = [Segment(int(track[a]), frame[a:b], boxes.court[a:b], boxes=boxes.box[a:b], covered=cover[a:b]) for a, b in zip(starts, [*starts[1:], len(track)])]
    share(1.0)
    return sorted(out, key=lambda s: (s.start, s.track))


def picks(segment: Segment) -> list[int]:
    """Frames of up to CROPS boxes spread over the segment, among its clear boxes when it has some,
    else among its least covered ones."""
    frames = np.asarray(segment.frames)
    covered = np.zeros(len(frames)) if segment.covered is None else segment.covered
    clear = frames[covered < CLEAR]
    if not len(clear):
        clear = np.sort(frames[np.argsort(covered, kind="stable")[:CROPS]])
    return sorted(set(clear[np.linspace(0, len(clear) - 1, min(CROPS, len(clear))).astype(int)].tolist()))


def load_reid(device: str, path: Path = REID):
    import torch

    from volleyball_stats.vendor.osnet_ain import osnet_ain_x1_0

    if not path.exists():
        import gdown

        files.fetched(path, REID_SHA256, lambda to: gdown.download(id=REID_GDRIVE_ID, output=str(to), quiet=True))
    state = {k.removeprefix("module."): v for k, v in torch.load(path, map_location="cpu", weights_only=True).items()}
    model = osnet_ain_x1_0(num_classes=state["classifier.weight"].shape[0], pretrained=False)
    model.load_state_dict(state)
    return model.to(device).eval()


def describe(crops: list[np.ndarray], model, device: str, batch: int = 64) -> np.ndarray:
    """Unit re-identification embedding of each BGR crop: the whole box, then its upper and lower
    halves weighted by HALF (teammates share the jersey, not the hair, shorts or shoes), each summed
    with its mirror image."""
    import torch

    # What the model reads of each byte, by channel (red, green, blue): looked up on the card, ten times quicker than made here.
    of_byte = torch.from_numpy((((np.arange(256)[:, None] / 255 - MEAN) / STD).T).astype(np.float32)).to(device)

    def run(images: list[np.ndarray], size: tuple[int, int]) -> np.ndarray:
        with torch.no_grad():
            x = torch.from_numpy(np.stack([cv2.resize(c, size) for c in images])).to(device).long()
            # The channels last in memory: the other way round, the card's sums differ in the 4th digit.
            t = torch.stack([of_byte[c][x[..., 2 - c]] for c in range(3)], -1).permute(0, 3, 1, 2)
            f = (model(t) + model(torch.flip(t, dims=[3]))).cpu().numpy()
        return f / np.maximum(np.linalg.norm(f, axis=1, keepdims=True), 1e-9)

    out = []
    for i in range(0, len(crops), batch):
        part = [c if c.shape[0] >= 2 else np.repeat(c, 2, axis=0) for c in crops[i : i + batch]]
        upper = run([c[: c.shape[0] // 2] for c in part], (REID_SIZE[0], REID_SIZE[0]))
        lower = run([c[c.shape[0] // 2 :] for c in part], (REID_SIZE[0], REID_SIZE[0]))
        out.append(np.hstack([run(part, REID_SIZE), HALF * upper, HALF * lower]))
    vectors = np.concatenate(out) if out else np.empty((0, DIM))
    return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9)


def embed(video: Path, segments: list[Segment], cache: Path | None = None, share: jobs.Share = jobs.quiet) -> tuple[np.ndarray, np.ndarray]:
    """Unit embedding of each segment, the mean of its `picks` boxes', and the number of boxes it
    averages; read from `cache` for the segments it holds (same track, frames and first box), else
    computed and the cache rewritten: a decoding pass over the video at full size for the crops, 56%
    of the frames picked on 4K footage. The share of the frames read told to `share`.
    """
    # The cache's keys: each segment with the box of its first frame.
    keys = [(s.track, s.start, s.end) for s in segments]
    keys = [tuple(k) for k in np.round(np.hstack([np.array(keys, float).reshape(-1, 3), np.array([s.boxes[0] for s in segments], float).reshape(-1, 4)]), 1).tolist()]
    at, vectors, counts = {}, np.empty((0, DIM), np.float16), np.empty(0)
    if cache and (data := files.read_npz(cache)):
        at = {tuple(k): i for i, k in enumerate(data["keys"].round(1).tolist())}
        vectors, counts = data["vectors"], data["counts"]
    missing = [k for k, key in enumerate(keys) if key not in at]
    if missing:
        from volleyball_stats.ball import default_device

        device, size = default_device(), decode.size(video)
        wanted: dict[int, list[decode.Box]] = {}
        whose: dict[int, list[int]] = {}
        for n, k in enumerate(missing):
            for f in picks(segments[k]):
                x1, y1, x2, y2 = (round(v) for v in segments[k].box(f))
                box = decode.inside((x1, y1, max(x2, x1 + 2), max(y2, y1 + 2)), *size)
                if box:
                    wanted.setdefault(f, []).append(box)
                    whose.setdefault(f, []).append(n)
        model, sums, found = load_reid(device), np.zeros((len(missing), DIM)), np.zeros(len(missing))
        crops: list[np.ndarray] = []
        owners: list[int] = []

        def add(n: int) -> None:
            if n:
                np.add.at(sums, np.array(owners[:n]), describe(crops[:n], model, device))
                np.add.at(found, np.array(owners[:n]), 1)
                del crops[:n], owners[:n]

        seen = jobs.every(len(wanted), share)
        for done, (frame, found_there) in enumerate(decode.crops(video, wanted)):
            seen(done)
            crops += found_there
            owners += whose[frame]
            if len(crops) >= CHUNK:
                add(CHUNK)
        add(len(crops))
        if len(missing) > len(keys) / 2:
            # Other tracks than the cache's: none of its own is ever asked again.
            held = [at[key] for key in keys if key in at]
            at, vectors, counts = {key: i for i, key in enumerate(key for key in keys if key in at)}, vectors[held], counts[held]
        # Else those no answer keeps now stay in it: an answer taken back needs no new pass.
        at |= {keys[k]: len(vectors) + n for n, k in enumerate(missing)}
        vectors = np.concatenate([vectors.astype(np.float32), (sums / np.maximum(found, 1)[:, None]).astype(np.float32)])
        counts = np.concatenate([counts, found])
        if cache:
            with files.replacing(cache, "wb") as f:
                # Not compressed: 2 s each time for 15% of the room.
                np.savez(f, keys=np.array(list(at), float), vectors=vectors.astype(np.float16), counts=counts)
    share(1.0)
    kept = [at[key] for key in keys]
    v = vectors[kept].astype(float).reshape(len(keys), DIM)
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9), np.maximum(counts[kept], 1.0)


def cannot_links(segments: list[Segment], fps: float) -> list[set[int]]:
    """Per segment (sorted by start), the segments of its team it cannot be one player with: sharing
    a frame, or starting within LINK_GAP_S after it ended (or it after them), farther than a player
    runs. Teams are grouped apart, so segments of different teams are not listed."""
    out: list[set[int]] = [set() for _ in segments]
    # Where two spans overlap, two pieces without a hole share a frame; their frames are compared only where one has some.
    whole = [s.end - s.start + 1 == len(s.frames) for s in segments]
    spans, ends = [(s.start, s.end) for s in segments], [(s.feet[0], s.feet[-1]) if len(s.feet) else None for s in segments]
    sets: dict[int, set[int]] = {}

    def frames(k: int) -> set[int]:
        if k not in sets:
            sets[k] = set(np.asarray(segments[k].frames).tolist())
        return sets[k]

    for i, (a, (_, a_end)) in enumerate(zip(segments, spans)):
        for j in range(i + 1, len(segments)):
            b_start = spans[j][0]
            if b_start > a_end + LINK_GAP_S * fps:
                break
            if segments[j].team != a.team:
                continue
            if b_start <= a_end:
                blocked = whole[i] and whole[j] or not frames(i).isdisjoint(frames(j))
            else:
                (x, y), (u, v) = ends[i][1], ends[j][0]
                blocked = math.hypot(x - u, y - v) > RUN_SPEED * (b_start - a_end) / fps + RUN_REACH
            if blocked:
                out[i].add(j)
                out[j].add(i)
    return out


def whiten(v: np.ndarray, weights: np.ndarray, dims: int) -> np.ndarray:
    """Unit vectors of `v` centred and whitened by their weighted principal components, the first
    `dims` kept: teammates' embeddings differ in faint directions next to the shared jersey's."""
    x = v - weights @ v / weights.sum()
    # The principal axes from the weighted covariance, the size of a vector squared, not of the team.
    values, axes = np.linalg.eigh((x * (weights[:, None] / weights.sum())).T @ x)
    order = np.argsort(values)[::-1][:dims]
    scale, axes = np.sqrt(np.maximum(values[order], 0)), axes[:, order].T
    out = x @ axes.T / (scale + 1e-3)
    out = np.pad(out, ((0, 0), (0, dims - out.shape[1])))
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def sharpen(v: np.ndarray, weights: np.ndarray, must: Iterable[tuple[int, int]], share: float = SHARPEN) -> np.ndarray:
    """`v` (unit, whitened) with each direction weighted by how well it tells apart the players the
    answers and names join (`must`): the spread between their prototypes over the spread within
    them (a diagonal Fisher criterion), for `share` of the weight; unchanged with fewer than two."""
    parent = list(range(len(v)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in must:
        parent[root(a)] = root(b)
    groups: dict[int, list[int]] = {}
    for i in range(len(v)):
        groups.setdefault(root(i), []).append(i)
    players = [g for g in groups.values() if len(g) > 1]
    if len(players) < 2 or not share:
        return v
    mass = np.array([weights[g].sum() for g in players])
    means = np.array([weights[g] @ v[g] / weights[g].sum() for g in players])
    within = sum(weights[g] @ (v[g] - m) ** 2 for g, m in zip(players, means)) / mass.sum()
    between = mass @ (means - mass @ means / mass.sum()) ** 2 / mass.sum()
    fisher = between / (within + 1e-6)
    out = v * np.sqrt(1 - share + share * fisher / max(fisher.mean(), 1e-9))
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def follow(v: np.ndarray, weights: np.ndarray, starts: np.ndarray, cannot: list[set[int]], before: np.ndarray, order: np.ndarray, count: int | None = None, protos: np.ndarray | None = None, aim: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Identity of the segments of `order` (-1 for the others) and the identities' prototypes:
    segments taken by start, those starting within BATCH frames of each other together, each batch
    given the free identities (no segment assigned to it that a segment of the batch cannot be with)
    by an optimal one-to-one assignment on the distance to their prototype, CONTINUITY off for the
    identity of the piece of the same track just `before` (-1: none), STAY off for the identity of
    the segment it `aim`s at (-1: none); a new identity costs NEW, none beyond `count`. `protos` fixes the prototypes, else each is the weighted mean of its
    segments so far."""
    from ultralytics.utils.ops import linear_sum_assignment

    label = np.full(len(v), -1)
    aim = np.full(len(v), -1) if aim is None else aim
    fixed = protos is not None
    sums = list(protos) if fixed else []
    blocked = [np.zeros(len(v), bool) for _ in sums]
    queue = order[np.argsort(starts[order], kind="stable")]
    first = 0
    while first < len(queue):
        last = int(np.searchsorted(starts[queue], starts[queue[first]] + BATCH, side="right"))
        batch, first = queue[first:last], last
        known = np.array([s / max(np.linalg.norm(s), 1e-9) for s in sums]).reshape(len(sums), v.shape[1])
        cost = np.full((len(batch), len(sums) + len(batch)), 9.0)
        for i, k in enumerate(batch):
            for c in range(len(sums)):
                if not blocked[c][k]:
                    cost[i, c] = 1 - known[c] @ v[k] - (CONTINUITY if before[k] >= 0 and label[before[k]] == c else 0.0) - (STAY if aim[k] >= 0 and label[aim[k]] == c else 0.0)
            if count is None or len(sums) + i < count:
                cost[i, len(sums) + i] = NEW
        rows, cols = linear_sum_assignment(cost)
        for i, c in zip(rows, cols):
            if cost[i, c] >= 9.0:
                continue
            k = batch[i]
            if c >= len(sums):
                c = len(sums)
                sums.append(np.zeros(v.shape[1]))
                blocked.append(np.zeros(len(v), bool))
            label[k] = c
            blocked[c][list(cannot[k])] = True
            if not fixed:
                sums[c] = sums[c] + weights[k] * v[k]
    known = np.array([s / max(np.linalg.norm(s), 1e-9) for s in sums]).reshape(len(sums), v.shape[1])
    return label, known


def segment_teams(segments: list[Segment], windows: list[tuple[int, int]], left: list[int | None]) -> None:
    """Team of each segment: the team on its median side of the net in its rally (teams.side_group,
    team 1 on the left without rally sides), so a track swapping players across the net splits
    between the teams."""
    known = [(w, g - 1) for w, g in zip(windows, left) if g is not None]
    bounds = side_bounds(known)
    for s in segments:
        xs = np.asarray(s.feet, float)[:, 0]
        found = side_group(np.asarray(s.frames), xs, known, bounds)
        s.team = (int(np.median(xs) >= 0) if found is None else found) + 1


def group(v: np.ndarray, weights: np.ndarray, mass: np.ndarray, starts: np.ndarray, cannot: list[set[int]], must: Iterable[tuple[int, int]], before: np.ndarray, fps: float, count: int | None = None, aim: np.ndarray | None = None, loose: np.ndarray | None = None) -> np.ndarray:
    """Identity (0, 1, ...) of each segment of a team: the `must` pairs joined into units first;
    units of CORE_S seconds or more followed twice (`follow`), building the prototypes then with
    them fixed; then the other units, heaviest first, each to the nearest prototype it can join
    (CONTINUITY off per neighbouring piece of its track with it) if nearer than FAR, else none, or
    its own identity when it can join none. A segment `aim`ing at another (a named player's pin,
    -1 for none) leans to its identity by STAY; the units aimed at come first. A unit of `loose` segments only (a card said
    to be no one: bits of several players) neither builds a prototype nor starts an identity: it joins a player or none."""
    unit = np.arange(len(v))
    for a, b in must:
        unit[unit == unit[b]] = unit[a]
    unit = np.unique(unit, return_inverse=True)[1]
    n = unit.max() + 1 if len(v) else 0
    uv = np.zeros((n, v.shape[1]))
    np.add.at(uv, unit, v * weights[:, None])
    uv /= np.maximum(np.linalg.norm(uv, axis=1, keepdims=True), 1e-9)
    uw, umass = np.bincount(unit, weights, n), np.bincount(unit, mass, n)
    ustart = np.full(n, np.inf)
    np.minimum.at(ustart, unit, starts)
    ucannot: list[set[int]] = [set() for _ in range(n)]
    for k, others in enumerate(cannot):
        ucannot[unit[k]].update(unit[j] for j in others)
    ubefore = np.full(n, -1)
    after: list[list[int]] = [[] for _ in range(n)]
    for k, b in enumerate(before):
        if b >= 0 and unit[b] != unit[k]:
            ubefore[unit[k]] = unit[b]
            after[unit[b]].append(unit[k])
    uaim = np.full(n, -1)
    for k in np.nonzero(aim >= 0)[0] if aim is not None else []:
        uaim[unit[k]] = unit[aim[k]]
    seeds = np.zeros(n, bool)
    seeds[uaim[uaim >= 0]] = True
    ustart[seeds] = -np.inf
    # A unit holding any other segment (a named player's, joined by an answer) is not loose.
    ufree = np.ones(n, bool)
    if loose is not None:
        ufree[:] = False
        np.logical_or.at(ufree, unit, ~loose)
    core = np.nonzero(((umass >= CORE_S * fps) | (np.bincount(unit, minlength=n) > 1) | seeds) & ufree)[0]
    label, protos = follow(uv, uw, ustart, ucannot, ubefore, core, count, aim=uaim)
    label, protos = follow(uv, uw, ustart, ucannot, ubefore, core, count, protos, uaim)
    blocked = [np.zeros(n, bool) for _ in range(len(protos))]
    for u in np.nonzero(label >= 0)[0]:
        blocked[label[u]][list(ucannot[u])] = True
    for k in sorted(set(range(n)) - set(core[label[core] >= 0]), key=lambda k: -uw[k]):
        cost = 1 - protos @ uv[k] if len(protos) else np.empty(0)
        for nb in [ubefore[k], *after[k]]:
            if nb >= 0 and label[nb] >= 0:
                cost[label[nb]] -= CONTINUITY
        if uaim[k] >= 0 and label[uaim[k]] >= 0:
            cost[label[uaim[k]]] -= STAY
        free = [c for c in np.argsort(cost) if not blocked[c][k]]
        if free and cost[free[0]] < (FAR if ufree[k] else LOOSE_FAR):
            label[k] = free[0]
        elif free or not ufree[k]:
            continue
        elif count is None or len(protos) < count:
            label[k] = len(protos)
            protos = np.vstack([protos, uv[k]]) if len(protos) else uv[k][None]
            blocked.append(np.zeros(n, bool))
        else:
            continue
        blocked[label[k]][list(ucannot[k])] = True
    longest = np.zeros(len(protos))
    np.maximum.at(longest, label[label >= 0], umass[label >= 0])
    label[(label >= 0) & (longest[np.maximum(label, 0)] < LONGEST_S * fps)] = -1
    found = np.full(n, -1)
    found[label >= 0] = np.unique(label[label >= 0], return_inverse=True)[1]
    return found[unit]


def resolve(ref: dict, segments: list[Segment], before: list[tuple[int, int] | None]) -> list[int]:
    """Segments an answer refers to: {"track": T} all of track T's, {"track": T, "frame": F} the one
    of track T holding F (else the nearest), {"team": K, "identity": N} those numbered N in team K
    by the previous run (`before`: each segment's previous team and number). `Refs` for many answers."""
    return Refs(segments, before)(ref)


class Refs:
    """`resolve` for many answers: the segments indexed once by track and by previous number."""

    def __init__(self, segments: list[Segment], before: list[tuple[int, int] | None]):
        self.segments, self.before, self.by_track, self.by_label = segments, before, {}, {}
        for k, s in enumerate(segments):
            self.by_track.setdefault(s.track, []).append(k)
        for k, b in enumerate(before):
            if b is not None:
                self.by_label.setdefault(b, []).append(k)

    def __call__(self, ref: dict) -> list[int]:
        if "identity" in ref:
            return list(self.by_label.get((ref["team"], ref["identity"]), []))
        mine = self.by_track.get(ref["track"], [])
        if ref.get("frame") is None or not mine:
            return list(mine)
        frame, segments = ref["frame"], self.segments
        return [min(mine, key=lambda k: max(segments[k].start - frame, frame - segments[k].end, 0))]


def not_players(segments: list[Segment], refs: Refs, answers: dict, names: list[tuple[dict, str]]) -> set[int]:
    """The segments the "not_player" answers drop: each one's, and (`WHOLE_TRACK`) the rest of its track between the
    owner's cuts, but those an answer ties to a player (a group of "same", a "team", a name, a picture left unmarked on a
    card), and likewise the other pieces of a card discarded whole ("card": True). A referee's track came back as a card after each apply, its pictures marked one by one (Gradignan, 9 Dec: 25 of
    41 pictures said no player on 3 tracks)."""
    said = {k for ref in answers.get("not_player", []) if not ref.get("card") for k in refs(ref)}
    # The other pieces of a card discarded whole: each alone, not its track.
    card = {k for ref in answers.get("not_player", []) if ref.get("card") for k in refs(ref)}
    # A piece a named player's card held last run stays theirs: a track often switches from one person to another.
    named = {refs.before[k] for ks in name_pins(segments, names, refs.before).values() for k in ks if refs.before[k] is not None}
    tied = [ref for group_ in answers.get("same", []) for ref in group_] + list(answers.get("team", [])) + [ref for ref, _ in names]
    tied += [ref for entry in answers.get("log", []) for ref in entry.get("rest") or []]
    kept = {k for ref in tied if isinstance(ref, dict) and "track" in ref for k in refs(ref)}
    cuts: dict[int, list[int]] = {}
    for c in answers.get("cut", []):
        cuts.setdefault(c["track"], []).append(c["frame"])
    span = lambda s: sum(f <= s.start for f in cuts.get(s.track, ()))  # noqa: E731
    gone = {(segments[k].track, span(segments[k])) for k in said}
    also = card | {k for k, s in enumerate(segments) if WHOLE_TRACK and (s.track, span(s)) in gone}
    return said | {k for k in also if k not in kept and refs.before[k] not in named}


class Previous:
    """A previous run's (team, number) of each box, by (frame, track): identities.csv's numbered rows (`table`, a later
    row over an earlier one) over the frames each track has a box in (`frames`, sorted)."""

    def __init__(self, table: list[tuple[int, int, int, int, int]], frames: dict[int, np.ndarray]):
        self.labels = sorted({(team, number_) for _, _, _, team, number_ in table if number_})
        code = {label: k for k, label in enumerate(self.labels)}
        self.teams = np.array([t for t, _ in self.labels], dtype=np.int64)
        self.numbers = np.array([n for _, n in self.labels], dtype=np.int64)
        self.tracks: dict[int, tuple[np.ndarray, np.ndarray]] = {}
        for track, start, end, team, number_ in table:
            if number_ and track in frames:
                at, codes = self.tracks.setdefault(track, (frames[track], np.full(len(frames[track]), -1, dtype=np.int64)))
                codes[np.searchsorted(at, start, "left") : np.searchsorted(at, end, "right")] = code[team, number_]

    def codes(self, track: int, frames: list[int]) -> np.ndarray:
        """The code (an index in `labels`) of each of `track`'s `frames`, -1 for none."""
        if track not in self.tracks:
            return np.full(len(frames), -1, dtype=np.int64)
        at, codes = self.tracks[track]
        f = np.asarray(frames, dtype=np.int64)
        k = np.minimum(np.searchsorted(at, f), len(at) - 1)
        return np.where(at[k] == f, codes[k], -1)


def most_held(codes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The values of `codes` (none negative) in the order they first come, with their counts."""
    values, first, counts = np.unique(codes, return_index=True, return_counts=True)
    order = np.argsort(first, kind="stable")
    return values[order], counts[order]


def previous_labels(segments: list[Segment], previous: Previous | None) -> list[tuple[int, int] | None]:
    """Previous (team, number) held by most of each segment's boxes, None for none (the first held on a tie)."""
    out: list[tuple[int, int] | None] = []
    for s in segments:
        codes = previous.codes(s.track, s.frames) if previous else np.zeros(0, dtype=np.int64)
        values, counts = most_held(codes[codes >= 0])
        out.append(previous.labels[int(values[int(np.argmax(counts))])] if len(values) else None)
    return out


def against_answers(numbers: dict[int, int], answered: Iterable[list[int]]) -> set[int]:
    """The segments whose number (`numbers`) is not the one most held among those the `answered`
    "same" groups join them to, each joined group as one; all of them on a tie."""
    joined: list[set[int]] = []
    for group_ in answered:
        merged = set(group_)
        for other in [o for o in joined if o & merged]:
            merged |= other
            joined.remove(other)
        joined.append(merged)
    out: set[int] = set()
    for members in joined:
        counts = Counter(numbers[k] for k in members if k in numbers).most_common(2)
        if len(counts) == 2:
            keep = counts[0][0] if counts[0][1] > counts[1][1] else None
            out |= {k for k in members if k in numbers and numbers[k] != keep}
    return out


def answered_teams(segments: list[Segment], same: Iterable[list[int]]) -> None:
    """Each segment of a "same" group on the team of the group's first."""
    for group_ in same:
        for k in group_:
            segments[k].team = segments[group_[0]].team


def jersey_links(segments: list[Segment], jerseys: dict[Key, int], answered: Iterable[list[int]] = ()) -> list[list[list[int]]]:
    """"different" pairs of groups of segment indices from jersey numbers read on (frame, track) boxes:
    per team, two numbers are two players. One number is not made one player: a piece of track holds
    other people around its reads (crowds hand tracks over), and joining every piece of a number kept
    206/333 held-out answers on the second ASPOM match against 224 (first: 419/543 against 420,
    benchmarks/identity/answers.py). A number under OTHER_TEAM of its time on the piece's team, and a
    segment the `answered` "same" groups give another number's player, link nobody."""
    numbers = read_numbers(segments, jerseys)
    held: dict[int, Counter] = {}
    for k, n in numbers.items():
        held.setdefault(n, Counter())[segments[k].team] += len(segments[k].frames)
    numbers = {k: n for k, n in numbers.items() if held[n][segments[k].team] >= OTHER_TEAM * sum(held[n].values())}
    apart = against_answers(numbers, answered)
    read: dict[tuple[int, int], list[int]] = {}
    for k, number_ in numbers.items():
        if k not in apart:
            read.setdefault((segments[k].team, number_), []).append(k)
    return links(read)[1]


def name_pins(segments: list[Segment], names: list[tuple[dict, str]], before: list[tuple[int, int] | None]) -> dict[tuple[int, str], list[int]]:
    """The segments the names the user gave, (ref, name), are pinned on, by team and name (any case)."""
    read: dict[tuple[int, str], list[int]] = {}
    refs = Refs(segments, before)
    for ref, name in names:
        for k in refs(ref):
            read.setdefault((segments[k].team, name.strip().casefold()), []).append(k)
    return read


def name_links(segments: list[Segment], names: list[tuple[dict, str]], before: list[tuple[int, int] | None]) -> tuple[list[list[int]], list[list[list[int]]]]:
    """`jersey_links` for the names the user gave: one name one player, two names of a team two."""
    return links(name_pins(segments, names, before))


def aims(segments: list[Segment], names: list[tuple[dict, str]], before: list[tuple[int, int] | None]) -> np.ndarray:
    """Per segment, a pin of the name it had in the previous run (`before`), the card the user saw
    it in (-1 for none, or for a card holding two names' pins); the pins aim at their own name's."""
    pins = name_pins(segments, names, before)
    named: dict[tuple[int, int], set[tuple[int, str]]] = {}
    for key, ks in pins.items():
        for k in ks:
            if before[k] is not None:
                named.setdefault(before[k], set()).add(key)
    out = np.full(len(segments), -1)
    for k, b in enumerate(before):
        keys = named.get(b, set()) if b is not None else set()
        if len(keys) == 1:
            out[k] = pins[next(iter(keys))][0]
    for ks in pins.values():
        out[ks] = ks[0]
    return out


def read_numbers(segments: list[Segment], jerseys: dict[Key, int] | None) -> dict[int, int]:
    """The jersey number read on each segment reading only one."""
    out: dict[int, int] = {}
    reads: dict[int, list[tuple[int, int]]] = {}
    for (frame, track), n in (jerseys or {}).items():
        reads.setdefault(track, []).append((frame, n))
    for k, s in enumerate(segments):
        inside = [(f, n) for f, n in reads.get(s.track, ()) if s.start <= f <= s.end]
        held = set(np.asarray(s.frames).tolist()) if inside else ()
        found = {n for f, n in inside if f in held}
        if len(found) == 1:
            out[k] = found.pop()
    return out


def kept_cards(segments: list[Segment], before: list[tuple[int, int] | None], names: list[tuple[dict, str]], numbers: dict[str, int], read: dict[int, int], answered: set[int], cannot: list[set[int]]) -> list[list[int]]:
    """Per named player, their pins and the segments no answer names joined as one ("same" groups): those of the card
    they had in the previous run (`before`), the card the user saw and named, and those reading their jersey number
    (`numbers`, by name casefolded; `read`, by segment), a card's segment reading another named player's leaving it.
    Longest first, a segment the player cannot be with (`cannot`: seen at once, too far to run) left out. The rest of a
    named card stayed only by a lean (STAY) before: an apply moved 1,300-3,700 s of named time on the third match."""
    pins = name_pins(segments, names, before)
    card: dict[tuple[int, int], set[tuple[int, str]]] = {}
    for key, ks in pins.items():
        for k in ks:
            if before[k] is not None and before[k][0] == key[0]:
                card.setdefault(before[k], set()).add(key)
    wears: dict[tuple[int, int], set[tuple[int, str]]] = {}
    for team, name in pins:
        if name in numbers:
            wears.setdefault((team, numbers[name]), set()).add((team, name))
    wanted: dict[tuple[int, str], list[int]] = {}
    for k, s in enumerate(segments):
        if k in answered:
            continue
        number = wears.get((s.team, read[k]), set()) if k in read else set()
        owner = card.get(before[k], set()) if before[k] is not None and before[k][0] == s.team else set()
        if len(number) == 1:
            wanted.setdefault(next(iter(number)), []).append(k)
        elif len(owner) == 1 and not (k in read and (s.team, read[k]) in wears):
            wanted.setdefault(next(iter(owner)), []).append(k)
    out = []
    for key, ks in wanted.items():
        group_ = list(dict.fromkeys(pins[key]))
        taken = set(group_)
        for k in sorted(ks, key=lambda k: -len(segments[k].frames)):
            if k not in taken and not cannot[k] & taken:
                group_.append(k)
                taken.add(k)
        if len(group_) > 1:
            out.append(group_)
    return out


def links(read: dict[tuple[int, int | str], list[int]]) -> tuple[list[list[int]], list[list[list[int]]]]:
    """"same" groups and "different" pairs of groups from the segments of each (team, label)."""
    same = [g for g in read.values() if len(g) > 1]
    different = [[a, b] for (ta, na), a in read.items() for (tb, nb), b in read.items() if ta == tb and na < nb]
    return same, different


def number(segments: list[Segment], serve: int | None, fps: float, previous: Previous | None = None) -> None:
    """Numbers each segment's identity (its cluster in `identity` on entry, 0 for none) 1, 2, ...
    per team: the previous number of the identity sharing most boxes with a previous one, then the
    identities on court within SERVE_S of the `serve` frame by zone, then the others by first
    appearance, after the previous numbers."""
    clusters: dict[int, list[Segment]] = {}
    for s in segments:
        if s.identity:
            clusters.setdefault(s.identity, []).append(s)
    numbers: dict[int, int] = {}
    for team in sorted({s.team for s in segments}):
        mine = [c for c, members in clusters.items() if members[0].team == team]
        taken: set[int] = set()
        if previous:
            shared: dict[tuple[int, int], int] = {}
            for c in mine:
                codes = np.concatenate([previous.codes(s.track, s.frames) for s in clusters[c]])
                codes = codes[codes >= 0]
                for old, count in zip(*most_held(previous.numbers[codes[previous.teams[codes] == team]])):
                    shared[c, int(old)] = int(count)
            for (c, old), _ in sorted(shared.items(), key=lambda kv: -kv[1]):
                if c not in numbers and old not in taken:
                    numbers[c] = old
                    taken.add(old)
        near: dict[int, tuple[int, tuple[float, float]]] = {}
        if serve is not None:
            for c in mine:
                for s in clusters[c]:
                    if s.start > serve + SERVE_S * fps or s.end < serve - SERVE_S * fps:
                        continue
                    off = np.abs(np.asarray(s.frames) - serve)
                    k = int(np.argmin(off))
                    if off[k] <= SERVE_S * fps and (c not in near or off[k] < near[c][0]):
                        near[c] = (int(off[k]), tuple(s.feet[k]))
        rest = [c for c in mine if c not in numbers]
        starters = sorted((c for c in rest if c in near), key=lambda c: (zone(*near[c][1]), near[c][1][1]))
        later = sorted((c for c in rest if c not in near), key=lambda c: min(s.start for s in clusters[c]))
        # A number freed by a merge, or by a player gone, stays retired: new identities come after the previous ones.
        first = max([*taken, *(previous.numbers[previous.teams == team].tolist() if previous else [])], default=0) + 1
        numbers.update(zip(starters + later, range(first, first + len(mine))))
    for s in segments:
        s.identity = numbers.get(s.identity, 0)


def doubts(segments: list[Segment], v: np.ndarray, weights: np.ndarray, cannot: list[set[int]], fps: float, contacts: dict[int, int], answered: set[int] = frozenset()) -> dict:
    """identity_candidates.json's content, each list ranked by impact, (seconds + CONTACT_S per
    contact) x exp(-gap / GAP_SCALE), and each segment's `runner_up` and `confidence`
    (1 - exp(-gap / GAP_SCALE)):
    - segments: the segments, numbered or not (identity null), whose identity is least sure, with
      the nearest other identity they could join (`runner_up`); `gap`: their distance to it minus
      to the rest of their own identity (NEW without one); none an answer names (`answered`): they
      would take the places of the next ones, asked a few at a time after each apply;
    - merges: the pairs of identities of a team never seen together that might be one player;
      `gap`: their prototypes' distance minus NEW.
    `v` holds the segments' embeddings in their team's whitened space."""
    keys = sorted({(s.team, s.identity) for s in segments if s.identity})
    index = {key: c for c, key in enumerate(keys)}
    key_of = np.array([index.get((s.team, s.identity), -1) for s in segments], int)
    member = np.zeros((len(segments), len(keys)))
    member[key_of >= 0, key_of[key_of >= 0]] = 1
    sums = member.T @ (v * weights[:, None])
    protos = sums / np.maximum(np.linalg.norm(sums, axis=1, keepdims=True), 1e-9)
    # Identities a segment cannot join, and pairs of identities seen together.
    blocked = np.zeros((len(segments), len(keys)), bool)
    together = np.zeros((len(keys), len(keys)), bool)
    for k, others in enumerate(cannot):
        for j in others:
            if key_of[j] >= 0:
                blocked[k, key_of[j]] = True
                if key_of[k] >= 0:
                    together[key_of[k], key_of[j]] = True
    seconds = np.array([len(s.frames) / fps for s in segments])
    touches = np.array([contacts.get(k, 0) for k in range(len(segments))])

    def entry(gap: float, size: float, extra: dict) -> dict:
        u = float(np.exp(-max(gap, 0.0) / GAP_SCALE))
        return {**extra, "gap": round(gap, 3), "confidence": round(1 - u, 3), "impact": round(size * u, 2)}

    out: dict[str, list] = {"segments": [], "merges": []}
    # Each segment's distance to the identities it could join: its team's but its own, free then.
    apart = 1 - v @ protos.T
    far = blocked | (np.array([s.team for s in segments])[:, None] != np.array([t for t, _ in keys], int)[None])
    far[member > 0] = True
    apart[far] = np.inf
    for k, s in enumerate(segments):
        own = int(key_of[k]) if s.identity else None
        if far[k].all():
            s.runner_up, s.confidence = 0, 1.0
            continue
        rest = sums[own] - weights[k] * v[k] if own is not None else np.zeros(v.shape[1])
        inside = float(1 - v[k] @ rest / np.linalg.norm(rest)) if np.linalg.norm(rest) > 1e-6 else NEW
        best = int(np.argmin(apart[k]))
        found = entry(float(apart[k, best]) - inside, seconds[k] + CONTACT_S * touches[k], {
            "track": s.track, "start_frame": s.start, "end_frame": s.end, "team": s.team, "identity": s.identity or None,
            "runner_up": keys[best][1], "seconds": round(float(seconds[k]), 1), "contacts": int(touches[k]),
        })
        s.runner_up, s.confidence = keys[best][1], found["confidence"]
        if k not in answered:
            out["segments"].append(found)
    longest = {key: max((s for s in segments if (s.team, s.identity) == key), key=lambda s: len(s.frames)) for key in keys}
    for a in range(len(keys)):
        for b in range(a + 1, len(keys)):
            if keys[a][0] != keys[b][0] or together[a, b]:
                continue
            sizes = [(float(seconds @ member[:, c]), int(touches @ member[:, c])) for c in (a, b)]
            small = min(sizes)
            out["merges"].append(entry(float(1 - protos[a] @ protos[b]) - NEW, small[0] + CONTACT_S * small[1], {
                "team": keys[a][0], "identities": [keys[a][1], keys[b][1]],
                "seconds": [round(x, 1) for x, _ in sizes], "contacts": [t for _, t in sizes],
                "examples": [{"track": longest[keys[c]].track, "start_frame": longest[keys[c]].start, "end_frame": longest[keys[c]].end} for c in (a, b)],
            }))
    for kind in out:
        out[kind] = sorted(out[kind], key=lambda q: -q["impact"])[:QUESTIONS]
    return out


def cut(segments: list[Segment], windows: list[tuple[int, int]]) -> list[Segment]:
    """The segments cut at the rallies' starts and ends. Each piece keeps its own number: holding one
    number per track inside a rally (its majority) gave more wrong players at the touches on the
    owner's four matches, 457 against 402 (28 Nov, `docs/corrections_log.md` "The players")."""
    edges = sorted({a for a, _ in windows} | {b + 1 for _, b in windows})
    parts = []
    for s in segments:
        # The edges inside it: most pieces hold none.
        inside = edges[bisect_right(edges, s.start) : bisect_right(edges, s.end)]
        bounds = [0, *np.searchsorted(s.frames, inside).tolist(), len(s.frames)]
        for a, b in zip(bounds, bounds[1:]):
            if a < b:
                parts.append(replace(s, frames=s.frames[a:b], feet=s.feet[a:b], boxes=None, covered=None))
    return parts


def named_numbers(segments: list[Segment], pins: dict[tuple[int, str], list[int]]) -> dict[int, set[int]]:
    """Per team, the numbers of its named players: the one most of each name's pins (`name_pins`) hold."""
    out: dict[int, set[int]] = {}
    for (team, _), ks in pins.items():
        held = Counter(segments[k].identity for k in ks if segments[k].team == team and segments[k].identity).most_common(1)
        if held:
            out.setdefault(team, set()).add(held[0][0])
    return out


def fill_in(parts: list[Segment], windows: list[tuple[int, int]], named: dict[int, set[int]], answered: dict[int, list[tuple[int, int]]] | None = None, fps: float = 50.0) -> list[Segment]:
    """The pieces (`cut`'s) holding no named player's number (`named`, by team) given the one named player off court
    while they are on, inside a rally whose team has all ON_COURT seen, or between two such rallies seeing the same
    players at most BREAK_S apart: nobody comes in or goes out during a rally, nor between two with the same six. Without
    it a card made of other players' pieces filled the gaps of their tracks (8 min on the fourth match, most between
    rallies) and took absent players' names. Not two pieces at once taking the same player, nor one an answer names
    (`answered`: spans by track). Returns the pieces filled."""
    starts = [a for a, _ in windows]
    slots: dict[tuple[int, int, bool], list[Segment]] = {}
    for p in parts:
        w = bisect_right(starts, p.start) - 1
        if p.team not in named or w < 0:
            continue
        if p.end <= windows[w][1]:
            slots.setdefault((w, p.team, True), []).append(p)
        elif w + 1 < len(windows) and p.end < windows[w + 1][0] and windows[w + 1][0] - windows[w][1] <= BREAK_S * fps:
            slots.setdefault((w, p.team, False), []).append(p)
    seen = {(w, team): {p.identity for p in inside if p.identity in named[team]} for (w, team, rally), inside in slots.items() if rally}
    out = []
    for (w, team, rally), inside in slots.items():
        mine = named[team]
        six = seen.get((w, team), set())
        if len(six) != ON_COURT or not rally and seen.get((w + 1, team)) != six:
            continue
        takes = []
        for p in inside:
            if p.identity in mine or any(a <= p.start <= b for a, b in (answered or {}).get(p.track, [])):
                continue
            missing = six - {q.identity for q in inside if q.identity in mine and q.start <= p.end and p.start <= q.end}
            if len(missing) == 1:
                takes.append((p, missing.pop()))
        for p, who in takes:
            if not any(q is not p and other == who and q.start <= p.end and p.start <= q.end for q, other in takes):
                p.identity = who
                out.append(p)
    return out


def lineups(parts: list[Segment], windows: list[tuple[int, int]], left: list[int | None]) -> list[dict[int, set[int]]]:
    """Per rally, each team's ON_COURT identities around it, a team left out when they are not clear."""
    starts = [a for a, _ in windows]
    seen: list[dict[int, Counter]] = [{} for _ in windows]
    for p in parts:
        w = bisect_right(starts, p.start) - 1
        if p.identity and p.team and w >= 0 and p.end <= windows[w][1] and p.confidence >= LINE_SURE:
            seen[w].setdefault(p.team, Counter())[p.identity] += (p.end - p.start) / max(1, windows[w][1] - windows[w][0])
    # The teams change sides between two sets: the rallies of one set are the neighbours on the same sides.
    sides = list(accumulate(left, lambda before, side: before if side is None else side))
    stretch = [0, *accumulate(a != b for a, b in zip(sides, sides[1:]))]
    out = []
    for w in range(len(windows)):
        total: dict[int, Counter] = {}
        for j in range(max(0, w - LINE_RALLIES), min(len(windows), w + LINE_RALLIES + 1)):
            if stretch[j] == stretch[w]:
                for team, counts in seen[j].items():
                    for i, share in counts.items():
                        total.setdefault(team, Counter())[i] += min(share, 1.0) * LINE_FADE ** abs(j - w)
        out.append({})
        for team, counts in total.items():
            top = counts.most_common(ON_COURT + 1)
            if len(top) >= ON_COURT and (len(top) == ON_COURT or top[-2][1] - top[-1][1] >= LINE_CLEAR):
                out[-1][team] = {i for i, _ in top[:ON_COURT]}
    return out


def line_up(parts: list[Segment], windows: list[tuple[int, int]], left: list[int | None], answered: dict[int, list[tuple[int, int]]] | None = None, fps: float = 50.0) -> list[Segment]:
    """The pieces (`cut`'s) inside a rally holding no player of their team's lineup there (`lineups`) given the one of it off
    court while they are on, or their runner-up when several are: nobody plays a single rally among the same six. Not one an
    answer names (`answered`: spans by track). Returns the pieces changed."""
    starts = [a for a, _ in windows]
    slots: dict[tuple[int, int], list[Segment]] = {}
    for p in parts:
        w = bisect_right(starts, p.start) - 1
        if p.team and w >= 0 and p.end <= windows[w][1]:
            slots.setdefault((w, p.team), []).append(p)
    lines, over, out = lineups(parts, windows, left), round(LINE_OVERLAP_S * fps), []
    for (w, team), inside in slots.items():
        six = lines[w].get(team)
        if not six:
            continue
        for p in inside:
            if p.identity in six or any(a <= p.start <= b for a, b in (answered or {}).get(p.track, [])):
                continue
            missing = six - {q.identity for q in inside if q is not p and q.start <= p.end - over and p.start + over <= q.end}
            if len(missing) == 1 or p.runner_up in missing:
                p.identity = p.runner_up if p.runner_up in missing else missing.pop()
                out.append(p)
    return out


def ended_cuts(boxes: Boxes, until: int) -> dict[int, list[int]]:
    """Where the tracks are cut for the end of the match, frame `until`."""
    return {track: [until - 1] for track in np.unique(boxes.track[boxes.frame >= until]).tolist()}


def identify(
    video: Path,
    rows: Boxes | list[Row],
    windows: list[tuple[int, int]],
    left: list[int | None],
    fps: float,
    cache: Path | None = None,
    answers: dict | None = None,
    previous: Previous | None = None,
    squad: tuple[int, int] | None = None,
    contacts: Iterable[Key] = (),
    jerseys: dict[Key, int] | None = None,
    names: list[tuple[dict, str]] | None = None,
    until: int | None = None,
    numbers: dict[str, int] | None = None,
    share: jobs.Share = jobs.quiet,
) -> tuple[list[Segment], dict]:
    """The segments of the players' tracks with their team, identity number (0 for none) and doubt,
    and the doubts' questions (`doubts`). `answers` (identity_answers.json, segments referred to as
    `resolve` says) override the model: each "cut" ends its track's piece at its frame, "not_player" segments get no team nor identity, each "same" group is one
    player, each "different" group's members are different players, each "scattered" group's pieces no one in particular
    (`group`'s `loose`); `previous` holds a previous
    run's (team, number) by (frame, track); `squad` the number of players of each team, when known;
    `contacts` the (frame, track) of the attributed contacts, for the questions' ranking; `jerseys`
    the jersey numbers read by (frame, track), as constraints (`jersey_links`), and `names` the
    names the user gave, (ref, name), likewise (`name_links`), each named player keeping their card and taking
    the segments reading their jersey number (`numbers`, by name casefolded; `kept_cards`). Each "team" answer gives its piece
    that team, whichever side it stands on, and from frame `until` (the end of the match) nothing is
    anyone. The share of its work done told as it goes (`share`)."""
    # Its parts' shares of the time, measured on the match of 10 Dec (18 Dec), the embeddings on the fourth
    # (17 Nov, none kept yet: 99% of the time; read from their cache they take a second).
    part = jobs.parts(share, {"covers": 0.5, "split": 0.1, "embed": 1400.0, "rest": 2.9})
    answers = answers or {}
    boxes = boxes_of(rows)
    cover = covers(boxes, part("covers"))
    cuts: dict[int, list[int]] = {}
    for c in answers.get("cut", []):
        cuts.setdefault(c["track"], []).append(c["frame"])
    for track, frames in ended_cuts(boxes, until).items() if until is not None else ():
        cuts.setdefault(track, []).extend(frames)
    segments = split(boxes, cover, cuts, part("split"))
    before = previous_labels(segments, previous)
    refs = Refs(segments, before)
    dropped = not_players(segments, refs, answers, names or [])
    if until is not None:
        dropped |= {k for k, s in enumerate(segments) if s.start >= until}
    removed = [s for k, s in enumerate(segments) if k in dropped]
    segments, before = [s for k, s in enumerate(segments) if k not in dropped], [b for k, b in enumerate(before) if k not in dropped]
    segment_teams(segments, windows, left)
    refs = Refs(segments, before)
    for moved in answers.get("team", []):
        for k in refs(moved):
            segments[k].team = moved["team"]
    same = [[k for ref in group for k in refs(ref)] for group in answers.get("same", [])]
    # The pieces of the cards said to be no one's (`scattered`), each to join a player or none.
    loose = {k for group_ in answers.get("scattered", []) for ref in group_ for k in refs(ref)}
    different = [[refs(ref) for ref in group] for group in answers.get("different", [])]
    # An answer's team first: the numbers read link each piece within the team it gives.
    answered_teams(segments, same)
    if jerseys:
        different = different + jersey_links(segments, jerseys, same)
    if names:
        named_same, named_different = name_links(segments, names, before)
        same, different = same + named_same, different + named_different
    for group_ in same:
        for k in group_:
            segments[k].team = segments[group_[0]].team
    aim = aims(segments, names or [], before)
    v, weights = embed(video, segments, cache, part("embed"))
    cannot = cannot_links(segments, fps)
    for group_ in same:
        for k in group_:
            cannot[k].difference_update(group_)
    for group_ in different:
        for a in range(len(group_)):
            for b in range(a + 1, len(group_)):
                for x in group_[a]:
                    for y in group_[b]:
                        cannot[x].add(y)
                        cannot[y].add(x)
    answered = {k for kind in ("same", "different", "team") for entry in answers.get(kind, []) for ref in (entry if isinstance(entry, list) else [entry]) for k in refs(ref)}
    if names and KEEP_CARDS:
        same = same + kept_cards(segments, before, names, numbers or {}, read_numbers(segments, jerseys), answered, cannot)
    pins = name_pins(segments, names, before) if names else {}
    said = answered | {k for ks in pins.values() for k in ks}
    last: dict[int, int] = {}
    pieces = []
    for k, s in enumerate(segments):
        if s.track in last:
            pieces.append((last[s.track], k))
        last[s.track] = k
    labels, wv = np.full(len(segments), -1), np.zeros((len(segments), WHITEN))
    for team in sorted({s.team for s in segments}):
        idx = np.array([k for k, s in enumerate(segments) if s.team == team])
        local = {k: i for i, k in enumerate(idx)}
        must = [(local[g[0]], local[k]) for g in same for k in g[1:] if g[0] in local and k in local]
        earlier = np.full(len(idx), -1)
        for a, b in pieces:
            if a in local and b in local:
                earlier[local[b]] = local[a]
        mass = np.array([len(segments[k].frames) for k in idx], float)
        count = squad[team - 1] if squad and team in (1, 2) else None
        wv[idx] = sharpen(whiten(v[idx], weights[idx], WHITEN), weights[idx], must, SHARPEN)
        local_cannot = [{local[j] for j in cannot[k] if j in local} for k in idx]
        local_aim = np.array([local.get(aim[k], -1) for k in idx])
        starts = np.array([segments[k].start for k in idx])
        found = group(wv[idx], weights[idx], mass, starts, local_cannot, must, earlier, fps, count, local_aim, np.isin(idx, list(loose)))
        found = reread.again(v[idx], weights[idx], mass, starts, found, local_cannot, {local[k] for k in said if k in local}, fps)
        labels[idx] = np.where(found >= 0, found + labels.max() + 1, -1)
    for s, label in zip(segments, labels):
        s.identity = int(label) + 1
    number(segments, windows[0][0] if windows else None, fps, previous)
    touches: dict[int, int] = {}
    for frame, track in contacts:
        found = refs({"track": track, "frame": frame})
        if found:
            touches[found[0]] = touches.get(found[0], 0) + 1
    found = doubts(segments, wv, weights, cannot, fps, touches, answered)
    pieces = cut(segments, windows)
    spans: dict[int, list[tuple[int, int]]] = {}
    for k in answered:
        spans.setdefault(segments[k].track, []).append((segments[k].start, segments[k].end))
    filled = fill_in(pieces, windows, named_numbers(segments, pins), spans, fps) if names else []
    # A piece the user named is theirs, whoever the lineup misses.
    for k in {k for ks in pins.values() for k in ks}:
        spans.setdefault(segments[k].track, []).append((segments[k].start, segments[k].end))
    filled += line_up(pieces, windows, left, spans, fps)
    if filled:
        # A piece filled in is no longer asked.
        found["segments"] = [q for q in found["segments"] if 2 * sum(len(p.frames) for p in filled if p.track == q["track"] and q["start_frame"] <= p.start <= q["end_frame"]) <= q["end_frame"] - q["start_frame"] + 1]
    part("rest")(1.0)
    return sorted(pieces + removed, key=lambda s: (s.start, s.track)), found


def write_identities(path: Path, segments: list[Segment]) -> None:
    """identities.csv: one row per segment, `start_frame`..`end_frame` of `track`, identity 0 for
    none."""
    with files.replacing(path, newline="") as f:
        csv.writer(f).writerows([
            ["track", "start_frame", "end_frame", "team", "identity", "runner_up", "confidence"],
            *([s.track, s.start, s.end, s.team, s.identity, s.runner_up or "", s.confidence] for s in sorted(segments, key=lambda s: (s.track, s.start))),
        ])


# An unnamed identity on court under this share of its team's median time.
LEFTOVER = 0.1


def on_court(table: list[tuple[int, int, int, int, int]], fps: float) -> dict[tuple[int, int], float]:
    """Seconds on court of each (team, identity) of identities.csv's `table`."""
    seconds: dict[tuple[int, int], float] = {}
    for _, start, end, team, number in table:
        if number:
            seconds[team, number] = seconds.get((team, number), 0.0) + (end - start + 1) / fps
    return seconds


def leftovers(seconds: dict[tuple[int, int], float], names: dict[tuple[int, int], dict]) -> set[tuple[int, int]]:
    """The unnamed identities on court under LEFTOVER of their team's median time (`seconds`): what
    the tracking could not join to anyone, bits of several players that no name holds together.
    The review offers no card for them and the page credits them nothing (web.unjoined): one rule
    for both, so a touch never names a player the review cannot show.
    A substitute playing under a tenth of the usual time goes too; tell them apart (one
    face, long pieces) if one goes missing."""
    teams = {team for team, _ in seconds}
    typical = {team: float(np.median([v for (t, _), v in seconds.items() if t == team])) for team in teams}
    return {k for k, v in seconds.items() if not (names.get(k) or {}).get("name") and v < LEFTOVER * typical[k[0]]}


def read_identities(path: Path) -> list[tuple[int, int, int, int, int]]:
    """identities.csv rows: track, start frame, end frame, team, identity."""
    return [tuple(int(r[k]) for k in ("track", "start_frame", "end_frame", "team", "identity")) for r in files.read_csv(path)]


def lookup(table: list[tuple[int, int, int, int, int]], track: int | None, frame: int) -> tuple[int, int] | None:
    """(team, identity) of `track` at `frame`: its segment holding the frame, else the nearest one;
    None for no segment or one without identity."""
    mine = [r for r in table if r[0] == track]
    if not mine:
        return None
    _, _, _, team, identity = min(mine, key=lambda r: max(r[1] - frame, frame - r[2], 0))
    return (team, identity) if identity else None


# A touch on a piece with no identity takes the one of its track's nearest piece holding one within NEAR_TOUCH_S: a track keeps its player
# between crowd episodes (checked rallies, two matches: of 28 such touches, 17 of the 20 with such a piece within 5 s then right).
NEAR_TOUCH_S = 5.0


def touch_identity(table: list[tuple[int, int, int, int, int]], track: int, frame: int, fps: float) -> tuple[int, int] | None:
    """`lookup` for a touch: a piece with no identity gives the nearest piece of the same track with one, within NEAR_TOUCH_S."""
    found = lookup(table, track, frame)
    if found:
        return found
    near = [r for r in table if r[0] == track and r[4] and max(r[1] - frame, frame - r[2], 0) <= NEAR_TOUCH_S * fps]
    if not near:
        return None
    _, _, _, team, number = min(near, key=lambda r: max(r[1] - frame, frame - r[2], 0))
    return team, number


def finder(table: list[tuple[int, int, int, int, int]]) -> Callable[[int | None, int], tuple[int, int] | None]:
    """`lookup` on `table`, by bisection: for the rows of a whole match."""
    pieces: dict[int | None, list] = {}
    for r in sorted(table, key=lambda r: (r[0], r[1])):
        pieces.setdefault(r[0], []).append(r)
    starts = {track: [r[1] for r in rows] for track, rows in pieces.items()}

    def find(track: int | None, frame: int) -> tuple[int, int] | None:
        rows = pieces.get(track)
        if not rows:
            return None
        k = bisect_right(starts[track], frame) - 1
        if k < 0 or rows[k][2] < frame:
            return lookup(rows, track, frame)
        return (rows[k][3], rows[k][4]) if rows[k][4] else None

    return find


def read_names(match: Path) -> list[dict]:
    """player_names.json's entries: a player's `ref` (a piece of track, as answers refer to it), the
    `name` and `jersey` number the user gave them, either None."""
    return files.read_json(match / NAMES, {}).get("players", [])


def named(table: list[tuple[int, int, int, int, int]], names: list[dict]) -> dict[tuple[int, int], dict]:
    """The name and jersey number of each (team, identity) of identities.csv's `table` that the user
    named, the first entry winning; its jersey number, else the first given with that name (two
    cards of one player joined)."""
    by_track: dict[int, list] = {}
    for r in table:
        by_track.setdefault(r[0], []).append(r)
    out: dict[tuple[int, int], dict] = {}
    for e in names:
        found = lookup(by_track.get(e["ref"]["track"], []), e["ref"]["track"], e["ref"]["frame"])
        if found and found not in out:
            out[found] = {"name": e.get("name") or None, "jersey": e.get("jersey")}
        elif found and out[found]["jersey"] is None and out[found]["name"] == (e.get("name") or None):
            out[found]["jersey"] = e.get("jersey")
    return out


def run(match: Path, video: Path, rows: Boxes | list[Row], windows: list[tuple[int, int]], left: list[int | None], fps: float, squad: tuple[int, int] | None = None, contacts: Iterable[Key] = (), share: jobs.Share = jobs.quiet) -> list[tuple[int, int, int, int, int]]:
    """`identify` with the match folder's answers, previous numbers and embedding cache; writes
    identities.csv and identity_candidates.json and returns identities.csv's rows. The share done told as it goes."""
    # Its parts' shares of the time, measured on the match of 10 Dec (18 Dec), the embeddings computed
    # (`identify`'s).
    part = jobs.parts(share, {"previous": 0.2, "identify": 1403.5})
    answers_path, path = match / files.ANSWERS, match / "identities.csv"
    answers = files.read_json(answers_path)
    entries = read_names(match)
    names = [(e["ref"], e["name"]) for e in entries if e.get("name")]
    numbers = {e["name"].strip().casefold(): e["jersey"] for e in entries if e.get("name") and e.get("jersey") is not None}
    boxes, previous = boxes_of(rows), None
    if path.exists():
        previous = Previous(read_identities(path), {t: boxes.frame[at] for t, at in boxes.tracks().items()})
        part("previous")(1.0)
    from volleyball_stats import jerseys

    end = match_end(match)
    segments, found = identify(
        video, boxes, windows, left, fps, match / "embeddings.npz", answers, previous, squad, contacts, jerseys.load(match), names=names, until=None if end is None else round(end * fps), numbers=numbers, share=part("identify")
    )
    write_identities(path, segments)
    files.write_text(match / "identity_candidates.json", json.dumps(found, indent=1) + "\n")
    return read_identities(path)


def parse_squad(text: str) -> tuple[int, int]:
    """Players per team from "N" (both teams) or "N1,N2"."""
    parts = [int(p) for p in text.split(",")]
    if len(parts) not in (1, 2):
        raise ValueError(text)
    return parts[0], parts[-1]


def rerun(match: Path, video: Path, squad: tuple[int, int] | None = None, share: jobs.Share = jobs.quiet) -> list[tuple[int, int, int, int, int]]:
    """`run` on a match folder run with --players, its actions.csv's identity column refreshed. The share done told as it
    goes (the review's apply)."""
    # Its parts' shares of the time, measured on the match of 10 Dec (18 Dec): reading players.csv, then `run`.
    part = jobs.parts(share, {"read": 0.2, "run": 4.2})
    rallies = files.read_csv(match / "rallies.csv")
    windows = [(int(r["start_frame"]), int(r["end_frame"])) for r in rallies]
    left = [int(r["left"]) if r.get("left") else None for r in rallies]
    actions = match / "actions.csv"
    typed = files.read_csv(actions)
    fps = decode.fps(video)
    rows = read_boxes(match / "players.csv", part("read"))
    table = run(match, video, rows, windows, left, fps, squad, [(int(r["frame"]), int(r["track"])) for r in typed if r.get("track")], part("run"))
    find = finder(table)
    for r in typed:
        # As the first run (`match`): a piece with no identity takes its track's nearest one with one.
        found = (find(int(r["track"]), int(r["frame"])) or touch_identity(table, int(r["track"]), int(r["frame"]), fps)) if r.get("track") else None
        r["identity"] = "" if found is None or str(found[0]) != r.get("team") else found[1]
    if typed and "team" in typed[0]:
        servers.settle(typed, rows, windows, [int(r.get("set") or 1) for r in rallies], fps)
    with files.replacing(actions, newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[*[k for k in typed[0] if k != "identity"], "identity"] if typed else ["identity"])
        writer.writeheader()
        writer.writerows(typed)
    return table


def main() -> None:
    parser = argparse.ArgumentParser(description="Link the player tracks into one identity per player for the whole match.")
    parser.add_argument("match", type=Path, help="The match's outputs directory (outputs/matches/VIDEO), run with --players")
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--squad", type=parse_squad, help="Players per team, N or N1,N2 (team 1 is on the left at the first rally)")
    args = parser.parse_args()

    table = rerun(args.match, args.video, args.squad)
    counts = {team: len({r[4] for r in table if r[3] == team and r[4]}) for team in (1, 2)}
    print(f"{len(table)} segments, identities: team 1 {counts[1]}, team 2 {counts[2]} -> {args.match / 'identities.csv'}")


if __name__ == "__main__":
    main()
