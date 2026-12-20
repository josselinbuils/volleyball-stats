"""The site as an upload of the pages' code would put it online, seen in the app first (the Site tab's "Aperçu", `/preview/`):
the pages online (their mirror, `matches.mirror`) with the code as it is on disk now, and their data as online. Nothing of it
is ever uploaded.

    python -m volleyball_stats.preview outputs/hosted outputs/preview   # what `ready` runs: the code on disk, not its start's
"""

import argparse
import hashlib
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from volleyball_stats import club_settings, files, matches, web

FOLDER = "preview"
# What it was made from, in its folder.
MADE = "preview.txt"
# The heavy files the code never changes, read from the site itself, and the compressed copies, which only a host sends.
LEFT = ("*.mp4", "*.mp3", "*.gz", ".DS_Store")
LOCK = threading.Lock()


def online_site(outputs: Path) -> tuple[Path, str | None] | None:
    """The folder of the site online and its address, None with no match online."""
    found = matches.online(outputs / "matches")
    return (Path(found[0][3]["site"]).expanduser(), found[0][3].get("url")) if found else None


def made_from(site: Path, theme: str) -> str:
    """The app's code, the club and the pages online, by their files' sizes and times."""
    pages = [*site.glob("*.*"), *site.glob("*/data.js"), *site.glob("*/video/data.js"), site / matches.TEAMS]
    paths = [Path(web.__file__).parent, club_settings.FOLDER, club_settings.THEMES, *pages]
    return hashlib.sha256((theme + web.stamped(paths)).encode()).hexdigest()


def make(site: Path, folder: Path, theme: str = web.CLUB, url: str | None = None) -> None:
    """`site`'s pages in `folder` with the code as built (`matches.renew_pages`), the list made again."""
    shutil.copytree(site, folder, ignore=shutil.ignore_patterns(*LEFT))
    matches.renew_pages(folder)
    matches.build(folder, theme, url, compressed=False)


def ready(outputs: Path, theme: str = web.CLUB) -> Path | None:
    """The preview's folder, made again when the code, the club or the pages online changed (2 s); None with no match
    online. RuntimeError when it cannot be made."""
    found, folder = online_site(outputs), outputs / FOLDER
    if not found:
        return None
    site, url = found
    with LOCK:
        made = made_from(site, theme)
        if (folder / MADE).exists() and (folder / MADE).read_text(encoding="utf-8") == made:
            return folder
        new = folder.with_name(f"{FOLDER}.new")
        shutil.rmtree(new, ignore_errors=True)
        run = subprocess.run([sys.executable, "-m", "volleyball_stats.preview", str(site), str(new), "--theme", theme, *(["--url", url] if url else [])], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if run.returncode:
            shutil.rmtree(new, ignore_errors=True)
            raise RuntimeError(f"preview: {run.stderr.strip()}")
        files.write_text(new / MADE, made)
        # Aside first: Windows empties no folder one of whose files is being served.
        old = folder.with_name(f"{FOLDER}.old")
        shutil.rmtree(old, ignore_errors=True)
        if folder.exists():
            files.replace(folder, old)
        files.replace(new, folder)
        shutil.rmtree(old, ignore_errors=True)
        return folder


def file(outputs: Path, rel: str) -> Path | None:
    """The file of the preview at `rel`: its own, else the site's."""
    found = files.under(outputs / FOLDER, rel)
    if found or not (online := online_site(outputs)):
        return found
    return files.under(online[0], rel)


def main() -> None:
    parser = argparse.ArgumentParser(description="The site online with the code as it is here, to look at before its upload.")
    parser.add_argument("site", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--theme", default=web.CLUB)
    parser.add_argument("--url", help="The site's address, for its links' previews")
    args = parser.parse_args()
    make(args.site, args.folder, args.theme, args.url)


if __name__ == "__main__":
    main()
