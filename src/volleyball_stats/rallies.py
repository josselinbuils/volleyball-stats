"""Rally segmentation from the ball track and the referee's whistle.

A rally is a run of ball motion that starts with a serve (the ball flies across the court within a
second) and is closed by a whistle: the referee whistles every dead ball 0.1-1 s after it, and the
ball itself keeps bouncing, rolling or being thrown back for up to 8 s after that. See
benchmarks/rallies/README.md for the numbers behind the constants.
"""

import argparse
import csv
import subprocess
import tempfile
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from volleyball_stats import decode, jobs, tables
from volleyball_stats.court import Calibration

SAMPLE_RATE = 16000
# STFT: 1024-point Hann windows every 10 ms, BLOCK windows at a time (~80 MB of spectrum).
FFT_SIZE, HOP = 1024, 160
BLOCK = 8192
# A whistle is a narrow peak between 2.7 and 4.3 kHz (3.3-4.3 on the school match, 2.9-3.3 on the
# first ASPOM match), 30x the median of the 1.5-6 kHz band, for at least 80 ms. Peaks under 15
# (rfft magnitude of float PCM) are too far away to be the referee's.
WHISTLE_BAND = (2700, 4300)
# The referee's whistles are the ones within PITCH_TOLERANCE of the most common pitch of a video's
# whistles, in PITCH_BIN steps; the others come from other courts.
PITCH_BIN, PITCH_TOLERANCE = 100, 500
NOISE_BAND = (1500, 6000)
TONALITY = 30
MIN_PEAK = 15
MIN_WHISTLE_S = 0.08
# Dips shorter than this inside a whistle do not split it.
WHISTLE_GAP_S = 0.2
# Pixel constants for a court COURT_PX long from end line to end line (the school match, 1280x720);
# `scale` is a video's court length over COURT_PX.
COURT_PX = 1032
# Ball motion, in frame pixels per frame over a 3-frame lag: a rolling ball stays under 6, and
# above 60 the tracker jumped to another ball.
LAG = 3
MIN_SPEED, MAX_SPEED = 6, 60
BRIDGE_S = 1.5
MIN_RUN_S = 0.67
MIN_TRAVEL = 300
# A serve covers 200 px of width within a second.
SERVE_TRAVEL = 200
# The closing whistle is the first one at least 0.5 s after the serve, at most 2 s after the last
# ball motion, that is not followed 1-3 s later by a ball still flying at 600 px/s.
MIN_RALLY_S, WHISTLE_AFTER_S = 0.5, 2.0
LIVE_SPEED = 600
LIVE_WINDOW_S = (1.0, 3.0)
# A server stands behind an end line (court x past SERVER_X meters, inside the sidelines'
# extension) for SERVER_S or more, gaps up to SERVER_GAP_S bridged. The serve leaves as the stand
# ends: the ball is on the server's side of the net then and, within SERVE_FLIGHT_S, on the other
# side or, starting a ball run, within NET_NEAR pixels of the net (a serve into the net).
SERVER_X, SERVER_MAX_X, HALF_WIDTH = 9.3, 14.0, 4.5
SERVER_S, SERVER_GAP_S, SERVE_FLIGHT_S = 1.5, 0.5, 3.0
# ponytail: one serve into the net labelled (first ASPOM match, last seen 143 px from it); more
# labels would set it.
NET_NEAR = 200
# A rally's ball goes out of sight for up to 1.6 s (high balls, the net), the dead ball's next move
# (picked up, thrown back) comes 4 s or more later on the first ASPOM match's labels.
MOTION_BRIDGE_S = 2.0
# A serve the referee allowed, whoever stood behind the line: a ball run starting GO_AFTER_S after a
# whistle (the go), its first ball beyond SERVE_DEPTH of the way from the net to an end line.
GO_AFTER_S, SERVE_DEPTH = (1.5, 16.0), 0.7
# Two serves under SAME_SERVE_S apart with no whistle between them are one serve seen twice. A
# served rally starting up to SERVE_LEAD_S before a rally the ball found is that rally: the server's
# stand ends up to 1.3 s before the ball flies (school match).
SAME_SERVE_S, SERVE_LEAD_S = 8.0, 2.0

# The ball lost near a player (MOTION_BRIDGE_S) ends a window, not its rally, which plays on in contacts under CARRY_GAP_S apart:
# CARRY_MIN or more before a whistle (fewer are mostly the dead ball's, first ASPOM match and second: 16 real of 44).
CARRY_GAP_S, CARRY_MIN = 2.5, 3
# Two windows less than JOIN_S apart are one rally: no one serves that soon after a rally (1.9 s at least on seven matches).
JOIN_S = 1.5

Rally = tuple[int, int]


def rally_of(frame: int, windows: Sequence[Rally], lead: int) -> int | None:
    """Index of the first rally window, started `lead` frames early, holding `frame`."""
    return next((k for k, (start, end) in enumerate(windows) if start - lead <= frame <= end), None)


def load_track(path: Path) -> np.ndarray:
    """Ball positions by frame, NaN when not visible."""
    t = tables.ball(path)
    track = np.full((len(t["frame"]), 2), np.nan)
    seen = t["visible"]
    track[t["frame"][seen]] = np.column_stack([t["x"][seen], t["y"][seen]])
    return track


def speed(track: np.ndarray) -> np.ndarray:
    """Pixels per frame over LAG frames, NaN when either end is not visible."""
    out = np.full(len(track), np.nan)
    out[LAG:] = np.hypot(*(track[LAG:] - track[:-LAG]).T) / LAG
    return out


def runs(mask: np.ndarray, bridge: int, min_len: int) -> list[Rally]:
    """Inclusive index runs of True, gaps up to `bridge` bridged, shorter than `min_len` dropped."""
    out: list[Rally] = []
    start = last = None
    for i in np.flatnonzero(mask):
        if start is None or i - last - 1 > bridge:
            if start is not None and last - start + 1 >= min_len:
                out.append((int(start), int(last)))
            start = i
        last = i
    if start is not None and last - start + 1 >= min_len:
        out.append((int(start), int(last)))
    return out


def ball_runs(track: np.ndarray, fps: float, scale: float = 1.0) -> list[Rally]:
    """Runs of ball motion that cross the court, trimmed to start at the serve."""
    px = speed(track) / scale
    moving = px >= MIN_SPEED
    # A jump to another ball ends the run instead of joining two.
    pieces = np.split(np.arange(len(track)), np.flatnonzero(px > MAX_SPEED))
    found = []
    for piece in pieces:
        if len(piece):
            offset = int(piece[0])
            found += [(s + offset, e + offset) for s, e in runs(moving[piece], round(BRIDGE_S * fps), round(MIN_RUN_S * fps))]
    out = []
    for start, end in found:
        xs = track[start : end + 1, 0]
        if np.nanmax(xs) - np.nanmin(xs) < MIN_TRAVEL * scale:
            continue
        for f in range(start, end + 1):
            ahead = track[f : f + round(fps) + 1, 0]
            if np.isfinite(track[f, 0]) and np.nanmax(np.abs(ahead - track[f, 0])) >= SERVE_TRAVEL * scale:
                start = f
                break
        out.append((start, end))
    return out


def read_audio(video: Path, seconds: float = 0.0, share: jobs.Share = jobs.quiet) -> np.ndarray:
    """Mono float PCM at SAMPLE_RATE, through ffmpeg; with the video's `seconds`, the share of the samples read is told
    to `share` as it goes; none for a video without sound (the rallies then come from the ball alone)."""
    cmd = ["ffmpeg", "-v", "error", "-i", str(video), "-vn", "-map", "0:a:0?", "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "-"]
    chunks, size, total = [], 0, seconds * SAMPLE_RATE * 2
    with tempfile.TemporaryFile() as errors, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errors) as process:
        while chunk := process.stdout.read(1 << 20):
            chunks.append(chunk)
            size += len(chunk)
            if total:
                share(size / total)
        if process.wait():
            errors.seek(0)
            said = errors.read()
            if b"does not contain any stream" not in said:
                raise subprocess.CalledProcessError(process.returncode, cmd, stderr=said)
    share(1.0)
    pcm = b"".join(chunks)
    return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768


def whistles(audio: np.ndarray, share: jobs.Share = jobs.quiet) -> list[tuple[float, float]]:
    """(onset, end) in seconds of every sustained narrow-band peak in the whistle band at the
    referee's pitch; the share of the audio's blocks read is told to `share` as it goes."""
    if len(audio) < FFT_SIZE:
        return []
    frames = np.lib.stride_tricks.sliding_window_view(audio, FFT_SIZE)[::HOP]
    freqs = np.fft.rfftfreq(FFT_SIZE, 1 / SAMPLE_RATE)
    in_noise = (freqs >= NOISE_BAND[0]) & (freqs <= NOISE_BAND[1])
    in_band = (freqs >= WHISTLE_BAND[0]) & (freqs <= WHISTLE_BAND[1])
    window = np.hanning(FFT_SIZE)
    tonal, pitch = np.zeros(len(frames), bool), np.zeros(len(frames))
    for start in range(0, len(frames), BLOCK):
        share(start / len(frames))
        spectrum = np.abs(np.fft.rfft(frames[start : start + BLOCK] * window, axis=1))
        noise, band = spectrum[:, in_noise], spectrum[:, in_band]
        peak = band.max(axis=1)
        tonal[start : start + BLOCK] = (peak >= MIN_PEAK) & (peak >= TONALITY * np.median(noise, axis=1)) & (peak >= noise.max(axis=1))
        pitch[start : start + BLOCK] = freqs[in_band][band.argmax(axis=1)]
    share(1.0)
    step = HOP / SAMPLE_RATE
    found = runs(tonal, round(WHISTLE_GAP_S / step), round(MIN_WHISTLE_S / step))
    if not found:
        return []
    pitches = np.array([np.median(pitch[start : end + 1][tonal[start : end + 1]]) for start, end in found])
    common = np.bincount((pitches // PITCH_BIN).astype(int)).argmax() * PITCH_BIN + PITCH_BIN / 2
    return [(start * step, (end + 1) * step) for (start, end), p in zip(found, pitches) if abs(p - common) <= PITCH_TOLERANCE]


def segment(track: np.ndarray, whistle_times: list[tuple[float, float]], fps: float, scale: float = 1.0) -> list[Rally]:
    """Ball runs closed by a whistle; the whistle caps the end when it comes first.

    ponytail: no whistle, no rally. The dead ball keeps bouncing, rolling and being thrown back for
    up to 8 s, and only the court module's floor position could retire it without the whistle.
    """
    fast = speed(track) >= LIVE_SPEED / fps * scale
    onsets = np.array([w[0] for w in whistle_times])
    out = []
    for start, end in ball_runs(track, fps, scale):
        candidates = onsets[(onsets >= start / fps + MIN_RALLY_S) & (onsets <= end / fps + WHISTLE_AFTER_S)]
        for onset in candidates:
            lo, hi = (round((onset + s) * fps) for s in LIVE_WINDOW_S)
            if not fast[lo:hi].any():
                out.append((start, min(end, round(onset * fps))))
                break
    return out


def stands(players: list[tuple[int, float, float]], frames: int, fps: float) -> list[tuple[int, int, int]]:
    """(start, end, side) of each stand of a player behind an end line, side -1 for the left end;
    `players` holds (frame, court x, court y) rows."""
    out = []
    for side in (-1, 1):
        mask = np.zeros(frames, bool)
        mask[[f for f, x, y in players if f < frames and SERVER_X < side * x < SERVER_MAX_X and abs(y) < HALF_WIDTH]] = True
        out += [(start, end, side) for start, end in runs(mask, round(SERVER_GAP_S * fps), round(SERVER_S * fps))]
    return sorted(out)


def court_scale(calibration: Calibration) -> float:
    """The court's length in the image over COURT_PX."""
    ends = calibration.to_image(np.array([[-9.0, 0.0], [9.0, 0.0]]))
    return float(np.hypot(*(ends[1] - ends[0]))) / COURT_PX


def motion_end(track: np.ndarray, start: int, stop: int, fps: float, scale: float = 1.0) -> int:
    """The last frame of ball motion from `start` (frames at MIN_SPEED to MAX_SPEED, gaps up to
    MOTION_BRIDGE_S bridged), before `stop`: unlike a ball run, play near the net that travels little
    counts."""
    px = speed(track[max(0, start - LAG) : stop]) / scale
    moving = np.flatnonzero((px >= MIN_SPEED) & (px <= MAX_SPEED)) + max(0, start - LAG)
    moving = moving[moving >= start]
    last = start
    for f in moving:
        if f - last > MOTION_BRIDGE_S * fps:
            break
        last = int(f)
    return last


def served(players: list[tuple[int, float, float]], track: np.ndarray, whistle_times: list[tuple[float, float]], fps: float, calibration: Calibration) -> list[tuple[int, int, int]]:
    """(start, end, side) of each rally, from its serve (side -1 from the left end) to the end of the
    ball's motion (`motion_end`, at the latest as the next server takes position), or to the first
    whistle before it or up to WHISTLE_AFTER_S after it that no flying ball follows, as `segment`'s;
    the referee's go for a serve (a whistle during the stand that ends in a serve) closes none: a
    referee who whistles only the go would end each rally at the next one's."""
    net_x = float(calibration.to_image(np.array([[0.0, 0.0]]))[0, 0])
    scale = court_scale(calibration)
    lead, flight, gap = round(fps), round(SERVE_FLIGHT_S * fps), round(SERVER_GAP_S * fps)
    flights = ball_runs(track, fps, scale)

    def serve(end: int, side: int) -> bool:
        toward = side * (track[end : end + flight + 1, 0] - net_x)
        netted = np.any((toward > 0) & (toward < NET_NEAR * scale)) and any(start <= end + lead and stop > end for start, stop in flights)
        return bool(np.any(side * (track[max(0, end - lead) : end + 1, 0] - net_x) > 0) and (np.any(toward < 0) or netted))

    found = [(start, end, side) for start, end, side in stands(players, len(track), fps) if serve(end, side)]
    onsets = [round(w[0] * fps) for w in whistle_times]
    closing = np.array([o for o in onsets if not any(start - gap <= o <= end + gap for start, end, _ in found)], dtype=int)
    kept: list[tuple[int, int, int]] = []
    for stand, frame, side in found:
        if kept and frame - kept[-1][1] < SAME_SERVE_S * fps and not np.any((closing > kept[-1][1]) & (closing < frame)):
            continue
        kept.append((stand, frame, side))
    fast = speed(track) >= LIVE_SPEED / fps * scale
    live = [round(s * fps) for s in LIVE_WINDOW_S]
    out = []
    for (_, frame, side), (stand, following, _) in zip(kept, [*kept[1:], (len(track), len(track), 0)]):
        last = motion_end(track, frame, stand if stand > frame else following, fps, scale)
        ends = closing[(closing >= frame + MIN_RALLY_S * fps) & (closing <= last + WHISTLE_AFTER_S * fps) & (closing < following)]
        end = next((int(w) for w in ends if not fast[w + live[0] : w + live[1]].any()), None)
        out.append((frame, last if end is None else min(end, last), side))
    return out


def whistled(track: np.ndarray, whistle_times: list[tuple[float, float]], fps: float, calibration: Calibration) -> list[tuple[int, int, int]]:
    """(start, end, side) of each rally a ball run starting from behind an end line after the
    referee's go shows (GO_AFTER_S after a whistle), whatever the players' tracks (a server out of
    view): to the end of the ball's motion, or to a whistle no flying ball follows, as `served`'s;
    at the latest as the next such serve leaves."""
    scale = court_scale(calibration)
    net_x = float(calibration.to_image(np.array([[0.0, 0.0]]))[0, 0])
    ends_x = calibration.to_image(np.array([[-9.0, 0.0], [9.0, 0.0]]))[:, 0]
    onsets = np.array([w[0] * fps for w in whistle_times])
    fast = speed(track) >= LIVE_SPEED / fps * scale
    live = [round(s * fps) for s in LIVE_WINDOW_S]
    starts = []
    for start, _ in ball_runs(track, fps, scale):
        x = track[start, 0]
        side = -1 if x < net_x else 1
        deep = np.isfinite(x) and (x - net_x) / (ends_x[int(side > 0)] - net_x) >= SERVE_DEPTH
        if deep and np.any((onsets >= start - GO_AFTER_S[1] * fps) & (onsets <= start - GO_AFTER_S[0] * fps)):
            starts.append((start, side))
    out = []
    for (start, side), (following, _) in zip(starts, [*starts[1:], (len(track), 0)]):
        last = motion_end(track, start, following, fps, scale)
        ends = onsets[(onsets >= start + MIN_RALLY_S * fps) & (onsets <= last + WHISTLE_AFTER_S * fps)].astype(int)
        end = next((int(w) for w in ends if not fast[w + live[0] : w + live[1]].any()), None)
        out.append((start, last if end is None else min(end, last), side))
    return out


# A whistled serve counts only where nothing else is near: elsewhere it mostly opens the next window too early (a ball run after
# the go that is not the serve). However short: the aces and serve faults the server's stand misses (5 of the two ASPOM matches).


def alone(rallies: list[Rally], serves: list[tuple[int, int, int]], gap: int) -> list[Rally]:
    """The served rallies with no rally within `gap` frames of them."""
    return [(s, e) for s, e, _ in serves if not any(start < e + gap and end > s - gap for start, end in rallies)]


def with_serves(rallies: list[Rally], serves: list[tuple[int, int, int]], lead: int = 0, gap: int = 0) -> list[Rally]:
    """`rallies` with the served ones: a served rally starting in one of them or up to `lead` frames
    before it is that rally; a rally starting before a served one ends, or under `gap` frames after,
    is the same rally (no new serve fits in that time, the ball was out of sight): one window from
    the serve to the later end."""
    out = list(rallies)
    # Latest first: a served rally then joins the served ones after it too.
    for s, e, _ in sorted(serves, reverse=True):
        if any(start - lead <= s <= end for start, end in out):
            continue
        joined = [r for r in out if s < r[0] <= e + gap]
        out = [r for r in out if r not in joined] + [(s, max([e] + [end for _, end in joined]))]
    return sorted(out)


def carried_on(windows: list[Rally], contacts: list[int], whistle_times: list[tuple[float, float]], fps: float, lead: int = 0) -> list[Rally]:
    """`windows` (in order) each to the last of the contacts (frames, in order) following it under CARRY_GAP_S apart, from the last one
    inside it, up to the next whistle and `lead` frames before the next window, when there are CARRY_MIN or more; a whistle
    before the window's end closes it."""
    found = np.array(contacts, dtype=int)
    onsets = np.array([round(w[0] * fps) for w in whistle_times], dtype=int)
    out = []
    for (start, end), following in zip(windows, [*windows[1:], None]):
        inside = found[(found >= start) & (found <= end)]
        last = int(inside[-1]) if len(inside) else start
        stop = min([*onsets[onsets >= last][:1].tolist(), *([following[0] - lead] if following else [])], default=np.inf)
        chain = []
        for frame in found[(found > end) & (found < stop)]:
            if frame - last > CARRY_GAP_S * fps:
                break
            last = int(frame)
            chain.append(last)
        out.append((start, chain[-1]) if len(chain) >= CARRY_MIN else (start, end))
    return out


def joined(windows: list[Rally], fps: float) -> list[Rally]:
    """`windows` (in order), those under JOIN_S apart made one."""
    out: list[Rally] = []
    for start, end in windows:
        if out and start - out[-1][1] < JOIN_S * fps:
            out[-1] = (out[-1][0], max(end, out[-1][1]))
        else:
            out.append((start, end))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Find the rallies of a volleyball video.")
    parser.add_argument("video", type=Path)
    parser.add_argument("track", type=Path, help="Ball track CSV from ball.py")
    parser.add_argument("--out", type=Path, default=Path("outputs"))
    args = parser.parse_args()

    fps = decode.fps(args.video)
    rallies = segment(load_track(args.track), whistles(read_audio(args.video)), fps)
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / f"{args.video.stem}_rallies.csv", "w", newline="", encoding="utf-8") as f:
        rows = csv.writer(f)
        rows.writerow(["start_frame", "end_frame"])
        rows.writerows(rallies)
    print(f"{len(rallies)} rallies")


if __name__ == "__main__":
    main()
