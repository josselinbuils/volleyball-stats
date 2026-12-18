"""The chance each player is the one in a picture marked as someone else (`Questions.likely`), against whom the user said it
is, on every match: the picture's piece compared (its embedding, the mean of its boxes'), or the picture itself (its box
embedded alone), or both.

    uv run python benchmarks/identity/likely.py

Each mark's piece is taken out of its player's look first: an answer applied joined it to them. Per way: the share of
marks with their player first, in the first three, the mean log-loss, and the chances said against how often they were
right, the spread and penalty fitted on all marks and again leaving out each match (`left out`).

It scores the final cards, clean once reviewed: `marks.py` scores them as they stood at each mark, and chose the review's
way (a card's nearest pieces, not its mean). This one compares the piece with the picture.
"""

import json
from pathlib import Path

import numpy as np

from volleyball_stats import decode, files, identity
from volleyball_stats.ball import default_device
from volleyball_stats.review_answers import piece_vectors
from volleyball_stats.review_questions import Questions

OUT = Path("outputs/matches")
SPREADS = [0.01, 0.015, 0.02, 0.025, 0.03, 0.04, 0.05, 0.07]
PENALTIES = [0.0, 1.0, 2.0, 3.0, 4.0]


def marks(match: Path, q: Questions) -> list[dict]:
    """Each picture marked as someone else whose player was said: its ref, the card it was marked in, the player said."""
    log = json.loads((match / "identity_answers.json").read_text(encoding="utf-8"))["log"]
    out = []
    for e in log:
        if e.get("choice") != "odd":
            continue
        owner = next((identity.lookup(q.table, r["track"], r["frame"]) for r in e.get("rest") or []), None)
        for o, t in zip(e["odd"], e.get("to") or []):
            if not isinstance(t, dict):
                continue
            truth = identity.lookup(q.table, t["track"], t["frame"])
            if truth and truth[1] and truth != owner:
                out.append({"ref": o, "owner": owner, "truth": truth})
    return out


def features(match: Path, q: Questions, found: list[dict]) -> list[dict]:
    """Per mark: the likeness of each player (but the owner) to the piece and to the picture, and whether they are on court
    meanwhile; the mark's piece out of its player's look."""
    from volleyball_stats.identity import describe, load_reid

    vectors = piece_vectors(match / "embeddings.npz")
    sums: dict = {}
    for track, start, end, team, number in q.table:
        v = vectors.get((track, start, end))
        if number and v is not None:
            sums[team, number] = sums.get((team, number), 0.0) + (end - start + 1) * v / max(float(np.linalg.norm(v)), 1e-9)
    video = Path(json.loads((match / files.SOURCE).read_text(encoding="utf-8"))["video"])
    device = default_device()
    model = load_reid(device)
    frames = sorted({m["ref"]["frame"] for m in found})
    crops = {}
    for frame, image in decode.frames_at(video, frames):
        for m in found:
            if m["ref"]["frame"] == frame:
                x1, y1, x2, y2 = q.box(m["ref"]["track"], frame)
                crops[id(m)] = image[max(0, y1) : max(y2, y1 + 2), max(0, x1) : max(x2, x1 + 2)].copy()
    out = []
    for m in found:
        ref, piece = m["ref"], q.segment_of(m["ref"])
        rows = q.look_rows.get(ref["track"])
        if not piece or not rows or id(m) not in crops:
            continue
        frame = ref["frame"]
        start, end, row = min(rows, key=lambda r: max(r[0] - frame, frame - r[1], 0))
        look = q.looks[row].astype(np.float32)
        picture = describe([crops[id(m)]], model, device)[0].astype(np.float32)
        own = vectors.get(piece)
        mine = {k: s.copy() for k, s in sums.items()}
        here = identity.lookup(q.table, ref["track"], ref["frame"])
        if own is not None and here in mine:
            mine[here] = mine[here] - (piece[2] - piece[1] + 1) * own / max(float(np.linalg.norm(own)), 1e-9)
        keys = [k for k in mine if k != m["owner"] and np.linalg.norm(mine[k]) > 1e-6]
        if m["truth"] not in keys:
            continue
        protos = np.array([mine[k] / np.linalg.norm(mine[k]) for k in keys])
        track, a, b = piece
        busy = {(t, n) for k, c, d, t, n in q.table if n and k != track and c <= b and a <= d}
        out.append({
            "match": match.name, "truth": keys.index(m["truth"]), "piece": protos @ look, "picture": protos @ picture,
            "busy": np.array([k in busy for k in keys], float),
        })
    return out


def chances(f: dict, way: str, spread: float, penalty: float) -> np.ndarray:
    like = {"piece": f["piece"], "picture": f["picture"], "both": (f["piece"] + f["picture"]) / 2}[way]
    logits = like / spread - penalty * f["busy"]
    p = np.exp(logits - logits.max())
    return p / p.sum()


def loss(rows: list[dict], way: str, spread: float, penalty: float) -> float:
    return float(np.mean([-np.log(max(chances(f, way, spread, penalty)[f["truth"]], 1e-9)) for f in rows]))


def fit(rows: list[dict], way: str) -> tuple[float, float]:
    return min(((s, p) for s in SPREADS for p in PENALTIES), key=lambda sp: loss(rows, way, *sp))


def report(rows: list[dict], way: str, fitted) -> str:
    """First, first three, log-loss and the calibration, each row scored with `fitted(row)`'s spread and penalty."""
    ranks, said, right, losses = [], [], [], []
    for f in rows:
        p = chances(f, way, *fitted(f))
        ranks.append(int((p > p[f["truth"]]).sum()))
        losses.append(-np.log(max(p[f["truth"]], 1e-9)))
        said.append(p.max())
        right.append(int(np.argmax(p) == f["truth"]))
    said, right = np.array(said), np.array(right)
    bins = [(0, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01)]
    cal = ", ".join(f"{said[(said >= a) & (said < b)].mean():.0%}->{right[(said >= a) & (said < b)].mean():.0%}" for a, b in bins if ((said >= a) & (said < b)).any())
    ranks = np.array(ranks)
    return f"{(ranks == 0).mean():.0%} first, {(ranks < 3).mean():.0%} in three, log-loss {np.mean(losses):.2f}; said->right {cal}"


def main() -> None:
    rows = []
    for match in sorted(OUT.iterdir()):
        if not (match / "identity_answers.json").exists() or not (match / "embeddings.npz").exists():
            continue
        q = Questions(match, 50.0)
        found = marks(match, q)
        rows += features(match, q, found)
        print(f"{match.name}: {len(found)} marks", flush=True)
    print(f"{len(rows)} marks scored")
    names = sorted({f["match"] for f in rows})
    for way in ("piece", "picture", "both"):
        whole = fit(rows, way)
        apart = {n: fit([f for f in rows if f["match"] != n], way) for n in names}
        print(f"{way}: spread {whole[0]}, penalty {whole[1]}")
        print(f"  fitted on all: {report(rows, way, lambda f, w=whole: w)}")
        print(f"  left out:      {report(rows, way, lambda f, a=apart: a[f["match"]])}")


if __name__ == "__main__":
    main()
