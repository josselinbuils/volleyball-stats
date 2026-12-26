"""The touches read from the video (`gesture`) learned from the matches reviewed here: small networks on what the video model
sees round the ball at each moment of the checked rallies, those reading what they tell over each whole rally, and the heads reading
both with the rules' types, written beside the matches (`outputs/learned/gesture/`) where the backup shares them with the other machines. The video model itself is not trained.

    uv run python -m volleyball_stats.gesture_training outputs/matches/MATCH [--epochs 14] [--force] [--held DIR]

"Apprendre de mes réponses" runs it after the play model's training (`learn.train_gesture`), when the checked rallies of
the matches fully checked changed since the last training (`due`). Each step learns from what the one before tells of matches
it was not trained on: the matches are cut in folds (one a match up to FOLDS), networks trained without each telling it, and
the last ones on all, all of them at once. The check comes with it: each fold's touches found by its own networks and heads,
against the rules. The new weights replace the old ones only when they find more touches right
(`refused.json` else, as the play model's), and not clearly fewer than the weights in place on the newest match these
never saw; the ones of before come back when those in place clearly lose to them there (`trainings.settle`). `--held DIR` keeps each fold's networks and heads in DIR/MATCH, for
`benchmarks/corrections` to run a match with weights that never saw it. 4 min on an RTX 5080 for seven matches, once each match has been
watched (4 min each there, done by its analysis).
"""

import argparse
import json
import os
import shutil
import time
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

import numpy as np

from volleyball_stats import actions, files, gesture, jobs, learn, review_answers, trainings, web

ROOT = Path(__file__).resolve().parents[2]
# The recipe measured on seven matches (`docs/corrections_log.md`, 25 Dec): the networks' epochs, views at once and rates; the heads'
# epochs of 64 rows. A touch weighs TOUCH times a moment without one.
EPOCHS, VIEWS, RATE, DECAY, TOUCH = 14, 64, 1e-3, 0.05, 2.0
HEAD_EPOCHS, HEAD_BATCH = 80, 64
# The readers': SPAN moments of a rally at once (15 s), cut elsewhere each time, READ_BATCH of them.
READ_EPOCHS, READ_BATCH, SPAN, READ_RATE = 14, 32, 128, 4e-3
# At most FOLDS folds, as many matches as can be shared out.
FOLDS = 8
# A moment is a touch's within TOUCH_S of it, no moment at all until AROUND_S (its frame is not known to the frame), and nobody touches the ball
# from BEFORE_S before a checked rally to AFTER_S after it but where the review says so.
TOUCH_S, AROUND_S, BEFORE_S, AFTER_S = 0.0602, 0.16, 1.0, 0.3
# The share of the work, in seconds on the PC: a view watched, one read once by one network, a match's tables (the heads take four of these), a
# moment read once by one reader.
WATCH_S, FIT_S, TABLE_S, READ_S = 0.035, 1.0e-5, 3.0, 5.0e-7
# Its name in the trainings' history.
NAME = "gesture"


def truth(match: Path, fps: float) -> list[dict] | None:
    """Each checked rally's frames and touches (frame, type), from the review's page; None unless every rally is checked:
    the heads learn the order of whole rallies."""
    page = web.page_data(match / "review")
    log = review_answers.log_of(match)
    if not review_answers.reviewed(page, log):
        return None
    out = []
    for k, r in enumerate(page["rallies"]):
        end = round(r["end"] * fps)
        touches = [(round(c["t"] * fps), c["type"]) for c in page["contacts"] if c["rally"] == k and round(c["t"] * fps) <= end]
        out.append({"start": round(r["start"] * fps), "end": end, "touches": touches})
    return out


def labels(rallies: list[dict], table: Sequence[dict], fps: float) -> np.ndarray:
    """Each contact's class (`gesture.LABELS`): the checked touch nearest it within `learn.SAME_S` in its rally, "none"
    without one, or for a touch the video alone shows once the rally is over, -1 for a touch of another kind or a contact out
    of every rally (left out)."""
    lead, within, late = round(actions.LEAD_S * fps), round(learn.SAME_S * fps), 2 * gesture.LATE_S * fps
    y = np.array([gesture.NONE if t.get("new") and any(r["end"] < t["frame"] <= r["end"] + late for r in rallies) else -1 for t in table], np.int64)
    for r in rallies:
        inside = [i for i, t in enumerate(table) if r["start"] - lead <= t["frame"] <= r["end"]]
        frames = [table[i]["frame"] for i in inside]
        best: dict[int, tuple[str, int]] = {}
        for frame, kind in r["touches"]:
            f = learn.near(frame, frames, within)
            if f is not None and (f not in best or abs(frame - f) < best[f][1]):
                best[f] = (kind, abs(frame - f))
        for i in inside:
            kind = best.get(table[i]["frame"], ("none", 0))[0]
            y[i] = gesture.LABELS.index(kind) if kind in gesture.LABELS else -1
    return y


def moments(rallies: list[dict], frames: np.ndarray, fps: float) -> np.ndarray:
    """What is at each moment of `frames` (`gesture.moments`): a checked touch's class, "none" in a checked rally, -1 (left out)
    elsewhere, round a touch and at one of another kind."""
    y = np.full(frames.shape, -1, np.int64)
    for r in rallies:
        y[(frames > r["start"] - BEFORE_S * fps) & (frames < r["end"] + AFTER_S * fps)] = gesture.NONE
    touches = [t for r in rallies for t in r["touches"]]
    # One moment at least each side of the touch, which the moments' whole frames may miss below 50 fps.
    near = max(TOUCH_S * fps, max(1, round(gesture.STEP_S * fps)))
    for frame, _ in touches:
        y[(np.abs(frames - frame) < AROUND_S * fps) & (y == gesture.NONE)] = -1
    for frame, kind in touches:
        y[np.abs(frames - frame) <= near] = gesture.LABELS.index(kind) if kind in gesture.LABELS else -1
    return y


def rights(rallies: list[dict], found: Sequence[tuple[int, str | None]], fps: float) -> np.ndarray:
    """Whether each checked touch (of `gesture.LABELS`), in time order, is `found` (frame, type) with its type, one for one
    within `learn.SAME_S`; each touch made up in a rally takes one of its right ones back."""
    lead, within, out = round(actions.LEAD_S * fps), round(learn.SAME_S * fps), []
    for r in rallies:
        left = {frame: kind for frame, kind in found if kind and r["start"] - lead <= frame <= r["end"] + within}
        right = []
        for frame, kind in sorted(r["touches"]):
            f = learn.near(frame, sorted(left), within)
            given = left.pop(f) if f is not None else None
            if kind in gesture.LABELS[: gesture.NONE]:
                right.append(given == kind)
        for _ in left:
            if True in right:
                right[right.index(True)] = False
        out += right
    return np.array(out, bool)


def sources(match: Path) -> trainings.Found:
    """The matches beside `match` (it too) the model can learn from on this machine, each with its video: every rally
    checked, the pipeline's tables and the video here."""
    return trainings.sources(match, lambda folder: (folder / "actions.csv").exists() and truth(folder, 50.0) is not None)


def signature(found: list[tuple[Path, Path]]) -> dict[str, str]:
    """What each match teaches, by name: any change to its checked touches moves it."""
    return trainings.signature(found, lambda match: truth(match, 50.0))


def trained(folder: Path) -> dict:
    """What the weights of `folder` were trained on, empty without weights."""
    return trainings.trained(folder, gesture.stamp(folder))


def due(match: Path) -> list[tuple[Path, Path]]:
    """The matches to train on, none when there is nothing new to learn (`trainings.due`) or under two matches (the heads need what is told of a match the networks did not see; one match
    would need its rallies cut in folds)."""
    found, folder = sources(match), gesture.weights(match)
    return found if len(found) >= 2 and trainings.due(signature(found), trained(folder).get("matches", {}), folder, gesture.MODEL) else []


def contacts(match: Path) -> tuple[list[actions.Typed], list[int | None]]:
    """The match's contacts as the stage was given them, with the rules' types, and their tracks: its gesture.json's, without the touches the
    video alone showed; else, for an older analysis, the pipeline's own (its final types, near the rules')."""
    path = match / gesture.FILE
    if path.exists():
        rows = [t for t in json.loads(path.read_text(encoding="utf-8"))["contacts"] if not t.get("new")]
        return [(t["frame"], t["x"], t["y"], t["rules"], t["side"]) for t in rows], [t["track"] for t in rows]
    rows = files.read_csv(match / "actions.csv")
    return [(int(r["frame"]), int(r["x"]), int(r["y"]), r["type"], r["side"]) for r in rows], [int(r["track"]) if r["track"] != "" else None for r in rows]


class Match(NamedTuple):
    """A match to learn from: its checked rallies, contacts, and what the video model sees of it."""

    name: str
    folder: Path
    fps: float
    calibration: object
    windows: list[tuple[int, int]]
    ball: np.ndarray
    truth: list[dict]
    typed: list[actions.Typed]
    touchers: list[int | None]
    seen: gesture.Views
    store: np.ndarray
    at: list[int]


def prepared(match: Path, video: Path, cache: Path, on: str, share: jobs.Share) -> Match:
    from volleyball_stats import attribution, decode, rallies
    from volleyball_stats.court import Calibration

    fps = decode.fps(video)
    calibration = Calibration.load(ROOT / json.loads((match / files.SOURCE).read_text(encoding="utf-8"))["court"])
    windows, ball = files.read_windows(match / "rallies.csv"), rallies.load_track(match / "ball.csv")
    seen = gesture.views(windows, ball, attribution.read_players(match / "players.csv"), fps, decode.size(video))
    return Match(match.name, match, fps, calibration, windows, ball, truth(match, fps), *contacts(match), seen, *gesture.watched(video, seen, cache / match.name, on, share))


def tabled(match: Match, told: gesture.Told) -> list[dict]:
    """The match's contacts and the touches `told` shows without one, as the heads read them."""
    from volleyball_stats import ball3d

    reach = gesture.reaching(match.windows, match.fps)
    every = gesture.joined(match.typed, match.touchers, gesture.added(told, match.typed, reach, match.ball, match.calibration, match.fps))
    places = ball3d.flight_places(every.typed, reach, round(actions.LEAD_S * match.fps), match.folder / "ball.csv", match.calibration, match.fps) if match.calibration.lens else {}
    return gesture.table(every.typed, every.touchers, reach, match.fps, match.calibration, places, [k is None for k in every.source])


def orders(rows: Sequence, batch: int, on: str):
    """An epoch's rows by batch for each network, each its own (`rows`) in its own order, as many batches as the longest has."""
    import torch

    steps = max(1, max(map(len, rows)) // batch)
    return torch.stack([r[torch.cat([torch.randperm(len(r), device=on) for _ in range(1 + steps * batch // len(r))])[: steps * batch]] for r in rows]).split(batch, 1)


def fit(matches: list[Match], folds: list[list[int]], epochs: int, on: str, share: jobs.Share = jobs.quiet, told=print):
    """The networks trained without each of `folds` in turn, `gesture.MEMBERS` a fold, all at once (in their order), the share
    of the steps told to `share`."""
    import torch
    import torch.nn.functional as F

    y = np.concatenate([moments(m.truth, gesture.moments(m.seen)[1], m.fps) for m in matches])
    whose = np.concatenate([np.full(len(m.at), k) for k, m in enumerate(matches)])
    used = np.flatnonzero((y >= 0).any(1))
    y, whose = torch.from_numpy(y[used]).to(on), whose[used]
    x = torch.from_numpy(np.concatenate([np.asarray(m.store[m.at]).reshape(len(m.at), -1, gesture.AXES) for m in matches])[used])
    try:
        x = x.to(on)
    except RuntimeError:  # the card's memory is short: sent batch by batch
        told("the card's memory holds only part of what was seen")
    torch.manual_seed(0)
    rows = [torch.from_numpy(np.flatnonzero(~np.isin(whose, fold))).to(on) for fold in folds for _ in range(gesture.MEMBERS)]
    net = gesture.networks(len(rows)).to(on)
    weight = torch.full((len(gesture.LABELS),), TOUCH, device=on)
    weight[gesture.NONE] = 1.0
    optimizer = torch.optim.AdamW(net.parameters(), lr=RATE, weight_decay=DECAY)
    steps = max(1, max(map(len, rows)) // VIEWS)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, 2 * RATE, total_steps=epochs * steps)
    seen = jobs.every(epochs * steps, share)
    net.train()
    start = time.time()
    for epoch in range(epochs):
        total = 0.0
        for s, b in enumerate(orders(rows, VIEWS, on)):
            views = x[b.to(x.device)].to(on).float()
            with torch.autocast(on, dtype=torch.bfloat16, enabled=on == "cuda"):
                shares = net(views)
            loss = F.cross_entropy(shares.float().flatten(0, 2), y[b].flatten(), weight=weight, ignore_index=-1)
            # The mean over the networks, given back to each.
            (loss * len(rows)).backward()
            optimizer.step()
            optimizer.zero_grad(set_to_none=True)
            schedule.step()
            total += float(loss.detach()) if s % 50 == 0 else 0.0
            seen(epoch * steps + s)
        told(f"epoch {epoch + 1}/{epochs} loss {total / (1 + (steps - 1) // 50):.3f} {time.time() - start:.0f} s")
    return net.eval()


def spans(stretches: list[tuple[int, int]], none: int, rng: np.random.Generator) -> np.ndarray:
    """The moments of `stretches` (first, one past the last) cut in SPAN of them, each from a start of its own; what is short filled with
    the row `none`."""
    out = []
    for a, b in stretches:
        for start in range(a - int(rng.integers(0, SPAN // 2)), b, SPAN):
            moments = np.arange(max(start, a), min(start + SPAN, b))
            if len(moments) > 8:
                out.append(np.pad(moments, (0, SPAN - len(moments)), constant_values=none))
    return np.array(out).reshape(-1, SPAN)


def fit_readers(x: list[np.ndarray], y: list[np.ndarray], stretches: list[list[tuple[int, int]]], folds: list[list[int]], on: str, share: jobs.Share = jobs.quiet):
    """The readers (`gesture.readers`) trained on the moments `x` (`gesture.curve`, by match) of the checked rallies (`y`, `moments`) without
    each of `folds` in turn, `gesture.MEMBERS` a fold, all at once (in their order)."""
    import torch
    import torch.nn.functional as F

    first = np.cumsum([0, *map(len, x)])
    none = int(first[-1])
    whole = [[(a + first[k], b + first[k]) for a, b in found] for k, found in enumerate(stretches)]
    xt = torch.from_numpy(np.concatenate([*x, np.zeros((1, gesture.CURVE), np.float32)])).to(on)
    yt = torch.from_numpy(np.concatenate([*y, [-1]])).to(on)
    learnt = [[s for k, found in enumerate(whole) if k not in fold for s in found] for fold in folds for _ in range(gesture.MEMBERS)]
    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    net = gesture.readers(len(learnt)).to(on)
    weight = torch.full((len(gesture.LABELS),), TOUCH, device=on)
    weight[gesture.NONE] = 1.0
    optimizer = torch.optim.AdamW(net.parameters(), lr=READ_RATE / 2, weight_decay=2e-2)
    # As many batches an epoch, however the rallies are cut.
    steps = max(1, max(sum((b - a) / SPAN + 0.75 for a, b in found) for found in learnt).__ceil__() // READ_BATCH)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, READ_RATE, total_steps=READ_EPOCHS * steps)
    seen = jobs.every(READ_EPOCHS, share)
    net.train()
    for epoch in range(READ_EPOCHS):
        drawn = [rng.permutation(spans(found, none, rng)) for found in learnt]
        rows = torch.from_numpy(np.stack([np.resize(d, (steps * READ_BATCH, SPAN)) for d in drawn])).to(on)
        for b in rows.split(READ_BATCH, 1):
            t = yt[b]
            shares = net(xt[b], b != none)
            loss = F.cross_entropy(shares.flatten(0, 2), t.flatten(), weight=weight, ignore_index=-1, reduction="none").view(len(learnt), -1).sum(1)
            # Each reader's own weighted mean.
            optimizer.zero_grad(set_to_none=True)
            (loss / (weight[t.clamp(min=0)] * (t >= 0)).flatten(1).sum(1).clamp(min=1)).sum().backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), len(learnt) ** 0.5)
            optimizer.step()
            schedule.step()
        seen(epoch)
    return net.eval()


def weight_of(y: np.ndarray, on: str):
    """The classes' loss weights: the square root of their rarity, averaging 1."""
    import torch

    counts = np.bincount(y, minlength=len(gesture.LABELS)) + 1
    weight = torch.tensor((counts.sum() / counts) ** 0.5, dtype=torch.float32, device=on)
    return weight / weight.mean()


def fit_heads(x: list[np.ndarray], y: list[np.ndarray], folds: list[list[int]], on: str, share: jobs.Share = jobs.quiet):
    """The heads trained on the rows `x` (`gesture.columns`, by match) of the labelled contacts (`y` >= 0) without each of
    `folds` in turn, `gesture.HEADS` a fold, all at once (in their order)."""
    import torch

    whose, y_all = np.concatenate([np.full(len(v), k) for k, v in enumerate(y)]), np.concatenate(y)
    kept = [np.flatnonzero((y_all >= 0) & ~np.isin(whose, fold)) for fold in folds]
    weight = torch.stack([weight_of(y_all[k], on) for k in kept for _ in range(gesture.HEADS)])
    rows = [torch.from_numpy(k).to(on) for k in kept for _ in range(gesture.HEADS)]
    xt, yt = torch.from_numpy(np.concatenate(x)).to(on), torch.from_numpy(y_all).to(on)
    torch.manual_seed(0)
    net = gesture.heads(len(rows), xt.shape[1]).to(on)
    optimizer = torch.optim.AdamW(net.parameters(), lr=2e-3, weight_decay=1e-2)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, max_lr=2e-3, total_steps=HEAD_EPOCHS * max(1, max(map(len, rows)) // HEAD_BATCH))
    seen = jobs.every(HEAD_EPOCHS, share)
    net.train()
    for epoch in range(HEAD_EPOCHS):
        for b in orders(rows, HEAD_BATCH, on):
            shares, t = net(xt[b]).log_softmax(2), yt[b]
            w = weight.gather(1, t)
            # Each head's own weighted mean, its labels smoothed by a tenth.
            loss = 0.9 * -(shares.gather(2, t[..., None])[..., 0] * w).sum(1) / w.sum(1) - 0.1 * (shares * weight[:, None]).sum((1, 2)) / w.sum(1) / len(gesture.LABELS)
            optimizer.zero_grad(set_to_none=True)
            loss.sum().backward()
            optimizer.step()
            schedule.step()
        seen(epoch)
    return net.eval()


def part_of(net, make, k: int, count: int):
    """The `k`th fold's `count` networks (or heads) of `net`, on their own (`make` gives them empty)."""
    alone = make(count)
    alone.load_state_dict({name: v[k * count : (k + 1) * count].cpu() for name, v in net.state_dict().items()})
    return alone.eval()


def model_of(net, readers, heads, k: int, on: str) -> gesture.Model:
    return gesture.Model(
        part_of(net, gesture.networks, k, gesture.MEMBERS).to(on),
        part_of(readers, gesture.readers, k, gesture.MEMBERS).to(on),
        part_of(heads, lambda n: gesture.heads(n, gesture.WHOLE), k, gesture.HEADS).to(on),
    )


def save(model: gesture.Model, folder: Path, about: dict) -> None:
    """The model's networks in `folder`, their file last: its time says which ones read a match."""
    from safetensors.torch import save_file

    folder.mkdir(parents=True, exist_ok=True)
    made = folder / (gesture.MODEL + ".part")
    save_file({f"{name}.{k}": v.detach().contiguous().cpu() for name, part in zip(model._fields, model) for k, v in part.state_dict().items()}, str(made))
    files.write_text(folder / trainings.TRAINED, json.dumps(about, indent=1) + "\n")
    os.replace(made, folder / gesture.MODEL)


def folds(count: int, held: int) -> list[list[int]]:
    """The matches (of `count`) held out together, FOLDS times at most: `held` alone, for the weights in place to be told
    from a training on all the others."""
    rest, shares = [i for i in range(count) if i != held], min(FOLDS, count) - 1
    return [[held], *(rest[k::shares] for k in range(shares))]


def found_by(model: gesture.Model, match: Match, on: str) -> list[tuple[int, str | None]]:
    """The touches the model finds in a match (frame, type)."""
    told = gesture.told_by(model.networks, match.store, match.at, match.seen, on)
    rows = tabled(match, told)
    again = gesture.told_again(model.readers, told, rows, match.fps, on) if model.readers else None
    return list(zip([t["frame"] for t in rows], gesture.kinds(gesture.judged(model.heads, gesture.columns(told, rows, match.fps, again), on), rows)))


def learn_from(found: list[tuple[Path, Path]], outputs: Path, weights: Path, epochs: int = EPOCHS, held: Path | None = None, told=print, share: jobs.Share = jobs.tell) -> bool:
    """The weights in `weights` trained on the matches of `found` when the check passes (more touches found right than the
    rules, over all the folds) and they do not clearly lose to the ones in place on the newest match these never saw
    (`trainings.settle`, which puts the ones of before back when those in place lose to them); else they stay and the
    matches are written as refused (`due` skips them). Whether they were trained."""
    on = gesture.device()
    # The match the weights are told on.
    name = trainings.held_out(signature(found), trained(weights).get("matches", {}))
    last = next(i for i, (m, _) in enumerate(found) if m.name == name)
    parted = folds(len(found), last)
    known = trainings.known(outputs, NAME, weights, trained, name)
    long = [sum(end - start for start, end in files.read_windows(m / "rallies.csv")) / 12 for m, _ in found]
    cached = [bool(gesture.known(v, outputs / gesture.CACHE / m.name)) for m, v in found]
    part = jobs.parts(share, {
        **{f"watch{k}": 1 + WATCH_S * n * (not kept) for k, (n, kept) in enumerate(zip(long, cached))},
        "fit": FIT_S * epochs * sum(long) * gesture.MEMBERS * (len(parted) + 1), "tables": TABLE_S * len(found),
        "readers": READ_S * READ_EPOCHS * 2 * sum(long) * gesture.MEMBERS * (len(parted) + 1), "heads": 4 * TABLE_S,
    })  # fmt: skip
    matches = []
    for k, (m, v) in enumerate(found):
        told(f"watching {m.name}")
        matches.append(prepared(m, v, outputs / gesture.CACHE, on, part(f"watch{k}")))
    told(f"{len(parted) + 1} x {gesture.MEMBERS} networks: without each of {', '.join('+'.join(found[i][0].name for i in fold) for fold in parted)}, and on all")
    net = fit(matches, [*parted, []], epochs, on, part("fit"), told)
    seen, tables, reads, ys = ([None] * len(found) for _ in range(4))
    for k, fold in enumerate(parted):
        alone = part_of(net, gesture.networks, k, gesture.MEMBERS).to(on)
        for i in fold:
            m = matches[i]
            seen[i] = gesture.told_by(alone, m.store, m.at, m.seen, on)
            tables[i] = tabled(m, seen[i])
            ys[i] = labels(m.truth, tables[i], m.fps)
            part("tables")(sum(t is not None for t in tables) / len(tables))
    curves = [gesture.curve(told_of, rows, m.fps) for told_of, rows, m in zip(seen, tables, matches)]
    marks = [moments(m.truth, told_of.frames, m.fps) for told_of, m in zip(seen, matches)]
    readers = fit_readers(curves, marks, [gesture.stretches(told_of.frames, m.fps) for told_of, m in zip(seen, matches)], [*parted, []], on, part("readers"))
    for k, fold in enumerate(parted):
        alone = part_of(readers, gesture.readers, k, gesture.MEMBERS).to(on)
        for i in fold:
            reads[i] = gesture.columns(seen[i], tables[i], matches[i].fps, gesture.told_again(alone, seen[i], tables[i], matches[i].fps, on))
    heads = fit_heads(reads, ys, [*parted, []], on, part("heads"))
    gain, checked, hits = 0, {}, {}
    for k, fold in enumerate(parted):
        model = model_of(net, readers, heads, k, on)
        for i in fold:
            m = matches[i]
            given = gesture.kinds(gesture.judged(model.heads, reads[i], on), tables[i])
            new = rights(m.truth, [(t["frame"], kind) for t, kind in zip(tables[i], given)], m.fps)
            rules = rights(m.truth, [(t[0], t[3]) for t in m.typed], m.fps)
            if i == last:
                hits["new"] = new
            checked[m.name] = {"rules": int(rules.sum()), "model": int(new.sum()), "of": len(new)}
            gain += checked[m.name]["model"] - checked[m.name]["rules"]
            told(f"{m.name} held out: {checked[m.name]['model']} touches right with the model, {checked[m.name]['rules']} with the rules, of {checked[m.name]['of']}")
            if held:
                save(model, held / m.name, {"trained": time.strftime("%Y-%m-%d %H:%M"), "without": m.name, "matches": signature([found[j] for j in range(len(found)) if j not in fold])})
    told(f"held out: {gain:+d} right touches over the rules")
    for which, folder in known.items():
        try:
            hits[which] = rights(matches[last].truth, found_by(gesture.load(folder, on), matches[last], on), matches[last].fps)
        except Exception as error:  # noqa: BLE001 (safetensors and torch raise their own)
            told(f"{which} weights not read ({type(error).__name__}: {error}): not compared, never a stopped training")
            continue
        told(f"{name}: {int(hits[which].sum())} right touches with the {which} weights, which never saw it")
    if not trainings.settle(outputs, NAME, weights, name, checked[name]["rules"], hits, gain > 0, told=told):
        trainings.refuse(weights, signature(found), {"model": gesture.MODEL, "checked": checked})
        told("The gesture model's weights are not replaced: trained without each match, it would not find its touches better than the rules, or clearly worse than them.")
        return False
    about = {"trained": time.strftime("%Y-%m-%d %H:%M"), "matches": signature(found), "epochs": epochs, "base": gesture.ENCODER, "device": on, "checked": checked, "gain": gain}
    if "current" in hits:
        trainings.keep([weights / kept for kept in (gesture.MODEL, trainings.TRAINED)], trainings.previous(outputs, NAME))
    save(model_of(net, readers, heads, len(parted), on), weights, about)
    # The model of before 25 Dec, 345 MB, here and in the ones kept aside.
    for folder in (weights, trainings.previous(outputs, NAME)):
        for old in ("model.safetensors", "config.json"):
            (folder / old).unlink(missing_ok=True)
    (weights / trainings.REFUSED).unlink(missing_ok=True)
    share(1.0)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("match", type=Path, help="A match folder: the model learns from every match beside it whose rallies are all checked")
    parser.add_argument("--epochs", type=int, default=EPOCHS)
    parser.add_argument("--force", action="store_true", help="Train even when the weights already know these matches")
    parser.add_argument("--held", type=Path, help="Keep each match's model trained without it in HELD/MATCH (for benchmarks/corrections)")
    args = parser.parse_args()
    found = sources(args.match) if args.force else due(args.match)
    if len(found) < 2:
        print("Nothing new to learn: the weights know every match checked here, a match they know is not on this machine, or fewer than two are checked.")
        return
    if args.held:
        shutil.rmtree(args.held, ignore_errors=True)
    learn_from(found, files.root(args.match), gesture.weights(args.match), args.epochs, args.held, lambda line: print(line, flush=True))


if __name__ == "__main__":
    main()
