"""Import a match from the camera's card, named like its hosted page.

    uv run python -m volleyball_stats.import_match SOURCE --teams "NAME_1[:COLOUR],NAME_2[:COLOUR]" [--from TIME] [--to TIME] [--date DATE] [--recording N]

Joins a recording's chapters, from --from to --to in the joined video, into data/matches/MATCH/MATCH.mp4, re-encoded smaller on
an NVIDIA GPU (`decode.compact`), else as they are, and starts
outputs/matches/MATCH/ with teams.json, start.jpg to check the sides, the camera that filmed it (lens.CAMERA) and all the
card's files said of themselves (RECORDING: the joined copy keeps only its video and sound). The first team is the one on the
left at the first rally. The cut starts on the keyframe before --from. SOURCE is only read.
"""

import argparse
import base64
import gzip
import io
import json
import struct
import re
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import BinaryIO

from volleyball_stats import decode, doctor, files, jobs, lens, matches, teams

CAMERA_NAME = re.compile(r"(\d{14})_\d+_")
# Chapters of one recording follow each other within this long.
SAME_RECORDING_S = 5.0
# How far from the times asked the cut video may end up, besides what it starts early (`early`).
CUT_TOLERANCE_S = 2.0
# The import's preview: wide enough to see the serve and the scoreboard, quick to make from 4K.
PREVIEW_WIDTH = 640
# A net's height in metres: from children's (1.80) to men's (2.43) with room for a net set a little high.
NET_RANGE = (1.6, 2.6)


# The card's own metadata, kept in the match's folder for later questions (the exposure, the camera's clock, its settings).
RECORDING = "recording"
# The MP4 boxes a camera writes its own tags in, which ffprobe does not show (DJI's, GoPro's), kept as they are.
TAGGED_BOXES = {b"udta", b"meta", b"uuid", b"camd"}
# A box or a data stream past this is left out, named in metadata.json; none measured yet comes near.
KEPT_MAX = 64 * 1024 * 1024


@dataclass
class Chapter:
    path: Path
    duration: float
    frames: int

    @property
    def stamp(self) -> datetime | None:
        found = CAMERA_NAME.search(self.path.name)
        return datetime.strptime(found[1], "%Y%m%d%H%M%S") if found else None


def probe(path: Path) -> Chapter:
    """The video stream's length; its frames, 0 when the file does not say."""
    stream = json.loads(decode.probe(path, "-select_streams", "v:0", "-show_entries", "stream=nb_frames,duration", "-of", "json", check=True))["streams"][0]
    frames = stream.get("nb_frames", "0")
    return Chapter(path, float(stream["duration"]), int(frames) if frames.isdigit() else 0)


# A GoPro's name: its chapter, then its recording ("GX020012": the 2nd chapter of the 12th).
GOPRO = re.compile(r"G[HXL](\d{2})(\d{4})", re.I)


def filmed(path: Path) -> tuple[str, str]:
    """What sorts a camera's videos as it filmed them: their name, a GoPro's recording before its chapter."""
    gopro = GOPRO.fullmatch(path.stem)
    return (f"{gopro[2]}{gopro[1]}" if gopro else path.name, path.name)


def videos(source: Path | list[Path]) -> list[Path]:
    """The videos of a card or folder in the order they were filmed (`filmed`); SOURCE itself if it is a file; those of
    each of several sources together."""
    if isinstance(source, list):
        return sorted({p for one in source for p in videos(one)}, key=filmed)
    if source.is_file():
        return [source]
    return sorted((p for p in source.rglob("*") if p.suffix.lower() in files.VIDEOS and not any(part.startswith(".") for part in p.relative_to(source).parts)), key=filmed)


def recordings(chapters: list[Chapter]) -> list[list[Chapter]]:
    """The chapters grouped by recording: a new one where the next chapter does not start as the last one ends, or is of a
    GoPro's next recording."""
    groups: list[list[Chapter]] = []
    for chapter in chapters:
        last = groups[-1][-1] if groups else None
        follows = last and last.stamp and chapter.stamp and abs((chapter.stamp - last.stamp - timedelta(seconds=last.duration)).total_seconds()) <= SAME_RECORDING_S
        numbers = [m and m[2] for m in (GOPRO.fullmatch(c.path.stem) if c else None for c in (last, chapter))]
        other = all(numbers) and numbers[0] != numbers[1]
        if follows or (last and not other and not (last.stamp and chapter.stamp)):
            groups[-1].append(chapter)
        else:
            groups.append([chapter])
    return groups


def describe(groups: list[list[Chapter]]) -> str:
    return "; ".join(f"{k}: {g[0].stamp or g[0].path.name}, {teams.clock(sum(c.duration for c in g))}" for k, g in enumerate(groups, 1))


def concat_list(chapters: list[Chapter], start: float | None, end: float | None) -> str:
    """ffmpeg's list of the chapters from `start` to `end` in the joined video, the cut inside them: seeking across chapters lands too early."""
    lines, at = [], 0.0
    for chapter in chapters:
        begin, at = at, at + chapter.duration
        if (start and at <= start) or (end and begin >= end):
            continue
        lines.append("file '" + chapter.path.resolve().as_posix().replace("'", "'\\''") + "'")
        if start and begin < start:
            lines.append(f"inpoint {start - begin:.3f}")
        if end and at > end:
            lines.append(f"outpoint {end - begin:.3f}")
    return "\n".join(lines) + "\n"


def early(chapters: list[Chapter], start: float | None) -> float:
    """The seconds before `start` the joined video begins: a copy starts at the keyframe before it."""
    begin = 0.0
    for chapter in chapters:
        if start and begin < start < begin + chapter.duration:
            at = start - begin
            found = decode.probe(chapter.path, "-select_streams", "v:0", "-read_intervals", f"{at:.3f}%+#1", "-show_entries", "packet=pts_time", "-of", "csv=p=0")
            try:
                return max(0.0, at - float(found.split()[0].strip(",")))
            except (IndexError, ValueError):
                return 0.0
        begin += chapter.duration
    return 0.0


def frame_at(chapters: list[Chapter], at: float, width: int = PREVIEW_WIDTH) -> bytes:
    """The picture at `at` seconds in the joined video, a JPEG `width` pixels wide: the import's preview."""
    begin = 0.0
    for chapter in chapters[:-1]:
        if at < begin + chapter.duration:
            break
        begin += chapter.duration
    else:
        chapter = chapters[-1]
    offset = min(max(at - begin, 0.0), chapter.duration)
    # The keyframe at or before: three times quicker on the camera's 4K (0.3 s against 1 s, a keyframe every 0.6 s there),
    # and where the cut starts. Past a chapter's last keyframe it gives nothing: a picture a second before its end then.
    for seek, at_most in ((["-skip_frame", "nokey", "-noaccurate_seek"], offset), ([], max(chapter.duration - 1.0, 0.0))):
        command = ["ffmpeg", "-nostdin", "-v", "error", *seek, "-ss", f"{min(offset, at_most):.2f}", "-i", str(chapter.path), "-frames:v", "1", "-vf", f"scale={width}:-2"]
        picture = subprocess.run([*command, "-q:v", "5", "-f", "image2pipe", "-c:v", "mjpeg", "-"], capture_output=True).stdout
        if picture:
            return picture
    raise LookupError("frame")


# What the copy (or the re-encoding) and the index's move to the front of the file (+faststart, a second pass ffmpeg tells
# nothing of) took here, by second of video, kept beside the matches; before any, a camera card's (about 90 MB/s), the 5080's.
TIMINGS, TOOK = "import_timings.json", {"copy": 0.09, "encode": 0.4, "index": 0.02}
# The re-encoded video's size at most, a share of the card's (about 0.16 on the camera's 4K).
COMPACT_SHARE = 0.25


def compacting(chapters: list[Chapter]) -> list[str] | None:
    """ffmpeg's flags re-encoding the chapters smaller, None when they are copied (`decode.compact`)."""
    seconds = sum(c.duration for c in chapters)
    return decode.compact(8 * sum(c.path.stat().st_size for c in chapters) / seconds if seconds > 0 else 0.0)


def length(chapters: list[Chapter], start: float | None, end: float | None) -> float:
    """The seconds from `start` to `end` in the joined video."""
    total = sum(c.duration for c in chapters)
    return min(end or total, total) - (start or 0.0)


def needed(chapters: list[Chapter], start: float | None = None, end: float | None = None, as_is: bool = False) -> float:
    """The bytes free the import from `start` to `end` needs: the video twice, as its index moves to the front; `as_is`, copied
    even where it could be made smaller."""
    share = length(chapters, start, end) / sum(c.duration for c in chapters)
    return 2 * share * sum(c.path.stat().st_size for c in chapters) * (COMPACT_SHARE if not as_is and compacting(chapters) else 1)


def copied(command: list[str], expected: float, stages: jobs.Stages) -> None:
    """Runs ffmpeg's `command`, telling its share done (the plan's first stage, copy or encode) from its time over the
    `expected` seconds of video, then the index's move by its last duration (`stages`)."""
    process = subprocess.Popen([*command[:1], "-progress", "pipe:1", "-nostats", *command[1:]], stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    first = stages.plan[0]
    stages.start(first)
    try:
        for line in process.stdout:
            key, _, value = line.strip().partition("=")
            if key == "out_time_us" and value.isdigit() and expected > 0:
                stages.share_of_stage(int(value) / 1e6 / expected)
                # Written to the end: the index moves to the front.
                if int(value) / 1e6 >= expected - 1 and stages.key == first:
                    stages.start("index")
        if process.wait():
            raise subprocess.CalledProcessError(process.returncode, command)
    finally:
        # A failed try stops telling its share: else it goes on beside the copy made instead, the bar jumping between them.
        stages.stopped.set()
    stages.start(None)


def join(chapters: list[Chapter], target: Path, start: float | None, end: float | None, timings: Path | None = None) -> None:
    """Writes the chapters as one video from `start` to `end`, checked, re-encoded smaller where it can (`compacting`),
    telling its progress (each step's last duration kept in `timings`); `target` only appears once whole."""
    part = target.with_name(f"{target.stem}.part.mp4")
    listing = target.with_name(f"{target.stem}.part.txt")
    listing.write_text(concat_list(chapters, start, end), encoding="utf-8")
    expected = length(chapters, start, end)
    flags = compacting(chapters)

    def write(flags: list[str] | None) -> None:
        reading = [*decode.hardware(chapters[0].path), "-f", "concat", "-safe", "0", "-i", str(listing)] if flags else ["-f", "concat", "-safe", "0", "-i", str(listing)]
        copied(
            ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", *reading, "-map", "0:v:0", "-map", "0:a:0?", *([*flags, "-c:a", "copy"] if flags else ["-c", "copy"])]
            + ["-map_metadata", "0", "-avoid_negative_ts", "make_zero", "-movflags", "+faststart", "-y", str(part)],
            expected,
            jobs.Stages(timings, ["encode" if flags else "copy", "index"], TOOK, scale=expected),
        )

    try:
        try:
            write(flags)
        except subprocess.CalledProcessError:
            if not flags:
                raise
            # The encoder passed its small test (`decode.nvenc`) but refused the match (the card's memory taken, an old
            # driver): the camera's video copied as it is, as where nothing compacts.
            print("The GPU could not compress the video: copied as it is", flush=True)
            part.unlink(missing_ok=True)
            whole = needed(chapters, start, end, as_is=True)
            if doctor.room(target.parent)[0] < whole:
                raise RuntimeError(f"{whole / 1e9:.0f} GB free needed to copy the video as it is")
            write(None)
        made = probe(part)
        if not -CUT_TOLERANCE_S <= made.duration - expected <= early(chapters, start) + CUT_TOLERANCE_S:
            raise RuntimeError(f"The video lasts {made.duration:.1f} s instead of {expected:.1f} s")
        frames = sum(c.frames for c in chapters)
        # A chapter may not say its own (a fragmented MP4: a phone's or an editor's).
        if not (start or end) and all(c.frames for c in chapters) and made.frames != frames:
            raise RuntimeError(f"The video has {made.frames} frames instead of {frames}")
        start_at_zero(part)
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)
        listing.unlink(missing_ok=True)


def children(file: BinaryIO, start: int, end: int) -> Iterator[tuple[bytes, int, int, int]]:
    """The MP4 boxes of `file` from `start` to `end`: each one's kind, where it is, its header's length and its own."""
    at = start
    while at + 8 <= end:
        file.seek(at)
        head = file.read(16)
        if len(head) < 8:
            return
        size, kind = struct.unpack(">I4s", head[:8])
        header = 8
        if size == 1 and len(head) == 16:
            size, header = struct.unpack(">Q", head[8:16])[0], 16
        elif size == 0:
            size = end - at
        if size < header:
            return
        yield kind, at, header, size
        at += size


def boxes(path: Path) -> list[dict]:
    """The camera's own MP4 boxes in `path` (TAGGED_BOXES, at the top, in moov and its tracks): where each is and its bytes."""
    found: list[dict] = []
    with path.open("rb") as file:

        def walk(start: int, end: int, where: str) -> None:
            for kind, at, header, size in children(file, start, end):
                name = f"{where}/{kind.decode('latin-1')}"
                if kind in TAGGED_BOXES:
                    if size > KEPT_MAX:
                        found.append({"box": name, "size": size})
                    else:
                        file.seek(at)
                        found.append({"box": name, "size": size, "bytes": base64.b64encode(file.read(size)).decode()})
                elif kind in (b"moov", b"trak"):
                    walk(at + header, at + size, name)

        walk(0, path.stat().st_size, "")
    return found


def start_at_zero(path: Path) -> None:
    """Moves the first frame of `path`, a video ffmpeg wrote, to 0, its sound with it: the encoder's delay, or a sound
    starting first, leaves an empty lead in the tracks' edit lists (60 ms on NVIDIA's encoder), and the review, which counts
    a time from a frame's number, showed every touch 3 frames early. Only those lists change, in place."""
    with path.open("r+b") as file:
        top = next(((at, size) for kind, at, _, size in children(file, 0, path.stat().st_size) if kind == b"moov"), None)
        if not top:
            return
        file.seek(top[0])
        moov = io.BytesIO(file.read(top[1]))

        def inside(box: tuple[int, int, int] | None, kind: bytes) -> list[tuple[int, int, int]]:
            return [(at, header, size) for k, at, header, size in children(moov, box[0] + box[1], box[0] + box[2]) if k == kind] if box else []

        def content(box: tuple[int, int, int]) -> bytes:
            return moov.getvalue()[box[0] + box[1] : box[0] + box[2]]

        def rate(box: tuple[int, int, int]) -> int:
            """The ticks a second of an mvhd or mdhd box, after its dates (of 8 bytes in version 1)."""
            data = content(box)
            return struct.unpack_from(">I", data, 20 if data[0] else 12)[0]

        whole = (0, 8, top[1])
        tracks = []
        for track in inside(whole, b"trak"):
            media, edits = next(iter(inside(track, b"mdia")), None), next(iter(inside(track, b"edts")), None)
            what, clock, listed = (next(iter(inside(*of)), None) for of in ((media, b"hdlr"), (media, b"mdhd"), (edits, b"elst")))
            if what and clock and listed and content(what)[8:12] in (b"vide", b"soun"):
                data = content(listed)
                entry = ">QqI" if data[0] else ">IiI"
                rows = list(struct.iter_unpack(entry, data[8 : 8 + struct.unpack_from(">I", data, 4)[0] * struct.calcsize(entry)]))
                # An edit from -1 plays nothing.
                empty = next((k for k, row in enumerate(rows) if row[1] != -1), len(rows))
                tracks.append((content(what)[8:12], rate(clock), listed, data[:4], entry, rows[empty:], sum(row[0] for row in rows[:empty])))
        lead = next((track[-1] for track in tracks if track[0] == b"vide"), 0)
        if not lead:
            return
        ticks = rate(inside(whole, b"mvhd")[0])
        for _, clock, (at, _, size), version, entry, rows, own in tracks:
            if own > lead:
                rows = [(own - lead, -1, 1 << 16), *rows]
            elif rows:
                length, begins, speed = rows[0]
                rows = [(length - (lead - own), begins + round((lead - own) * clock / ticks), speed), *rows[1:]]
            made = version + struct.pack(">I", len(rows)) + b"".join(struct.pack(entry, *row) for row in rows)
            left = size - 8 - len(made)
            # The entry gone leaves its room to a box players skip.
            file.seek(top[0] + at)
            file.write(struct.pack(">I4s", 8 + len(made), b"elst") + made + (struct.pack(">I4s", left, b"free") + bytes(left - 8) if left else b""))


def keep_recording(chapters: list[Chapter], folder: Path, start: float | None, end: float | None) -> None:
    """Keeps in `folder` what each chapter says of itself: ffprobe's every field and tag, the camera's own boxes (`boxes`)
    and its data streams (a camera's per-frame metadata, its timecode), gzipped; with the cut asked, in the joined video's
    seconds."""
    folder.mkdir(parents=True, exist_ok=True)
    kept = []
    for number, chapter in enumerate(chapters):
        stat = chapter.path.stat()
        probed = json.loads(decode.probe(chapter.path, "-show_format", "-show_streams", "-show_chapters", "-show_programs", "-of", "json", check=True))
        streams = []
        for stream in probed.get("streams", []):
            if stream.get("codec_type") in ("video", "audio"):
                continue
            index = stream["index"]
            data = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(chapter.path), "-map", f"0:{index}", "-c", "copy", "-f", "data", "-"], capture_output=True, check=True).stdout
            entry = {"index": index, "size": len(data)}
            if len(data) <= KEPT_MAX:
                entry["file"] = f"{number:03d}_{index}.bin.gz"
                (folder / entry["file"]).write_bytes(gzip.compress(data))
            streams.append(entry)
        kept.append({"file": chapter.path.name, "size": stat.st_size, "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"), "probe": probed, "boxes": boxes(chapter.path), "data": streams})
    files.write_text(folder / "metadata.json", json.dumps({"from": start, "to": end, "chapters": kept}, indent=1, ensure_ascii=False) + "\n")


def named(chapters: list[Chapter], names: list[str], date: str | None = None) -> tuple[str, str]:
    """The match's name, its hosted page's, and its day: `date` (any form `teams.parse_date` reads), else the camera's."""
    first = chapters[0]
    day = teams.parse_date(date) if date else first.stamp.date().isoformat() if first.stamp else teams.recording_date(first.path)
    if not day:
        raise ValueError(f"not a date: {date}")
    return matches.address({"date": day, "name": "", "teams": [{"name": n} for n in names]}), day


def main() -> None:
    parser = argparse.ArgumentParser(description="Import a match from the camera's card, named like its hosted page.")
    parser.add_argument("source", type=Path, nargs="+", help="The card, a folder of chapters, one video or several")
    parser.add_argument("--teams", required=True, help='"NAME_1[:COLOUR],NAME_2[:COLOUR]", the first on the left at the first rally')
    parser.add_argument("--from", dest="start", help="Where the match starts in the joined video, m:ss or h:mm:ss")
    parser.add_argument("--to", dest="end", help="Where it ends")
    parser.add_argument("--date", help="The match's date. Default: the camera's")
    parser.add_argument("--recording", type=int, help="Which recording, when the card holds several")
    parser.add_argument("--net", type=float, help="The net's height in metres (2.43 men, 2.24 women)")
    parser.add_argument("--data", type=Path, default=Path("data/matches"))
    parser.add_argument("--out", type=Path, default=Path("outputs/matches"))
    args = parser.parse_args()

    try:
        names = teams.parse_teams(args.teams)
        start, end = [teams.seconds(t) if t else None for t in (args.start, args.end)]
    except ValueError as error:
        parser.error(str(error))
    if not all(name for name, _ in names):
        parser.error("--teams needs both teams' names")
    if args.net is not None and not NET_RANGE[0] <= args.net <= NET_RANGE[1]:
        parser.error(f"Not a net's height: {args.net} m")
    if args.date and not teams.parse_date(args.date):
        parser.error(f"Not a date: {args.date!r} (use YYYY-MM-DD)")
    found = videos(args.source)
    if not found:
        parser.error(f"No video in {' '.join(map(str, args.source))}")
    groups = recordings([probe(p) for p in found])
    if len(groups) > 1 and not args.recording:
        parser.error(f"{len(groups)} recordings: {describe(groups)}. Choose one with --recording.")
    if args.recording and not 1 <= args.recording <= len(groups):
        parser.error(f"No recording {args.recording}: {describe(groups)}")
    chapters = groups[(args.recording or 1) - 1]
    if start and start >= (end or sum(c.duration for c in chapters)):
        parser.error("--from is past the end")

    try:
        name, day = named(chapters, [n for n, _ in names], args.date)
    except ValueError as error:
        parser.error(str(error))
    target = args.data / name / f"{name}.mp4"
    if target.exists():
        parser.error(f"{target} already exists")
    target.parent.mkdir(parents=True, exist_ok=True)
    free, drive = doctor.room(target.parent)
    if free < (room := needed(chapters, start, end)):
        parser.error(f"{room / 1e9:.0f} GB free needed in {drive or target.parent}")

    # Read on the card's own file: the joined one only names ffmpeg.
    filmed = lens.camera(chapters[0].path)
    from volleyball_stats.app import release

    out = args.out / name
    try:
        join(chapters, target, start, end, args.out.parent / TIMINGS if args.out.name == "matches" else None)
        try:
            keep_recording(chapters, out / RECORDING, start, end)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            # Only kept for later questions: the match imports without it.
            print(f"The card's metadata could not be kept: {error}", flush=True)
    finally:
        # The card is no longer needed, copied or not: Windows can eject it.
        release(list(args.source))
    out.mkdir(parents=True, exist_ok=True)
    files.write_text(out / lens.CAMERA, json.dumps(filmed, indent=2) + "\n")
    files.write_text(out / "teams.json", json.dumps({"teams": [{"name": n, "colour": c} for n, c in names], "date": day, **({"net": args.net} if args.net else {})}, indent=2, ensure_ascii=False) + "\n")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", str(min(3.0, probe(target).duration / 2)), "-i", str(target), "-frames:v", "1", "-vf", "scale=1280:-1", "-y", str(out / "start.jpg")], check=True)
    print(f"{target}\n{names[0][0]} must be on the left at the first rally: check {out / 'start.jpg'}")
    print(f"Next: uv run python -m volleyball_stats.court auto {target} --out {out / 'court.json'}")
    print(f"then: uv run python -m volleyball_stats.match {target} --court {out / 'court.json'} --players")


if __name__ == "__main__":
    main()
