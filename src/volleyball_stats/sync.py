"""The matches kept in step between machines through the hosting server, outside its website, the videos aside. A push is the backup (`backup.py`), the review's own every 10 minutes only when this machine chose it (`auto`). Any
machine works on any match: the server keeps each match's version, and a push goes only from it. The review opening a match
(once this machine keeps its matches there, `active`) brings the server's newer copy when nothing changed here (`check`); when
both changed, the owner keeps one, the other set aside (`take`, `keep`). Pulling a match brings its newest copy, this machine's
unpushed changes kept aside in `backup-sync-*`, and what the outputs folder lacks of the courts, lens, club and roster.

    uv run python -m volleyball_stats.sync list
    uv run python -m volleyball_stats.sync pull MATCH... | --all
    uv run python -m volleyball_stats.sync push outputs/matches/MATCH
"""

import argparse
import json
import os
import shlex
import socket
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from volleyball_stats import backup, files, jobs, matches, roster, transfer, video_copies

# Per machine, not copied: the server's version this machine's copy started from, and its files' signature then.
STATE = backup.STATE
SERVER = "server.json"
# This machine's choice of automatic copies (`auto`).
BACKUP = "backup.json"
# The settings every machine shares, on the server beside the copies.
SETTINGS = "settings.json"
REMOTE = Path(__file__).with_name("sync_remote.py")
DEFAULT_OUTPUTS = Path("outputs")


class Conflict(RuntimeError):
    """The server's copy is newer than the one this machine started from: another machine pushed since."""

    def __init__(self, claim: dict):
        self.claim = claim
        super().__init__(f"newer on the server, from {claim['machine']}" + (f" (copy at {claim['at']})" if claim.get("at") else ""))


def machine() -> str:
    return os.environ.get("VOLLEYBALL_MACHINE") or socket.gethostname().removesuffix(".local")


# The hosting a match's publish.json shares with outputs/server.json.
HOSTING = ("upload", "key", "url", "site")


def server(outputs: Path) -> dict | None:
    """The hosting server's `upload`, `key`, `url` and `site`: outputs/server.json's (the app's "Site" tab), completed
    by a match's publish.json; None without an address and key."""
    given = (json.loads(p.read_text(encoding="utf-8")) for p in sorted((outputs / "matches").glob(f"*/{matches.PUBLISH}")))
    found = next((c for c in given if c.get("upload") and c.get("key")), {})
    saved = files.read_json(outputs / SERVER, {})
    # An address without its folder (`root@HOST:`, written before the tab asked for it) takes the match's.
    if str(saved.get("upload", "")).endswith(":") and str(found.get("upload", "")).startswith(saved["upload"]):
        saved = {k: v for k, v in saved.items() if k != "upload"}
    merged = {k: v for k, v in {**{k: found.get(k) for k in HOSTING}, **saved}.items() if v}
    return merged if merged.get("upload") and merged.get("key") else None


def auto(outputs: Path) -> bool:
    """Whether this machine copies its matches to the server by itself: its own choice (`outputs/backup.json`), on by
    default once a server is set."""
    path = outputs / BACKUP
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8")).get("auto") is True
    return server(outputs) is not None


def shared_settings(config: dict, root: str | None = None) -> dict:
    """The settings the machines share, from the server; RuntimeError when it cannot be read."""
    root = root or backup.ROOT
    host, ssh = backup.connection(config)
    run = subprocess.run([*ssh, host, f"cat {shlex.quote(f'{root}/{SETTINGS}')} 2>/dev/null || echo '{{}}'"], capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
    if run.returncode:
        raise RuntimeError(run.stderr.strip() or f"ssh: {run.returncode}")
    return json.loads(run.stdout or "{}")


def share_settings(config: dict, changes: dict, root: str | None = None) -> None:
    """`changes` written into the settings the machines share; RuntimeError when the server cannot take them."""
    root = root or backup.ROOT
    host, ssh = backup.connection(config)
    path = shlex.quote(f"{root}/{SETTINGS}")
    command = f"mkdir -p {shlex.quote(root)} && chmod 700 {shlex.quote(root)} && cat > {path}.tmp && mv {path}.tmp {path}"
    text = json.dumps({**shared_settings(config, root), **changes})
    run = subprocess.run([*ssh, host, command], input=text, capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
    if run.returncode:
        raise RuntimeError(run.stderr.strip() or f"ssh: {run.returncode}")


def set_auto(outputs: Path, on: bool) -> None:
    """This machine's choice of automatic copies: each machine has its own."""
    files.write_text(outputs / BACKUP, json.dumps({"auto": on}) + "\n")


def active(outputs: Path) -> bool:
    """Whether this machine keeps its matches on the server: automatic copies on, a server set in the
    Site tab, or a match pushed or pulled. Otherwise the review reaches the server only when asked."""
    return auto(outputs) or (outputs / SERVER).exists() or any((outputs / "matches").glob(f"*/{STATE}"))


def remote(config: dict, op: str, match: str = "-", base: int = 0, force: bool = False, root: str | None = None, timeout: float = 60) -> dict:
    """`sync_remote.run` on the server, under its lock."""
    root = root or backup.ROOT
    host, ssh = backup.connection(config)
    command = f"mkdir -p {shlex.quote(root)} && chmod 700 {shlex.quote(root)} && flock {shlex.quote(root + '/.claims.lock')} python3 - " + " ".join(
        shlex.quote(str(a)) for a in (root, op, match, machine(), base, "force" if force else "-")
    )
    run = subprocess.run([*ssh, host, command], input=REMOTE.read_text(encoding="utf-8"), capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
    if run.returncode:
        raise RuntimeError(run.stderr.strip() or f"ssh: {run.returncode}")
    return json.loads(run.stdout)


def local(match: Path) -> dict:
    path = match / STATE
    return files.read_json(path, {"version": 0, "signature": None})


def own(match: Path) -> bool:
    """Whether `match` is the folder its sync state was written for. A copy of it (a test's, a folder duplicated by hand)
    never reaches the server while that folder holds it still: it would send itself as this machine's newest (19 Nov). A
    folder moved, or a state written before it named its folder, takes the state; the same folder spelled otherwise (a
    letter's case on macOS or Windows, a link) is it."""
    state = local(match)
    here = str(match.resolve())
    if state.get("folder") == here or not (match / STATE).exists():
        return True
    if state.get("folder") and (Path(state["folder"]) / STATE).exists():
        try:
            return os.path.samefile(state["folder"], match)
        except OSError:
            return False
    files.write_text(match / STATE, json.dumps({**state, "folder": here}) + "\n")
    return True


def changed(match: Path) -> bool:
    """Whether the match changed here since this machine last pushed or pulled it. Not while a bringing cut off left it
    half replaced (`pulling`): the server's copy is the one to bring again, never this one to send over it."""
    state = local(match)
    if not match.exists() or not any(match.iterdir()) or state.get("pulling"):
        return False
    return all(state["signature"] != list(backup.signature([match], derived)) for derived in (False, True))


def remember(match: Path, version: int, signature: tuple[int, float] | None) -> None:
    """The server's version this machine's copy now starts from, and its files' signature then: None leaves it changed,
    to send again."""
    files.write_text(match / STATE, json.dumps({"version": version, "signature": list(signature) if signature else None, "folder": str(match.resolve())}) + "\n")


def settle(match: Path, record: dict) -> bool:
    """This machine's own copy taken as the server's: a push cut off once the server had moved its version on (the review
    stopped mid-push, 15 Nov), its `sending` mark left before the commit. Whether it was."""
    sent = local(match).get("sending")
    if not sent or record.get("pushedBy") != machine() or record.get("version") != sent["from"] + 1 or record.get("pushing"):
        return False
    remember(match, record["version"], tuple(sent["signature"]))
    return True


def shown(record: dict, match: Path) -> dict:
    """What the review says of the server's newer copy: which machine sent it, when (`at` its hour, `theirs` its day too),
    which copy it is there (`copy`), when this machine's own last changed (`mine`) and whether it did since its last copy."""
    at = record.get("pushed")
    # The server's clock is often UTC: said in this machine's time.
    sent = datetime.strptime(at, "%Y-%m-%dT%H:%M:%S%z").astimezone() if at else None
    here = backup.signature([match])[1] if match.exists() else 0
    return {
        "machine": record.get("pushedBy") or "?",
        "at": sent.strftime("%H:%M") if sent else None,
        "theirs": sent.isoformat() if sent else None,
        "mine": datetime.fromtimestamp(here).astimezone().isoformat(timespec="seconds") if here else None,
        "copy": record.get("day"),
        "changed": changed(match),
    }


def copy_texts(match: Path, copy: str, names: tuple[str, ...]) -> dict[str, str]:
    """The files `names` of the server's `copy` of `match` as text, by name, but those it lacks; CHECK_S at most.
    LookupError without a server."""
    config = server(files.root(match))
    if config is None:
        raise LookupError("no server")
    folder = shlex.quote(f"{backup.ROOT}/{copy}/{match.name}")
    # Parted by a character no JSON text holds.
    each = f"for f in {shlex.join(names)}; do cat \"$f\" 2>/dev/null; printf '\\036'; done"
    return {name: text for name, text in zip(names, ssh_run(config, f"cd {folder} && {each}", timeout=CHECK_S).split("\x1e")) if text}


# The review waits this long for the server when it opens a match; unreached, it opens as it is (the next push checks).
CHECK_S = 15


def check(match: Path) -> dict | None:
    """The server's copy of `match` brought here when it is newer and nothing changed here since; what the review shows
    when both changed (`shown`), the owner to keep one. None otherwise, and when the server cannot be reached."""
    config = server(files.root(match))
    if config is None or not own(match):
        return None
    try:
        if cut := local(match).get("pulling"):
            pull(match.name, files.root(match), cut.get("copy"))
            return None
        found = remote(config, "status", match.name, timeout=CHECK_S)
        if not found["day"] or found["version"] == local(match)["version"] or settle(match, found):
            return None
        if changed(match):
            return shown(found, match)
        pull(match.name, files.root(match))
    except (OSError, RuntimeError, ValueError, LookupError, subprocess.SubprocessError) as error:
        print(f"sync: {error}", flush=True)
    return None


# This machine's locks, one a match (`alone`).
LOCKS = ".sync_locks"


@contextmanager
def alone(match: Path) -> Iterator[None]:
    """The match sent or brought by one process of this machine at a time, the others waiting: the server tells machines
    apart, not a machine's processes (21 Nov: the review's timer and the app's "Sauvegarder maintenant" sent the same
    matches together, one refused as newer from this machine itself, the others cut off). The system frees the lock of a
    process that stopped."""
    path = files.root(match) / LOCKS / f"{match.name}.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as f:
        if os.name == "nt":
            import msvcrt

            while True:
                try:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.5)
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX)
            yield


def push(match: Path, force: bool = False, changed_only: bool = False) -> bool:
    """The match's backup from the server's version: Conflict when another machine pushed since. With `force` (the owner
    keeping this machine's), from any version, the server's copy set aside there first. RuntimeError while another machine
    copies it. With `changed_only`, nothing when this machine's copy is the one last sent or brought (another of its
    processes may have just sent it). Whether it was sent."""
    if not own(match):
        raise RuntimeError(f"a copy of {local(match)['folder']}: only that one is sent")
    if cut := local(match).get("pulling"):
        pull(match.name, files.root(match), cut.get("copy"))
        return False
    with alone(match):
        if changed_only and not changed(match):
            return False
        sending(match, force)
        return True


def sending(match: Path, force: bool) -> None:
    """`push` once this machine's other processes leave the match alone."""
    config = json.loads((match / matches.PUBLISH).read_text(encoding="utf-8"))
    base = local(match)["version"]
    found = remote(config, "begin", match.name, base, force)
    if found.get("busy"):
        raise RuntimeError(f"{found['pushing']['machine']} is sending it: try again in a moment")
    if not found["ok"]:
        if settle(match, found):
            return sending(match, force)
        raise Conflict(shown(found, match))
    signature = backup.signature([match])
    merge_shared(files.root(match), config)
    backup.backup(match)
    # Stopped between the commit and `remember`, this machine knows its copy by this mark (`settle`).
    files.write_text(match / STATE, json.dumps({**local(match), "sending": {"from": found["version"], "signature": list(signature)}}) + "\n")
    done = remote(config, "commit", match.name, base)
    if not done["ok"]:
        raise RuntimeError("the copy was cut off: try again")
    remember(match, done["version"], signature)


# A backup's, a check's and a pull's stages (jobs.Stages) and their seconds before one is measured on this machine, kept
# in outputs/TIMINGS: each match copied ("match:NAME"), compared ("check:NAME") or brought ("pull:NAME"), what sits beside
# them, the copies listed.
TOOK = {"match": 30.0, "shared": 10.0, "list": 5.0, "check": 15.0, "pull": 30.0}
TIMINGS = "backup_timings.json"


# A match changed both here and on another machine, in a backup's log: the owner keeps one.
CONFLICT = "::conflict "


def push_all(outputs: Path, told: bool = False) -> list[str]:
    """Every match changed here since this machine last pushed or pulled it, then what sits beside them kept in step
    (`keep_shared`); what failed. Its stages `told` as it goes for the app's job, its conflicts too (CONFLICT)."""
    failed = []
    found = [p.parent for p in sorted((outputs / "matches").glob(f"*/{matches.PUBLISH}")) if (p.parent / files.SOURCE).exists() and own(p.parent) and changed(p.parent)]
    config = server(outputs)
    stages = jobs.Stages(outputs / TIMINGS, [*(f"match:{m.name}" for m in found), *(["shared"] if config else [])], TOOK, told)
    for match in found:
        stages.start(f"match:{match.name}")
        try:
            if push(match, changed_only=True):
                print(f"{match.name}: pushed", flush=True)
        except Conflict as error:
            # The owner's choice, not a failure: the review asks it when the match opens (`app.conflicts`).
            print(CONFLICT + json.dumps({"match": match.name, "version": local(match)["version"], "machine": error.claim["machine"]}), flush=True)
        except (OSError, RuntimeError, ValueError, LookupError, subprocess.SubprocessError) as error:
            failed.append(f"{match.name}: {error}")
    if config:
        stages.start("shared")
        try:
            keep_shared(outputs, config)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            failed.append(f"shared: {error}")
    stages.start(None)
    return failed


def keep_shared(outputs: Path, config: dict) -> None:
    """What sits beside the matches in step with the server: the other machine's brought, this one's sent only when it
    changed here, a copy made for nothing else."""
    mine = backup.shared_changed(outputs)
    merge_shared(outputs, config)
    if mine:
        backup.backup_shared(outputs, config)
    else:
        backup.note(outputs, shared=list(backup.signature(backup.shared(outputs))))


# Files a machine adds lines to: merged line by line, each machine's lines kept.
APPENDED = ("feedback",)


def newest_copy(config: dict) -> str | None:
    """The server's newest copy, None without one."""
    _, _, days = backup.listed(ssh_run(config, backup.listing(backup.ROOT)))
    return max(days) if days else None


def bring_password(outputs: Path, config: dict) -> None:
    """The videos' password from the server's newest copy when it is newer than this machine's: an upload from here then
    never puts back the key the other machine replaced."""
    copy = newest_copy(config)
    if copy:
        try:
            rsync(config, f"{backup.ROOT}/{copy}/{matches.PASSWORD}", outputs / matches.PASSWORD, "--update")
        except Missing:
            # Not in that copy.
            pass


def ssh_run(config: dict, command: str, timeout: float = 60) -> str:
    host, ssh = backup.connection(config)
    run = subprocess.run([*ssh, host, command], capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
    if run.returncode:
        raise RuntimeError(run.stderr.strip() or f"ssh: {run.returncode}")
    return run.stdout


def merge_shared(outputs: Path, config: dict, copy: str | None = None, roster: bool = True) -> None:
    """What sits beside the matches brought from the server's newest copy (or `copy`), each file kept here when it is
    newer, none removed; the reports joined line by line, the roster match by match (`merge_roster`) unless not
    `roster` (a pull joins it knowing the match it brought)."""
    copy = copy or newest_copy(config)
    if copy:
        day = f"{backup.ROOT}/{copy}"
        for name in backup.SHARED:
            if name == "roster.json":
                continue
            target = outputs / name
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                if name in APPENDED:
                    join_lines(config, f"{day}/{name}/", target)
                else:
                    rsync(config, f"{day}/{name}" + ("" if name.endswith(".json") else "/"), target, "--update")
            except Missing:
                # Not in that copy.
                pass
    if roster:
        merge_roster(outputs / "matches", config)


def join_lines(config: dict, source: str, target: Path) -> None:
    """The server's files of `source` joined with `target`'s: a file only there brought, one on both sides given the
    lines this machine lacks, after its own."""
    import tempfile

    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        rsync(config, source, Path(folder))
        for theirs in Path(folder).iterdir():
            if not theirs.is_file():
                continue
            mine = target / theirs.name
            if not mine.exists():
                files.write_bytes(mine, theirs.read_bytes())
                continue
            have = mine.read_text(encoding="utf-8").splitlines()
            known = set(have)
            extra = [line for line in theirs.read_text(encoding="utf-8").splitlines() if line not in known]
            if extra:
                files.write_text(mine, "\n".join(have + extra) + "\n")


def verify(outputs: Path, told: bool = False) -> list[str]:
    """Each match unchanged here since it was last sent or brought compared byte by byte with its newest copy on the
    server (`rsync --checksum --dry-run`); what differs, noted in outputs/backup_state.json. Its stages `told` as it goes
    for the app's job."""
    config = server(outputs)
    if config is None:
        raise LookupError("no server")
    host, ssh = backup.connection(config)
    stages = jobs.Stages(outputs / TIMINGS, ["list"], TOOK, told)
    stages.start("list")
    _, _, days = backup.listed(ssh_run(config, backup.listing(backup.ROOT)))
    last = backup.newest(days)
    found = [p.parent for p in sorted((outputs / "matches").glob(f"*/{files.SOURCE}")) if not changed(p.parent) and p.parent.name in last]
    problems = []
    stages.plan = ["list", *(f"check:{m.name}" for m in found)]
    for match in found:
        stages.start(f"check:{match.name}")
        run = subprocess.run(
            transfer.local(["rsync", "-rcn", "--delete", "--itemize-changes", *[f"--exclude={p}" for p in backup.SKIP], "-e", shlex.join(ssh), f"{match}/", f"{host}:{backup.ROOT}/{last[match.name]}/{match.name}/"]),
            capture_output=True, text=True, timeout=backup.TIMEOUT_S, encoding="utf-8", errors="replace",
        )  # fmt: skip
        differ = [line for line in run.stdout.splitlines() if line.strip()]
        if run.returncode:
            problems.append(f"{match.name}: {(run.stderr.strip().splitlines() or [f'rsync: {run.returncode}'])[-1]}")
        elif differ:
            problems.append(f"{match.name}: {len(differ)} files differ ({differ[0].split(maxsplit=1)[-1]}…)")
    stages.start(None)
    backup.note(outputs, verified=datetime.now().isoformat(timespec="seconds"), problems=problems)
    return problems


# The copies are checked this often.
VERIFY_EVERY_S = 7 * 24 * 3600


def verify_weekly(outputs: Path) -> None:
    """`verify` when the last check is a week old."""
    last = backup.state(outputs)["verified"]
    if not last or time.time() - datetime.fromisoformat(last).timestamp() > VERIFY_EVERY_S:
        verify(outputs)


def take(match: Path) -> None:
    """The server's copy of `match` kept: brought here, this machine's changes set aside (`backup-sync-*`)."""
    pull(match.name, files.root(match))


def keep(match: Path) -> None:
    """This machine's copy of `match` kept: sent over the server's, which stays set aside there (`sync_remote.ASIDE`)."""
    push(match, force=True)


def behind(found: list[Path]) -> dict[str, str]:
    """The matches of `found` whose server copy is newer than the one this machine started from, by name the machine
    that sent it: putting them online from here would put an older version there. None without the server's matches."""
    if not found or not active(files.root(found[0])):
        return {}
    known = listing(files.root(found[0]))
    return {m.name: known[m.name].get("pushedBy") or "?" for m in found if m.name in known and known[m.name]["version"] > local(m)["version"] and not settle(m, known[m.name])}


def due(outputs: Path) -> list[tuple[str, bool]]:
    """The matches whose server copy is newer than this machine's, or not here: their name, and whether it changed here
    (a pull sets that aside, `pull`)."""
    found = []
    for name, claim in sorted(listing(outputs).items()):
        here = outputs / "matches" / name
        if here.exists() and (not own(here) or local(here)["version"] >= claim["version"] or settle(here, claim)):
            continue
        found.append((name, changed(here)))
    return found


def pull_all(outputs: Path, told: bool = False) -> list[str]:
    """Every match `due` brought from the server (`pull`); what failed. Its stages `told` as it goes for the app's job."""
    names = [name for name, _ in due(outputs)]
    stages = jobs.Stages(outputs / TIMINGS, [f"pull:{name}" for name in names], TOOK, told)
    failed = []
    for name in names:
        stages.start(f"pull:{name}")
        try:
            pull(name, outputs)
            print(f"{name}: brought", flush=True)
        except (OSError, RuntimeError, ValueError, LookupError, subprocess.SubprocessError) as error:
            failed.append(f"{name}: {error}")
    stages.start(None)
    return failed


def listing(outputs: Path) -> dict[str, dict]:
    """The matches with a copy on the server: their day, claim and version. Empty without a server."""
    config = server(outputs)
    return remote(config, "list")["matches"] if config else {}


class Missing(RuntimeError):
    """rsync's source not on the server (its code 23); any other failure, a connection lost among them, a RuntimeError."""


def rsync(config: dict, source: str, target: Path, *options: str, times: bool = True) -> None:
    """The server's `source` brought into `target`, its files' times kept unless not `times` (they are then now)."""
    host, ssh = backup.connection(config)
    run = subprocess.run(transfer.local(["rsync", "-rt" if times else "-r", *options, "-e", shlex.join(ssh), f"{host}:{source}", str(target)]), capture_output=True, text=True, timeout=backup.TIMEOUT_S, encoding="utf-8", errors="replace")
    if run.returncode:
        raise (Missing if run.returncode == 23 else RuntimeError)(run.stderr.strip() or f"rsync: {run.returncode}")


def pull(name: str, outputs: Path = DEFAULT_OUTPUTS, copy: str | None = None) -> Path:
    """The match `name` brought from the server's newest copy into outputs/matches/; this machine's unpushed changes to
    it kept in its `backup-sync-<time>` folder. With `copy` (a restore) that copy's, this machine's set aside whatever
    it is, and the match left to send again: it becomes the newest. LookupError if the server has no such copy."""
    match = outputs / "matches" / name
    if match.exists() and not own(match):
        raise RuntimeError(f"a copy of {local(match)['folder']}: only that one is brought")
    config = server(outputs)
    if config is None:
        raise LookupError("no server: set it in the Site tab")
    # The server's list read once this machine's other processes leave the match alone: one may have just sent it.
    with alone(match):
        found = remote(config, "list")["matches"]
        if name not in found:
            raise LookupError(name)
        # Its newest copy half written.
        if not copy and found[name].get("busy"):
            raise RuntimeError(f"{found[name]['pushing']['machine']} is sending it: try again in a moment")
        match.mkdir(parents=True, exist_ok=True)
        cut = local(match).get("pulling") or {}
        set_aside = bool(copy or cut.get("aside") or changed(match))
        aside = ["--backup", f"--backup-dir=backup-sync-{time.strftime('%Y%m%d-%H%M%S')}"] if set_aside else []
        day = f"{backup.ROOT}/{copy or found[name]['day']}"
        # A bringing cut off (wifi, the app closed) leaves the folder part old, part new: marked, it is brought again
        # (`check`, `push`), never sent as this machine's (`changed`). The files changed go in place together at the end.
        files.write_text(match / STATE, json.dumps({**local(match), "pulling": {"copy": copy, "aside": set_aside}}) + "\n")
        rsync(config, f"{day}/{name}/", match, "--delete-after", "--delay-updates", *[f"--exclude={p}" for p in backup.SKIP], *aside)
        # Before its signature: the paths made this machine's are no change of its own to send back.
        relative_copies(match)
        remember(match, found[name]["version"], None if copy else backup.signature([match]))
    merge_shared(outputs, config, copy or found[name]["day"], roster=False)
    merge_roster(outputs / "matches", config, pulled=name, claims=found)
    return match


def relative_copies(match: Path) -> None:
    """publish.json's video copies under data/matches/, where the other machine's paths do not exist here."""
    path = match / matches.PUBLISH
    if not path.exists():
        return
    config = json.loads(path.read_text(encoding="utf-8"))
    moved = False
    for key in (*video_copies.COPIES, *video_copies.FORMER):
        value = config.get(key)
        if value and not Path(value).expanduser().exists() and "/data/matches/" in value:
            config[key] = "data/matches/" + value.split("/data/matches/", 1)[1]
            moved = True
    if moved:
        files.write_text(path, json.dumps(config, indent=1, ensure_ascii=False) + "\n")


def merged(mine: dict, theirs: dict, ours: Callable[[str], bool]) -> dict:
    """One roster from two: each match's players and embeddings from this machine's roster where `ours(match)`, else
    from the server's when it has that match; what the app's "Équipes" says of a player or a team from the last edited."""
    teams = {}
    for side in (theirs, mine):
        for name, team in side.get("teams", {}).items():
            if name not in teams or team["edited"] >= teams[name]["edited"]:
                teams[name] = team
    us, them = renamed_there(mine["players"], theirs["players"]), renamed_there(theirs["players"], mine["players"])
    here = {m for p in us.values() for m in p["vectors"]}
    there = {m for p in them.values() for m in p["vectors"]}
    out: dict[tuple, dict] = {}

    def player(key: tuple) -> dict:
        if key not in out:
            sides = [p for p in (us.get(key), them.get(key)) if p]
            last = max(sides, key=lambda p: p.get("edited", ""))
            out[key] = {"name": last["name"], "team": last.get("team"), "jersey": jersey(sides), "vectors": {}, **{f: last[f] for f in roster.BY_HAND if f in last}}
        return out[key]

    for match in sorted(here | there):
        for key, p in (us if (ours(match) and match in here) or match not in there else them).items():
            if match in p["vectors"]:
                player(key)["vectors"][match] = p["vectors"][match]
    for key, p in [*us.items(), *them.items()]:
        left = teams.get(p.get("team"), {})
        # A team renamed on the other machine took its players without a match along (`roster.team_renamed`).
        if p.get("edited") and not (left.get("removed") and "removed" not in p and left["edited"] > p["edited"]):
            player(key)
    for p in out.values():
        # Named since in another match: back.
        if set(p["vectors"]) - set(p.get("removed", p["vectors"])):
            del p["removed"]
    return {"players": list(out.values()), **({"teams": teams} if teams else {})}


def renamed_there(players: list[dict], others: list[dict]) -> dict[tuple, dict]:
    """`players` by team and name, those `others` renamed since under their new name."""
    theirs = {roster.key(p.get("team"), p["name"]) for p in others}
    new = {roster.key(p.get("team"), was): p for p in others for was in p.get("was", []) if roster.key(p.get("team"), was) not in theirs}
    out: dict[tuple, dict] = {}
    for p in players:
        key = roster.key(p.get("team"), p["name"])
        if key in new and new[key]["edited"] > p.get("edited", ""):
            p = {**p, "name": new[key]["name"]}
            key = roster.key(p.get("team"), p["name"])
        if key in out:
            kept = max(out[key], p, key=lambda p: p.get("edited", ""))
            p = {**kept, "vectors": {**p["vectors"], **out[key]["vectors"]}}
        out[key] = p
    return out


def jersey(sides: list[dict]) -> int | None:
    """A player's number of two rosters, this machine's first: the one there is; one typed, unless the other played since."""
    worn = [p for p in sides if p.get("jersey") is not None or p.get("jerseyHand")]
    if any(p.get("jerseyHand") for p in worn):
        worn.sort(key=lambda p: max(p.get("jerseyHand", ""), *(m[:10] for m in p["vectors"]), ""), reverse=True)
    return worn[0].get("jersey") if worn else None


def merge_roster(folder: Path, config: dict, pulled: str | None = None, claims: dict | None = None) -> None:
    """outputs/roster.json joined with the server's newest: each match's names from this machine where its copy is not
    behind the server's, the match just `pulled` from the server's."""
    host, ssh = backup.connection(config)
    command = f"f=$(ls -1d {backup.ROOT}/*/roster.json 2>/dev/null | grep -E '/[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}(T[0-9]{{2}})?/roster.json$' | tail -1); if [ -n \"$f\" ]; then cat \"$f\"; else echo '{{\"players\": []}}'; fi"
    run = subprocess.run([*ssh, host, command], capture_output=True, text=True, timeout=60, encoding="utf-8", errors="replace")
    if run.returncode:
        raise RuntimeError(run.stderr.strip() or f"ssh: {run.returncode}")
    theirs = json.loads(run.stdout)
    claims = claims if claims is not None else remote(config, "list")["matches"]

    def ours(match: str) -> bool:
        if match == pulled:
            return False
        return (folder / match).exists() and local(folder / match)["version"] >= claims.get(match, {}).get("version", 0)

    with roster.changing(folder.parent / roster.FILE) as mine:
        mine.update(merged(mine, theirs, ours))


def main() -> None:
    parser = argparse.ArgumentParser(description="Keep the matches in step between machines through the hosting server.")
    parser.add_argument("--outputs", type=Path, default=DEFAULT_OUTPUTS)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="The matches on the server")
    commands.add_parser("verify", help="Compare every match unchanged here with its copy on the server, byte by byte")
    pulling = commands.add_parser("pull", help="Bring matches from the server")
    pulling.add_argument("names", nargs="*")
    pulling.add_argument("--all", action="store_true", help="Every match newer on the server, or not here")
    pushing = commands.add_parser("push", help="Send a match to the server")
    pushing.add_argument("match", type=Path, nargs="?")
    pushing.add_argument("--all", action="store_true", help="Every match changed here, then what sits beside them")
    args = parser.parse_args()
    if args.command == "list":
        for name, c in sorted(listing(args.outputs).items()):
            here = args.outputs / "matches" / name
            state = "not here" if not here.exists() else f"here v{local(here)['version']}" + (", changed" if changed(here) else "")
            print(f"{name}  v{c['version']}  from {c['pushedBy'] or '?'}  copy {c['day']}  ({state})")
    elif args.command == "pull" and args.all:
        failed = pull_all(args.outputs, told=True)
        if failed:
            parser.exit(1, "\n".join(failed) + "\n")
    elif args.command == "pull":
        if not args.names:
            parser.error("name matches or pass --all")
        for name in args.names:
            print(pull(name, args.outputs), flush=True)
    elif args.command == "verify":
        problems = verify(args.outputs, told=True)
        if problems:
            parser.exit(1, "\n".join(problems) + "\n")
        print("the copies match", flush=True)
    elif args.all:
        failed = push_all(args.outputs, told=True)
        if failed:
            parser.exit(1, "\n".join(failed) + "\n")
        print("pushed", flush=True)
    else:
        if not args.match:
            parser.error("a match or --all")
        try:
            push(args.match)
        except Conflict as error:
            parser.exit(1, f"{error}: open it in the review to keep one\n")
        print("pushed", flush=True)


if __name__ == "__main__":
    main()
