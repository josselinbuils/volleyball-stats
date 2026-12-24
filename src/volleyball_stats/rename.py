"""Rename a match, everywhere on this machine and in its backups: by default to the name its date and teams give, its hosted page's.

    uv run python -m volleyball_stats.rename outputs/matches/MATCH [NEW_NAME]

data/matches/NEW/NEW.mp4 with the match's other video files, outputs/matches/NEW/ with its own court; the old name stays an alias (files.SOURCE) so
that the viewers' reports and choices made under it still count. The hosted page follows on its next upload (matches.host), with a
redirect from its old address (matches.build).
"""

import argparse
import json
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

from volleyball_stats import backup, files, gesture, matches, play_training, trainings, video_copies

ROSTER = "roster.json"
PORT = 8765


def target_name(match: Path) -> str | None:
    """The name teams.json gives `match`; None while a date or a team's name is missing."""
    path = match / "teams.json"
    saved = files.read_json(path, {})
    if not saved.get("date") or not all(t.get("name") for t in saved.get("teams") or [{}]):
        return None
    return matches.address({"date": saved["date"], "name": "", "teams": saved["teams"]}) or None


def moved(path: Path, folder: Path, name: str | None = None) -> Path:
    """`path` moved into `folder`, under `name` if given."""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / (name or path.name)
    path.rename(target)
    return target


def rename_match(match: Path, new: str, data: Path | None = None) -> Path:
    """Moves the files of `match` under the name `new` and returns its new folder. ValueError, with nothing moved, if it cannot."""
    old, outputs = match.name, match.parent
    source = match / files.SOURCE
    if not source.exists() or not (match / "report.md").exists():
        raise ValueError(f"{match}: its pipeline has not ended")
    given = json.loads(source.read_text(encoding="utf-8"))
    video, court = Path(given["video"]), Path(given["court"])
    # Where its video is: in its own folder, or still directly in the data folder.
    data = data or (video.parent.parent if video.parent.name == old else video.parent)
    folder, target = data / new, outputs / new
    if new == old:
        raise ValueError(f"{match} is already named {new}")
    if not video.exists() or not court.exists():
        raise ValueError(f"{video} or {court} is missing")
    if target.exists() or folder.exists():
        raise ValueError(f"{target} or {folder} already exists")
    publish = match / matches.PUBLISH
    config = files.read_json(publish, {})
    copies = [key for key in (*video_copies.COPIES, *video_copies.FORMER) if config.get(key)]
    missing = [config[key] for key in copies if not Path(config[key]).expanduser().exists()]
    if missing:
        raise ValueError(f"{', '.join(missing)} missing")

    home = (data / old).resolve()
    own = files.root(match) / "court"
    # First: a file of it still open (Windows) refuses it here, before anything else moved.
    match.rename(target)
    try:
        # Its folder holds what belongs to the match; else its video files are found by name.
        if video.resolve().parent == home:
            (data / old).rename(folder)
            video = folder / video.name
        else:
            moved(video, folder)
            video = folder / video.name
            for other in sorted(data.glob(f"{old}_*")):
                moved(other, folder)
        video = video.rename(folder / f"{new}{video.suffix}")
    except OSError:
        target.rename(match)
        raise
    for key in copies:
        path = Path(config[key]).expanduser().resolve()
        if not path.exists():  # moved with its folder or the video's files
            path = folder / (path.relative_to(home) if path.is_relative_to(home) else path.name)
        if path.parent.resolve() != (folder / video_copies.FOLDER).resolve():
            path = moved(path, folder / video_copies.FOLDER)
        config[key] = str(path.resolve())
    # A court of its own goes with it; a gym's, in the library, stays for the next matches.
    if court.resolve().parent == (outputs / old).resolve():
        court = target / court.name
    elif court.resolve().parent == own.resolve() and court.stem == old:
        court = moved(court, target, "court.json")
    for other in sorted(p for p in own.glob(f"{old}*") if p.stem == old or p.stem.startswith(f"{old}_")):
        moved(other, target, "court.jpg" if other.suffix == ".jpg" and other.stem == old else None)
    if config:
        files.write_text(target / matches.PUBLISH, json.dumps(config, indent=2, ensure_ascii=False) + "\n")
    given["aliases"] = sorted({*given.get("aliases", []), old} - {new})
    files.write_text(target / files.SOURCE, json.dumps({**given, "video": video.as_posix(), "court": Path(court).as_posix()}, indent=1) + "\n")
    roster = files.root(target) / ROSTER
    if roster.exists():
        saved = json.loads(roster.read_text(encoding="utf-8"))
        for player in saved["players"]:
            if old in player.get("vectors", {}):
                player["vectors"][new] = player["vectors"].pop(old)
            if old in player.get("removed", []):
                # Where the app's "Équipes" took them out.
                player["removed"] = [new if m == old else m for m in player["removed"]]
        files.write_text(roster, json.dumps(saved, ensure_ascii=False) + "\n")
    # The learned attribution's caches (benchmarks/attribution/ranker.py): the poses, about a second a touch to recompute, and the ball's widths.
    for kept in ("wrists", "widths"):
        cache = files.root(target) / "benchmarks" / "ranker" / f"{old}_{kept}.json"
        if cache.exists():
            cache.rename(cache.with_name(f"{new}_{kept}.json"))
    trainings.rename(files.root(target), old, new)
    # The gesture model's clips, by match (`gesture.CACHE`): minutes to cut again.
    clips = files.root(target) / gesture.CACHE / old
    if clips.exists() and not clips.with_name(new).exists():
        clips.rename(clips.with_name(new))
    # The play model's frames (`play_training.CACHE`), 10-15 GB a match: still the video's, which keeps its size and time.
    for suffix in (".u8", ".json"):
        frames = files.root(target) / play_training.CACHE / f"{old}{suffix}"
        if frames.exists() and not frames.with_name(f"{new}{suffix}").exists():
            frames.rename(frames.with_name(f"{new}{suffix}"))
    shutil.rmtree(outputs / ".review_matches", ignore_errors=True)
    return target


def reviewing(name: str) -> bool:
    """Whether the review on this machine has the match `name` open."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/current", timeout=2) as response:
            return json.load(response).get("name") == name
    except (OSError, urllib.error.URLError, ValueError):
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Rename a match, by default to the name its date and teams give.")
    parser.add_argument("match", type=Path)
    parser.add_argument("new", nargs="?", help="Default: its date and teams")
    parser.add_argument("--from-review", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    new = args.new or target_name(args.match)
    if not new:
        parser.error(f"{args.match}: no date or a team without a name in teams.json")
    if not args.from_review and reviewing(args.match.name):
        parser.error(f"The review has {args.match.name} open: change it from there, or stop the review")
    try:
        target = rename_match(args.match, new)
    except ValueError as error:
        parser.error(str(error))
    print(target)
    try:
        backup.rename_copies(target, args.match.name)
    except Exception as error:  # noqa: BLE001
        print(f"The backups keep the old name: {error}", file=sys.stderr)


if __name__ == "__main__":
    main()
