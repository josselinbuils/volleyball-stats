"""The touches read from the players' gestures: a video model, V-JEPA 2 as Meta gives it, watches round the ball through the
rallies, and small networks trained on the reviewed matches tell from what it sees where a touch is and which. Others read
that again over the whole rally (`readers`): what comes before and after a touch says which it is, or that there is none. A last
small network reads both with the rules' types and what they see (order, timing, side, the ball's 3D flight), and tells each
contact's type, those that are no touch, and the touches the ball's track shows no contact for (`read`). Measured in
`docs/corrections_log.md`, "The touches read from the video itself (25 Dec)" and "The whole rally read at once (25 Dec)".

Without the weights the stage does not run and the types are the rules'. The weights sit beside the matches
(`outputs/learned/gesture/`, shared by the backup as the play model's) and are trained on the matches whose every rally is
checked (`gesture_training`). What the video model sees is kept in `outputs/cache/gesture/` (about 200 MB a match, made
again when missing: safe to delete), so a run again only watches the moments it moved.
"""

import errno
import json
import math
import os
import shutil
import zlib
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import NamedTuple

import numpy as np

from volleyball_stats import actions, contacts, decode, files, jobs, rallies, ranker
from volleyball_stats.playing import device

FILE = "gesture.json"
WEIGHTS = Path("learned") / "gesture"
MODEL = "touches.safetensors"
# Weights to use instead, for a benchmark's copy of a match: a folder, or one holding a folder by match name (the weights
# trained without it, `gesture_training --held`).
OVERRIDE = "GESTURE_WEIGHTS"
CACHE = Path("cache") / "gesture"
# What is kept for a match is made again whole past this many times what is asked, and not at all with less than SPARE bytes left
# on the disk after it.
STALE, SPARE = 2, 5e8
# The video model (Meta, MIT), never trained here, and the main axes of what it sees (`benchmarks/actions/gesture_basis.py`).
ENCODER, REVISION = "facebook/vjepa2-vitl-fpc16-256-ssv2", "4aa02df83918538fc21cfaf576382fa20e489a80"
BASIS = Path(__file__).with_name("gesture_basis.npz")
LABELS = ("serve", "pass", "dig", "set", "attack", "block", "relance", "floor", "net", "none")
NONE = LABELS.index("none")
# The kinds nobody touches: never added.
NO_TOUCH = ("floor", "net")
# A view: FRAMES frames STEP_S apart (from 7 before its moment to 8 after) of a square round the ball, read at SIZE pixels; one
# every EVERY steps over the rallies and PAD_S either side.
FRAMES, STEP_S, SIZE, EVERY, PAD_S = 16, 0.06, 256, 4, 1.5
# The square's side against the height of the NEAREST players', in pixels of the video, and how much lower than the ball it is centred.
WIDE, SMALLEST, LARGEST, LOWER, NEAREST = 2.1, 420, 1000, 0.18, 4
# What is kept of a view: at each of TIMES (two frames each), 2 x 2 places of the whole and 3 x 3 round the ball (a square of
# AROUND of the view each way), on AXES axes.
TIMES, PLACES, AROUND, AXES = FRAMES // 2, 4 + 9, 0.17, 128
VIEW = (TIMES, PLACES, AXES)
NBYTES = int(np.prod(VIEW)) * 2
BATCH = 8
# The moments a view tells of (its times nearest its middle), two steps apart: each moment is told by two views.
MOMENTS = (2, 3, 4, 5)
# The networks trained together, each from its own draw, and their size: queries reading the view, heads, width.
MEMBERS, QUERIES, SPLIT, WIDTH = 3, 4, 4, 256
# The networks reading the whole rally, as many: their width, and how far apart (in moments, 0.12 s) the REACH moments each of their
# layers compares are, 3.6 s either side in all.
DEEP, REACH, APART = 64, 5, (1, 2, 4, 8)
# Moments further apart than this are two rallies'. A contact is a moment's within CLOSE_S of it.
GAP_S, CLOSE_S = 0.2, 0.13
# The heads read each contact with as many before it and after it.
BESIDE = 2
# Heads averaged, each from its own seed.
HEADS = 5
# Moments under PEAK are no touch; two touches are over APART_S apart, and one is a contact's within SAME_S of it.
PEAK, APART_S, SAME_S = 0.25, 0.2, 0.24
# A rally goes on to a touch found this long after its end at most.
LATE_S = 1.5
# A contact, or a touch without one, is no touch from this share of "none" on: over even, where no more real touches are left out than before
# the readers (adding one takes the owner 22 s, removing one 13 s).
SURE = 0.6
# The same for one the video alone shows after its rally's end, where two in three were none (41 of 64, 26 Dec).
LATE_SURE = 0.5
SIDES = {"left": 0, "right": 1}
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)


def weights(match: Path) -> Path:
    """The model's folder for the match folder `match`."""
    given = os.environ.get(OVERRIDE)
    if given:
        return Path(given) / match.name if (Path(given) / match.name / MODEL).exists() else Path(given)
    return files.root(match) / WEIGHTS


def stamp(folder: Path) -> int | None:
    """Which weights `folder` holds (their file's time, kept by the copies between machines), None without any."""
    path = folder / MODEL
    return int(path.stat().st_mtime) if path.exists() else None


def wanted(video: Path, match: Path) -> bool:
    """Whether the stage runs on `video`: the weights are here and it is the camera's footage they were trained on (as the
    learned order's, `ranker.MIN_HEIGHT`)."""
    return stamp(weights(match)) is not None and decode.size(video)[1] >= ranker.MIN_HEIGHT


def boxes_near(rows: Sequence, frames: set[int]) -> dict[int, dict[int, tuple]]:
    """The players' boxes (by track) at `frames` and the frames either side, from players.csv's rows."""
    wanted_frames = {f + d for f in frames for d in (-1, 0, 1)}
    out: dict[int, dict[int, tuple]] = {}
    for r in rows:
        if r.frame in wanted_frames:
            out.setdefault(r.frame, {})[r.track] = r.box
    return out


class Views(NamedTuple):
    """What is watched of a match: each view's middle frame, its square (x1, y1, x2, y2: the video's pixels) and the ball in it at
    each of TIMES (0 to 1), the frames between two of a view's."""

    middles: np.ndarray
    squares: np.ndarray
    balls: np.ndarray
    step: int

    def frames(self, k: int, last: int) -> list[int]:
        return [min(max(int(self.middles[k]) + self.step * (i - 7), 0), last) for i in range(FRAMES)]


def views(windows: Sequence[tuple[int, int]], ball: np.ndarray, rows: Sequence, fps: float, size: tuple[int, int]) -> Views:
    """The views over the rallies `windows`: round the ball (`ball`, x and y by frame, a straight line where it is not
    seen), as wide as the players near it."""
    step, count = max(1, round(STEP_S * fps)), len(ball)
    seen = np.flatnonzero(~np.isnan(ball[:, 0]))
    if not len(seen) or not len(windows):
        return Views(np.zeros(0, int), np.zeros((0, 4), int), np.zeros((0, TIMES, 2), np.float32), step)
    path = np.column_stack([np.interp(np.arange(count), seen, ball[seen, k]) for k in (0, 1)])
    # On the video's own grid: a rally that starts a little sooner keeps the same views.
    pad, every = round(PAD_S * fps), EVERY * step
    middles = np.unique(np.concatenate([np.arange(-(-max(start - pad, 0) // every) * every, min(end + pad, count - 1) + 1, every) for start, end in windows]))
    players = boxes_near(rows, set(middles.tolist()))
    width, height = size
    squares = np.zeros((len(middles), 4), int)
    for k, frame in enumerate(middles):
        x, y = path[frame]
        near = sorted(players.get(int(frame), {}).values(), key=lambda b: abs((b[0] + b[2]) / 2 - x))[:NEAREST]
        tall = float(np.median([b[3] - b[1] for b in near])) if near else SMALLEST / WIDE
        side = int(min(LARGEST, max(SMALLEST, WIDE * tall), width, height))
        middle = min(y + LOWER * side, max(b[3] for b in near) + 0.05 * side if near else height)
        x0, y0 = int(min(max(x - side / 2, 0), width - side)), int(min(max(middle - side / 2, 0), height - side))
        squares[k] = x0, y0, x0 + side, y0 + side
    at = np.clip(middles[:, None] + step * (np.arange(FRAMES) - 7), 0, count - 1)
    inside = (path[at].reshape(len(middles), TIMES, 2, 2).mean(2) - squares[:, None, :2]) / (squares[:, 2] - squares[:, 0])[:, None, None]
    return Views(middles, squares, inside.astype(np.float32), step)


def moments(seen: Views) -> tuple[np.ndarray, np.ndarray]:
    """Each view's MOMENTS as numbers on the match's own grid, two steps apart, and each number's frame."""
    numbers = seen.middles[:, None] // (2 * seen.step) + np.array(MOMENTS) - 3
    return numbers, seen.step * (2 * numbers - 0.5)


def key(seen: Views, k: int) -> str:
    return "{}:{}:{}:{}:{:08x}".format(seen.middles[k], *seen.squares[k][:3], zlib.crc32(seen.balls[k].tobytes()))


def watcher() -> str:
    """What makes the views as they are kept: the video model and the axes (BASIS)."""
    return f"{REVISION}-{zlib.crc32(BASIS.read_bytes()):08x}"


def known(video: Path, folder: Path) -> dict[str, int]:
    """The views `watched` kept in `folder` for `video`, each key's row: none once the video changed (another size or
    time), when another model or other axes made them (`watcher`), or its data file is lost or cut short (they are watched again, never read empty)."""
    index = files.read_json(folder / "views.json", {})
    stat = video.stat()
    if (index.get("size"), index.get("time"), index.get("by")) != (stat.st_size, int(stat.st_mtime), watcher()):
        return {}
    keys, data = index.get("keys", {}), folder / "views.f16"
    return {} if keys and (not data.exists() or data.stat().st_size < len(keys) * NBYTES) else keys


def watched(video: Path, seen: Views, folder: Path, on: str, share: jobs.Share = jobs.quiet) -> tuple[np.ndarray, list[int]]:
    """What the video model sees of each view (a memmap, VIEW a row) kept in `folder`, and each view's row in it, the missing
    ones watched first (the share of their frames read told to `share`). Kept while the video is the same; written in full
    before the index names them."""
    index, data = folder / "views.json", folder / "views.f16"
    keys = known(video, folder)
    asked = [key(seen, k) for k in range(len(seen.middles))]
    if len(keys) > STALE * len(asked):
        keys = {}
    missing = [k for k, name in enumerate(asked) if name not in keys]
    if missing:
        folder.mkdir(parents=True, exist_ok=True)
        # Written through the memory, a full disk would end the run without a word.
        if shutil.disk_usage(folder).free < len(missing) * NBYTES + SPARE:
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        if not keys:
            # Its rows are written over: one stopped midway must not leave the index naming them.
            index.unlink(missing_ok=True)
        with open(data, "r+b" if data.exists() else "wb") as f:
            f.truncate((len(keys) + len(missing)) * NBYTES)
        store = np.memmap(data, np.float16, "r+", shape=(len(keys) + len(missing), *VIEW))
        rows = {k: len(keys) + n for n, k in enumerate(missing)}
        look = eye(on)
        for part, clips in cut(video, seen, missing, share):
            store[[rows[k] for k in part]] = look(clips, seen.balls[part])
        store.flush()
        del store
        keys = {**keys, **{asked[k]: row for k, row in rows.items()}}
        stat = video.stat()
        files.write_text(index, json.dumps({"size": stat.st_size, "time": int(stat.st_mtime), "by": watcher(), "keys": keys}))
        # The clips the model of before read, 5 to 7 GB a match.
        for old in ("clips.u8", "index.json"):
            (folder / old).unlink(missing_ok=True)
    share(1.0)
    store = np.memmap(data, np.float16, "r", shape=(len(keys), *VIEW)) if keys else np.zeros((0, *VIEW), np.float16)
    return store, [keys[name] for name in asked]


def cut(video: Path, seen: Views, wanted: Sequence[int], share: jobs.Share = jobs.quiet) -> Iterator[tuple[list[int], np.ndarray]]:
    """The frames of the views `wanted`, BATCH views at a time: their numbers, and (view, FRAMES, SIZE, SIZE, BGR)."""
    import cv2

    last = max(int(seen.middles.max()) + (FRAMES - 8) * seen.step, 0)
    need: dict[int, list[tuple[int, int]]] = {}
    squares: dict[int, list[decode.Box]] = {}
    for k in wanted:
        for slot, frame in enumerate(seen.frames(k, last)):
            need.setdefault(frame, []).append((k, slot))
            squares.setdefault(frame, []).append(tuple(int(v) for v in seen.squares[k]))
    # Past the video's end the frames stay black.
    left = {k: FRAMES for k in wanted}
    clips: dict[int, np.ndarray] = {}
    ready: list[int] = []
    told = jobs.every(len(need), share)
    for n, (frame, parts) in enumerate(decode.crops(video, squares, lambda part: cv2.resize(part, (SIZE, SIZE), interpolation=cv2.INTER_AREA))):
        for (k, slot), part in zip(need[frame], parts):
            clips.setdefault(k, np.zeros((FRAMES, SIZE, SIZE, 3), np.uint8))[slot] = part
            left[k] -= 1
            if not left[k]:
                ready.append(k)
        while len(ready) >= BATCH:
            yield ready[:BATCH], np.stack([clips.pop(k) for k in ready[:BATCH]])
            ready = ready[BATCH:]
        told(n)
    ready += [k for k in wanted if left[k]]
    for s in range(0, len(ready), BATCH):
        yield ready[s : s + BATCH], np.stack([clips.pop(k, np.zeros((FRAMES, SIZE, SIZE, 3), np.uint8)) for k in ready[s : s + BATCH]])


def eye(on: str, whole: bool = False) -> Callable[[np.ndarray, np.ndarray], np.ndarray]:
    """The video model: what it sees (VIEW a view) of clips (`cut`), the ball's places in them given; on all its own axes with
    `whole` (what the main ones are found from)."""
    import torch
    import torch.nn.functional as F
    from torchvision.ops import roi_align
    from transformers import VJEPA2Model
    from transformers.utils import logging

    from volleyball_stats import ball

    logging.set_verbosity_error()
    logging.disable_progress_bar()
    half = ball.halves(on)
    net = VJEPA2Model.from_pretrained(ENCODER, revision=REVISION, dtype=torch.float16 if half else torch.float32, attn_implementation="sdpa").encoder.to(on).eval()
    deep, grid = net.config.hidden_size, SIZE // net.config.patch_size
    # The pooling on the processor on a Mac, whose card lacks a part of it.
    work = "cpu" if on == "mps" else on
    basis = np.load(BASIS)
    middle, axes = (torch.from_numpy(basis[name].astype(np.float32)).to(work) for name in ("middle", "axes"))
    mean, std = (torch.tensor(v, device=on).view(1, 1, 3, 1, 1) for v in (MEAN, STD))

    @torch.inference_mode()
    def look(clips: np.ndarray, balls: np.ndarray) -> np.ndarray:
        count = len(clips)
        x = (torch.from_numpy(clips).to(on).permute(0, 1, 4, 2, 3).flip(2).float() / 255 - mean) / std
        z = net(pixel_values_videos=x.half() if half else x).last_hidden_state.float().to(work)
        z = z.reshape(count * TIMES, grid, grid, deep).permute(0, 3, 1, 2)
        at = torch.from_numpy(balls).to(work).reshape(-1, 2)
        boxes = torch.cat([torch.arange(len(at), device=work)[:, None].float(), torch.cat([at - AROUND, at + AROUND], 1).clamp(-0.5, 1.5) * grid], 1)
        found = torch.cat([F.adaptive_avg_pool2d(z, 2).flatten(2), roi_align(z, boxes, (3, 3), sampling_ratio=2, aligned=True).flatten(2)], 2).permute(0, 2, 1)
        found = F.layer_norm(found, (deep,))
        return (found if whole else (found - middle) @ axes).reshape(count, TIMES, PLACES, -1).half().cpu().numpy()

    return look


def networks(count: int):
    """`count` small networks in one, each reading its own views (count, view, TIMES * PLACES, AXES) for what is at each of
    MOMENTS: (count, view, MOMENTS, LABELS) before their softmax."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    def drawn(*shape: int, by: float) -> nn.Parameter:
        return nn.Parameter(torch.randn(count, *shape) * by)

    def spread(a: int, b: int) -> nn.Parameter:
        return nn.Parameter((torch.rand(count, a, b) * 2 - 1) / math.sqrt(a))

    def zeros(*shape: int) -> nn.Parameter:
        return nn.Parameter(torch.zeros(count, *shape))

    class Networks(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.enter, self.enter_0, self.place = spread(AXES, WIDTH), zeros(1, WIDTH), zeros(TIMES * PLACES, WIDTH)
            self.asks, self.keys, self.values, self.out = drawn(QUERIES, WIDTH, by=0.02), spread(WIDTH, WIDTH), spread(WIDTH, WIDTH), spread(WIDTH, WIDTH)
            self.mix, self.mix_0, self.mixed = spread(WIDTH, WIDTH), zeros(1, WIDTH), spread(WIDTH, WIDTH)
            self.tell, self.tell_0 = spread(WIDTH * QUERIES, len(MOMENTS) * len(LABELS)), zeros(1, len(MOMENTS) * len(LABELS))

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            views, held = x.shape[1], 0.3
            split = lambda v: v.reshape(count, -1, v.shape[-2], SPLIT, WIDTH // SPLIT).transpose(2, 3)  # noqa: E731
            h = F.dropout(x @ self.enter[:, None] + self.enter_0[:, None], held, self.training) + self.place[:, None]
            asks = split(self.asks[:, None].expand(count, views, QUERIES, WIDTH))
            read = F.scaled_dot_product_attention(
                asks.flatten(0, 1), split(h @ self.keys[:, None]).flatten(0, 1), split(h @ self.values[:, None]).flatten(0, 1), dropout_p=0.1 if self.training else 0.0
            )
            z = read.transpose(1, 2).reshape(count, views, QUERIES, WIDTH) @ self.out[:, None]
            z = z + F.dropout(F.gelu(F.layer_norm(z, (WIDTH,)) @ self.mix[:, None] + self.mix_0[:, None]) @ self.mixed[:, None], held, self.training)
            return (F.dropout(z.flatten(2), held, self.training) @ self.tell + self.tell_0).reshape(count, views, len(MOMENTS), len(LABELS))

    return Networks()


def readers(count: int):
    """`count` small networks in one, each reading its own rallies (count, rally, moment, CURVE) for what is at each moment, knowing
    what comes before and after: (count, rally, moment, LABELS) before their softmax. `there` (count, rally, moment) tells the moments of a rally from
    those filling up the shorter ones."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    def spread(a: int, b: int) -> nn.Parameter:
        return nn.Parameter((torch.rand(count, a, b) * 2 - 1) / math.sqrt(a))

    def zeros(width: int) -> nn.Parameter:
        return nn.Parameter(torch.zeros(count, 1, width))

    class Readers(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.enter, self.enter_0 = spread(CURVE, DEEP), zeros(DEEP)
            self.look, self.look_0 = nn.ParameterList(spread(REACH * DEEP, 2 * DEEP) for _ in APART), nn.ParameterList(zeros(2 * DEEP) for _ in APART)
            self.keep, self.keep_0 = nn.ParameterList(spread(DEEP, DEEP) for _ in APART), nn.ParameterList(zeros(DEEP) for _ in APART)
            self.tell, self.tell_0 = spread(DEEP, len(LABELS)), zeros(len(LABELS))

        def forward(self, x: torch.Tensor, there: torch.Tensor) -> torch.Tensor:
            long, there, held = x.shape[2], there[..., None].to(x.dtype), 0.2
            by = lambda v, a, a_0: v @ a[:, None] + a_0[:, None]  # noqa: E731
            z = F.dropout(F.gelu(by(x, self.enter, self.enter_0)), held, self.training) * there
            for apart, look, look_0, keep, keep_0 in zip(APART, self.look, self.look_0, self.keep, self.keep_0):
                side = apart * (REACH // 2)
                wide = F.pad(F.layer_norm(z, (DEEP,)) * there, (0, 0, side, side))
                seen, how = by(torch.cat([wide[:, :, k * apart : k * apart + long] for k in range(REACH)], 3), look, look_0).chunk(2, 3)
                z = (z + F.dropout(by(torch.tanh(seen) * torch.sigmoid(how), keep, keep_0), held, self.training)) * there
            return by(F.dropout(z, 0.3, self.training), self.tell, self.tell_0)

    return Readers()


def heads(count: int, width: int):
    """`count` small networks in one, each reading its own rows (count, row, `width`) for their type (`LABELS`)."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    class Heads(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            first, last = math.sqrt(width), 8.0
            self.a, self.a_0 = nn.Parameter((torch.rand(count, width, 64) * 2 - 1) / first), nn.Parameter((torch.rand(count, 1, 64) * 2 - 1) / first)
            self.b, self.b_0 = nn.Parameter((torch.rand(count, 64, len(LABELS)) * 2 - 1) / last), nn.Parameter((torch.rand(count, 1, len(LABELS)) * 2 - 1) / last)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            x = F.gelu(F.dropout(x, 0.1, self.training) @ self.a + self.a_0)
            return F.dropout(x, 0.2, self.training) @ self.b + self.b_0

    return Heads()


class Model(NamedTuple):
    """The networks of each step; `readers` None in the weights of before they were (25 Dec), whose heads do without."""

    networks: object
    readers: object
    heads: object


def load(folder: Path, on: str) -> Model:
    from safetensors.torch import load_file

    held = load_file(str(folder / MODEL))
    model = Model(networks(MEMBERS), readers(MEMBERS) if "readers.enter" in held else None, heads(HEADS, held["heads.a"].shape[1]))
    for name, part in zip(Model._fields, model):
        if part is not None:
            part.load_state_dict({k.removeprefix(f"{name}."): v for k, v in held.items() if k.startswith(f"{name}.")})
            part.to(on).eval()
    return model


class Told(NamedTuple):
    """What the networks tell of a match: the moments' frames, in order, and at each the share of each of LABELS."""

    frames: np.ndarray
    shares: np.ndarray


def told_by(net, store: np.ndarray, at: Sequence[int], seen: Views, on: str, share: jobs.Share = jobs.quiet, batch: int = 256) -> Told:
    """What `net` tells of each moment, over its networks and the views that show it."""
    import torch

    numbers, frames = moments(seen)
    if not len(at):
        return Told(np.zeros(0), np.zeros((0, len(LABELS)), np.float32))
    count, found = len(net.enter), []
    told = jobs.every(len(at), share)
    with torch.inference_mode():
        for s in range(0, len(at), batch):
            x = torch.from_numpy(np.asarray(store[at[s : s + batch]])).to(on).float().reshape(1, -1, TIMES * PLACES, AXES)
            found.append(net(x.expand(count, -1, -1, -1)).softmax(3).mean(0).cpu().numpy())
            told(min(s + batch, len(at)) - 1)
    order, row = np.unique(numbers.ravel(), return_inverse=True)
    shares = np.zeros((len(order), len(LABELS)), np.float32)
    np.add.at(shares, row.ravel(), np.concatenate(found).reshape(-1, len(LABELS)))
    when = np.zeros(len(order))
    when[row.ravel()] = frames.ravel()
    return Told(when, shares / np.bincount(row.ravel())[:, None])


def curve(told: Told, rows: list[dict], fps: float) -> np.ndarray:
    """What the readers read at each moment, CURVE columns: what the networks tell there, and the contact by it (how far from it, its
    side, its rules' type), but those the video alone shows."""
    out = np.zeros((len(told.frames), CURVE), np.float32)
    out[:, : len(LABELS)] = np.log(told.shares + 1e-3) / 3
    for t in rows if len(told.frames) else ():
        k = int(np.argmin(np.abs(told.frames - t["frame"])))
        off = t["frame"] - told.frames[k]
        if t["new"] or abs(off) > CLOSE_S * fps:
            continue
        out[k, len(LABELS) :] = [1, off / fps / 0.06, t["side"] == "left", t["side"] == "right", *(t["rules"] == kind for kind in LABELS[:NONE])]
    return out


def stretches(frames: np.ndarray, fps: float) -> list[tuple[int, int]]:
    """The moments of each rally, first and one past the last."""
    cuts = (np.flatnonzero(np.diff(frames) > GAP_S * fps) + 1).tolist()
    return [(a, b) for a, b in zip([0, *cuts], [*cuts, len(frames)]) if b > a]


def told_again(net, told: Told, rows: list[dict], fps: float, on: str) -> Told:
    """`told` read again over each whole rally by `net` (`readers`), averaged over its networks."""
    import torch

    seen, out = curve(told, rows, fps), np.zeros_like(told.shares)
    count = len(net.enter)
    with torch.inference_mode():
        for a, b in stretches(told.frames, fps):
            x = torch.from_numpy(seen[a:b]).to(on).expand(count, 1, -1, -1)
            out[a:b] = net(x, torch.ones(count, 1, b - a, dtype=torch.bool, device=on)).softmax(3).mean(0)[0].cpu().numpy()
    return Told(told.frames, out)


def peaks(told: Told, fps: float) -> list[int]:
    """The moments that may be touches, the likeliest first of those within APART_S."""
    touch = 1 - told.shares[:, NONE]
    kept: list[int] = []
    for k in np.argsort(-touch, kind="stable"):
        if touch[k] < PEAK:
            break
        if all(abs(told.frames[k] - told.frames[j]) > APART_S * fps for j in kept):
            kept.append(int(k))
    return sorted(kept)


def reaching(windows: Sequence[tuple[int, int]], fps: float) -> list[tuple[int, int]]:
    """The rallies with LATE_S after each, short of the next one: where a touch may be missing."""
    late, lead = round(LATE_S * fps), round(actions.LEAD_S * fps)
    after = [start - lead - 1 for start, _ in windows[1:]] + [math.inf]
    return [(start, max(end, int(min(end + late, stop)))) for (start, end), stop in zip(windows, after)]


def after(rows: Sequence[dict], windows: Sequence[tuple[int, int]], fps: float) -> list[bool]:
    """Whether each contact of `rows` is one the video alone shows after the end of its rally (`reaching`)."""
    lead = round(actions.LEAD_S * fps)
    return [bool(t.get("new")) and rallies.rally_of(t["frame"], windows, lead) is None for t in rows]


def carried(windows: Sequence[tuple[int, int]], frames: Sequence[int], fps: float) -> list[tuple[int, int]]:
    """The rallies, each up to the last of the touches found after its end (`reaching`)."""
    return [(start, max([end, *(f for f in frames if end < f <= reach)])) for (start, end), (_, reach) in zip(windows, reaching(windows, fps))]


def added(told: Told, typed: Sequence[actions.Typed], windows: Sequence[tuple[int, int]], ball: np.ndarray, calibration, fps: float) -> list[actions.Typed]:
    """The touches that may be missing from `typed`: the moments (`peaks`) with no contact within SAME_S, in the `windows`, at the ball."""
    frames, lead = np.array([t[0] for t in typed]), round(actions.LEAD_S * fps)
    path = contacts.interpolate(ball)
    seen = np.flatnonzero(~np.isnan(path[:, 0]))
    out = []
    for k in peaks(told, fps):
        frame = max(0, round(told.frames[k]))
        if (len(frames) and np.abs(frames - frame).min() <= SAME_S * fps) or rallies.rally_of(frame, windows, lead) is None or not len(seen):
            continue
        x, y = path[frame if frame < len(path) and not np.isnan(path[frame, 0]) else seen[np.argmin(np.abs(seen - frame))]]
        left = calibration.to_court(np.array([[x, y]], float))[0][0] < 0
        out.append((frame, int(x), int(y), LABELS[int(told.shares[k, :NONE].argmax())], "left" if left else "right"))
    return out


def table(
    typed: Sequence[actions.Typed], touchers: Sequence[int | None], windows: Sequence[tuple[int, int]], fps: float, calibration, places: dict, new: Sequence[bool] = ()
) -> list[dict]:
    """Each contact with what the heads read beside the video (its rules' type, its rally's other contacts, the ball's 3D
    place and flight to the next); `new` tells those the video alone shows (`added`)."""
    lead = round(actions.LEAD_S * fps)
    rows = []
    for k, ((frame, x, y, kind, side), track) in enumerate(zip(typed, touchers)):
        rally = rallies.rally_of(frame, windows, lead)
        rows.append({"frame": int(frame), "x": int(x), "y": int(y), "rules": kind, "side": side, "track": track, "rally": -1 - len(rows) if rally is None else rally, "new": bool(new[k]) if len(new) else False})
    by_rally: dict[int, list[dict]] = {}
    for t in rows:
        by_rally.setdefault(t["rally"], []).append(t)
    for group in by_rally.values():
        group.sort(key=lambda t: t["frame"])
        for k, t in enumerate(group):
            prev, nxt = group[k - 1] if k else None, group[k + 1] if k + 1 < len(group) else None
            t["index"], t["count"] = k, len(group)
            t["prev_s"] = (t["frame"] - prev["frame"]) / fps if prev else -1.0
            t["next_s"] = (nxt["frame"] - t["frame"]) / fps if nxt else -1.0
            t["prev_type"], t["next_type"] = (prev["rules"] if prev else "start"), (nxt["rules"] if nxt else "end")
            t["prev_side"], t["next_side"] = (prev["side"] if prev else ""), (nxt["side"] if nxt else "")
            n = 0
            for u in reversed(group[: k + 1]):
                if u["side"] != t["side"]:
                    break
                n += u["rules"] not in ("floor", "block", "net")
            t["side_run"] = n
            cx, cy = calibration.to_court(np.array([[t["x"], t["y"]]], float))[0]
            t["court_x"], t["court_y"] = float(cx), float(cy)
            p, q = places.get(t["frame"]), places.get(nxt["frame"]) if nxt else None
            t["place"] = None if p is None else [float(v) for v in p]
            t["rise"] = t["speed"] = None
            if p is not None and q is not None and t["next_s"] > 0:
                s = t["next_s"]
                t["rise"] = float((q[2] - p[2] + 9.81 * s * s / 2) / s)
                t["speed"] = float(np.hypot(*(np.asarray(q[:2]) - np.asarray(p[:2]))) / s)
    return rows


def onehot(names: list[str], vocab: Sequence[str]) -> np.ndarray:
    out = np.zeros((len(names), len(vocab)), np.float32)
    for i, n in enumerate(names):
        if n in vocab:
            out[i, list(vocab).index(n)] = 1
    return out


def tabular(rows: list[dict]) -> np.ndarray:
    """What the heads read beside the video, a row a contact (`table`)."""
    types = LABELS[:NONE]
    cols = [onehot([t["rules"] for t in rows], types), onehot([t["prev_type"] for t in rows], ("start", *types)), onehot([t["next_type"] for t in rows], ("end", *types))]
    num = []
    for t in rows:
        p = t["place"]
        num.append([
            min(t["side_run"], 4) / 4, min(t["index"], 8) / 8, t["index"] == t["count"] - 1, min(t["prev_s"], 4) / 2 if t["prev_s"] >= 0 else -1,
            min(t["next_s"], 4) / 2 if t["next_s"] >= 0 else -1, t["prev_side"] == t["side"] if t["prev_s"] >= 0 else 0, t["next_side"] == t["side"] if t["next_s"] >= 0 else 0,
            SIDES.get(t["side"], 0), abs(t["court_x"]) / 9, t["court_y"] / 5, p is not None, (p[2] / 3 if p else 0), (t["rise"] / 8 if t["rise"] is not None else 0), t["rise"] is not None,
            (t["speed"] / 15 if t["speed"] is not None else 0), t.get("new", False),
        ])  # fmt: skip
    return np.concatenate([*cols, np.array(num, np.float32).reshape(len(rows), 16)], 1).astype(np.float32)


# What the match's FILE keeps of each contact.
KEPT = ("frame", "x", "y", "rules", "side", "track", "new", "type", "none")
# The columns the heads read: the video's (`shown`), then `tabular`'s; with the readers, what they tell too, and what both tell of the
# contacts beside it (`beside`).
SHOWN = len(LABELS) + 4
READ = SHOWN + 3 * NONE + 2 + 16
WHOLE = READ + SHOWN + 2 * 2 * BESIDE * (len(LABELS) + 3)
# What the readers read of a moment (`curve`).
CURVE = len(LABELS) + 4 + NONE


def shown(told: Told, rows: list[dict], fps: float) -> np.ndarray:
    """What the networks tell at each contact, a row each: the shares of the moment nearest, how sure a touch is at the two
    moments either side."""
    out = np.zeros((len(rows), SHOWN), np.float32)
    out[:, : len(LABELS)] = np.log(0.05)
    touch = 1 - told.shares[:, NONE]
    for row, t in zip(out, rows):
        if not len(told.frames):
            break
        k = int(np.argmin(np.abs(told.frames - t["frame"])))
        if abs(told.frames[k] - t["frame"]) <= 0.14 * fps:
            row[: len(LABELS)] = np.log(told.shares[k] + 1e-3)
            row[len(LABELS) :] = touch[np.clip([k - 2, k - 1, k + 1, k + 2], 0, len(touch) - 1)]
    return out


def beside(shares: np.ndarray, rows: list[dict], fps: float) -> np.ndarray:
    """What is told (`shares`, a row a contact) of the BESIDE contacts before each and after it in its rally: with how long between them,
    whether there is one, on the same side."""
    count = len(rows)
    frames, whose = np.array([t["frame"] for t in rows]), np.array([t["rally"] for t in rows])
    side = np.array([SIDES.get(t["side"], -1) for t in rows])
    out = []
    for d in (*range(-BESIDE, 0), *range(1, BESIDE + 1)):
        j = np.arange(count) + d
        there = (j >= 0) & (j < count)
        j = j.clip(0, count - 1)
        there &= whose[j] == whose
        out += [np.where(there[:, None], shares[j], 0), np.where(there, np.abs(frames[j] - frames) / fps, 4)[:, None].clip(0, 4) / 2, there[:, None], (there & (side[j] == side))[:, None]]
    return np.concatenate(out, 1).astype(np.float32)


def columns(told: Told, rows: list[dict], fps: float, again: Told | None = None) -> np.ndarray:
    """What the heads read of each contact: READ columns, WHOLE of them with what the readers tell (`told_again`)."""
    if not rows:
        return np.zeros((0, WHOLE if again else READ), np.float32)
    seen = shown(told, rows, fps)
    out = [seen, tabular(rows)]
    if again:
        whole = shown(again, rows, fps)
        out += [whole, *(beside(np.exp(v[:, : len(LABELS)]), rows, fps) for v in (seen, whole))]
    return np.concatenate(out, 1)


def judged(net, x: np.ndarray, on: str) -> np.ndarray:
    """The heads' share of each of LABELS for the rows `x` (`columns`), averaged over them."""
    import torch

    with torch.inference_mode():
        return net(torch.from_numpy(x).to(on)[None].expand(len(net.a), -1, -1)).softmax(2).mean(0).cpu().numpy()


def kinds(shares: np.ndarray, rows: list[dict]) -> list[str | None]:
    """Each contact's type, None for one that is no touch: the likeliest ("none" left out), the rules' own for a type they alone
    give. A ball on the floor or in the net is never added."""
    out: list[str | None] = []
    for p, t in zip(shares, rows):
        kind = LABELS[int(p[:NONE].argmax())] if t["rules"] in LABELS[:NONE] else t["rules"]
        out.append(None if p[NONE] > SURE or (t.get("new") and kind in NO_TOUCH) else kind)
    return out


class Contacts(NamedTuple):
    """The contacts as the heads read them: in time order, where each comes from in the given ones (None for one the video
    alone shows)."""

    typed: list[actions.Typed]
    touchers: list[int | None]
    source: list[int | None]


def joined(typed: Sequence[actions.Typed], touchers: Sequence[int | None], new: Sequence[actions.Typed]) -> Contacts:
    every = sorted([(t, track, k) for k, (t, track) in enumerate(zip(typed, touchers))] + [(t, None, None) for t in new], key=lambda e: e[0][0])
    return Contacts(*([list(v) for v in zip(*every)] if every else ([], [], [])))


def by_rules(match: Path, typed: Sequence[actions.Typed], touchers: Sequence[int | None], again: bool = False) -> None:
    """Where the model does not run, the contacts it would be given kept with the rules' types: its first training learns from
    them (`gesture_training.contacts`), actions.csv holding what the later steps made of these types. `again`: it could not
    for now (`passing`), the match waits for another run (`unread`)."""
    found = [{"frame": f, "x": x, "y": y, "rules": kind, "side": side, "track": track, "type": kind} for (f, x, y, kind, side), track in zip(typed, touchers)]
    files.write_text(match / FILE, json.dumps({"weights": None, "contacts": found, **({"again": True} if again else {})}))


def passing(error: Exception) -> bool:
    """Whether another run may do without `error`: no network for the video model's download, a full disk, memory or graphics card."""
    return isinstance(error, (OSError, MemoryError)) or type(error).__name__ == "OutOfMemoryError" or "out of memory" in str(error)


def unread(match: Path) -> bool:
    """Whether the match's last run could not read the video for now."""
    return bool(files.read_json(match / FILE, {}).get("again"))


def read(
    video: Path, match: Path, typed: list[actions.Typed], touchers: Sequence[int | None], windows: Sequence[tuple[int, int]], rows: Sequence, ball: np.ndarray, calibration,
    flight: Callable[[list[actions.Typed]], dict], fps: float, share: jobs.Share = jobs.quiet, told: Callable[[str], None] = print,
) -> tuple[list[actions.Typed], list[int | None], list[tuple[int, int]]]:
    """The touches of a match from its contacts `typed` (`touchers` their tracks) and its video: each with its type, those that
    are no touch left out, those without a contact added; where each comes from in `typed` (None: added); and the rallies, up to a touch found after their end. `ball` is its
    track (x, y by frame), `flight` gives contacts' 3D places. All of it, as the heads saw it, written to the match's FILE (the
    rules' type in `rules`, for the training; "none" for one left out). Weights or a video model that cannot be read (a
    library's change, a file cut short, no network for its first download) leave the rules' types, as without weights, never a
    stopped run."""
    folder = weights(match)
    on = device()
    part = jobs.parts(share, {"video": 20, "model": 1})
    seen = views(windows, ball, rows, fps, decode.size(video))
    try:
        model = load(folder, on)
        store, at = watched(video, seen, files.root(match) / CACHE / match.name, on, part("video"))
    except Exception as error:  # noqa: BLE001 (safetensors, torch and the download raise their own)
        told(f"gesture: not read ({type(error).__name__}: {error}), the rules' types kept")
        by_rules(match, typed, touchers, passing(error))
        share(1.0)
        return typed, list(range(len(typed))), list(windows)
    moment = told_by(model.networks, store, at, seen, on, part("model"))
    reach = reaching(windows, fps)
    every = joined(typed, touchers, added(moment, typed, reach, ball, calibration, fps))
    found = table(every.typed, every.touchers, reach, fps, calibration, flight(every.typed), [k is None for k in every.source])
    again = told_again(model.readers, moment, found, fps, on) if model.readers else None
    shares = judged(model.heads, columns(moment, found, fps, again), on)
    given = kinds(shares, found)
    given = [None if late and p[NONE] > LATE_SURE else kind for kind, late, p in zip(given, after(found, windows, fps), shares)]
    for t, kind, p in zip(found, given, shares):
        t["type"], t["none"] = kind or "none", round(float(p[NONE]), 3)
    kept = [k for k, kind in enumerate(given) if kind]
    new = sum(every.source[k] is None for k in kept)
    told(f"gesture: {sum(given[k] != found[k]['rules'] for k in kept if not found[k]['new'])} types changed of {len(typed)} contacts, {len(typed) - len(kept) + new} left out, {new} touches added")
    files.write_text(match / FILE, json.dumps({"weights": stamp(folder), "contacts": [{name: t[name] for name in KEPT} for t in found]}))
    return [(*every.typed[k][:3], given[k], every.typed[k][4]) for k in kept], [every.source[k] for k in kept], carried(windows, [every.typed[k][0] for k in kept if every.source[k] is None], fps)
