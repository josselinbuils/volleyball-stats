import os
import subprocess
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from volleyball_stats import decode
from volleyball_stats.decode import SEEK, frame_at, frames, frames_at, scaled

# OpenCV's pixels to 3 levels in 255: Apple chips' ffmpeg turns YUV into BGR its own way (the app's 9.1 against OpenCV's 7.1,
# by up to 3 levels on 87% of the pixels), where x86's gives them exactly. Another colour matrix, range or frame is
# tens of levels away.
NEAR = 3


def like_opencv(found, expected) -> bool:
    return found.shape == expected.shape and int(np.abs(found.astype(int) - expected.astype(int)).max()) <= NEAR


def test_nvenc_is_false_for_an_encoder_ffmpeg_lacks():
    assert decode.nvenc("nonexistent") is False


class TestScaled:
    def test_scales_a_wide_video_down_to_the_width_with_an_even_height(self):
        assert scaled(3840, 2160) == (1280, 720)
        assert scaled(2704, 1520) == (1280, 720)

    def test_keeps_a_video_no_wider_than_the_width(self):
        assert scaled(1280, 720) == (1280, 720)
        assert scaled(640, 360) == (640, 360)


class TestFrames:
    def video(self, tmp_path, count=12):
        raw, path = tmp_path / "raw.mp4", tmp_path / "clip.mp4"
        writer = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"mp4v"), 25, (64, 48))
        rng = np.random.default_rng(0)
        for _ in range(count):
            writer.write(cv2.GaussianBlur(rng.integers(0, 255, (48, 64, 3), np.uint8), (5, 5), 0))
        writer.release()
        # H.264, which every decoder gives bit for bit (NVDEC's MPEG-4 part 2 rounds otherwise).
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(raw), "-c:v", "libx264", "-crf", "0", "-pix_fmt", "yuv420p", str(path)], check=True)
        return path

    def test_gives_opencvs_pixels_for_every_frame(self, tmp_path):
        path = self.video(tmp_path)
        cap = cv2.VideoCapture(str(path))
        expected = []
        while (read := cap.read())[0]:
            expected.append(read[1])

        found = list(frames(path))

        assert len(found) == len(expected) == 12
        assert all(like_opencv(a, b) for a, b in zip(found, expected))

    def test_scales_down_and_stops_ffmpeg_when_the_reader_stops(self, tmp_path, monkeypatch):
        # More frames than the pipe holds: ffmpeg waits for the reader until it is stopped.
        started, popen = [], subprocess.Popen
        monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: started.append(popen(*args, **kwargs)) or started[-1])
        decoded = frames(self.video(tmp_path, 300), width=32)

        assert next(decoded).shape == (24, 32, 3)
        decoded.close()
        assert started[-1].poll() is not None

    def expected(self, path):
        cap = cv2.VideoCapture(str(path))
        found = []
        while (read := cap.read())[0]:
            found.append(read[1])
        return found

    def test_frames_at_gives_opencvs_pixels_at_the_wanted_frames_in_order(self, tmp_path):
        path = self.video(tmp_path)
        expected = self.expected(path)

        found = list(frames_at(path, [7, 2, 3, 7]))

        assert [index for index, _ in found] == [2, 3, 7]
        assert all(like_opencv(image, expected[index]) for index, image in found)

    def test_frames_at_stops_ffmpeg_after_the_last_wanted_frame(self, tmp_path, monkeypatch):
        started, popen = [], subprocess.Popen
        monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: started.append(popen(*args, **kwargs)) or started[-1])

        assert [index for index, _ in frames_at(self.video(tmp_path, 300), [1, 2])] == [1, 2]
        assert started[-1].poll() is not None

    def test_frames_at_gives_the_same_pixels_over_a_long_gap_by_timestamp(self, tmp_path):
        path = self.video(tmp_path, SEEK + 40)
        expected = self.expected(path)

        found = list(frames_at(path, [3, SEEK + 10, SEEK + 12]))

        assert [index for index, _ in found] == [3, SEEK + 10, SEEK + 12]
        assert all(like_opencv(image, expected[index]) for index, image in found)

    def test_frames_at_selects_scattered_frames_in_one_run_and_after_a_seek(self, tmp_path):
        path = self.video(tmp_path, 80)
        expected = self.expected(path)
        wanted = [0, 1, 2, 9, 30, 31, 79]

        found = list(frames_at(path, wanted))

        assert [index for index, _ in found] == wanted
        assert all(like_opencv(image, expected[index]) for index, image in found)
        assert [index for index, _ in frames_at(path, [40, 42, 45])] == [40, 42, 45]
        assert all(like_opencv(image, expected[index]) for index, image in frames_at(path, [40, 42, 45]))

    def test_frames_at_restarts_after_selected_runs(self, tmp_path, monkeypatch):
        path = self.video(tmp_path, 30)
        expected = self.expected(path)
        monkeypatch.setattr(decode, "SELECTED", 2)
        started, popen = [], subprocess.Popen
        monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: started.append(popen(*args, **kwargs)) or started[-1])

        found = list(frames_at(path, [1, 2, 5, 8, 9, 20]))

        assert [index for index, _ in found] == [1, 2, 5, 8, 9, 20]
        assert all(like_opencv(image, expected[index]) for index, image in found)
        assert len([p for p in started if "rawvideo" in p.args]) == 2

    def test_frames_at_stops_at_the_video_s_end(self, tmp_path):
        assert [index for index, _ in frames_at(self.video(tmp_path), [3, 11, 12, 13])] == [3, 11]

    def test_frames_at_goes_by_each_frame_s_own_timestamp(self, tmp_path):
        # A video whose frames do not fall on its average rate.
        path = self.video(tmp_path, 40)
        irregular = tmp_path / "irregular.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", "setpts='if(gte(N,20),PTS+0.4/TB,PTS)'", "-fps_mode", "passthrough", "-c:v", "libx264", "-crf", "0", str(irregular)], check=True)
        assert decode.timestamps(irregular)[20] - decode.timestamps(irregular)[19] > 0.3
        expected = self.expected(irregular)
        assert like_opencv(frame_at(irregular, 30), expected[30])

    def test_a_video_s_times_are_read_once_and_outlive_the_system_s_temporary_folder(self, tmp_path, monkeypatch):
        path, kept = self.video(tmp_path), tmp_path / "times"
        monkeypatch.setenv(decode.TIMES_ENV, str(kept))
        read = []
        whole = decode.listed_times
        monkeypatch.setattr(decode, "listed_times", lambda video: read.append(video) or whole(video))
        kept.mkdir()
        (kept / "old.npy").write_bytes(b"")
        os.utime(kept / "old.npy", (0, 0))

        readers = [threading.Thread(target=decode.timestamps, args=(path,)) for _ in range(4)]
        for reader in readers:
            reader.start()
        for reader in readers:
            reader.join()
        # Another file under the same path, as a match imported again: its own times.
        seen = path.stat()
        os.utime(path, ns=(seen.st_atime_ns, seen.st_mtime_ns + 10**9))
        assert len(decode.timestamps(path)) == 12 and read == [path, path]
        os.utime(path, ns=(seen.st_atime_ns, seen.st_mtime_ns))
        # As the next start of the app.
        decode.timestamps.cache_clear()

        assert len(decode.timestamps(path)) == 12 and read == [path, path]
        assert len(list(kept.glob("*.npy"))) == 2 and not (kept / "old.npy").exists()
        assert decode.TIMES.is_relative_to(Path.home())

    def test_from_a_frame_of_a_video_cut_without_re_encoding_gives_that_of_a_decoding_from_the_start(self, tmp_path):
        source, cut = tmp_path / "source.mp4", tmp_path / "cut.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.video(tmp_path, 60)), "-c:v", "libx264", "-g", "25", "-crf", "0", str(source)], check=True)
        # Cut between keyframes, the frames before its start kept for the first one to decode.
        subprocess.run(["ffmpeg", "-v", "error", "-ss", "1.3", "-i", str(source), "-c", "copy", str(cut)], check=True)
        assert decode.probe(cut, "-select_streams", "v:0", "-show_entries", "packet=pts", "-of", "csv=p=0").startswith("-")
        whole = list(frames(cut))
        assert len(decode.timestamps(cut)) == len(whole)
        assert all(np.array_equal(a, b) for a, b in zip(frames(cut, first=10, count=5), whole[10:15], strict=True))

    def test_from_a_frame_of_a_100_fps_video_gives_that_frame(self, tmp_path):
        fast = tmp_path / "fast.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.video(tmp_path, 40)), "-vf", "setpts=N/100/TB", "-r", "100", "-c:v", "libx264", "-crf", "0", str(fast)], check=True)
        whole = list(frames(fast))
        for first in (1, 10, 30):
            assert np.array_equal(next(iter(frames(fast, first=first, count=1))), whole[first])

    def test_frame_at_past_the_end_is_none(self, tmp_path):
        assert frame_at(self.video(tmp_path), 40) is None

    def test_frames_at_past_the_end_stops_at_the_last_frame(self, tmp_path):
        assert [index for index, _ in frames_at(self.video(tmp_path), [1, 40])] == [1]

    def test_frames_at_wanting_nothing_gives_nothing(self, tmp_path):
        assert list(frames_at(tmp_path / "none.mp4", [])) == []


class TestApart:
    def test_reads_the_frames_with_several_readers_and_on_the_processor_when_the_gpu_refuses(self, tmp_path, monkeypatch):
        path = TestFrames().video(tmp_path, 40)
        expected = TestFrames().expected(path)
        # A decoder the machine cannot start, as a GPU busy with other work refuses one.
        monkeypatch.setattr(decode, "hardware", lambda video: ("-hwaccel", "nosuchdevice"))

        found = dict(decode.frames_apart(path, [0, 3, 17, 18, 39], workers=3))

        assert sorted(found) == [0, 3, 17, 18, 39]
        assert all(like_opencv(found[f], expected[f]) for f in found)


class TestCrops:
    def video(self, tmp_path, count=60, width=320, height=240):
        raw, path = tmp_path / "raw.mp4", tmp_path / "clip.mp4"
        writer = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"mp4v"), 25, (width, height))
        rng = np.random.default_rng(0)
        for _ in range(count):
            writer.write(cv2.resize(rng.integers(0, 255, (height // 4, width // 4, 3), np.uint8), (width, height)))
        writer.release()
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(raw), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)
        return path

    def test_gives_the_whole_frames_pixels_inside_the_boxes_in_order(self, tmp_path, monkeypatch):
        path = self.video(tmp_path)
        whole = {index: image.copy() for index, image in frames_at(path, range(60))}
        wanted = {41: [(101, 63, 160, 121)], 3: [(97, 71, 144, 119), (120, 80, 121, 81)], 4: [(100, 100, 101, 140)], 17: [(130, 90, 190, 131)], 59: [(99, 99, 180, 150)]}
        for stretch, workers in ((1500, None), (10, 3)):
            monkeypatch.setattr(decode, "STRETCH", stretch)

            found = list(decode.crops(path, wanted, workers=workers))

            assert [index for index, _ in found] == [3, 4, 17, 41, 59]
            assert all(like_opencv(part, whole[index][y1:y2, x1:x2]) for index, parts in found for part, (x1, y1, x2, y2) in zip(parts, wanted[index], strict=True))

    def test_leaves_out_the_frames_past_the_end_and_makes_what_is_asked_of_each_part(self, tmp_path):
        path = self.video(tmp_path, 12)
        assert list(decode.crops(path, {11: [(0, 0, 30, 20)], 40: [(0, 0, 30, 20)]}, lambda part: part.shape)) == [(11, [(20, 30, 3)])]
        assert list(decode.crops(tmp_path / "none.mp4", {})) == []

    def test_one_failing_or_the_caller_stopping_ends_the_readers(self, tmp_path, monkeypatch):
        path = self.video(tmp_path)
        monkeypatch.setattr(decode, "STRETCH", 10)
        wanted = {f: [(0, 0, 30, 20)] for f in range(60)}

        def fails(part):
            raise ValueError("no")

        with pytest.raises(ValueError, match="no"):
            list(decode.crops(path, wanted, fails))
        found = decode.crops(path, wanted)
        assert next(found)[0] == 0
        found.close()
        assert not [t for t in threading.enumerate() if t.name.startswith("ThreadPoolExecutor") and t.is_alive()]

    def test_a_reader_keeps_only_so_many_pixels_waiting(self, monkeypatch):
        monkeypatch.setattr(decode, "HELD", 100)
        assert decode.stretches([1, 2, 3, 4, 5], lambda frame: 40) == [[1, 2], [3, 4], [5]]
        # A picture larger than that is read by itself; `make`'s results weigh nothing.
        assert decode.stretches([1, 2, 3], lambda frame: 300 if frame == 2 else 10) == [[1], [2], [3]]
        assert decode.stretches([1, 2, 1600]) == [[1, 2], [1600]]

    def test_keeps_within_limit_readers(self, monkeypatch):
        now, most, lock = [0], [0], threading.Lock()

        def fake(video, wanted, region=None):
            with lock:
                now[0] += 1
                most[0] = max(most[0], now[0])
            try:
                for frame in wanted:
                    time.sleep(0.002)
                    yield frame, np.zeros((region[3], region[2], 3), np.uint8)
            finally:
                with lock:
                    now[0] -= 1

        monkeypatch.setattr(decode, "frames_at", fake)
        monkeypatch.setattr(decode, "size", lambda video: (100, 100))
        monkeypatch.setattr(decode, "STRETCH", 5)
        monkeypatch.setattr(decode, "READERS", [2, threading.BoundedSemaphore(2)])

        assert [f for f, _ in decode.crops(Path("x.mp4"), {f: [(0, 0, 10, 10)] for f in range(40)}, workers=8)] == list(range(40))
        assert most[0] == 2

    def test_the_part_read_holds_every_box_and_a_border_inside_the_picture(self):
        assert decode.around([(101, 200, 151, 260), (300, 90, 340, 130)], 3840, 2160) == (64, 58, 320, 234)
        assert decode.around([(5, 3, 3839, 2159)], 3840, 2160) == (0, 0, 3840, 2160)
        assert decode.inside((-5, 10, 20, 3000), 3840, 2160) == (0, 10, 20, 2160)
        assert decode.inside((-50, 10, 0, 30), 3840, 2160) is None

    def test_selects_any_number_of_runs(self):
        runs = [(3 * k, 3 * k + k % 2) for k in range(400)]
        given = decode.selected(runs)
        # ffmpeg's `if(lt(n,X),A,B)` and `between`, read by Python.
        code = compile(given.replace("if(", "iff("), "select", "eval")
        chosen = lambda n: eval(code, {"iff": lambda c, a, b: a if c else b, "lt": lambda a, b: a < b, "between": lambda v, a, b: a <= v <= b, "n": n})  # noqa: E731, S307
        assert [n for n in range(1300) if chosen(n)] == [f for a, b in runs for f in range(a, b + 1)]


def test_frames_apart_keeps_within_limit_readers(monkeypatch):
    """However many readers are asked, no more than `limit_readers` decode at once; every frame still comes."""
    import threading
    import time

    running, most, lock = [0], [0], threading.Lock()

    def fake(video, wanted):
        with lock:
            running[0] += 1
            most[0] = max(most[0], running[0])
        try:
            for frame in wanted:
                time.sleep(0.01)
                yield frame, frame
        finally:
            with lock:
                running[0] -= 1

    monkeypatch.setattr(decode, "frames_at", fake)
    monkeypatch.setattr(decode, "READERS", list(decode.READERS))
    decode.limit_readers(2)
    assert sorted(f for f, _ in decode.frames_apart(Path("x.mp4"), range(40), workers=8)) == list(range(40))
    assert most[0] == 2


def test_pipes_frames_both_ways():
    import sys

    # The pipe of Windows' own, elsewhere Popen's.
    writer = decode.popen([sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read()[::-1])"], "stdin", stdout=decode.subprocess.PIPE)
    writer.stdin.write(b"abc" * 500_000)
    writer.stdin.close()
    assert writer.stdout.read() == b"cba" * 500_000 and writer.wait() == 0
    reader = decode.popen([sys.executable, "-c", "import sys; sys.stdout.buffer.write(bytes(3_000_000))"])
    frame = decode.np.empty(3_000_000, decode.np.uint8)
    assert reader.stdout.readinto(frame) == frame.nbytes and reader.stdout.read() == b"" and reader.wait() == 0
