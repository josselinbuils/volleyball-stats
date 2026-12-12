"""The play / no-play model (`playing`) trained on the matches reviewed here: VideoMAE-base fine-tuned on clips labelled by
their checked rallies, written beside the matches (`outputs/learned/play/`) where the backup shares it with the other machines.

    uv run python -m volleyball_stats.play_training outputs/matches/MATCH [--steps 2000] [--force]

"Apprendre de mes réponses" runs it on a match whose every rally is checked (`learn.train_play`), when the checked rallies
of such matches changed since the last training (`due`). The new weights replace the old ones only when the same training
without the newest of these matches places that match's rallies better than the pipeline does with no model (`check`),
as the learned order is kept only when it gains on the rule held out, and not clearly worse than the weights in place
when they never saw that match; the ones of before come back when those in place clearly lose to them there
(`trainings.settle`). It runs on any machine: fast on an NVIDIA card (half an hour),
hours on a Mac or a processor alone. Each match's frames at the model's size are kept in `outputs/cache/play/` (9 to 15 GB
a match, made again when missing: safe to delete).
"""

import argparse
import hashlib
import json
import math
import os
import shutil
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

from volleyball_stats import files, jobs, playing, review_answers, trainings, web

# Its weights are CC BY-NC 4.0.
BASE = "MCG-NJU/videomae-base-finetuned-kinetics"
TRAINED = "trained.json"
CACHE = Path("cache") / "play"
# The frames' format (`playing`'s FPS, WIDTH, HEIGHT, FULL_HEIGHT) of the notes written before they named it (6 Dec).
FORMAT_BEFORE = [8, 448, 224, 252]
ROOT = Path(__file__).resolve().parents[2]
# 2000 steps of 8 clips, half of them play: the recipe measured on two matches (`benchmarks/rallies/README.md`).
STEPS, BATCH, LR = 2000, 8, 5e-5
# Clips at a time off an NVIDIA card, their gradients added up to BATCH: the memory of a Mac. On a card, all of them
# (16 GB); one with less memory halves them each time it runs out, down to one.
SMALL_BATCH = 2
# Play runs from a checked rally's serve to PLAY_AFTER_S after its last player touch (the ball's flight to the floor);
# no play starts DEAD_AFTER_S after it, or at the window's end when later; between them, and EDGE_S around a serve, a
# clip is left out: its label is unsure.
PLAY_AFTER_S, DEAD_AFTER_S, EDGE_S = 0.5, 3.0, 0.25
# Matches whose training the check refused (`check`), kept beside the weights so the same ones are not tried again, and
# the cache's folder of the weights trained to be checked.
REFUSED, HELD = "refused.json", "held"
# The parts of a training's work, measured once on the PC (frames cached, four matches): the frames, the model trained
# without the match held out, its P(play) there, that of the weights in place and of the ones kept aside
# (`trainings.KNOWN`, when they never saw it), the windows with no model (the audio read), the training on all.
PARTS = {"frames": 1, "held": 30, "predict": 3, "current": 3, "previous": 3, "windows": 1, "train": 30}
# Its name in the trainings' history, and the sure clips two weights are told apart by (`trainings.worse`'s block): 10 s
# of them. ponytail: a rally's end misplaced spoils some seconds of clips in a row, counted here as one or two mistakes;
# the clips by rally if 10 s proves too coarse.
NAME, BLOCK = "play", 10 * playing.FPS

Span = tuple[float, float, float]


def spans(match: Path) -> list[Span] | None:
    """Each rally's serve (its start, `web.started`), last player touch and window's end in seconds, from the review's
    page; None unless every rally is checked: an unchecked one would teach play as no play."""
    page, log = web.page_data(match / "review"), review_answers.log_of(match)
    if not review_answers.reviewed(page, log):
        return None
    last: dict[int, float] = {}
    for c in page["contacts"]:
        if c["type"] not in ("floor", "net", "fault", "missed"):
            last[c["rally"]] = max(last.get(c["rally"], 0.0), c["t"])
    return sorted((r["start"], last.get(k, r["start"]), r["end"]) for k, r in enumerate(page["rallies"]))


def labels(found: list[Span], count: int) -> tuple[np.ndarray, np.ndarray]:
    """Each clip start's label (1 play) among `count` frames, and whether it is sure."""
    middle = (np.arange(max(count - playing.T + 1, 0)) + playing.T / 2) / playing.FPS
    label, sure = np.zeros(len(middle), np.int64), np.ones(len(middle), bool)
    for serve, touch, end in found:
        label[(middle >= serve) & (middle <= touch + PLAY_AFTER_S)] = 1
        sure &= (np.abs(middle - serve) > EDGE_S) & ~((middle > touch + PLAY_AFTER_S) & (middle < max(end, touch + DEAD_AFTER_S)))
    return label, sure


def sources(match: Path) -> list[tuple[Path, Path]]:
    """The matches beside `match` (it too) the model can learn from on this machine, each with its video: every rally
    checked, the review's page and the video here."""
    found = []
    for source in sorted(match.parent.glob(f"*/{files.SOURCE}")):
        video = ROOT / json.loads(source.read_text(encoding="utf-8"))["video"]
        if video.exists() and spans(source.parent) is not None:
            found.append((source.parent, video))
    return found


def signature(found: list[tuple[Path, Path]]) -> dict[str, str]:
    """What each match teaches, by name: any change to its checked rallies moves it."""
    return {m.name: hashlib.sha256(json.dumps(spans(m)).encode()).hexdigest()[:16] for m, _ in found}


def trained(folder: Path) -> dict:
    """What the weights of `folder` were trained on (TRAINED), empty without weights."""
    path = folder / TRAINED
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() and playing.stamp(folder) is not None else {}


def due(match: Path) -> list[tuple[Path, Path]]:
    """The matches to train on, none when the weights already know them as they are, or when this machine lacks one
    they were trained on (its video or its review): fewer matches would not replace them."""
    found = sources(match)
    before = trained(playing.weights(match)).get("matches", {})
    now = signature(found)
    return found if found and now != before and set(before) <= set(now) and now != refused(playing.weights(match)) else []


def refused(folder: Path) -> dict[str, str] | None:
    """The matches (`signature`) the check last refused to train the weights of `folder` on."""
    path = folder / REFUSED
    return json.loads(path.read_text(encoding="utf-8"))["matches"] if path.exists() else None


def held_out(found: list[tuple[Path, Path]], folder: Path) -> tuple[Path, Path] | None:
    """The match to check a training on: the last of `found` the weights of `folder` do not know as it is; None under two
    matches, with nothing left to train on without it."""
    if len(found) < 2:
        return None
    before = trained(folder).get("matches", {})
    now = signature(found)
    return ([f for f in found if before.get(f[0].name) != now[f[0].name]] or found)[-1]


def places(windows: list[tuple[int, int]], fps: float, label: np.ndarray, sure: np.ndarray) -> np.ndarray:
    """Whether each sure clip (`labels`) is placed right, in time order: `windows` (frames at `fps`) hold its middle when
    it is play and do not when not."""
    middle = (np.arange(len(label)) + playing.T / 2) / playing.FPS
    inside = np.zeros(len(middle), bool)
    for start, end in windows:
        inside |= (middle >= start / fps) & (middle <= end / fps)
    return (inside == (label == 1))[sure]


def placed(windows: list[tuple[int, int]], fps: float, label: np.ndarray, sure: np.ndarray) -> int:
    """The sure clips placed right (`places`)."""
    return int(places(windows, fps, label, sure).sum())


def no_model(match: Path, video: Path, share: jobs.Share = jobs.quiet) -> tuple[list[tuple[int, int]], float]:
    """The rally windows the pipeline finds in `match` with no play model (`match.rally_windows`), and the video's fps."""
    from volleyball_stats import attribution, decode, rallies
    from volleyball_stats import match as pipeline
    from volleyball_stats.court import Calibration

    fps = decode.fps(video)
    calibration = Calibration.load(ROOT / json.loads((match / files.SOURCE).read_text(encoding="utf-8"))["court"])
    track = rallies.load_track(match / "ball.csv")
    rows = attribution.read_players(match / "players.csv") if (match / "players.csv").exists() else None
    whistles = rallies.whistles(rallies.read_audio(video, len(track) / fps, share))
    net_x = float(calibration.to_image(np.array([[0.0, 0.0]]))[0, 0])
    return pipeline.rally_windows(track, whistles, fps, net_x, calibration, rows and [(r.frame, *r.court) for r in rows])[0], fps


def check(
    found: list[tuple[Path, Path]], held: tuple[Path, Path], outputs: Path, steps: int, on: str, part: Callable[[str], jobs.Share], told=print, known: dict[str, Path] | None = None
) -> tuple[dict, dict[str, np.ndarray]]:
    """The sure clips of `held` the windows place right (`placed`) with a model trained on the other matches of `found`
    (`model`; P(play) moving the pipeline's windows: `playing.moved`, `added`), with the weights of each folder of
    `known` (under its name, left out when they cannot be read) and with none, and their count; then which ones
    (`places`), the trained model's as `new`."""
    folder = outputs / CACHE / HELD
    train([f for f in found if f != held], outputs, steps, on, told, folder, part("held"))
    store = frames(held[1], outputs / CACHE, held[0].name)

    def given(weights: Path, name: str) -> tuple[np.ndarray, np.ndarray]:
        told(f"P(play) on {held[0].name}: {name}")
        starts, p = playing.clips_p(store, weights, on=on, seen=jobs.every(len(store), part(name)), total=len(store))
        return (np.array(starts) + playing.T / 2) / playing.FPS, np.array(p)

    by = {"model": given(folder, "predict")}
    for name, weights in (known or {}).items():
        try:
            by[name] = given(weights, name)
        except Exception as error:  # noqa: BLE001 (transformers and torch raise their own)
            told(f"{name} weights not read ({type(error).__name__}: {error}): not compared, never a stopped training")
    shutil.rmtree(folder, ignore_errors=True)
    windows, fps = no_model(*held, part("windows"))
    label, sure = labels(spans(held[0]), len(store))
    right = {name: places(playing.added(playing.moved(windows, fps, times, p), fps, times, p), fps, label, sure) for name, (times, p) in by.items()}
    checked = {"held": held[0].name, **{name: int(hits.sum()) for name, hits in right.items()}, "none": placed(windows, fps, label, sure), "of": int(sure.sum())}
    return checked, {"new": right.pop("model"), **right}


def frames(video: Path, cache: Path, name: str) -> np.ndarray:
    """The video's frames as the model sees them (`playing.frames`), kept in `cache` and read from it while the video is
    the same and the frames' format too."""
    path, note = cache / f"{name}.u8", cache / f"{name}.json"
    shape = (playing.HEIGHT, playing.WIDTH, 3)
    made = {"size": video.stat().st_size, "time": int(video.stat().st_mtime), "format": [playing.FPS, playing.WIDTH, playing.HEIGHT, playing.FULL_HEIGHT]}
    if path.exists() and note.exists():
        known = {"format": FORMAT_BEFORE, **json.loads(note.read_text(encoding="utf-8"))}
        if {k: known.get(k) for k in made} == made:
            return np.memmap(path, np.uint8, "r", shape=(known["count"], *shape))
    cache.mkdir(parents=True, exist_ok=True)
    count = 0
    with files.replacing(path, "wb") as f:
        for frame in playing.frames(video):
            f.write(frame.tobytes())
            count += 1
    files.write_text(note, json.dumps({**made, "count": count}))
    return np.memmap(path, np.uint8, "r", shape=(count, *shape))


def base(size: tuple[int, int]):
    """BASE, its head made for play or no play, for clips of `size`."""
    from transformers import VideoMAEForVideoClassification

    return VideoMAEForVideoClassification.from_pretrained(BASE, num_labels=2, ignore_mismatched_sizes=True, image_size=list(size))


def train(
    found: list[tuple[Path, Path]], outputs: Path, steps: int = STEPS, on: str | None = None, told=print, folder: Path | None = None, share: jobs.Share = jobs.quiet,
    checked: dict | None = None, aside: Path | None = None,
) -> None:
    """The model fine-tuned on the matches of `found` (folder, video), its weights put in `folder` (`outputs`' learned
    folder by default) once done, with what they were trained on and the `checked` scores, the ones they replace kept
    in `aside` first; the share of its steps done told to `share`."""
    import torch

    on = on or playing.device()
    data = []
    for match, video in found:
        told(f"frames {match.name}")
        store = frames(video, outputs / CACHE, match.name)
        data.append((store, *labels(spans(match), len(store))))
    pools = [[(k, s) for k, (_, label, sure) in enumerate(data) for s in np.flatnonzero(sure & (label == c))] for c in (0, 1)]
    if not pools[0] or not pools[1]:
        raise ValueError("no clip of play or of no play to learn from")
    told(f"training on {on}: {len(pools[1])} clips of play, {len(pools[0])} of no play, {steps} steps")
    size = (playing.HEIGHT, playing.WIDTH)
    model = base(size).to(on)
    mean = torch.tensor([0.485, 0.456, 0.406], device=on).view(1, 1, 3, 1, 1)
    std = torch.tensor([0.229, 0.224, 0.225], device=on).view(1, 1, 3, 1, 1)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.05)
    warm = max(steps // 10, 1)
    schedule = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda i: min(1, (i + 1) / warm) * 0.5 * (1 + math.cos(math.pi * min(1, i / steps))))
    rng = np.random.default_rng(0)
    small = BATCH if on == "cuda" else SMALL_BATCH
    start = time.time()
    model.train()

    def learn(picks: list, flips: np.ndarray, small: int):
        """The gradients of one step's clips added up, `small` at a time; its last part's loss."""
        for a in range(0, BATCH, small):
            part = picks[a : a + small]
            x = torch.from_numpy(np.stack([data[k][0][s : s + playing.T] for k, s in part])).to(on).permute(0, 1, 4, 2, 3).float().div_(255)
            flip = torch.from_numpy(flips[a : a + small]).to(on)
            x[flip] = x[flip].flip(-1)
            y = torch.tensor([int(data[k][1][s]) for k, s in part], device=on)
            with torch.autocast(on, dtype=torch.bfloat16, enabled=on == "cuda"):
                logits = model(pixel_values=((x - mean) / std).contiguous()).logits
            loss = torch.nn.functional.cross_entropy(logits.float(), y, label_smoothing=0.1)
            (loss * len(part) / BATCH).backward()
        return loss

    for step in range(1, steps + 1):
        picks = [pools[c][rng.integers(len(pools[c]))] for c in rng.integers(0, 2, BATCH)]
        flips = rng.random(BATCH) < 0.5
        while True:
            try:
                loss = learn(picks, flips, small)
                break
            except torch.OutOfMemoryError:
                if small == 1:
                    raise
            # Out of the except: its traceback no longer holds the step's tensors.
            optimizer.zero_grad(set_to_none=True)
            if on == "cuda":
                torch.cuda.empty_cache()
            small //= 2
            told(f"short of memory: {small} clips at a time")
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        optimizer.zero_grad(set_to_none=True)
        schedule.step()
        if step % 50 == 0 or step == steps:
            told(f"step {step}/{steps} loss {loss.item():.3f} {time.time() - start:.0f} s")
            share(step / steps)
    made = outputs / CACHE / "weights"
    model.save_pretrained(made)
    folder = folder or outputs / playing.WEIGHTS
    folder.mkdir(parents=True, exist_ok=True)
    if aside:
        trainings.keep([folder / name for name in ("config.json", playing.MODEL, TRAINED)], aside)
    # The weights last: their time says which ones a match's P(play) was made with.
    os.replace(made / "config.json", folder / "config.json")
    os.replace(made / playing.MODEL, folder / playing.MODEL)
    files.write_text(
        folder / TRAINED,
        json.dumps({"trained": time.strftime("%Y-%m-%d %H:%M"), "matches": signature(found), "steps": steps, "base": BASE, "device": on, **({"checked": checked} if checked else {})}, indent=1) + "\n",
    )
    (folder / REFUSED).unlink(missing_ok=True)
    shutil.rmtree(made, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("match", type=Path, help="A match folder: the model learns from every match beside it whose rallies are all checked")
    parser.add_argument("--steps", type=int, default=STEPS)
    parser.add_argument("--force", action="store_true", help="Train even when the weights already know these matches")
    args = parser.parse_args()
    found = sources(args.match) if args.force else due(args.match)
    if not found:
        print("Nothing new to learn: the weights know every match checked here, or a match they know is not on this machine.")
        return
    learn(found, files.root(args.match), playing.weights(args.match), args.steps)


def learn(found: list[tuple[Path, Path]], outputs: Path, weights: Path, steps: int = STEPS) -> bool:
    """The weights in `weights` trained on the matches of `found`, when the check passes (`check`, none under two
    matches) and they do not clearly lose to the ones in place on the match held out (`trainings.settle`, which puts
    the ones of before back when those in place lose to them); else they stay and the matches are written as refused
    (`due` skips them). Whether they were trained."""
    on, held = playing.device(), held_out(found, weights)
    known = trainings.known(outputs, NAME, weights, trained, held[0].name) if held else {}
    part = jobs.parts(jobs.tell, {k: v for k, v in PARTS.items() if k in known or k not in trainings.KNOWN} if held else {k: PARTS[k] for k in ("frames", "train")})
    # The frames of a match gone from this machine (deleted, renamed by an older version): 10-15 GB each.
    for kept in (outputs / CACHE).glob("*") if (outputs / CACHE).is_dir() else ():
        if kept.suffix in (".u8", ".json") and not (outputs / "matches" / kept.stem).is_dir():
            kept.unlink()
    for k, (match, video) in enumerate(found):
        print(f"frames {match.name}", flush=True)
        frames(video, outputs / CACHE, match.name)
        part("frames")((k + 1) / len(found))
    checked = None
    if held:
        checked, right = check(found, held, outputs, steps, on, part, known=known)
        print(
            f"{held[0].name} held out: {checked['model'] / checked['of']:.2%} of its time placed right with a model trained without it, {checked['none'] / checked['of']:.2%} with none"
            + "".join(f", {checked[name] / checked['of']:.2%} with the {name} weights" for name in trainings.KNOWN if name in checked),
            flush=True,
        )
        if not trainings.settle(outputs, NAME, weights, checked["held"], checked["none"], right, checked["model"] > checked["none"], BLOCK, lambda line: print(line, flush=True)):
            weights.mkdir(parents=True, exist_ok=True)
            files.write_text(weights / REFUSED, json.dumps({"matches": signature(found), **checked}, indent=1) + "\n")
            print("The play model's weights are not replaced: trained without it, it would not place that match's rallies better than no model, or clearly worse than them.", flush=True)
            return False
    train(found, outputs, steps, on, folder=weights, share=part("train"), checked=checked, aside=trainings.previous(outputs, NAME) if checked and "current" in checked else None)
    return True


if __name__ == "__main__":
    main()
