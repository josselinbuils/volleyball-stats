"""A learned order of a touch's candidates: each one's distance to the ball, box size, wrists, place of the ball on the
box, track age and distance on the court to the ball's 3D place (`features`), then its whole pose round the ball, the
ball's speeds and its own moves just before and after (`body`), read by a small network, the candidates' scores compared
by a softmax. On the 6,714 touches of the seven matches reviewed, each match held out in turn: 6,140 right against 6,077
for a linear order on the first columns only, what it was before 18 Dec (weights of then are still read).
Trained by `benchmarks/attribution/ranker.py` on the review's touch answers and the labelled school clips
(attribution_ranker.json beside this module, or learned/ranker.json in the outputs folder once trained again there).
On the 720p school clips it loses to the rule (`attribution.wrist_order`), so it runs on footage of MIN_HEIGHT pixels or
more only.
"""

import json
import os
from pathlib import Path

import numpy as np

from volleyball_stats import files

WEIGHTS = Path(__file__).with_name("attribution_ranker.json")
# Trained again on this machine's reviewed matches (`learn.train`): with the other learned models in the outputs folder,
# shared between machines, never written into the code (an update then met it as a change of this machine's).
LEARNED = Path("learned") / "ranker.json"
# A folder of orders by match name to use instead (MATCH.json), fit without it, for a benchmark's copy of a match.
OVERRIDE = "ORDER_WEIGHTS"
MIN_HEIGHT = 1440
BELOW_HEAD = {"pass", "set", "dig", "relance"}
# The width's misfit says no more past WIDTH_FAR, and is read again up to WIDTH_NEAR (log of a ratio).
WIDTH_FAR, WIDTH_NEAR = 0.6, 0.2
# `body`: the pose's frames and points, the pose box taken for the track's by its overlap, the box heights past which a
# distance says no more, the seconds of ball each side of the touch its speeds are fit on and those they are told over,
# and the moments round the touch the candidate's box is compared at.
POSE_FRAMES, POINTS, POSE_IOU, POSE_FAR = 3, 17, 0.3, 2.0
SPEED_S, SPEED_OVER_S, MOVES_S, MOVE_FAR = 0.16, 0.2, (-0.24, -0.12, 0.12, 0.24), 3.0
BODY = POSE_FRAMES * POINTS * 3 + 4 + 4 * len(MOVES_S)
# The network: its layers, the touches of a step, the passes over them (more on few touches, to reach STEPS steps), the share
# of each layer left out at each step.
HIDDEN, BATCH, EPOCHS, STEPS, DROPPED = (64, 64), 64, 20, 300, (0.4, 0.3)
RATE, DECAY, SMOOTH = 1e-3, 0.1, 0.05
# A column past CLIP of its deviations says no more.
CLIP = 6.0


def features(
    ball: tuple[float, float], kind: str, candidate: tuple[float, float, int], best: float, rank: int, box: tuple, tallest: float, wrist: float | None, own: bool, age: float,
    court_m: float = 0.0, width: float | None = None,
) -> list[float]:
    """One candidate's features (box heights, seconds and, `court_m`, metres on the court from the
    ball's 3D place over the nearest candidate's), each again for touches below the head; then
    `width`, the misfit of the ball's width to the candidate's place (`ballsize.Depth.misfits`, None
    when not measured), last so that weights fit without it still read their own columns."""
    x, y = ball
    h = box[3] - box[1]
    seen = wrist is not None
    base = [
        candidate[0] - best, min(candidate[0] - best, 1.0), candidate[1], float(rank == 0), float(rank), h / tallest, float(h == tallest),
        float(seen), min(wrist, 2.0) if seen else 0.0, float(seen and wrist > 0.4), (y - box[1]) / h, abs(x - (box[0] + box[2]) / 2) / h, float(own),
        min(age, 10.0) / 10, float(age < 0.5), court_m, min(court_m, 2.0),
    ]
    below = kind in BELOW_HEAD
    sized = [float(width is not None), min(width or 0.0, WIDTH_FAR), min(width or 0.0, WIDTH_NEAR)]
    return base + [v * below for v in base] + sized + [v * below for v in sized]


def body(ball: tuple[float, float], box: tuple, poses: list, speeds: np.ndarray, moves: list) -> np.ndarray:
    """One candidate's body round the ball, in heights of its `box`: the points of its pose from the ball in each frame of
    `poses` (the frames t-1..t+1 as (box, 17 x (x, y, confidence)) lists), weighted by their confidence; the ball's `speeds`
    before and after the touch; where its box stood at MOVES_S (`moves`, None where not seen)."""
    x, y = ball
    h = box[3] - box[1]
    points = np.zeros((POSE_FRAMES, POINTS, 3))
    for k, frame in enumerate(poses[:POSE_FRAMES]):
        overlap, pose = max(((iou(box, b), q) for b, q in frame), key=lambda o: o[0], default=(0.0, None))
        if overlap >= POSE_IOU:
            sure = np.clip(pose[:, 2:], 0, 1)
            points[k] = np.c_[np.clip((pose[:, :2] - (x, y)) / h, -POSE_FAR, POSE_FAR) * sure, sure]
    moved = np.zeros((len(MOVES_S), 4))
    for k, b in enumerate(moves):
        if b is not None:
            moved[k] = ((b[0] + b[2]) / 2 - (box[0] + box[2]) / 2) / h, (b[3] - box[3]) / h, (b[1] - box[1]) / h, 1.0
    return np.concatenate([points.ravel(), np.clip(speeds.ravel() / h, -MOVE_FAR, MOVE_FAR), np.clip(moved.ravel(), -MOVE_FAR, MOVE_FAR)])


def iou(a: tuple, b: tuple) -> float:
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    inter = max(0, w) * max(0, h)
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)


def mirrored(x: np.ndarray) -> np.ndarray:
    """`features` and `body` columns of the same touches seen in a mirror: left and right swapped."""
    swap = np.array([0, *(k + 1 if k % 2 else k - 1 for k in range(1, POINTS))])
    n = x.shape[1] - BODY
    points, rest = np.split(x[:, n:], [POSE_FRAMES * POINTS * 3], axis=1)
    points = points.reshape(len(x), POSE_FRAMES, POINTS, 3)[:, :, swap] * np.array([-1, 1, 1])
    return np.hstack([x[:, :n], points.reshape(len(x), -1), rest * np.array([-1, 1, -1, 1] + [-1, 1, 1, 1] * len(MOVES_S))])


def fit(touches: list[tuple[np.ndarray, int]], seed: int = 0) -> dict:
    """The network maximising each touch's right candidate's softmax share: `touches` as (candidates' `features` and
    `body`, index of the right one), each seen mirrored half of the time. In numpy, 5 s on 5,700 touches: the app's
    training needs no more."""
    rng = np.random.default_rng(seed)
    x = np.vstack([x for x, _ in touches]).astype(np.float32)
    mean, std = x.mean(0), x.std(0) + 1e-2
    plain, flipped = (np.clip((v - mean) / std, -CLIP, CLIP).astype(np.float32) for v in (x, mirrored(x)))
    counts, right = np.array([len(x) for x, _ in touches]), np.array([y for _, y in touches])
    starts = np.cumsum(counts) - counts
    sizes = [x.shape[1], *HIDDEN, 1]
    # Each layer's weights then its biases, and last a straight line from the columns to the score.
    p = [v for a, b in zip(sizes, sizes[1:]) for v in (rng.uniform(-1, 1, (a, b)).astype(np.float32) / np.sqrt(a), np.zeros(b, np.float32))]
    p.append(np.zeros((sizes[0], 1), np.float32))
    first, second = [np.zeros_like(v) for v in p], [np.zeros_like(v) for v in p]
    last, steps, step = 2 * len(HIDDEN), -(-len(touches) // BATCH), 0
    epochs = max(EPOCHS, -(-STEPS // steps))
    total = epochs * steps
    for _ in range(epochs):
        order = rng.permutation(len(touches))
        for batch in (order[k : k + BATCH] for k in range(0, len(order), BATCH)):
            at = np.concatenate([np.arange(starts[k], starts[k] + counts[k]) for k in batch])
            many = counts[batch]
            begin = np.cumsum(many) - many
            h = np.where(np.repeat(rng.random(len(batch)) < 0.5, many)[:, None], flipped[at], plain[at])
            given, opened = [h], []
            for k, share in enumerate(DROPPED):
                z = h @ p[2 * k] + p[2 * k + 1]
                opened.append((z > 0) * (rng.random(z.shape) >= share).astype(np.float32) / (1 - share))
                h = z * opened[-1]
                given.append(h)
            s = (h @ p[last] + p[last + 1] + given[0] @ p[-1])[:, 0]
            q = np.exp(s - np.repeat(np.maximum.reduceat(s, begin), many))
            g = q / np.repeat(np.add.reduceat(q, begin), many) - np.repeat(SMOOTH / many, many)
            g[begin + right[batch]] -= 1 - SMOOTH
            g = (g / len(batch))[:, None].astype(np.float32)
            grads = [np.zeros(0)] * len(p)
            grads[-1], grads[last], grads[last + 1] = given[0].T @ g, h.T @ g, g.sum(0)
            back = g @ p[last].T
            for k in reversed(range(len(HIDDEN))):
                back = back * opened[k]
                grads[2 * k], grads[2 * k + 1] = given[k].T @ back, back.sum(0)
                back = back @ p[2 * k].T
            # Adam, its rate rising over the first 30% of the steps, then falling to nothing.
            step += 1
            done = step / total
            rate = RATE * (done / 0.3 if done < 0.3 else (1 + np.cos(np.pi * (done - 0.3) / 0.7)) / 2)
            for v, d, a, b in zip(p, grads, first, second):
                a += 0.1 * (d - a)
                b += 0.001 * (d * d - b)
                v *= 1 - rate * DECAY
                v -= rate * (a / (1 - 0.9**step)) / (np.sqrt(b / (1 - 0.999**step)) + 1e-8)
    short = lambda v: [float(f"{n:.5g}") for n in v.ravel()]  # noqa: E731
    return {"sizes": sizes, "net": [short(v) for v in p], "mean": short(mean), "std": short(std)}


def scores(model: dict, x: np.ndarray) -> np.ndarray:
    """Each candidate's score; linear weights ("w", before 18 Dec), fit on fewer columns, read the first ones."""
    mean, std = np.array(model["mean"]), np.array(model["std"])
    x = (x[:, : len(mean)] - mean) / std
    if "w" in model:
        return x @ np.array(model["w"])
    h = x = np.clip(x, -CLIP, CLIP)
    sizes, p = model["sizes"], [np.array(v) for v in model["net"]]
    for k, (a, b) in enumerate(zip(sizes, sizes[1:])):
        z = h @ p[2 * k].reshape(a, b) + p[2 * k + 1]
        h = np.maximum(z, 0)
    return z[:, 0] + x @ p[-1]


def sure(scored: np.ndarray) -> float:
    """The first candidate's share of the softmax over a touch's `scores`, as `fit` trains them: how sure the pick is."""
    p = np.exp(scored - scored.max())
    return float(p.max() / p.sum())


def reads_width(model: dict) -> bool:
    """Whether `model` was fit with the ball's width among its columns."""
    return len(model["mean"]) > 34


def weights(match: Path) -> Path:
    """The learned order `match`'s folder reads: the one trained again here, else the code's; a linear one ("w", trained
    here before 18 Dec) gives way to the code's, better on matches neither saw."""
    given = os.environ.get(OVERRIDE)
    if given:
        return Path(given) / f"{match.name}.json"
    own = files.root(match) / LEARNED
    return own if "net" in files.read_json(own, {}) else WEIGHTS


def load(path: Path = WEIGHTS) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
