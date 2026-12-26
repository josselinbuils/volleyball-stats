"""The review's server: the list of the matches, and a match's review once one is open (`Review`), on this machine only
unless the app opens it to the local network (`network`). Another match opens in the same process (`Server.open`), read
from its files; a change to the code shows once the process starts again (the app's update starts it again).

    uv run python -m volleyball_stats.review_server [MATCH] [--outputs DIR] [--theme NAME] [--roster PATH] [--port PORT]
"""

import argparse
import json
import re
import shutil
import socketserver
import subprocess
import sys
import threading
import time
import traceback
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import NamedTuple
from urllib.parse import parse_qs, unquote, urlparse

import cv2

from volleyball_stats import app, applog, awake, decode, feedback, film, files, first_steps, git_check, hosted, identity, jobs, learn, matches, netlify, network, pictures, poster, presence, preview, procs, rename, review_time, roster as rosters, sync, timeouts, web
from volleyball_stats.review import APPLIED, STALE_PHOTOS, TIMINGS, TOOK, applied_too, commented, due, eta, lock_parts, locked, pinned, read_comments, undo, undo_lost, unlocked, waiting, write_comments
from volleyball_stats.review_answers import (
    ROSTER,
    SAID,
    analysis_stamp,
    built,
    checked,
    compared,
    constraints,
    follow_teams,
    given_sets,
    load_log,
    mark_odd,
    name_absent,
    name_merges,
    note_present,
    piece_conflict,
    piece_key,
    rally_answer,
    read_absent,
    reanchor,
    receiver_answer,
    remember,
    renamed_in,
    report_answer,
    save,
    seen_as,
    set_end,
    set_look,
    set_name,
    set_photo,
    set_start,
    set_team,
    settled,
    state,
    supersede,
    superseded,
    touch_answer,
    typed_names,
    waiting_reports,
    write_names,
)
from volleyball_stats.review_questions import CROP_MARGIN, CROP_PX, Questions
from volleyball_stats.web import page_data
from volleyball_stats.teams import given_end, match_end

PORT = 8765
# 4K readers at once in the server, its pictures and its new cards' together: about 1 GB each; 7 at once beside another job
# froze the PC (15 Nov).
READERS = 2
# Undo takes back the UNDOS latest of the CHANGES whole, then drops the last answer. Request bodies
# are at most MAX_BODY bytes.
UNDOS, MAX_BODY = 100, 1 << 20
CHANGES = ("/answer", "/odd", "/more", "/repin", "/forget", "/cut", "/separate")
# The club carries its pictures, a player theirs.
CLUB_BODY = 16 << 20
# Where the review's copy of the match page keeps the reports of what is wrong in a moment.
FEEDBACK = "feedback.log"
BACKUP_EVERY_S = 600
FILE_KINDS = {".js": "text/javascript", ".css": "text/css", ".mp4": "video/mp4", ".mov": "video/quicktime", ".webp": "image/webp", ".png": "image/png", ".svg": "image/svg+xml", ".mp3": "audio/mpeg", ".json": "application/json", ".webmanifest": "application/manifest+json"}
# Each page's other spelling, with or without a trailing slash, and the page's own: its files are relative to it.
SPELLINGS = {"/matches": "/matches/", "/review/": "/review", "/page/": "/page", "/preview": "/preview/"}
# The parts of the online page's state a change of the review's page moves (`hosted.read_hosted`).
PAGE_STATE = ("behind", "changes", "copiesStale")


class Reply(NamedTuple):
    """A response: its body (a file goes by byte ranges, its type guessed when `kind` is empty), its type and status, where
    it sends the browser on (a 302), what to do once it has left, and the cookie it sets."""

    body: bytes | Path
    kind: str = "application/json"
    status: int = 200
    then: Callable[[], None] | None = None
    location: str | None = None
    cookie: str | None = None


def reply(data, status: int = 200, then: Callable[[], None] | None = None) -> Reply:
    return Reply(json.dumps(data).encode(), "application/json", status, then)


def failed(error: BaseException, status: int) -> Reply:
    return reply({"error": str(error) or type(error).__name__}, status)


NOT_FOUND = Reply(b"Not found", "text/plain", 404)
FORBIDDEN = Reply(b"", "text/plain", 403)
BUSY = Reply(b'{"error": "busy"}', "application/json", 503)
# Putting online, or reading the viewers' reports, of a match the review has no hosting for (`matches.PUBLISH`).
NOT_ONLINE = Reply(b'{"error": "this match has no hosting"}', "application/json", 409)


def moved(location: str) -> Reply:
    return Reply(b"", "text/plain", 302, location=location)


def with_review(html: str) -> str:
    """The page loading review.js right after data.js (its build hash in the query or not), before
    the app that reads both."""
    return re.sub(r'(<script defer [^>]*src="data\.js[^"]*"></script>)', r'\1<script defer src="review.js"></script>', html, count=1)


def send_file(handler, path: Path, kind: str | None = None) -> None:
    """A file by byte ranges, for a video to seek: `handler` a request's (BaseHTTPRequestHandler)."""
    size = path.stat().st_size
    span = range_of(handler.headers.get("Range"), size)
    first, last = span or (0, size - 1)
    handler.send_response(206 if span else 200)
    handler.send_header("Content-Type", kind or FILE_KINDS.get(path.suffix.lower(), "application/octet-stream"))
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("Content-Length", str(last - first + 1))
    # An apply rewrites the page's data under the same names.
    if path.suffix.lower() == ".js":
        handler.send_header("Cache-Control", "no-cache")
    if span:
        handler.send_header("Content-Range", f"bytes {first}-{last}/{size}")
    handler.end_headers()
    with open(path, "rb") as f:
        f.seek(first)
        left = last - first + 1
        try:
            while left > 0:
                chunk = f.read(min(left, 1 << 20))
                if not chunk:
                    break
                handler.wfile.write(chunk)
                left -= len(chunk)
        except ConnectionError:  # a viewer gone (Windows: aborted)
            pass


def range_of(header: str | None, size: int) -> tuple[int, int] | None:
    """(first, last) byte of a "bytes=a-b" Range header, None without one or when unsatisfiable."""
    if not header or not header.startswith("bytes="):
        return None
    a, _, b = header[6:].split(",")[0].strip().partition("-")
    # A malformed one is ignored, as HTTP says: the whole file.
    if not (a or b) or any(v and not v.isdigit() for v in (a, b)) or (a and b and int(b) < int(a)):
        return None
    first, last = (size - int(b), size - 1) if not a else (int(a), int(b) if b else size - 1)
    return (max(0, first), min(last, size - 1)) if first < size else None


def match_list(out: Path) -> list[dict]:
    """The matches of `out` that have a SOURCE, newest first, as the hosted list shows them, by their folder's name; `ready` once
    their pipeline has ended and their files are there, `checked` their rallies checked in the review, `online` once their
    page is on the hosting server: "late" when the match changed since it went up (`hosted.read_hosted`), else "current".
    One with a file that cannot be read is `missing` it ("damaged"), the others there all the same."""
    found = []
    online = {match.name for match, *_ in matches.online(out)}
    for source in out.glob(f"*/{files.SOURCE}"):
        try:
            found.append(match_item(source.parent, online))
        except (ValueError, KeyError) as error:
            name = source.parent.name
            print(f"{name}: a file cannot be read ({error})", file=sys.stderr, flush=True)
            found.append({"name": name, "path": name, "date": dated(name), "title": None, "teams": None, "scores": [], "sets": 0, "rallies": 0, "ready": False, "missing": "damaged"})
    return sorted(found, key=lambda m: (m["date"] or "", m["path"]), reverse=True)


def match_item(folder: Path, online: set[str]) -> dict:
    """The match in `folder` as `match_list` shows it, `online` those on the hosting server."""
    given = json.loads((folder / files.SOURCE).read_text(encoding="utf-8"))
    if (folder / "review" / "data.js").exists():
        page = matches.page_of(folder / "review")
        item = matches.listed(folder / "review", page)
        # How far its review is: its rallies checked.
        item["checked"] = len({r.get("key") for r in page["rallies"]} & set(checked(load_log(folder / files.ANSWERS))))
    else:
        saved = files.read_json(folder / "teams.json", {})
        scores = saved.get("scores") or []
        item = {"name": folder.name, "date": saved.get("date"), "title": saved.get("title"), "teams": saved.get("teams"), "scores": scores, "sets": sum(map(bool, scores)), "rallies": 0}
    item["path"] = folder.name
    item["ready"] = all(p.exists() for p in (folder / "report.md", Path(given["video"]), Path(given["court"])))
    if item["ready"]:
        item["due"] = due(folder)
    if folder.name in online:
        item["online"] = "late" if hosted.read_hosted(folder)["behind"] else "current"
    if not Path(given["video"]).exists():
        item["missing"] = "video"
    elif not Path(given["court"]).exists() and (folder / "report.md").exists():
        item["missing"] = "court"
    return item


def dated(name: str) -> str | None:
    """The day a match folder's `name` starts with."""
    return name[:10] if re.match(r"\d{4}-\d{2}-\d{2}", name) else None


def on_server(out: Path, listed: list[dict]) -> list[dict]:
    """The matches with a copy on the server and none here, to download; none when the server cannot be reached."""
    try:
        found = sync.listing(out.parent)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return []
    here = {m["path"] for m in listed}
    return [{"name": n, "path": n, "date": dated(n), "title": None, "teams": None, "scores": [], "sets": 0, "rallies": 0, "ready": False, "remote": True} for n in sorted(found) if n not in here]


# The list's folder, made again at each load of the list while the server's other threads read its files.
LIST_LOCK = threading.Lock()


def list_page(path: str, out: Path, theme: str) -> tuple[bytes, str] | None:
    """The response to `path` under /matches/, the hosted list's page for the matches of `out`; None when there is no such file."""
    site = out / ".review_matches"
    if path == "/matches/":
        # The matches come after (`/matches/listed.json`), the page showing its loader meanwhile: minutes when their videos
        # must be read, the first time. Then the server's (`/matches/remote.json`): a second, or ssh's timeout.
        with LIST_LOCK:
            shutil.rmtree(site, ignore_errors=True)
            web.lay(matches.TEMPLATE, site)
            club = web.club_page(theme, site)
            if club:
                club.pop("sponsors")
            (site / "matches.js").write_text(f"window.MATCHES = {json.dumps({'matches': [], 'club': club, 'review': True}, ensure_ascii=False)};\n", encoding="utf-8")
            return (site / "matches.html").read_bytes(), "text/html; charset=utf-8"
    if path == "/matches/listed.json":
        listed = match_list(out)
        return json.dumps({"matches": listed, "first": first_steps.state(out.parent, listed)}, ensure_ascii=False).encode(), "application/json"
    if path == "/matches/remote.json":
        found = on_server(out, match_list(out)) if sync.active(out.parent) else []
        return json.dumps(found, ensure_ascii=False).encode(), "application/json"
    rel = unquote(path).removeprefix("/matches/")
    # The season reads each match's data.
    name, _, rest = rel.partition("/")
    if rest == "data.js" and files.under(out, f"{name}/{files.SOURCE}"):
        file = files.under(out, f"{name}/review/data.js")
        return (file.read_bytes(), "text/javascript") if file else None
    kinds = {".js": "text/javascript", ".css": "text/css", ".webp": "image/webp", ".png": "image/png", ".svg": "image/svg+xml"}
    with LIST_LOCK:
        file = files.under(site, rel)
        return (file.read_bytes(), kinds.get(file.suffix.lower(), "application/octet-stream")) if file else None


# The preview opens the videos, the season and the teams without their password, which this server never checks: a key there
# is all the pages look for (`lib/videoPassword.ts`).
PREVIEW_COOKIE = "video_key=preview; Path=/preview/; SameSite=Lax"
PREVIEW_FAILED = "L'aperçu n'a pas pu être préparé : le journal de l'app dit pourquoi.\nThe preview could not be made: the app's log says why."


def preview_page(path: str, outputs: Path, theme: str) -> Reply:
    """The response to `path` under /preview/, the site as the next upload of its code would show it (`preview`): made again
    when needed as a page opens."""
    rel = unquote(path).removeprefix("/preview/")
    if rel and not rel.endswith(("/", ".html")):
        found = preview.file(outputs, rel)
        return Reply(found, "") if found else moved(f"{path}/") if preview.file(outputs, f"{rel}/index.html") else NOT_FOUND
    try:
        if not preview.ready(outputs, theme):
            return NOT_FOUND
    except (OSError, RuntimeError) as error:
        print(error, file=sys.stderr, flush=True)
        return Reply(PREVIEW_FAILED.encode(), "text/plain; charset=utf-8", 500)
    page = preview.file(outputs, rel if rel.endswith(".html") else f"{rel}index.html")
    return Reply(page.read_bytes(), "text/html; charset=utf-8", cookie=PREVIEW_COOKIE) if page else NOT_FOUND


def openable(out: Path, name: str) -> Path:
    """The match `name` of `out`, one of `match_list`'s ready ones; LookupError otherwise."""
    if not any(m["path"] == name and m["ready"] for m in match_list(out)):
        raise LookupError(name)
    return out / name


class Busy(Exception):
    """A request that would wait on the review's run until it ends, or reach a match being opened or left: refused instead."""


class Stopped(Exception):
    """A run's step the owner stopped: the run ends there, nothing failed."""


# The steps the owner can stop ("/stop"): what they made is kept.
STOPPABLE = {"films", "film", "highlights"}


def pulled(body, out: Path) -> Reply:
    """The response to /pull: the match `name` brought from the server."""
    try:
        sync.pull(str(body["name"]), out.parent)
    except (LookupError, TypeError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        return failed(error, 400)
    return reply({})


# `git fetch` once a minute at most, one at a time, whatever the tabs open: each page asks at its load, and two fetches,
# or one beside the app's update's pull, lock each other's refs.
BEHIND_S = 60
BEHIND_LOCK = threading.Lock()
known_behind: list = [float("-inf"), None]


def behind_now() -> dict | None:
    """`git_check.behind`, the one asked less than BEHIND_S ago."""
    with BEHIND_LOCK:
        if time.monotonic() - known_behind[0] >= BEHIND_S:
            known_behind[:] = [time.monotonic(), git_check.behind(git_check.ROOT)]
        return known_behind[1]


def same_site(headers, port: int, lan: bool = False) -> bool:
    """Whether a request comes from this server's own pages: named by 127.0.0.1 or localhost, else with `lan` by this
    machine's address on the local network (`network.named_here`), and from no other site."""
    host = headers.get("Host", "")
    return (
        network.named_here(host, port, lan)
        and headers.get("Origin") in (None, f"http://{host}")
        and headers.get("Sec-Fetch-Site") in (None, "same-origin", "none")
    )


def network_route(method: str, path: str, body: dict, port: int, lan: bool, busy: Callable[[], bool]) -> Reply | None:
    """The app's "Réseau local": GET /app/network its state (`network.state`, the server listening there or not, `lan`);
    POST it switched (`on`: the server starts again to listen so, `network_restart`, refused while `busy`: it would wait
    for the run's end), kept from every start (`action` "always", `on`) or Windows set up for it (`action` "windows").
    None for another path."""
    if path != "/app/network":
        return None
    if method == "POST":
        if body.get("action") is None and (busy() or app.UPDATING.is_set()):
            return reply({"error": "busy"}, 409)
        try:
            if body.get("action") == "windows":
                network.configure_windows(port)
            elif body.get("action") == "always":
                network.keep(app.OUTPUTS, bool(body.get("on")))
            else:
                network.share(app.OUTPUTS, bool(body.get("on")))
        except (OSError, subprocess.SubprocessError) as error:
            return failed(error, 500)
    return reply(network.state(app.OUTPUTS, port, lan))


def network_restart(path: str, body: dict, answer: tuple, args: list[str], lock=None) -> None:
    """The server started again on `args` once the switch's answer has left: it listens on the network, or no longer."""
    if path == "/app/network" and answer[2] == 200 and body.get("action") is None:
        app.restart_after(args, lock)


def backing_all(outputs: Path, idle: Callable[[], bool]) -> None:
    """While the copies are automatic and no match is open (`idle`): every match changed here sent and what sits beside them
    kept in step, as the Site tab's job (`app.start_backup`: it shows there, and neither starts while the other runs), the
    copies checked once a week (`sync.verify`)."""
    while True:
        try:
            if idle() and sync.server(outputs) and sync.auto(outputs) and not jobs.is_running(app.OUTPUTS, app.BACKUP) and not app.UPDATING.is_set():
                app.start_backup(auto=True)
                while jobs.is_running(app.OUTPUTS, app.BACKUP):
                    time.sleep(2)
                sync.verify_weekly(outputs)
        except (jobs.Running, OSError, RuntimeError, ValueError, LookupError, subprocess.SubprocessError) as error:
            print(f"backup failed: {error}", flush=True)
        time.sleep(BACKUP_EVERY_S)


@dataclass
class Edit:
    """The answers' log as the request to `path` changes it, from `before`; the names to write (`renamed`, those it replaces for undo
    `names_before`), and what an undo took away (`undone`, `undo_applied`: an apply had followed it)."""

    path: str
    log: list[dict]
    before: list[dict]
    renamed: list[dict] | None = None
    names_before: list[dict] | None = None
    undone: str | None = None
    undo_applied: bool = False


def not_hosted(match: Path) -> Reply | None:
    """Why `match` cannot go online now: no hosting, the Site tab's upload or a job none runs beside; None when it can."""
    if not (match / matches.PUBLISH).exists():
        return NOT_ONLINE
    try:
        jobs.refuse(app.OUTPUTS, app.HOSTING, app.HOSTING)
    except jobs.Running:
        return reply({"error": "running"}, 409)
    return None


def card_names(table: list[tuple[int, int, int, int, int]], match: Path) -> dict[tuple[int, int], str]:
    """The name each card (team, number) has, those without one left out."""
    return {c: n["name"] for c, n in identity.named(table, identity.read_names(match)).items() if n.get("name")}


class Review:
    """A match open in the review: its page built, its questions, the answers' runs one at a time (`lock`, `run_steps`) and
    what they leave for later (the players' pictures), its copies on the server, its upload."""

    def __init__(self, match: Path, video: Path, court: Path, squad, theme: str, port: int, roster: Path, opens=None) -> None:
        self.match, self.video, self.court, self.squad, self.theme, self.port, self.roster = match, video, court, squad, theme, port, roster
        # The server's `open`, for a renamed match or one read again from its files.
        self.opens = opens
        # Set once another match opens in its place (`close`): its work beside the requests ends.
        self.stopped = threading.Event()
        # First the server's newer copy, if nothing changed here (`sync.check`); changed on both sides, the page asks which to keep.
        conflict = sync.check(match) if sync.active(files.root(match)) else None
        matches.ensure_publish(match, video, theme)
        self.site = match / "review"
        self.answers = match / files.ANSWERS
        log = load_log(self.answers)
        # The answers the review's page was last built with: it shows their corrections, those of later ones over it.
        self.shown = web.shown(match, log)
        # Open at once: the pictures follow (`afterwards`), minutes if their scores are out of date. Kept as last built when
        # its files have not changed since. Built again, without the corrections saved since the last build: a page open
        # across a restart keeps sending them all, and one it takes back goes (`superseded`).
        if not web.review_kept(match, video, court, theme):
            before = hosted.page_stamp(match) if (self.site / "data.js").exists() else None
            web.review_page(match, video, court, theme, pictures=False, leave_out=frozenset(e["id"] for e in waiting_reports(log, self.shown)))
            hosted.restamp(match, before)
            netlify.restamp(match, before)
        (match / STALE_PHOTOS).touch()
        cap = cv2.VideoCapture(str(video))
        self.fps, self.width, self.height = cap.get(cv2.CAP_PROP_FPS), int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()
        if not (match / "identity_candidates.json").exists():
            identity.rerun(match, video, squad)
        self.questions = Questions(match, self.fps, court)
        self.pin_checked()
        self.computed = match / APPLIED
        done = match / "identities.csv"
        if not self.computed.exists() and done.exists() and all(not f.exists() or f.stat().st_mtime < done.stat().st_mtime for f in (self.answers, match / identity.NAMES)):
            files.write_text(self.computed, json.dumps(state(match, load_log(self.answers))))
        # The answers and names before each change since the server started, for undo (see `undo`).
        self.history: list[dict] = []
        self.lock = threading.Lock()
        # The review's data as the running run started, and the request that started it: a page opened meanwhile is
        # answered from them, not left waiting on `lock` until the run ends.
        self.at_start: dict = {"data": None, "action": None}
        # The reports sent from the review's copy of the match page, one at a time.
        self.reports_lock = threading.Lock()
        self.acting: str | None = None
        self.later = threading.Event()
        # Set while that work runs, for the app not to stop under it.
        self.after_apply = threading.Event()
        self.generation = 0
        self.stale_photos = match / STALE_PHOTOS
        # Why the last new pictures failed, until the next build.
        self.photos_error: str | None = None
        # Pictures are cut from the video by READERS at once, then kept on disk: a 4K seek costs 0.4 s.
        decode.limit_readers(READERS)
        self.kept = match / "crops"
        # Where an apply stands, for the page's progress bar: the steps, the one running since when and
        # its stage (the pipeline's). Each step's and stage's last duration ("STEP:STAGE"), kept per match
        # (TIMINGS) to outlive a restart, first guessed from the first ASPOM match.
        self.progress: dict = {}
        # The last run's failure until the user dismisses it: `step` and `error`.
        self.failure: dict = {}
        self.took = {**TOOK, **(files.read_json(match / TIMINGS, {}))}
        # The last hosting (publish.json): when, why it failed, and whether the page has changed since; the
        # page says it. The user puts the pages online ("/host"), an apply does not.
        self.online: dict = hosted.read_hosted(match)
        self.films_error: str | None = None
        # Set when the owner stops the running step (`post_stop`).
        self.stopping = threading.Event()
        # The last fetch of the viewers' reports from the hosting: when, and how many for this match.
        self.fetched: dict = {}
        # The last copy on the hosting server: when, why it failed.
        self.backed: dict = {"at": None, "error": None}
        self.outputs = files.root(match)
        publish = files.read_json(match / matches.PUBLISH, {})
        self.can_back_up = bool(publish.get("upload") and publish.get("key"))
        # The match changed both here and on another machine since this one's copy (`sync.check`, a push refused): the page
        # asks which to keep.
        self.elsewhere: dict = dict(conflict or {})
        self.compare()
        self.backup_lock = threading.Lock()
        # The timer woken when automatic copies are switched on.
        self.wake = threading.Event()
        # The review's page as this server last wrote or read it: another one comes from the app's update.
        self.page_seen = self.page_mark()
        self.gets: dict[str, Callable[[dict], Reply]] = {
            "/review.js": self.get_data,
            "/photos": self.get_photos,
            "/progress": self.get_progress,
            "/failure": lambda q: reply(self.failure),
            "/sync": lambda q: reply(self.elsewhere or None),
            "/more": self.get_more,
            "/likely": self.get_likely,
            "/piece": self.get_piece,
            "/nearest": lambda q: reply(self.questions.nearest(int(q["f"][0]), q["type"][0])),
            "/crop": self.get_crop,
            "/social.jpg": lambda q: Reply(poster.of(self.site), "image/jpeg"),
            "/review": lambda q: Reply(with_review((self.site / "index.html").read_text(encoding="utf-8")).encode(), "text/html; charset=utf-8"),
            "/page": lambda q: Reply((self.site / "index.html").read_bytes(), "text/html; charset=utf-8"),
        }
        self.posts: dict[str, Callable[[dict], Reply]] = {
            "/seen": self.post_seen,
            "/did": self.post_did,
            "/failure": self.post_failure,
            "/stop": self.post_stop,
            "/backup": self.post_backup,
            "/autoBackup": self.post_auto_backup,
            "/sync/take": self.post_sync_take,
            "/sync/keep": self.post_sync_keep,
        }
        # Those changing the answers or the match's files, one at a time, never under the app's update: None goes on to
        # `commit`, which saves the log, keeps the change for undo and, for an apply, runs it.
        self.edits: dict[str, Callable[[Edit, dict], Reply | None]] = {
            "/photo": self.post_photo,
            "/look": self.post_look,
            "/end": self.post_end,
            "/team": self.post_team,
            "/name": self.post_name,
            "/comment": self.post_comment,
            "/pick": self.post_pick,
            "/timeout": self.post_timeout,
            "/answer": self.post_answer,
            "/odd": self.post_odd,
            "/more": self.post_more,
            "/repin": self.post_repin,
            "/forget": self.post_forget,
            "/separate": self.post_separate,
            "/cut": self.post_cut,
            "/reports": self.post_reports,
            "/host": self.post_host,
            "/hostAll": self.post_host_all,
            "/films": self.post_films,
            "/film": self.post_films,
            "/highlights": self.post_films,
            "/sets": self.post_sets,
            "/undo": self.post_undo,
        }

    def pin_checked(self) -> None:
        """The rallies checked before the winners were pinned: those their page shows. First in the log: an undo after a
        restart takes away the last answer."""
        log = load_log(self.answers)
        have = {p["start"] for e in log for p in e.get("pinned", [])}
        first = pinned(self.questions.page, [k for k in checked(log) if k not in have])
        if first:
            save(self.answers, first + log)
            print(f"{len(first[0]['pinned'])} winners of rallies checked pinned", flush=True)
            log = first + log
        have = {p["start"] for e in log for p in e.get("locked", [])}
        locks = locked(self.questions.page, [k for k in checked(log) if k not in have], identity.named(self.questions.table, identity.read_names(self.match)))
        if locks:
            save(self.answers, locks + log)
            applied_too(self.match, locks)
            print(f"{len(locks[0]['locked'])} rallies checked locked", flush=True)

    def start(self) -> None:
        """The work beside the requests: the pictures cut ahead, what applies leave for later, the copies."""
        self.side = [threading.Thread(target=self.warm, daemon=True), threading.Thread(target=self.afterwards, daemon=True)]
        for thread in self.side:
            thread.start()
        if self.can_back_up:
            threading.Thread(target=self.backing, daemon=True).start()

    def close(self) -> None:
        """Its work beside the requests ended, once no answer is being saved: requests still on their way are refused
        (`taken`), the pictures given up (`afterwards`, `warm`). A film being made or an upload ends on its own."""
        with self.lock:
            self.stopped.set()
        self.later.set()
        self.wake.set()

    def may_stop(self) -> bool:
        """Never in an apply nor the work it leaves for later (the pictures), nor in a job."""
        return not self.progress and not self.later.is_set() and not self.after_apply.is_set() and not any(j["running"] for j in jobs.state(app.OUTPUTS))

    def app_context(self) -> dict:
        """What the app's requests (`app.handle`) know of the match open."""
        return {"busy": lambda: bool(self.progress), "club_changed": self.club_changed, "open_match": self.match.name, "review": self.review_task, "naming": self.naming, "offered": self.offered}

    def where(self, ref: dict):
        return identity.lookup(self.questions.table, ref["track"], ref["frame"])

    def waiting(self, log: list[dict]) -> dict:
        return waiting(self.match, log, self.shown)

    def answered(self, log: list[dict], rebuilt: bool = False, undone: str | None = None, **more) -> Reply:
        return reply({"answered": len(log), "seen": seen_as(self.match, log), **self.waiting(log), "rebuilt": rebuilt, "undone": undone, **more})

    def page_changed(self) -> None:
        """The review's page written: whether the online one is late read again."""
        self.online.update({k: v for k, v in hosted.read_hosted(self.match).items() if k in PAGE_STATE})

    def picture(self, frame: int, box: tuple[int, int, int, int], card: bool = False) -> bytes:
        """The player in `box` at `frame`, whole; or (`card`) framed as a card's picture (`pictures.face`), not upscaled."""
        path = self.kept / f"{'card_' if card else ''}{CROP_PX}_{frame}_{'_'.join(map(str, box))}.jpg"
        if path.exists():
            return path.read_bytes()
        with decode.reader():
            image = decode.frame_at(self.video, frame)
        if image is None:
            return b""
        x1, y1, x2, y2 = box
        mx, my = round((x2 - x1) * CROP_MARGIN), round((y2 - y1) * CROP_MARGIN)
        if card:
            scored = files.read_json(self.match / pictures.PHOTO_SCORES, {}).get("scores", {}).get(f"{frame}:{','.join(map(str, box))}")
            part = pictures.face(image, box, scored[4] if scored and len(scored) == 6 else None)
        else:
            part = image[max(0, y1 - my) : max(0, y2 + my), max(0, x1 - mx) : max(0, x2 + mx)]
        if not part.size:
            return b""
        part = cv2.resize(part, (max(1, round(part.shape[1] * CROP_PX / part.shape[0])), CROP_PX), interpolation=cv2.INTER_CUBIC)
        body = cv2.imencode(".jpg", part, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()
        self.kept.mkdir(exist_ok=True)
        files.write_bytes(path, body)
        return body

    def compare(self) -> None:
        """What this machine's copy and the server's newer one each hold of the review that the other lacks, for the page's
        question (`differs`): left out when the server's cannot be read."""
        if not self.elsewhere.get("copy"):
            return
        try:
            theirs = sync.copy_texts(self.match, self.elsewhere["copy"], (files.ANSWERS, identity.NAMES))
            there = (json.loads(theirs.get(files.ANSWERS, "{}")).get("log", []), json.loads(theirs.get(identity.NAMES, "{}")).get("players", []))
            self.elsewhere["differs"] = compared((load_log(self.answers), identity.read_names(self.match)), there)
        except (OSError, RuntimeError, ValueError, LookupError, subprocess.SubprocessError) as error:
            print(f"sync: {error}", flush=True)

    def backup_state(self) -> dict | None:
        """What the page shows of the copies on the server; None without one."""
        return {**self.backed, "auto": sync.auto(self.outputs)} if self.can_back_up else None

    def back_up(self) -> bool:
        """A copy on the hosting server now, its time or failure for the page; whether it was made. One at a time: the page
        can ask for one while the timer makes another."""
        with self.backup_lock:
            try:
                sync.push(self.match)
                self.backed.update(at=time.strftime("%H:%M"), error=None)
                return True
            except sync.Conflict as error:
                self.elsewhere.update(error.claim)
                self.compare()
                self.backed.update(at=time.strftime("%H:%M"), error=str(error))
                return False
            except (OSError, RuntimeError, ValueError, LookupError, subprocess.SubprocessError) as error:
                self.backed.update(at=time.strftime("%H:%M"), error=str(error) or type(error).__name__)
                print(f"backup failed: {self.backed['error']}", flush=True)
                return False

    def backing(self) -> None:
        """While the copies are automatic: the match sent whenever it changed here since it was last sent or brought
        (`sync.changed`), else what sits beside it kept in step (`sync.keep_shared`): a change there alone moves no
        match's version. Until it closes."""
        while not self.stopped.is_set():
            # A copy of a match (a test's) reaches no server: it would send itself as this machine's (`sync.own`). None
            # while the Site tab's backup still runs.
            if sync.auto(self.outputs) and sync.own(self.match) and not jobs.is_running(app.OUTPUTS, app.BACKUP):
                try:
                    if sync.changed(self.match):
                        self.back_up()
                    else:
                        config = sync.server(self.outputs)
                        if config:
                            sync.keep_shared(self.outputs, config)
                except OSError:
                    # A file gone while it was read: the next round reads them again.
                    pass
                except (RuntimeError, ValueError, LookupError, subprocess.SubprocessError) as error:
                    print(f"backup failed: {error}", flush=True)
            self.wake.wait(BACKUP_EVERY_S)
            self.wake.clear()

    def hosting(self, every: bool = False, lang: str = "fr") -> None:
        """This match put online, or with `every` all the matches online, rebuilt then uploaded at once, a first upload's films
        made in `lang`."""
        match = self.match
        try:
            target = ["--all", str(match.parent), "--lang", lang] if every else ["--host", str(match), "--video", str(self.video), "--court", str(self.court)]
            done = [m for m, *_ in matches.online(match.parent)] if every else [match]
            # Those newer on the server are left as they are online (`matches.main`).
            newer = sync.behind(done)
            done = [m for m in done if m.name not in newer]
            # Each page as the upload begins: a change made while it runs stays late.
            taken = {m: hosted.page_taken(m) for m in done if (m / "review" / "data.js").exists()}
            # In its own process, with the code as it now is, whenever this server started.
            # Its own stages' share told (`jobs.PROGRESS` lines) goes to `shared`; its errors kept for the message.
            child = subprocess.Popen([sys.executable, "-m", "volleyball_stats.matches", *target, "--theme", self.theme], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
            errors: list[str] = []
            reader = threading.Thread(target=lambda: errors.extend(child.stderr), daemon=True)
            reader.start()
            for line in child.stdout:
                if (share := jobs.share_of(line)) is not None:
                    self.shared(share)
            code = child.wait()
            reader.join()
            if code:
                raise RuntimeError(("".join(errors).strip().splitlines() or [f"exit {code}"])[-1])
            for m, page in taken.items():
                hosted.record_hosted(m, page)
            self.online.update(hosted.read_hosted(match))
        except Exception as error:  # noqa: BLE001
            # The answers stay applied: only the hosted page is behind.
            self.online.update(at=time.strftime("%H:%M"), day=None, error=str(error) or type(error).__name__)

    def filming(self, kind: str, lang: str, names: list[str] | None = None, ends: bool = False) -> None:
        """The films of `kind` made in `lang` (`film.build`), a failure kept for the page: the run goes on with those made.
        Stopped by the owner (`post_stop`), those made are kept too, and with `ends` the run ends there."""
        try:
            film.build(self.match, self.video, self.court, self.staged, names, kind, self.shared, self.stopping, lang)
            self.films_error = None
        except Exception as error:  # noqa: BLE001
            # The films made are kept: the next press makes those left.
            self.films_error = str(error) or type(error).__name__
        if ends and self.stopping.is_set():
            raise Stopped

    def page_mark(self) -> tuple[int | None, int | None]:
        """When the review's page was last written, and the rallies its answers name."""
        return tuple(p.stat().st_mtime_ns if p.exists() else None for p in (self.site / "data.js", self.match / "rallies.csv"))

    def updating(self) -> bool:
        """Whether the app's update runs (learn.update): it may make this match again under the review."""
        return jobs.is_running(self.outputs, app.LEARN)

    def follow(self) -> None:
        """The match made again outside this server (the app's update): read again once that update has ended, the
        answers moved onto its rallies (no undo across it)."""
        if self.page_seen == self.page_mark() or self.progress or self.updating():
            return
        with self.lock:
            if self.page_seen[0] == self.page_mark()[0]:
                # Analysed again, but its pages failed after it: the answers name rallies this page does not have.
                web.review_page(self.match, self.video, self.court, self.theme, False)
                self.stale_photos.touch()
            self.questions.load()
            self.history.clear()
            self.shown.clear()
            self.shown.update(e["id"] for e in load_log(self.answers))
            self.page_changed()
            self.generation += 1
            self.page_seen = self.page_mark()

    def pages(self, pictures: bool = True) -> list:
        """The steps rebuilding the review's page, its pictures later (`afterwards`) unless `pictures`,
        and the published one with its own choices."""
        match, video, court, theme = self.match, self.video, self.court, self.theme

        def own() -> None:
            web.review_page(match, video, court, theme, pictures, self.shared)
            self.page_seen = self.page_mark()
            self.generation += 1
            self.photos_error = None
            if pictures:
                self.stale_photos.unlink(missing_ok=True)
            else:
                self.stale_photos.touch()
            self.shown.clear()
            self.shown.update(e["id"] for e in load_log(self.answers))
            self.page_changed()

        steps = [("review", own)]
        if (match / "page.json").exists():
            steps.append(("page", lambda: web.publish(match, video, court, theme, {}, share=self.shared)))
        return steps

    def club_changed(self) -> None:
        """The pages rebuilt with the club as it now is, before the page reloads."""
        with self.lock:
            self.acting = None
            self.run_steps(self.pages())

    def afterwards(self) -> None:
        """What an apply leaves for later, one run at a time, once more when asked during one: the
        players' pictures, kept on the page if no build came since, then the numbers they read."""
        while True:
            self.later.wait()
            if self.stopped.is_set():
                return
            self.after_apply.set()
            self.later.clear()
            try:
                built = self.generation
                if self.stale_photos.exists():
                    try:
                        people = pictures.refresh_photos(self.match, self.video, self.site, self.stopped.is_set)
                    except pictures.Stopped:
                        # Left for the next time it opens (`stale_photos`).
                        return
                    except Exception as error:
                        self.photos_error = str(error) or type(error).__name__
                        raise
                    with self.lock:
                        if built == self.generation and not self.stopped.is_set():
                            web.patch_people(self.site, people)
                            self.page_seen = self.page_mark()
                            self.stale_photos.unlink(missing_ok=True)
                            self.page_changed()
                if not self.stopped.is_set():
                    self.questions.read_pictures(self.picture)
            except Exception:
                traceback.print_exc()
            finally:
                self.after_apply.clear()

    def run_steps(self, steps: list) -> None:
        try:
            self.at_start.update(data=self.review_data(), action=self.acting)
        except Exception:  # noqa: BLE001
            # A page opened during the run then waits for it.
            traceback.print_exc()
            self.at_start.update(data=None, action=None)
        progress = self.progress
        # The weights of the share stay as the run started: the durations it records go to the next one.
        # Its first step in the same update: a progress read in between found no step running (`eta`'s KeyError).
        progress.update(steps=[name for name, _ in steps], started=time.time(), weights=dict(self.took), done=0, since=time.time(), stage=None, own=None, passed=0.0)
        self.failure.clear()
        # The machine kept awake while it runs.
        try:
            with awake.held():
                for k, (name, work) in enumerate(steps):
                    progress.update(done=k, since=time.time(), stage=None, own=None, passed=0.0)
                    self.stopping.clear()
                    try:
                        work()
                    except Stopped:
                        break
                    except Exception as error:
                        self.failure.update(step=name, error=repr(error))
                        raise
                    self.staged(None)
                    # A step stopped short says nothing of how long it takes.
                    if not self.stopping.is_set():
                        self.took[name] = time.time() - progress["since"]
                    files.write_text(self.match / TIMINGS, json.dumps(self.took, indent=1) + "\n")
        finally:
            progress.clear()
            self.at_start.update(data=None, action=None)

    def taken(self, answered: bool = True) -> bool:
        """`lock` taken once free; False instead while a run holds it (`progress`), for a request not to wait on it
        until the run ends; with `answered` only if the run's start data (`at_start`) can answer it instead."""
        while not self.lock.acquire(timeout=0.2):
            if self.progress and (not answered or self.at_start["data"] is not None):
                return False
        if self.stopped.is_set():
            self.lock.release()
            raise Busy
        return True

    @contextmanager
    def free(self):
        """`lock` held, or Busy while a run holds it."""
        if not self.taken(answered=False):
            raise Busy
        try:
            yield
        finally:
            self.lock.release()

    def review_task(self) -> dict | None:
        """The review's run for the app's tasks: where it stands, else how the last one failed."""
        now = dict(self.progress)
        if now:
            return {"running": True, **eta(now, self.took, time.time())}
        return {"running": False, "failed": self.failure["step"], "error": self.failure["error"]} if self.failure else None

    def staged(self, name: str | None) -> None:
        """The running step's stage `name` starts (None: the step ends): the last one's time is kept, its weight counted
        as done."""
        progress = self.progress
        now, step = time.time(), progress["steps"][progress["done"]]
        if progress.get("stage"):
            key = f"{step}:{progress['stage']}"
            if not self.stopping.is_set():
                self.took[key] = now - progress["stage_since"]
            progress["passed"] = progress.get("passed", 0.0) + progress["weights"].get(key, 0.0)
        progress.update(stage=name, stage_since=now, own=None)

    def shared(self, share: float) -> None:
        """The running step, or its stage, counted that share of its work (0-1)."""
        if self.progress:
            self.progress["own"] = min(1.0, max(0.0, share))

    def warm(self) -> None:
        """Cuts the review's pictures ahead of the user, READERS at a time."""
        found, _ = self.questions.build(set())
        urls = re.findall(r"crop\?f=(\d+)&b=([\d,-]+)", json.dumps([found, self.questions.players([], self.team_names())]))
        with ThreadPoolExecutor(READERS) as pool:
            list(pool.map(lambda u: self.stopped.is_set() or self.picture(int(u[0]), tuple(int(v) for v in u[1].split(","))), dict.fromkeys(urls)))
        self.later.set()

    def team_names(self) -> list[str | None]:
        teams = web.read_teams(self.match)
        return [t["name"] for t in teams["teams"]] if teams else [None, None]

    def card_photos(self) -> dict:
        """Each player's card picture first, then the other best moments for one, as picked by
        pictures.photos; whether the cards' pictures are out of date (an apply came since), why the new
        ones failed."""
        offered = self.match / pictures.PHOTO_CANDIDATES
        photos = {
            who: [{**m, "crop": f"crop?f={m['frame']}&b={','.join(map(str, m['box']))}&card=1"} for m in found]
            for who, found in (files.read_json(offered, {})).items()
        }
        return {"photos": photos, "photosPending": self.stale_photos.exists() and not self.photos_error, "photosError": self.photos_error}

    def reports_came(self, found: dict[str, int]) -> None:
        """New reports fetched by the timer (`feedback.watch`): this match's in its questions (after an apply running),
        for the page to show once it reloads."""
        if self.match.name in found:
            with self.lock:
                self.questions.load()

    def known(self) -> list[dict]:
        """The players the review offers (`roster.active`)."""
        data = rosters.read(self.roster)
        return rosters.active(data["players"], rosters.club_teams(data))

    def offered(self) -> list[list[dict]]:
        """The names each team's cards list."""
        return typed_names(self.known(), self.team_names(), read_absent(self.match), rosters.club_teams(rosters.read(self.roster)))

    @contextmanager
    def naming(self):
        """The app's "Équipes" changes the roster and the matches' names, this one's among them: none during a run."""
        if self.updating():
            raise RuntimeError("busy")
        try:
            with self.free():
                before, cards = self.page_mark(), card_names(self.questions.table, self.match)
                yield
                if self.page_mark() != before:
                    # Undo leaves the names as they now are, in the answers it brings back too.
                    now = card_names(self.questions.table, self.match)
                    renames = {(c[0], old, now[c]) for c, old in cards.items() if now.get(c, old) != old}
                    for change in self.history:
                        change["names"] = None
                        for team, old, new in renames:
                            change["log"] = [renamed_in(x, {team}, old, new) for x in change["log"]]
                    self.page_changed()
                    self.page_seen = self.page_mark()
        except Busy:
            raise RuntimeError("busy") from None

    def review_data(self) -> dict:
        """What review.js gives the page."""
        match, questions = self.match, self.questions
        log = load_log(self.answers)
        found, _ = questions.build({entry["id"] for entry in log})
        follow_teams(self.roster, match.parent)
        names = self.offered()
        players = questions.players(self.known(), self.team_names())
        # Each marked piece, with the player it was said to be, numbered as now; not those now there.
        odd, done = {}, settled(log, self.where)
        for entry in log:
            for o, t in zip(entry.get("odd", []), entry.get("to") or [None] * len(entry.get("odd", []))):
                if piece_key(o) in done:
                    continue
                who = t if t in SAID else t and identity.lookup(questions.table, t["track"], t["frame"])
                odd[piece_key(o)] = who if isinstance(who, str) or who is None else f"{who[0]}:{who[1]}"
        conflicts = questions.conflicts(log, identity.read_names(match))
        said = {a["frame"] for a in web.answers(match, "touch")}
        publish = match / matches.PUBLISH
        return {
            "width": self.width,
            "height": self.height,
            "matchEnd": given_end(match),
            "sets": given_sets(match),
            "answered": len(log),
            "seen": seen_as(match, log),
            "analysis": analysis_stamp(match),
            **self.waiting(log),
            "built": built(log, self.shown),
            "comments": commented(read_comments(match), questions.page, log),
            "picks": sorted(film.read_picks(match)),
            "unsure": sorted(set(questions.unsure) - said),
            "said": sorted(said),
            "timeouts": timeouts.shown(match, questions.fps),
            "questions": found,
            "players": players,
            "roster": names,
            "odd": odd,
            "conflicts": conflicts,
            **self.card_photos(),
            "hosted": {**self.online, "chosen": "video" in json.loads(publish.read_text(encoding="utf-8"))} if publish.exists() else None,
            "updating": self.updating(),
            "fetched": self.fetched or None,
            "backup": self.backup_state(),
            "filmsError": self.films_error,
        }

    # The requests: `get` and `post` answer those of the match, the Handler the others.

    def get(self, path: str, query: str) -> Reply:
        route = self.gets.get(path)
        if route:
            return route(parse_qs(query))
        file = files.under(self.site, unquote(path))
        if file is None:
            return NOT_FOUND
        # A static file, by byte ranges for the video to seek.
        return Reply(file, "")

    def get_data(self, q: dict) -> Reply:
        self.follow()
        if self.taken():
            try:
                data = self.review_data()
            finally:
                self.lock.release()
        else:
            # A run goes: the page as it started, which follows the run (`running`, the request that started
            # it) and reloads once it ends.
            data = {**self.at_start["data"], "running": self.at_start["action"] or "apply"}
        return Reply(f"window.REVIEW = {json.dumps(data, separators=(',', ':'))};\n".encode(), "text/javascript")

    def get_photos(self, q: dict) -> Reply:
        if not self.taken():
            # The new pictures come after the run: the page asks again.
            pending = {k: self.at_start["data"][k] for k in ("photos", "photosError")}
            return reply({**pending, "photosPending": True, "people": {}})
        try:
            people = {k: p.get("photo") for k, p in ((page_data(self.site) or {}).get("people") or {}).items()}
            body = {**self.card_photos(), "people": people}
        finally:
            self.lock.release()
        return reply(body)

    def get_progress(self, q: dict) -> Reply:
        """Where the run stands, and whether its step can be stopped (`stops`)."""
        now = dict(self.progress)
        return reply({**eta(now, self.took, time.time()), "stops": now["steps"][now["done"]] in STOPPABLE} if now else {})

    def get_more(self, q: dict) -> Reply:
        team, number = int(q["team"][0]), int(q["identity"][0])
        questions = self.questions
        with self.free():
            log = load_log(self.answers)
            questions.avoid = {questions.segment_of(o) for entry in log for o in entry.get("odd", [])}
            seen = {questions.segment_of(r) for entry in log if entry.get("choice") == "more" for r in entry["pieces"]}
            found = questions.more(team, number, seen)
        return reply(found)

    def get_likely(self, q: dict) -> Reply:
        """For each piece ("TRACK:FRAME", `p`) of a card, the other players likeliest to be in it first: every player
        without a card (`identity`), as for a question's piece."""
        owner = (int(q["team"][0]), int(q["identity"][0])) if "identity" in q else None
        refs = [dict(zip(("track", "frame"), map(int, k.split(":")))) for k in q.get("p", [""])[0].split(",") if k]
        with self.free():
            return reply({f"{r['track']}:{r['frame']}": found for r, found in zip(refs, self.questions.likely(refs, owner))})

    def get_piece(self, q: dict) -> Reply:
        """The clip of the piece holding a picture ("track", "frame"), to see it in the video."""
        questions = self.questions
        with self.free():
            piece = questions.segment_of({"track": int(q["track"][0]), "frame": int(q["frame"][0])})
            return reply(questions.clip(*piece)) if piece else reply({"error": "no such piece"}, 404)

    def get_crop(self, q: dict) -> Reply:
        body = self.picture(int(q["f"][0]), tuple(int(v) for v in q["b"][0].split(",")), card="card" in q)
        return Reply(body, "image/jpeg") if body else Reply(b"", "text/plain", 404)

    def feedback(self, raw: bytes) -> Reply:
        """A report of what is wrong in a moment, from the review's copy of the match page: kept as the hosting's nginx keeps
        the viewers' (volleyball_stats.feedback reads both)."""
        with self.reports_lock, open(self.match / FEEDBACK, "a", encoding="utf-8") as f:
            f.write(json.dumps({"received": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "report": raw.decode()}, ensure_ascii=False) + "\n")
        return Reply(b"", "text/plain", 204)

    def post(self, path: str, body: dict) -> Reply:
        route = self.posts.get(path)
        if route:
            return route(body)
        if path not in self.edits and path != "/apply":
            return reply({"error": f"unknown {path}"}, 404)
        # Nothing starts on code the app's own update half replaced, nor waits under the restart that ends it.
        if app.UPDATING.is_set():
            return reply({"error": "busy"}, 409)
        # The app's update makes this match again: nothing changes under it, and what it made is read first.
        if self.updating():
            return reply({"error": "updating"}, 409)
        self.follow()
        questions = self.questions
        with self.free():
            self.acting = path.strip("/")
            log = load_log(self.answers)
            questions.avoid = {questions.segment_of(o) for entry in log for o in entry.get("odd", [])}
            edit = Edit(path, log, list(log))
            change = self.edits.get(path)
            saved = (change and change(edit, body)) or self.commit(path, body, edit)
        review_time.note(self.match, review_time.save_event(path, body, saved.status))
        return saved

    def post_seen(self, body: dict) -> Reply:
        """A beat of the page while the owner works on it (`review_time`)."""
        review_time.note(self.match, review_time.beat(body), review_time.beat_time(body))
        return Reply(b"", "text/plain", 204)

    def post_did(self, body: dict) -> Reply:
        """What the owner did on the page meanwhile (`review_time.events`)."""
        for at, event in review_time.events(body):
            review_time.note(self.match, event, at)
        return Reply(b"", "text/plain", 204)

    def post_failure(self, body: dict) -> Reply:
        self.failure.clear()
        return reply({})

    def post_stop(self, body: dict) -> Reply:
        """The running step stopped, when it can be (STOPPABLE): its work stops, what it made is kept."""
        now = dict(self.progress)
        if now and now["steps"][now["done"]] in STOPPABLE:
            self.stopping.set()
        return reply({})

    def post_backup(self, body: dict) -> Reply:
        if not self.can_back_up:
            return reply({"error": "no server"}, 400)
        self.back_up()
        return reply(self.backup_state())

    def post_auto_backup(self, body: dict) -> Reply:
        if not self.can_back_up or not isinstance(body.get("on"), bool):
            return reply({"error": "no server"}, 400)
        sync.set_auto(self.outputs, body["on"])
        self.wake.set()
        return reply(self.backup_state())

    def post_sync_take(self, body: dict) -> Reply:
        """The server's copy kept, this machine's set aside."""
        if self.progress:
            return reply({"error": "busy"}, 409)
        with self.free(), self.backup_lock:
            try:
                sync.take(self.match)
            except (LookupError, OSError, RuntimeError, subprocess.SubprocessError) as error:
                return failed(error, 502)
        # Everything read from the match's files again.
        return reply({}, then=self.opens(self.match.name))

    def post_sync_keep(self, body: dict) -> Reply:
        """This machine's copy kept, the server's set aside there."""
        if self.progress:
            return reply({"error": "busy"}, 409)
        with self.free(), self.backup_lock:
            try:
                sync.keep(self.match)
            except (LookupError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
                return failed(error, 502)
        self.elsewhere.clear()
        self.backed.update(at=time.strftime("%H:%M"), error=None)
        return reply({})

    def post_photo(self, e: Edit, body: dict) -> Reply:
        team, number, frame = int(body["team"]), int(body["identity"]), int(body["frame"])
        set_photo(self.match, self.questions.table, team, number, frame, body["box"])
        # Only that picture cut, the page patched; the pages built again only for a moment never scored.
        person = pictures.swap_photo(self.match, self.video, self.site, team, number, frame, body["box"], self.questions.track_at)
        if person is None:
            self.run_steps(self.pages())
        else:
            self.page_seen = self.page_mark()
            self.page_changed()
        return reply({**self.waiting(e.log), "person": person})

    def post_look(self, e: Edit, body: dict) -> Reply:
        set_look(self.match, self.questions.table, int(body["team"]), int(body["identity"]), str(body["field"]), str(body["value"]))
        self.page_seen = self.page_mark()
        self.page_changed()
        return reply(self.waiting(e.log))

    def post_end(self, e: Edit, body: dict) -> Reply:
        match, questions = self.match, self.questions
        set_end(match, body.get("time"))
        end = match_end(match)
        if end is not None:
            moved = questions.past_end(round(end * questions.fps))
            e.log, moved_names = reanchor(e.log, identity.read_names(match), moved, questions.segment_of)
            write_names(match, moved_names)
            save(self.answers, e.log)
            # Undo brings back answers pinned to the pieces now cut off.
            for change in self.history:
                change["log"], _ = reanchor(change["log"], [], moved, questions.segment_of)
        for change in self.history:
            change["names"] = None
        return reply(self.waiting(e.log))

    def post_team(self, e: Edit, body: dict) -> Reply:
        match, before = self.match, self.team_names()
        set_team(match, int(body["team"]), body.get("name"), body.get("colour"))
        for old, name in zip(before, self.team_names()):
            rosters.team_renamed(self.roster, match.parent.parent, old, name)
        # Its name follows its teams, the folders and the video with it: the review opens again on them.
        new = rename.target_name(match)
        if new and new != match.name and not self.progress and not (match.parent / new).exists() and not any(j["running"] for j in jobs.state(app.OUTPUTS)):
            # Its pictures given up first (`close`, the lock held here): nothing writes in its folders while they move.
            self.stopped.set()
            self.later.set()
            self.wake.set()
            for thread in self.side:
                thread.join(60)
            # In its own process, with the code as it now is, whenever this server started.
            run = subprocess.run([sys.executable, "-m", "volleyball_stats.rename", str(match), new, "--from-review"], capture_output=True, text=True, encoding="utf-8", errors="replace")
            if run.returncode:
                # Opened again under its name, the work given up taken up again.
                return reply({"error": run.stderr.strip()}, 400, then=self.opens(match.name))
            return reply({"renamed": new}, then=self.opens(new))
        self.run_steps(self.pages(pictures=False))
        self.later.set()
        return reply(self.waiting(e.log))

    def give_name(self, given: dict) -> None:
        """A card's name and jersey number (team, identity, name, jersey) saved; `refused`: the proposal it cleared."""
        match, questions = self.match, self.questions
        jersey, team, number = given.get("jersey"), int(given["team"]), int(given["identity"])
        # A name removed, or a proposal cleared (`refused`): that player is not in the match.
        removed = (identity.named(questions.table, identity.read_names(match)).get((team, number)) or {}).get("name") or given.get("refused")
        set_name(match, questions, team, number, given.get("name"), None if jersey in (None, "") else int(jersey))
        name_absent(match, questions.table, team, given.get("name"), removed)

    def give_proposed(self, names: list[dict]) -> None:
        """The names proposed an apply brings (those its page still showed), but on a card named since."""
        for given in names:
            team, number = int(given["team"]), int(given["identity"])
            if not str(given.get("name") or "").strip() or (identity.named(self.questions.table, identity.read_names(self.match)).get((team, number)) or {}).get("name"):
                continue
            self.give_name(given)
            review_time.note(self.match, {"save": "name", "card": f"{team}:{number}", "how": "proposed"})

    def follow_name(self, e: Edit, team: int, number: int, old: str | None) -> None:
        """The answers naming the card (team, number), `old` until now, under the name it has: those to apply, those applied
        and those an undo brings back."""
        match = self.match
        cards = card_names(self.questions.table, match)
        new = cards.get((team, number))
        if not old or not new or old == new:
            return
        alone = not any(c[0] == team and n.casefold() == old.casefold() for c, n in cards.items())

        def follow(said: dict) -> dict:
            return renamed_in(said, {team}, old, new, None if alone or old.casefold() == new.casefold() else number)

        e.log = [follow(x) for x in e.log]
        save(self.answers, e.log)
        for change in self.history:
            change["log"] = [follow(x) for x in change["log"]]
        if (applied := files.read_json(match / APPLIED)) and applied.get("answers"):
            files.write_text(match / APPLIED, json.dumps({**applied, "answers": follow(applied["answers"])}))

    def post_name(self, e: Edit, body: dict) -> Reply:
        card = int(body["team"]), int(body["identity"])
        old = (identity.named(self.questions.table, identity.read_names(self.match)).get(card) or {}).get("name")
        self.give_name(body)
        self.follow_name(e, *card, old)
        # Undo leaves the names as typed since.
        for change in self.history:
            change["names"] = None
        # A player of the other team: the card goes there, undone like an answer.
        if body.get("moved"):
            entry = self.questions.to_other_team(int(body["team"]), int(body["identity"]))
            self.history.append({"log": e.before, "names": None, "applied": False})
            del self.history[:-UNDOS]
            e.log = [*(x for x in e.log if x["id"] != entry["id"]), entry]
            save(self.answers, e.log)
        return reply(self.waiting(e.log))

    def post_comment(self, e: Edit, body: dict) -> Reply:
        comments = commented(read_comments(self.match), self.questions.page, e.log)
        key, text = int(body["rally"]), str(body["text"]).strip()
        if text:
            comments[key] = text
        else:
            comments.pop(key, None)
        write_comments(self.match, comments)
        return reply({})

    def post_pick(self, e: Edit, body: dict) -> Reply:
        picks, frame = film.read_picks(self.match), int(body["frame"])
        film.write_picks(self.match, picks | {frame} if body["picked"] else picks - {frame})
        return reply({})

    def post_timeout(self, e: Edit, body: dict) -> Reply:
        # The page shows them: an apply takes them in.
        return reply({"timeouts": timeouts.answer(self.match, self.questions.fps, body), **self.waiting(e.log)})

    def post_answer(self, e: Edit, body: dict) -> Reply | None:
        match, questions, log = self.match, self.questions, e.log
        _, refs = questions.build({entry["id"] for entry in log})
        # Corrections saved from the match tab, about no question.
        edit = str(body["id"]).startswith("edit:")
        if body["id"] not in refs and not edit:
            return reply({"error": "unknown question"}, 400)
        choice = "report" if edit else str(body["choice"])
        said = choice.split(":") if choice.startswith("player:") else None
        player = said and questions.ref(int(said[1]), int(said[2]))
        if edit or "report" in refs[body["id"]]:
            given = identity.named(questions.table, identity.read_names(match))
            # An edit sent without corrections only checks or unchecks rallies: the corrections stay.
            sent = choice == "report" and "changes" in body
            # Corrections sent from a state the log has left (another window saved since): they would replace its.
            # Or from before the match was analysed again: they name its rallies and touches of then.
            if sent and body.get("seen") is not None and body["seen"] != seen_as(match, log):
                return reply({"error": "stale"}, 409)
            changes = body.get("changes") or {}
            teams, windows, keys = questions.page_index()
            fixes = report_answer(changes, teams, windows, given, round(web.LEAD_S * questions.fps), keys) if sent else {}
            if sent:
                log[:] = superseded(log, self.shown)
            ok = [int(k) for k in body.get("checked") or []] if edit else []
            off = [int(k) for k in body.get("unchecked") or []] if edit else []
            # A rally once several joined (the page shows its first key) is unchecked whole: their locks go with it.
            joined = {j["start"] for e in web.on_parts(log, files.read_windows(match / "rallies.csv")) for j in e.get("join", [])} if off else set()
            if joined:
                off += [k for k, first in web.joined_to(web.rally_table(match)[0], joined).items() if first in off and k not in off]
            # What each rally unchecked by an edit was when last checked: to put it back.
            was = {str(k): v for k, v in (body.get("was") or {}).items() if int(k) in off and isinstance(v, dict)} if edit else {}
            asked = {entry["id"] for entry in log}
            # Before the answer: an undo after a restart takes that one away.
            log += pinned(questions.page, ok) + locked(questions.page, ok, given) + unlocked(off)
            wrong = choice == "wrong" and not edit and refs[body["id"]]["report"].get("record")
            log.append({"id": body["id"], "choice": choice, **fixes, **({"changes": changes} if sent else {}), **({"checked": ok} if ok else {}), **({"unchecked": off} if off else {}), **({"was": was} if was else {}), **({"wrong": [wrong]} if wrong else {}), "applied": False})
            # The reports on a rally checked are handled with it.
            log += [{"id": qid, "choice": "checked", "applied": False} for qid, ref in refs.items() if "report" in ref and ref["report"]["start"] in ok and qid not in asked]
        elif "rally" in refs[body["id"]]:
            log.append({"id": body["id"], "choice": choice, **rally_answer(refs[body["id"]]["rally"], choice), "applied": False})
        elif "receiver" in refs[body["id"]]:
            given = identity.named(questions.table, identity.read_names(match))
            log.append({"id": body["id"], "choice": choice, **receiver_answer(refs[body["id"]]["receiver"], choice, given, refs[body["id"]].get("start")), "applied": False})
        elif "touch" in refs[body["id"]]:
            given = identity.named(questions.table, identity.read_names(match))
            log.append({"id": body["id"], "choice": choice, **touch_answer(refs[body["id"]]["touch"], choice, given), "applied": False})
        else:
            cut = None
            if choice == "cut":
                c = next(c for c in questions.candidates["segments"] if f"piece:{c['track']}:{c['start_frame']}" == body["id"])
                cut = questions.cut(c["track"], c["start_frame"], c["end_frame"], float(body["at"]))
                if cut is None:
                    return reply({"error": "cut at the edge of the piece"}, 400)
            entry = {"id": body["id"], "choice": choice, **constraints(choice, refs[body["id"]], player, cut), "applied": False}
            # Said to be a player when earlier answers say another: the user settles it.
            if player or choice.isdigit():
                names = identity.read_names(match)
                freed, earlier = piece_conflict(log, entry, refs[body["id"]]["piece"], names, questions.segment_of)
                if earlier and not body.get("replace") and not body.get("force"):
                    return reply({"conflict": earlier}, 409)
                if earlier and body.get("replace"):
                    log = freed
            log.append(entry)
        e.log = log
        return None

    def post_odd(self, e: Edit, body: dict) -> None:
        questions = self.questions
        refs = [[{"track": int(r["track"]), "frame": int(r["frame"])} for r in body[k]] for k in ("odd", "rest")]
        to = [t if t in SAID else t and questions.ref(int(t["team"]), int(t["identity"])) for t in body.get("to") or [None] * len(refs[0])]
        owner = (int(body["owner"]["team"]), int(body["owner"]["identity"])) if body.get("owner") else None
        # Every picture marked: the card is no one's, its other pieces leave with them (`odd_entry`).
        card = [{"track": k, "frame": (a + b) // 2} for k, a, b, t, n in questions.table if (t, n) == owner] if owner and refs[0] and not refs[1] else None
        # Pictures left unmarked that an earlier mark moved here stay marked as moved.
        e.log = mark_odd(e.log, *refs, to, frozenset(settled(e.log, self.where) & {piece_key(r) for r in refs[1]}), card)
        marking = e.log[-1]["id"] if refs[0] else None
        # The player's pins on the pictures marked move to their first picture left; then
        # the earlier answers giving them those pieces let go: the latest judgment wins.
        if refs[0] and refs[1]:
            moved = {questions.segment_of(o): refs[1][0] for o in refs[0]}
            e.names_before = identity.read_names(self.match)
            e.log, e.renamed = reanchor(e.log, e.names_before, moved, questions.segment_of)
        if marking and owner:
            e.log = supersede(e.log, refs[0], marking, lambda r: self.where(r) == owner, questions.segment_of)

    def post_more(self, e: Edit, body: dict) -> None:
        # Pieces looking like a player: those kept are them, the others someone else.
        team, number = int(body["team"]), int(body["identity"])
        yes, no = ([{"track": int(r["track"]), "frame": int(r["frame"])} for r in body[k]] for k in ("yes", "no"))
        pin = self.questions.ref(team, number)
        e.log.append({
            "id": f"more:{team}:{number}:{len(e.log)}", "choice": "more", "pieces": yes + no,
            **({"same": [[pin, *yes]]} if yes else {}), **({"different": [[r, pin] for r in no]} if no else {}), "applied": False,
        })

    def post_repin(self, e: Edit, body: dict) -> None:
        # A question answer said again: its piece is `who`'s, pinned where they are.
        questions = self.questions
        track, start = (int(v) for v in str(body["id"]).split(":")[1:3])
        own = questions.segment_of({"track": track, "frame": start})
        team, number = (int(v) for v in str(body["who"]).split(":"))
        pin = questions.ref(team, number)
        e.log = [
            {**x, "same": [[r if questions.segment_of(r) == own else pin for r in g] for g in x.get("same", [])], "applied": False} if x["id"] == body["id"] else x
            for x in e.log
        ]

    def post_forget(self, e: Edit, body: dict) -> None:
        e.log = [x for x in e.log if x["id"] != body["id"]]

    def post_separate(self, e: Edit, body: dict) -> None:
        e.log = self.questions.separated(e.log, identity.read_names(self.match), body["team"], body["identity"])

    def post_cut(self, e: Edit, body: dict) -> Reply | None:
        # A piece answer in a conflict, cut where the person changes, in place of the answer.
        questions = self.questions
        track, start = (int(v) for v in str(body["id"]).split(":")[1:3])
        _, a, b = questions.segment_of({"track": track, "frame": start})
        cut = questions.cut(track, a, b, float(body["at"]))
        if cut is None:
            return reply({"error": "cut at the edge of the piece"}, 400)
        e.log = [x for x in e.log if x["id"] != body["id"]]
        e.log.append({"id": f"cut:{track}:{cut[0]['frame']}", "choice": "cut", **constraints("cut", {"choices": []}, cut=cut), "applied": False})
        return None

    def post_reports(self, e: Edit, body: dict) -> Reply:
        if not (self.match / matches.PUBLISH).exists():
            return NOT_ONLINE

        def fetched() -> None:
            try:
                # Every hosting's: the others' new ones wait for their match.
                got = feedback.fetch_all(self.outputs)
                self.fetched.update(at=time.strftime("%H:%M"), count=got.get(self.match.name, 0), error=None)
            except Exception as error:  # noqa: BLE001
                self.fetched.update(at=time.strftime("%H:%M"), count=0, error=str(error) or type(error).__name__)

        self.run_steps([("reports", fetched), ("questions", self.questions.load)])
        return self.answered(e.log, fetched=self.fetched)

    def post_host(self, e: Edit, body: dict) -> Reply:
        match, video = self.match, self.video
        if refused := not_hosted(match):
            return refused
        config = json.loads((match / matches.PUBLISH).read_text(encoding="utf-8"))
        if "video" not in config:
            if body.get("video") and not matches.password(self.outputs):
                # The first match online with its video: the password chosen with it.
                matches.set_password(self.outputs, body.get("password"))
            config = matches.choose(match, bool(body["video"]))
        # Hours of encoding only for a match that goes online with its video; copies cut by a former zoom
        # only when the owner says so (`remake`).
        remake = bool(body.get("remake"))
        needed = config["video"] and (matches.copies_missing(config) or (remake and matches.copies_stale(match, config)))
        copies = [("copies", lambda: matches.add_copies(match, video, self.shared, remake))] if needed else []
        # A first upload with the video takes the players' films and the highlights, those not made yet.
        stale = film.status(match) if matches.first_with_video(match, config) else {}
        lang = app.language(body)
        films = [(step, lambda kind=kind: self.filming(kind, lang, ends=True)) for step, kind in (("films", "players"), ("highlights", "highlights")) if stale.get(kind, {}).get("stale")]
        self.run_steps([*copies, *films, *(self.pages() if films else []), ("hosting", self.hosting)])
        return self.answered(e.log)

    def post_host_all(self, e: Edit, body: dict) -> Reply:
        if refused := not_hosted(self.match):
            return refused
        # As each match's own upload: the video copies missing or at a former height made first.
        copies = [("copies", lambda m=m, v=v: matches.add_copies(m, v, self.shared)) for m, v, _, c in matches.online(self.match.parent) if c["video"] and v.exists() and matches.copies_missing(c)]
        self.run_steps([*copies, ("hostingAll", lambda: self.hosting(every=True, lang=app.language(body)))])
        return self.answered(e.log)

    def post_films(self, e: Edit, body: dict) -> Reply:
        # The page then shows them, the hosted one on its next upload; "/film" makes the player `name`'s alone.
        path = e.path
        names = [str(body["name"])] if path == "/film" else None
        step, kind = ("highlights", "highlights") if path == "/highlights" else (path[1:], "players")
        self.run_steps([(step, lambda: self.filming(kind, app.language(body), names)), *self.pages()])
        return self.answered(e.log)

    def post_sets(self, e: Edit, body: dict) -> Reply:

        match = self.match
        set_start(match, self.questions.fps, body.get("add"), body.get("remove"))
        # The pipeline again, its identities with every answer: an apply too. Undo
        # stops here: the answers moved onto the new rallies.
        own, *published = self.pages()
        self.run_steps([("pipeline", lambda: learn.rerun(match, self.video, self.court, self.staged, on_part=self.shared)), own, ("questions", self.questions.load), *published])
        self.history.clear()
        log = load_log(self.answers)
        for entry in log:
            entry["applied"] = True
        save(self.answers, log)
        files.write_text(self.computed, json.dumps(state(match, log)))
        return self.answered(log, rebuilt=True)

    def post_undo(self, e: Edit, body: dict) -> Reply | None:
        # Refused rather than every correction waiting lost (`undo_lost`).
        if undo_lost(e.log, self.history):
            return reply({"error": "undoLost"}, 400)
        if self.history or e.log:
            e.log, e.renamed, e.undone, e.undo_applied = undo(e.log, self.history)

    def commit(self, path: str, body: dict, e: Edit) -> Reply:
        """The answers' log `e` saved, the change kept for undo; with "/apply" (or an undo past one) applied: the identities
        computed again, the pages rebuilt."""
        match, questions = self.match, self.questions
        if path == "/apply":
            self.give_proposed(body.get("names") or [])
        # An answer joining two players of different names waits for the user's go.
        if path in ("/answer", "/odd", "/more", "/repin") and not body.get("force"):
            names = identity.read_names(match)
            new = name_merges(e.log, e.renamed or names, questions.segment_of) - name_merges(e.before, names, questions.segment_of)
            if new:
                return reply({"merges": sorted(sorted(m) for m in new)}, 409)
        if path in CHANGES and (e.log != e.before or e.renamed is not None):
            self.history.append({"log": e.before, "names": e.names_before if e.renamed is not None else None, "applied": False})
            del self.history[:-UNDOS]
        if e.renamed is not None:
            write_names(match, e.renamed)
        save(self.answers, e.log)
        # A change not applied yet is only in the log; undoing one an apply followed (`undo`)
        # recomputes, as applying does.
        rebuilt = path == "/apply" or e.undo_applied
        if rebuilt:
            # The review's own page first: the questions ask what it leaves unidentified.
            own, *published = self.pages(pictures=False)
            steps = [("players", lambda: identity.rerun(match, self.video, self.squad, self.shared)), own, ("questions", questions.load)]
            if path == "/apply":
                steps.append(("roster", lambda: remember(self.roster, match.name, identity.named(questions.table, identity.read_names(match)), questions.vectors, self.team_names())))
            began = time.monotonic()
            self.run_steps(steps + published)
            # Counted in the app's log and the review's measures: how many applies a match's naming takes, how long each
            # runs and the cards it leaves without a name (`review_time`).
            answers = sum(not x.get("applied", True) for x in e.log)
            seconds = time.monotonic() - began
            print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {path.strip('/')}: {answers} answers, {seconds:.0f} s", flush=True)
            names = identity.named(questions.table, identity.read_names(match))
            if path == "/apply":
                note_present(match, names)
            cards = {(t, n) for *_, t, n in questions.table if n}
            scattered = sum(len(g) for x in e.log for g in x.get("scattered", []))
            review_time.note(match, {"applied": path.strip("/"), "answers": answers, "s": round(seconds, 1), "cards": len(cards), "unnamed": len(cards - {k for k, v in names.items() if v.get("name")}), "scattered": scattered})
            self.later.set()
            if path == "/apply":
                e.log = e.log + lock_parts(match, e.log, questions.page, names)
            for entry in e.log:
                entry["applied"] = True
            for change in self.history:
                change["applied"] = True
            save(self.answers, e.log)
            files.write_text(self.computed, json.dumps(state(match, e.log)))
            # The page was built from these answers: only their `applied` flags changed since, which it does not show.
            if (self.site / web.BUILT_FROM).exists():
                files.write_text(self.site / web.BUILT_FROM, web.review_inputs(match, self.video, self.court, self.theme))
        return self.answered(e.log, rebuilt, e.undone)


def read_review(match: Path, theme: str, port: int, roster: Path, opens=None) -> Review:
    """The review of `match`, with the video, court and squad its source.json says."""
    given = files.read_json(match / files.SOURCE, {})
    if not given.get("video") or not given.get("court"):
        raise ValueError(f"{match / files.SOURCE} names no video or court")
    squad = identity.parse_squad(given["squad"]) if given.get("squad") else None
    return Review(match, Path(given["video"]), Path(given["court"]), squad, theme, port, roster, opens)


class Server(ThreadingHTTPServer):
    """The review's server: the list of the matches of `out`, and `review`'s match when one is open, another opened in its
    place without stopping (`open`). Quiet when a page goes before its answer (a reload, a closed tab)."""

    # On Windows it would let two servers answer on one port; elsewhere it frees a port just left.
    allow_reuse_address = not procs.WINDOWS

    def __init__(self, out: Path, theme: str, port: int, roster: Path) -> None:
        self.out, self.theme, self.port, self.roster = out, theme, port, roster
        self.review: Review | None = None
        # The match being opened (`open`), and the last one that failed to, with why.
        self.opening: str | None = None
        self.failed: dict[str, str] | None = None
        self.switching = threading.Lock()
        # On the local network too when the app says so (`network`): the process starts again to change it.
        self.lan = network.shared(app.OUTPUTS)
        super().__init__((network.bind(app.OUTPUTS), port), Handler)
        # The one given, or the one found for port 0.
        self.port = self.server_address[1]

    def server_bind(self) -> None:
        """HTTPServer's, without its look-up of the machine's full name (`socket.getfqdn`), unused here: 35 s on some
        Macs (GitHub's) before the server answers."""
        socketserver.TCPServer.server_bind(self)
        host, self.server_port = self.server_address[:2]
        self.server_name = str(host)

    @property
    def lock(self):
        """What a restart or a stop takes first: no answer is being saved."""
        return self.review.lock if self.review else None

    def open(self, name: str) -> Callable[[], None]:
        """The review of the match `name`, a ready one of the list, in place of the one open (or the same read again from
        its files): what starts it once the response has left. Meanwhile /current and the match's requests answer busy;
        if it fails, the list alone. LookupError for another name, Busy while another opens."""
        match = openable(self.out, name)
        with self.switching:
            if self.opening:
                raise Busy
            self.opening, self.failed = name, None
        return lambda: threading.Thread(target=self.switch, args=(match,), daemon=True).start()

    def let_go(self) -> None:
        """The match open closed, the list alone left."""
        old, self.review = self.review, None
        if old:
            old.close()

    def switch(self, match: Path) -> None:
        try:
            self.let_go()
            if not jobs.is_running(app.OUTPUTS, app.LEARN):
                learn.put_back(match)
            review = read_review(match, self.theme, self.port, self.roster, self.open)
            review.start()
            self.review = review
        # SystemExit too: some steps end so on the command line (an unknown theme).
        except (Exception, SystemExit) as error:  # noqa: BLE001
            traceback.print_exc()
            self.failed = {"failed": match.name, "error": str(error) or type(error).__name__}
        finally:
            self.opening = None

    def arguments(self) -> list[str]:
        """This server's options with the match open now, its page already open: to start it again."""
        review = self.review
        return [*([str(review.match)] if review else []), "--outputs", str(self.out), "--theme", self.theme, "--port", str(self.port), "--roster", str(self.roster), "--no-browser", *(["--with-window"] if presence.ON else []), *(["--with-app"] if presence.APP else [])]

    def may_stop(self) -> bool:
        """Whether the app may stop now (`presence`): no match being opened, no update, no job, no apply nor what it leaves
        for later."""
        review = self.review
        return not self.opening and not app.UPDATING.is_set() and (review.may_stop() if review else not any(j["running"] for j in jobs.state(app.OUTPUTS)))

    def reports_came(self, found: dict[str, int]) -> None:
        review = self.review
        if review:
            review.reports_came(found)

    def handle_error(self, request, client_address) -> None:
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


def page_error(body: dict) -> Reply:
    """A failure a page of the app met or showed (`lib/pageErrors.ts`), in the app's log: bugs no one tells of."""
    text = lambda key, size: str(body.get(key) or "")[:size].replace("\n", "\n  ")  # noqa: E731
    detail = text("detail", 2000)
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} page {text('kind', 20)} on {text('page', 200)}: {text('text', 500)}" + (f"\n  {detail}" if detail else ""), file=sys.stderr, flush=True)
    return Reply(b"", "text/plain", 204)


class Handler(BaseHTTPRequestHandler):
    """The review's requests: the list's and the app's, the match's to its `Review`."""

    server: Server

    def log_message(self, *_) -> None:
        pass

    def do_GET(self) -> None:
        self.answer(self.get)

    def do_HEAD(self) -> None:
        """Whether a page is there: what the online pages ask of a match's video (`keyOpens`), seen in the preview."""
        found = self.get() if self.path.startswith("/preview/") else NOT_FOUND
        self.send_response(found.status)
        if found.location:
            self.send_header("Location", found.location)
        self.end_headers()

    def do_POST(self) -> None:
        self.answer(self.post)

    def answer(self, handle: Callable[[], Reply]) -> None:
        """`handle`'s response, then what it leaves to do; 400 for a request it cannot read (a field missing or of the wrong type)."""
        try:
            found = handle()
        except Busy:
            found = reply({"error": "busy"}, 503)
        except (LookupError, TypeError, ValueError, AttributeError, StopIteration) as error:
            traceback.print_exc()
            found = reply({"error": repr(error)}, 400)
        except Exception as error:  # noqa: BLE001
            # Its own failure (a disk full, a step of an apply): told to the page, which else sees the connection cut.
            traceback.print_exc()
            found = reply({"error": repr(error)}, 500)
        # Then whatever happened to the response: a page gone before it (a closed tab) still restarts or quits the server.
        try:
            self.send(found)
        finally:
            if found.then:
                found.then()

    def send(self, found: Reply) -> None:
        if found.location:
            self.send_response(found.status)
            self.send_header("Location", found.location)
            self.end_headers()
            return
        # A file: by byte ranges, for a video to seek (a card's video for the import's player, the review's).
        if isinstance(found.body, Path):
            return send_file(self, found.body, found.kind or None)
        self.send_response(found.status)
        self.send_header("Content-Type", found.kind)
        self.send_header("Content-Length", str(len(found.body)))
        self.send_header("Cache-Control", "no-store")
        if found.cookie:
            self.send_header("Set-Cookie", found.cookie)
        self.end_headers()
        self.wfile.write(found.body)

    def end_headers(self) -> None:
        # On the local network (plain http) a browser does not say which site asks: it keeps a `<script>` or an image of
        # another one from reading the answer.
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        super().end_headers()

    def ours(self) -> bool:
        """Whether a request comes from the review itself: binding 127.0.0.1 keeps other machines
        out unless the app opens it to the local network (`network`), not another site open in the same
        browser (its requests name another Origin or a cross-site Sec-Fetch-Site) nor one rebinding its
        domain to this machine (another Host)."""
        return same_site(self.headers, self.server.port, self.server.lan)

    def app_context(self) -> dict:
        review = self.server.review
        # None is open while one opens: the server answers for it.
        return {**review.app_context(), "let_go": self.server.let_go} if review else {"busy": lambda: bool(self.server.opening)}

    def get(self) -> Reply:
        s, review = self.server, self.server.review
        if not self.ours():
            return FORBIDDEN
        url = urlparse(self.path)
        if url.path in SPELLINGS:
            return moved(SPELLINGS[url.path] + (f"?{url.query}" if url.query else ""))
        if url.path == "/current":
            if s.opening:
                return reply({"opening": s.opening}, 503)
            return reply({"name": review.match.name if review else None, **(s.failed or {})})
        if url.path == "/" or (url.path == "/review" and not review):
            return moved("/matches/")
        found = network_route("GET", url.path, {}, s.port, s.lan, self.app_context()["busy"]) or app.handle("GET", url.path, url.query, {}, lambda: match_list(s.out), **self.app_context())
        if found:
            return Reply(*found)
        if url.path == "/matches.json":
            return reply(match_list(s.out))
        if url.path.startswith("/matches/"):
            # A match's card opened in a new tab: a match opens from the list alone.
            name = unquote(url.path).removeprefix("/matches/")
            if name and files.under(s.out, f"{name}/{files.SOURCE}"):
                return moved("/matches/")
            page = list_page(url.path, s.out, s.theme)
            return Reply(*page) if page else NOT_FOUND
        if url.path.startswith("/preview/"):
            return preview_page(url.path, app.OUTPUTS, s.theme)
        if url.path == "/git":
            return reply(behind_now())
        if not review:
            return BUSY if s.opening else NOT_FOUND
        return review.get(url.path, url.query)

    def post(self) -> Reply:
        s, review, path = self.server, self.server.review, self.path
        # A JSON body: a page elsewhere can only send a form or plain text without asking.
        known = review or s.opening or path in ("/open", "/pull") or path.startswith("/app/")
        if not self.ours() or not known or self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            return FORBIDDEN
        size = int(self.headers.get("Content-Length", 0))
        if not 0 <= size <= (CLUB_BODY if path in ("/app/club", "/app/teams/player") else MAX_BODY):
            return reply({"error": "body too large"}, 413)
        raw = self.rfile.read(size)
        if review and path == "/feedback":
            return review.feedback(raw)
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            return reply({"error": "not json"}, 400)
        if path == "/app/page-error":
            return page_error(body)
        if path.startswith("/app/"):
            answer = network_route("POST", path, body, s.port, s.lan, self.app_context()["busy"]) or app.handle("POST", path, "", body, lambda: match_list(s.out), **self.app_context()) or NOT_FOUND

            def then() -> None:
                network_restart(path, body, answer, s.arguments(), s.lock)
                if path == "/app/update" and answer[2] == 200:
                    app.restart_after(s.arguments(), s.lock)
                if path == "/app/quit" and answer[2] == 200:
                    app.stop_after(s.lock)

            return Reply(*answer[:3], then=then)
        if path in ("/pull", "/open"):
            if app.UPDATING.is_set():
                return reply({"error": "busy"}, 409)
            return pulled(body, s.out) if path == "/pull" else self.open(body)
        return review.post(path, body) if review else BUSY

    def open(self, body: dict) -> Reply:
        """The review on the match `name` (the match open already opens)."""
        s, review = self.server, self.server.review
        try:
            name = body["name"]
            openable(s.out, name)
        except (LookupError, TypeError, ValueError):
            return reply({"error": "no such match"}, 400)
        if review and name == review.match.name:
            return reply({})
        # The match open goes on while it runs: only another waits.
        if (review and review.progress) or s.opening:
            return reply({"error": "busy"}, 409)
        try:
            return reply({}, then=s.open(name))
        except Busy:
            return reply({"error": "busy"}, 409)


def serve(out: Path, theme: str, port: int, browser: bool, roster: Path, match: Path | None = None) -> None:
    """The list of the matches of `out`, and `match`'s review if given, until the process stops."""
    # The footage shows real people: this machine only, unless the app opens it to the local network.
    try:
        server = Server(out, theme, port, roster)
    except OSError as error:
        raise SystemExit(f"Port {port} is taken by another program ({error.strerror or error}): close it, or start with --port and another number.") from None
    # The pages this server's code goes with, whatever is built while it runs.
    for template in (web.TEMPLATE, matches.TEMPLATE):
        web.built(template)
    web.code_stamp()
    if match:
        server.switch(match)
    threading.Thread(target=backing_all, args=(out.parent, lambda: not server.review and not server.opening), daemon=True).start()
    threading.Thread(target=feedback.watch, args=(out.parent, server.reports_came), daemon=True).start()
    presence.watch(server.may_stop, lambda: server.lock)
    app.auto_update(lambda: not server.review and server.may_stop(), lambda: app.restart_after(server.arguments(), server.lock))
    url = f"http://127.0.0.1:{port}/{'review' if match else 'matches/'}"
    print(f"Review: {url} (Ctrl+C to stop)", flush=True)
    if browser:
        app.open_browser(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Review the doubtful player identities on the video, in the browser.")
    parser.add_argument("match", type=Path, nargs="?", help="The match's outputs directory (outputs/matches/VIDEO) or its name, as /current gives it. Default: the list of the matches")
    parser.add_argument("--outputs", type=Path, default=Path("outputs/matches"), help="Where the list of the matches looks")
    parser.add_argument("--video", type=Path, help="Default: the match's source.json")
    parser.add_argument("--court", type=Path, help="Court calibration JSON the match was run with. Default: the match's source.json")
    parser.add_argument("--squad", type=identity.parse_squad, help="Players per team, N or N1,N2")
    parser.add_argument("--theme", default=web.CLUB, help="Club theme of the pages (web.py): the app's by default")
    parser.add_argument("--roster", type=Path, default=ROSTER, help=f"The club's named players across matches (default: {ROSTER})")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--no-browser", action="store_true", help="Do not open the page in the browser")
    parser.add_argument("--with-window", action="store_true", help="Stop once the app's last window closes, no job running (`stats`)")
    parser.add_argument("--with-app", action="store_true", help="Stop once the Mac app quits (its pipe on stdin ends), no job running")
    args = parser.parse_args()
    applog.start(app.LOG)
    presence.ON, presence.APP = args.with_window, args.with_app
    if args.match is None:
        return serve(args.outputs, args.theme, args.port, not args.no_browser, args.roster)
    if not args.match.exists() and (args.outputs / args.match).is_dir():
        args.match = args.outputs / args.match
    source = args.match / files.SOURCE
    given = files.read_json(source, {})
    video, court = args.video or given.get("video"), args.court or given.get("court")
    if not video or not court:
        parser.error(f"--video and --court: {source} does not say them")
    squad = args.squad or (identity.parse_squad(given["squad"]) if given.get("squad") else None)
    # Kept there for the review to read (`read_review`), again whenever it opens.
    files.write_source(args.match, video, court, squad)
    serve(args.match.parent, args.theme, args.port, not args.no_browser, args.roster, args.match)


if __name__ == "__main__":
    main()
