"""The list of the match pages of a site, for hosting several matches.

    uv run python -m volleyball_stats.matches SITE [--theme NAME]
    uv run python -m volleyball_stats.matches --all outputs/matches [--only MATCH ...] [--code] [--theme NAME]
    uv run python -m volleyball_stats.matches --export ZIP --match outputs/matches/MATCH [--match ...]

Each SITE/NAME/ holds a match page (web.py --out SITE/NAME), renamed after the match's date and teams
(SITE/2026-10-25-aspom-begles-vs-talence/) to make its address. SITE/index.html lists them newest
first from their data.js, each linking to its folder. The list is a page of its own (matches_site/, built
from web/ with `npm run build`), its matches in matches.js. `host` rebuilds a match's two hosted pages
and uploads the site, as the review does after each change when the match folder holds publish.json;
`host_all` (`--all`) rebuilds every match online (those named by `--only` when given), every other page taking the code as built
(`--code`: the code alone), and uploads them at once; those with a newer copy on the server (`sync.behind`) stay as they are
online. The pages' code sits once in the site's assets/ (`share_code`). `export` (`--export`) zips the public pages and their
list instead, for a host of one's own.
"""

import argparse
import gzip
import hashlib
import html
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Container
from datetime import date
from pathlib import Path, PurePath, PurePosixPath

import cv2
import numpy as np
from PIL import Image

from volleyball_stats import club_settings, decode, files, fonts, icon, jobs, points, tables, timeline, transfer, updates, video_copies, web
from volleyball_stats.web import CLUB, club_page

TEMPLATE = Path(__file__).with_name("matches_site")
APP_JS = "app.js"
# The club's teams for the list's "Équipes" tab (`write_teams`), in a video/ folder: the videos' password guards it as a
# match's (docs/nginx.conf).
TEAMS = "teams"
# The list's own folders, which no match folder may take.
RESERVED = ("assets", "club", TEAMS)
# The site's code, every page's in one folder named by content (`share_code`): an upload sends a new build once, whatever the
# number of matches. A file no page names any more goes RETIRED_DAYS after, a page open from before still finding it; the
# days in RETIRED, beside them. CODE says what code the site runs: an older app does not put its own back (`newer_code`).
ASSETS, RETIRED, RETIRED_DAYS, CODE = "assets", "retired.json", 7, "code.json"
SCENE3D = "scene3d.js"
# What a page names in the shared folder: its scripts, styles and 3D view.
ASSET_NAMES = re.compile(r'(?:\./|\.\./|\.\./\.\./)assets/([^"\'?#/]+)')
SCENE_TAG = re.compile(r'[ \t]*<meta name="scene3d"[^>]*>\n?')
REDIRECTS = "redirects.json"
# Where a match folder says how to host it.
PUBLISH = "publish.json"
# The one password of every match's video, in the outputs folder: only this user may read it (`files.write_secret`) and the
# machines share it (`backup.SHARED`); the server and the viewers' cookie hold only its fingerprint. Before 19 Nov each match
# had its own, sealed by a master password, in the match's folder under the same name: removed once the password is set.
PASSWORD = "video_password.json"
# A shared link carries the fingerprint, which a short password gives away offline.
PASSWORD_MIN, PASSWORD_MAX = 10, 200
KEY = re.compile(r"[0-9a-f]{64}")
# In a hosted match's folder, what its pages were built from (`made_from`): unchanged, an update only puts the page's code
# in (`web.renew_code`). Online with them: the mirror brings it back with the pages another machine built.
MADE = "made.json"
# What `made_from` leaves out of a match folder: what hosting, syncing and opening the review write without a change of the
# match, and the review page's copy of the page's code (its data counts, without its `v`); files from MADE_BIG bytes count
# by their size and time to the second, not their content.
MADE_SKIP = (PASSWORD, "hosted.json", "hosted_page.json", ".sync.json", "review_timings.json", *tables.CACHES, "photos_stale", "site", "before-rerun", "backup-*", "*.tmp", ".~tmp~", "tracking_parts")
MADE_REVIEW = ("assets", "scene3d.js", "review-app.js", "index.html", "data.js")
MADE_BIG = 8 << 20
# The owner's server: the docker compose service whose nginx serves the site (docs/hosting.md); any other reloads nginx itself.
SERVICE = "volleyballstats"
VIDEO_SALT = "volleyball:"
# Text files from COMPRESS_FROM bytes get a gzip copy the host sends as it is (nginx gzip_static):
# compressing players.js (5.7 MB) per request cost the first match's host over a second of CPU.
COMPRESSED, COMPRESS_FROM = (".js", ".css", ".html", ".json", ".svg"), 1024


# A shared link's picture: the size messaging apps show large.
CARD_W, CARD_H = 1200, 630
PREVIEW = "preview.png"
MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")
SHARED_TAGS = re.compile(r"[ \t]*<meta (?:property=\"og:|name=\"twitter:)[^>]*>\n?")
# Where a match page's list is, for its link back to it.
LIST_TAG = re.compile(r'[ \t]*<meta name="list"[^>]*>\n?')
# The list on a phone's home screen (`installable`): what the browser reads to install it, and its icon's sizes.
MANIFEST = "manifest.webmanifest"
APP_ICONS = (192, 512)
# The ball's share of the app icon, on white: a phone cuts the icon to its own shape, a circle at the tightest.
APP_ICON_BALL = 0.72
# An update's stages (jobs.Stages) and their seconds before one is measured on this machine, kept in outputs/TIMINGS:
# the site read from the server, each match rebuilt ("match:NAME"), the site uploaded and checked.
TOOK = {"copies": 1800.0, "films": 600.0, "mirror": 10.0, "match": 15.0, "upload": 30.0}
TIMINGS = "hosting_timings.json"
# The site exported for a host of one's own (`export`): outputs/EXPORT, its folder inside the zip unless named in the
# page's language, its stages' durations.
EXPORT, EXPORT_FOLDER, EXPORT_TIMINGS = "export/site.zip", "matchs", "export_timings.json"
EXPORT_TOOK = {"match": 10.0, "zip": 5.0}


def update_stages(outputs: Path, names: list[str]) -> jobs.Stages:
    """The stages of an update of the matches `names`."""
    return jobs.Stages(outputs / TIMINGS, ["mirror", *(f"match:{n}" for n in names), "upload"], TOOK)


def page_of(folder: Path) -> dict:
    """The data.js of the match page in `folder`, which has one."""
    page = web.page_data(folder)
    if page is None:
        raise FileNotFoundError(folder / "data.js")
    return page


def listed(folder: Path, data: dict | None = None) -> dict:
    """What the list shows of the match page in `folder`, from its data.js (`data`, when already read)."""
    data = data or page_of(folder)
    return {
        "path": f"{folder.name}/",
        "name": data["name"],
        "date": data.get("date"),
        "title": data.get("title"),
        "teams": data.get("teams"),
        "scores": data.get("scores"),
        "sets": len({r["set"] for r in data["rallies"]}),
        "rallies": len(data["rallies"]),
        "v": data.get("v"),
    }


def slug(text: str) -> str:
    """Lowercase ASCII words joined by dashes: "ASPOM Bègles" -> "aspom-begles"."""
    return "-".join(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()))


def address(match: dict) -> str:
    """The folder of a listed match: its date (else its video's name) and its named teams."""
    return slug(" ".join([match["date"] or match["name"], " vs ".join(t["name"] for t in match["teams"] or [] if t["name"])]))


set_scores = points.set_scores


def french_date(date: str | None) -> str | None:
    """"2026-10-29" -> "29 octobre 2026"."""
    if not date:
        return None
    year, month, day = date.split("-")
    return f"{int(day)} {MONTHS[int(month) - 1]} {year}"


def _bgr(colour: str | None, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    return (int(colour[5:7], 16), int(colour[3:5], 16), int(colour[1:3], 16)) if colour else fallback


def _write(card: np.ndarray, text: str, middle: int, baseline: int, size: int, weight: int, colour: tuple[int, int, int], widest: int) -> None:
    """`text` centred on `middle`, smaller if it would be wider than `widest`."""
    face = fonts.face("Arial Bold.ttf")
    wide = lambda at: cv2.putText(np.zeros((1, 1, 3), np.uint8), text, (0, 0), (0, 0, 0), face, at, weight)[0][0]  # noqa: E731
    size = min(size, int(size * widest / max(wide(size), 1)))
    cv2.putText(card, text, (middle - wide(size) // 2, baseline), colour, face, size, weight)


def _logo(card: np.ndarray, logo: Path | None, middle: int, top: int, tall: int) -> None:
    """The club's logo over the card, its height `tall`."""
    picture = files.read_image(logo, cv2.IMREAD_UNCHANGED) if logo and logo.exists() else None
    if picture is None:
        return
    picture = cv2.resize(picture, (round(picture.shape[1] * tall / picture.shape[0]), tall), interpolation=cv2.INTER_AREA)
    alpha = picture[:, :, 3:] / 255 if picture.shape[2] == 4 else np.ones((*picture.shape[:2], 1))
    left = middle - picture.shape[1] // 2
    under = card[top : top + tall, left : left + picture.shape[1]]
    under[:] = (picture[:, :, :3] * alpha + under * (1 - alpha)).astype(np.uint8)


def match_card(data: dict, logo: Path | None) -> np.ndarray:
    """The picture of a match's shared link: its teams' colours and names, sets won, sets' points and date. No footage, no player."""
    card = np.zeros((CARD_H, CARD_W, 3), np.uint8)
    teams = data.get("teams") or [{}, {}]
    scores = set_scores(data)
    middle = CARD_W // 2
    for k, team in enumerate(teams[:2]):
        colour = _bgr(team.get("colour"), (70, 70, 70))
        card[:, k * middle : (k + 1) * middle] = colour
        ink = (20, 20, 20) if 0.114 * colour[0] + 0.587 * colour[1] + 0.299 * colour[2] > 170 else (255, 255, 255)
        _write(card, team.get("name") or f"Équipe {k + 1}", middle // 2 + k * middle, 120, 64, 700, ink, 500)
        if scores:
            _write(card, str(points.won_sets(data)[k]), middle // 2 + k * middle, 345, 190, 800, ink, 300)
    # The band of the sets' points.
    card[440:] = (card[440:] * 0.25).astype(np.uint8)
    _write(card, "   ".join(f"{a}-{b}" for a, b in scores), middle, 520, 52, 700, (255, 255, 255), 1100)
    if data.get("date"):
        _write(card, french_date(data["date"]), middle, 585, 34, 500, (215, 215, 215), 1100)
    if logo:
        cv2.circle(card, (middle, 270), 92, (18, 18, 18), -1, cv2.LINE_AA)
        _logo(card, logo, middle, 205, 130)
    return card


def list_card(heading: str, name: str | None, logo: Path | None) -> np.ndarray:
    """The picture of the list's shared link."""
    card = np.full((CARD_H, CARD_W, 3), 18, np.uint8)
    _logo(card, logo, CARD_W // 2, 110, 220)
    _write(card, heading, CARD_W // 2, 440, 84, 700, (255, 255, 255), 1100)
    if name:
        _write(card, name, CARD_W // 2, 515, 40, 500, (200, 200, 200), 1100)
    return card


def _save_if_changed(path: Path, content: bytes) -> None:
    """Keeps a file's date when its content stays: an upload skips it."""
    if not path.exists() or path.read_bytes() != content:
        path.write_bytes(content)


def link_list(folder: Path) -> None:
    """The match page in `folder`, and its video/ one, told where the list is: it links back to it."""
    for index, up in ((folder / "index.html", "../"), (folder / "video" / "index.html", "../../")):
        if index.exists():
            page = LIST_TAG.sub("", index.read_text(encoding="utf-8"))
            tag = f'    <meta name="list" content="{up}" />\n'
            _save_if_changed(index, re.sub(r"[ \t]*</head>", lambda _: tag + "  </head>", page, count=1).encode())


def installable(site: Path, theme: str, club: dict | None) -> None:
    """The list of `site` installable on a phone's home screen, by the browser's own offer: its manifest, the pages' icon
    as the app's, and their tags in index.html. Opened from the icon, it fills the screen without the browser's bars."""
    pair = web.icon_colours(theme)
    for size in APP_ICONS:
        ball = round(size * APP_ICON_BALL)
        drawn = icon.render(pair, ball)
        picture = Image.new("RGB", (size, size), icon.WHITE)
        picture.paste(drawn, ((size - ball) // 2, (size - ball) // 2), drawn)
        png = io.BytesIO()
        picture.save(png, "PNG", optimize=True)
        _save_if_changed(site / f"icon-{size}.png", png.getvalue())
    name, look = club["name"] if club else None, (club or {}).get("light", {})
    manifest = {
        "name": f"Statistiques · {name}" if name else "Statistiques",
        "short_name": name or "Statistiques",
        "start_url": "./",
        "scope": "./",
        "display": "standalone",
        "background_color": look.get("background", icon.WHITE),
        "theme_color": look.get("header", icon.WHITE),
        "icons": [{"src": f"icon-{size}.png", "sizes": f"{size}x{size}", "type": "image/png", "purpose": "any maskable"} for size in APP_ICONS],
    }
    _save_if_changed(site / MANIFEST, (json.dumps(manifest, indent=1, ensure_ascii=False) + "\n").encode())
    tags = f'    <link rel="manifest" href="{MANIFEST}" />\n    <link rel="apple-touch-icon" href="icon-{APP_ICONS[0]}.png" />\n'
    index = site / "index.html"
    index.write_text(re.sub(r"[ \t]*</head>", lambda _: tags + "  </head>", index.read_text(encoding="utf-8"), count=1), encoding="utf-8")


def share(folder: Path, url: str, title: str, description: str, card: np.ndarray, site_name: str | None) -> None:
    """`folder`'s page tagged for link previews at its `url`, with `card` as PREVIEW: messaging apps read these without running the page."""
    png = cv2.imencode(".png", card, [cv2.IMWRITE_PNG_COMPRESSION, 9])[1].tobytes()
    _save_if_changed(folder / PREVIEW, png)
    image = f"{url}{PREVIEW}?v={hashlib.sha256(png).hexdigest()[:10]}"
    tags = {"og:type": "website", "og:url": url, "og:title": title, "og:description": description, "og:image": image, "og:image:width": CARD_W, "og:image:height": CARD_H, "og:image:type": "image/png", "og:locale": "fr_FR"}
    if site_name:
        tags["og:site_name"] = site_name
    lines = [f'    <meta property="{key}" content="{html.escape(str(value))}" />\n' for key, value in tags.items()] + ['    <meta name="twitter:card" content="summary_large_image" />\n']
    index = folder / "index.html"
    page = SHARED_TAGS.sub("", index.read_text(encoding="utf-8"))
    page = re.sub(r"<title>.*?</title>", lambda _: f"<title>{html.escape(title, quote=False)}</title>", page, count=1)
    page = re.sub(r'(<meta name="description" content=")[^"]*', lambda m: m.group(1) + html.escape(description), page, count=1)
    _save_if_changed(index, re.sub(r"[ \t]*</head>", lambda _: "".join(lines) + "  </head>", page, count=1).encode())


def share_match(folder: Path, url: str) -> None:
    """Link previews for the match page in `folder`, whose address is `url`."""
    data = page_of(folder)
    names = [t["name"] for t in data.get("teams") or [] if t.get("name")]
    scores = set_scores(data)
    won = points.won_sets(data)
    title = " - ".join(names) or data.get("title") or data["name"]
    title += f" · {won[0]}-{won[1]}" if scores else ""
    description = " · ".join(filter(None, [", ".join(f"{a}-{b}" for a, b in scores), french_date(data.get("date")), "Statistiques et replay du match"]))
    club = data.get("club") or {}
    logo = folder / club["logo"] if club.get("logo") else None
    share(folder, url, title, description, match_card(data, logo), club.get("name"))


def build(site: Path, theme: str = CLUB, url: str | None = None, retired: list[str] | None = None, compressed: bool = True) -> list[dict]:
    """SITE/index.html and matches.js listing SITE/*/'s match pages, tagged for link previews at `url`, the
    list's address, when given (`share`), a page whose address changed still found at its old one (`write_redirects`), the pages'
    code in one folder (`share_code`, `retire_code`: the files it removes added to `retired`), the site's text files compressed
    (`compress`) unless `compressed` is false; returns them."""
    path = site / REDIRECTS
    redirects = files.read_json(path, {})
    for data in sorted(site.glob("*/data.js")):
        found = address(listed(data.parent))
        # No address from its date and teams (a video named "_.mp4"), or a RESERVED one: it keeps its folder.
        named = site / found if found and found not in RESERVED else data.parent
        if named != data.parent:
            # A folder named after its video has just been built: no link has its address yet.
            if listed(data.parent)["name"] != data.parent.name:
                redirects[data.parent.name] = named.name
            # A new build replaces the folder of the same date and teams, two matches the
            # same day between the same teams would need a number after it.
            shutil.rmtree(named, ignore_errors=True)
            data.parent.rename(named)
    matches = sorted((listed(p.parent) for p in site.glob("*/data.js")), key=lambda m: (m["date"] or "", m["path"]), reverse=True)
    for folder in ("club", "brand"):
        shutil.rmtree(site / folder, ignore_errors=True)
    # The app's screens (app.js) are the review server's only.
    shutil.copytree(TEMPLATE, site, dirs_exist_ok=True, ignore=shutil.ignore_patterns(APP_JS))
    (site / "matches.html").replace(site / "index.html")
    club = club_page(theme, site)
    if club:
        club.pop("sponsors")
    teams = (site / TEAMS / "video" / "teams.json").exists()
    text = json.dumps({"matches": matches, "club": club, **({"teams": True} if teams else {})}, separators=(",", ":"), ensure_ascii=False)
    # Loaded with its hash in its URL, as data.js: a CDN caching it by URL serves each list its own.
    v = hashlib.sha256(text.encode()).hexdigest()[:10]
    (site / "matches.js").write_text(f"window.MATCHES = {text};\n", encoding="utf-8")
    index = site / "index.html"
    text = index.read_text(encoding="utf-8").replace('src="matches.js"', f'src="matches.js?v={v}"')
    # The quiz's 3D court: the match pages' shared copy.
    index.write_text(scene_tag(text, f"./{ASSETS}/{shared_scene(site, web.TEMPLATE / SCENE3D)}"), encoding="utf-8")
    installable(site, theme, club)
    for match in matches:
        link_list(site / match["path"])
    if url:
        root = f"{url.rstrip('/')}/"
        for match in matches:
            share_match(site / match["path"], f"{root}{match['path']}")
        name = club["name"] if club else None
        logo = site / club["logo"] if club and club.get("logo") else None
        share(site, root, f"Statistiques · {name}" if name else "Statistiques", "Les matchs de volley et leurs statistiques.", list_card("Statistiques", name, logo), name)
    write_redirects(site, redirects)
    share_code(site)
    (retired if retired is not None else []).extend(retire_code(site))
    if compressed:
        compress(site)
    return matches


def write_teams(site: Path, outputs: Path | None) -> None:
    """SITE/teams/video/: the club's teams as the app's "Équipes" lists them (teams.json) with their players' pictures,
    for the viewers holding the videos' password; none without `outputs` or a team with players. A file unchanged keeps
    its date."""
    from volleyball_stats import roster

    folder = site / TEAMS / "video"
    teams = [t for t in roster.state(outputs)["teams"] if t["club"] and t["players"]] if outputs else []
    if not teams:
        shutil.rmtree(site / TEAMS, ignore_errors=True)
        return
    (folder / "players").mkdir(parents=True, exist_ok=True)
    kept, listed = set(), []
    for team in teams:
        players = []
        for p in team["players"]:
            source = roster.picture(outputs, p["picture"]["file"], p["picture"].get("match")) if p["picture"] else None
            file = None
            if source and source.is_file():
                data = source.read_bytes()
                # By its content: no name in an address, and a picture changed is another file.
                file = f"players/{hashlib.sha256(data).hexdigest()[:12]}{source.suffix.lower()}"
                _save_if_changed(folder / file, data)
                kept.add(folder / file)
            players.append({"name": p["name"], "jersey": p["jersey"], "also": p["also"], "picture": file})
        listed.append({"name": team["name"], "players": players})
    for old in (folder / "players").iterdir():
        if old not in kept:
            old.unlink()
    _save_if_changed(folder / "teams.json", (json.dumps({"teams": listed}, separators=(",", ":"), ensure_ascii=False) + "\n").encode())


def share_code(site: Path) -> None:
    """Each page of `site` built since the last time (its own assets/ and scene3d.js, as `web.write_site` copies them) made to
    load them from the site's ASSETS, where each name, given by its content, is kept once."""
    shared = site / ASSETS
    shared.mkdir(exist_ok=True)
    for index in [*site.glob("*/index.html"), *site.glob("*/video/index.html")]:
        page, up = index.parent, "../" * len(index.parent.relative_to(site).parts)
        own, scene = page / ASSETS, page / SCENE3D
        if not own.is_dir() and not scene.exists():
            continue
        text = index.read_text(encoding="utf-8")
        for path in sorted(own.glob("*")) if own.is_dir() else []:
            if path.is_file() and path.suffix != ".gz" and not (shared / path.name).exists():
                shutil.copy2(path, shared / path.name)
        shutil.rmtree(own, ignore_errors=True)
        text = text.replace('="./assets/', f'="{up}assets/')
        if scene.exists():
            text = scene_tag(text, f"{up}assets/{shared_scene(site, scene)}")
            scene.unlink()
        (page / f"{SCENE3D}.gz").unlink(missing_ok=True)
        _save_if_changed(index, text.encode())


def shared_scene(site: Path, scene: Path) -> str:
    """`scene` (a scene3d.js) kept once in `site`'s ASSETS under a name given by its content; returns that name."""
    name = f"scene3d-{hashlib.sha256(scene.read_bytes()).hexdigest()[:10]}.js"
    if not (site / ASSETS / name).exists():
        shutil.copy2(scene, site / ASSETS / name)
    return name


def scene_tag(text: str, src: str) -> str:
    """A page's `text` naming `src` as its 3D view's script (`lib/scene3d.ts`)."""
    tag = f'    <meta name="scene3d" content="{src}" />\n'
    return re.sub(r"[ \t]*</head>", lambda _: tag + "  </head>", SCENE_TAG.sub("", text), count=1)


def retire_code(site: Path, today: date | None = None) -> list[str]:
    """The files of `site`'s ASSETS no page names (`ASSET_NAMES`) dated in RETIRED when first found so, removed RETIRED_DAYS
    after: a page loaded before an upload still finds its 3D view. Those named again lose their date. Returns those removed."""
    today = today or date.today()
    shared = site / ASSETS
    named = {name for index in site.rglob("index.html") for name in ASSET_NAMES.findall(index.read_text(encoding="utf-8"))}
    path = shared / RETIRED
    retired = files.read_json(path, {})
    kept, removed = {}, []
    for file in sorted(shared.glob("*")):
        if not file.is_file() or file.suffix == ".gz" or file.name == RETIRED or file.name in named:
            continue
        since = retired.get(file.name, today.isoformat())
        if (today - date.fromisoformat(since)).days >= RETIRED_DAYS:
            file.unlink()
            removed.append(file.name)
        else:
            kept[file.name] = since
    if kept:
        files.write_text(path, json.dumps(kept, indent=1) + "\n")
    else:
        path.unlink(missing_ok=True)
    return removed


# The pages' code by its name in the late page's tip: the match's page (its scripts and styles named by their content in it),
# the list, the 3D view.
CODE_FILES = {"page": web.TEMPLATE / "index.html", "list": TEMPLATE / "matches.html", "3d": web.TEMPLATE / SCENE3D}


def code_stamps() -> dict[str, str]:
    """The pages' code as built here, a stamp each (CODE_FILES)."""
    return {name: hashlib.sha256(path.read_bytes()).hexdigest()[:16] for name, path in CODE_FILES.items()}


def head_commit() -> str | None:
    """The app's commit, None when nothing says it (`updates.commit`)."""
    from volleyball_stats import git_check, updates

    return updates.commit(git_check.ROOT)


def online_code(site: Path) -> dict | None:
    """What the site in `site` said of its code at its last upload (CODE), None before."""
    path = site / CODE
    try:
        return files.read_json(path)
    except ValueError:
        return None


def newer_code(site: Path) -> bool:
    """Whether the code online (CODE, the site as mirrored) was built by an app newer than this one, or one this one does not
    know: an upload from here would put the pages' code back to an older one."""
    sent = online_code(site)
    if not sent or sent.get("code") == code_stamps() or not sent.get("commit"):
        return False
    here = head_commit()
    if here is None:
        # An app that knows no commit cannot tell its age; a version number in CODE would.
        return False
    from volleyball_stats import git_check, updates

    if not updates.git(git_check.ROOT):
        return updates.newer(sent["commit"], here)
    try:
        # Also when this app does not know that commit: newer, or another branch's.
        return git_check._git(git_check.ROOT, "merge-base", "--is-ancestor", sent["commit"], here).returncode != 0
    except (OSError, subprocess.TimeoutExpired):
        return True


def renew_pages(site: Path, done: Container[Path | None] = ()) -> None:
    """The matches' pages of `site`, but those in the folders `done`, given the code as built: the site runs one. Those of
    another data format keep theirs, which cannot read them (`web.FORMAT`)."""
    for data in [*site.glob("*/data.js"), *site.glob("*/video/data.js")]:
        page = data.parent
        if (page.parent if page.name == "video" else page) not in done and page_format(page) == web.FORMAT:
            web.renew_code(page)


def write_code(site: Path) -> None:
    """CODE in `site`: the code its pages run now, its app's commit and data format."""
    files.write_text(site / CODE, json.dumps({"code": code_stamps(), "commit": head_commit(), "format": web.FORMAT}) + "\n")


def page_format(page: Path) -> int:
    """The data format of the page in `page` (`web.FORMAT`): 1 when it does not say."""
    return page_of(page).get("format", 1)


def write_redirects(site: Path, redirects: dict[str, str]) -> None:
    """SITE/REDIRECTS and a page at each old address, and its video/, going on to the address's latest one with what the link carries
    (`?video=denied`, `#…`); an address a match uses again is no longer one."""
    latest = {}
    for old, new in redirects.items():
        seen = {old}
        while new in redirects and new not in seen:
            seen.add(new)
            new = redirects[new]
        if old != new and not (site / old / "data.js").exists() and (site / new / "data.js").exists():
            latest[old] = new
    for old, new in latest.items():
        page = (site / new / "index.html").read_text(encoding="utf-8")
        tags = "".join(re.findall(r'<meta property="og:[^>]*>\s*', page))
        for folder, up in ((site / old, "../"), (site / old / "video", "../../")):
            folder.mkdir(parents=True, exist_ok=True)
            to = f"{up}{new}/{'video/' if up == '../../' else ''}"
            (folder / "index.html").write_text(
                f'''<!doctype html><html><head><meta charset="UTF-8" /><meta name="robots" content="noindex, nofollow, noarchive" />{tags}<meta http-equiv="refresh" content="0; url={to}" /><script>location.replace({json.dumps(to)} + location.search + location.hash);</script></head><body><a href="{to}">{html.escape(new)}</a></body></html>
''', encoding="utf-8"
            )
    files.write_text(site / REDIRECTS, json.dumps(latest, indent=1) + "\n")


def compress(site: Path) -> None:
    """NAME.gz beside each text file of `site` from COMPRESS_FROM bytes, dated as it, rewritten when
    the file's date changes; the copies of files gone are removed."""
    for gz in site.rglob("*.gz"):
        if not gz.with_suffix("").exists():
            gz.unlink()
    for path in site.rglob("*"):
        if path.suffix not in COMPRESSED or not path.is_file() or path.stat().st_size < COMPRESS_FROM:
            continue
        gz, when = path.with_name(path.name + ".gz"), path.stat().st_mtime
        if gz.exists() and gz.stat().st_mtime == when:
            continue
        with open(path, "rb") as source, gzip.GzipFile(gz, "wb", compresslevel=9, mtime=0) as out:
            shutil.copyfileobj(source, out)
        os.utime(gz, (when, when))


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args) -> None:
        return None


HEAD_TRIES = 3


def _head(url: str, headers: dict | None = None, wait: float = 2.0):
    """`url`'s answer to a HEAD, redirects not followed. Named: Cloudflare refuses Python's own user agent. A network
    failure (a TLS handshake timing out) is tried again, then a RuntimeError saying so."""
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "volleyball-stats", **(headers or {})})
    for attempt in range(HEAD_TRIES):
        try:
            return urllib.request.build_opener(_Stay, urllib.request.HTTPSHandler(context=updates.tls())).open(request, timeout=20)
        except urllib.error.HTTPError:
            raise
        except OSError as error:
            if attempt == HEAD_TRIES - 1:
                reason = getattr(error, "reason", error)
                raise RuntimeError(f"{urllib.parse.urlsplit(url).netloc} did not answer ({reason}): nothing uploaded, try again") from error
            time.sleep(wait * (attempt + 1))


def protected(url: str) -> bool:
    """Whether `url` sends a visitor without the password back to the page that asks it (`?video=denied`).
    Any other refusal, a CDN's 403 among them, says nothing of the server's."""
    try:
        _head(url)
    except urllib.error.HTTPError as error:
        return error.code in (301, 302, 303, 307) and "video=denied" in (error.headers.get("Location") or "")
    return False


def unguarded_footage(site: Path) -> list[Path]:
    """What the site holds from the footage outside a match's video/ folder, the only one the password guards: videos, a
    poster, players' pictures."""
    found = []
    for path in site.rglob("*"):
        parts = path.relative_to(site).parts
        if path.is_file() and "video" not in parts[:-1] and (path.suffix.lower() in (*files.VIDEOS, ".webm") or path.name == "poster.webp" or "players" in parts[:-1]):
            found.append(path)
    return sorted(found)


def imported(match: Path, video: Path) -> bool:
    """Whether this is a real match from import_match, data/matches/MATCH/MATCH.mp4, not a test clip."""
    return video.parent.name == video.stem == match.name


def ready(outputs: Path) -> list[tuple[Path, Path, Path, dict]]:
    """The matches that can go online (their pipeline ended, their files there, a real match), with their video, court and
    the list's item (`review_server.match_list`)."""
    from volleyball_stats import review_server

    found = []
    for m in review_server.match_list(outputs / "matches"):
        match = outputs / "matches" / m["path"]
        given = json.loads((match / files.SOURCE).read_text(encoding="utf-8"))
        if m["ready"] and not m.get("missing") and imported(match, Path(given["video"])):
            found.append((match, Path(given["video"]), Path(given["court"]), m))
    return found


def club_team(match: Path, theme: str) -> int:
    """The team of the `theme` club: for the app's (CLUB) one of its teams, else its name's first word; the first if
    both or neither are."""
    path = match / "teams.json"
    names = [team["name"] or "" for team in json.loads(path.read_text(encoding="utf-8"))["teams"]] if path.exists() else []
    if theme == CLUB:
        club = club_settings.read()
        ours = [k for k, name in enumerate(names, 1) if name in ((club or {}).get("teams") or [])]
        if len(ours) == 1:
            return ours[0]
        theme = (club["name"].split() or [""])[0] if club else ""
    return next((k for k, name in enumerate(names, 1) if theme and slug(name).startswith(slug(theme))), 1)


def ensure_publish(match: Path, video: Path, theme: str) -> None:
    """Gives an imported match a publish.json, the hosting the server's (`sync.server`: the "Site" tab's, else another
    match's), for its upload and backups."""
    from volleyball_stats import sync

    target = match / PUBLISH
    hosting = sync.server(files.root(match)) or {}
    if target.exists() or not all(hosting.get(key) for key in sync.HOSTING) or not imported(match, video):
        return
    config = {**{key: hosting[key] for key in sync.HOSTING}, "club": club_team(match, theme)}
    files.write_text(target, json.dumps(config, indent=2, ensure_ascii=False) + "\n")


def fingerprint(password: str) -> str:
    """What the page's cookie holds for `password` (VideoChoice.tsx) and the server lists."""
    return hashlib.sha256(f"{VIDEO_SALT}{password}".encode()).hexdigest()


def update_publish(match: Path, **changes) -> dict:
    path = match / PUBLISH
    given = json.loads(path.read_text(encoding="utf-8"))
    config = {**given, **changes}
    # Rewritten unchanged, the match would look changed here and wait to be sent (`sync.changed`).
    if config != given:
        files.write_text(path, json.dumps(config, indent=2, ensure_ascii=False) + "\n")
    return config


def password(outputs: Path) -> str | None:
    """The videos' password, None before it is chosen."""
    text = files.read_secret(outputs / PASSWORD)
    return (json.loads(text).get("password") or None) if text else None


def video_key(outputs: Path) -> str | None:
    """The fingerprint of the videos' password, None before it is chosen."""
    found = password(outputs)
    return fingerprint(found) if found else None


def choose(match: Path, video: bool) -> dict:
    """The first upload's choice: with the video, behind the videos' password, or without it."""
    return update_publish(match, video=bool(video))


def set_password(outputs: Path, new: object) -> None:
    """`new` the password of every match's video from now on: on the server at once when a match is online with its video,
    then kept here, then checked on each. ValueError("password") for one too short or too long; RuntimeError when the server
    does not take it (nothing changes) or a page does not open with it after. Its spaces around dropped, as the video page
    drops them (a phone's keyboard adds one after a word)."""
    if not isinstance(new, str) or not PASSWORD_MIN <= len(new := new.strip()) <= PASSWORD_MAX:
        raise ValueError("password")
    key = fingerprint(new)
    shown = [config for _, _, _, config in online(outputs / "matches") if config["video"]]
    from volleyball_stats import backup, sync

    given = sync.server(outputs)
    for config in {c["upload"]: c for c in shown}.values():
        install_key(config, key)
    if not shown and given and password(outputs):
        # Online from the other machine alone: the videos would keep opening with the former one.
        install_key(given, key, replace=True)
    # Kept as the server now has it, in the server's copies at once (the other machine's next upload brings it), then checked.
    files.write_secret(outputs / PASSWORD, json.dumps({"password": new}) + "\n")
    forget_former(outputs / "matches")
    if config := shown[0] if shown else given:
        try:
            backup.backup_shared(outputs, config)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
            # Sent with the next copy.
            pass
    for match, _, _, config in online(outputs / "matches"):
        folder = hosted_folder(match, Path(config["site"]).expanduser())
        if config["video"] and config.get("url") and folder is not None:
            page = f"{config['url'].rstrip('/')}/{folder.name}/video/"
            if not opens(page, key):
                raise RuntimeError(f"{page} does not open with its password")


def forget_former(folder: Path) -> None:
    """The passwords each match of `folder` had before 19 Nov removed, sealed one and fingerprint."""
    for path in folder.glob(f"*/{PASSWORD}"):
        path.unlink()
    for path in folder.glob(f"*/{PUBLISH}"):
        config = json.loads(path.read_text(encoding="utf-8"))
        if "videoKey" in config:
            del config["videoKey"]
            files.write_text(path, json.dumps(config, indent=2, ensure_ascii=False) + "\n")


def first_with_video(match: Path, config: dict) -> bool:
    """Whether `match` goes online for the first time with its video (publish.json `config`)."""
    return bool(config.get("video")) and hosted_folder(match, Path(config["site"]).expanduser()) is None


def copies_gone(config: dict) -> list[str]:
    """The copies of the video not listed or not there."""
    return [key for key in video_copies.COPIES if not config.get(key) or not Path(config[key]).expanduser().exists()]


def copies_missing(config: dict) -> bool:
    """Whether a copy of the video is gone, or made at a former height: the match's upload makes it again."""
    return bool(copies_gone(config)) or not all(video_copies.current(key, Path(config[key]).expanduser()) for key in video_copies.COPIES)


def review_cut(match: Path) -> dict:
    """How the copies would be made from the review as it now stands (`timeline.cut`): its page's data, its ball."""
    data = match / "review" / "data.js"
    # ball.js: its name until 16 Nov, on a page not rebuilt since.
    path = next((p for p in (match / "review" / web.VIDEO_JS, match / "review" / "ball.js") if p.exists()), None)
    page = files.read_js(data)
    if page is None:
        return {"map": [], "camera": []}
    samples = []
    if path is not None:
        text = path.read_text(encoding="utf-8")
        samples = json.loads(text[text.index("{") : text.rindex("}") + 1]).get("samples", [])
    page.setdefault("lineCalls", web.line_calls(page))
    return timeline.cut(page, np.array(samples, dtype=float).reshape(-1, 3), landing_ball(match, page))


def landing_ball(match: Path, page: dict) -> np.ndarray | None:
    """The ball at every frame it is seen near the close calls of `page` (rows [time, x, y], x and y in pixels), which
    places their bounces (`timeline.plan`): the page's ball, one place in four, misses the frame the ball touches. On the
    frames' real times when the video is here (`decode.timestamps`, kept on disk), else their numbers over the page's fps;
    None without ball.csv."""
    if not (match / "ball.csv").exists() or not page.get("lineCalls"):
        return None
    reach = timeline.BOUNCE_S + timeline.FIT_S
    fps = float(page.get("fps") or 50.0)
    video = Path(files.read_json(match / files.SOURCE, {}).get("video") or "")
    times = decode.timestamps(video) if video.name and video.exists() else None
    calls = np.array([c["t"] for c in page["lineCalls"]], dtype=float)

    # A frame's number over fps drifts from its time by a few frames over a match: a second more read.
    def near(frames: np.ndarray, within: float = reach + 1.0) -> np.ndarray:
        return (np.abs(frames[:, None] / fps - calls[None, :]) <= within).any(axis=1)

    seen = tables.seen(match / "ball.csv", near)
    found = np.array([(times[f] if times is not None and f < len(times) else f / fps, x, y) for f, (x, y) in seen.items()], dtype=float).reshape(-1, 3)
    return found[(np.abs(found[:, :1] - calls[None, :]) <= reach).any(axis=1)]


def copies_stale(match: Path, config: dict) -> bool:
    """Whether the copies of the video, all there, were made otherwise than the review would now (`review_cut`): its
    rallies or close calls moved since (`timeline.moved`), or they were made before 16 Nov. They are made again only
    when the owner says so."""
    if not config.get("video") or copies_missing(config):
        return False
    made = video_copies.recorded(match, Path(config["light"]).expanduser())
    return made is None or timeline.moved(made["map"], review_map(match))


# Each match's review_cut map by its folder, with the size and time its review's files had: seconds to make, asked on every
# look at the Site tab.
_maps: dict[str, tuple[tuple, list]] = {}
# Held while one is made: the requests coming together wait for it, not each make it.
_making = threading.Lock()


def review_map(match: Path) -> list:
    """review_cut's map, made again only when the review's page data or ball changed."""
    stamp = tuple((s.st_size, s.st_mtime_ns) if (p := match / "review" / name).exists() and (s := p.stat()) else None for name in ("data.js", web.VIDEO_JS, "ball.js"))
    with _making:
        known = _maps.get(str(match))
        if known and known[0] == stamp:
            return known[1]
        found = review_cut(match)["map"]
        _maps[str(match)] = (stamp, found)
        return found


def add_copies(match: Path, video: Path, share: jobs.Share = jobs.quiet, remake: bool = False) -> dict:
    """The video's copies made as the review now has them (`review_cut`), if one is missing or former, or with `remake`
    made otherwise, then listed (rename refuses a listed copy that is gone); a former one in the copies' folder removed. The
    share made told as it goes."""
    config = json.loads((match / PUBLISH).read_text(encoding="utf-8"))
    if not copies_missing(config) and not (remake and copies_stale(match, config)):
        return config
    listed = {key: Path(path).expanduser() for key in video_copies.COPIES if (path := config.get(key))}
    cut = review_cut(match)
    made = video_copies.make(video, cut, share)
    for key, path in listed.items():
        if path.resolve() != made[key].resolve() and path.parent.name == video_copies.FOLDER:
            path.unlink(missing_ok=True)
    video_copies.record(match, made["light"], cut)
    return update_publish(match, **{key: str(path.resolve()) for key, path in made.items()})


def drop_former(match: Path, config: dict) -> None:
    """A copy no longer made (`video_copies.FORMER`) that `config`, the match's publish.json, still lists goes: its file
    when in the copies' folder, and its place in the list."""
    former = [key for key in video_copies.FORMER if config.get(key)]
    for key in former:
        path = Path(config[key]).expanduser()
        if path.parent.name == video_copies.FOLDER:
            path.unlink(missing_ok=True)
    if former:
        update_publish(match, **dict.fromkeys(former))


# The file of the server's nginx holding the key.
KEY_CONF = "video_key.conf"


def key_command(service: PurePath, key: str) -> str:
    """The server's shell command making `key` the one that opens every match's video/ folder (`conf_command`); nginx's map
    takes the line as a pattern of any folder."""
    return conf_command(service, KEY_CONF, [f'"~^[^:/]+:{key}$" 1;'])


def conf_command(service: PurePath, name: str, lines: list[str]) -> str:
    """The server's shell command writing `lines` in `service`/`name`, a file nginx includes, then nginx reloaded: in the
    SERVICE container when the folder above `service` composes it, else on the server. The file is written in place, a
    container mounting it by its inode. The former content put back when nginx refuses the new one or cannot be reached:
    the next reload would otherwise take what the app never kept."""
    conf, compose = service / name, shlex.quote(str(service.parent))
    k, former = shlex.quote(str(conf)), shlex.quote(f"{conf}.former")
    text = f"printf '%s\\n' {' '.join(map(shlex.quote, lines))}" if lines else "printf ''"
    reload = "nginx -t -q && nginx -s reload"
    composed = f"grep -qs '^  {SERVICE}:' docker-compose.yml docker-compose.yaml compose.yml compose.yaml"
    apply = f"if {composed}; then docker compose exec -T {SERVICE} sh -c '{reload}'; else {reload}; fi"
    return f"cd {compose} && {{ cat {k} > {former} 2>/dev/null; {text} > {k} && if {{ {apply}; }}; then rm -f {former}; else cat {former} > {k}; rm -f {former}; false; fi; }}"


def feedback_address(url: str | None) -> str | None:
    """Where the hosted pages send the viewers' reports: `feedback` beside the list at `url` (/volleyball/feedback for
    https://example.org/volleyball/); none without it."""
    return f"{urllib.parse.urlparse(url).path.rstrip('/')}/feedback" if url else None


def ssh_options(key: str) -> list[str]:
    """ssh's options for the server: its key, never a question (a server's host key is taken the first time, as after a
    move to a new server, and refused if it changes later), a connection silent a minute dropped (else a stalled one
    holds an upload, a backup or the reports' fetch for ever)."""
    return ["-i", str(Path(key).expanduser()), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4"]


def ssh_shell(key: str) -> str:
    """The ssh command for rsync's -e."""
    return shlex.join(["ssh", *ssh_options(key)])


def install_key(config: dict, key: str, replace: bool = False) -> None:
    """`key` made the one opening the videos on `config`'s server (`key_command`), with `replace` only if one does already;
    RuntimeError with the server's words."""
    host_name, path = config["upload"].split(":", 1)
    ssh = ["ssh", *ssh_options(config["key"]), host_name]
    try:
        command = key_command(service := PurePosixPath(path).parent, key)
        if replace:
            command = f"[ ! -e {shlex.quote(str(service / KEY_CONF))} ] || {{ {command}; }}"
        subprocess.run([*ssh, command], check=True, capture_output=True, timeout=60)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        # Never the command's words: they hold the key.
        reason = (error.stderr or b"").decode(errors="replace").strip()
        raise RuntimeError(reason.splitlines()[-1] if reason else "ssh") from None


def opens(url: str, key: str) -> bool:
    """Whether `url` opens to the cookie holding `key`."""
    try:
        return _head(url, {"Cookie": f"video_key={key}"}).status == 200
    except urllib.error.HTTPError:
        return False


def ensure_review_page(match: Path, video: Path, court: Path, theme: str) -> None:
    """MATCH/review/ built if missing, without new pictures: a match from the other machine comes without it (`backup.SKIP`),
    and the voice reads it."""
    if not (match / "review" / "data.js").exists():
        web.review_page(match, video, court, theme, pictures=False)


def make_voice(match: Path) -> None:
    """The commentary's missing audio (`voice.py`), which the build then takes; Kokoro is in the voice group only."""
    run = subprocess.run(["uv", "run", "--group", "voice", "python", "-m", "volleyball_stats.voice", str(match.resolve())], cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if run.returncode:
        raise RuntimeError(f"voice: {(run.stderr.strip().splitlines() or [f'exit {run.returncode}'])[-1]}")


def host(match: Path, video: Path, court: Path, theme: str, config: dict) -> None:
    """The match's hosted pages rebuilt in `config`'s site folder (publish.json) and the site uploaded by rsync to
    `upload` with the ssh `key`: the public page, no footage nor pictures. With `video`, also its copy with both in video/
    (the `light` and `small` copies), once the copy at `url` turns a visitor without the password away, the
    password opening it after; the commentary's voice made first. RuntimeError if not, or with no `video` chosen."""
    host_all([(match, video, court, config)], theme)


# A line of rsync's --itemize-changes for a file sent or received.
SENT = re.compile(r"^[<>]f")


def files_to_send(itemized: str) -> int:
    """How many files a dry run of rsync (--itemize-changes) says it moves."""
    return sum(1 for line in itemized.splitlines() if SENT.match(line))


def counted(command: list[str], total: int | None, share: jobs.Share = jobs.quiet) -> None:
    """Runs an rsync `command`, its share told as it goes: the files it moved of `total` (the dry run's count; None: asks
    a dry run of the same command first). CalledProcessError, its stderr kept, when it fails."""
    # The options before the paths, as the Mac's openrsync wants them.
    if total is None:
        dry = subprocess.run(transfer.local([command[0], "--dry-run", "--itemize-changes", *command[1:]]), check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
        total = files_to_send(dry.stdout)
    process = subprocess.Popen(transfer.local([command[0], "--itemize-changes", *command[1:]]), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    errors: list[str] = []
    # Read apart, else a full pipe of errors would stop rsync.
    reader = threading.Thread(target=lambda: errors.extend(process.stderr), daemon=True)
    reader.start()
    assert process.stdout is not None
    done = 0
    for line in process.stdout:
        if SENT.match(line):
            done += 1
            share(min(1.0, done / total) if total else 1.0)
    process.wait()
    reader.join()
    if process.returncode:
        raise subprocess.CalledProcessError(process.returncode, command, stderr="".join(errors))
    share(1.0)


def mirror(config: dict, share: jobs.Share = jobs.quiet) -> None:
    """The site folder made what the server holds, the video copies aside (the films come, a few MB each): the pages and
    films another machine put online come here, so that the upload (`host_all`) leaves them as they are. The files
    received counted, the share told as it goes."""
    site = Path(config["site"]).expanduser()
    site.mkdir(parents=True, exist_ok=True)
    counted(["rsync", "-rt", "--delete", "--include=*/video/films/*.mp4", "--exclude=*.mp4", "-e", ssh_shell(config["key"]), config["upload"], f"{site}/"], None, share)


def upload_command(config: dict, site: Path, rebuilt: list[str], dry: bool = False) -> list[str]:
    """The site's upload, new files put in place together; the video copies only those of the `rebuilt` folders."""
    return [
        "rsync", "-rt", "--delete-after", "--delay-updates", *(["--dry-run", "--itemize-changes"] if dry else []),
        *[f"--include=/{name}/**.mp4" for name in rebuilt], "--exclude=*.mp4",
        "-e", ssh_shell(config["key"]), f"{site}/", config["upload"],
    ]  # fmt: skip


def deleted(itemized: str) -> list[str]:
    """The files a dry run's output (--itemize-changes) deletes."""
    return [line.split(" ", 1)[1].strip() for line in itemized.splitlines() if line.startswith("*deleting ")]


def removed_code(itemized: str, retired: list[str]) -> list[str]:
    """The files of the site's ASSETS a dry run's output (--itemize-changes) deletes but this upload did not retire: put
    online by another machine since the mirror."""
    return sorted({path.split("/")[1].removesuffix(".gz") for path in deleted(itemized) if path.startswith(f"{ASSETS}/") and path.count("/") == 1} - set(retired) - {RETIRED})


def removed_pages(itemized: str, rebuilt: list[str], redirects: dict[str, str] | None = None) -> list[str]:
    """The match folders, other than the `rebuilt` ones, whose page a dry run's output (--itemize-changes) deletes. A rebuilt
    page's old address in `redirects` (a team renamed, the date fixed) keeps only its redirect: its page goes, rightly."""
    moved = {old for old, new in (redirects or {}).items() if new in rebuilt}
    return sorted({path.split("/")[0] for path in deleted(itemized) if path.endswith("/data.js") and path.count("/") == 1} - set(rebuilt) - moved)


def made_from(match: Path, video: Path, court: Path, theme: str, config: dict) -> str:
    """What a match's hosted pages are built from, as one digest: the Python code, the match's folder (`MADE_SKIP` aside), the
    review's page data, its video and court, the copies and the settings of `config`, the club's theme. Its big files by
    their times to the second, all a pull keeps (the Mac's openrsync drops the nanoseconds)."""
    digest = hashlib.sha256()

    def add(path: Path, name: str) -> None:
        stat = path.stat()
        digest.update(f"{name}\0{stat.st_size}\0".encode())
        digest.update(str(int(stat.st_mtime)).encode() if stat.st_size >= MADE_BIG else path.read_bytes())

    for path in sorted(Path(web.__file__).parent.glob("*.py")):
        add(path, path.name)
    for path in sorted(match.rglob("*")):
        parts = path.relative_to(match).parts
        # publish.json counts as `config`, without its password.
        if not path.is_file() or parts == (PUBLISH,) or any(Path(part).match(skip) for part in parts for skip in MADE_SKIP) or (parts[0] == "review" and parts[1] in MADE_REVIEW):
            continue
        add(path, "/".join(parts))
    from volleyball_stats.web import page_data

    data = page_data(match / "review") or {}
    data.pop("v", None)
    digest.update(json.dumps(data, sort_keys=True).encode())
    for path in [video, *(Path(config[key]).expanduser() for key in video_copies.COPIES if config.get(key))]:
        if path.exists():
            digest.update(f"{path}\0{path.stat().st_size}\0{path.stat().st_mtime_ns}".encode())
    if court.exists():
        add(court, "court")
    own = club_settings.FOLDER if theme == CLUB else club_settings.THEMES / theme
    for path in sorted(own.rglob("*")) if own.is_dir() else []:
        if path.is_file():
            add(path, f"club/{path.relative_to(own).as_posix()}")
    # The password reaches the server alone (`set_password`), never the pages; `videoKey`: a match's own until 19 Nov.
    kept = {k: v for k, v in config.items() if k != "videoKey"}
    digest.update(json.dumps({**kept, "theme": theme}, sort_keys=True).encode())
    return digest.hexdigest()[:16]


def made_as(folder: Path) -> str | None:
    """What the hosted pages in `folder` were built from (`made_from`), None if not said."""
    path = folder / MADE
    return files.read_json(path, {}).get("from")


def adopt_films(match: Path, page: Path) -> int:
    """The films online in the hosted page folder `page` (mirrored) taken as `match`'s when this machine has none (made on
    the other machine, not pulled since): the next build keeps them online. How many."""
    films = match / "films"
    if films.exists() or not (page / "data.js").exists():
        return 0
    found = {}
    for name, address in (page_of(page).get("films") or {}).items():
        file, _, query = address.removeprefix("films/").partition("?")
        if (page / "films" / file).exists():
            found[name] = {"hash": query.removeprefix("v="), "file": file, "made": "online"}
    if found:
        films.mkdir()
        for e in found.values():
            shutil.copy2(page / "films" / e["file"], films / e["file"])
        files.write_text(films / "manifest.json", json.dumps(found, indent=1, ensure_ascii=False) + "\n")
    return len(found)


def removed_films(itemized: str, unmade: list[str]) -> list[str]:
    """The `unmade` match folders (no films on this machine) whose films a dry run's output (--itemize-changes) deletes."""
    return sorted({path.split("/")[0] for path in deleted(itemized) if path.endswith(".mp4") and "/films/" in path} & set(unmade))


def hosted_folder(match: Path, site: Path) -> Path | None:
    """The folder of `site` holding `match`'s page, under its name or one it had."""
    known = {match.name, *files.aliases(match)}
    return next((p.parent for p in site.glob("*/data.js") if listed(p.parent)["name"] in known), None)


def online(folder: Path) -> list[tuple[Path, Path, Path, dict]]:
    """The matches of `folder` whose page is online, with their video, court and publish.json; not one with either of these
    damaged (the app's list says so), which leaves the others theirs."""
    found = []
    for path in sorted(folder.glob(f"*/{PUBLISH}")):
        try:
            match, config = path.parent, json.loads(path.read_text(encoding="utf-8"))
            if "video" in config and (match / files.SOURCE).exists() and hosted_folder(match, Path(config["site"]).expanduser()):
                given = json.loads((match / files.SOURCE).read_text(encoding="utf-8"))
                found.append((match, Path(given["video"]), Path(given["court"]), config))
        except (ValueError, KeyError) as error:
            print(f"{path.parent.name}: {error}", file=sys.stderr, flush=True)
    return found


def first_uploads(folder: Path, names: list[str]) -> list[tuple[Path, Path, Path, dict]]:
    """The matches `names` of `folder` not online yet whose first upload's choice is made (`choose`), as `online` gives them."""
    found = []
    for name in names:
        match = folder / name
        path = match / PUBLISH
        if not path.exists() or not (match / files.SOURCE).exists():
            continue
        config = json.loads(path.read_text(encoding="utf-8"))
        if "video" in config and not hosted_folder(match, Path(config["site"]).expanduser()):
            given = json.loads((match / files.SOURCE).read_text(encoding="utf-8"))
            found.append((match, Path(given["video"]), Path(given["court"]), config))
    return found


def host_all(hosted: list[tuple[Path, Path, Path, dict]], theme: str, told: jobs.Stages | None = None, config: dict | None = None) -> None:
    """Each match of `hosted` (match, video, court, publish.json) rebuilt as `host` says, in the site as the server holds
    it (`mirror`), every other page given the code as built (`web.renew_code`), then the site uploaded once, its new files
    put in place together at the end. None: the pages' code alone, to the server of `config`. Nothing goes up when one
    cannot be rebuilt; among several, the error names the match. Its stages `told` as it goes. One upload at a time from
    the site's folder (the review's, the Site tab's): the next waits, then takes the pages as they then are."""
    config = config or (hosted[0][3] if hosted else None)
    if not config:
        raise RuntimeError("no match online")
    told = told or update_stages(files.root(hosted[0][0]), [m.name for m, *_ in hosted])
    site = Path(config["site"]).expanduser()
    try:
        # Beside the folder: inside, the mirror would remove it and the upload send it.
        with files.alone(site.with_name(f".{site.name}.lock")):
            upload_all(hosted, theme, told, config)
    finally:
        told.stopped.set()
    told.start(None)


def upload_all(hosted: list[tuple[Path, Path, Path, dict]], theme: str, told: jobs.Stages, config: dict) -> None:
    """`host_all`'s work."""
    if any((c["site"], c["upload"]) != (config["site"], config["upload"]) for *_, c in hosted):
        raise RuntimeError("the matches are hosted in different places")
    site = Path(config["site"]).expanduser()
    feedback = feedback_address(config.get("url"))
    named = lambda match: f"{match.name}: " if len(hosted) > 1 else ""  # noqa: E731
    # A match whose video is gone stops the update of all; skip it, keeping its page, if that happens.
    for match, video, _, c in hosted:
        if "video" not in c:
            raise RuntimeError(f"{named(match)}with or without the video: not chosen")
        # Before the build, which removes the copies of the video it finds in the site folder. Without
        # them the build would take the source, tens of GB. A copy at a former height still plays (the review makes it
        # again before an upload).
        if c["video"] and (gone := copies_gone(c)):
            raise RuntimeError(f"{named(match)}video copies not found: {', '.join(gone)}")
        # A page built for copies made otherwise would play on their times as if they were the source's.
        if c["video"] and video_copies.made_otherwise(match, Path(c["light"]).expanduser()):
            raise RuntimeError(f"{named(match)}video copies made on another machine or before their record: make them again")
        if not video.exists():
            raise RuntimeError(f"{named(match)}video not found: {video}")
    key = None
    if shown := [match for match, *_, c in hosted if c["video"]]:
        from volleyball_stats import sync

        # The password the other machine may have changed brought first: its key, not this machine's old one, goes up.
        sync.bring_password(files.root(shown[0]), config)
        key = video_key(files.root(shown[0]))
        if not key:
            raise RuntimeError(f"{named(shown[0])}the video has no password")
    told.start("mirror")
    mirror(config, told.share_of_stage)
    if newer_code(site):
        raise RuntimeError("newer code online: update the app")
    # One match at a time, ~23 s each rebuilt, under a second when only the page's code changed; rebuild them in
    # parallel if a season makes it long.
    renewed = []
    for match, video, court, c in hosted:
        told.start(f"match:{match.name}")
        folder = hosted_folder(match, site) or site / match.name
        ensure_review_page(match, video, court, theme)
        make_voice(match)
        made = made_from(match, video, court, theme, {**c, "feedback": feedback})
        pages = [folder, *([folder / "video"] if c["video"] else [])]
        if made_as(folder) == made and all((page / "data.js").exists() for page in pages):
            # Its data as online: the page's code alone changed. The video's copies stay online as they are.
            for page in pages:
                web.renew_code(page)
            renewed.append(match)
            continue
        # The data once for both pages, then each counts its own share; on the four matches (18 Nov) the data took ~5 s,
        # the page with the video ~16 s, the other ~3 s.
        part = jobs.parts(told.share_of_stage, {"data": 5.0, "video": 16.0 if c["video"] else 0.0, "page": 3.0})
        data = web.computed(match, video, court, part("data"))
        if c["video"]:
            adopt_films(match, folder / "video")
            path = lambda key: str(Path(c[key]).expanduser())  # noqa: E731
            web.publish(match, video, court, theme, {"footage": "full", "club": "both", "pictures": True, "copy": True, "light": path("light"), "small": path("small"), "feedback": feedback}, folder / "video", part("video"), data)
        else:
            shutil.rmtree(folder / "video", ignore_errors=True)
        # No page plays it any more.
        drop_former(match, c)
        public = {"footage": "none", "club": c.get("club", 1), "pictures": False, "feedback": feedback, **({"link": "video/"} if c["video"] else {})}
        web.publish(match, video, court, theme, public, folder, part("page"), data)
        files.write_text(folder / MADE, json.dumps({"from": made}) + "\n")
    told.start("upload")
    # Every other page online, this machine's or another's.
    renew_pages(site, {hosted_folder(match, site) for match, *_ in hosted})
    if key:
        # With a video's upload only: the password is the server's then. A server not guarding their folder gets none.
        write_teams(site, files.root(shown[0]) if protected(f"{config['url'].rstrip('/')}/{TEAMS}/video/") else None)
    retired: list[str] = []
    paths = {m["name"]: m["path"] for m in build(site, theme, config["url"], retired)}
    # What the server says of its code until the upload has put this one in: the Site tab's code stays late if it fails.
    before = (site / CODE).read_bytes() if (site / CODE).exists() else None
    write_code(site)
    try:
        send(hosted, config, site, key, paths, retired, renewed, told)
    except BaseException:
        if before is None:
            (site / CODE).unlink(missing_ok=True)
        else:
            (site / CODE).write_bytes(before)
        raise


def send(hosted: list[tuple[Path, Path, Path, dict]], config: dict, site: Path, key: str | None, paths: dict[str, str], retired: list[str], renewed: list[Path], told: jobs.Stages) -> None:
    """`upload_all`'s upload of the site built: once the videos' password guards them and nothing online would be lost."""
    guarded = []
    for match, _, _, c in hosted:
        if c["video"]:
            page = f"{config['url'].rstrip('/')}/{paths[match.name]}video/"
            if not protected(page):
                raise RuntimeError(f"{page} opens without the password: not uploaded")
            # The players' films, real footage, only behind the password.
            films = sorted((site / paths[match.name] / "video" / "films").glob("*.mp4"))
            if films and not protected(f"{page}films/{films[0].name}"):
                raise RuntimeError(f"{films[0].name} opens without the password: not uploaded")
            guarded.append(page)
    if guarded:
        install_key(config, key)
    # Real footage only behind the password.
    outside = unguarded_footage(site)
    if outside:
        raise RuntimeError(f"footage outside a password's folder: {', '.join(p.relative_to(site).as_posix() for p in outside[:5])}: not uploaded")
    rebuilt = [paths[match.name].rstrip("/") for match, *_ in hosted]
    # The video's copies of those built again only: a renewed page has none here (`mirror`), its online ones stay.
    copied = [paths[match.name].rstrip("/") for match, *_ in hosted if match not in renewed]
    # And those left at a match's old address (a team renamed, the date fixed), which go with its page.
    redirects = files.read_json(site / REDIRECTS, {})
    copied += [old for old, new in redirects.items() if new in rebuilt]
    # Pages another machine put online since the mirror (`mirror`) stay.
    dry = subprocess.run(transfer.local(upload_command(config, site, copied, dry=True)), check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
    missing = removed_pages(dry.stdout, rebuilt, redirects)
    if missing:
        raise RuntimeError(f"online but not here: {', '.join(missing)}: not uploaded")
    # The code another machine put online since stays: its pages name it.
    others = removed_code(dry.stdout, retired)
    if others:
        raise RuntimeError(f"code online but not here: {', '.join(others)}: not uploaded")
    # Films made on another machine stay online (`adopt_films`); should one not come here, nothing goes up.
    unmade = [paths[match.name].rstrip("/") for match, *_ in hosted if not (match / "films").is_dir()]
    lost = removed_films(dry.stdout, unmade)
    if lost:
        raise RuntimeError(f"films online but not here: {', '.join(lost)}: not uploaded")
    # Room left on the server after it (it also runs the owner's websites): the video copies take gigabytes.
    from volleyball_stats import backup

    backup.room(backup.free_gb(config, config["upload"].split(":", 1)[1]), backup.sent_bytes(dry.stdout, lambda name: site / name))
    counted(upload_command(config, site, copied), files_to_send(dry.stdout), told.share_of_stage)
    for page in guarded:
        if not opens(page, key):
            raise RuntimeError(f"{page} does not open with its password")


def export(chosen: list[tuple[Path, Path, Path]], theme: str, out: Path, told: jobs.Stages | None = None, folder: str = EXPORT_FOLDER) -> None:
    """The public pages of `chosen` (match, video, court) and their list zipped in `out`, as `host` puts them online but
    without what needs its server: the video behind a password, the viewers' reports, the link previews' address. A site
    to open from disk or put on any host, in its `folder`. Its stages `told` as it goes."""
    if not re.fullmatch(r"[\w-]+", folder):
        raise ValueError(folder)
    told = told or jobs.Stages(files.root(chosen[0][0]) / EXPORT_TIMINGS, [*(f"match:{m.name}" for m, *_ in chosen), "zip"], EXPORT_TOOK)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            site = Path(tmp) / folder
            for match, video, court in chosen:
                told.start(f"match:{match.name}")
                if not video.exists():
                    raise RuntimeError(f"{match.name}: video not found: {video}")
                ensure_review_page(match, video, court, theme)
                make_voice(match)
                given = files.read_json(match / PUBLISH, {})
                web.publish(match, video, court, theme, {"footage": "none", "club": given.get("club") or club_team(match, theme), "pictures": False}, site / match.name, told.share_of_stage)
            told.start("zip")
            build(site, theme)
            # The gzip copies are for a server sending them as they are (nginx gzip_static): any host compresses by itself.
            made = Path(tmp) / out.name
            paths = [p for p in sorted(site.rglob("*")) if p.is_file() and p.suffix != ".gz"]
            total, done = sum(p.stat().st_size for p in paths) or 1, 0
            with zipfile.ZipFile(made, "w", zipfile.ZIP_DEFLATED) as z:
                for path in paths:
                    z.write(path, path.relative_to(site.parent).as_posix())
                    done += path.stat().st_size
                    told.share_of_stage(done / total)
            made.replace(out)
    finally:
        told.stopped.set()
    told.start(None)


def main() -> None:
    themes = sorted(p.parent.name for p in club_settings.THEMES.glob(f"*/{club_settings.THEME_FILE}"))
    parser = argparse.ArgumentParser(description="List the match pages of a site folder on its index page.")
    parser.add_argument("site", type=Path, nargs="?", help="Folder holding one match page per subfolder")
    parser.add_argument("--host", type=Path, help="Build this match's hosted pages from its publish.json and upload them")
    parser.add_argument("--all", type=Path, help="Rebuild every match of this folder whose page is online (outputs/matches), then upload them at once")
    parser.add_argument("--only", action="append", default=[], metavar="MATCH", help="With --all, only this match (its folder's name), online or its first upload's choice made, again for each")
    parser.add_argument("--code", action="store_true", help="With --all, the pages' code put online even with no match to rebuild")
    parser.add_argument("--lang", default="fr", help="With --all, the language of the films a first upload makes, one of the page's (default: fr)")
    parser.add_argument("--video", type=Path)
    parser.add_argument("--court", type=Path)
    parser.add_argument("--theme", default=CLUB, help=f"Club theme: {CLUB} (the app's), one of branding/NAME/brand.json ({', '.join(themes)}) or none (default: {CLUB})")
    parser.add_argument("--url", help="The list's address, to tag the pages for link previews")
    parser.add_argument("--export", type=Path, metavar="ZIP", help="Zip the public pages of the --match folders and their list, to put on any host")
    parser.add_argument("--match", type=Path, action="append", default=[], help="A match folder to export (outputs/matches/MATCH), again for each")
    parser.add_argument("--folder", default=EXPORT_FOLDER, help=f"The folder inside the zip (default: {EXPORT_FOLDER})")
    args = parser.parse_args()
    from volleyball_stats import sync

    if args.export:
        if not args.match:
            parser.error("--export needs --match")
        chosen = []
        for match in args.match:
            given = json.loads((match / files.SOURCE).read_text(encoding="utf-8"))
            chosen.append((match, Path(given["video"]), Path(given["court"])))
        return export(chosen, args.theme, args.export, folder=args.folder)

    if args.host:
        # Never an older version online: the server has a newer copy of this match.
        newer = sync.behind([args.host])
        if newer:
            raise SystemExit(f"newer on the server, from {newer[args.host.name]}: not uploaded")
        host(args.host, args.video, args.court, args.theme, json.loads((args.host / PUBLISH).read_text(encoding="utf-8")))
        from volleyball_stats import social

        if error := social.refresh(files.root(args.host)):
            print(f"The posts are not online: {error}", flush=True)
        return
    if args.all:
        given = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(args.all.glob(f"*/{PUBLISH}"))]
        config = next((c for c in given if c.get("upload") and c.get("site")), None)
        # --code alone: no match rebuilt.
        found = [h for h in online(args.all) if (not args.only and not args.code) or h[0].name in args.only]
        # The matches picked going online for the first time.
        found += first_uploads(args.all, [n for n in args.only if n not in {m.name for m, *_ in found}])
        newer = sync.behind([m for m, *_ in found])
        found = [h for h in found if h[0].name not in newer]
        for name, other in newer.items():
            print(f"{name}: newer on the server, from {other}: left as it is online")
        # As each match's own upload: the video copies missing or at a former height made first (hours for a match).
        encode = [m.name for m, v, _, c in found if c["video"] and v.exists() and copies_missing(c)]
        # A first upload with the video takes the players' films and the highlights, those not made yet.
        from volleyball_stats import film

        filmed = []
        for match, video, court, c in found:
            if video.exists() and first_with_video(match, c):
                ensure_review_page(match, video, court, args.theme)
                if any(kind["stale"] for kind in film.status(match).values()):
                    filmed.append(match.name)
        told = update_stages(args.all.parent, [m.name for m, *_ in found])
        told.plan = [*(f"copies:{n}" for n in encode), *(f"films:{n}" for n in filmed), *told.plan]
        if not found and not (args.code and config):
            told.stopped.set()
            return None
        try:
            for k, (match, video, court, c) in enumerate(found):
                if match.name in encode:
                    told.start(f"copies:{match.name}")
                    ensure_review_page(match, video, court, args.theme)
                    found[k] = (match, video, court, add_copies(match, video, told.share_of_stage))
            for match, video, court, _ in found:
                if match.name in filmed:
                    told.start(f"films:{match.name}")
                    try:
                        film.build(match, video, court, share=told.share_of_stage, lang=args.lang)
                    except Exception as error:  # noqa: BLE001
                        # The match goes online with the films made: its review makes those left.
                        print(f"{match.name}: films not made: {error}", flush=True)
            from volleyball_stats import hosted

            # Each page as the upload begins: a change made while it runs stays late. One pulled from the other machine comes
            # without it: made first, its upload is recorded too.
            for match, video, court, _ in found:
                ensure_review_page(match, video, court, args.theme)
            taken = {m: hosted.page_taken(m) for m, *_ in found}
            host_all(found, args.theme, told=told, config=config)
        finally:
            # A step failing before the upload stops telling its share, as the upload does.
            told.stopped.set()
        for match, page in taken.items():
            hosted.record_hosted(match, page)
        # The social networks' posts follow the matches online, when their endpoint is on.
        from volleyball_stats import social

        if error := social.refresh(args.all.parent):
            print(f"social networks' posts not put online: {error}", flush=True)
        return None
    if not args.site:
        parser.error("site or --host")
    matches = build(args.site, args.theme, args.url)
    print(f"{len(matches)} matches: {', '.join(m['path'] for m in matches)} -> {args.site / 'index.html'}")


if __name__ == "__main__":
    main()
