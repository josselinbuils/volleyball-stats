"""Viewers' reports of what is wrong in a match page's moments (web.py --feedback), from the hosting's
log: one JSON object a line, the body the page sent in its "report". Listed by match, then time.

    scp -i ~/.ssh/KEY root@SERVER:/PATH/volleyball-stats/feedback/feedback.log outputs/feedback/feedback.log
    uv run python -m volleyball_stats.feedback outputs/feedback/feedback.log
"""

import argparse
import json
import math
import shlex
import subprocess
import threading
import time
from pathlib import Path, PurePosixPath

from volleyball_stats import files
from volleyball_stats.matches import PUBLISH, ssh_options

# The hostings' reports are fetched this often, in seconds, while the app runs.
EVERY_S = 10 * 60
# A hosting's copy or emptying of its log stops after this many seconds: a stalled connection never holds the fetch.
FETCH_S = 120
# In outputs/feedback: the last fetch's time ("at"), for a server started again to wait out the rest of EVERY_S.
FETCHED = "fetched.json"
# One fetch at a time (the timer's and the user's).
fetching = threading.Lock()


def merge(report: dict, later: dict) -> dict:
    """`report` completed by `later`, the same report (`id`) sent again with details: what it says
    replaces the flag's empty kind and comment."""
    return {**report, **{k: v for k, v in later.items() if k != "received" and v not in (None, "") and not (k == "kind" and v == "flag")}}


# A report's text fields, cut to this many characters (the page sends 2 KB at most).
LONGEST = 2000


def clean(report: dict) -> dict | None:
    """`report` as the page sends it, from the public endpoint: its known fields of the right type alone, None without a
    match. A crafted one never stops the review that reads it."""
    finite = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)  # noqa: E731
    whole = lambda v: v if isinstance(v, int) and not isinstance(v, bool) else None  # noqa: E731
    text = lambda v: v[:LONGEST] if isinstance(v, str) else None  # noqa: E731
    if not isinstance(report.get("match"), str):
        return None
    out = {k: text(report.get(k)) for k in ("match", "page", "kind", "shown", "comment") if k in report}
    for key in ("time", "real"):
        if finite(report.get(key)):
            out[key] = report[key]
    if isinstance(report.get("id"), str) and 0 < len(report["id"]) <= 64:
        out["id"] = report["id"]
    if "rally" in report:
        out["rally"] = whole(report["rally"])
    clip = report.get("clip")
    if "clip" in report:
        ok = isinstance(clip, dict) and finite(clip.get("time"))
        out["clip"] = {"time": clip["time"], "type": text(clip.get("type")), "team": whole(clip.get("team")), "player": whole(clip.get("player")), "name": text(clip.get("name"))} if ok else None
    return out


def read(path: Path) -> list[dict]:
    """The reports of the log at `path`, each with its "received" time, a report's details sent after
    its one-tap flag (same `id`) merged into it; lines that are no report (sent by hand, cut) skipped."""
    out: list[dict] = []
    by_id: dict[str, int] = {}
    # By its line ends alone: a comment's U+2028 is no new line.
    for line in path.read_text(encoding="utf-8", errors="replace").split("\n"):
        try:
            entry = json.loads(line)
            report = json.loads(entry["report"])
            report = clean(report) if isinstance(report, dict) else None
        except (ValueError, KeyError, TypeError, OverflowError):
            continue
        if report is None:
            continue
        report = {**report, "received": got if isinstance(got := entry.get("received"), str) else None}
        if report.get("id") in by_id:
            out[by_id[report["id"]]] = merge(out[by_id[report["id"]]], report)
        else:
            if report.get("id"):
                by_id[report["id"]] = len(out)
            out.append(report)
    return out


def fetch(folder: Path, upload: str, key: str) -> Path | None:
    """The hosting's report log (beside the site of `upload`, publish.json's "root@HOST:.../site/")
    copied to `folder`/feedback-DATE.log, which the review reads, then what was copied removed online; None when it
    holds nothing. The copy is kept before the log is emptied."""
    host, site = upload.split(":", 1)
    online = str(PurePosixPath(site.rstrip("/")).parent / "feedback" / "feedback.log")
    ssh = ssh_options(key)
    folder.mkdir(parents=True, exist_ok=True)
    # Never one already there: two hostings fetched within the same second.
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = next(t for n in range(1000) if not (t := folder / f"feedback-{stamp}{f'-{n}' if n else ''}.log").exists())
    subprocess.run(["scp", *ssh, f"{host}:{online}", str(target)], check=True, capture_output=True, timeout=FETCH_S)
    if not target.stat().st_size:
        target.unlink()
        return None
    # Only the bytes copied leave: a report sent since stays for the next fetch (nginx appends to the same file).
    log, size = shlex.quote(online), target.stat().st_size
    subprocess.run(["ssh", *ssh, host, f'tail -c +{size + 1} {log} > {log}.rest && cat {log}.rest > {log}; rm -f {log}.rest'], check=True, capture_output=True, timeout=FETCH_S)
    return target


def said(report: dict) -> str:
    """What tells a report from another: its `id`, or when and where it was sent for one without (an older page's)."""
    return str(report.get("id") or f"{report.get('received')}:{report.get('time')}")


def last_fetch(outputs: Path) -> float:
    """When the hostings' reports were last fetched (`fetch_all`), 0 if never."""
    try:
        at = json.loads((outputs / "feedback" / FETCHED).read_text(encoding="utf-8")).get("at")
    except (OSError, ValueError, AttributeError):
        return 0.0
    return float(at) if isinstance(at, (int, float)) and math.isfinite(at) else 0.0


def fetch_all(outputs: Path) -> dict[str, int]:
    """Every hosting's reports (the publish.json of the matches in `outputs`) fetched (`fetch`); how many new ones each match
    there got, by the name it has now (a report may carry a former one): a report's details sent after its flag is not
    new. Those fetched before a hosting fails are counted: `fetch` empties the log online."""
    with fetching:
        hostings, names = set(), {}
        for match in sorted((outputs / "matches").glob("*/")):
            names.update({alias: match.name for alias in files.aliases(match)})
            names[match.name] = match.name
            try:
                config = json.loads((match / PUBLISH).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(config, dict) and config.get("upload") and config.get("key"):
                hostings.add((config["upload"], config["key"]))
        if not hostings:
            return {}
        folder = outputs / "feedback"
        known = {said(r) for log in folder.glob("*.log") for r in read(log)}
        logs: list[Path] = []
        got: dict[str, int] = {}
        try:
            for upload, key in sorted(hostings):
                log = fetch(folder, upload, key)
                if log:
                    logs.append(log)
        finally:
            for report in (r for log in logs for r in read(log)):
                name = names.get(str(report.get("match")))
                if name and said(report) not in known:
                    known.add(said(report))
                    got[name] = got.get(name, 0) + 1
            folder.mkdir(parents=True, exist_ok=True)
            files.write_text(folder / FETCHED, json.dumps({"at": time.time()}) + "\n")
        return got


def watch(outputs: Path, got=lambda found: None) -> None:
    """Fetches every EVERY_S (`fetch_all`), the first once EVERY_S passed since the last (a server started again fetches
    none at once), telling `got` what came; a failure (offline) waits for the next."""
    time.sleep(max(0.0, last_fetch(outputs) + EVERY_S - time.time()))
    while True:
        try:
            found = fetch_all(outputs)
            if found:
                got(found)
        except Exception as error:  # noqa: BLE001
            print(f"reports fetch failed: {error}", flush=True)
        time.sleep(EVERY_S)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("log", type=Path, help="The hosting's feedback.log")
    args = parser.parse_args()
    reports = read(args.log)
    for match in sorted({str(r.get("match")) for r in reports}):
        print(f"== {match}")
        for r in sorted((r for r in reports if str(r.get("match")) == match), key=lambda r: r.get("time") or 0):
            t = float(r.get("time") or 0)
            rally = "" if r.get("rally") is None else f"rally {r['rally'] + 1}"
            comment = f" — {r['comment']}" if r.get("comment") else ""
            print(f"{int(t // 60)}:{t % 60:04.1f}  {rally:9}  {r.get('kind', '?'):7}  {r.get('shown', '')}{comment}")
    print(f"{len(reports)} reports")


if __name__ == "__main__":
    main()
