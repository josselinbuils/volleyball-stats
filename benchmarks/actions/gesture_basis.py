"""The main axes of what the gesture stage's video model sees round the ball (`gesture.BASIS`, in the repository): what each
view keeps of its 1,024 numbers a place. Found once, on a sample of the views of the matches beside MATCH that are fully checked;
everything trained on what is kept (the caches, the weights) is to be made again after a change of it.

    uv run python benchmarks/actions/gesture_basis.py MATCH [--every 40] [--out FILE]

Without --out, only tells how much of what is seen the axes in place keep, against the best ones here.
"""

import argparse
from pathlib import Path

import numpy as np

from volleyball_stats import attribution, decode, files, gesture, gesture_training, rallies


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("match", type=Path)
    parser.add_argument("--every", type=int, default=40, help="One view in so many")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    look = gesture.eye(gesture.device(), whole=True)
    count, total, square = 0, 0.0, 0.0
    for match, video in gesture_training.sources(args.match):
        rows = attribution.read_players(match / "players.csv")
        seen = gesture.views(files.read_windows(match / "rallies.csv"), rallies.load_track(match / "ball.csv"), rows, decode.fps(video), decode.size(video))
        for part, clips in gesture.cut(video, seen, range(0, len(seen.middles), args.every)):
            x = look(clips, seen.balls[part]).astype(np.float64)
            x = x.reshape(-1, x.shape[-1])
            count, total, square = count + len(x), total + x.sum(0), square + x.T @ x
        print(f"{match.name}: {count:,} places", flush=True)
    middle = total / count
    spread = square / count - np.outer(middle, middle)
    axes = np.linalg.eigh(spread)[1][:, ::-1][:, : gesture.AXES]
    kept = np.load(gesture.BASIS)["axes"].astype(np.float64)
    for name, basis in (("the best here", axes), ("in place", kept / np.linalg.norm(kept, axis=0))):
        print(f"{name}: {np.trace(basis.T @ spread @ basis) / np.trace(spread):.1%} of what is seen kept on {gesture.AXES} axes")
    if args.out:
        # What is kept has a spread of 1 over all its axes, their own sizes left as they are.
        size = np.sqrt(np.trace(axes.T @ spread @ axes) / gesture.AXES)
        np.savez_compressed(args.out, middle=middle.astype(np.float32), axes=(axes / size).astype(np.float16))


if __name__ == "__main__":
    main()
