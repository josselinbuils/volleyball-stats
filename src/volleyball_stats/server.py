"""The hosting server, set in the app's "Site" tab: its address, the site's folder there, the ssh key and the public
address, in outputs/server.json (sync.SERVER), which every match's publish.json follows. The matches go online there,
and the backups go there too (backup.py).
"""

import json
import re
import shlex
import subprocess
import time
from datetime import datetime
from pathlib import Path

from volleyball_stats import backup, files, matches, sync

# Where this machine builds the hosted site before uploading it.
SITE = "outputs/hosted"
# Never starting with "-", which ssh and rsync would read as an option.
ADDRESS = re.compile(r"\w[\w.-]*@\w[\w.-]*")
URL = re.compile(r"https?://\S+")


def read(outputs: Path) -> dict | None:
    """The server as the tab shows it."""
    found = sync.server(outputs)
    if not found:
        return None
    address, _, folder = found["upload"].partition(":")
    return {"address": address, "folder": folder, "key": found["key"], "url": found.get("url", "")}


def save(outputs: Path, body: dict) -> None:
    """The server the tab sent, in server.json and every match's publish.json; ValueError for one it cannot reach, "key" for a key
    file not on this machine."""
    address, folder, key, url = (str(body.get(k) or "").strip() for k in ("address", "folder", "key", "url"))
    if not ADDRESS.fullmatch(address) or not folder.startswith("/") or not key or (url and not URL.fullmatch(url)):
        raise ValueError("server")
    if not Path(key).expanduser().is_file():
        raise ValueError("key")
    hosting = {"upload": f"{address}:{folder.rstrip('/')}/", "key": key, "url": url and url.rstrip("/") + "/", "site": SITE}
    files.write_text(outputs / sync.SERVER, json.dumps(hosting, indent=2) + "\n")
    for path in sorted((outputs / "matches").glob(f"*/{matches.PUBLISH}")):
        given = json.loads(path.read_text(encoding="utf-8"))
        matches.update_publish(path.parent, **{k: v for k, v in hosting.items() if v and (k != "site" or not given.get("site"))})


def listed(outputs: Path) -> list[dict]:
    """The matches online, then those ready to go online (`new`: their pipeline ended, their files there, a real match),
    newest first: their name, date, title and teams' names, their page's address, and when it last went up, whether the
    match changed since and what (`hosted.read_hosted`), whether it has the video (`chosen`: whether that is chosen)."""
    from volleyball_stats import hosted, review_server

    found = []
    for match, _, _, config in matches.online(outputs / "matches"):
        folder = matches.hosted_folder(match, Path(config["site"]).expanduser())
        page = matches.listed(match / "review") if (match / "review" / "data.js").exists() else {"date": None, "title": None, "teams": None}
        state = hosted.read_hosted(match, code=False)
        url = config.get("url") or ""
        found.append(
            {
                "name": match.name,
                "date": page["date"],
                "title": page["title"],
                "teams": [t.get("name") for t in page["teams"]] if page["teams"] else None,
                "url": f"{url.rstrip('/')}/{folder.name}/" if url and folder else None,
                **{k: state[k] for k in ("at", "day", "behind", "changes")},
                "video": bool(config["video"]),
                "new": False,
                "chosen": True,
            }
        )
    here = {m["name"] for m in found}
    site = Path(SITE)
    for m in review_server.match_list(outputs / "matches"):
        match = outputs / "matches" / m["path"]
        given = json.loads((match / files.SOURCE).read_text(encoding="utf-8"))
        config = files.read_json(match / matches.PUBLISH, {})
        if m["path"] in here or not m["ready"] or m.get("missing") or not matches.imported(match, Path(given["video"])):
            continue
        if matches.hosted_folder(match, Path(config.get("site") or site).expanduser()):
            continue
        teams = m.get("teams")
        found.append(
            {
                "name": m["path"],
                "date": m["date"],
                "title": m["title"],
                "teams": [t.get("name") for t in teams] if teams else None,
                "url": None,
                "at": None,
                "day": None,
                "behind": False,
                "changes": None,
                "video": bool(config.get("video")),
                "new": True,
                "chosen": "video" in config,
            }
        )
    return sorted(found, key=lambda m: (m["date"] or "", m["name"]), reverse=True)


def code_state(outputs: Path) -> dict | None:
    """The pages' code online (`hosted.site_code`), None with no match online."""
    from volleyball_stats import hosted

    found = matches.online(outputs / "matches")
    return hosted.site_code(Path(found[0][3]["site"]).expanduser()) if found else None


def first_upload(outputs: Path, names: list[str], video: object) -> None:
    """The matches `names` not online yet given their publish.json if missing and the first upload's choice `video` when
    none is made; ValueError("video") when one needs it and none is given."""
    for name in names:
        match = outputs / "matches" / name
        given = json.loads((match / files.SOURCE).read_text(encoding="utf-8"))
        matches.ensure_publish(match, Path(given["video"]), matches.CLUB)
        if not (match / matches.PUBLISH).exists():
            raise LookupError("server")
        if "video" not in json.loads((match / matches.PUBLISH).read_text(encoding="utf-8")):
            if not isinstance(video, bool):
                raise ValueError("video")
            matches.choose(match, video)


def ssh(found: dict, command: str, timeout: float = 30) -> str:
    """`command` run on the server; RuntimeError with its reason."""
    host, connect = backup.connection(found)
    try:
        run = subprocess.run([*connect, host, command], capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("timeout") from error
    if run.returncode:
        raise RuntimeError((run.stderr.strip().splitlines() or [f"ssh: {run.returncode}"])[-1])
    return run.stdout


def test(outputs: Path) -> None:
    """Whether the server answers and holds the site's folder; RuntimeError with the reason."""
    found = connected(outputs)
    folder = found["upload"].partition(":")[2]
    if ssh(found, f"test -d {shlex.quote(folder)} || echo missing").strip() == "missing":
        raise RuntimeError(f"missing:{folder}")


# Each day's own bytes, those no other copy shares (what removing it frees), then the whole backups' kB.
SIZES = "; echo ::sizes; for d in [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*/; do [ -d \"$d\" ] && printf '%s %s ' \"${d%/}\" \"$(stat -c %Y \"$d\")\" && find \"$d\" -type f -links 1 -printf '%s\\n' | awk '{s+=$1} END {print s+0}'; done; du -sk . | cut -f1"


def connected(outputs: Path) -> dict:
    found = sync.server(outputs)
    if not found:
        raise LookupError("server")
    return found


def copies(outputs: Path, root: str | None = None) -> dict:
    """The backups on the server: its free and used room, how many copies it keeps, then each day's copy
    newest first with its matches, its own size and the matches it holds the newest copy of (it cannot be removed)."""
    root = root or backup.ROOT
    text = ssh(connected(outputs), backup.listing(root) + SIZES)
    listed, _, sized = text.partition("::sizes\n")
    free_gb, settings, days = backup.listed(listed)
    *rows, used_kb = sized.strip().split("\n")
    sizes = {day: (int(size), saved_at(day, float(at))) for day, at, size in (row.split() for row in rows)}
    last = backup.newest(days)
    return {
        "free": round(free_gb, 1),
        "used": int(used_kb) * 1024,
        "keep": backup.kept(settings),
        "days": [
            {"day": d, "saved": sizes.get(d, (0, None))[1], "matches": sorted(days[d]), "size": sizes.get(d, (0, None))[0], "newest": sorted(m for m, n in last.items() if n == d)}
            for d in sorted(days, reverse=True)
        ],
    }


def saved_at(day: str, at: float) -> str | None:
    """The time of an hour's copy's last save, its folder's (`backup.upload` touches it), here; None for a daily copy, or one
    whose folder moved after its hour (a rename): only the hour is known."""
    local = time.localtime(at)
    return time.strftime("%Y-%m-%dT%H:%M:%S", local) if "T" in day and time.strftime("%Y-%m-%dT%H", local) == day else None


def delete(outputs: Path, day: str, root: str | None = None) -> None:
    """The day's copy removed from the server; PermissionError when it holds a match's newest copy, the one a pull brings."""
    root = root or backup.ROOT
    if not backup.COPY.fullmatch(day):
        raise ValueError(day)
    found = connected(outputs)
    _, _, days = backup.listed(ssh(found, backup.listing(root)))
    if day not in days:
        raise LookupError(day)
    if day in backup.newest(days).values():
        raise PermissionError(day)
    ssh(found, f"rm -rf {shlex.quote(f'{root}/{day}')}")


def keep(outputs: Path, count: int, apply: bool, root: str | None = None) -> list[str]:
    """The days keeping `count` copies (and each match's newest) removes; with `apply`, the count shared and those days
    removed."""
    root = root or backup.ROOT
    if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 365:
        raise ValueError("keep")
    found = connected(outputs)
    _, _, days = backup.listed(ssh(found, backup.listing(root)))
    removed = backup.stale(days, count)
    if apply:
        sync.share_settings(found, {"keep": count})
        if removed:
            ssh(found, "rm -rf " + " ".join(shlex.quote(f"{root}/{d}") for d in removed))
    return removed


def restore(outputs: Path, copy: str, what: str, open_match: str | None = None, root: str | None = None) -> None:
    """A match (`what` its name) or what sits beside the matches (`what` "shared") brought back from the server's `copy`,
    this machine's set aside first (a match's in its backup-sync-<time>, the rest in outputs/backup-restore-<time>), then
    left to send: it becomes the newest. PermissionError for the match whose review is open."""
    root = root or backup.ROOT
    if not backup.COPY.fullmatch(copy):
        raise ValueError(copy)
    found = connected(outputs)
    _, _, days = backup.listed(ssh(found, backup.listing(root)))
    if copy not in days:
        raise LookupError(copy)
    if what != "shared":
        if what not in days[copy]:
            raise LookupError(what)
        if what == open_match:
            raise PermissionError(what)
        sync.pull(what, outputs, copy)
        return
    aside = outputs / f"backup-restore-{time.strftime('%Y%m%d-%H%M%S')}"
    for name in backup.SHARED:
        target = outputs / name
        source = f"{root}/{copy}/{name}" + ("" if name.endswith(".json") else "/")
        try:
            # No -t: the files brought back are the newest, so the other machine takes them too (`sync.merge_shared`).
            sync.rsync(found, source, target, "--delete", "--backup", f"--backup-dir={aside.resolve() / name}", times=False)
        except RuntimeError:
            # Not in that copy.
            pass
    backup.note(outputs, shared=None)


def warning(outputs: Path) -> dict | None:
    """What the app warns of about the copies, None when they are fine or no server is set: automatic copies `off`, the
    last one `failed`, none for a day while something changed (`old`), or copies that `differ` from this machine's."""
    if not sync.server(outputs):
        return None
    found = backup.state(outputs)
    if not sync.auto(outputs):
        return {"kind": "off"}
    if found["error"]:
        return {"kind": "failed", "error": found["error"]}
    if found["problems"]:
        return {"kind": "differ", "problems": found["problems"]}
    late = not found["at"] or time.time() - datetime.fromisoformat(found["at"]).timestamp() > OLD_S
    waiting = backup.shared_changed(outputs) or any(sync.changed(p.parent) for p in sorted((outputs / "matches").glob(f"*/{matches.PUBLISH}")) if (p.parent / "source.json").exists())
    return {"kind": "old", "at": found["at"]} if late and waiting else None


# A change waiting longer than this for its copy is warned of.
OLD_S = 24 * 3600
