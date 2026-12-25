"""The sets sent over the net retyped attacks or relances (`actions.sent_over`), replayed on every reviewed match: each touch of
the pipeline as typed before the rule (gesture.json: actions.csv holds the rule's result) with its type before and after,
against the type the review kept (its touch within 3 frames). A match without gesture.json is left out.

    uv run python benchmarks/actions/over.py [--outputs outputs/matches]
"""

import argparse
from collections import Counter
from pathlib import Path

from volleyball_stats import actions, files, gesture, web


def kept(match: Path) -> tuple[float, dict[int, str]]:
    """The match's frame rate and the review's type by frame, from its data.js."""
    data = web.page_data(match / "review")
    return data["fps"], {int(c["f"]): c["type"] for c in data["contacts"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--outputs", type=Path, default=Path("outputs/matches"))
    args = parser.parse_args()
    total = Counter()
    for match in sorted(m for m in args.outputs.iterdir() if (m / gesture.FILE).exists() and (m / "net.csv").exists() and (m / "review" / "data.js").exists()):
        fps, truth = kept(match)
        typed = [(c["frame"], c["x"], c["y"], c["type"], c["side"]) for c in files.read_json(match / gesture.FILE)["contacts"] if c["type"] != "none"]
        crossings = sorted(int(r["frame"]) for r in files.read_csv(match / "net.csv"))
        counts = Counter()
        for before, after in zip(typed, actions.sent_over(typed, crossings, fps)):
            if before[3] == after[3]:
                continue
            frame = before[0]
            right = next((truth[f] for f in sorted(range(frame - 3, frame + 4), key=lambda f: abs(f - frame)) if f in truth), None)
            counts["gained" if right == after[3] else "lost" if right == before[3] else "wrong either way"] += 1
            counts[f"kept {right}"] += 1
        total.update(counts)
        print(f"{match.name}: {dict(sorted(counts.items()))}")
    print(f"all: {dict(sorted(total.items()))}")


if __name__ == "__main__":
    main()
