"""The app: the one command to start, everything else in the browser.

    uv run stats [MATCH] [--port PORT]           the app in a window of its own (the shortcut's), stopped with it; on a
                                                 Mac the Mac app, once made (its list, MATCH unused)
    uv run stats browser [MATCH] [--port PORT]   the app in a browser tab
    uv run stats server [MATCH] [--port PORT]    the app, opening nothing (a restart: the page is open)
    uv run stats stop [--port PORT]              stops it
    uv run stats uninstall [--matches]           removes what the installers put on a Mac or Linux, the matches if asked
                                                 (Windows: its installed apps' list)

Opens the list of the matches (the review server, review_server.py), or MATCH's review, and serves under /app/ what used to
need a command: checking the machine (doctor.py), importing a match from the camera's card, mapping the court,
running the pipeline and updating the code. The long work runs in jobs (jobs.py),
which outlive the server.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import webbrowser
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path, PureWindowsPath
from urllib.parse import parse_qs

from volleyball_stats import awake, backup, club_settings, doctor, estimate, files, first_steps, git_check, jobs, matches, netlify, presence, procs, resume, roster, server, shortcut, sync, updates

DATA = Path("data/matches")
OUTPUTS = Path("outputs")
MATCHES = OUTPUTS / "matches"
COURTS = OUTPUTS / "courts"
COURT, BACKGROUND = "court.json", "background.png"
# The search's nearest miss (`court auto`): its gym and its points, for a placement by hand to start from.
GUESS = "court_guess.json"
# The clicks of the last placement by hand.
CLICKS = "court_clicks.json"
# The camera's calibration (lens.py): its job, its board's picture.
LENS = "lens"
BOARD: list[bytes] = []
# The framing's test (placement.py): its job.
PLACEMENT = "placement"
IMAGES = {"start": ("start.jpg", "image/jpeg"), "court": ("court.jpg", "image/jpeg"), "background": (BACKGROUND, "image/png")}
# Where a camera's card or a video folder may be.
MOUNTS = {"mac": ["/Volumes"], "linux": ["/media/{user}", "/run/media/{user}"]}
NAME = re.compile(r"[^,:]+")
# The videos' lengths by path, size and change time: the import's preview asks for them at every picture.
PROBED: dict[tuple, object] = {}
# The length of the video review.TOOK's durations were measured on.
TOOK_VIDEO_S = 4013.0
MODELS = "models"
# The "Site" tab's jobs: every match online rebuilt and uploaded, every match changed copied to the server, the copies
# checked against this machine's, every match newer there brought.
HOSTING = "hosting"
BACKUP = "backup"
VERIFY = "verify"
PULL = "pull"
# The site zipped for a host of one's own (matches.export).
EXPORT = "export"
# The matches put on the Netlify site the app signed in to (netlify.py).
NETLIFY = "netlify"
# Every match waiting brought up to date (learn.update).
LEARN = "learn"
# The room an analysis needs (the gesture clips, about 6 GB a match, the tracks and pages), and a training (a match's
# frames for the play model, 10-15 GB, and its clips): under it, refused at once instead of failing hours in.
PIPELINE_ROOM, LEARN_ROOM = 10e9, 20e9
# What the server prints, for the page (applog.py).
LOG = OUTPUTS / "app.log"


# The words after `stats`, and how the page opens for each: a window of its own, a browser tab, nothing.
OPENING = {None: "window", "browser": "tab", "server": None}
COMMANDS = ("browser", "server", "stop", "uninstall")
opening: str | None = "window"

# Browsers that open a page as an app (its own window, without tabs or address bar), the first found taken.
APP_BROWSERS = {
    "wsl": [
        "/mnt/c/Program Files/Google/Chrome/Application/chrome.exe",
        "/mnt/c/Program Files (x86)/Google/Chrome/Application/chrome.exe",
        "/mnt/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
        "/mnt/c/Program Files/Microsoft/Edge/Application/msedge.exe",
    ],
    "mac": [f"{root}/{name}.app" for name in ("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium") for root in ("/Applications", str(Path.home() / "Applications"))],
    "linux": ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser"],
    "windows": [
        f"{os.environ.get(root, '')}\\{program}"
        for program in ("Google\\Chrome\\Application\\chrome.exe", "Microsoft\\Edge\\Application\\msedge.exe")
        for root in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")
        if os.environ.get(root)
    ],
}


def app_window(url: str, system: str) -> list[str] | None:
    """The command opening `url` in a window of its own, None without such a browser. Under WSL2, Windows' browser
    (it reaches the server through localhost), started by `start` for it not to hang on to this server's console."""
    for found in APP_BROWSERS[system]:
        if system == "linux":
            if shutil.which(found):
                return [found, f"--app={url}"]
        elif Path(found).exists():
            if system == "mac":
                return ["open", "-na", found, "--args", f"--app={url}"]
            if system == "windows":
                return [found, f"--app={url}"]
            windows = subprocess.run(["wslpath", "-w", found], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()
            # start's first quoted word is a title: one with a space, quoted as is by WSL (an empty one would not be).
            return ["cmd.exe", "/c", "start", "Volleyball Stats", windows, f"--app={url}"] if windows else None
    return None


# Windows' curl, to know when Windows reaches this server.
WINDOWS_CURL = "/mnt/c/Windows/System32/curl.exe"
# How long a just started server may take to be reached from Windows before the page opens anyway.
REACHED_WITHIN_S = 10.0


def reached_from_windows(url: str) -> bool:
    """Whether Windows reaches `url`: WSL2 forwards a port just opened to Windows' localhost after a moment, a page
    opened sooner shows the browser's error until it reloads."""
    try:
        done = subprocess.run([WINDOWS_CURL, "-s", "-o", "NUL", "--max-time", "1", url], capture_output=True, timeout=5, stdin=subprocess.DEVNULL, cwd="/mnt/c")
    except (OSError, subprocess.SubprocessError):
        return True
    return done.returncode == 0


def open_browser(url: str) -> None:
    """`url` in a window of its own (`opening`), else in the browser; under WSL2, Windows', once it reaches the server
    (meanwhile the server starts serving)."""
    if doctor.system() == "wsl" and Path(WINDOWS_CURL).exists():
        threading.Thread(target=open_once_reached, args=(url,)).start()
    else:
        show(url)


def open_once_reached(url: str) -> None:
    deadline = time.monotonic() + REACHED_WITHIN_S
    while not reached_from_windows(url) and time.monotonic() < deadline:
        time.sleep(0.1)
    show(url)


def show(url: str) -> None:
    system = doctor.system()
    command = app_window(url, system) if opening == "window" else None
    windows = "/mnt/c" if Path("/mnt/c").exists() else None
    if command:
        procs.start_apart(command, cwd=windows if system == "wsl" else None, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif system == "wsl" and shutil.which("explorer.exe"):
        subprocess.run(["explorer.exe", url], cwd=windows, capture_output=True)
    else:
        webbrowser.open(url)


def uv() -> str | None:
    """uv's path: `uv run` says it, else the PATH or where its installer puts it."""
    for found in (os.environ.get("UV"), shutil.which("uv"), str(Path.home() / ".local/bin/uv"), str(Path.home() / ".cargo/bin/uv")):
        if found and Path(found).exists():
            return found
    return None


def restart_command(args: list[str]) -> list[str]:
    """This server started again on `args` (`review_server.Server.arguments`) with the code and dependencies as they now
    are."""
    tool = uv()
    if tool:
        # On Windows the program this server runs from (`stats.exe`) is in use until it ends: `update` synced the
        # libraries already, the project's own install waits for the next start (`uv run stats` syncs it first).
        sync = ["--no-sync"] if procs.WINDOWS else []
        return [tool, "run", *sync, "--project", str(git_check.ROOT), "python", "-m", "volleyball_stats.review_server", *args]
    return [sys.executable, "-m", "volleyball_stats.review_server", *args]


def windows_drives() -> list[tuple[str, str]]:
    """Windows' drives but C, each letter with its name (under WSL2, a card plugged in after WSL started has no /mnt/
    folder yet): removable and local ones only, a network drive switched off would hold the list for its timeout; a card
    reader without its card (no size) is none."""
    try:
        listed = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", "[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-CimInstance Win32_LogicalDisk | Where-Object { $_.DriveType -in 2,3 -and $_.Size } | ForEach-Object { $_.DeviceID + '|' + $_.VolumeName }"],
            capture_output=True, timeout=20, stdin=subprocess.DEVNULL, cwd="/mnt/c" if Path("/mnt/c").exists() else None,
        ).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return []
    found = {}
    for line in listed.splitlines():
        device, _, label = line.strip().partition("|")
        letter = device.rstrip(":").upper()
        if re.fullmatch(r"[A-Z]", letter) and letter != "C":
            found[letter] = label.strip()
    return sorted(found.items())


def windows_home() -> Path | None:
    """Under WSL2, the Windows user's folder, where the downloads are."""
    try:
        profile = subprocess.run(["cmd.exe", "/c", "echo %USERPROFILE%"], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL, cwd="/mnt/c", encoding="utf-8", errors="replace").stdout.strip()
        found = subprocess.run(["wslpath", profile], capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace").stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return Path(found) if found and Path(found).is_dir() else None


def mount(drive: str) -> Path:
    """Windows' drive `drive` (a letter) seen under /mnt/, as root through wsl.exe: no password to type."""
    if doctor.system() != "wsl" or not re.fullmatch(r"[A-Za-z]", drive) or drive.upper() == "C":
        raise ValueError(drive)
    target = Path("/mnt") / drive.lower()
    if not os.path.ismount(target):
        run = subprocess.run(
            ["wsl.exe", *(["-d", os.environ["WSL_DISTRO_NAME"]] if os.environ.get("WSL_DISTRO_NAME") else []), "-u", "root", "--", "sh", "-c", f"mkdir -p {target} && mount -t drvfs {drive.upper()}: {target}"],
            capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL, cwd="/mnt/c", encoding="utf-8", errors="replace",
        )
        if run.returncode or not os.path.ismount(target):
            raise RuntimeError("mount")
    return target


# Unmounts $1 here, then the copies a service started meanwhile took in its own mount namespace (polkitd's kept the
# card in use for Windows, 11 Dec): the mount is private, so unmounting it here leaves theirs.
UNMOUNT = """mountpoint -q "$1" && { umount "$1" || exit 1; }
seen=" $(readlink /proc/self/ns/mnt) "
for m in /proc/[0-9]*/mountinfo; do
  p=${m#/proc/}; p=${p%/mountinfo}
  ns=$(readlink "/proc/$p/ns/mnt" 2>/dev/null) || continue
  case "$seen" in *" $ns "*) continue;; esac
  seen="$seen$ns "
  awk -v t="$1" '$5 == t && / - 9p / {found = 1} END {exit !found}' "$m" 2>/dev/null && nsenter -t "$p" -m umount "$1"
done
exit 0"""


def release(paths: list[Path]) -> None:
    """Under WSL2, the Windows drives (but C) holding `paths` unmounted, in every mount namespace: a drive mounted in WSL
    stays in use for Windows, which then cannot eject the card. One still in use (another import from it) is left."""
    if doctor.system() != "wsl":
        return
    for drive in sorted({p.resolve().parts[2] for p in paths if len(p.resolve().parts) > 2 and p.resolve().parts[1] == "mnt"}):
        if re.fullmatch(r"[abd-z]", drive):
            try:
                subprocess.run(
                    ["wsl.exe", *(["-d", os.environ["WSL_DISTRO_NAME"]] if os.environ.get("WSL_DISTRO_NAME") else []), "-u", "root", "-e", "sh", "-c", UNMOUNT, "sh", f"/mnt/{drive}"],
                    capture_output=True, timeout=60, stdin=subprocess.DEVNULL, cwd="/mnt/c",
                )
            except (OSError, subprocess.SubprocessError):
                pass


def drive_of(source: Path) -> str | None:
    """The card or disk `source` is on, as the system names it ("LABEL (E:)" on Windows), None on the system's own: the
    import tells when it may be taken out."""
    kind, path = doctor.system(), source.expanduser().absolute()
    letter = None
    if kind == "windows":
        drive = PureWindowsPath(str(source)).drive
        letter = drive[0].upper() if re.fullmatch(r"[A-Za-z]:", drive) else None
    elif kind == "wsl" and len(path.parts) > 2 and path.parts[1] == "mnt" and re.fullmatch(r"[a-z]", path.parts[2]):
        letter = path.parts[2].upper()
    if letter:
        return None if letter == "C" else next((f"{label} ({d}:)" for d, label in windows_drives() if d == letter and label), f"{letter}:")
    for mount_point in MOUNTS.get(kind, []):
        base = Path(mount_point.format(user=os.environ.get("USER", "")))
        if path.is_relative_to(base) and len(path.parts) > len(base.parts) and path.parts[len(base.parts)] != "Macintosh HD":
            return path.parts[len(base.parts)]
    return None


def sources() -> list[dict]:
    """The folders where a match's video may be: the cards and drives mounted, those with a camera's DCIM first; on
    Windows each drive (under WSL2 mounted when picked, with Windows' downloads)."""
    user = os.environ.get("USER", "")
    found = []
    if doctor.system() == "windows":
        for drive, label in windows_drives():
            path = Path(f"{drive}:\\")
            try:
                card = (path / "DCIM").is_dir()
            except OSError:
                card = False
            found.append({"path": str(path), "name": f"{label} ({drive}:)" if label else f"{drive}:", "card": card})
    if doctor.system() == "wsl":
        for drive, label in windows_drives():
            path = Path("/mnt") / drive.lower()
            mounted = os.path.ismount(path)
            try:
                card = mounted and (path / "DCIM").is_dir()
            except OSError:
                card = False
            # As Windows names it: "LABEL (E:)".
            found.append({"path": str(path), "name": f"{label} ({drive}:)" if label else f"{drive}:", "card": card, **({} if mounted else {"drive": drive})})
        home = windows_home()
        for name in ("Downloads", "Videos", "Desktop"):
            if home and (home / name).is_dir():
                found.append({"path": str(home / name), "name": name, "card": False})
    for mount_point in MOUNTS.get(doctor.system(), []):
        base = Path(mount_point.format(user=user))
        if not base.is_dir():
            continue
        for path in sorted(base.iterdir()):
            if path.name.startswith(".") or path.name == "Macintosh HD" or not path.is_dir():
                continue
            try:
                card = (path / "DCIM").is_dir()
            except OSError:
                continue
            found.append({"path": str(path), "name": path.name, "card": card})
    for name in ("Downloads", "Movies", "Videos", "Desktop"):
        if (Path.home() / name).is_dir():
            found.append({"path": str(Path.home() / name), "name": name, "card": False})
    return sorted(found, key=lambda s: not s["card"])


# The longest the system's file window may stay open.
PICK_S = 900
# Windows' file windows, owned by an invisible window kept on top so that they open in front of the page's (a window of
# a process in the background otherwise opens behind): the paths picked on stdout, one a line, nothing when closed.
PICK_WINDOWS_ON_TOP = (
    "Add-Type -AssemblyName System.Windows.Forms; [Console]::OutputEncoding = [Text.Encoding]::UTF8; "
    "$top = New-Object System.Windows.Forms.Form -Property @{TopMost = $true; ShowInTaskbar = $false; Opacity = 0; "
    "FormBorderStyle = 'None'; StartPosition = 'CenterScreen'; Size = New-Object System.Drawing.Size(1, 1)}; "
    "$top.Show(); $top.Activate(); "
)
PICK_WINDOWS = {
    "files": PICK_WINDOWS_ON_TOP + "$d = New-Object System.Windows.Forms.OpenFileDialog -Property @{Multiselect = $true; "
    "Filter = 'MP4, MOV|*.mp4;*.mov|*.*|*.*'}; if ($d.ShowDialog($top) -eq 'OK') { $d.FileNames -join \"`n\" }; $top.Close()",
    "folder": PICK_WINDOWS_ON_TOP + "$d = New-Object System.Windows.Forms.FolderBrowserDialog -Property @{ShowNewFolderButton = $false}; "
    "if ($d.ShowDialog($top) -eq 'OK') { $d.SelectedPath }; $top.Close()",
}
# macOS: the Finder's window, brought to the front by System Events.
PICK_MAC = {
    "files": ['tell application "System Events"', "activate", 'set picked to choose file of type {"public.movie"} with multiple selections allowed', "end tell",
              'set out to ""', "repeat with f in picked", "set out to out & POSIX path of f & linefeed", "end repeat", "return out"],
    "folder": ['tell application "System Events"', "activate", "set picked to choose folder", "end tell", "return POSIX path of picked"],
}


def picker() -> str | None:
    """How this machine opens its own file window: "mac" (Finder), "windows" or "wsl" (Windows'), a Linux desktop's
    "zenity" or "kdialog"; None without one."""
    kind = doctor.system()
    if kind in ("mac", "wsl", "windows"):
        return kind
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return None
    return next((tool for tool in ("zenity", "kdialog") if shutil.which(tool)), None)


def from_windows(path: str) -> Path:
    """A Windows path (a letter's drive) as WSL2 sees it, its drive mounted when it is not yet."""
    found = re.fullmatch(r"([A-Za-z]):\\(.*)", path)
    if not found:
        raise LookupError("missing")
    drive, rest = found.groups()
    root = Path("/mnt") / drive.lower()
    if drive.upper() != "C" and not os.path.ismount(root):
        mount(drive)
    return root.joinpath(*[part for part in rest.split("\\") if part])


def pick(what: str = "files") -> list[str] | None:
    """The videos (`what` "files", several at once) or the folder ("folder") picked in the system's own window, None
    when it is closed without any. LookupError "picker" on a machine without such a window."""
    if what not in ("files", "folder"):
        raise ValueError(what)
    kind, folder = picker(), what == "folder"
    command, cwd = {
        "mac": (["osascript", *[a for line in PICK_MAC[what] for a in ("-e", line)]], None),
        "wsl": (["powershell.exe", "-NoProfile", "-STA", "-Command", PICK_WINDOWS[what]], "/mnt/c" if Path("/mnt/c").exists() else None),
        "windows": (["powershell.exe", "-NoProfile", "-STA", "-Command", PICK_WINDOWS[what]], None),
        "zenity": (["zenity", "--file-selection", "--directory"] if folder else ["zenity", "--file-selection", "--multiple", "--separator=\n", "--file-filter=MP4, MOV | *.mp4 *.MP4 *.mov *.MOV", "--file-filter=* | *"], None),
        "kdialog": (["kdialog", "--getexistingdirectory", str(Path.home())] if folder else ["kdialog", "--getopenfilename", str(Path.home()), "MP4, MOV (*.mp4 *.MP4 *.mov *.MOV)", "--multiple", "--separate-output"], None),
    }.get(kind, (None, None))
    if command is None:
        raise LookupError("picker")
    try:
        run = subprocess.run(command, capture_output=True, timeout=PICK_S, stdin=subprocess.DEVNULL, cwd=cwd)
    except subprocess.TimeoutExpired:
        return None
    picked = [line.strip() for line in run.stdout.decode("utf-8", "replace").splitlines() if line.strip()]
    # Closed without any: nothing printed (osascript, zenity and kdialog also fail).
    if run.returncode or not picked:
        return None
    return [str(from_windows(p) if kind == "wsl" else Path(p)) for p in picked]


def paths_of(source: str | list[str]) -> Path | list[Path]:
    """A source as the import reads it: a card, a folder or a video, or several videos picked together."""
    if isinstance(source, list):
        if not source or not all(isinstance(p, str) for p in source):
            raise ValueError("source")
        return Path(source[0]).expanduser() if len(source) == 1 else [Path(p).expanduser() for p in source]
    return Path(str(source)).expanduser()


def query_source(q: dict) -> str | list[str]:
    """The source a GET's query names: one `source`, or several for videos picked together."""
    found = q["source"]
    return found[0] if len(found) == 1 else found


def probed(videos: list[Path]) -> list:
    """Each video's length (import_match.probe); LookupError "unreadable:NAME" for one ffprobe cannot read (a chapter
    cut short by an empty battery)."""
    from volleyball_stats import import_match

    found = []
    for video in videos:
        stat = video.stat()
        key = (str(video), stat.st_size, stat.st_mtime_ns)
        if key not in PROBED:
            try:
                PROBED[key] = import_match.probe(video)
            except (subprocess.CalledProcessError, KeyError, ValueError, IndexError) as error:
                raise LookupError(f"unreadable:{video.name}") from error
        found.append(PROBED[key])
    return found


def chapters_of(source: str | list[str], recording: int) -> list:
    """The chapters of a source's (`paths_of`) recording `recording` (from 1)."""
    from volleyball_stats import import_match

    groups = import_match.recordings(probed(import_match.videos(paths_of(source))))
    if not 1 <= recording <= len(groups):
        raise LookupError("recording")
    return groups[recording - 1]


def preview(query: str) -> bytes:
    """The import's preview: the picture of a recording at a time (`source`, `recording` from 1, `at` in seconds)."""
    from volleyball_stats import import_match

    q = parse_qs(query)
    return import_match.frame_at(chapters_of(query_source(q), int(q["recording"][0])), float(q["at"][0]))


def chapter_video(query: str) -> Path:
    """A chapter of a recording, for the import's player to play as it is (`source`, `recording` from 1, `chapter` from 0)."""
    q = parse_qs(query)
    chapters = chapters_of(query_source(q), int(q["recording"][0]))
    k = int(q["chapter"][0])
    if not 0 <= k < len(chapters):
        raise LookupError("chapter")
    return chapters[k].path


def scan(source: str | list[str]) -> dict:
    """The recordings of a card, a folder or videos picked together, each with its start, length, its chapters' lengths
    and the match day it gives."""
    from volleyball_stats import import_match

    paths = paths_of(source)
    if not all(p.exists() for p in (paths if isinstance(paths, list) else [paths])):
        raise LookupError("missing")
    found = import_match.videos(paths)
    if not found:
        raise LookupError("empty")
    groups = import_match.recordings(probed(found))
    return {
        "source": [str(p) for p in paths] if isinstance(paths, list) else str(paths),
        "recordings": [
            {"start": g[0].stamp.isoformat() if g[0].stamp else None, "duration": sum(c.duration for c in g), "chapters": [c.duration for c in g], "date": import_match.named(g, ["", ""])[1]}
            for g in groups
        ],
    }


def team_flag(teams: list[dict]) -> str:
    """import_match's --teams from [{name, colour}], ValueError for a name it cannot carry."""
    from volleyball_stats.teams import parse_colour

    parts = []
    for team in teams:
        name, colour = str(team.get("name") or "").strip(), team.get("colour")
        if not NAME.fullmatch(name):
            raise ValueError("name")
        if colour and parse_colour(colour) is None:
            raise ValueError("colour")
        parts.append(f"{name}:{colour}" if colour else name)
    if len(parts) != 2:
        raise ValueError("teams")
    return ",".join(parts)


def import_steps(body: dict) -> tuple[str, str, list, float]:
    """The match's name and day, the steps importing it, timing this machine when nothing did (`estimate`), then looking
    for its court, and the length of the video they make."""
    from volleyball_stats import import_match, teams

    flag = team_flag(body["teams"])
    recording = int(body.get("recording") or 1)
    chapters = chapters_of(body["source"], recording)
    start, end = [teams.seconds(body[k]) if body.get(k) else None for k in ("from", "to")]
    total = sum(c.duration for c in chapters)
    if (start or 0) >= min(end or total, total):
        raise ValueError("times")
    name, day = import_match.named(chapters, [t["name"].strip() for t in body["teams"]], body.get("date"))
    target = DATA / name / f"{name}.mp4"
    if target.exists() or (MATCHES / name).exists():
        raise FileExistsError(name)
    DATA.mkdir(parents=True, exist_ok=True)
    room_for(DATA, import_match.needed(chapters, start, end))
    net = float(body.get("net") or 0) or None
    if net is not None and not import_match.NET_RANGE[0] <= net <= import_match.NET_RANGE[1]:
        raise ValueError("net")
    paths = paths_of(body["source"])
    command = ["volleyball_stats.import_match", *map(str, paths if isinstance(paths, list) else [paths]), "--teams", flag, "--date", day, "--recording", str(recording)]
    command += ["--net", str(net)] if net else []
    command += [arg for k, flag_name in (("from", "--from"), ("to", "--to")) if body.get(k) for arg in (flag_name, str(body[k]))]
    timing = [] if estimate.factor(OUTPUTS) else [("speed", ["volleyball_stats.estimate", str(target), "--outputs", str(OUTPUTS)])]
    return name, day, [("import", command), *timing, court_auto(name)], min(end or total, total) - (start or 0)


def court_auto(name: str, gym: str | None = None) -> tuple[str, list[str]]:
    """The step finding the match's court among the gyms', only among `gym`'s (the owner said it was filmed there)."""
    out = MATCHES / name
    command = ["volleyball_stats.court", "auto", str(video_of(name)), "--out", str(out / COURT), "--background", str(out / BACKGROUND)]
    return ("court", command + (["--gym", gym] if gym else []))


def gym_picture(gym: str) -> Path | None:
    """`court.picture` of `gym`, made from the background of a match filmed there for a view stored without one."""
    import cv2

    from volleyball_stats import court

    found = court.picture(COURTS, gym)
    if found:
        return found
    for view in court.views(COURTS):
        image = files.read_image(MATCHES / view.stem / BACKGROUND) if court.gym_of(COURTS, view) == gym else None
        if image is not None:
            files.write_image(view.with_suffix(".jpg"), court.check_image(image, court.Calibration.load(view), width=court.PICTURE_WIDTH), [cv2.IMWRITE_JPEG_QUALITY, 80])
            return view.with_suffix(".jpg")
    return None


def gym_given(text: str) -> str:
    """A gym's name the owner typed, as stored (`court.gym_name`); ValueError when nothing of it is left."""
    from volleyball_stats import court

    name = court.gym_name(text)
    if not name:
        raise ValueError("gym")
    return name


def gym_shown(gym: str) -> str:
    """A gym's folder as the app shows it: its name as typed (`court.shown`)."""
    from volleyball_stats import court

    return court.shown(COURTS, gym)


def background(name: str) -> None:
    """The court's picture to click on, the players taken off (court.background), when the court's search made none."""

    from volleyball_stats import court

    files.write_image(MATCHES / name / BACKGROUND, court.background(video_of(name)))


def video_of(name: str) -> Path:
    source = MATCHES / name / files.SOURCE
    if source.exists():
        return Path(json.loads(source.read_text(encoding="utf-8"))["video"])
    return DATA / name / f"{name}.mp4"


ESTIMATES: dict[tuple, dict] = {}


def analysis_time(name: str, tracked: float = 0.0) -> dict:
    """The seconds the analysis of `name` would take here (`estimate.seconds`, None when unknown), the `tracked` share of
    its tracking kept by a run stopped, and whether that is too `slow`, kept while nothing it reads changes."""
    video, out = video_of(name), MATCHES / name
    stamp = lambda p: p.stat().st_mtime_ns if p.exists() else None  # noqa: E731
    key = (str(video), stamp(video), stamp(OUTPUTS / estimate.SPEED), stamp(OUTPUTS / estimate.TIMINGS), tracked)
    if key not in ESTIMATES:
        found = probed([video])[0] if video.exists() else None
        duration = found.duration if found else 0.0
        seconds = estimate.seconds(OUTPUTS, video, out, duration, tracked, found.frames) if duration else None
        ESTIMATES[key] = {"seconds": seconds, "slow": seconds is not None and seconds > estimate.SLOW * duration}
    return ESTIMATES[key]


def preparing(listed: list[dict]) -> list[dict]:
    """The matches not ready for the review, with what they wait for: `importing`, `measuring` (this machine's speed),
    `court` (to map by hand, `fitFailed` when the clicks did not fit, `missed` the gym named when not found there), `check` (to look at, then start: the analysis'
    `seconds` here, `slow`, `laptop` when its lid would still sleep it), `running`, `failed`, `elsewhere` (run by a command on
    this machine) or `stalled` (a run by a command that stopped, or one on the other machine); a stopped analysis with the
    share it tracked (`resume`) and the time for the rest; an import's `card` (its name, `busy` while still read)."""
    ready = {m["path"] for m in listed if m.get("ready") or m.get("missing")}
    by_match = {j["id"]: j for j in jobs.state(OUTPUTS) if j["kind"] in ("import", "court", "pipeline")}
    names = {p.parent.name for p in MATCHES.glob("*/teams.json") if not (p.parent / "report.md").exists()} | set(by_match)
    found = []
    for name in sorted(names - ready):
        job, folder = by_match.get(name), MATCHES / name
        saved = files.read_json(folder / "teams.json", job or {})
        item = {"name": name, "date": saved.get("date"), "teams": saved.get("teams"), "job": job, "start": (folder / "start.jpg").exists(), "court": (folder / "court.jpg").exists()}
        if job and job.get("card"):
            # The card or disk the video came from: to keep in until the copy ends, then free to take out.
            item["card"] = {"name": job["card"], "busy": bool(job["running"] and job.get("step") in (None, "import"))}
        if job and job["running"]:
            item["state"] = {"import": "importing", "speed": "measuring", "pipeline": "running"}.get(job.get("step"), "court")
            item["searching"] = job.get("step") == "court" and not job.get("manual")
            item["placing"] = job.get("step") == "court" and bool(job.get("manual"))
            item.update(left=time_left(job, time.time()), late=bool(job.get("late")))
        elif job and job.get("failed") == "court" and job.get("error") not in ("stopped", "interrupted") and not (folder / COURT).exists():
            item["state"] = "court"
            item["fitFailed"] = bool(job.get("manual"))
            # Looked for in the gym the owner named, and not found there.
            item["missed"] = gym_shown(job["gym"]) if job.get("gym") else None
        elif job and job.get("failed"):
            item["state"] = "failed"
        elif (folder / files.SOURCE).exists() and not job:
            item["state"] = "elsewhere" if name in commands_running() else "stalled"
        elif (folder / COURT).exists():
            item.update(state="check", **analysis_time(name), laptop=awake.laptop() is not False)
        elif folder.exists():
            item["state"] = "court"
        else:
            continue
        if item["state"] in ("court", "check"):
            item["lens"] = lens_need(name)
        if item["state"] == "check":
            item["framing"] = framing_of(name)
        if item["state"] == "stalled" or (item["state"] == "failed" and job.get("failed") == "pipeline"):
            # Started again, it carries on where it stopped (`resume`): the time for what is left. Its tracks written, it
            # tracks nothing again (`match.main`).
            item["resume"] = 1.0 if all((folder / f).exists() for f in ("ball.csv", "players.csv")) else resume.done(folder)
            if (folder / COURT).exists():
                item.update(**analysis_time(name, item["resume"]), laptop=awake.laptop() is not False)
        found.append(item)
    return found


def framing_of(name: str) -> dict | None:
    """How the camera framed `name`'s court (placement.judge), told on its card before the analysis; None when fine."""
    from volleyball_stats import placement

    found = placement.judge_file(MATCHES / name / COURT)
    return found if found and not found["ok"] else None


def lens_of(name: str) -> Path | None:
    """The lens of the camera that filmed `name` (lens.for_match), None for one unknown here."""
    from volleyball_stats import lens

    return lens.for_match(OUTPUTS, MATCHES / name)


def lens_need(name: str) -> str | None:
    """What `name`'s court lacks of its camera's lens: "none" when the camera has none here (its court's positions less
    precise), "refit" when its court was placed without the lens calibrated since; None when it lacks nothing."""
    court = files.read_json(MATCHES / name / COURT)
    if court and court.get("lens"):
        return None
    if not lens_of(name):
        return "none"
    return "refit" if court else None


def lens_state() -> dict:
    """The camera's calibration: its job (with how it went, `lens.RESULT`, once ended) and the lenses known here, each
    camera's name, frame size and rate, and whether it was calibrated here (`own`)."""
    from volleyball_stats import lens

    job = jobs.one(OUTPUTS, LENS)
    if job and not job["running"]:
        lines = [line for line in jobs.tail(jobs.record_of(OUTPUTS, LENS).with_suffix(".log")).splitlines() if line.startswith(lens.RESULT)]
        job["result"] = json.loads(lines[-1].removeprefix(lens.RESULT)) if lines else None
    known = [{**found["camera"], "own": path.parent == OUTPUTS / lens.OWN} for path, found in lens.lenses(OUTPUTS)]
    return {"job": job, "lenses": [k for n, k in enumerate(known) if not any(lens.fits({"camera": o}, k) for o in known[:n])]}


def calibrate_lens(source: str | list[str], recording: int) -> None:
    """The camera's calibration started on the recording `recording` (from 1) of a source (`paths_of`), filmed of the
    board: its first chapter, a minute being one."""
    chapters = chapters_of(source, recording)
    jobs.start(OUTPUTS, LENS, LENS, [(LENS, ["volleyball_stats.lens", "calibrate", str(chapters[0].path), "--outputs", str(OUTPUTS)])])


def placement_state() -> dict:
    """The framing's test: its job, then its `verdict` (placement.judge), or `court` when its court is to be placed by
    hand (none stored matched, or the clicks did not fit)."""
    from volleyball_stats import placement

    job = jobs.one(OUTPUTS, PLACEMENT)
    folder = OUTPUTS / placement.FOLDER
    ended = bool(job and not job["running"])
    verdict = files.read_json(folder / placement.VERDICT, None) if ended and not job.get("failed") else None
    court = ended and verdict is None and job.get("failed") in (None, "fit") and (folder / placement.BACKGROUND).exists()
    return {"job": job, "verdict": verdict, "court": court}


def test_placement(source: str | list[str], recording: int) -> None:
    """The framing's test started on the first chapter of the recording `recording` (from 1) of a source (`paths_of`)."""
    chapters = chapters_of(source, recording)
    jobs.start(OUTPUTS, PLACEMENT, PLACEMENT, [("test", ["volleyball_stats.placement", "test", str(chapters[0].path), "--outputs", str(OUTPUTS)])])


def fit_placement(clicks: dict, court_name: str) -> None:
    """The test's court placed from rough clicks on its picture and stored as `court_name`, as `fit_court` does a match's."""
    from volleyball_stats import court, placement

    points = {k: [float(v[0]), float(v[1])] for k, v in clicks.items() if k in court.LANDMARKS}
    if len(points) < 4 or not NAME.fullmatch(court_name.strip()) or "/" in court_name:
        raise ValueError("clicks")
    folder = OUTPUTS / placement.FOLDER
    if jobs.is_running(OUTPUTS, PLACEMENT):
        raise jobs.Running(PLACEMENT)
    files.write_text(folder / "clicks.json", json.dumps(points, indent=2))
    slug = court.gym_name(court_name) or "court"
    court.name_new(COURTS, slug, court_name)
    jobs.start(OUTPUTS, PLACEMENT, PLACEMENT, [("fit", ["volleyball_stats.placement", "fit", str(folder / "clicks.json"), "--court", slug, "--outputs", str(OUTPUTS)])])


def board() -> bytes:
    """The board to print or show full screen, as a PNG."""
    if not BOARD:
        import cv2

        from volleyball_stats import lens

        BOARD.append(cv2.imencode(".png", lens.pattern())[1].tobytes())
    return BOARD[0]


def commands_running() -> str:
    """The pipelines running on this machine, their command lines: a match's name in it runs."""
    return "\n".join(line for line in procs.command_lines() if "volleyball_stats.match " in line)


def court_of(name: str) -> Path:
    """The match's court: the app's, else the one its pipeline last ran with (source.json)."""
    court, source = MATCHES / name / COURT, MATCHES / name / files.SOURCE
    if not court.exists() and source.exists():
        return Path(json.loads(source.read_text(encoding="utf-8"))["court"])
    return court


def time_left(job: dict, now: float) -> float | None:
    """Seconds left of a job's step: as it tells them (the pipeline), None once it tells them unknown (`late`), else from
    its progress while it tells one (the copy), then for a pipeline that tells none (started before 13 Nov) each later
    stage's duration on the first ASPOM match (review.TOOK), in proportion to the video's length."""
    from volleyball_stats import gesture, playing, review

    if job.get("late"):
        return None
    # The pipeline tells its own (`jobs.Stages`).
    if job.get("toldLeft") is not None:
        return float(job["toldLeft"])
    spent, done = now - job.get("stepStarted", job["started"]), job.get("progress")
    here = spent * (1 - done) / done if done and done > 0.01 else None
    if job.get("step") != "pipeline":
        return here
    stage = job.get("stage") or "tracking"
    later = [s for s in review.STAGES[review.STAGES.index(stage) + 1 :] if (s != "play" or playing.stamp(OUTPUTS / playing.WEIGHTS)) and (s != "gesture" or gesture.stamp(OUTPUTS / gesture.WEIGHTS))] if stage in review.STAGES else []
    scale = job.get("duration", TOOK_VIDEO_S) / TOOK_VIDEO_S
    rest = scale * sum(review.TOOK.get(f"pipeline:{s}", 0.0) for s in later)
    if stage == "tracking":
        return None if here is None else here + rest
    return scale * review.TOOK.get(f"pipeline:{stage}", 0.0) / 2 + rest


def told(job: dict, now: float) -> dict:
    """A running job's stage as its log tells it ("match 2/5": the second of five matches, `n` and `of`), the seconds
    spent and left, `late` when its stage outlasts its last duration with nothing counted."""
    stage, _, count = (job.get("stage") or "").partition(" ")
    n, _, of = count.partition("/")
    return {"stage": stage or None, "n": int(n) if n.isdigit() else None, "of": int(of) if of.isdigit() else None, "elapsed": now - job["started"], "left": time_left(job, now), "late": bool(job.get("late"))}


def room_for(folder: Path, needed: float) -> None:
    """OSError "disk:GB" (":C:" when WSL's disk grows on that fuller Windows drive) when `folder` has under `needed` bytes free."""
    free, drive = doctor.room(folder)
    if free < needed:
        raise OSError(f"disk:{round(needed / 1e9)}{':' + drive if drive else ''}")


def run_pipeline(name: str, anyway: bool) -> dict | None:
    """Starts the pipeline on `name`; the machine's state instead when it is busy and not `anyway`."""
    busy = doctor.busy()
    if busy["status"] != "ok" and not anyway:
        return busy
    court = court_of(name)
    if not court.exists():
        raise LookupError(name)
    from volleyball_stats import import_match

    video = video_of(name)
    room_for(OUTPUTS, PIPELINE_ROOM)
    command = ["volleyball_stats.match", str(video), "--court", str(court), "--players", "--anyway"]
    jobs.start(OUTPUTS, name, "pipeline", [("pipeline", command)], duration=import_match.probe(video).duration)
    keep_view(name)
    return None


def keep_view(name: str) -> None:
    """A court found with the camera elsewhere in its gym, its lines approved (the analysis started on it), joins the
    gym's views: the next match filmed from there finds it at once."""

    from volleyball_stats import court

    folder = MATCHES / name
    told = files.read_json(folder / "court_gym.json", None)
    if not isinstance(told, dict) or not told.get("new") or not (folder / COURT).exists():
        return
    image = files.read_image(folder / BACKGROUND)
    court.store(COURTS, str(told["gym"]), name, court.Calibration.load(folder / COURT), image)
    files.write_text(folder / "court_gym.json", json.dumps({**told, "new": False}))


def played_teams() -> list[str]:
    """The teams' names of the matches, most matches first."""
    counts: dict[str, int] = {}
    for path in MATCHES.glob("*/teams.json"):
        for name in {t.get("name") for t in json.loads(path.read_text(encoding="utf-8")).get("teams") or []}:
            if name:
                counts[name] = counts.get(name, 0) + 1
    return sorted(counts, key=lambda n: (-counts[n], n))


def last_net() -> float:
    """The net's height of the last match that gives one, else a men's net."""
    from volleyball_stats.ball3d import MEN_NET_M

    for path in sorted(MATCHES.glob("*/teams.json"), reverse=True):
        if net := json.loads(path.read_text(encoding="utf-8")).get("net"):
            return float(net)
    return MEN_NET_M


def swap(name: str) -> None:
    """The teams' sides swapped: the first is the one on the left at the first rally."""
    path = MATCHES / name / "teams.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    saved["teams"] = saved["teams"][::-1]
    files.write_text(path, json.dumps(saved, indent=2, ensure_ascii=False) + "\n")


def delete(name: str) -> None:
    """A match not reviewed yet taken away, its video and the models' caches of it too."""
    from volleyball_stats import gesture, play_training

    folder, clips = MATCHES / name, OUTPUTS / gesture.CACHE
    if (folder / "report.md").exists() or (folder / files.ANSWERS).exists() or jobs.is_running(OUTPUTS, name):
        raise PermissionError(name)
    jobs.forget(OUTPUTS, name)
    for path in (folder, DATA / name, clips / name):
        if path.is_dir() and path.resolve().parent in (MATCHES.resolve(), DATA.resolve(), clips.resolve()):
            shutil.rmtree(path)
    for suffix in (".u8", ".json"):
        (OUTPUTS / play_training.CACHE / f"{name}{suffix}").unlink(missing_ok=True)


def court_start(name: str) -> dict:
    """The points `name`'s placement by hand starts from, for the owner to move only the wrong ones, and its gym: the newest
    of its court's (found by the search or placed before), the search's nearest miss and the clicks that did not fit; {}
    when it has none. Its court is its own (`court.json`): a change made here leaves the other matches' alone."""
    from volleyball_stats import court

    folder = MATCHES / name
    newest = max((p for p in (folder / COURT, folder / GUESS, folder / CLICKS) if p.is_file()), key=lambda p: p.stat().st_mtime, default=None)
    if newest is None:
        return {}
    if newest.name == GUESS:
        found = files.read_json(newest, {})
        return {**found, "gym": gym_shown(found["gym"])} if isinstance(found, dict) and found.get("gym") else found
    if newest.name == CLICKS:
        # The gym they were given, from the fit's command.
        job = files.read_json(jobs.folder(OUTPUTS) / f"{name}.json", {})
        args = job["steps"][0]["args"] if job.get("kind") == "court" and job.get("steps") else []
        gym = args[args.index("--court") + 1] if "--court" in args[:-1] else None
        return {"gym": gym_shown(gym) if gym else None, "clicks": files.read_json(newest, {})}
    calibration = court.Calibration.load(newest)
    told = files.read_json(folder / "court_gym.json", None)
    gym = told.get("gym") if isinstance(told, dict) else None
    if not gym and COURTS.is_dir():
        gym = next((court.gym_of(COURTS, view) for view in court.views(COURTS) if view.stem == name), None)
    return {"gym": gym_shown(gym) if gym else None, "clicks": court.placed(calibration, calibration.size)}


def fit_court(name: str, clicks: dict, court_name: str) -> None:
    from volleyball_stats import court

    points = {k: [float(v[0]), float(v[1])] for k, v in clicks.items() if k in court.LANDMARKS}
    if len(points) < 4 or not NAME.fullmatch(court_name.strip()) or "/" in court_name:
        raise ValueError("clicks")
    folder = MATCHES / name
    files.write_text(folder / CLICKS, json.dumps(points, indent=2))
    slug = court.gym_name(court_name) or name
    command = ["volleyball_stats.court", "fit", str(folder / CLICKS), str(video_of(name)), "--court", slug, "--courts", str(COURTS), "--out", str(folder / COURT)]
    if (folder / BACKGROUND).exists():
        command += ["--background", str(folder / BACKGROUND)]
    found = lens_of(name)
    if found:
        command += ["--lens", str(found)]
    if jobs.is_running(OUTPUTS, name):
        raise jobs.Running(name)
    (folder / COURT).unlink(missing_ok=True)
    # Placed by hand, stored as its gym's view by the fit: no view to keep from a search before.
    (folder / "court_gym.json").unlink(missing_ok=True)
    (folder / GUESS).unlink(missing_ok=True)
    court.name_new(COURTS, slug, court_name)
    jobs.start(OUTPUTS, name, "court", [("court", command)], manual=True)


def start_backup(auto: bool = False) -> None:
    """Every match changed here sent, then what sits beside them kept in step (`sync push --all`): the Site tab's
    "Sauvegarder maintenant", or the list's timer (`auto`, left out of the tasks' pill: it runs every 10 minutes). One at
    a time: jobs.Running while one runs."""
    jobs.start(OUTPUTS, BACKUP, BACKUP, [(BACKUP, ["volleyball_stats.sync", "--outputs", str(OUTPUTS), "push", "--all"])], **({"auto": True} if auto else {}))


def conflicts(text: str) -> list[dict]:
    """The matches a backup's log `text` left to the owner's choice (`sync.CONFLICT`), while it waits: their name,
    title and teams, and the machine whose copy is newer."""
    told = {}
    for line in text.splitlines():
        if line.startswith(sync.CONFLICT):
            c = json.loads(line[len(sync.CONFLICT) :])
            told[c["match"]] = c
    # Kept or brought since (`sync.keep`, `sync.take`), its version moved on.
    waiting = (c for c in told.values() if (MATCHES / c["match"]).exists() and sync.local(MATCHES / c["match"])["version"] == c["version"] and sync.changed(MATCHES / c["match"]))
    return [{**named(c["match"]), "machine": c["machine"]} for c in waiting]


def named(name: str) -> dict:
    """A match as the Site tab names it: its folder's name, its page's title and teams."""
    review = MATCHES / name / "review"
    page = matches.listed(review) if (review / "data.js").exists() else {}
    return {"name": name, "title": page.get("title"), "teams": [t.get("name") for t in page["teams"]] if page.get("teams") else None}


def start_pull(apply: bool, open_match: str | None = None, let_go=lambda: None) -> dict:
    """The Site tab's "Tout récupérer": every match newer on the server, or not here, brought (`sync pull --all`). Those
    changed here first named (`changed`) for the owner to confirm, unless `apply`; `due`, how many come. The review of
    `open_match` is closed (`let_go`) before its files are replaced: opened again, it reads them."""
    jobs.refuse(OUTPUTS, PULL, PULL)
    found = sync.due(OUTPUTS)
    # A match imported or analysed here, that another machine sent.
    if any(jobs.is_running(OUTPUTS, name) for name, _ in found):
        raise jobs.Running(PULL)
    changed = [named(name) for name, mine in found if mine]
    if changed and not apply:
        return {"due": len(found), "changed": changed}
    if found:
        if open_match in [name for name, _ in found]:
            let_go()
        jobs.start(OUTPUTS, PULL, PULL, [(PULL, ["volleyball_stats.sync", "--outputs", str(OUTPUTS), "pull", "--all"])])
    return {"due": len(found), "changed": [], **server_state()}


def server_state() -> dict:
    """The "Site" tab: the server, whether this machine copies its matches by itself, how its last copies and check
    went, and the tab's jobs."""
    found = {j["id"]: j for j in jobs.state(OUTPUTS) if j["id"] in (HOSTING, BACKUP, VERIFY, PULL)}
    last = backup.state(OUTPUTS)
    found = {k: {**j, **told(j, time.time())} if j["running"] else j for k, j in found.items()}
    return {
        "server": server.read(OUTPUTS),
        "auto": sync.auto(OUTPUTS),
        "last": {k: last[k] for k in ("at", "error", "verified", "problems")},
        "matches": server.listed(OUTPUTS),
        "code": server.code_state(OUTPUTS),
        "hosting": found.get(HOSTING),
        "backup": found.get(BACKUP),
        "verify": found.get(VERIFY),
        "pull": found.get(PULL),
        "conflicts": conflicts(jobs.tail(jobs.folder(OUTPUTS) / f"{BACKUP}.log")) if found.get(BACKUP) and not found[BACKUP]["running"] else [],
        # The Netlify card shows only when the app offers it: never a loading card that then goes.
        "netlify": netlify.available(OUTPUTS),
    }


def export_state(listed: list[dict]) -> dict:
    """The export's dialog: the matches it can take (their pipeline ended, their files there), its job, and its last
    zip's size, time, matches and folder while no export runs."""
    job = jobs.one(OUTPUTS, EXPORT)
    job = {**job, **told(job, time.time())} if job and job["running"] else job
    zipped = OUTPUTS / matches.EXPORT
    done = zipped.exists() and not (job and (job["running"] or job.get("failed")))
    # The matches it holds, from the record of the job that made it.
    record = jobs.record_of(OUTPUTS, EXPORT)
    args = json.loads(record.read_text(encoding="utf-8"))["steps"][0]["args"] if job and record.exists() else None
    held = [Path(args[k + 1]).name for k, a in enumerate(args) if a == "--match"] if args else None
    folder = next((args[k + 1] for k, a in enumerate(args) if a == "--folder"), matches.EXPORT_FOLDER) if args else matches.EXPORT_FOLDER
    keys = ("name", "path", "date", "title", "teams")
    return {
        "matches": [{k: m.get(k) for k in keys} for m in listed if m.get("ready") and not m.get("missing")],
        "job": job,
        "file": {"size": zipped.stat().st_size, "at": zipped.stat().st_mtime, "matches": held, "folder": folder} if done else None,
    }


def language(body: dict) -> str:
    """The language the page is shown in, as its request says (`lang`): French when it says none."""
    lang = body.get("lang")
    return lang if isinstance(lang, str) and re.fullmatch(r"[a-z]{2}", lang) else "fr"


def export(names: list[str], listed: list[dict], folder: str | None = None) -> None:
    """Starts zipping the matches `names` of `listed` (matches.export) in `folder`, named in the page's language; LookupError
    for a match it cannot take, ValueError for a folder no plain name."""
    ready = {m["path"] for m in export_state(listed)["matches"]}
    if not names or any(n not in ready for n in names):
        raise LookupError(names)
    folder = folder or matches.EXPORT_FOLDER
    if not re.fullmatch(r"[\w-]+", folder):
        raise ValueError(folder)
    command = ["volleyball_stats.matches", "--export", str(OUTPUTS / matches.EXPORT), "--folder", folder]
    for name in names:
        command += ["--match", str(MATCHES / name)]
    jobs.start(OUTPUTS, EXPORT, EXPORT, [(EXPORT, command)])


def netlify_state() -> dict:
    """The Netlify card: the account and the matches (`netlify.state`), its job."""
    job = jobs.one(OUTPUTS, NETLIFY)
    return {**netlify.state(OUTPUTS), "job": {**job, **told(job, time.time())} if job and job["running"] else job}


def models_state() -> dict | None:
    return jobs.one(OUTPUTS, MODELS)


def update() -> None:
    """The code brought up to date (git pull, or GitHub's archive without git: `updates`), then the dependencies (uv
    sync); RuntimeError with git's or uv's reason."""
    if updates.git(git_check.ROOT):
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        pull = subprocess.run(["git", "-C", str(git_check.ROOT), "pull", "--ff-only", "--autostash"], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=120, encoding="utf-8", errors="replace")
        if pull.returncode:
            raise RuntimeError(((pull.stderr.strip() or pull.stdout.strip()).splitlines() or [f"git pull: exit {pull.returncode}"])[-1])
        # A change of this machine's that the new code also changed: git says done, the file left with both between
        # conflict markers. The new code's is put back, this machine's stays in git's stash.
        torn = subprocess.run(["git", "-C", str(git_check.ROOT), "diff", "--name-only", "--diff-filter=U"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.split()
        if torn:
            subprocess.run(["git", "-C", str(git_check.ROOT), "checkout", "HEAD", "--", *torn], capture_output=True, check=True)
            print(f"Update: this machine's changes to {', '.join(torn)} kept in git's stash, the new code's taken", file=sys.stderr, flush=True)
    else:
        updates.install(git_check.ROOT)
    tool = uv()
    if tool:
        # The libraries only: the code rewritten, uv would install the project again, and Windows refuses to replace the
        # `stats.exe` this server runs from (os error 32); `restart_command`'s `uv run`, or the next start, does it.
        unsynced = git_check.ROOT / updates.UNSYNCED
        unsynced.touch()
        sync = subprocess.run([tool, "sync", "--inexact", "--no-install-project", "--project", str(git_check.ROOT)], capture_output=True, text=True, timeout=1800, encoding="utf-8", errors="replace")
        if sync.returncode:
            raise RuntimeError((sync.stderr.strip().splitlines() or [f"uv sync: exit {sync.returncode}"])[-1])
        unsynced.unlink()


# Set while the automatic update runs (`auto_update`): nothing else starts meanwhile, the pages show it.
UPDATING = threading.Event()
AUTO_UPDATE_S = 3600.0


def auto_update(idle: Callable[[], bool], restart: Callable[[], None], every: float = AUTO_UPDATE_S) -> threading.Thread:
    """An install without git (the installers') brought up to date by itself, as "Mettre à jour" does, at the server's
    start and every `every` while it runs: only when nothing would be disturbed (`idle`: no job, no apply, no match's
    review open), then the server started again on it (`restart`) if it brought something: GitHub's feed and its archive
    each lag a while behind the branch, an update due bringing the same code again. A git checkout keeps the button: its
    owner pulls."""

    def here() -> tuple[str | None, bool]:
        """The code's commit, and whether its libraries wait."""
        return (updates.installed(git_check.ROOT) or {}).get("commit"), (git_check.ROOT / updates.UNSYNCED).exists()

    def run() -> None:
        while True:
            try:
                # idle() last, right before UPDATING: the feed's request takes seconds, a job could start meanwhile.
                if updates.installed(git_check.ROOT) and updates.behind(git_check.ROOT) and idle():
                    UPDATING.set()
                    before = here()
                    update()
                    if here() != before:
                        return restart()
            # Any failure (a download cut short, a broken zip): UPDATING left set would refuse every action until a restart.
            except Exception as error:
                print(f"Automatic update failed: {error!r}", flush=True)
            UPDATING.clear()
            time.sleep(every)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread


def learn_state(listed: list[dict]) -> dict:
    """The update (learn.update): the matches waiting for it and why (`review.due`), and its job."""
    job = jobs.one(OUTPUTS, LEARN)
    return {"due": [{"name": m["path"], "why": m["due"]} for m in listed if m.get("due")], "job": {**job, **told(job, time.time())} if job and job["running"] else job}


def learning() -> dict:
    """The Progrès tab: every update's scores on all the matches' answers with what it changed, what each training
    scored on a match no weights had seen, and the time each match's review took by tab."""
    from volleyball_stats import review, review_time, trainings

    return {"runs": review.pooled_runs(MATCHES), "trainings": trainings.history(OUTPUTS), "reviews": review_time.by_match(MATCHES)}


# A job ended this long ago still shows, for the pill on every page to tell how it ended.
RECENT_S = 120
MATCH_JOBS = ("import", "court", "pipeline")


def teams_of(name: str | None) -> list[str] | None:
    """The match's two teams' names, for a task's title."""
    try:
        return [team.get("name") for team in json.loads((MATCHES / str(name) / "teams.json").read_text(encoding="utf-8"))["teams"]]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def tasks(review: dict | None = None, match: str | None = None) -> list[dict]:
    """The app's background work, for the pill on every page: the review's run on `match` (`review`: `eta`'s with
    `running`, else how it failed) and the jobs, running or ended in the last RECENT_S."""
    now, found = time.time(), []
    if UPDATING.is_set():
        found.append({"id": "code", "kind": "code", "running": True})
    if review:
        step = review["steps"][review["done"]] if review["running"] else review.get("failed")
        found.append({"id": "review", "kind": "review", "match": match, "teams": teams_of(match), "step": step, "failed": bool(review.get("failed")), **{k: review.get(k) for k in ("running", "stage", "fraction", "part", "left", "elapsed", "late", "error")}})
    for job in jobs.state(OUTPUTS):
        # Stopped by the user: no failure to tell, the match's card says it (and offers to resume an analysis).
        if not job["running"] and (now - (job.get("ended") or 0) > RECENT_S or job.get("error") == "stopped"):
            continue
        item = {"id": job["id"], "kind": job["kind"], "running": job["running"], "step": job.get("step"), "fraction": job.get("progress"), "part": job.get("part"), "error": job.get("error"), "failed": bool(job.get("failed")), "auto": bool(job.get("auto")), "battery": bool(job.get("battery"))}
        if job["kind"] in MATCH_JOBS:
            item.update(match=job["id"], teams=teams_of(job["id"]) or [t.get("name") for t in job.get("teams") or []] or None)
        found.append({**item, **told(job, now)} if job["running"] else item)
    return found


# When this server started: the page closes the notifications it keeps on screen once it changes (`lib/sticky.ts`).
STARTED = time.time()


def state(listed: list[dict]) -> dict:
    return {"since": STARTED, "preparing": preparing(listed), "models": models_state(), "backup": server.warning(OUTPUTS), "learn": learn_state(listed), "first": first_steps.state(OUTPUTS, listed)}


def handle(
    method: str,
    path: str,
    query: str,
    body: dict,
    listed,
    busy=lambda: False,
    club_changed=lambda: None,
    open_match: str | None = None,
    let_go=lambda: None,
    review=lambda: None,
    naming=nullcontext,
    offered=lambda: None,
) -> tuple[bytes, str, int] | None:
    """The response to an /app/ request; None when `path` is not one. `listed` gives the review's list of the matches,
    `busy` whether the server is applying answers (no update then), `club_changed` is told the club changed, `open_match`
    the match whose review is open (it cannot be restored under it), `let_go` closes that review, `review` its run for the tasks (`tasks`), `naming` holds it while names change, `offered` gives the names it lists."""
    if not path.startswith("/app/"):
        return None
    reply = lambda data, status=200: (json.dumps(data, ensure_ascii=False).encode(), "application/json", status)  # noqa: E731
    route = path.removeprefix("/app/")
    try:
        if method == "GET":
            if route == "state":
                return reply(state(listed()))
            if route == "first":
                return reply(first_steps.state(OUTPUTS, listed()))
            if route == "reports":
                from volleyball_stats.review_questions import reports_left

                # The viewers' reports (`feedback.watch` fetches them) no review handled yet, by match.
                found = {match.name: keys for match in sorted(MATCHES.glob("*/")) if (keys := reports_left(match))}
                return reply([{"name": name, "keys": keys, "teams": teams_of(name)} for name, keys in found.items()])
            if route == "tasks":
                return reply(tasks(review(), open_match))
            if route == "doctor":
                return reply(doctor.closed(OUTPUTS, doctor.checks(DATA.parent)))
            if route == "log":
                return reply({"text": jobs.tail(LOG)})
            if route == "lens":
                return reply(lens_state())
            if route == "courts":
                from volleyball_stats import court

                return reply({"gyms": court.library(COURTS) if COURTS.is_dir() else []})
            if route == "courts/picture":
                found = gym_picture(parse_qs(query)["gym"][0])
                if not found:
                    return reply({"error": "missing"}, 404)
                return found.read_bytes(), "image/jpeg", 200
            if route == "board":
                return board(), "image/png", 200
            if route == "placement":
                return reply(placement_state())
            if route == "placement/image":
                from volleyball_stats import placement

                file = {"picture": placement.PICTURE, "background": placement.BACKGROUND}[parse_qs(query)["kind"][0]]
                image = OUTPUTS / placement.FOLDER / file
                if not image.is_file():
                    return reply({"error": "missing"}, 404)
                return image.read_bytes(), "image/png" if file.endswith(".png") else "image/jpeg", 200
            if route == "learning":
                return reply(learning())
            if route == "server":
                return reply(server_state())
            if route == "server/copies":
                return reply(server.copies(OUTPUTS))
            if route == "export":
                return reply(export_state(listed()))
            if route == "netlify":
                return reply(netlify_state())
            if route == "social":
                from volleyball_stats import social

                return reply(social.view(OUTPUTS))
            if route == "netlify/qr":
                url = netlify.account(OUTPUTS).get("url")
                if not url:
                    return reply({"error": "missing"}, 404)
                return netlify.qr(url), "image/png", 200
            if route == "export/file":
                if not (OUTPUTS / matches.EXPORT).exists():
                    return reply({"error": "missing"}, 404)
                return OUTPUTS / matches.EXPORT, "application/zip", 200
            if route == "sources":
                return reply(sources())
            if route == "picker":
                return reply({"available": picker() is not None})
            if route == "preview":
                return preview(query), "image/jpeg", 200
            if route == "video":
                return chapter_video(query), "video/mp4", 200
            if route == "club":
                return reply({"club": club_settings.read(), "themes": club_settings.themes(), "played": played_teams(), "net": last_net()})
            if route == "club/file":
                found = club_settings.file(parse_qs(query).get("path", [""])[0])
                if not found:
                    return reply({"error": "missing"}, 404)
                return found.read_bytes(), {".png": "image/png", ".webp": "image/webp"}.get(found.suffix.lower(), "image/jpeg"), 200
            if route == "teams":
                return reply(roster.state(OUTPUTS))
            if route == "teams/picture":
                q = parse_qs(query)
                found = roster.picture(OUTPUTS, q["file"][0], q.get("match", [None])[0])
                if not found:
                    return reply({"error": "missing"}, 404)
                return found.read_bytes(), {".png": "image/png", ".webp": "image/webp"}.get(found.suffix.lower(), "image/jpeg"), 200
            if route == "court/start":
                name = parse_qs(query)["match"][0]
                if "/" in name or ".." in name:
                    return reply({"error": "missing"}, 404)
                return reply(court_start(name))
            if route == "image":
                q = parse_qs(query)
                file, kind = IMAGES[q["kind"][0]]
                name = q["match"][0]
                image = MATCHES / name / file
                if "/" in name or ".." in name:
                    return reply({"error": "missing"}, 404)
                if file == BACKGROUND and not image.exists() and video_of(name).exists():
                    background(name)
                if not image.is_file():
                    return reply({"error": "missing"}, 404)
                return image.read_bytes(), kind, 200
            return None
        if UPDATING.is_set() and route not in ("alive", "leaving"):
            return reply({"error": "busy"}, 409)
        name = str(body.get("match", ""))
        if name and ("/" in name or ".." in name):
            raise ValueError(name)
        if route in ("alive", "leaving"):
            (presence.PAGES.seen if route == "alive" else presence.PAGES.left)(str(body["id"]))
            return reply({})
        if route == "doctor":
            doctor.close(OUTPUTS, str(body["id"]), str(body["status"]))
            return reply({})
        if route == "first":
            first_steps.mark(OUTPUTS, str(body.get("seen")), body.get("value", True) is not False)
            return reply(first_steps.state(OUTPUTS, listed()))
        if route == "mount":
            return reply({"path": str(mount(str(body["drive"])))})
        if route == "pick":
            return reply({"source": pick(str(body.get("what", "files")))})
        if route == "scan":
            return reply(scan(body["source"]))
        if route == "import":
            name, day, steps, total = import_steps(body)
            source = paths_of(body["source"])
            card = drive_of(source[0] if isinstance(source, list) else source)
            jobs.start(OUTPUTS, name, "import", steps, total=total, **({"card": card} if card else {}), teams=[{"name": t["name"].strip(), "colour": t.get("colour")} for t in body["teams"]], date=day)
            return reply({"match": name})
        if route == "court/auto":
            gym = gym_given(str(body["gym"])) if body.get("gym") else None
            jobs.start(OUTPUTS, name, "court", [court_auto(name, gym)], **({"gym": gym} if gym else {}))
            return reply({})
        if route in ("courts/rename", "courts/delete"):
            from volleyball_stats import court

            if not COURTS.is_dir():
                raise LookupError("courts")
            if route == "courts/rename":
                court.rename(COURTS, str(body["gym"]), str(body["name"]))
            else:
                court.forget(COURTS, str(body["gym"]))
            return reply({"gyms": court.library(COURTS)})
        if route == "lens/calibrate":
            calibrate_lens(body["source"], int(body.get("recording") or 1))
            return reply(lens_state())
        if route == "placement/test":
            test_placement(body["source"], int(body.get("recording") or 1))
            return reply(placement_state())
        if route == "placement/fit":
            fit_placement(body["clicks"], str(body["court"]))
            return reply(placement_state())
        if route == "court/fit":
            fit_court(name, body["clicks"], str(body["court"]))
            return reply({})
        if route in ("club", "club/theme"):
            # The match open is built again with it: not under its run, nor while an update makes that match again.
            if busy() or open_match and jobs.is_running(OUTPUTS, LEARN):
                return reply({"error": "busy"}, 409)
            if route == "club":
                club_settings.save(body)
            else:
                club_settings.use(str(body["id"]))
            club_changed()
            shortcut.refresh()
            return reply({"club": club_settings.read()})
        if route in ("teams/player", "teams/player/remove"):
            team, renamed = str(body["team"]), []
            with naming():
                if route == "teams/player":
                    renamed = roster.save_player(OUTPUTS, team, body.get("name"), body["to"], body.get("merge") is True)
                else:
                    roster.remove_player(OUTPUTS, team, str(body["name"]))
            # `here`: the match open shows a name changed.
            return reply({**roster.state(OUTPUTS), "roster": offered(), "here": open_match in renamed})
        if route == "server":
            server.save(OUTPUTS, body)
            return reply(server_state())
        if route == "server/test":
            server.test(OUTPUTS)
            return reply({})
        if route == "server/auto":
            if not isinstance(body.get("on"), bool):
                raise ValueError("on")
            sync.set_auto(OUTPUTS, body["on"])
            return reply(server_state())
        # Not under an apply: the open match's pages and answers are rewritten meanwhile, the upload, the export or the
        # bringing would take or leave them half old, half new.
        if route in ("server/host", "export", "netlify/publish", "server/pull") and busy():
            return reply({"error": "busy"}, 409)
        if route == "server/host":
            # The matches picked, else every match online; those not online yet with the first upload's choice. `code`: the
            # pages' code alone (`matches --code`).
            if body.get("code") is True:
                jobs.start(OUTPUTS, HOSTING, HOSTING, [(HOSTING, ["volleyball_stats.matches", "--all", str(MATCHES), "--code"])])
                return reply(server_state())
            listed_ = server.listed(OUTPUTS)
            picked = body.get("matches")
            if picked is not None and (not isinstance(picked, list) or not picked or not set(picked) <= {m["name"] for m in listed_}):
                raise ValueError("matches")
            first = [m["name"] for m in listed_ if m["new"] and m["name"] in (picked or [])]
            if first:
                jobs.refuse(OUTPUTS, HOSTING, HOSTING)
                if body.get("video") and not matches.password(OUTPUTS):
                    # The first match online with its video: the password chosen with it.
                    matches.set_password(OUTPUTS, body.get("password"))
                server.first_upload(OUTPUTS, first, body.get("video"))
            only = [arg for name in picked or [] for arg in ("--only", name)]
            # A first upload's films are made in the page's language.
            jobs.start(OUTPUTS, HOSTING, HOSTING, [(HOSTING, ["volleyball_stats.matches", "--all", str(MATCHES), *only, "--lang", language(body)])])
            return reply(server_state())
        if route.startswith("server/password"):
            if route == "server/password/get":
                # With its fingerprint: a page on the local network (plain http) has no crypto.subtle to make it.
                return reply({"password": matches.password(OUTPUTS), "key": matches.video_key(OUTPUTS)})
            if route != "server/password":
                return None
            # Not while an upload runs: it would put the former password back online.
            if jobs.is_running(OUTPUTS, HOSTING) or busy():
                return reply({"error": "running"}, 409)
            matches.set_password(OUTPUTS, body.get("password"))
            return reply(server_state())
        if route in ("social/on", "social/token", "social/revoke"):
            from volleyball_stats import social

            if route == "social/on":
                if not isinstance(body.get("on"), bool):
                    raise ValueError("on")
                # The posts are built from the site's folder, which an upload rewrites.
                if body["on"] and jobs.is_running(OUTPUTS, HOSTING):
                    raise jobs.Running(HOSTING)
                social.switch(OUTPUTS, body["on"])
            elif route == "social/token":
                # Shown once: only the server keeps the token's key.
                return reply({"link": social.create(OUTPUTS, body.get("name"), body.get("days")), **social.view(OUTPUTS)})
            else:
                social.revoke(OUTPUTS, body.get("id"))
            return reply(social.view(OUTPUTS))
        if route == "netlify/connect":
            return reply({"url": netlify.connect(OUTPUTS)})
        if route == "netlify/disconnect":
            if jobs.is_running(OUTPUTS, NETLIFY):
                raise jobs.Running(NETLIFY)
            netlify.disconnect(OUTPUTS)
            return reply(netlify_state())
        if route == "netlify/publish":
            names = body.get("matches")
            ready = {m.name for m, *_ in matches.ready(OUTPUTS)}
            # None: the pages' code alone (`netlify.publish`).
            if not isinstance(names, list) or not set(names) <= ready or not (names or netlify.published(OUTPUTS)["matches"]):
                raise ValueError("matches")
            jobs.start(OUTPUTS, NETLIFY, NETLIFY, [(NETLIFY, ["volleyball_stats.netlify", "--outputs", str(OUTPUTS), *map(str, names)])])
            return reply(netlify_state())
        if route == "export":
            export([str(n) for n in body["matches"]], listed(), body.get("folder") and str(body["folder"]))
            return reply(export_state(listed()))
        if route == "learn":
            # Not under an apply: the open match's review would write as its pipeline runs again.
            if busy():
                return reply({"error": "busy"}, 409)
            # From a match's review, that match only (the owner's rule); from the list, every match waiting.
            only = ["--only", open_match] if body.get("here") and open_match else []
            room_for(OUTPUTS, LEARN_ROOM)
            jobs.start(OUTPUTS, LEARN, LEARN, [(LEARN, ["volleyball_stats.learn", "--update", str(MATCHES), *only])])
            return reply(learn_state(listed()))
        if route == "server/delete":
            server.delete(OUTPUTS, str(body["day"]))
            return reply({})
        if route == "server/keep":
            return reply({"removes": server.keep(OUTPUTS, body["keep"], bool(body.get("apply")))})
        if route == "server/restore":
            server.restore(OUTPUTS, str(body["copy"]), str(body["what"]), open_match)
            return reply({})
        if route == "server/verify":
            jobs.start(OUTPUTS, VERIFY, VERIFY, [(VERIFY, ["volleyball_stats.sync", "--outputs", str(OUTPUTS), "verify"])])
            return reply(server_state())
        if route == "server/pull":
            return reply(start_pull(bool(body.get("apply")), open_match, let_go))
        if route == "server/backup":
            # One running already (the list's timer, unseen yet) does the same: the tab then shows it.
            if not jobs.is_running(OUTPUTS, BACKUP):
                start_backup()
            return reply(server_state())
        if route == "swap":
            swap(name)
            return reply({})
        if route == "run":
            refused = run_pipeline(name, bool(body.get("anyway")))
            return reply({"busy": refused} if refused else {}, 409 if refused else 200)
        if route == "stop":
            jobs.stop(OUTPUTS, str(body["id"]))
            return reply({})
        if route == "delete":
            delete(name)
            return reply({})
        if route == "models":
            jobs.start(OUTPUTS, MODELS, "models", [("models", ["volleyball_stats.doctor", "--models"])])
            return reply({})
        if route == "quit":
            if busy():
                return reply({"error": "busy"}, 409)
            return reply({})
        if route == "update":
            running = [j["id"] for j in jobs.state(OUTPUTS) if j["running"]]
            if running or busy():
                return reply({"error": "busy", "running": running}, 409)
            # Nothing else starts on half-replaced code (as `auto_update`); the restart that follows clears it.
            UPDATING.set()
            try:
                update()
            except BaseException:
                UPDATING.clear()
                raise
            return reply({})
    except jobs.Running:
        return reply({"error": "running"}, 409)
    except roster.Exists as error:
        return reply({"error": "exists", "name": str(error)}, 409)
    except FileExistsError as error:
        return reply({"error": "exists", "match": str(error)}, 409)
    except (RuntimeError, OSError) as error:
        return reply({"error": str(error) or type(error).__name__}, 409)
    except (LookupError, TypeError, ValueError, AttributeError) as error:
        return reply({"error": str(error) or type(error).__name__}, 400)
    except Exception as error:  # noqa: BLE001
        # A video ffprobe cannot read, a page build failing...: the page says it instead of waiting for good.
        traceback.print_exc()
        return reply({"error": str(error) or type(error).__name__}, 500)
    return None


def restart_after(args: list[str], lock=None) -> None:
    """Replaces this server by `restart_command`'s on `args` once the response on its way has left."""

    def replace() -> None:
        if lock:
            lock.acquire()
        # The lock first: a save it waited for has its answer still to send.
        time.sleep(0.2)
        command = restart_command(args)
        try:
            if procs.WINDOWS:
                # No exec there: the new server starts apart (out of `uv run`'s job, which ends with this process), this one
                # ends; the log keeps what it prints.
                procs.start_apart(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                os._exit(0)
            os.execv(command[0], command)
        except OSError as error:
            # This server goes on, its review and the app's actions free again.
            print(f"Could not start again: {error}", file=sys.stderr, flush=True)
            UPDATING.clear()
            if lock:
                lock.release()

    threading.Thread(target=replace, daemon=True).start()


def stop_after(lock=None) -> None:
    """Ends this server once the response on its way has left; its jobs go on. Not by SIGINT: one started in the
    background ignores it."""

    def stop() -> None:
        if lock:
            lock.acquire()
        # The lock first: a save it waited for has its answer still to send.
        time.sleep(0.2)
        os._exit(0)

    threading.Thread(target=stop, daemon=True).start()


def stop(port: int) -> int:
    """Asks the server on `port` to stop, refused while it applies answers; the exit status."""
    if not already_open(port):
        print("Not running.", flush=True)
        return 0
    request = urllib.request.Request(f"http://127.0.0.1:{port}/app/quit", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(request, timeout=5).close()
    except urllib.error.HTTPError as error:
        if error.code == 409:
            print("Answers are being applied: try again once done.", flush=True)
            return 1
        raise
    for _ in range(50):
        if not already_open(port):
            print("Stopped.", flush=True)
            return 0
        time.sleep(0.1)
    print("Still running.", flush=True)
    return 1


# Written when the installers brought uv (install.sh, install.ps1): the uninstall removes it too.
UV_OURS = Path.home() / ".local/share/volleyball-stats/uv-installed"


def uninstall(port: int, matches: bool) -> int:
    """What the installers put on this Mac or Linux removed (Windows' uninstaller runs install.ps1): the app stopped, its
    Mac app or menu entry, the launcher, ffmpeg, the code with its libraries and models, uv's cache (most of the room: a
    cache, emptied even when uv was there before), uv and its Pythons when the installers brought it, the matches if
    `matches`. Refused in a git checkout or while a job
    runs; the exit status."""
    root, home = git_check.ROOT, Path.home()
    fr = os.environ.get("LANG", "").startswith("fr")
    if procs.WINDOWS:
        print("Sous Windows : Paramètres › Applications." if fr else "On Windows: Settings › Apps.", flush=True)
        return 1
    if not updates.installed(root):
        print("Pas une installation des installateurs : rien de supprimé." if fr else "Not an installers' install: nothing removed.", flush=True)
        return 1
    running = [j["id"] for j in jobs.state(OUTPUTS) if j["running"]]
    if running:
        print(f"Arrêtez d'abord : {', '.join(running)}." if fr else f"Stop it first: {', '.join(running)}.", flush=True)
        return 1
    if stop(port):
        return 1
    gone = [shortcut.LAUNCHER, shortcut.MADE.parent, home / ".local/share/applications/volleyball-stats.desktop", home / "Library/Logs/Volleyball Stats.log", root / ".venv", root / "models"]
    gone += [app for app in (shortcut.APPLICATIONS / f"{shortcut.NAME}.app", home / "Applications" / f"{shortcut.NAME}.app") if shortcut.ours(app)]
    if matches:
        gone += [root / "outputs", root / "data"]
    tool, ours = uv(), UV_OURS.exists()
    if tool:
        for asked in [["cache", "dir"]] + ([["python", "dir"]] if ours else []):
            found = subprocess.run([tool, *asked], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()
            if Path(found).is_absolute():
                gone.append(Path(found))
        if ours:
            gone += [Path(tool), Path(tool).with_name("uvx")]
    updates.uninstall(root)
    for path in gone:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)
    if root.is_dir() and not any(root.iterdir()):
        root.rmdir()
    print("Volleyball Stats est désinstallé." if fr else "Volleyball Stats is uninstalled.", flush=True)
    return 0


def already_open(port: int) -> bool:
    """Whether the app already answers on `port`: a second start only opens the page."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/current", timeout=1) as response:
            return response.status == 200
    except urllib.error.HTTPError as error:
        # It runs, opening a match (`/current`).
        return error.code == 503
    except OSError:
        return False


def lowered() -> bool:
    """Whether this process runs below the normal priority: zsh lowers its background jobs' (bg_nice), and nothing
    without root brings it back, for the server nor its jobs."""
    return procs.priority() > 0


def parse(args: list[str]) -> tuple[str | None, list[str]]:
    """The command after `stats` (None: the app in its own window) and the rest, for the review."""
    args = list(args)
    command = args.pop(0) if args[:1] and args[0] in COMMANDS else None
    # ponytail: the flags the commands replaced, for the habits of then; drop them once forgotten.
    for flag, instead in (("--stop", "stop"), ("--no-browser", "server")):
        if flag in args:
            args.remove(flag)
            command = command or instead
    return command, args


def main() -> None:
    from volleyball_stats import review_server

    global opening
    args = sys.argv[1:]
    if args[:1] in (["-h"], ["--help"], ["help"]):
        print(__doc__.split("\n\n")[1], flush=True)
        return
    command, args = parse(args)
    os.chdir(git_check.ROOT)
    # The app tells whether the code is late (`/git`): the jobs it starts, `python -m` each, fetch nothing more.
    os.environ[git_check.CHECKED_ENV] = "1"
    club_settings.migrate()
    shortcut.update_launcher()
    port = int(args[args.index("--port") + 1]) if "--port" in args[:-1] else review_server.PORT
    if command == "stop":
        sys.exit(stop(port))
    if command == "uninstall":
        sys.exit(uninstall(port, "--matches" in args))
    opening = OPENING[command]
    mac = shortcut.mac_app() if opening == "window" else None
    if mac:
        # The Mac app starts the server, tied to it (--with-app), and shows its page.
        subprocess.run(["open", str(mac)], check=False)
        return
    if already_open(port):
        print(f"Already open: http://127.0.0.1:{port}/", flush=True)
        if opening:
            open_browser(f"http://127.0.0.1:{port}/")
        return
    if lowered():
        sys.exit(f"Started at a lowered priority (nice {procs.priority()}), which the jobs it starts would inherit: start it from "
                 "its shortcut, or not as a background job of zsh (`setopt no_bg_nice` first).")
    shortcut.refresh()
    sys.argv = [sys.argv[0], *args, *([] if opening else ["--no-browser"]), *(["--with-window"] if opening == "window" else [])]
    review_server.main()


if __name__ == "__main__":
    main()
