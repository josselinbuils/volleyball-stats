"""The player a touch question's field lists first when the pipeline gave its touch none ("unknown": no player near the
ball), against the player the review kept, on every reviewed match: `Questions.nearest`'s first without the lost tracks
(LOST_S as GAP_S) and with.

    uv run python benchmarks/attribution/unknown.py [--outputs outputs/matches]
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from added import touches  # noqa: E402

from volleyball_stats import attribution, files, review_questions, web  # noqa: E402
from volleyball_stats.review_questions import UNKNOWN, Questions  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--outputs", type=Path, default=Path("outputs/matches"))
    args = parser.parse_args()
    ways = ("no lost track", "lost tracks")
    total: dict[str, Counter] = {way: Counter() for way in ways}
    lost = review_questions.LOST_S
    for match in sorted(m for m in args.outputs.iterdir() if (m / "actions.csv").exists() and (m / "review" / "data.js").exists()):
        fps, rows = touches(match)
        at = {t["frame"]: k for k, t in enumerate(rows)}
        questions = None
        counts: dict[str, Counter] = {way: Counter() for way in ways}
        for r in files.read_csv(match / "actions.csv"):
            if r["type"] in web.NO_PLAYER or not r["team"] or r["identity"] not in UNKNOWN:
                continue
            frame = int(r["frame"])
            k = next((at[f] for f in sorted(range(frame - 3, frame + 4), key=lambda f: abs(f - frame)) if f in at), None)
            if k is None or rows[k]["player"] is None:
                continue
            t = rows[k]
            questions = questions or Questions(match, fps)
            review_questions.LOST_S = attribution.GAP_S
            alone = questions.nearest(frame, r["type"])
            review_questions.LOST_S = lost
            nearest = questions.nearest(frame, r["type"])
            for way, listed in zip(ways, (alone, nearest)):
                counts[way]["no ball" if not listed else "right" if listed[:1] == [t["player"]] else "wrong"] += 1
        for name in counts:
            total[name] += counts[name]
        print(f"{match.name}: " + ", ".join(f"{way} {dict(c)}" for way, c in counts.items()))
    for name, c in total.items():
        print(f"{name:14} {sum(c.values())} touches: right {c['right']}, wrong {c['wrong']}, no ball {c['no ball']}")


if __name__ == "__main__":
    main()
