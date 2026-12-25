"""Ball tracking with the pretrained WASB volleyball model.

Model and weights come from https://github.com/nttcom/WASB-SBDT (MIT, NTT Communications). The
model reads 3 consecutive RGB frames at 512x288 and returns one ball heatmap per frame. The window
moves `stride` frames at a time: 1 sees each frame in up to 3 windows and keeps the strongest
blob, 3 sees it once at a third of the compute but finds 6-10% fewer balls (benchmarks/ball) and
loses about 7% of the contacts (benchmarks/contacts).
"""

import argparse
import csv
import re
from collections import deque
from collections.abc import Iterable, Iterator
from pathlib import Path

import cv2
import numpy as np
import torch
from torch import nn

from volleyball_stats import decode, files
from volleyball_stats.vendor.wasb_hrnet import HRNet

WEIGHTS_GDRIVE_ID = "1M9y4wPJqLc0K-z-Bo5DP8Ft5XwJuLqIS"
WEIGHTS_SHA256 = "26a4e383bfae3216efacf1c6d89107512d580a84fbe125364e72f1cce558a048"
WEIGHTS_PATH = Path("models/wasb_volleyball.pth.tar")
WIDTH, HEIGHT = 512, 288
WINDOW = 3
STRIDE = 1
# Windows per forward pass.
BATCH = 16
# Chosen per stride on the side-view clips of benchmarks/ball.
THRESHOLD = {1: 0.2, 3: 0.3}
# Heatmap value bounding a blob.
FLOOR = 0.1
# Pixels around the peak a blob is first looked for in: 98% of them hold in 20.
NEAR_PEAK = 24
IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

# WASB's configs/model/wasb.yaml.
_STAGE = {"NUM_MODULES": 1, "BLOCK": "BASIC", "FUSE_METHOD": "SUM"}
MODEL_CONFIG = {
    "frames_in": WINDOW,
    "frames_out": WINDOW,
    "out_scales": [0],
    "MODEL": {
        "EXTRA": {
            "FINAL_CONV_KERNEL": 1,
            "PRETRAINED_LAYERS": ["*"],
            "STEM": {"INPLANES": 64, "STRIDES": [1, 1]},
            "STAGE1": {**_STAGE, "NUM_BRANCHES": 1, "BLOCK": "BOTTLENECK", "NUM_BLOCKS": [1], "NUM_CHANNELS": [32]},
            "STAGE2": {**_STAGE, "NUM_BRANCHES": 2, "NUM_BLOCKS": [2, 2], "NUM_CHANNELS": [16, 32]},
            "STAGE3": {**_STAGE, "NUM_BRANCHES": 3, "NUM_BLOCKS": [2, 2, 2], "NUM_CHANNELS": [16, 32, 64]},
            "STAGE4": {**_STAGE, "NUM_BRANCHES": 4, "NUM_BLOCKS": [2, 2, 2, 2], "NUM_CHANNELS": [16, 32, 64, 128]},
            "DECONV": {"NUM_DECONVS": 0, "KERNEL_SIZE": [], "NUM_BASIC_BLOCKS": 2},
        }
    },
}

Position = tuple[int, int] | None


class AttrDict(dict):
    """HRNet reads its config both as `cfg["X"]` and as `cfg.X`."""

    def __init__(self, data: dict):
        super().__init__({k: AttrDict(v) if isinstance(v, dict) else v for k, v in data.items()})

    __getattr__ = dict.__getitem__


def default_device() -> str:
    return "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"


def halves(device: str) -> bool:
    """Whether models run in half precision on `device`: an NVIDIA card (2x faster), but those whose own gives no number (the GTX
    16 family, ultralytics' list)."""
    return device == "cuda" and not re.search(r"GTX 16|T(400|500|550|600|1000|1200|2000)\b|MX5[57]0", torch.cuda.get_device_name())


def load_model(device: str, path: Path = WEIGHTS_PATH) -> nn.Module:
    if not path.exists():
        import gdown

        files.fetched(path, WEIGHTS_SHA256, lambda to: gdown.download(id=WEIGHTS_GDRIVE_ID, output=str(to), quiet=True))
    model = HRNet(AttrDict(MODEL_CONFIG))
    state = torch.load(path, map_location="cpu", weights_only=True)["model_state_dict"]
    model.load_state_dict({k.removeprefix("module."): v for k, v in state.items()})
    return model.to(device).eval()


def preprocess(frame: np.ndarray) -> np.ndarray:
    """A frame at the model's size, RGB."""
    return cv2.cvtColor(cv2.resize(frame, (WIDTH, HEIGHT)), cv2.COLOR_BGR2RGB)


@torch.no_grad()
def heatmaps(model: nn.Module, frames: np.ndarray, windows: list[list[int]], device: str) -> np.ndarray:
    """The ball's heatmap of each frame of each window (its WINDOW places in the `preprocess`ed `frames`). In half precision on
    an NVIDIA card: twice as fast, the same balls (their peak a pixel off on 2 of 769, 25 Dec)."""
    mean, std = (torch.from_numpy(v).to(device).view(1, 3, 1, 1) for v in (IMAGENET_MEAN, IMAGENET_STD))
    x = (torch.from_numpy(frames).to(device).permute(0, 3, 1, 2).float() / 255 - mean) / std
    with torch.autocast("cuda", dtype=torch.float16, enabled=halves(device)):
        found = model(x[torch.tensor(windows, device=device)].flatten(1, 2))[0]
    return found.float().sigmoid().cpu().numpy()


def best_blob(heatmap: np.ndarray) -> tuple[float, float, float] | None:
    """Weighted centroid of the blob around the heatmap peak, with the peak value."""
    row, col = divmod(int(np.argmax(heatmap)), heatmap.shape[1])
    peak = float(heatmap[row, col])
    if peak < FLOOR:
        return None
    # The blob is looked for near the peak first, then on the whole heatmap when it runs out of there.
    for reach in (NEAR_PEAK, max(heatmap.shape)):
        top, left = max(0, row - reach), max(0, col - reach)
        near = heatmap[top : row + reach + 1, left : col + reach + 1]
        _, labels = cv2.connectedComponents((near >= FLOOR).astype(np.uint8))
        ys, xs = np.nonzero(labels == labels[row - top, col - left])
        if ys[0] > 0 and ys[-1] < near.shape[0] - 1 and xs.min() > 0 and xs.max() < near.shape[1] - 1:
            break
    w = near[ys, xs]
    ys, xs = ys + top, xs + left
    return float((xs * w).sum() / w.sum()), float((ys * w).sum() / w.sum()), peak


def track_frames(
    frames: Iterable[np.ndarray],
    model: nn.Module,
    device: str,
    stride: int = STRIDE,
    threshold: float | None = None,
    batch: int = BATCH,
    size: tuple[int, int] | None = None,
) -> Iterator[tuple[np.ndarray, Position]]:
    """Yield each frame with the ball position in the pixels of a frame of `size` (width, height),
    by default the frames' own, or None when not found.

    Windows are run `batch` at a time; frames wait, up to `batch * stride` of them, until the
    batch holding their last window has run.
    """
    if threshold is None:
        threshold = THRESHOLD[stride]
    pending: deque[tuple[int, np.ndarray, np.ndarray]] = deque()
    windows: list[tuple[list[tuple[int, np.ndarray, np.ndarray]], int]] = []
    ready: list[tuple[int, np.ndarray]] = []
    best: dict[int, tuple[float, float, float]] = {}

    def run() -> None:
        if not windows:
            return
        # Each frame sent once, whatever the windows holding it.
        seen = {index: x for window, _ in windows for index, _, x in window}
        place = {index: k for k, index in enumerate(seen)}
        found = heatmaps(model, np.stack(list(seen.values())), [[place[index] for index, _, _ in window] for window, _ in windows], device)
        for (window, real), maps in zip(windows, found):
            for (index, _, _), heatmap in zip(window[:real], maps[:real]):
                blob = best_blob(heatmap)
                if blob and blob[2] > best.get(index, (0.0, 0.0, -1.0))[2]:
                    best[index] = blob
        windows.clear()

    def flush() -> Iterator[tuple[np.ndarray, Position]]:
        run()
        for index, frame in ready:
            blob = best.pop(index, None)
            if blob is None or blob[2] < threshold:
                yield frame, None
            else:
                width, height = size or (frame.shape[1], frame.shape[0])
                yield frame, (round(blob[0] * width / WIDTH), round(blob[1] * height / HEIGHT))
        ready.clear()

    for index, frame in enumerate(frames):
        pending.append((index, frame, preprocess(frame)))
        if len(pending) == WINDOW:
            windows.append((list(pending), WINDOW))
            # The next window starts after these frames: their last view is queued.
            for _ in range(stride):
                index, frame, _ = pending.popleft()
                ready.append((index, frame))
            if len(windows) == batch:
                yield from flush()
    if pending:
        windows.append((list(pending) + [pending[-1]] * (WINDOW - len(pending)), len(pending)))
        ready.extend((index, frame) for index, frame, _ in pending)
    yield from flush()


def read_frames(video: Path) -> Iterator[np.ndarray]:
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError(f"Cannot open {video}")
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        yield frame
    cap.release()


def main() -> None:
    parser = argparse.ArgumentParser(description="Track the ball in a volleyball video.")
    parser.add_argument("video", type=Path)
    parser.add_argument("--out", type=Path, default=Path("outputs"))
    parser.add_argument("--stride", type=int, choices=sorted(THRESHOLD), default=STRIDE, help="Frames between windows")
    parser.add_argument("--threshold", type=float, help="Defaults to the value tuned for the stride")
    parser.add_argument("--overlay", action="store_true", help="Also write a video with the ball drawn")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    device = default_device()
    model = load_model(device)
    writer = None
    with files.replacing(args.out / f"{args.video.stem}_ball.csv", newline="") as f:
        rows = csv.writer(f)
        rows.writerow(["frame", "visible", "x", "y"])
        tracked = track_frames(read_frames(args.video), model, device, args.stride, args.threshold)
        for index, (frame, position) in enumerate(tracked):
            rows.writerow([index, int(position is not None), *(position or ("", ""))])
            if args.overlay:
                if writer is None:
                    fps = decode.fps(args.video)
                    size = frame.shape[1], frame.shape[0]
                    path = str(args.out / f"{args.video.stem}_ball.mp4")
                    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
                if position:
                    cv2.circle(frame, position, 12, (0, 255, 0), 2)
                writer.write(frame)
    if writer:
        writer.release()


if __name__ == "__main__":
    main()
