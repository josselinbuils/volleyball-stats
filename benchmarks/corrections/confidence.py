"""How well a per-rally score from the pipeline's own output foretells a checked rally needing no correction: one match
held out in turn, on a scored run of this benchmark (`bench.py score RUN`).

    uv run python benchmarks/corrections/confidence.py RUN [--rule]

Each checked rally is read on the pipeline's window overlapping it (as the review shows it before the check): its
touches, their doubts (`doubts.doubtful`), the learned order's margins, the identities' confidence, the ball seen, P(play)
at its edges, how the rally ends. A logistic fit on three matches scores the fourth; printed: how many rallies a
threshold would call sure and how many of those still needed a correction (and how many corrections they hold).
"""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from doubts import doubtful
from volleyball_stats import actions, learn, playing, review_questions, web

BASE = Path("outputs/benchmarks/corrections")
MATCHES = ("2026-10-29-aspom-1-vs-aspom-2", "2026-11-02-avia-1-vs-aspom-2", "2026-11-12-aspom-1-vs-le-haillan-1", "2026-11-16-eysines-3-vs-aspom-2")
REASONS = ("in", "net", "next_serve", "out", "over", "serve_in", "serve_net", "serve_out", "serve_over")
EDGE_S = 1.0


def overlapping(windows: list[dict], start: int, end: int) -> dict | None:
    best = max(windows, key=lambda w: min(end, int(w["end_frame"])) - max(start, int(w["start_frame"])), default=None)
    return best if best and min(end, int(best["end_frame"])) > max(start, int(best["start_frame"])) else None


def identity_confidence(folder: Path) -> dict[str, list[tuple[int, int, float]]]:
    out: dict[str, list[tuple[int, int, float]]] = {}
    with open(folder / "identities.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out.setdefault(r["track"], []).append((int(r["start_frame"]), int(r["end_frame"]), float(r["confidence"] or 0)))
    return out


def features(folder: Path, fps: float, w: dict, rows: list[dict], points: dict, ball: np.ndarray, play: tuple, rules: dict, ids: dict) -> dict[str, float]:
    a, b = int(w["start_frame"]), int(w["end_frame"])
    lead = round(actions.LEAD_S * fps)
    auto = [x for x in rows if a - lead <= int(x["frame"]) <= b]
    touch = [x for x in auto if x["type"] not in web.NO_PLAYER and x["type"] != "fault"]
    p = points.get(w["start_frame"], {})
    winner = p.get("winner")
    seq = [{"type": x["type"], "team": x["team"], "t": int(x["frame"]) / fps, "f": int(x["frame"]), "result": "play"} for x in touch]
    if seq and winner:
        seq[-1]["result"] = "point" if seq[-1]["team"] == winner else "error"
    gaps = [float(x["gap"]) for x in touch if x.get("gap")]
    conf = []
    for x in touch:
        spans = ids.get(x["track"], [])
        conf.append(next((c for s, e, c in spans if s <= int(x["frame"]) <= e), 0.0))
    seen = ball[a : b + 1]
    unseen_run = longest = 0
    for v in seen:
        unseen_run = 0 if v else unseen_run + 1
        longest = max(longest, unseen_run)
    times, pp, _ = play
    at = lambda s: float(np.interp(s, times, pp)) if len(times) else 0.5  # noqa: E731
    inside = pp[(times >= a / fps) & (times <= b / fps)] if len(times) else np.array([0.5])
    runs, run = [], 0
    for n, c in enumerate(seq):
        run = run + 1 if n and seq[n - 1]["team"] == c["team"] and c["type"] != "block" else 1
        runs.append(run)
    types = [x["type"] for x in touch]
    out = {
        "touches": len(touch),
        "seconds": (b - a) / fps,
        "doubts": len(doubtful(seq)),
        "min gap": min([min(g, 2.0) for g in gaps], default=2.0),
        "close picks": sum(g < 0.3 for g in gaps),
        "unknown": sum(x.get("identity") in review_questions.UNKNOWN for x in touch),
        "min identity conf": min(conf, default=1.0),
        "low identity": sum(c < 0.5 for c in conf),
        "ball seen": float(seen.mean()) if len(seen) else 0.0,
        "longest unseen s": longest / fps,
        "play inside min": float(inside.min()) if len(inside) else 0.5,
        "play before": at(a / fps - EDGE_S),
        "play after": at(b / fps + EDGE_S),
        "type disagreements": sum(rules.get(int(x["frame"]), x["type"]) != x["type"] for x in touch),
        "serves": types.count("serve"),
        "first not serve": float(bool(types) and types[0] != "serve"),
        "four in a row": sum(r > 3 for r in runs),
        "relances": types.count("relance"),
        "blocks": types.count("block"),
        "floor": sum(x["type"] == "floor" for x in auto),
        "no winner": float(not winner),
    }
    for r in REASONS:
        out[f"ends {r}"] = float(p.get("reason") == r)
    return out


def match_rows(name: str, run: str) -> tuple[list[dict], list[int], list[int], int]:
    """Each checked rally's features, its corrections, and how many checked rallies have no pipeline window."""
    folder = BASE / name / "runs" / run / name
    truth = json.loads((BASE / name / "truth.json").read_text(encoding="utf-8"))
    per = json.loads((BASE / name / "runs" / run / "summary.json").read_text(encoding="utf-8"))["per_rally"]
    fps = truth["fps"]
    rows = learn.read_rows(folder / "actions.csv")
    windows = learn.read_rows(folder / "rallies.csv")
    points = {r["start_frame"]: r for r in learn.read_rows(folder / "points.csv")}
    seen = {int(r["frame"]): r["visible"] == "1" for r in learn.read_rows(folder / "ball.csv")}
    ball = np.array([seen.get(f, False) for f in range(max(seen) + 1)], dtype=bool)
    play = playing.load(folder / "play.npz")[:2] + (None,) if (folder / "play.npz").exists() else (np.array([]), np.array([]), None)
    gesture = json.loads((folder / "gesture.json").read_text(encoding="utf-8")) if (folder / "gesture.json").exists() else {"contacts": []}
    rules = {c["frame"]: c["rules"] for c in gesture["contacts"]}
    ids = identity_confidence(folder)
    xs, ys, keys, lost = [], [], [], 0
    for r in truth["rallies"]:
        w = overlapping(windows, r["start_frame"], r["end_frame"])
        if w is None:
            lost += 1
            continue
        xs.append(features(folder, fps, w, rows, points, ball, play, rules, ids))
        ys.append(per[str(r["key"])])
        keys.append(r["key"])
    return xs, ys, keys, lost


def fit(x: np.ndarray, y: np.ndarray, l2: float = 1.0, steps: int = 4000, rate: float = 0.1) -> tuple[np.ndarray, float, np.ndarray, np.ndarray]:
    mean, std = x.mean(0), x.std(0) + 1e-6
    z = (x - mean) / std
    w, b = np.zeros(x.shape[1]), 0.0
    for _ in range(steps):
        p = 1 / (1 + np.exp(-(z @ w + b)))
        w -= rate * (z.T @ (p - y) / len(y) + l2 * w / len(y))
        b -= rate * float((p - y).mean())
    return w, b, mean, std


def auc(score: np.ndarray, y: np.ndarray) -> float:
    order = np.argsort(score)
    ranks = np.empty(len(score))
    ranks[order] = np.arange(1, len(score) + 1)
    pos = y == 1
    return float((ranks[pos].sum() - pos.sum() * (pos.sum() + 1) / 2) / (pos.sum() * (~pos).sum()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run")
    args = parser.parse_args()
    data = {m: match_rows(m, args.run) for m in MATCHES}
    names = list(data[MATCHES[0]][0][0])
    held_scores, held_y, held_n, held_s = [], [], [], []
    print(f"{'held out':38} rallies  zero  lost  AUC")
    for m in MATCHES:
        train = [k for k in MATCHES if k != m]
        x = np.array([[f[n] for n in names] for k in train for f in data[k][0]])
        y = np.array([int(c == 0) for k in train for c in data[k][1]])
        w, b, mean, std = fit(x, y)
        xt = np.array([[f[n] for n in names] for f in data[m][0]])
        s = 1 / (1 + np.exp(-(((xt - mean) / std) @ w + b)))
        yt = np.array([int(c == 0) for c in data[m][1]])
        print(f"{m:38} {len(yt):7} {yt.sum():5} {data[m][3]:5}  {auc(s, yt):.2f}")
        held_scores += list(s)
        held_y += list(yt)
        held_n += data[m][1]
        held_s += [f["seconds"] for f in data[m][0]]
    s, y, n, secs = np.array(held_scores), np.array(held_y), np.array(held_n), np.array(held_s)
    print(f"all four: {len(y)} rallies, {y.sum()} at zero ({y.mean():.0%}), AUC {auc(s, y):.2f}")
    print("\nthe surest first (scores from the held-out fits):")
    print(f"{'sure':>6} {'share':>6} {'still wrong':>12} {'corrections hidden':>19} {'1 touch':>8} {'of the play time':>17}")
    order = np.argsort(-s)
    data_touches = [f["touches"] for m in MATCHES for f in data[m][0]]
    for k in (10, 20, 30, 50, 75, 100, 150):
        top = order[:k]
        ones = sum(data_touches[i] == 1 for i in top)
        print(f"{k:6} {k / len(y):6.0%} {(y[top] == 0).sum():12} {n[top].sum():19} {ones:8} {secs[top].sum() / secs.sum():17.1%}")
    x = np.array([[f[nm] for nm in names] for m in MATCHES for f in data[m][0]])
    w, *_ = fit(x, np.array([int(c == 0) for m in MATCHES for c in data[m][1]]))
    print("\nweights on all four (standardised; + means surer):")
    for nm, v in sorted(zip(names, w), key=lambda t: -abs(t[1])):
        print(f"  {nm:22} {v:+.2f}")


if __name__ == "__main__":
    main()
