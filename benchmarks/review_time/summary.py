"""The owner's time in the review, per match, from its `review_time.jsonl` (`volleyball_stats.review_time`).

    uv run python benchmarks/review_time/summary.py [MATCH ...]     # every match with a time log, without one
"""

from __future__ import annotations

import sys
from pathlib import Path
from statistics import median

from volleyball_stats import review_time

MATCHES = Path("outputs/matches")


def clock(seconds: float) -> str:
    m = round(seconds / 60)
    return f"{m // 60} h {m % 60:02d}" if m >= 60 else f"{m} min"


def summary(match: Path) -> str:
    events = review_time.read(match)
    total = review_time.totals(events)
    rows = [f"## {match.name}", "", f"Worked {clock(total['seconds'])} over {len(total['days'])} day(s) ({', '.join(total['days'])})."]
    rows += [f"- {k}: {clock(v)}" for k, v in total["by"].items()]
    per: dict[int, float] = {}
    for e in events:
        if "beat" in e and e["tab"] == "match" and not e.get("busy") and e.get("rally") is not None:
            per[e["rally"]] = per.get(e["rally"], 0.0) + e["beat"]
    if per:
        times = sorted(per.values())
        rows.append(f"- Match tab: {len(per)} rallies seen, median {median(times):.0f} s a rally, the slowest tenth from {times[int(len(times) * 0.9)]:.0f} s")
    saves = [e for e in events if "save" in e]
    checks = sum(len(e.get("checked", [])) for e in saves)
    rows.append(f"- Saves {len(saves)}, rallies checked {checks}, applies {sum(e['save'] == 'apply' for e in saves)}")
    return "\n".join(rows) + "\n"


def main(names: list[str]) -> None:
    matches = [MATCHES / n for n in names] if names else sorted(m for m in MATCHES.iterdir() if (m / review_time.FILE).exists())
    if not matches:
        print("No review time measured yet.")
    for match in matches:
        print(summary(match))


if __name__ == "__main__":
    main(sys.argv[1:])
