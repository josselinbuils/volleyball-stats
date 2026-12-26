"""Copies of what cannot be made again (the review's answers, names and comments, the match's results, and beside the
matches the courts and their clicks, the roster, the lenses, the club the app edits, the viewers' reports, the models
trained on the reviewed matches) on the hosting
server, outside its website: ROOT/COPY/MATCH/ and ROOT/COPY/<what sits beside>, a copy per hour something changed
(`copy_id`). A copy starts as the one before hard-linked on the server (`snapshot`), so each holds every match while only
what changed is uploaded and takes room. A match's files replace the copy's (`--delete`); what sits beside the matches is
shared by the machines, each file the newest of both and none removed (`--update`). The last KEEP copies are kept (or
as many as the server's settings.json says), and each match's newest however old. Each machine keeps how its last copy
went in outputs/backup_state.json (`state`). The video is too big for that server.

    uv run python -m volleyball_stats.backup outputs/matches/2026-10-29-aspom-1-vs-aspom-2

goes through `sync.push`, as the app does. The app's "Site" tab restores a match or what sits beside the matches from
any copy (`server.restore`).
"""

import argparse
import fnmatch
import hashlib
import json
import os
import re
import shlex
import subprocess
import time
from collections.abc import Callable, Iterable, Iterator
from datetime import datetime
from pathlib import Path

from volleyball_stats import files, matches, tables, transfer

ROOT = "/root/backups/volleyball-stats"
# Old copies of the results, the pages built from them (the review's links the video), half-written files, the review's
# marker of a page waiting for its pictures (review.STALE_PHOTOS), made and removed as it builds. The films go (a few MB each):
# a machine that pulls the match gets them, and its upload keeps them online.
# The caches of players.csv and ball.csv (`tables`), made again where read.
# Per machine (`sync`): the server's version of the match this machine's copy started from.
STATE = ".sync.json"
# "tracking_parts": a stopped tracking pass (`resume.FOLDER`, not imported: it loads torch), this machine's alone.
# ".~tmp~": rsync's --delay-updates folder, left by a copy cut off.
SKIP = ("backup-*", "review", "site", "photo_moments", ".*.tmp", ".~tmp~", "photos_stale", "tracking_parts", STATE, *tables.CACHES)
# What sits beside the matches in the outputs folder, copied with each match and on its own (`backup_shared`).
# "learned": the models trained on the reviewed matches (`playing.WEIGHTS`, `gesture.WEIGHTS`, 345 and 5 MB: a machine with no card gets them made).
# The videos' password (`matches.PASSWORD`): either machine uploads a match with its video.
SHARED = ("courts", "court", "roster.json", "players", "lens.json", "lenses", "club", "feedback", "learned", matches.PASSWORD)
REMOTE = Path(__file__).with_name("backup_remote.py")
# How this machine's last copies went.
STATE_FILE = "backup_state.json"
KEEP = 30
ASIDE_DAYS = 30
# Left free on the server after a copy or an upload at least: it also runs the owner's websites. What goes up is
# measured first (`sent_bytes`); a fixed 5 GB floor (1 Nov) refused hourly copies of 0.01-0.1 GB once an upload of video
# copies had taken the room (15 Nov).
MARGIN_GB = 1.0
# A line of rsync's --itemize-changes for a file going up.
SENDS = re.compile(r"^<f\S* (.+)$")
TIMEOUT_S = 3600
# rsync: a file vanished while it read the folder (the review writing); the next copy takes it. The Mac's openrsync says it
# as a file it could not open.
VANISHED = 24
# A copy's name: its day, and its hour since copies are hourly (the daily ones before have none).
COPY = re.compile(r"\d{4}-\d{2}-\d{2}(T\d{2})?")


def vanished(stderr: str) -> bool:
    lines = [line for line in stderr.splitlines() if line.strip()]
    return bool(lines) and all("No such file or directory" in line for line in lines)


def copy_id(now: float | None = None) -> str:
    """The copy a backup made now goes into: one per hour, the later backups of that hour updating it."""
    return time.strftime("%Y-%m-%dT%H", time.localtime(now))


def shared(outputs: Path) -> list[Path]:
    return [outputs / name for name in SHARED if (outputs / name).exists()]


def sources(match: Path) -> list[Path]:
    """What is copied, each landing under its name: the match's folder and what sits beside it."""
    return [match, *shared(files.root(match))]


# Copied, but no change of their own: the review's time log (`review_time.FILE`, a line every 10 s while a match is open)
# and the viewers' reports (`review_server.FEEDBACK`), with when they were last fetched (`feedback.FETCHED`, every 10
# minutes). Else just looking at a match changed it, and the other machine's newer copy turned into a "changed on both
# sides" choice; and a copy went up every hour for nothing, pushing the older ones out.
QUIET = ("review_time.jsonl", "feedback.log", "fetched.json")
# Copied and counted, but made again by the app from the rest, so no change either when rewritten: the pictures' scores and
# appearances, a card's picture and the moments offered for it (the one picked is in photo_choices.json), the numbers
# read on the pictures, the looks guessed from the cards (`pictures`, `jerseys`, `likeness`, not imported: they load
# the models). Made again under a new code, opening a match changed it (Avia, 9 Dec).
DERIVED = ("photo_scores.json", "photo_vectors.npz", "photo_candidates.json", "photo_shown.json", "jersey_pictures.json", "likeness_seen.json")


def copied(paths: list[Path]) -> Iterator[str]:
    """The files copied from `paths`, but QUIET's."""
    skipped = lambda name: any(fnmatch.fnmatch(name, p) for p in SKIP)  # noqa: E731
    for path in paths:
        for folder, dirs, names in os.walk(path) if path.is_dir() else [(str(path.parent), [], [path.name])]:
            dirs[:] = [d for d in dirs if not skipped(d)]
            for name in names:
                if not skipped(name) and name not in QUIET and not os.path.islink(os.path.join(folder, name)):
                    yield os.path.join(folder, name)


def signature(paths: list[Path], derived: bool = False) -> tuple[int, float, str]:
    """The number of files copied from `paths` (but QUIET's), the latest time one changed (but DERIVED's) and what they hold
    (`held_by`, but DERIVED's): any change of the owner's moves it, even one timed before the latest (a file from a machine
    whose clock is ahead). With `derived`, theirs too: what a state written before 10 Dec holds (`sync.changed`)."""
    every = list(copied(paths))
    owned = [p for p in every if derived or os.path.basename(p) not in DERIVED]
    # By their paths in the one folder given: the same once it is renamed.
    root = paths[0] if len(paths) == 1 else Path(os.path.commonpath(paths)) if paths else Path()
    return len(every), max((os.path.getmtime(p) for p in owned), default=0.0), held_by(owned, root)


def held_by(paths: Iterable[str], root: Path) -> str:
    """What the files `paths` hold, each by its path from `root`, size and time: any one replaced moves it."""
    held = sorted((os.path.relpath(p, root), s.st_size, s.st_mtime_ns) for p in paths if (s := os.stat(p)))
    return hashlib.sha256(json.dumps(held).encode()).hexdigest()[:16]


def listing_of(match: Path) -> str:
    """What `match` holds (`held_by`), every file copied."""
    return held_by(copied([match]), match)


def newest(held: dict[str, set[str]]) -> dict[str, str]:
    """Each match's newest copy, by name: the one a pull brings."""
    return {name: day for day in sorted(held) for name in held[day]}


def stale(held: dict[str, set[str]], keep: int = KEEP) -> list[str]:
    """The copies of `held` (each copy's matches) to remove: those neither among the last `keep` nor holding a match's
    newest copy, a match nobody copies for a while keeping its last one."""
    days = sorted(held)
    kept = set(days[-keep:]) | set(newest(held).values())
    return [d for d in days if d not in kept]


def listing(root: str) -> str:
    """The server's command telling its free room, the settings the machines share, then its copies and their matches
    (`listed`); only root reads them: they hold real names and pictures."""
    return (
        f"mkdir -p {root} && chmod 700 {root} && df -Pk {root} | tail -1 && (cat {root}/settings.json 2>/dev/null || echo '{{}}') | tr -d '\\n'"
        f" && echo && cd {root} && ls -1d */ */*/source.json 2>/dev/null; true"
    )


def listed(text: str) -> tuple[float, dict, dict[str, set[str]]]:
    """The free GB, the shared settings and each copy's matches, from `listing`'s output."""
    lines = text.splitlines()
    return int(lines[0].split()[3]) / 1024**2, json.loads(lines[1] or "{}"), held("\n".join(lines[2:]))


def kept(settings: dict) -> int:
    """How many copies the server keeps, besides each match's newest: its settings' `keep`, else KEEP."""
    keep = settings.get("keep")
    return keep if isinstance(keep, int) and keep >= 1 else KEEP


def held(listing: str) -> dict[str, set[str]]:
    """Each copy's matches, from the server's `ls -1d COPY/ COPY/MATCH/source.json` lines."""
    found: dict[str, set[str]] = {}
    for line in listing.splitlines():
        parts = line.strip().strip("/").split("/")
        if parts and COPY.fullmatch(parts[0]):
            found.setdefault(parts[0], set())
            if len(parts) == 3 and parts[2] == "source.json":
                found[parts[0]].add(parts[1])
    return found


def snapshot(host: str, ssh: list[str], root: str, day: str, previous: str) -> None:
    """The copy `day` started on the server as the `previous` one, hard-linked (backup_remote.py): nothing uploaded, no
    room taken."""
    command = "python3 - " + " ".join(shlex.quote(a) for a in (root, day, previous))
    subprocess.run([*ssh, host, command], input=REMOTE.read_text(encoding="utf-8"), check=True, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")


def rsync_command(paths: list[Path], host: str, ssh: list[str], root: str, day: str, merge: bool = False) -> list[str]:
    """The copy `day` from `paths`, only the files changed since the copy it started as going up, put in place together
    at the end, the files gone removed after them (`--delay-updates`, `--delete-after`: a copy cut off keeps its files as
    they were). A match's files replace the copy's;
    with `merge` (what sits beside the matches, shared by the machines) each file goes up only if newer, none removed."""
    return [
        "rsync", "-rt", "--delay-updates", *(["--update"] if merge else ["--delete-after"]), *[f"--exclude={p}" for p in SKIP],
        "-e", shlex.join(ssh), *map(str, paths), f"{host}:{root}/{day}/",
    ]  # fmt: skip


def times_of(outputs: Path) -> dict[str, list[int]]:
    """What sits beside the matches, each file's size and time by its path."""
    return {Path(p).relative_to(outputs).as_posix(): [s.st_size, s.st_mtime_ns] for p in copied(shared(outputs)) if (s := os.stat(p))}


def ahead(outputs: Path) -> None:
    """What was edited here since it was last sent or brought timed after what it was then: on a clock running late, the
    edit would pass for the older of the two, and the server's replace it (`--update`)."""
    for path, (_, at) in (state(outputs)["times"] or {}).items():
        file = outputs / path
        if file.exists() and (stat := file.stat()).st_mtime_ns < at:
            os.utime(file, ns=(stat.st_atime_ns, at + 10**9))


def state(outputs: Path) -> dict:
    """How this machine's last copies went: `at` the last made, `error` why the last one failed (None when it went),
    `shared` the signature of what sits beside the matches as last sent or brought and `times` its files' (`times_of`),
    `verified` the last check of the copies and `problems` what it found."""
    path = outputs / STATE_FILE
    return {"at": None, "error": None, "shared": None, "times": None, "verified": None, "problems": [], **(files.read_json(path, {}))}


def shared_changed(outputs: Path) -> bool:
    """Whether what sits beside the matches changed here since it was last sent or brought."""
    return list(signature(shared(outputs))) != state(outputs)["shared"]


def note(outputs: Path, **changes) -> None:
    files.write_text(outputs / STATE_FILE, json.dumps({**state(outputs), **changes}) + "\n")


def backup(match: Path, root: str | None = None) -> None:
    """Copies `match` and what sits beside it to the server of its publish.json; raises what went wrong. `sync.push`
    calls it, under the match's claim."""
    root = root or ROOT
    copy(files.root(match), [match], sources(match)[1:], json.loads((match / matches.PUBLISH).read_text(encoding="utf-8")), match.name, root)


def backup_shared(outputs: Path, config: dict, root: str | None = None) -> None:
    """Copies what sits beside the matches to the server of `config` (`upload`, `key`): no match needs to be open."""
    root = root or ROOT
    copy(outputs, [], shared(outputs), config, None, root)


def copy(outputs: Path, own: list[Path], beside: list[Path], config: dict, name: str | None, root: str) -> None:
    """`own` (a match's folder, its files replacing the copy's) and `beside` (merged) copied into this hour's copy, started
    as the one before; then the copies past the kept count removed. How it went noted in outputs/backup_state.json."""
    sent, times = list(signature(shared(outputs))), times_of(outputs)
    try:
        upload(own, beside, config, name, root)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        note(outputs, error=str(error) or type(error).__name__)
        raise
    note(outputs, at=datetime.now().isoformat(timespec="seconds"), error=None, shared=sent, times=times)


def dry_run(command: list[str]) -> list[str]:
    """`command` (rsync's) as a dry run telling each file it would move (--itemize-changes); its options before the
    paths, as the Mac's openrsync wants them."""
    return [command[0], "--dry-run", "--itemize-changes", *command[1:]]


def sent_bytes(itemized: str, here: Callable[[str], Path | None]) -> int:
    """The bytes of the files a dry run (`dry_run`'s output) sends up, each file found here by `here`(its name there)."""
    total = 0
    for line in itemized.splitlines():
        found = SENDS.match(line)
        path = found and here(found[1])
        if path and path.is_file():
            total += path.stat().st_size
    return total


def within(paths: list[Path]) -> Callable[[str], Path | None]:
    """A name rsync gives a file of `paths` (copied as folders, without a trailing slash) to its place here."""
    return lambda name: next((p.parent / name for p in paths if name == p.name or name.startswith(f"{p.name}/")), None)


def room(free_gb: float, need: int) -> None:
    """RuntimeError when sending `need` bytes would leave under MARGIN_GB of the server's `free_gb`."""
    if free_gb - need / 1024**3 < MARGIN_GB:
        raise RuntimeError(f"{need / 1024**3:.1f} GB to send, {free_gb:.1f} GB free on the server")


def free_gb(config: dict, folder: str) -> float:
    """The GB free on the server where `folder` is."""
    return int(there(config, f"df -Pk {shlex.quote(folder)} | tail -1").split()[3]) / 1024**2


def upload(own: list[Path], beside: list[Path], config: dict, name: str | None, root: str) -> None:
    host, ssh = connection(config)
    day = copy_id()

    free, settings, days = listed(there(config, listing(root)))
    # A later copy already there (the other machine's clock ahead, an hour turned): the newest copies are the ones read.
    day = max([day, *days])
    before = [d for d in sorted(days) if d < day]
    # What the copy adds: the files changed since the copy it starts as, measured against that one.
    start = day if day in days or not before else before[-1]
    need = 0
    for paths, merge in ((own, False), (beside, True)):
        if paths:
            dry = subprocess.run(transfer.local(dry_run(rsync_command(paths, host, ssh, root, start, merge))), capture_output=True, text=True, timeout=TIMEOUT_S, encoding="utf-8", errors="replace")
            if dry.returncode not in (0, VANISHED) and not vanished(dry.stderr):
                raise RuntimeError(dry.stderr.strip() or f"rsync: {dry.returncode}")
            need += sent_bytes(dry.stdout, within(paths))
    room(free, need)
    if before and day not in days:
        snapshot(host, ssh, root, day, before[-1])
        days[day] = set(days[before[-1]])
    for _ in range(3):
        for paths, merge in ((own, False), (beside, True)):
            if not paths:
                continue
            run = subprocess.run(transfer.local(rsync_command(paths, host, ssh, root, day, merge)), capture_output=True, text=True, timeout=TIMEOUT_S, encoding="utf-8", errors="replace")
            if run.returncode not in (0, VANISHED) and not vanished(run.stderr):
                raise RuntimeError(run.stderr.strip() or f"rsync: {run.returncode}")
        # A copy made from this one meanwhile (the next hour's, the other machine's) holds what was there before: sent again into it.
        _, _, now = listed(there(config, listing(root)))
        later = [d for d in now if d > day]
        if not later:
            break
        days, day = now, max(later)
    days.setdefault(day, set()).update([name] if name else [])
    old = stale(days, kept(settings))
    there(config, tidy(root, day, old))


def tidy(root: str, day: str, old: list[str]) -> str:
    """The server's command ending a copy: the copy `day`'s folder touched (its time is its last save's, `server.copies`, the
    hour naming it only its first's), the `old` copies removed, and a match's copy set aside by "Celle d'ici"
    (`sync_remote.ASIDE`) once ASIDE_DAYS old: the dated copies it shares files with gone, it holds a whole match."""
    gone = "; rm -rf " + " ".join(shlex.quote(f"{root}/{d}") for d in old) if old else ""
    aside = f"; find {shlex.quote(f'{root}/aside')} -mindepth 1 -maxdepth 1 -mtime +{ASIDE_DAYS} -exec rm -rf {{}} + 2>/dev/null; true"
    return f"touch {shlex.quote(f'{root}/{day}')}{gone}{aside}"


def connection(config: dict) -> tuple[str, list[str]]:
    """The server's host and the ssh command reaching it, from a publish.json's `upload` and `key`."""
    return config["upload"].split(":")[0], ["ssh", *matches.ssh_options(config["key"])]


def there(config: dict, command: str, timeout: float = 60, given: str | None = None) -> str:
    """What `command` prints on the server, `given` its standard input; RuntimeError with the reason it failed."""
    host, ssh = connection(config)
    run = subprocess.run([*ssh, host, command], input=given, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
    if run.returncode:
        raise RuntimeError(run.stderr.strip() or f"ssh: {run.returncode}")
    return run.stdout


def rename_copies(match: Path, old: str, root: str | None = None) -> None:
    """The copies of the match `old`, now `match`, under its new name, for the next copy to link to their files; none without a
    publish.json, which backups need."""
    root = root or ROOT
    path = match / matches.PUBLISH
    if not path.exists():
        return
    host, ssh = connection(json.loads(path.read_text(encoding="utf-8")))
    subprocess.run([*ssh, host, rename_command(root, old, match.name)], check=True, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")


def rename_command(root: str, old: str, new: str) -> str:
    """The shell command moving each copy's folder `old` to `new`, and its claim (`sync`)."""
    claims = shlex.quote(f"{root}/claims/")
    return (
        f"for d in {shlex.quote(root)}/*/; do if [ -d \"$d\"{shlex.quote(old)} ] && [ ! -e \"$d\"{shlex.quote(new)} ]; then mv \"$d\"{shlex.quote(old)} \"$d\"{shlex.quote(new)}; fi; done"
        f"; if [ -e {claims}{shlex.quote(old + '.json')} ] && [ ! -e {claims}{shlex.quote(new + '.json')} ]; then mv {claims}{shlex.quote(old + '.json')} {claims}{shlex.quote(new + '.json')}; fi"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy a match and what sits beside it to the hosting server, as the app does.")
    parser.add_argument("match", type=Path)
    from volleyball_stats import sync

    try:
        sync.push(parser.parse_args().match)
    except sync.Conflict as error:
        parser.exit(1, f"{error}: open it in the review to keep one\n")
    print("backed up", flush=True)


if __name__ == "__main__":
    main()
