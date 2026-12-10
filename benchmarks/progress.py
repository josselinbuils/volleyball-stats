"""How a staged job's bar behaved, read from its log (`outputs/jobs/ID.log`, the last run of each job): each stage's
time, the longest its bar stood still, the share it reached, and how far the time left it told was from the truth.

    uv run python benchmarks/progress.py [LOG ...]   # every log of outputs/jobs by default

A job tells its share every second (`jobs.Stages`): a line is a second. A stage holding for minutes counts nothing
there (`Stages.share_of_stage`); a time left far off is weighted by a last duration that no longer fits.

The update's training (`learn.train`), 10 Dec, on the M4, the two matches filmed there (1649 answered touches, their
ball widths to measure):

| | longest hold | time left off by (median) |
| --- | --- | --- |
| before: no share told | 24:53 of 24:54 | 12:27 |
| now: the touches counted | 0:06 of 14:11 | 0:13 |
"""

import statistics
import sys
from pathlib import Path

from volleyball_stats import jobs


def clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def stages(text: str) -> list[dict]:
    """Each stage of a log in turn: its name, and for each second told its share of the whole, its own (None while it
    counts nothing) and the seconds left (None once told unknown)."""
    found: list[dict] = []
    for line in text.splitlines():
        if line.startswith(jobs.STAGE):
            found.append({"stage": line.removeprefix(jobs.STAGE).strip(), "told": []})
        elif line.startswith(jobs.PROGRESS) and found:
            now = jobs.told(line)
            if "toldLeft" in now:
                found[-1]["told"].append((now["progress"], now.get("part"), None if now.get("late") else now["toldLeft"]))
    return found


def held(told: list[tuple]) -> int:
    """The most seconds in a row without the bar moving: neither the whole's share nor the stage's."""
    longest = run = 0
    for before, now in zip(told, told[1:]):
        run = run + 1 if now[:2] == before[:2] else 0
        longest = max(longest, run)
    return longest


def measures(text: str) -> list[dict]:
    """A log's stages as `report` prints them: `seconds`, the longest hold (`held`), the share of the whole from `first` to
    `last`, whether it counted its work, the seconds its time left was `off` by (told less true, each second it told
    one) and those it told it `unknown`."""
    found = stages(text)
    total = sum(len(s["told"]) for s in found)
    out, before = [], 0
    for s in found:
        told = s["told"]
        if told:
            off = [left - (total - before - k) for k, (_, _, left) in enumerate(told) if left is not None]
            out.append({"stage": s["stage"], "seconds": len(told), "held": held(told), "first": told[0][0], "last": told[-1][0], "counted": any(part for _, part, _ in told), "off": off, "unknown": len(told) - len(off)})
        before += len(told)
    return out


def report(name: str, found: list[dict]) -> str:
    total = sum(s["seconds"] for s in found)
    off = [abs(o) for s in found for o in s["off"]]
    lines = [f"{name}: {clock(total)}, longest hold {clock(max(s['held'] for s in found))}" + (f", time left off by {clock(statistics.median(off))} (median), {clock(max(off))} (worst)" if off else "")]
    for s in found:
        left = f"left off by {clock(statistics.median(abs(o) for o in s['off']))}" if s["off"] else "left unknown"
        lines.append(f"  {s['stage']:16} {clock(s['seconds']):>7}  held {clock(s['held']):>7}  {s['first']:4.0%} -> {s['last']:4.0%}  {left}" + (f", unknown {clock(s['unknown'])}" if s["unknown"] and s["off"] else "") + ("" if s["counted"] else "  (counts nothing)"))
    return "\n".join(lines)


if __name__ == "__main__":
    for path in map(Path, sys.argv[1:]) if sys.argv[1:] else sorted(Path("outputs/jobs").glob("*.log")):
        found = measures(path.read_text(encoding="utf-8", errors="replace"))
        if found:
            print(report(path.stem, found))
