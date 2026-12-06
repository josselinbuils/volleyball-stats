"""The app's log: what its server prints (its errors' tracebacks) kept in a file as well, for the page to show it
(`/app/log`) when the app runs from its shortcut, with no terminal to read it in."""

import sys
import threading
import time
from pathlib import Path

# Beyond it, the log keeps only its last KEEP_BYTES (at the server's start and as it writes).
MAX_BYTES = 2_000_000
KEEP_BYTES = 500_000


def trimmed(path: Path) -> None:
    """`path` cut to its last KEEP_BYTES from a line's start when longer than MAX_BYTES."""
    if path.exists() and path.stat().st_size > MAX_BYTES:
        with open(path, "rb") as f:
            f.seek(-KEEP_BYTES, 2)
            kept = f.read()
        path.write_bytes(kept[kept.find(b"\n") + 1 :])


class File:
    """The log's file, shared by stdout's and stderr's Tee: each line stamped with its time, one write at a time."""

    def __init__(self, path: Path) -> None:
        self.path, self.lock, self.fresh = path, threading.Lock(), True
        self.file = open(path, "a", encoding="utf-8", errors="replace")

    def write(self, text: str) -> None:
        with self.lock:
            try:
                stamp = time.strftime("%H:%M:%S ")
                lines = text.splitlines(keepends=True)
                self.file.write("".join(stamp + line if self.fresh or k else line for k, line in enumerate(lines)))
                if lines:
                    self.fresh = lines[-1].endswith("\n")
                self.file.flush()
                if self.file.tell() > MAX_BYTES:
                    self.file.close()
                    trimmed(self.path)
                    self.file = open(self.path, "a", encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


class Tee:
    """A stream writing to `stream` and to the log's `file`."""

    def __init__(self, stream, file: File) -> None:
        self.stream, self.file = stream, file

    def write(self, text: str) -> int:
        self.file.write(text)
        if self.stream is None:
            return len(text)
        try:
            return self.stream.write(text)
        except (OSError, ValueError):
            # No terminal (the shortcut's headless start): the file holds it.
            return len(text)

    def flush(self) -> None:
        if self.stream is not None:
            try:
                self.stream.flush()
            except (OSError, ValueError):
                pass

    def __getattr__(self, name: str):
        return getattr(self.stream, name)


def start(path: Path) -> None:
    """Copies the server's output to `path` from now on, trimmed first when it grew too long.

    ponytail: only Python's own output; a command it runs writing to the terminal itself is not kept (the pipeline's
    jobs have their own logs, jobs.py)."""
    if isinstance(sys.stderr, Tee):
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        trimmed(path)
        file = File(path)
    except OSError:
        return
    file.file.write(f"\n--- {time.strftime('%Y-%m-%d')} ---\n")
    sys.stdout = Tee(sys.stdout, file)
    sys.stderr = Tee(sys.stderr, file)
