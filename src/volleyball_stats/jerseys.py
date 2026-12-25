"""Jersey numbers read on the players' boxes of 4K footage, for the identity step: per piece of
track, the torso of a few clear boxes is read by RapidOCR (PaddleOCR's models on onnxruntime), and
a number kept when READINGS_AGREE readings or more agree and none disagrees: a wrong number would
part a player's pieces for good. Written to jerseys.csv, which identity.run reads. A step of match.py on
footage of MIN_HEIGHT pixels or more; alone:

    uv run python -m volleyball_stats.jerseys outputs/matches/VIDEO --video VIDEO
"""

import argparse
import csv
import json
import os
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path

import cv2
import numpy as np

from volleyball_stats import decode, files, identity, jobs

FILE = "jerseys.csv"
# What the review's pictures read, kept for the next applies under what it depends on:
# {"stamp": files.cache_stamp, "read": {"frame:x1,y1,x2,y2": number or null}}.
PICTURES = "jersey_pictures.json"
# Under this height, numbers are too small to read.
MIN_HEIGHT = 1440
# Boxes read per piece of track, pieces shorter than MIN_S skipped (a few frames of a crowd).
READS, MIN_S = 4, 2.0
# The number sits on the chest or the back: the box's rows between these shares of its height,
# upscaled SCALE times for the reader. Readings under CONFIDENCE, or not 1-2 digits, are dropped.
TORSO, SCALE, CONFIDENCE = (0.12, 0.62), 2, 0.9
READINGS_AGREE = 2
# Numbers making up less than RARE of a match's readings are misread parts of others (2 for 22, 27):
# on the first ASPOM match, 2, 27 and 6 (0.1-0.6%) against 6.6% for the least read real one.
RARE = 0.02


def reader(at_once: bool = False):
    """RapidOCR, on the NVIDIA GPU when onnxruntime has one (onnxruntime-gpu, on Linux and Windows); with its share of the
    processor when run `at_once` with others. First ASPOM match on the RTX 5080: jerseys 45.1 -> 23.5 min, the same number on
    301 of 303 pieces (readings at the edge of CONFIDENCE tip over); the scoreboard 6.6 -> 3.1 min, its scores the same."""
    import onnxruntime
    from rapidocr_onnxruntime import RapidOCR

    # Under WSL2 it finds no PCI entry for the card and says so at each session, to no effect.
    onnxruntime.set_default_logger_severity(3)
    cuda = "CUDAExecutionProvider" in onnxruntime.get_available_providers()
    if cuda:
        # The CUDA libraries of the nvidia packages, torch's: onnxruntime does not look there itself.
        onnxruntime.preload_dlls()
    return RapidOCR(det_use_cuda=cuda, cls_use_cuda=cuda, rec_use_cuda=cuda, intra_op_num_threads=max(1, (os.cpu_count() or 1) // decode.AHEAD) if at_once else -1)


def torso(box: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
    """The part of a player's box looked at, in whole pixels."""
    x1, y1, x2, y2 = box
    h = y2 - y1
    return int(x1), int(y1 + TORSO[0] * h), int(x2), int(y1 + TORSO[1] * h)


def larger(part: np.ndarray) -> np.ndarray:
    return cv2.resize(part, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC)


def number(found: list | None) -> int | None:
    """The jersey number among a reader's findings: 1-2 digits read with CONFIDENCE or more."""
    digits = [text for _, text, score in found or [] if float(score) >= CONFIDENCE and text.isdigit() and len(text) <= 2]
    return int(digits[0]) if len(digits) == 1 else None


def agreed(readings: list[int]) -> int | None:
    """The number of a piece: read READINGS_AGREE times or more, and nothing else read."""
    return readings[0] if len(readings) >= READINGS_AGREE and len(set(readings)) == 1 else None


def read(match: Path, video: Path, share: jobs.Share = jobs.quiet) -> list[tuple[int, int, int]]:
    """(frame, track, number) of the boxes read on pieces whose number is agreed; the share of the frames read is told to
    `share` as it goes."""
    own = threading.local()

    def looked(part: np.ndarray) -> int | None:
        """The number on a part, read in the thread that decoded it by a reader of its own: four together read 2.6x faster than
        one on the 5080, 2.2x on its processor alone (25 Dec)."""
        if not hasattr(own, "ocr"):
            own.ocr = reader(at_once=True)
        return number(own.ocr(larger(part))[0])

    fps, size = decode.fps(video), decode.size(video)
    boxes = identity.read_boxes(match / "players.csv")
    segments = identity.split(boxes, identity.covers(boxes))
    wanted: dict[int, list[decode.Box]] = {}
    whose: dict[int, list[int]] = {}
    for k, s in enumerate(segments):
        if len(s.frames) >= MIN_S * fps:
            frames = identity.picks(s)
            for i in np.linspace(0, len(frames) - 1, min(READS, len(frames))).astype(int):
                part = decode.inside(torso(s.box(frames[i])), *size)
                if part:
                    wanted.setdefault(frames[i], []).append(part)
                    whose.setdefault(frames[i], []).append(k)
    readings: dict[int, list[tuple[int, int, int]]] = {}
    seen = jobs.every(len(wanted), share)
    for done, (frame, numbers) in enumerate(decode.crops(video, wanted, looked)):
        for k, n in zip(whose[frame], numbers):
            if n is not None:
                readings.setdefault(k, []).append((frame, segments[k].track, n))
        seen(done)
    share(1.0)
    return [r for found in readings.values() if agreed([n for _, _, n in found]) is not None for r in found]


def write(path: Path, found: list[tuple[int, int, int]]) -> None:
    with files.replacing(path, newline="") as f:
        csv.writer(f).writerows([["frame", "track", "number"], *sorted(found)])


def picture_key(frame: int, box: Iterable[int]) -> str:
    return f"{frame}:{','.join(str(v) for v in box)}"


def pictures_read(match: Path, stamp: str) -> dict[str, int | None]:
    """PICTURES' numbers by `picture_key`, none if they were read under another `stamp`."""
    path = match / PICTURES
    saved = files.read_json(path, {})
    return saved["read"] if saved.get("stamp") == stamp else {}


def read_pictures(match: Path, pictures: Iterable[tuple[int, tuple[int, ...]]], image: Callable[[int, tuple[int, ...]], bytes | None], stamp: str) -> None:
    """PICTURES with the number read on each (frame, box) not read yet under `stamp`, `image` giving its JPEG."""
    path = match / PICTURES
    seen = pictures_read(match, stamp)
    new = [(f, b) for f, b in dict.fromkeys(pictures) if picture_key(f, b) not in seen]
    if not new:
        return
    ocr = reader()
    for frame, box in new:
        raw = image(frame, box)
        picture = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR) if raw else None
        if picture is not None:
            height, width = picture.shape[:2]
            part = decode.inside(torso((0, 0, width, height)), width, height)
            seen[picture_key(frame, box)] = number(ocr(larger(picture[part[1] : part[3], part[0] : part[2]]))[0]) if part else None
    files.write_text(path, json.dumps({"stamp": stamp, "read": seen}) + "\n")


def load(match: Path, rare: bool = False) -> dict[tuple[int, int], int] | None:
    """jerseys.csv's numbers by (frame, track), but the RARE ones unless `rare`; None without the file."""
    path = match / FILE
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        read = {(int(r["frame"]), int(r["track"])): int(r["number"]) for r in csv.DictReader(f)}
    if rare:
        return read
    counts = Counter(read.values())
    return {k: n for k, n in read.items() if counts[n] >= RARE * len(read)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Read the jersey numbers of a match's player tracks (4K footage).")
    parser.add_argument("match", type=Path, help="The match's outputs directory (outputs/matches/VIDEO), run with --players")
    parser.add_argument("--video", type=Path, required=True)
    args = parser.parse_args()
    start = time.perf_counter()
    found = read(args.match, args.video)
    write(args.match / FILE, found)
    print(f"{len({(t, n) for _, t, n in found})} track numbers from {len(found)} readings -> {args.match / FILE} ({(time.perf_counter() - start) / 60:.1f} min)")


if __name__ == "__main__":
    main()
