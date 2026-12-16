"""The labelled frames' pictures and the sheets their heads were labelled on.

    uv run python benchmarks/faces/frames.py                 # the frames, once: outputs/benchmarks/faces/frames/
    uv run python benchmarks/faces/frames.py --candidates    # + candidates.json and a sheet a frame, to label by eye

Three frames a match (seed 0): two within rallies, one between. The candidates are the heads a heavier search finds on the
4K frame (the pose model on the whole frame at full size and on its quarters at twice their size, the face detector on
both): the labeller keeps, moves and adds from them (ground_truth/heads.csv).
"""

import argparse
import csv
import json
import random
from pathlib import Path

import cv2
import numpy as np

from volleyball_stats import decode, faces

MATCHES = Path("outputs/matches")
OUT = Path("outputs/benchmarks/faces")
PER_MATCH = 3


def picked(match: Path) -> list[int]:
    rallies = [(int(r["start_frame"]), int(r["end_frame"])) for r in csv.DictReader(open(match / "rallies.csv", encoding="utf-8"))]
    rng = random.Random(f"{match.name}:0")
    during = [rng.randint(*rallies[k]) for k in rng.sample(range(len(rallies)), PER_MATCH - 1)]
    k = rng.randrange(len(rallies) - 1)
    between = rng.randint(rallies[k][1] + 1, rallies[k + 1][0] - 1)
    return sorted(during + [between])


def video_of(match: Path) -> Path:
    return Path(json.loads((match / "source.json").read_text(encoding="utf-8"))["video"])


def frame_path(match: str, frame: int) -> Path:
    return OUT / "frames" / f"{match}_{frame}.jpg"


def extract() -> list[tuple[str, int]]:
    done = []
    for match in sorted(p for p in MATCHES.iterdir() if (p / "rallies.csv").exists()):
        wanted = picked(match)
        missing = [f for f in wanted if not frame_path(match.name, f).exists()]
        if missing:
            frame_path(match.name, 0).parent.mkdir(parents=True, exist_ok=True)
            for f, image in decode.frames_at(video_of(match), missing):
                cv2.imwrite(str(frame_path(match.name, f)), image, [cv2.IMWRITE_JPEG_QUALITY, 95])
        done += [(match.name, f) for f in wanted]
    return done


def merged(heads: list[tuple[faces.Head, int]]) -> list[tuple[faces.Head, int]]:
    """One head of those found again by another pass: the widest, placed by the best of theirs."""
    out: list[list] = []
    for h, k in sorted(heads, key=lambda p: -p[0].w):
        same = next((o for o in out if near(o[0], h)), None)
        if same is None:
            out.append([h, k])
        elif k and (not same[1] or k < same[1]):
            same[1] = k
    return [(h, k) for h, k in out]


def near(a: faces.Head, b: faces.Head) -> bool:
    return abs(a.x - b.x) < 0.5 * max(a.w, b.w) and abs(a.y - b.y) < 0.5 * max(a.h, b.h)


def how(keypoints: np.ndarray) -> int:
    """What placed a head: 1 its face keypoints, 2 its shoulders, 3 its box's top (0: the face detector)."""
    seen = keypoints[:, 2] >= faces.KEYPOINT_CONF
    return 1 if seen[:5].any() else 2 if seen[5] and seen[6] else 3


def search(finder: faces.Finder, image: np.ndarray) -> list[tuple[faces.Head, int]]:
    rows, cols = image.shape[:2]
    heads = []
    for result in finder.pose.predict([image], imgsz=cols, conf=0.1, classes=[0], device=finder.device, verbose=False):
        heads += [(faces.head_of(b, k), how(k)) for b, k in zip(result.boxes.xyxy.cpu().numpy(), result.keypoints.data.cpu().numpy())]
    heads += [(faces.head_of_face(f), 0) for f in faces.faces_in(finder.faces, image)]
    for y0 in (0, rows // 2 - rows // 10):
        for x0 in (0, cols // 2 - cols // 10):
            tile = cv2.resize(image[y0 : y0 + rows * 6 // 10, x0 : x0 + cols * 6 // 10], None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
            for result in finder.pose.predict([tile], imgsz=tile.shape[1], conf=0.1, classes=[0], device=finder.device, verbose=False):
                for b, k in zip(result.boxes.xyxy.cpu().numpy(), result.keypoints.data.cpu().numpy()):
                    k = k.copy()
                    k[:, :2] = k[:, :2] / 2 + (x0, y0)
                    heads.append((faces.head_of(b / 2 + (x0, y0, x0, y0), k), how(k)))
            for f in faces.faces_in(finder.faces, tile):
                f = f.copy()
                f[:4] = f[:4] / 2 + (x0, y0, 0, 0)
                heads.append((faces.head_of_face(f), 0))
    return merged(heads)


def on_a_body(h: faces.Head, heads: list[tuple[faces.Head, int]]) -> bool:
    """Whether a head lies on another person's body, below their head and no bigger: a jersey's number, a knee."""
    for o, _ in heads:
        if o is not h and o.box and o.box[0] <= h.x <= o.box[2] and o.y + o.h < h.y <= o.box[3] and h.w < 1.2 * o.w:
            return True
    return False


# By `how`: the face detector orange, face keypoints green, shoulders cyan, the box's top red.
COLOURS = [(0, 160, 255), (0, 255, 0), (255, 255, 0), (0, 0, 255)]


def sheet(image: np.ndarray, heads: list[tuple[faces.Head, int]], pruned: list[bool], out: Path) -> None:
    """The frame with its candidates numbered, coloured by `how`, those on a body grey; a grid every 200 px."""
    g = image.copy()
    for n, ((h, k), off) in enumerate(zip(heads, pruned)):
        p0, p1 = (round(h.x - h.w / 2), round(h.y - h.h / 2)), (round(h.x + h.w / 2), round(h.y + h.h / 2))
        colour = (150, 150, 150) if off else COLOURS[k]
        cv2.rectangle(g, p0, p1, colour, 1 if off else 2)
        cv2.putText(g, str(n), (p0[0], p0[1] - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 5)
        cv2.putText(g, str(n), (p0[0], p0[1] - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.9, colour, 2)
    for x in range(0, g.shape[1], 200):
        cv2.putText(g, str(x), (x + 4, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2)
        cv2.line(g, (x, 0), (x, 40), (0, 255, 255), 2)
    for y in range(0, g.shape[0], 200):
        cv2.putText(g, str(y), (4, y + 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2)
        cv2.line(g, (0, y), (40, y), (0, 255, 255), 2)
    cv2.imwrite(str(out), g, [cv2.IMWRITE_JPEG_QUALITY, 85])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--candidates", action="store_true")
    args = parser.parse_args()
    frames = extract()
    print(f"{len(frames)} frames in {OUT / 'frames'}")
    if not args.candidates:
        return
    finder = faces.Finder()
    found = {}
    (OUT / "sheets").mkdir(parents=True, exist_ok=True)
    for match, f in frames:
        image = cv2.imread(str(frame_path(match, f)))
        heads = search(finder, image)
        pruned = [on_a_body(h, heads) for h, _ in heads]
        found[f"{match}_{f}"] = [[round(h.x), round(h.y), round(h.w), round(h.h), k, int(off)] for (h, k), off in zip(heads, pruned)]
        sheet(image, heads, pruned, OUT / "sheets" / f"{match}_{f}.jpg")
        print(match, f, len(heads))
    (OUT / "candidates.json").write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
