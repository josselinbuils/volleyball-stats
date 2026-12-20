"""Which touches the review should ask who made ("close", `review_questions.doubtful`): the learned order's share for its
pick (`ranker.sure`, fit with each match held out in turn on the others and the school clips) against the boxes' gap
(attribution.DOUBT, actions.csv's `gap`), on every touch answered in the reviewed matches: how many each doubts and how
many of them were picked wrong.

    uv run --group bench python benchmarks/attribution/doubts.py [--outputs outputs/matches]

The poses come from outputs/benchmarks/ranker/, as ranker.py keeps them (about a second a touch where none is yet).
"""

import argparse
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ranker as order  # noqa: E402

from volleyball_stats import attribution, files, learn, ranker, review_questions  # noqa: E402

SHARES = (0.5, 0.6, 0.7, 0.8, 0.9)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--outputs", type=Path, default=Path("outputs/matches"))
    args = parser.parse_args()
    order.CACHE.mkdir(parents=True, exist_ok=True)
    given = [tuple(map(Path, m.split(os.pathsep))) for m in learn.answered(args.outputs)]
    clips = [c for c in ("side_club", "side_long", "side_holdout") if all(Path(f"outputs/benchmarks/{k}/{c}_{k}.csv").exists() for k in ("players", "ball"))]
    data = [d for m in given for d in order.from_match(*m)] + [d for c in clips for d in order.from_clip(c)]
    rows = []
    for folder, *_ in given:
        mine = lambda d: order.own(d, folder)  # noqa: E731
        model = ranker.fit(order.trainable([d for d in data if not mine(d)]))
        gaps = {int(r["frame"]): float(r["gap"]) if r.get("gap") else None for r in files.read_csv(folder / "actions.csv")}
        for d in filter(mine, data):
            scored = None if d["x"] is None else ranker.scores(model, d["x"])
            pick = 0 if scored is None else int(scored.argmax())
            rows.append({"match": folder.name, "sure": 1.0 if scored is None else ranker.sure(scored), "gap": gaps.get(d["frame"]), "wrong": not d["right"][pick]})
    wrong = sum(r["wrong"] for r in rows)
    print(f"{len(rows)} touches answered, {wrong} picked wrong by the order held out")

    def line(name: str, doubted: list[dict]) -> str:
        hit = sum(r["wrong"] for r in doubted)
        return f"  {name:16} doubted {len(doubted):5}, wrong {hit:4} ({hit / max(1, len(doubted)):.0%} of them, {hit / max(1, wrong):.0%} of the wrong picks)"

    print(line(f"gap < {attribution.DOUBT}", [r for r in rows if r["gap"] is not None and r["gap"] < attribution.DOUBT]))
    for s in SHARES:
        print(line(f"sure < {s}" + (" (SURE)" if s == review_questions.SURE else ""), [r for r in rows if r["sure"] < s]))
    by = defaultdict(list)
    for r in rows:
        by[r["match"]].append(r)
    for name, found in by.items():
        gap = [r for r in found if r["gap"] is not None and r["gap"] < attribution.DOUBT]
        sure = [r for r in found if r["sure"] < review_questions.SURE]
        print(f"{name}: {len(found)} touches, {sum(r['wrong'] for r in found)} wrong; gap {len(gap)} doubted, {sum(r['wrong'] for r in gap)} wrong; "
              f"sure {len(sure)}, {sum(r['wrong'] for r in sure)}")


if __name__ == "__main__":
    main()
