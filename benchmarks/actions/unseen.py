"""Train and measure the finder of the touches the ball's track does not show (`unseen.py`), each reviewed match held out.

    uv run python benchmarks/actions/unseen.py RUN [--held DIR] [--write]

RUN is a run of the corrections harness (`benchmarks/corrections/bench.py run RUN`), made without this step: its contacts,
players and crossings are read against the frozen review. Every checked touch of its kinds the review has beside a contact of
the run trains it, seen by the run or not, the ball hidden on most. `--held DIR` writes each match's weights fit without it,
for the harness (its `--unseen DIR`); `--write` the ones fit on all, shipped.
"""

import argparse
import json
import sys
from collections import Counter
from itertools import pairwise
from pathlib import Path

import numpy as np
import torch

from volleyball_stats import actions, attribution, learn, rallies, review_questions, unseen
from volleyball_stats.court import Calibration

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "benchmarks/corrections"))
import bench  # noqa: E402

# The review's types each kind of missing touch stands for.
KINDS = {"attack": ("attack", "relance"), "serve": ("serve",), "set": ("set",)}
HIDDEN, DROPPED, EPOCHS, BATCH, RATE, DECAY = 64, 0.2, 12, 16, 3e-3, 0.05
# The share of the sets trained on with their ball hidden, and the spread of the right moment, in seconds.
UNSEEN, SPREAD_S = 0.75, 0.04


def gaps(typed: list, touchers: list, windows: list, lead: int, fps: float) -> list[unseen.Gap]:
    """Every place a touch of each kind could be missing as `unseen.missing` would tell it, whether `typed` has it or not."""
    out = unseen.missing(typed, touchers, windows, lead, fps)
    known = {(g.kind, g.told[0]) for g in out}
    for start, end in windows:
        played = [k for k, t in enumerate(typed) if start - lead <= t[0] <= end and t[3] != "net"]
        received = next((k for k in played if typed[k][3] != "serve"), None)
        if received is not None:
            out.append(unseen.before("serve", "", typed, touchers, received, None, fps))
        for k, after in pairwise([*played, None]):
            kind, side = typed[k][3:]
            if kind == "set":
                over = after is not None and typed[after][4] != side
                gap = unseen.after_set("end", typed, touchers, k, typed[after][0] if over else 10**9, fps)
                out.append(gap._replace(tells="", over=over))
            if kind in unseen.LAST:
                first = next((q for q in reversed(played) if q < k and typed[q][3] in unseen.FIRST and typed[q][4] == side and typed[k][0] - typed[q][0] < 5 * fps), None)
                out.append(unseen.before("set", "", typed, touchers, k, first, fps))
    return [g for g in out if g.tells or (g.kind, g.told[0]) not in known]


def examples(name: str, run: str) -> list[dict]:
    """The checked gaps of `name`: their candidates, and the touch of that kind the review has there."""
    folder = bench.BASE / name / "runs" / run / name
    truth = bench.load_truth(name, folder)
    fps = truth["fps"]
    lead = round(actions.LEAD_S * fps)
    given = sorted(learn.read_rows(folder / "actions.csv"), key=lambda r: int(r["frame"]))
    typed = [(int(r["frame"]), int(r["x"]), int(r["y"]), r["type"], r["side"]) for r in given]
    touchers = [int(r["track"]) if r["track"] else None for r in given]
    windows = [(int(r["start_frame"]), int(r["end_frame"])) for r in learn.read_rows(folder / "rallies.csv")]
    crossings = [int(r["frame"]) for r in learn.read_rows(folder / "net.csv")]
    moments = unseen.Moments(attribution.read_players(folder / "players.csv"), rallies.load_track(folder / "ball.csv"), crossings, Calibration.load(folder / "court.json"), fps)
    pieces: dict[int, list] = {}
    for r in learn.read_rows(folder / "identities.csv"):
        pieces.setdefault(int(r["track"]), []).append((int(r["start_frame"]) - 5, int(r["end_frame"]) + 5, r["identity"]))
    _, by_name = learn.players(folder)
    who_at = lambda track, frame: next((i for a, b, i in pieces.get(track, []) if a <= frame <= b and i not in review_questions.UNKNOWN), None)  # noqa: E731
    out = []
    for gap in gaps(typed, touchers, windows, lead, fps):
        told = gap.told[0]
        rally = next((r for r in truth["rallies"] if r["start_frame"] - lead <= told <= r["end_frame"]), None)
        if rally is None:
            continue
        found = bench.in_rally(rally)
        paired = bench.pair([c["frame"] for c in found], [x[0] for x in typed], round(learn.SAME_S * fps))
        if gap.kind == "attack":
            at = next((i for i, c in enumerate(found) if told + 0.2 * fps < c["frame"] <= told + 3 * fps), None)
        else:
            at = next((i for i, c in reversed(list(enumerate(found))) if told - 3.5 * fps <= c["frame"] < told - 0.2 * fps), None)
        there = found[at] if at is not None and found[at]["type"] in KINDS[gap.kind] else None
        columns, who, when = moments.columns(gap)
        if not len(columns):
            continue
        wanted = str(by_name.get((there["person_team"], there["name"]))) if there and there["name"] else None
        known = {(a, b): who_at(a, b) for a, b in {(int(a), int(b)) for a, b in zip(who, when)}}
        his = np.array([wanted is not None and known[int(a), int(b)] == wanted for a, b in zip(who, when)])
        share = None
        if there and his.any():
            near = np.exp(-0.5 * ((when - there["frame"]) / (SPREAD_S * fps)) ** 2) * his
            share = (near / near.sum()).astype(np.float32) if near.sum() > 0.5 else None
        out.append({
            "match": name, "kind": gap.kind, "tells": gap.tells, "x": columns, "who": who, "when": when, "share": share, "fps": fps, "truth": there and there["frame"],
            "seen": bool(there and at in paired), "wanted": wanted, "who_at": known, "span": abs(gap.last - gap.first) / fps,
        })
    return out


def fit(data: list[dict]) -> dict:
    """The network, written as `ranker.scores` reads it."""
    data = [d for d in data if d["share"] is not None]
    every = np.vstack([d["x"] for d in data])
    mean, std = every.mean(0), every.std(0) + 1e-2
    norm = lambda x: torch.tensor(np.clip((x - mean) / std, -6, 6), dtype=torch.float32)  # noqa: E731
    plain, right = [norm(d["x"]) for d in data], [torch.tensor(d["share"]) for d in data]
    hidden = norm(np.zeros((1, every.shape[1])))[0, unseen.BALL]
    torch.manual_seed(0)
    sizes = [every.shape[1], HIDDEN, HIDDEN, 1]
    layers = [torch.nn.Linear(a, b) for a, b in zip(sizes, sizes[1:])]
    line = torch.nn.Linear(sizes[0], 1, bias=False)
    drop = torch.nn.Dropout(DROPPED)
    score = lambda x: (layers[2](drop(torch.relu(layers[1](drop(torch.relu(layers[0](x))))))) + line(x))[:, 0]  # noqa: E731
    params = [p for m in (*layers, line) for p in m.parameters()]
    steps = EPOCHS * -(-len(data) // BATCH)
    optimizer = torch.optim.AdamW(params, RATE, weight_decay=DECAY)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, RATE, total_steps=steps)
    for _ in range(EPOCHS):
        for batch in torch.randperm(len(data)).split(BATCH):
            loss = torch.zeros(())
            for k in batch.tolist():
                x = plain[k]
                if torch.rand(()) < UNSEEN:
                    x = x.clone()
                    x[:, unseen.BALL] = hidden
                loss = loss - (torch.log_softmax(score(x), 0) * right[k]).sum()
            optimizer.zero_grad()
            (loss / len(batch)).backward()
            optimizer.step()
            schedule.step()
    short = lambda v: [float(f"{n:.5g}") for n in np.asarray(v).ravel()]  # noqa: E731
    net = [short(p) for m in layers for p in (m.weight.detach().T, m.bias.detach())] + [short(line.weight.detach().T)]
    return {"sizes": sizes, "net": net, "mean": short(mean), "std": short(std)}


def report(name: str, found: list[dict]) -> None:
    there = [d for d in found if d["truth"] is not None]
    placed = [abs(d["frame"] - d["truth"]) <= learn.SAME_S * d["fps"] for d in there]
    right = [p and d["identity"] == d["wanted"] for p, d in zip(placed, there)]
    print(f"{name:26} {len(found):4} gaps, {len(there):4} with one: moment right {sum(placed):4}, player too {sum(right):4}; corrections {sum(right) - (len(found) - sum(placed)):+d}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run")
    parser.add_argument("--held", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    data = [d for name in bench.matches(None) for d in examples(name, args.run)]
    names = sorted({d["match"] for d in data})
    print(f"{len(names)} matches, trained on " + ", ".join(f"{sum(d['kind'] == k and d['share'] is not None for d in data)} of kind {k}" for k in KINDS), flush=True)
    for name in names:
        models = {k: fit([d for d in data if d["match"] != name and d["kind"] == k]) for k in KINDS}
        if args.held:
            args.held.mkdir(parents=True, exist_ok=True)
            (args.held / f"{name}.json").write_text(json.dumps(models) + "\n", encoding="utf-8")
        for d in data:
            if d["match"] == name:
                d["frame"], d["track"], d["sure"], d["whose"] = unseen.picked(models[d["kind"]], d["x"], d["who"], d["when"], d["fps"])
                d["identity"] = d["who_at"].get((d["track"], d["frame"]))
    for kind in KINDS:
        report(f"{kind}, seen by the run", [d for d in data if d["seen"] and d["kind"] == kind])
    lost = [d for d in data if d["tells"] and not d["seen"]]
    for tells, kept in unseen.SURE.items():
        for least in (0, 0.4, 0.5, 0.6, 0.7, 0.8):
            report(f"{tells}, sure {least}" + (" (kept)" if least == kept else ""), [d for d in lost if d["tells"] == tells and d["sure"] >= least])
    kept = [d for d in lost if d["sure"] >= unseen.SURE[d["tells"]]]
    report("all kept", kept)
    print(dict(Counter(d["match"][5:10] for d in kept)))
    if args.write:
        unseen.WEIGHTS.write_text(json.dumps({k: fit([d for d in data if d["kind"] == k]) for k in KINDS}) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
