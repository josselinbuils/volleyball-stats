"""The fonts the share card and the films write with: the Mac's, else the same or a near one on Windows and Linux. OpenCV's
own font, the last resort, draws its zeros slashed (Ø)."""

import functools
import os
from pathlib import Path

import cv2

# Each font by its Mac file name, then the files standing in for it elsewhere, best first: Windows' Arial and Bahnschrift
# (a DIN), Liberation Sans (Arial's measures) and DejaVu Sans on Linux.
ARIAL_BOLD = ("Arial Bold.ttf", "arialbd.ttf", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf")
CHOICES = {
    "Arial Bold.ttf": ARIAL_BOLD,
    "Arial Bold Italic.ttf": ("Arial Bold Italic.ttf", "arialbi.ttf", "LiberationSans-BoldItalic.ttf", "DejaVuSans-BoldOblique.ttf"),
    "DIN Alternate Bold.ttf": ("DIN Alternate Bold.ttf", "bahnschrift.ttf", *ARIAL_BOLD),
    "DIN Condensed Bold.ttf": ("DIN Condensed Bold.ttf", "bahnschrift.ttf", "LiberationSansNarrow-Bold.ttf", *ARIAL_BOLD),
}
# Bahnschrift draws every weight from one file: the weight to ask for, which a font of one weight ignores.
BOLD = 700


def folders() -> list[tuple[Path, bool]]:
    """Where this machine keeps its fonts, each with whether its fonts sit in subfolders: the Mac's, Windows' (also seen from
    WSL), then Linux's, sorted into a folder per family."""
    flat = [Path("/System/Library/Fonts/Supplemental"), Path("/Library/Fonts")]
    if windows := os.environ.get("WINDIR"):
        flat.append(Path(windows) / "Fonts")
    if local := os.environ.get("LOCALAPPDATA"):
        flat.append(Path(local) / "Microsoft" / "Windows" / "Fonts")
    flat.append(Path("/mnt/c/Windows/Fonts"))
    deep = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path.home() / ".local" / "share" / "fonts"]
    return [(folder, False) for folder in flat] + [(folder, True) for folder in deep]


@functools.cache
def path(name: str) -> str | None:
    """The file of the font `name` (a key of CHOICES) or of its nearest stand-in on this machine, None without one."""
    for wanted in CHOICES[name]:
        for folder, sorted_in in folders():
            if (folder / wanted).is_file():
                return str(folder / wanted)
            if sorted_in and folder.is_dir() and (found := next(folder.rglob(wanted), None)):
                return str(found)
    return None


def face(name: str) -> cv2.FontFace:
    """The font `name` (a key of CHOICES) to write with, OpenCV's own without any."""
    return cv2.FontFace(path(name) or "sans")
