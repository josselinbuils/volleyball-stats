"""What this machine needs to process a match, checked for the app: tools, graphics card, memory, disk, models and the
code's version. Each check gives an `id`, a `status` (ok, warn, error) and the values its text shows.

    python -m volleyball_stats.doctor            # the checks, in the terminal
    python -m volleyball_stats.doctor --models   # downloads the models missing
"""

import argparse
import functools
import json
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

from volleyball_stats import files, git_check, procs

# A 2-hour match: about 6.3 GB of RAM at its peak (docs/setup.md); its 4K video off the camera's card about 60 GB.
RAM_GB, WARN_RAM_GB = 12, 16
MATCH_S, MATCH_GB = 7200, 60
MODELS = Path("models")
# Where Windows lists WSL's systems, each with its folder (`BasePath`, holding its disk: ext4.vhdx).
LXSS = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Lxss"


def system() -> str:
    """"mac", "windows", "wsl" or "linux"."""
    if platform.system() == "Darwin":
        return "mac"
    if platform.system() == "Windows":
        return "windows"
    try:
        return "wsl" if "microsoft" in Path("/proc/version").read_text(encoding="utf-8").lower() else "linux"
    except OSError:
        return "linux"


# winget's names of the tools.
WINGET = {"ffmpeg": "Gyan.FFmpeg", "git": "Git.Git"}


def install_command(packages: list[str]) -> str:
    kind = system()
    if kind == "windows":
        return "; ".join(f"winget install --scope user {WINGET[p]}" for p in packages)
    return f"brew install {' '.join(packages)}" if kind == "mac" else f"sudo apt install -y {' '.join(packages)}"


def tools() -> dict:
    """ffmpeg, and git in a git checkout (an install without it updates from GitHub's archive). An ffmpeg the app
    installs (`tools.wanted`) comes with the models' download, no command; another version than its own is a warning
    (`wanted`: the version it brings)."""
    from volleyball_stats import tools as fetched

    # Fetched since this process started (the models' download).
    fetched.add_to_path()
    needed = ("ffmpeg", "ffprobe", "git") if (git_check.ROOT / ".git").exists() else ("ffmpeg", "ffprobe")
    missing = [t for t in needed if not shutil.which(t)]
    fetch = fetched.wanted()
    packages = sorted({"git" if t == "git" else "ffmpeg" for t in missing if t == "git" or not fetch})
    return {
        "id": "tools",
        "status": "error" if missing else "warn" if fetch else "ok",
        "wanted": fetched.VERSION,
        "missing": missing,
        "fetch": fetch,
        "version": None if "ffmpeg" in missing else fetched.version(),
        "command": install_command(packages) if packages else None,
    }


def gpu() -> dict:
    """The device the models run on; on Linux, an NVIDIA card torch cannot use names its driver."""
    try:
        import torch
    except ImportError as error:
        return {"id": "gpu", "status": "error", "kind": "torch", "detail": str(error)}
    if torch.cuda.is_available():
        return {"id": "gpu", "status": "ok", "kind": "cuda", "name": torch.cuda.get_device_name()}
    if torch.backends.mps.is_available():
        chip = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()
        return {"id": "gpu", "status": "ok", "kind": "mps", "name": chip or "Apple"}
    smi = shutil.which("nvidia-smi") or ("/usr/lib/wsl/lib/nvidia-smi" if Path("/usr/lib/wsl/lib/nvidia-smi").exists() else None)
    if smi:
        return {"id": "gpu", "status": "error", "kind": "driver", "name": None}
    return {"id": "gpu", "status": "warn", "kind": "cpu", "name": None}


def memory() -> dict:
    found = procs.total_memory()
    if found is None:
        return {"id": "memory", "status": "ok", "gb": None}
    # In GiB, as memory is sold: 8 GiB are 8.6 GB. Rounded before the thresholds, as shown: the kernel keeps a share,
    # so WSL given 16 GB (or a 16 GB PC) sees 15.6.
    total = round(found / 2**30)
    status = "error" if total < RAM_GB else "warn" if total < WARN_RAM_GB else "ok"
    return {"id": "memory", "status": status, "gb": total, "wsl": system() == "wsl"}


@functools.cache
def host_drive() -> Path | None:
    """Under WSL2, the Windows drive holding this system's disk (its ext4.vhdx) as WSL mounts it; None elsewhere or when
    it cannot be told. That disk grows on the drive: Linux's free space is not all there is (C: full on 4 Dec, 586 GB
    of vhdx on it, froze WSL in the middle of an import)."""
    name = os.environ.get("WSL_DISTRO_NAME")
    if system() != "wsl" or not name:
        return None
    try:
        text = subprocess.run(["reg.exe", "query", LXSS, "/s"], capture_output=True, timeout=10, text=True, encoding="utf-8", errors="replace").stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for block in text.split("HKEY_"):
        if re.search(rf"^\s*DistributionName\s+REG_SZ\s+{re.escape(name)}\s*$", block, re.M):
            found = re.search(r"BasePath\s+REG_SZ\s+(?:\\\\\?\\)?([A-Za-z]):", block)
            drive = Path(f"/mnt/{found[1].lower()}") if found else None
            return drive if drive and drive.is_dir() else None
    return None


def room(path: Path) -> tuple[int, str | None]:
    """The bytes that can still be written in `path`, and the Windows drive ("C:") when that is what limits them: under
    WSL2 a folder of Linux's own fills its disk, which grows on `host_drive`."""
    free = shutil.disk_usage(path).free
    drive = host_drive()
    if drive is None or str(path.resolve()).startswith("/mnt/"):
        return free, None
    try:
        host = shutil.disk_usage(drive).free
    except OSError:
        return free, None
    return (host, f"{drive.name.upper()}:") if host < free else (free, None)


def import_gb() -> float:
    """The GB free a 2-hour 4K match's import needs here, as the import counts it (`import_match.needed`): a quarter
    where it is re-encoded smaller."""
    from volleyball_stats import decode, import_match

    compacts = decode.compact(MATCH_GB * 8e9 / MATCH_S) is not None
    return 2 * MATCH_GB * (import_match.COMPACT_SHARE if compacts else 1)


def disk(data: Path) -> dict:
    data.mkdir(parents=True, exist_ok=True)
    free, drive = room(data)
    free /= 1e9
    need = import_gb()
    # A warning while there is room for one or two.
    status = "error" if free < need else "warn" if free < 2 * need else "ok"
    # Windows' disks read from WSL2 are several times slower.
    slow = system() == "wsl" and str(data.resolve()).startswith("/mnt/")
    return {"id": "disk", "status": "warn" if slow and status == "ok" else status, "gb": round(free), "need": round(need), "slow": slow, "drive": drive}


def model_files() -> list[Path]:
    from volleyball_stats import actions, ball, faces, film, identity, pictures, players

    return [ball.WEIGHTS_PATH, players.MODEL, actions.POSE_MODEL, identity.REID, film.SEG_S, film.SEG_M, pictures.UPSCALER, faces.FACES]


def models() -> dict:
    missing = [p.name for p in model_files() if not p.exists()]
    return {"id": "models", "status": "warn" if missing else "ok", "missing": len(missing), "total": len(model_files())}


def code() -> dict:
    from volleyball_stats import updates

    known = updates.installed(git_check.ROOT) or ((git_check.ROOT / ".git").exists() and shutil.which("git"))
    late = git_check.behind(git_check.ROOT) if known else None
    return {"id": "code", "status": "warn" if late else "ok", "behind": late["behind"] if late else 0}


def busy() -> dict:
    from volleyball_stats import match

    nice, load = procs.priority(), procs.load()
    reasons = match.slow_run_reasons(nice, load, os.cpu_count() or 1)
    return {"id": "busy", "status": "warn" if reasons else "ok", "load": round(load, 1), "cores": os.cpu_count(), "nice": nice}


def speed(outputs: Path = Path("outputs")) -> dict:
    """An hour of match's analysis here (`estimate`), unknown before the first import; too slow past estimate.SLOW."""
    from volleyball_stats import estimate

    found = estimate.stages(outputs)
    hour = None if found is None else 3600 * sum(found[k] for k in estimate.REFERENCE)
    return {"id": "speed", "status": "warn" if hour and hour > 3600 * estimate.SLOW else "ok", "hour": hour}


# The warnings seen in Diagnostics, each check's id with its status then: its button counts them no more, a worse one shows again.
CLOSED = "closed_checks.json"


def close(outputs: Path, check: str, status: str) -> None:
    """The warning of `check` (at `status`) seen in Diagnostics: its button on the list counts it no more."""
    path = outputs / CLOSED
    files.write_text(path, json.dumps({**files.read_json(path, {}), check: status}, indent=2) + "\n")


def closed(outputs: Path, found: list[dict]) -> list[dict]:
    """`found` with `closed` on the warnings seen at their status."""
    shut = files.read_json(outputs / CLOSED, {})
    return [{**c, "closed": c["status"] == "warn" and shut.get(c["id"]) == "warn"} for c in found]


def checks(data: Path = Path("data")) -> list[dict]:
    found = []
    for check in (tools, gpu, memory, lambda: disk(data), models, speed, code, busy):
        try:
            found.append(check())
        except Exception as error:  # noqa: BLE001
            found.append({"id": getattr(check, "__name__", "check"), "status": "error", "detail": str(error) or type(error).__name__})
    return found


def fetch_models() -> None:
    """ffmpeg where the app installs it and it is missing or another version (`tools.wanted`), then each model missing, downloaded where the
    pipeline looks for it. The share told as it goes is the items done of those missing, ffmpeg's by its bytes (the
    libraries downloading the models show none)."""
    from volleyball_stats import ball, faces, identity, jobs, pictures, tools as fetched

    missing = [p for p in model_files() if not p.exists()]
    ffmpeg = fetched.wanted()
    items = len(missing) + ffmpeg
    if ffmpeg:
        print(f"Downloading ffmpeg {fetched.VERSION}", flush=True)
        fetched.fetch(lambda share: jobs.tell(share / items))
    for done, path in enumerate(missing, start=ffmpeg):
        jobs.tell(done / items)
        print(f"Downloading {path.name}", flush=True)
        if path == ball.WEIGHTS_PATH:
            ball.load_model("cpu")
        elif path == identity.REID:
            identity.load_reid("cpu")
        elif path == faces.FACES:
            faces.face_detector()
        elif path == pictures.UPSCALER:
            if pictures.upscaler() is None:
                raise SystemExit(f"Could not download {path.name}")
        else:
            from ultralytics.utils.downloads import attempt_download_asset

            path.parent.mkdir(parents=True, exist_ok=True)
            attempt_download_asset(path)
        if not path.exists():
            raise SystemExit(f"Could not download {path.name}")
    jobs.tell(1.0)


def main() -> None:
    parser = argparse.ArgumentParser(description="Check what this machine needs to process a match.")
    parser.add_argument("--models", action="store_true", help="Download the models missing")
    args = parser.parse_args()
    if args.models:
        fetch_models()
        print("Done", flush=True)
        return
    print(json.dumps(checks(), indent=1))


if __name__ == "__main__":
    main()
