"""The social networks' endpoint (docs/social.md): for every match online whose review is applied, its picture
(`post.jpg`, poster.py) and its facts in words (`post.json`: the teams, the sets, our team's numbers, the caption's rules; no player named, the owner's
call, 17 Dec), and their list newest first (`feed.json`). The owner's AI
reads them, writes the captions and posts; the app does neither.

They go on our own server beside the site's folder (`social/`), read only through a token's link,
`<site>/social/<id>/<expires>/<signature>/feed.json`: nginx's secure_link checks the signature (md5 of the expiry, the
id and the token's key) and the expiry, its map the id's key in TOKENS, which the app writes (docs/nginx.conf). TOKENS is
the tokens' one record, so that both machines see the same ones: off, its lines are commented out and every token is
refused. A token's line: `"<id>" "<key>"; # <expires> <created> <name>`, times in seconds since 1970. The files carry
PLACEHOLDER where their links name the token: nginx puts the one asked with in its place (sub_filter).
"""

import base64
import hashlib
import json
import re
import secrets
import shlex
import subprocess
import threading
import time
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

from volleyball_stats import files, matches, poster, sync, transfer

FOLDER = "social"
TOKENS = "social_tokens.conf"
# A line per use of a token: nginx's ISO time, its id (docs/nginx.conf).
USES = "feedback/social.log"
# The last push's failure, for the Site tab.
STATE = "social.json"
DAYS = (7, 30, 90, 365)
PLACEHOLDER = "__TOKEN__"
HEADER = "# volleyball-stats social: {}"
LINE = re.compile(r'^(#?)"([0-9a-f]{16})" "([A-Za-z0-9_-]{32})"; # (\d+) (\d+) (.*)$')
NAME_LONGEST = 40
# One push at a time from the app.
LOCK = threading.Lock()
# What review.APPLIED names: the review's answers applied once (review.py loads the models' code).
APPLIED = "identity_applied.json"
RULES = [
    "Write the caption in French, for the club's followers.",
    "Name no player: speak of the teams only.",
    "Stay positive.",
    "Post `picture` as the image: no other picture nor video of the match.",
    "Link the match's page (`page`).",
]


def config_of(outputs: Path) -> dict:
    """The server the matches go online on, with its public address; LookupError("server") without."""
    found = sync.server(outputs)
    if not found or not found.get("url"):
        raise LookupError("server")
    return found


def service(config: dict) -> PurePosixPath:
    """The server's folder holding the site's folder: `social/`, TOKENS and the reports' folder sit there."""
    return PurePosixPath(config["upload"].split(":", 1)[1].rstrip("/")).parent


def signature(token_id: str, key: str, expires: int) -> str:
    """nginx's secure_link_md5 "$social_expires $social_id $social_key", in base64url without its padding."""
    return base64.urlsafe_b64encode(hashlib.md5(f"{expires} {token_id} {key}".encode()).digest()).decode().rstrip("=")


def link(url: str, token: dict) -> str:
    """The feed's address for `token`, the site at `url`."""
    return f"{url.rstrip('/')}/{FOLDER}/{token['id']}/{token['expires']}/{signature(token['id'], token['key'], token['expires'])}/feed.json"


def parse(text: str) -> dict:
    """TOKENS's content: whether the endpoint is on, and its tokens (id, key, expires, created, name)."""
    lines = text.splitlines()
    tokens = []
    for line in lines:
        found = LINE.match(line)
        if found:
            tokens.append({"id": found[2], "key": found[3], "expires": int(found[4]), "created": int(found[5]), "name": found[6]})
    return {"on": bool(lines) and lines[0] == HEADER.format("on"), "tokens": tokens}


def lines_of(state: dict, now: float) -> list[str]:
    """TOKENS's lines for `state`, the expired tokens left out; off, each commented out."""
    mark = "" if state["on"] else "#"
    kept = [t for t in state["tokens"] if t["expires"] > now]
    return [HEADER.format("on" if state["on"] else "off"), *(f'{mark}"{t["id"]}" "{t["key"]}"; # {t["expires"]} {t["created"]} {t["name"]}' for t in kept)]


def ssh(config: dict, command: str, timeout: float = 30) -> str:
    from volleyball_stats import server

    return server.ssh(config, command, timeout)


def read(config: dict) -> tuple[dict, dict[str, str]]:
    """The endpoint's state on the server, and each token's last use by its id (nginx's ISO time)."""
    folder = service(config)
    tokens, log = shlex.quote(str(folder / TOKENS)), shlex.quote(str(folder / USES))
    text = ssh(config, f"cat {tokens} 2>/dev/null; echo ::uses; awk '{{l[$2]=$1}} END {{for (k in l) print k, l[k]}}' {log} 2>/dev/null; true")
    conf, _, uses = text.partition("::uses\n")
    return parse(conf), {k: v for k, _, v in (line.partition(" ") for line in uses.splitlines()) if v}


def write(config: dict, state: dict) -> None:
    """TOKENS made `state` on the server, nginx reloaded (`matches.conf_command`)."""
    ssh(config, matches.conf_command(service(config), TOKENS, lines_of(state, time.time())), timeout=60)


def applied(outputs: Path, data: dict) -> bool:
    """Whether the match of the page `data` is here, its review applied: its facts are right."""
    return any((outputs / "matches" / name / APPLIED).exists() for name in [data["name"], *(data.get("aliases") or [])])


def here(outputs: Path, data: dict) -> bool:
    """Whether the match of the page `data` is on this machine."""
    return any((outputs / "matches" / name).is_dir() for name in [data["name"], *(data.get("aliases") or [])])


def result_of(mine: set[int], won: tuple[int, int]) -> str | None:
    """A match's result for our team (`mine`), the sets `won` by each: "won", "lost" or "draw", "derby" between two of ours,
    None without a score or a team of ours."""
    if len(mine) == 2:
        return "derby"
    if not mine or not any(won):
        return None
    ours, theirs = won if 1 in mine else won[::-1]
    return "won" if ours > theirs else "lost" if ours < theirs else "draw"


def post(data: dict, page: str, base: str) -> dict:
    """The facts of the page `data`, online at `page`, its files' links under `base`."""
    teams, mine = data.get("teams") or [{}, {}], poster.ours(data)
    won = poster.won_sets(data)
    return {
        "match": data["name"],
        "date": data.get("date"),
        "day": matches.french_date(data.get("date")),
        "teams": [
            {"name": t.get("name"), "ours": k + 1 in mine, "sets": won[k], **({"facts": poster.team_facts(data, k + 1)} if k + 1 in mine else {})}
            for k, t in enumerate(teams[:2])
        ],
        "sets": [f"{a}-{b}" for a, b in matches.set_scores(data)],
        "result": result_of(mine, won),
        "page": page,
        "picture": f"{base}post.jpg",
        "rules": RULES,
    }


def _save(path: Path, content: bytes) -> None:
    """`content` in `path` unless it holds it already: an unchanged file keeps its time, the push skips it."""
    if not path.exists() or path.read_bytes() != content:
        path.parent.mkdir(parents=True, exist_ok=True)
        files.write_bytes(path, content)


def build(outputs: Path, config: dict, online: Iterable[str] = ()) -> Path:
    """outputs/social/: a post per match of the site whose review is applied, and their feed. A match this machine does not
    have keeps its post when it has one `online` (its folder's name): the machine that has it applied its review."""
    site, url = Path(config["site"]).expanduser(), config["url"].rstrip("/")
    base = f"{url}/{FOLDER}/{PLACEHOLDER}/"
    out = outputs / FOLDER
    feed, made, club = [], set(), None
    for path in sorted(site.glob("*/data.js")):
        folder = path.parent
        data = matches.page_of(folder)
        if not (applied(outputs, data) or (folder.name in online and not here(outputs, data))):
            continue
        club = club or (data.get("club") or {}).get("name")
        facts = post(data, f"{url}/{folder.name}/", f"{base}{folder.name}/")
        _save(out / folder.name / "post.json", (json.dumps(facts, ensure_ascii=False, indent=1) + "\n").encode())
        _save(out / folder.name / "post.jpg", poster.of(folder, data))
        made.add(folder.name)
        feed.append({"match": data["name"], "date": data.get("date"), "title": data.get("title"), "teams": [t["name"] for t in facts["teams"]], "result": facts["result"], "post": f"{base}{folder.name}/post.json", "picture": facts["picture"]})
    feed.sort(key=lambda m: (m["date"] or "", m["match"]), reverse=True)
    about = {"club": club, "matches": feed, "rules": RULES}
    _save(out / "feed.json", (json.dumps(about, ensure_ascii=False, indent=1) + "\n").encode())
    for gone in [p for p in out.iterdir() if p.is_dir() and p.name not in made]:
        for file in gone.iterdir():
            file.unlink()
        gone.rmdir()
    return out


def upload(outputs: Path, config: dict) -> None:
    """outputs/social/ built, then made the server's `social/`."""
    online = ssh(config, f"ls -1 {shlex.quote(str(service(config) / FOLDER))} 2>/dev/null; true").split()
    local = build(outputs, config, online)
    host = config["upload"].split(":", 1)[0]
    argv = ["rsync", "-rt", "--delete", "-e", matches.ssh_shell(config["key"]), f"{local}/", f"{host}:{service(config) / FOLDER}/"]
    done = subprocess.run(transfer.local(argv), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if done.returncode:
        raise RuntimeError((done.stderr.strip().splitlines() or [f"rsync: {done.returncode}"])[-1])


def failed(outputs: Path, error: str | None) -> None:
    """The last push's failure, None once one went through."""
    files.write_text(outputs / STATE, json.dumps({"error": error, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}) + "\n")


def refresh(outputs: Path) -> str | None:
    """The posts put online again when the endpoint is on (after an upload). A failure is recorded for
    the Site tab and returned, never raised: what triggered it went through."""
    with LOCK:
        try:
            config = config_of(outputs)
            if not read(config)[0]["on"]:
                return None
            upload(outputs, config)
        except LookupError:
            return None
        except Exception as error:  # noqa: BLE001
            failed(outputs, str(error) or type(error).__name__)
            return str(error) or type(error).__name__
        failed(outputs, None)
        return None


def view(outputs: Path) -> dict:
    """The Site tab's "Données pour IA et applis": on or off, the tokens without their key (newest first, with their last use), the
    last push's failure."""
    config = config_of(outputs)
    state, uses = read(config)
    now = time.time()
    when = lambda at: time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(at))  # noqa: E731
    tokens = [
        {"id": t["id"], "name": t["name"], "created": when(t["created"]), "expires": when(t["expires"]), "expired": t["expires"] <= now, "used": uses.get(t["id"])}
        for t in sorted(state["tokens"], key=lambda t: -t["created"])
    ]
    last = files.read_json(outputs / STATE, {}) or {}
    return {"on": state["on"], "tokens": tokens, "error": last.get("error") if state["on"] else None}


def switch(outputs: Path, on: bool) -> None:
    """The endpoint turned on (the posts put online first) or off (every token refused at once, kept for a turn back on)."""
    config = config_of(outputs)
    state = read(config)[0]
    if on:
        with LOCK:
            try:
                upload(outputs, config)
            except Exception as error:
                failed(outputs, str(error) or type(error).__name__)
                raise
            failed(outputs, None)
    write(config, {**state, "on": on})


def clean_name(name: object) -> str:
    """A token's name on one line, NAME_LONGEST at most; ValueError("name") for none."""
    text = " ".join(str(name or "").split())[:NAME_LONGEST]
    if not text:
        raise ValueError("name")
    return text


def create(outputs: Path, name: object, days: object) -> str:
    """A new token named `name`, valid `days` (DAYS); its link, which the app shows once: only nginx keeps its key."""
    if days not in DAYS:
        raise ValueError("days")
    config = config_of(outputs)
    state = read(config)[0]
    now = int(time.time())
    token = {"id": secrets.token_hex(8), "key": secrets.token_urlsafe(24), "expires": now + days * 86400, "created": now, "name": clean_name(name)}
    write(config, {**state, "tokens": [*state["tokens"], token]})
    return link(config["url"], token)


def revoke(outputs: Path, token_id: object) -> None:
    """The token `token_id` refused from now on; LookupError for one the server does not list."""
    config = config_of(outputs)
    state = read(config)[0]
    if not any(t["id"] == token_id for t in state["tokens"]):
        raise LookupError("token")
    write(config, {**state, "tokens": [t for t in state["tokens"] if t["id"] != token_id]})

