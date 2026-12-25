"""Files written whole: through a temporary file beside them that then takes their place, so a crash
or Ctrl+C mid-write leaves the previous file and a reader sees one or the other, never half.

A text (`write_text`: the answers, a match's settings) is on the disk before it takes the old one's place, so a power cut
leaves one of the two; the tables, made again when lost, are not waited for.
"""

import csv
import hashlib
import inspect
import json
import os
import threading
import time
import types
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

# Beside a match's outputs: what they were made from.
SOURCE = "source.json"
# The review's answers and their log (`review_answers`).
ANSWERS = "identity_answers.json"

# A video's extensions, as a camera writes them.
VIDEOS = (".mp4", ".mov", ".m4v")


def root(match: Path) -> Path:
    """The outputs folder of `match`, which sits in its matches/ folder."""
    return match.parent.parent


def under(folder: Path, rel: str) -> Path | None:
    """The file `rel` (a URL's path, unquoted) names inside `folder` (its links followed: a match's video is one); None
    for a path leaving it (absolute, a drive, `..`) or no file."""
    parts = [p for p in rel.replace("\\", "/").split("/") if p]
    if not parts or any(p in (".", "..") or ":" in p for p in parts):
        return None
    file = folder.joinpath(*parts)
    return file if file.is_file() else None


# How long Windows may hold a file a reader has open before it can be replaced (no reader holds one so long).
REPLACE_WAIT_S = 5.0


def replace(source: Path | str, target: Path | str) -> None:
    """`os.replace`, which Windows refuses while another process reads `target`: tried again a moment."""
    deadline = time.monotonic() + REPLACE_WAIT_S
    while True:
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if os.name != "nt" or time.monotonic() > deadline:
                raise
            time.sleep(0.05)


@contextmanager
def swapped(path: Path) -> Iterator[Path]:
    """The temporary file beside `path` to write, put in its place once the block ends, gone if it raises."""
    # One temporary file per process and thread: the review server writes from several threads.
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        yield temporary
        replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


@contextmanager
def replacing(path: Path, mode: str = "w", **kwargs) -> Iterator[IO]:
    """`path` opened for writing (`mode` and `kwargs` as `open`'s), in place once the block ends."""
    if "b" not in mode:
        kwargs.setdefault("encoding", "utf-8")
    with swapped(path) as temporary, open(temporary, mode, **kwargs) as f:
        yield f


@contextmanager
def alone(lock: Path) -> Iterator[None]:
    """The file `lock` held by one process or thread of this machine at a time, the others waiting; the system frees the
    one of a process that stopped. Asked again by the one holding it, it waits for good."""
    lock.parent.mkdir(parents=True, exist_ok=True)
    with open(lock, "a+b") as f:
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


def read_json(path: Path, default=None):
    """`path`'s JSON, `default` without the file."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_windows(path: Path) -> list[tuple[int, int]]:
    """The first and last frames of each row of `path` (rallies.csv, timeouts.csv)."""
    return [(int(r["start_frame"]), int(r["end_frame"])) for r in read_csv(path)]


def read_npz(path: Path) -> dict | None:
    """The arrays of the cache `path` (npz), None without it or when a full disk or a stop left it cut short: it is made
    again. Closed at once: Windows replaces no file still open."""
    import zipfile

    import numpy as np

    try:
        with np.load(path) as kept:
            return dict(kept)
    except (OSError, ValueError, EOFError, zipfile.BadZipFile):
        return None


def read_image(path: Path, flags: int | None = None):
    """The picture `path` as OpenCV's array (`flags` as `cv2.imread`'s), None when it is missing or unreadable. Never
    `cv2.imread`: on Windows it opens no path with an accent (a user named Hélène)."""
    import cv2
    import numpy as np

    data = path.read_bytes() if path.is_file() else b""
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR if flags is None else flags) if data else None


def write_image(path: Path, image, options: Iterable[int] = ()) -> None:
    """`image` (OpenCV's array) in `path`, in its suffix's format (`options` as `cv2.imwrite`'s, which `read_image` tells why
    to avoid)."""
    import cv2

    write_bytes(path, cv2.imencode(path.suffix, image, list(options))[1].tobytes())


def read_js(path: Path, default=None):
    """The value the page's script `path` sets (`window.X = …;`), `default` without the file."""
    if not path.exists():
        return default
    text = path.read_text(encoding="utf-8")
    return json.loads(text[text.index("=") + 1 :].strip().rstrip(";"))


def write_text(path: Path, text: str) -> None:
    with replacing(path) as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())


def write_changed(path: Path, text: str) -> None:
    """`write_text` but for the same text: rewritten unchanged, a file would look changed (`web.review_kept`, `sync.changed`)."""
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        write_text(path, text)


def write_secret(path: Path, text: str) -> None:
    """`text` written whole in `path`, which only this user may read (POSIX rights; on Windows, those of the user's folder)."""
    with swapped(path) as temporary, os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(text)


def read_secret(path: Path) -> str | None:
    """What `write_secret` wrote, None without it; its rights narrowed again first if a copy (a pull) widened them."""
    if not path.exists():
        return None
    if os.name == "posix" and path.stat().st_mode & 0o077:
        path.chmod(0o600)
    return path.read_text(encoding="utf-8")


def write_bytes(path: Path, data: bytes) -> None:
    with replacing(path, "wb") as f:
        f.write(data)


def fetched(path: Path, sha256: str, download: Callable[[Path], object]) -> None:
    """`path` downloaded by `download(to)` when missing, kept only with its bytes' SHA-256 `sha256`: a download cut or
    changed on the way raises OSError, nothing kept."""
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with swapped(path) as temporary:
        download(temporary)
        digest = hashlib.sha256()
        with open(temporary, "rb") as f:
            while chunk := f.read(1 << 20):
                digest.update(chunk)
        if digest.hexdigest() != sha256:
            raise OSError(f"{path.name}: the download is not the expected file")


def aliases(match: Path) -> list[str]:
    """The names `match` had before (rename.py), which viewers' reports and choices may still carry."""
    path = match / SOURCE
    return read_json(path, {}).get("aliases", [])


def write_source(match: Path, video: Path, court: Path, squad: tuple[int, int] | None = None) -> None:
    """What `match` was made from, in its SOURCE: the review opens it from that. Its paths with `/`, which every system reads (a
    match goes from one machine to another)."""
    given = {"video": Path(video).as_posix(), "court": Path(court).as_posix(), "squad": f"{squad[0]},{squad[1]}" if squad else None, "aliases": aliases(match)}
    write_changed(match / SOURCE, json.dumps(given, indent=1) + "\n")


def cache_stamp(video: Path | None, sources: Iterable[Path], extra: str = "") -> str:
    """What a result cut from `video` depends on: the video itself (size and date), the code making
    it (`sources`, any change counts), the locked dependencies and `extra`. A cache under another
    stamp is out of date."""
    digest = hashlib.sha256(extra.encode())
    if video is not None and video.exists():
        found = video.stat()
        digest.update(f"{found.st_size}:{found.st_mtime_ns}".encode())
    for path in [*sources, Path(__file__).parents[2] / "uv.lock"]:
        if path.exists():
            digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def code_text(*functions: Callable) -> str:
    """The source of `functions` and of this package's functions and classes they use, in turn, with
    the values of the constants they read: what a stamp needs to see them change, and nothing else
    of their modules. What they import inside their body counts only if given as well."""
    seen: set = set()
    parts: set[str] = set()

    def visit(function: Callable) -> None:
        if function in seen:
            return
        seen.add(function)
        parts.add(inspect.getsource(function))
        codes = [function.__code__]
        while codes:
            code = codes.pop()
            codes += [c for c in code.co_consts if isinstance(c, types.CodeType)]
            for name in code.co_names:
                value = function.__globals__.get(name)
                if isinstance(value, (bool, int, float, str, tuple, Path)):
                    parts.add(f"{name}={value}")
                elif inspect.isclass(value) and value.__module__.startswith("volleyball_stats"):
                    parts.add(inspect.getsource(value))
                elif inspect.isfunction(value) and value.__module__.startswith("volleyball_stats"):
                    visit(value)

    for function in functions:
        visit(function)
    return "\n".join(sorted(parts))
