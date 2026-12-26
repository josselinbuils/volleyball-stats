"""The app's long work, one job per match: commands run one after the other in a process of their own, apart from the
server's, so that a job outlives the server switching matches or stopping. Each job is a record in `outputs/jobs/`
(`ID.json`) and its output (`ID.log`); the runner writes there how it ended.

    python -m volleyball_stats.jobs outputs/jobs/ID.json   # the runner, started by `start`
"""

import json
import os
import re
import subprocess
import sys
import threading
import time
import weakref
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from volleyball_stats import awake, files, procs

FOLDER = "jobs"
# A line of a command's output telling its progress (0-1) or its stage (match.STAGE).
PROGRESS, STAGE = "::progress ", "::stage "
# ffmpeg's -stats line: how far it went in the output.
FFMPEG_TIME = re.compile(r"time=(\d+):(\d{2}):(\d{2}(?:\.\d+)?)")
TAIL_BYTES = 64 << 10
# A job's id, a file name in FOLDER.
JOB_ID = re.compile(r"[\w.-]+")


# How often a job's Stages tell the share done.
TELL_EVERY_S = 1.0


def say(line: str) -> None:
    """A line told in one write: `tell_every`'s thread writes too, and two lines glued read as neither."""
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def share_of(line: str) -> float | None:
    """The share (0-1) a PROGRESS line tells, None for another line or one cut."""
    words = line.removeprefix(PROGRESS).split() if line.startswith(PROGRESS) else []
    return number(words[0]) if words else None


class Stages:
    """A command's stages told as it goes, for the app's job: `::stage KIND K/N` ("match 2/5": the second of five
    "match:NAME" stages of the `plan`, `::stage KIND` for one alone), then every TELL_EVERY_S the share done of the
    whole, of the stage (`part`) and the seconds left (`told`), `late` once they are unknown. Only counted work moves the
    share (the owner's rule): the stage running tells its own share (`share_of_stage`, `counter`), else it holds; the
    stages are weighted by their last duration on this machine kept in `path`, else their kind's in `took`, both per unit
    of `scale` (the video's seconds for the pipeline). `plan` may change as it goes: the share never goes back. Not `told`,
    it only keeps the durations; not `keep`, it keeps none (a run reusing what an earlier one computed, its quick stages no
    measure of the next full run's)."""

    def __init__(self, path: Path | None, plan: list[str], took: dict[str, float], told: bool = True, scale: float = 1.0, keep: bool = True):
        self.path, self.plan, self.told, self.scale, self.keep = path, plan, told, max(scale, 1e-9), keep
        try:
            self.took = {**took, **json.loads(path.read_text(encoding="utf-8"))} if path else dict(took)
        except (OSError, ValueError):
            self.took = dict(took)
        self.kept = dict(self.took)
        self.key, self.done, self.since, self.own, self.base, self.most = None, 0.0, time.time(), None, 0.0, 0.0
        self.stopped = threading.Event()
        if told:
            threading.Thread(target=tell_every, args=(weakref.ref(self), self.stopped), daemon=True).start()

    def expected(self, key: str) -> float:
        return self.scale * self.took.get(key, self.took.get(key.split(":")[0], 0.0))

    def part(self) -> float:
        """The share done of the stage running, as it counts it; 0 until it does: the bar holds."""
        return self.own or 0.0

    def share(self) -> float:
        """The share done of the whole; a plan grown since holds it where it was until its work catches up."""
        self.most = max(self.most, min(1.0, (self.done + self.part() * self.expected(self.key or "")) / max(sum(self.expected(k) for k in self.plan), 1.0)))
        return self.most

    def paced(self) -> float:
        """The share the stage running counted since it started (`resumed`: not what an earlier run did), 0 until enough
        to time it."""
        counted = (self.own or 0.0) - self.base
        return counted if counted > 0.01 else 0.0

    def late(self) -> bool:
        """Whether the stage running outlasts its last duration with nothing counted to time it: its time left unknown."""
        return not self.paced() and 0 < self.expected(self.key or "") * (1 - self.base) < time.time() - self.since

    def left(self) -> float:
        """Seconds left: the stage running's, from its own share's pace when it tells one, then the later stages'."""
        spent, expected, counted = time.time() - self.since, self.expected(self.key or ""), self.paced()
        here = spent * (1 - self.own) / counted if counted else max(0.0, expected * (1 - self.base) - spent) if self.own is None else expected * (1 - self.base)
        later = self.plan[self.plan.index(self.key) + 1 :] if self.key in self.plan else []
        return here + sum(self.expected(k) for k in later)

    def line(self) -> str:
        part = "" if self.own is None else f"{self.own:.3f}"
        return f"{PROGRESS}{self.share():.4f} part={part} left={self.left():.0f}{' late=1' if self.late() else ''}"

    def share_of_stage(self, share: float) -> None:
        """The stage running tells its own share done (0-1)."""
        self.own = min(1.0, max(0.0, share))

    def resumed(self, share: float) -> None:
        """The stage running starts again from a share an earlier run did (`resume`): its bar from there, its time left
        and the duration kept from this run's own pace."""
        self.base = min(0.99, max(0.0, share))
        self.share_of_stage(self.base)

    def counter(self, total: float) -> Callable[[float], None]:
        """A tick for the stage running to count its work with: each call adds that much done of `total`."""
        done = [0.0]

        def tick(n: float = 1.0) -> None:
            done[0] += n
            self.share_of_stage(done[0] / total if total > 0 else 1.0)

        return tick

    def start(self, key: str | None) -> None:
        """The stage `key` of the plan starts, the last one's duration kept; None: the command ends."""
        now = time.time()
        if self.key:
            # The share counts it as expected, never going back; the next run expects what it took (the weights of
            # this one stay as they were, else the share would jump).
            self.done += self.expected(self.key)
            self.kept[self.key] = (now - self.since) / self.scale / (1 - self.base)
            if self.path and self.keep:
                files.write_text(self.path, json.dumps(self.kept, indent=1) + "\n")
        self.key, self.since, self.own, self.base = key, now, None, 0.0
        if key is None:
            self.stopped.set()
        if key is None or not self.told:
            return
        kind = key.split(":")[0]
        alike = [k for k in self.plan if k.split(":")[0] == kind]
        say(f"{STAGE}{kind}{f' {alike.index(key) + 1}/{len(alike)}' if ':' in key and key in alike else ''}")
        say(self.line())


def tell_every(stages: weakref.ref, stopped: threading.Event) -> None:
    """The share of `stages` told every TELL_EVERY_S until they end, or are dropped without ending (their command failed):
    the thread holds them only weakly."""
    while not stopped.wait(TELL_EVERY_S):
        alive = stages()
        if alive is None:
            return
        if alive.key:
            say(alive.line())
        del alive


Share = Callable[[float], None]


def quiet(_: float) -> None:
    """A share told to nobody."""


def parts(tell: Share, weights: dict[str, float]) -> Callable[[str], Share]:
    """A step cut in parts of fixed `weights` (their share of its work, measured once), each counting its own share
    (0-1): `part(name)(share)` tells the step's share, the parts before it counted as done."""
    names, total = list(weights), sum(weights.values()) or 1.0

    def part(name: str) -> Share:
        before = sum(weights[n] for n in names[: names.index(name)])
        return lambda share: tell((before + weights[name] * min(1.0, max(0.0, share))) / total)

    return part


def every(count: int, tell: Share, step: int = 0) -> Callable[[int], None]:
    """For a loop over `count` items: `seen(k)` after the item k (0-based) tells k+1 / count, every `step` items (about
    a hundred times in all by default), and at the last one."""
    step = step or max(1, count // 100)

    def seen(k: int) -> None:
        if (k + 1) % step == 0 or k + 1 == count:
            tell((k + 1) / count)

    return seen


_told: list[str] = []


def tell(share: float) -> None:
    """A share told on stdout, for the process that started this one (`follow`); in a terminal (an installer's), a
    percentage written over the last."""
    if not sys.stdout.isatty():
        say(f"{PROGRESS}{share:.4f}")
        return
    percent = f"{share:.0%}"
    if _told[-1:] != [percent]:
        _told[:] = [percent]
        print(f"\r{percent}", end="\n" if share >= 1 else "", flush=True)


class Failed(subprocess.CalledProcessError):
    """A command that failed, said by its own last words (`error_of`) when it had any, not by its command line."""

    def __str__(self) -> str:
        return error_of(self.stderr or "") or super().__str__()


# How many of a command's last lines of errors are kept to say why it failed.
KEPT_LINES = 40


def follow(command: list[str], share: Share, stopped: threading.Event | None = None, **options) -> None:
    """Runs `command` (`options` as Popen's), its shares told (`tell`) passed to `share`, its other lines and its errors
    through; `Failed` when it fails, unless `stopped` was set, which ends it."""
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", bufsize=1, **options)
    assert process.stdout is not None and process.stderr is not None
    said: list[str] = []

    def errors() -> None:
        # Read apart, else a full pipe of errors would stop the command.
        for line in process.stderr:
            sys.stderr.write(line)
            said[:] = [*said[-KEPT_LINES + 1 :], line]

    def watch() -> None:
        while process.poll() is None:
            if stopped.wait(0.2):
                process.terminate()
                return

    reader = threading.Thread(target=errors, daemon=True)
    reader.start()
    if stopped is not None:
        threading.Thread(target=watch, daemon=True).start()
    for line in process.stdout:
        if not line.startswith(PROGRESS):
            sys.stdout.write(line)
        elif (done := share_of(line)) is not None:
            share(done)
    code = process.wait()
    reader.join()
    if code and not (stopped is not None and stopped.is_set()):
        raise Failed(code, command, stderr="".join(said))


def ffmpeg(command: list[str], seconds: float, share: Share) -> subprocess.CompletedProcess:
    """Runs ffmpeg's `command` (starting "ffmpeg"), its share done told from the time it wrote over the `seconds` of
    video it writes; returns how it ended, its errors kept, as `subprocess.run(capture_output=True, text=True)`."""
    process = subprocess.Popen([command[0], "-progress", "pipe:1", "-nostats", *command[1:]], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    errors: list[str] = []
    # Read apart, else a full pipe of errors would stop ffmpeg.
    reader = threading.Thread(target=lambda: errors.extend(process.stderr), daemon=True)
    reader.start()
    assert process.stdout is not None
    for line in process.stdout:
        key, _, value = line.strip().partition("=")
        if key == "out_time_us" and value.isdigit() and seconds > 0:
            share(min(1.0, int(value) / 1e6 / seconds))
    process.wait()
    reader.join()
    # Its last report comes before its end.
    if process.returncode == 0:
        share(1.0)
    return subprocess.CompletedProcess(command, process.returncode, "", "".join(errors))


class Running(RuntimeError):
    """The job asked for still runs, or one it never runs beside."""


def folder(outputs: Path) -> Path:
    return outputs / FOLDER


def record_of(outputs: Path, job_id: str) -> Path:
    """The record of the job `job_id`; ValueError for an id that is no file name of FOLDER."""
    if not JOB_ID.fullmatch(job_id) or job_id.strip(".") == "":
        raise ValueError(job_id)
    return folder(outputs) / f"{job_id}.json"


def is_running(outputs: Path, job_id: str) -> bool:
    record = record_of(outputs, job_id)
    return record.exists() and running(json.loads(record.read_text(encoding="utf-8")))


# A job asked twice at once (two of the app's requests) started once.
STARTING = threading.Lock()


# By kind, the jobs it never starts beside: the matches' files are rewritten by the update ("learn") and the bringing
# ("pull"), read whole by the uploads, the export and the copies. A match analysed is in no upload nor export yet.
APART = {
    "learn": ("pull", "hosting", "export", "netlify"),
    "pull": ("learn", "hosting", "export", "netlify", "backup"),
    "hosting": ("learn", "pull"),
    "export": ("learn", "pull"),
    "netlify": ("learn", "pull"),
    "backup": ("pull",),
    "pipeline": ("pull",),
}


def refuse(outputs: Path, job_id: str, kind: str) -> None:
    """Running when the job `job_id` still runs, or one its `kind` never starts beside (APART)."""
    for other in (job_id, *APART.get(kind, ())):
        if is_running(outputs, other):
            raise Running(other)


def start(outputs: Path, job_id: str, kind: str, steps: list[tuple[str, list[str]]], **extra) -> dict:
    """Starts the `steps` (name, command arguments after `python -m`) one after the other; Running when it cannot
    (`refuse`)."""
    record = record_of(outputs, job_id)
    record.parent.mkdir(parents=True, exist_ok=True)
    jobs = record.parent
    with STARTING:
        refuse(outputs, job_id, kind)
        job = {"id": job_id, "kind": kind, "steps": [{"name": n, "args": a} for n, a in steps], "started": time.time(), **extra}
        files.write_text(record, json.dumps(job, indent=1))
    log = open(jobs / f"{job_id}.log", "w", encoding="utf-8")
    try:
        # UTF-8 on every system (Windows' default is its code page) for its output, the log, and the files it writes.
        process = procs.start_apart(
            [sys.executable, "-m", "volleyball_stats.jobs", str(record)],
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1"},
        )
    except OSError:
        update(record, ended=time.time(), failed=steps[0][0] if steps else None)
        raise
    finally:
        log.close()
    job.update(pid=process.pid, pidStarted=started_at(process.pid), pidKey=process_key(process.pid))
    update(record, pid=job["pid"], pidStarted=job["pidStarted"], pidKey=job["pidKey"])
    return job


# The runner's threads write its record in turn (the battery's watch beside the steps).
WRITING = threading.Lock()


def update(record: Path, **fields) -> None:
    with WRITING:
        job = json.loads(record.read_text(encoding="utf-8"))
        job.update(fields)
        files.write_text(record, json.dumps(job, indent=1))


# `ps` tells a process's start from the clock at boot plus its age: a clock set again (WSL2 after a sleep or a resync,
# 9 s on 13 Nov) moves it. Starts this close are one process; a number reused after a restart starts much later.
START_SLACK_S = 300
LSTART = "%a %b %d %H:%M:%S %Y"


def started_at(pid: int) -> str | None:
    """When the process `pid` started, as `ps` tells it: another process given the same number later starts later."""
    return procs.started(pid)


def process_key(pid: int) -> str | None:
    """Where the system tells it (Linux, WSL2, Windows), the process `pid` exactly; None elsewhere (macOS: `started_at`
    only)."""
    return procs.key(pid)


def same_start(now: str | None, since: str) -> bool:
    """Whether two of `ps`'s start times are one process's, the clock set again in between (START_SLACK_S)."""
    if now is None:
        return False
    try:
        return abs((datetime.strptime(" ".join(now.split()), LSTART) - datetime.strptime(" ".join(since.split()), LSTART)).total_seconds()) <= START_SLACK_S
    except ValueError:
        return now == since


def alive(pid: int | None, since: str | None = None, key: str | None = None) -> bool:
    """Whether the process `pid` runs, and is the one started at `since` (`ps`'s time) or known as `key`
    (`process_key`) when given: a restart reuses numbers."""
    if not pid or not procs.exists(pid) or procs.ended_child(pid):
        return False
    if key:
        # Not told: another user's, given the number since. Ours tell theirs.
        return process_key(pid) == key
    return since is None or same_start(started_at(pid), since)


def running(job: dict) -> bool:
    if "ended" in job:
        return False
    # Its runner starting: its number not written yet (`start`).
    if "pid" not in job:
        return time.time() - job.get("started", 0) < PID_WAIT_S
    return alive(job.get("pid"), job.get("pidStarted"), job.get("pidKey"))


def tail(path: Path) -> str:
    """The end of a log, each line as it last showed (ffmpeg rewrites its own with \\r; Windows ends lines with \\r\\n)."""
    if not path.exists():
        return ""
    with open(path, "rb") as f:
        f.seek(max(0, path.stat().st_size - TAIL_BYTES))
        text = f.read().decode(errors="replace").replace("\r\n", "\n")
    return "\n".join(line.rsplit("\r", 1)[-1] for line in text.split("\n"))


# What a share's line tells beside it (`Stages.line`), as `told` names each.
TOLD = {"part": "part", "left": "toldLeft", "late": "late"}


def number(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def told(text: str, total_s: float | None = None) -> dict:
    """What a log last tells: the share done (`progress`, 0-1), the stage, the stage's own share (`part`), the seconds
    left (`toldLeft`) and that they are unknown (`late`) when it tells them (`Stages`); ffmpeg's time over `total_s` for a
    copy that tells none."""
    found: dict = {"progress": None, "stage": None}
    for line in text.split("\n"):
        if line.startswith(PROGRESS):
            # A line cut or written over (the tail's first, a job killed) tells nothing.
            if (share := share_of(line)) is None:
                continue
            found = {"stage": found["stage"], "progress": share}
            for item in line.removeprefix(PROGRESS).split()[1:]:
                key, _, value = item.partition("=")
                if key in TOLD and (read := number(value)) is not None:
                    found[TOLD[key]] = read
        elif line.startswith(STAGE):
            found = {"stage": line.removeprefix(STAGE).strip(), "progress": None}
    if total_s and found["progress"] is None:
        times = FFMPEG_TIME.findall(text.replace("\r", "\n"))
        if times:
            h, m, s = times[-1]
            found["progress"] = min(1.0, (int(h) * 3600 + int(m) * 60 + float(s)) / total_s)
    return found


def error_of(text: str) -> str | None:
    """The line saying why a command failed: its last one."""
    lines = [line.strip() for line in text.split("\n") if line.strip() and not line.startswith(("::", "frame=", "size="))]
    return lines[-1] if lines else None


# A disk with less than this left is the likely cause of a job that ended without a word.
FULL_BYTES = 5e9
# A full disk's words: POSIX's ENOSPC, Windows' own.
FULL = re.compile(r"No space left on device|Errno 28|not enough space on the disk", re.I)
# The graphics card's memory full: torch's words on CUDA and on a Mac's GPU (MPS).
GPU_FULL = re.compile(r"OutOfMemoryError|CUDA out of memory|CUDA error: out of memory|MPS backend out of memory")


def why(outputs: Path, job: dict, text: str) -> dict:
    """Why a job failed or was interrupted, when it can be told: `why` "disk" (and the Windows `drive` that filled,
    `doctor.room`), "gpu" (the graphics card's memory full), "restart" (the system started again since its step did) or "closed" (its process ended without a
    word: killed, or out of memory)."""
    from volleyball_stats import doctor

    if FULL.search(text):
        return {"why": "disk", "drive": doctor.room(outputs)[1]}
    if GPU_FULL.search(text):
        return {"why": "gpu"}
    # Killed by the system, the memory full, its runner left to say so.
    if job.get("code") == -9:
        return {"why": "closed"}
    if job.get("error") != "interrupted":
        return {}
    free, drive = doctor.room(outputs)
    if free < FULL_BYTES:
        return {"why": "disk", "drive": drive}
    boot = procs.boot_time()
    return {"why": "restart" if boot and boot > job.get("stepStarted", job.get("started", 0)) else "closed"}


def one(outputs: Path, job_id: str) -> dict | None:
    """The job `job_id` as `state` tells it, None when it never ran."""
    return next(iter(read(outputs, [record_of(outputs, job_id)])), None)


def state(outputs: Path) -> list[dict]:
    """Every job as the app shows it: running, done or failed (with its step and error, and `why`), its progress and
    stage."""
    return read(outputs, sorted(folder(outputs).glob("*.json")))


def read(outputs: Path, records: list[Path]) -> list[dict]:
    found = []
    for record in records:
        try:
            job = json.loads(record.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        log = record.with_suffix(".log")
        text = tail(log)
        job["running"] = running(job)
        if not job["running"] and "ended" not in job:
            # Its runner may have ended since the record was read, its last words then in it.
            try:
                job = {**json.loads(record.read_text(encoding="utf-8")), "running": False}
            except (OSError, ValueError):
                continue
        if not job["running"] and "ended" not in job:
            # When it last wrote is when it ended.
            job.update(ended=log.stat().st_mtime if log.exists() else job.get("started"), failed=job.get("step"), error="interrupted")
            # Kept once told: the disk freed or the system started again since, the cause would change. Not before
            # its runner is known (`start` writes it just after the record).
            if job.get("pid"):
                job.update(why(outputs, job, text))
                try:
                    update(record, **{k: job[k] for k in ("ended", "failed", "error", "why", "drive") if k in job})
                except OSError as error:
                    # A full disk: told all the same, kept once there is room.
                    print(f"{record.name}: {error}", flush=True)
        if job["running"]:
            job.update(told(text, job.get("total") if job.get("step") == job["steps"][0]["name"] else None))
        elif job.get("failed") and not job.get("error"):
            job["error"] = error_of(text)
            job.update(why(outputs, job, text))
        job.pop("steps")
        found.append(job)
    return found


def stop(outputs: Path, job_id: str) -> None:
    """Stops a running job and the commands it started."""
    record = record_of(outputs, job_id)
    job = json.loads(record.read_text(encoding="utf-8"))
    if running(job):
        procs.stop_tree(job["pid"])
        update(record, ended=time.time(), failed=job.get("step"), error="stopped")


def forget(outputs: Path, job_id: str) -> None:
    record = record_of(outputs, job_id)
    for path in (record, record.with_suffix(".log")):
        path.unlink(missing_ok=True)


# How long a runner waits for `start` to write its number in the record.
PID_WAIT_S = 30.0


def run(record: Path) -> None:
    """The runner: each step in turn, stopping at the first that fails, the machine kept awake (`battery` told)."""
    # Its first write after `start`'s, which writes the runner's number: written together, one was lost (another process's
    # write in between), a job without its number then seen ended as it ran.
    waited = time.monotonic() + PID_WAIT_S
    while "pid" not in json.loads(record.read_text(encoding="utf-8")) and time.monotonic() < waited:
        time.sleep(0.05)
    job = json.loads(record.read_text(encoding="utf-8"))
    with awake.held(lambda on: update(record, battery=on)):
        for step in job["steps"]:
            update(record, step=step["name"], stepStarted=time.time())
            code = subprocess.run([sys.executable, "-m", *step["args"]], stdin=subprocess.DEVNULL).returncode
            if code:
                update(record, ended=time.time(), failed=step["name"], code=code)
                return
    update(record, ended=time.time(), step=None)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
