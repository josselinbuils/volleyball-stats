"""The matches' folder changed (setup.exe run again): `outputs` and `data` of an app moved into it, the app reaching them
by links, so nothing else in the code knows of it.

Cut off at any point, run again it goes on: on another disk the copy is made beside its place, renamed once whole, and
the former files are removed last.

The standard library only, nothing of the package imported: install.ps1 runs this file alone.

    python relocate.py APP FOLDER [NEXT]    # APP's matches in FOLDER; NEXT, the folder the app moves to, linked to them
"""

import json
import os
import shutil
import stat
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

PARTS = ("outputs", "data")
# In a moved folder until its former one is gone: where it came from, what is left to remove.
MOVED = ".moved-from.json"
# Written each time in the copy: FAT and exFAT keep times to 2 s.
SAME_TIME_S = 2.0
CHUNK = 8 << 20
FRENCH = False


class Refused(Exception):
    """Said as it is to the user: nothing was changed."""


def say(french: str, english: str) -> str:
    return french if FRENCH else english


def is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def link(path: Path, target: Path) -> None:
    """`path` leading to `target`: a junction on Windows, which asks for no admin rights."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import _winapi

        try:
            _winapi.CreateJunction(str(target), str(path))
        except FileNotFoundError:
            # Its folder gone (a disk unplugged): only mklink makes one all the same.
            subprocess.run(f'cmd.exe /d /c mklink /J "{path}" "{target}"', check=True, capture_output=True)
    else:
        path.symlink_to(target, target_is_directory=True)


def real(path: Path) -> Path:
    return Path(os.path.realpath(path))


def same(one: Path, other: Path) -> bool:
    return os.path.normcase(real(one)) == os.path.normcase(real(other))


def back(here: Path, target: Path) -> bool:
    """Whether the matches come back into the app's own folder: their place there is the link itself."""
    return is_link(here) and os.path.normcase(here) == os.path.normcase(target)


def kept_link(here: Path) -> Path:
    return here.with_name(f"{here.name}.link")


def restore_link(here: Path) -> None:
    """The link set aside while its folder takes its place: back there, or gone once the folder is."""
    kept = kept_link(here)
    if is_link(kept):
        if here.exists():
            kept.unlink()
        else:
            os.rename(kept, here)


def filled(folder: Path) -> bool:
    return folder.is_dir() and any(folder.iterdir())


def holds_matches(outputs: Path, data: Path) -> bool:
    return any(outputs.glob("matches/*/source.json")) or any(p.is_file() for p in data.glob("matches/*/*"))


def note(folder: Path) -> dict:
    try:
        return json.loads((folder / MOVED).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def walk(folder: Path) -> Iterator[tuple[Path, list[str], list[str]]]:
    """Each folder under `folder`, its folders' names and those of its files and links. Never through a link: os.walk goes
    into Windows' junctions, and a file copied through the link's own copy is emptied, being the same one."""
    for at, folders, names in os.walk(folder):
        links = [n for n in folders if is_link(Path(at, n))]
        folders[:] = [n for n in folders if n not in links]
        yield Path(at), folders, [*names, *links]


def files(folder: Path) -> Iterator[tuple[Path, os.stat_result]]:
    for at, _, names in walk(folder):
        for name in names:
            yield at / name, (at / name).lstat()


def leads(path: Path) -> str:
    """Where the link `path` leads, without the prefix Windows gives it."""
    return os.readlink(path).removeprefix("\\\\?\\")


def held(path: Path, seen: os.stat_result, there: Path) -> bool:
    """Whether `there` is `path`'s copy: a link's leads to the same place (its own time is the copy's), a file's has its
    size and time."""
    if is_link(path):
        return is_link(there) and leads(there) == leads(path)
    try:
        found = there.lstat()
    except OSError:
        return False
    return found.st_size == seen.st_size and abs(found.st_mtime - seen.st_mtime) <= SAME_TIME_S


def to_copy(source: Path, target: Path) -> Iterator[tuple[Path, Path, os.stat_result]]:
    """The files of `source` that `target` does not hold yet."""
    for path, seen in files(source):
        there = target / path.relative_to(source)
        if not held(path, seen, there):
            yield path, there, seen


def same_disk(source: Path, target: Path) -> bool:
    there = target
    while not there.exists():
        there = there.parent
    return source.stat().st_dev == there.stat().st_dev


def partial(target: Path) -> Path:
    return target.with_name(f"{target.name}.moving")


def copy(source: Path, target: Path) -> None:
    """`source`'s files in `target`, those already there left; tells its share of the bytes."""
    todo = list(to_copy(source, target))
    total, done, told = sum(seen.st_size for _, _, seen in todo), 0, -1
    for at, folders, _ in walk(source):
        for name in folders:
            (target / (at / name).relative_to(source)).mkdir(parents=True, exist_ok=True)
    target.mkdir(parents=True, exist_ok=True)
    for path, there, _ in todo:
        if is_link(path):
            there.unlink(missing_ok=True)
            # A junction stays one, its folder gone too: a file's link asks Windows for admin rights.
            link(there, Path(leads(path))) if path.is_dir() or path.is_junction() else there.symlink_to(leads(path))
            continue
        with open(path, "rb") as read, open(there, "wb") as write:
            while chunk := read.read(CHUNK):
                write.write(chunk)
                done += len(chunk)
                share = 100 * done // total if total else 100
                if share != told:
                    told = share
                    print(f"\r  {share} % ({done / 1e9:.1f} / {total / 1e9:.1f} {say('Go', 'GB')}) ", end="", flush=True)
        # Last: a file cut off keeps another time, copied again.
        shutil.copystat(path, there)
    if told >= 0:
        print(flush=True)
    if next(to_copy(source, target), None):
        raise OSError(say(f"la copie de {source} est incomplète", f"the copy of {source} is incomplete"))


def remove(folder: Path) -> None:
    """A folder whose copy is whole: what Windows refuses to delete stays, said."""

    def writable(action, path, _error) -> None:
        try:
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
            action(path)
        except OSError:
            pass

    shutil.rmtree(folder, onexc=writable)
    if folder.exists():
        print(say(f"À supprimer vous-même : {folder}", f"Left for you to delete: {folder}"), flush=True)


def check(app: Path, folder: Path, following: Path | None) -> None:
    """Refused before anything moves: files of something else where the matches would go, no room for them."""
    matches = holds_matches(app / "outputs", app / "data")
    room: dict[int, int] = {}
    for part in PARTS:
        source, target = real(app / part), folder / part
        ahead = following / part if following else None
        if ahead and ahead.exists() and not same(ahead, target) and not same(ahead, source) and (filled(ahead) or is_link(ahead)):
            raise Refused(say(f"{ahead} existe déjà : choisissez un autre dossier pour l'application", f"{ahead} already exists: choose another folder for the app"))
        home = back(app / part, target)
        if not source.is_dir() or (same(source, target) and not home):
            continue
        if source in real(folder).parents or source == real(folder):
            raise Refused(say(f"{folder} est dans le dossier des matchs actuel : choisissez-en un autre", f"{folder} is inside the current matches folder: choose another"))
        if not home and filled(target) and note(target).get("from") != str(source) and (matches or not holds_matches(folder / "outputs", folder / "data")):
            raise Refused(say(f"{target} contient déjà des fichiers : choisissez un autre dossier pour les matchs", f"{target} already holds files: choose another folder for the matches"))
        if (home or not filled(target)) and not same_disk(source, folder):
            there = folder
            while not there.exists():
                there = there.parent
            room[there.stat().st_dev] = room.get(there.stat().st_dev, 0) + sum(seen.st_size for _, _, seen in to_copy(source, partial(target)))
            free = shutil.disk_usage(there).free
            # The margin: what the files' blocks and their folders take more than their bytes.
            if room[there.stat().st_dev] * 1.01 + (200 << 20) > free:
                need = f"{room[there.stat().st_dev] / 1e9:.0f}", f"{free / 1e9:.0f}"
                raise Refused(say(f"pas assez de place dans {folder} : {need[0]} Go à déplacer, {need[1]} Go libres", f"not enough room in {folder}: {need[0]} GB to move, {need[1]} GB free"))


def brought(config: dict, folder: Path | None = None) -> dict:
    """The values of publish.json's `config` naming by its whole path (another machine's or the app's former folder's, Windows'
    backslashes too) a file of data/matches/ not found there, or found in `folder` too, as found from the app's folder."""
    paths = {key: value.replace("\\", "/") for key, value in config.items() if isinstance(value, str)}
    inside = {key: "data/matches/" + path.split("/data/matches/", 1)[1] for key, path in paths.items() if "/data/matches/" in path}
    return {key: path for key, path in inside.items() if (folder and (folder / path).exists()) or not Path(config[key]).expanduser().exists()}


def relative_copies(folder: Path) -> None:
    """The videos' copies in publish.json, kept by their whole path, found from the app's folder instead: that of the app
    left still leads there until it goes. The file's time stays: the match would look changed here (`sync.changed`)."""
    for path in (folder / "outputs").glob("matches/*/publish.json"):
        config = json.loads(path.read_text(encoding="utf-8"))
        changed = brought(config, folder)
        if changed:
            seen = path.stat()
            path.write_text(json.dumps({**config, **changed}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            os.utime(path, ns=(seen.st_atime_ns, seen.st_mtime_ns))


def move_part(app: Path, part: str, folder: Path) -> None:
    here, target = app / part, folder / part
    source, linked = real(here), is_link(here)
    if not source.is_dir():
        # Never made, or cut off between two of the last steps below: moved already, only its name or its link is missing.
        if linked:
            here.unlink()
        if note(partial(target)) and not filled(target):
            if target.is_dir():
                target.rmdir()
            os.replace(partial(target), target)
        target.mkdir(parents=True, exist_ok=True)
        if not here.exists():
            link(here, target)
        return
    home = back(here, target)
    if same(source, target) and not home:
        return
    folder.mkdir(parents=True, exist_ok=True)
    resumed = not home and note(target).get("from") == str(source)
    if filled(target) and not resumed and not home:
        # No match here, some there (an earlier install's): those are used, what this app had set aside.
        aside = next(p for n in range(1, 1000) if not (p := source.with_name(f"{part}-{n}")).exists())
        if linked:
            here.unlink()
        os.rename(source, aside)
        link(here, target)
        return
    if not resumed and same_disk(source, folder):
        if home:
            os.rename(here, kept_link(here))
            try:
                os.rename(source, target)
            finally:
                restore_link(here)
            return
        if target.is_dir():
            target.rmdir()
        os.rename(source, target)
        if linked:
            here.unlink()
        link(here, target)
        return
    leaving = source if linked else app / f"{part}.moved"
    if resumed:
        copy(source, target)
    else:
        made = partial(target)
        copy(source, made)
        (made / MOVED).write_text(json.dumps({"from": str(source), "leaving": str(leaving)}), encoding="utf-8")
        if home:
            here.unlink()
        elif target.is_dir():
            target.rmdir()
        os.replace(made, target)
    if linked:
        if not home:
            here.unlink()
    else:
        os.rename(here, leaving)
    if not home:
        link(here, target)


def finish(folder: Path) -> None:
    """What was copied to another disk removed from its former one, its folder too once empty."""
    for part in PARTS:
        left = note(folder / part)
        if left:
            leaving = Path(left["leaving"])
            if leaving.is_dir() and not same(leaving, folder / part):
                remove(leaving)
            (folder / part / MOVED).unlink()


def move(app: Path, folder: Path, following: Path | None = None) -> None:
    app, folder = Path(os.path.abspath(app)), Path(os.path.abspath(folder))
    following = Path(os.path.abspath(following)) if following else None
    for part in PARTS:
        restore_link(app / part)
    check(app, folder, following)
    former = {real(app / part).parent for part in PARTS if is_link(app / part)} - {real(folder), real(app), *([real(following)] if following else [])}
    for part in PARTS:
        move_part(app, part, folder)
    finish(folder)
    relative_copies(folder)
    for one in former:
        if one.is_dir() and not any(one.iterdir()):
            one.rmdir()
    for part in PARTS if following else ():
        ahead, target = following / part, folder / part
        if os.path.normcase(ahead) != os.path.normcase(target) and not (ahead.exists() and same(ahead, target)):
            if is_link(ahead):
                ahead.unlink()
            elif ahead.exists():
                ahead.rmdir()
            link(ahead, target)


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__.split("\n\n")[-1])
    FRENCH = os.environ.get("VOLLEYBALL_STATS_LANG") == "fr"
    try:
        move(*map(Path, sys.argv[1:]))
    except PermissionError as error:
        sys.exit(say(f"Un fichier est utilisé : fermez ce qui l'ouvre. {error.filename}", f"A file is in use: close what opens it. {error.filename}"))
    except (Refused, OSError) as error:
        sys.exit(str(error)[:1].upper() + str(error)[1:])
