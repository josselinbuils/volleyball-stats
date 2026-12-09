"""The rallies `playing.added` adds, scored on those the owner started in the review between two windows (the pipeline
missed them), over the part reviewed: from the match folders alone (their windows, P(play) and answers), no video.

    uv run python benchmarks/rallies/play_added.py outputs/matches/MATCH... [--fps 50]

Each pair of limits is scored on the folder's windows, those left once the idle ones went: the pipeline adds before that, so
a window dropped since may have held the place then (2 of the fifth match's 8). What the corrections gain: `corrections/bench.py`.
"""

import argparse
import csv
from itertools import product
from pathlib import Path

from volleyball_stats import files, playing, review_answers

# An added window is a started rally's when it lies this near its start.
NEAR_S = 3.0
MIN_S, NEAR_WINDOW_S = (3.0, 2.0, 1.5, 1.0, 0.75), (30.0, 45.0, 60.0, 90.0)


def load(match: Path) -> tuple[list[tuple[int, int]], list[int], int]:
    """The match's windows, the starts the owner gave outside them and the frame the review reached."""
    with open(match / "rallies.csv", encoding="utf-8") as f:
        windows = sorted((int(r["start_frame"]), int(r["end_frame"])) for r in csv.DictReader(f))
    last = max(review_answers.checked(review_answers.log_of(match)), default=0)
    until = max((end for start, end in windows if start <= last), default=0)
    starts = [s["frame"] for s in files.read_json(match / files.ANSWERS, {}).get("split", [])]
    return windows, [s for s in starts if s <= until and not any(a <= s <= b for a, b in windows)], until


def score(match: Path, fps: float) -> tuple[int, int]:
    """How many of the owner's starts an added window holds, and how many added windows hold none."""
    windows, starts, until = load(match)
    times, p, _ = playing.load(match / playing.FILE)
    near = round(NEAR_S * fps)
    new = [w for w in playing.added(windows, fps, times, p) if w not in windows and w[0] <= until]
    return sum(any(a - near <= s <= b + near for a, b in new) for s in starts), sum(not any(a - near <= s <= b + near for s in starts) for a, b in new)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("matches", type=Path, nargs="+")
    parser.add_argument("--fps", type=float, default=50.0)
    args = parser.parse_args()
    matches = [m for m in args.matches if (m / playing.FILE).exists()]
    print(f"{len(matches)} matches, rallies the owner started between two windows: {[len(load(m)[1]) for m in matches]}")
    print("| Play at least | A window within | Rallies added | Windows on none |\n| --- | --- | --- | --- |")
    today = playing.ADD_MIN_S, playing.ADD_NEAR_S
    for playing.ADD_NEAR_S, playing.ADD_MIN_S in product(NEAR_WINDOW_S, MIN_S):
        found, false = (sum(n) for n in zip(*(score(m, args.fps) for m in matches)))
        mark = " (today)" if (playing.ADD_MIN_S, playing.ADD_NEAR_S) == today else ""
        print(f"| {playing.ADD_MIN_S} s | {playing.ADD_NEAR_S:.0f} s{mark} | {found} | {false} |")


if __name__ == "__main__":
    main()
