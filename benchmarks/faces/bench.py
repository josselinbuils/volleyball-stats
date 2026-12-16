"""Benchmark the heads blurred in shared clips (faces.py) against heads labelled by hand on 4K frames.

    uv run python benchmarks/faces/frames.py      # the labelled frames, once (outputs/benchmarks/faces/frames/)
    uv run python benchmarks/faces/bench.py [--film] [--set MARGIN=0.5 ...] [--show DIR]

Each labelled frame is cut into views a film makes (film.py's warp): tall 720x1280 at the widest zoom (three across the
court), at a mid and a tight zoom on a labelled head, and wide 1920x1080 at the whole frame and closer, each rolled a few
degrees. A label is a head when at least MIN_IN_VIEW of it is in the view; it is hidden when COVERED of its in-view box is
in the blurred ellipses. Ignored regions (people too dark or too far to tell) count neither way.

The heads are found as a film's frame would have them (faces.Finder.find_in_view, on the 4K frame around the view), or with
--film on the view itself. Reports the heads missed by size in the view and by kind (a player of the match, anyone else),
the blur put where no head was labelled, and the time a view.
"""

import argparse
import csv
import random
import time
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

from volleyball_stats import faces

TRUTH = Path(__file__).parent / "ground_truth" / "heads.csv"
FRAMES = Path("outputs/benchmarks/faces/frames")
SOURCE_W, SOURCE_H = 3840, 2160
FORMATS = {"tall": (720, 1280), "wide": (1920, 1080)}
MIN_IN_VIEW = 0.4
COVERED = 0.8
# By the label's width in the view, in pixels: below the first, no one is told apart.
SIZES = (0, 12, 24, 48, 10_000)
ROLL_DEG = 5


def warp(cx: float, cy: float, tall: float, roll: float, size: tuple[int, int]) -> np.ndarray:
    """film.py's affine: the source centred on (cx, cy), `tall` source pixels high, rolled `roll` radians."""
    w, h = size
    z = h / tall
    c, s = np.cos(roll), np.sin(roll)
    r = z * np.array([[c, -s], [s, c]])
    return np.hstack([r, (np.array([w / 2, h / 2]) - r @ np.array([cx, cy]))[:, None]])


def views(heads: list[list[float]], rng: random.Random) -> list[tuple[str, float, float, float]]:
    """(format, centre x, centre y, tall) for one frame."""
    out = []
    span = SOURCE_H * FORMATS["tall"][0] / FORMATS["tall"][1]
    out += [("tall", x, SOURCE_H / 2, SOURCE_H) for x in (span / 2, SOURCE_W / 2, SOURCE_W - span / 2)]
    for tall in (1400, 1400, 820, 820):
        x, y = rng.choice(heads)[:2]
        out.append(("tall", x, y + 0.25 * tall, tall))
    out.append(("wide", SOURCE_W / 2, SOURCE_H / 2, SOURCE_H))
    x, y = rng.choice(heads)[:2]
    out.append(("wide", x, y + 0.2 * 1300, 1300))
    return out


def fitted(fmt: str, cx: float, cy: float, tall: float) -> tuple[float, float]:
    w, h = FORMATS[fmt]
    half_w, half_h = tall * w / h / 2, tall / 2
    return min(max(cx, half_w), SOURCE_W - half_w), min(max(cy, half_h), SOURCE_H - half_h)


def mapped(m: np.ndarray, label: list[float]) -> tuple[float, float, float, float]:
    """A label's box in the view: its centre mapped, its size scaled (a few degrees of roll left aside)."""
    x, y, w, h = label
    z = float(np.hypot(*m[:, 0]))
    px, py = m @ np.array([x, y, 1.0])
    return px - z * w / 2, py - z * h / 2, px + z * w / 2, py + z * h / 2


def ellipse_mask(shape, boxes, grow: float) -> np.ndarray:
    mask = np.zeros(shape, np.uint8)
    for x0, y0, x1, y1 in boxes:
        a, b = (x1 - x0) * (0.5 + grow), (y1 - y0) * (0.5 + grow)
        cv2.ellipse(mask, (round((x0 + x1) / 2), round((y0 + y1) / 2)), (max(1, round(a)), max(1, round(b))), 0, 0, 360, 1, -1)
    return mask.astype(bool)


def size_bin(width: float) -> str:
    for lo, hi in zip(SIZES, SIZES[1:]):
        if width < hi:
            return f"{lo}-{hi}" if hi < SIZES[-1] else f"{lo}+"
    return ""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--show", type=Path, help="write each view with its blur and the misses ringed here")
    parser.add_argument("--film", action="store_true", help="find the heads on the film frame itself, as before")
    parser.add_argument("--set", nargs="*", default=[], help="faces.py constants to try, NAME=VALUE")
    args = parser.parse_args()
    for pair in args.set:
        name, value = pair.split("=")
        setattr(faces, name, type(getattr(faces, name))(value))
    labels: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for r in csv.DictReader(open(TRUTH, encoding="utf-8")):
        labels[(r["match"], int(r["frame"]))].append({"box": [float(r[k]) for k in "xywh"], "kind": r["kind"]})
    finder = faces.Finder()
    rng = random.Random(0)
    found = defaultdict(lambda: [0, 0])  # (kind, size) -> [hidden, all]
    false_area, view_area, false_heads, spent, count = 0.0, 0.0, 0, 0.0, 0
    misses = []
    for (match, frame), rows in sorted(labels.items()):
        image = cv2.imread(str(FRAMES / f"{match}_{frame}.jpg"))
        if image is None:
            raise SystemExit(f"missing {match}_{frame}: run benchmarks/faces/frames.py first")
        heads = [r["box"] for r in rows if r["kind"] != "ignore"]
        for n, (fmt, cx, cy, tall) in enumerate(views(heads, rng)):
            size = FORMATS[fmt]
            cx, cy = fitted(fmt, cx, cy, tall)
            m = warp(cx, cy, tall, np.radians(rng.uniform(-ROLL_DEG, ROLL_DEG)), size)
            view = cv2.warpAffine(image, m, size, flags=cv2.INTER_AREA if tall > size[1] else cv2.INTER_LINEAR)
            start = time.perf_counter()
            found_heads = finder.find([view])[0] if args.film else finder.find_in_view(image, m, size)
            spent += time.perf_counter() - start
            count += 1
            mask = faces.covered(view.shape, found_heads)
            boxes = {"head": [], "ignore": []}
            for r in rows:
                x0, y0, x1, y1 = mapped(m, r["box"])
                cut = (max(0, x0), max(0, y0), min(size[0], x1), min(size[1], y1))
                area = (x1 - x0) * (y1 - y0)
                inside = max(0, cut[2] - cut[0]) * max(0, cut[3] - cut[1])
                if r["kind"] == "ignore":
                    boxes["ignore"].append((x0, y0, x1, y1))
                    continue
                boxes["head"].append((x0, y0, x1, y1))
                if area <= 0 or inside / area < MIN_IN_VIEW:
                    continue
                ix0, iy0, ix1, iy1 = (round(v) for v in cut)
                part = mask[iy0 : max(iy0 + 1, iy1), ix0 : max(ix0 + 1, ix1)]
                hidden = part.mean() >= COVERED if part.size else True
                key = (r["kind"], size_bin(x1 - x0))
                found[key][0] += hidden
                found[key][1] += 1
                if not hidden:
                    misses.append((match, frame, n, fmt, round(tall), r["kind"], round(x1 - x0), r["box"][:2], round(float(part.mean()), 2)))
            labelled = ellipse_mask(view.shape[:2], boxes["head"] + boxes["ignore"], 0.5)
            false_area += (mask & ~labelled).sum()
            view_area += mask.size
            false_heads += sum(not labelled[round(h.y), round(h.x)] for h in found_heads if 0 <= round(h.x) < size[0] and 0 <= round(h.y) < size[1])
            if args.show:
                args.show.mkdir(parents=True, exist_ok=True)
                shown = faces.blurred(view, found_heads)
                for x0, y0, x1, y1 in boxes["head"]:
                    part = mask[max(0, round(y0)) : max(1, round(y1)), max(0, round(x0)) : max(1, round(x1))]
                    if part.size and part.mean() < COVERED:
                        cv2.rectangle(shown, (round(x0), round(y0)), (round(x1), round(y1)), (0, 0, 255), 2)
                cv2.imwrite(str(args.show / f"{match}_{frame}_{n}.jpg"), shown, [cv2.IMWRITE_JPEG_QUALITY, 85])
    print(f"{count} views of {len(labels)} frames, {spent / count * 1000:.0f} ms a view\n")
    print(f"{'kind':<8}{'width':>9}{'heads':>7}{'missed':>8}")
    for kind in ("player", "other"):
        for k in range(len(SIZES) - 1):
            b = size_bin(SIZES[k])
            hidden, total = found[(kind, b)]
            if total:
                print(f"{kind:<8}{b:>9}{total:>7}{total - hidden:>8}")
    big = [(k, v) for k, v in found.items() if k[1] != size_bin(0)]
    hidden, total = sum(v[0] for _, v in big), sum(v[1] for _, v in big)
    print(f"\nmissed from {SIZES[1]} px: {total - hidden} of {total} ({(total - hidden) / max(1, total):.1%})")
    print(f"blur where no head was labelled: {false_area / view_area:.2%} of the picture, {false_heads} heads ({false_heads / count:.2f} a view)")
    for miss in misses:
        if miss[6] >= SIZES[1]:
            print("missed", *miss)


if __name__ == "__main__":
    main()
