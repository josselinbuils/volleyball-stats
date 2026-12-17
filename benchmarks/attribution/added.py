"""The player the review guesses for a touch added in its Match tab (`Questions.nearest`, then the editor's `notTwice`):
how often its team's first is the player the review kept, on every reviewed match's added touches but serves (theirs
come from the rotation), before (no lost track, the nearest list as given) and as it stands.

    uv run python benchmarks/attribution/added.py [--outputs outputs/matches]
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from volleyball_stats import attribution, identity, review_questions
from volleyball_stats.review_questions import Questions


def not_twice(nearest: list[str], kind: str, before: dict | None, after: dict | None) -> list[str]:
    """The editor's `notTwice` (helpers/report.ts): the players of the touches either side last, a block aside."""
    again = {None if not before or before["type"] == "block" else before["player"], None if kind == "block" or not after else after["player"]}
    return [p for p in nearest if p not in again] + [p for p in nearest if p in again]


def touches(match: Path) -> tuple[float, list[dict]]:
    """The match's frame rate and its reviewed touches in order, each with its rally, type and player ("TEAM:IDENTITY", by its name), from the review's data.js."""
    text = (match / "review" / "data.js").read_text(encoding="utf-8")
    data = json.loads(text[text.index("{") : text.rindex("}") + 1])
    given = identity.named(identity.read_identities(match / "identities.csv"), identity.read_names(match))
    of = {(team, g["name"]): f"{team}:{n}" for (team, n), g in given.items() if g.get("name")}
    out = []
    for c in sorted(data["contacts"], key=lambda c: c["f"]):
        who = data["people"].get(str(c.get("person")), {})
        out.append({"frame": c["f"], "rally": c["rally"], "type": c["type"], "team": c["team"], "player": of.get((who.get("team"), who.get("name")))})
    return data["fps"], out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--outputs", type=Path, default=Path("outputs/matches"))
    args = parser.parse_args()
    lost = review_questions.LOST_S
    total = {"before": Counter(), "now": Counter()}
    for match in sorted(m for m in args.outputs.iterdir() if (m / "identity_answers.json").exists() and (m / "review" / "data.js").exists()):
        added = {a["frame"] for a in json.loads((match / "identity_answers.json").read_text(encoding="utf-8")).get("added", [])}
        if not added:
            continue
        fps, rows = touches(match)
        questions = Questions(match, fps)
        counts = {"before": Counter(), "now": Counter()}
        for k, t in enumerate(rows):
            if t["frame"] not in added or t["type"] == "serve" or t["player"] is None:
                continue
            before = rows[k - 1] if k and rows[k - 1]["rally"] == t["rally"] else None
            after = rows[k + 1] if k + 1 < len(rows) and rows[k + 1]["rally"] == t["rally"] else None
            for name, gone, rule in (("before", attribution.GAP_S, False), ("now", lost, True)):
                review_questions.LOST_S = gone
                nearest = questions.nearest(t["frame"], t["type"])
                mine = [p for p in (not_twice(nearest, t["type"], before, after) if rule else nearest) if p.startswith(f"{t['team']}:")]
                counts[name]["no ball" if not nearest else "first" if mine[:1] == [t["player"]] else "listed" if t["player"] in mine else "not listed"] += 1
        review_questions.LOST_S = lost
        for name in counts:
            total[name] += counts[name]
        print(f"{match.name}: before {dict(counts['before'])}, now {dict(counts['now'])}")
    for name, c in total.items():
        print(f"{name:6} {sum(c.values())} touches: first {c['first']}, listed lower {c['listed']}, not listed {c['not listed']}, no ball {c['no ball']}")


if __name__ == "__main__":
    main()
