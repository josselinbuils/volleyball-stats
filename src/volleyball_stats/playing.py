"""Where play goes on: a clip model's P(play) every 0.25 s (`play.npz` of the match folder) and what the rally windows take from it.

Each use is separate (`USES`): the ends carried on through play the ball track lost, the starts pulled back to where play began,
the rallies the ball track missed between two windows added (`added`), the windows with play all along kept (`actions.no_play`),
and play going on after a floor contact or a dead-ball run (`goes_on`).
Without the weights the stage does not run and the pipeline is as before. The weights sit beside the matches
(`outputs/learned/play/`, shared between the machines by the backup) and are trained on the reviewed matches (`play_training`).
"""

import itertools
import math
import subprocess
import threading
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from volleyball_stats import actions, decode, files, jobs, rallies, ranker

FILE = "play.npz"
# VideoMAE-base fine-tuned on the reviewed matches (`play_training`; its base weights are CC BY-NC 4.0), in the outputs
# folder: what the machines share (`backup.SHARED`), unlike the downloaded models.
WEIGHTS = Path("learned") / "play"
MODEL = "model.safetensors"
# A clip: T frames at FPS, the whole width and the top 224 of 252 rows, a P(play) every STRIDE frames.
FPS, T, WIDTH, HEIGHT, FULL_HEIGHT, STRIDE = 8, 16, 448, 224, 252, 2
# `frames` read ahead: the ffmpeg reading at once and the seconds of the video each takes, 145 MB in memory. Reading and the
# model in turn, a match took twice the model's own time.
READERS, PART_S = 3, 60
USES = ("ends", "starts", "add", "keep", "alive")
# Play goes on after a contact when it is live all through this span of seconds after it (`goes_on`).
ALIVE_S = (1.0, 3.0)
# A window a model sees play in for KEEP_FRAC of its length or more is no dead ball (`actions.no_play`).
KEEP_FRAC = 0.85
THRESHOLD = 0.3
GAP_S = 1.0
# An end is moved when play goes on 1.5 s or more past it, up to 30 s and never into the next window (15 s until 20 Nov:
# the fourth match's long rallies were cut, 428 -> 419 corrections, the first three unchanged).
MARGIN_S, AHEAD_S = 1.5, 30.0
# A start is pulled back when play began 2 s or more before it, up to 30 s and never into the previous window.
START_MARGIN_S, BACK_S = 2.0, 30.0
# A rally no window holds: play ADD_MIN_S or more apart from every window, one ending and one starting within ADD_NEAR_S of it
# (set breaks and warm-ups, with no window near, keep out). On four matches' final windows, of the 27 rallies the owner started
# between two of them (`benchmarks/rallies/play_added.py`): 19 added, 1 window on none; 8 and 1 at 3 s and 30 s, 24 and 6 at 1 s.
# Corrections against 3 s and 30 s (9 Dec, the 3 Dec and 7 Dec matches): 517 -> 514 and 174 -> 164, rallies missed 12 -> 7.
ADD_MIN_S, ADD_NEAR_S, ADD_APART_S = 1.5, 60.0, 1.0


def load(path: Path) -> tuple[np.ndarray, np.ndarray, tuple[str, ...]]:
    """The seconds of each clip's middle, its P(play) and the uses wanted (a benchmark writes `uses` to try them one by one)."""
    with np.load(path) as z:
        return (z["starts"] + z["T"] / 2) / z["fps"], z["p"], tuple(str(z["uses"]).split(",")) if "uses" in z else USES


def live(p: np.ndarray, step: float, threshold: float = THRESHOLD, gap_s: float = GAP_S) -> np.ndarray:
    """P over `threshold`, dips shorter than `gap_s` between two live moments bridged."""
    out = p > threshold
    for a, b in rallies.runs(~out, 0, 1):
        if b - a + 1 <= gap_s / step and a > 0 and b + 1 < len(out):
            out[a : b + 1] = True
    return out


def moved(windows: list[rallies.Rally], fps: float, times: np.ndarray, p: np.ndarray, uses: tuple[str, ...] = USES) -> list[rallies.Rally]:
    """The windows (in order) with their ends and starts moved by P(play), as `uses` asks."""
    if len(times) < 2 or not windows:
        return windows
    step = float(times[1] - times[0])
    on = live(p, step)
    lead = actions.LEAD_S
    out = [(s / fps, e / fps) for s, e in windows]
    if "ends" in uses:
        for k, (s, e) in enumerate(out):
            following = out[k + 1][0] - lead if k + 1 < len(out) else np.inf
            i = min(int(np.searchsorted(times, e)), len(times) - 1)
            if on[(times >= s) & (times <= e)].any() and on[i]:
                hi = min(e + AHEAD_S, following)
                while i + 1 < len(times) and on[i + 1] and times[i + 1] <= hi:
                    i += 1
                if times[i] - e >= MARGIN_S:
                    out[k] = (s, float(times[i]))
    if "starts" in uses:
        for k, (s, e) in enumerate(out):
            previous = out[k - 1][1] if k else -np.inf
            i = int(np.searchsorted(times, s))
            i = min(i, len(times) - 1)
            if on[max(i - 1, 0)] or on[i]:
                lo = max(s - BACK_S, previous)
                while i > 0 and on[i - 1] and times[i - 1] >= lo:
                    i -= 1
                if s - (times[i] + lead) >= START_MARGIN_S:
                    out[k] = (float(times[i]) + lead, e)
    return [(round(s * fps), round(e * fps)) for s, e in out]


def added(windows: list[rallies.Rally], fps: float, times: np.ndarray, p: np.ndarray) -> list[rallies.Rally]:
    """The windows (in order) with the rallies play shows between two of them and no window holds (`ADD_MIN_S`)."""
    if len(times) < 2 or len(windows) < 2:
        return windows
    lead, out = actions.LEAD_S, list(windows)
    seconds = [(s / fps, e / fps) for s, e in windows]
    for a, b in rallies.runs(live(p, float(times[1] - times[0])), 0, 1):
        s, e = float(times[a]), float(times[b])
        if e - s < ADD_MIN_S or any(ws < e + ADD_APART_S and we > s - ADD_APART_S for ws, we in seconds):
            continue
        before = [we for _, we in seconds if we <= s]
        after = [ws for ws, _ in seconds if ws >= e]
        if before and after and s - max(before) <= ADD_NEAR_S and min(after) - e <= ADD_NEAR_S:
            out.append((round((s + lead) * fps), round(e * fps)))
    return sorted(out)


def without_idle(
    windows: list[rallies.Rally], idle: set[int], frames: list[int], lead: int, fps: float, times: np.ndarray | None = None, p: np.ndarray | None = None
) -> tuple[list[rallies.Rally], list[int]]:
    """The windows but the `idle` ones, and the indexes of the contacts (`frames`) kept. With P(play), the play an idle
    window held gives its place to a rally (`added`), the contacts found in it kept: 3 Dec match, two rallies in one window,
    the second's touches all typed floor, so many the window went as idle (`actions.no_play`)."""
    left = [w for k, w in enumerate(windows) if k not in idle]
    again = added(left, fps, times, p) if times is not None and p is not None and idle else left
    new = set(again) - set(left)
    return again, [k for k, f in enumerate(frames) if rallies.rally_of(f, windows, lead) not in idle or rallies.rally_of(f, list(new), lead) is not None]


def confirmed(windows: list[rallies.Rally], fps: float, times: np.ndarray, p: np.ndarray) -> set[int]:
    """Indexes of the windows play goes on in all along."""
    on = live(p, float(times[1] - times[0])) if len(times) > 1 else np.zeros(0, bool)
    out = set()
    for k, (s, e) in enumerate(windows):
        inside = (times >= s / fps) & (times <= e / fps)
        if inside.sum() >= 4 and on[inside].mean() >= KEEP_FRAC:
            out.add(k)
    return out


def goes_on(times: np.ndarray, p: np.ndarray, fps: float) -> Callable[[int], bool]:
    """Whether play goes on after a frame: a floor contact or a dead-ball run followed by play is none (`actions`)."""
    on = live(p, float(times[1] - times[0])) if len(times) > 1 else np.zeros(0, bool)

    def alive(frame: int) -> bool:
        after = on[(times >= frame / fps + ALIVE_S[0]) & (times <= frame / fps + ALIVE_S[1])]
        return len(after) >= 4 and bool(after.all())

    return alive


def weights(match: Path) -> Path:
    """The model's folder for the match folder `match`."""
    return files.root(match) / WEIGHTS


def stamp(folder: Path) -> int | None:
    """Which weights `folder` holds (their file's time, kept by the copies between machines), None without any."""
    path = folder / MODEL
    return int(path.stat().st_mtime) if path.exists() else None


def wanted(video: Path, match: Path) -> bool:
    """Whether the stage runs on `video`: the weights are here, it is the camera's footage they were trained on (as the
    learned order's, `ranker.MIN_HEIGHT`: the model has seen no other view), and the match holds no P(play) of these weights."""
    now = stamp(weights(match))
    if now is None or decode.size(video)[1] < ranker.MIN_HEIGHT:
        return False
    path = match / FILE
    return not path.exists() or made_with(path) != now


def made_with(path: Path) -> int | None:
    """The weights a `play.npz` was made with, None when it does not say (a benchmark's)."""
    with np.load(path) as z:
        return int(z["weights"]) if "weights" in z else None


def device() -> str:
    import torch

    return "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"


def frames(video: Path) -> Iterator[np.ndarray]:
    """The video at FPS, each frame WIDTH wide and the top HEIGHT rows of FULL_HEIGHT (RGB), read ahead by READERS ffmpeg at
    once, each on PART_S seconds."""
    times = decode.timestamps(video)
    parts = range(0, max(1, math.ceil((float(times[-1]) if len(times) else 0.0) / PART_S)))
    count = PART_S * FPS
    with ThreadPoolExecutor(READERS) as pool:
        stop = threading.Event()
        left = iter(parts)
        # The last part reads to the video's end, whatever its length.
        read = lambda part: pool.submit(piped, video, part * count, count if part < parts[-1] else None, stop)  # noqa: E731
        waiting = deque(read(part) for part in itertools.islice(left, READERS + 1))
        try:
            while waiting:
                yield from waiting.popleft().result()
                waiting.extend(read(part) for part in itertools.islice(left, 1))
        finally:
            stop.set()
            for future in waiting:
                future.cancel()


def piped(video: Path, first: int = 0, count: int | None = None, stop: threading.Event | None = None, gpu: bool = True) -> np.ndarray:
    """`frames` from the one `first`: `count` of them, else to the end (N x HEIGHT x WIDTH x 3). Decoded on the GPU when it
    can, else on the processor: one busy with other work may refuse another decoder."""
    hardware = decode.hardware(video) if gpu else ()
    if hardware[1:] == ("cuda",) and decode.scale_cuda():
        # Scaled on the card: no 4K frame leaves it.
        hardware, scale = (*hardware, "-hwaccel_output_format", "cuda"), f"scale_cuda={WIDTH}:{FULL_HEIGHT},hwdownload,format=nv12"
    else:
        scale = f"scale={WIDTH}:{FULL_HEIGHT}"
    # Read from a second before, whole steps of FPS: the frame nearest each step is then the one a reading from the start takes.
    lead = min(first, FPS)
    seek = ["-ss", f"{(first - lead) / FPS}"] if first else []
    ends = ["-frames:v", str(lead + count)] if count is not None else []
    command = ["ffmpeg", "-v", "error", *hardware, *seek, "-i", str(video), "-an", "-sn", "-dn", "-vf", f"fps={FPS},{scale},format=rgb24", *ends, "-f", "rawvideo", "-"]
    size, out = FULL_HEIGHT * WIDTH * 3, []
    with decode.popen(command) as process:
        while (buf := process.stdout.read(size)) and len(buf) == size:
            out.append(np.frombuffer(buf, np.uint8).reshape(FULL_HEIGHT, WIDTH, 3)[:HEIGHT])
            if stop and stop.is_set():
                process.stdout.close()
                process.wait()
                return np.empty((0, HEIGHT, WIDTH, 3), np.uint8)
        # A decode cut short would be saved (play.npz, the training's cache) as the whole match.
        if process.wait() or (count is not None and len(out) < lead + count):
            if hardware:
                return piped(video, first, count, stop, gpu=False)
            raise subprocess.CalledProcessError(process.returncode, command)
    return np.stack(out[lead:]) if len(out) > lead else np.empty((0, HEIGHT, WIDTH, 3), np.uint8)


def predict(video: Path, out: Path, folder: Path, batch: int = 32, on: str | None = None, seconds: float = 0.0, share: jobs.Share = jobs.quiet) -> None:
    """P(play) of the clips of `video` by the weights of `folder`, streamed (16 frames in memory), written to `out` as
    `load` reads it; `on` names the device (the best one here by default). The share of the video's `seconds` read is
    told to `share` as it goes (none without `seconds`)."""
    total = round(seconds * FPS)
    starts, probabilities = clips_p(frames(video), folder, batch, on, jobs.every(total, share) if total else None, total)
    share(1.0)
    with files.replacing(out, "wb") as f:
        np.savez(f, starts=np.array(starts), p=np.array(probabilities), fps=FPS, T=T, weights=stamp(folder) or 0)


def clips_p(
    stream: Iterable[np.ndarray], folder: Path, batch: int = 32, on: str | None = None, seen: Callable[[int], None] | None = None, total: int = 0
) -> tuple[list[int], list[float]]:
    """Each clip's first frame and P(play) by the weights of `folder`, over `stream`'s frames at FPS (`frames`), `seen(k)`
    told after frame k while k < `total`."""
    import torch
    from transformers import VideoMAEForVideoClassification

    on = on or device()
    model = VideoMAEForVideoClassification.from_pretrained(folder).to(on).eval()
    mean = torch.tensor([0.485, 0.456, 0.406], device=on).view(1, 1, 3, 1, 1)
    std = torch.tensor([0.229, 0.224, 0.225], device=on).view(1, 1, 3, 1, 1)
    window: deque[np.ndarray] = deque(maxlen=T)
    clips, starts, probabilities = [], [], []

    def flush() -> None:
        x = torch.from_numpy(np.stack(clips)).to(on).permute(0, 1, 4, 2, 3).float().div_(255)
        with torch.no_grad(), torch.autocast(on, dtype=torch.bfloat16, enabled=on == "cuda"):
            logits = model(pixel_values=((x - mean) / std).contiguous()).logits
        probabilities.extend(logits.float().softmax(-1)[:, 1].cpu().tolist())
        clips.clear()

    for n, frame in enumerate(stream, 1):
        window.append(np.array(frame))
        if n >= T and (n - T) % STRIDE == 0:
            clips.append(np.stack(window))
            starts.append(n - T)
            if len(clips) == batch:
                flush()
        if seen and n <= total:
            seen(n - 1)
    if clips:
        flush()
    return starts, probabilities
