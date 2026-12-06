import math
import subprocess

import cv2
import numpy as np
import pytest

from volleyball_stats import ball_path, decode


class TestBallPath:
    @staticmethod
    def flight(start, n, x0, y0, vx, vy, g=0.4):
        return {start + k: (x0 + vx * k, y0 + vy * k + g * k * k / 2) for k in range(n)}

    def test_crosses_a_hole_on_the_flight_s_curve(self):
        ball = self.flight(100, 60, 500, 500, 12, -8)
        truth = dict(ball)
        for q in range(120, 135):
            del ball[q]

        path = ball_path.rally_path(ball, [100], 90, 170)

        for q in range(120, 135):
            assert math.hypot(path[q][0] - truth[q][0], path[q][1] - truth[q][1]) < 6

    def test_leaves_out_what_never_moves_and_what_no_ball_could_reach(self):
        ball = self.flight(100, 60, 500, 500, 12, -8)
        also = {q: (3000.0, 200.0) for q in range(90, 170)}
        ball[130] = (3500.0, 1800.0)

        path = ball_path.rally_path(ball, [100], 90, 170, also)

        assert all(math.hypot(path[q][0] - 3000, path[q][1] - 200) > 500 for q in path)
        assert math.hypot(path[130][0] - (500 + 12 * 30), path[130][1] - (500 - 8 * 30 + 0.4 * 900 / 2)) < 12

    def test_goes_through_a_touch_whatever_the_frame_recorded_without_a_jump(self):
        ball = {**self.flight(100, 30, 500, 500, 10, 5), **self.flight(130, 30, 790, 788, -20, 3)}

        # The touch recorded 4 frames after the real one.
        path = ball_path.rally_path(ball, [134, 158], 90, 170)

        steps = [math.hypot(path[q][0] - path[q - 1][0], path[q][1] - path[q - 1][1]) for q in path if q - 1 in path]
        assert max(steps) < 40
        assert math.hypot(path[132][0] - ball[132][0], path[132][1] - ball[132][1]) < 16

    def test_ends_at_the_landing_after_the_last_touch(self):
        down = self.flight(100, 30, 500, 300, 10, 15, 0.2)
        up = self.flight(130, 30, 790, 830, 8, -14, 0.2)

        path = ball_path.rally_path({**down, **up}, [100], 90, 170)

        assert 129 in path and 145 not in path

    def test_ends_where_the_ball_is_lost_after_the_last_touch(self):
        ball = {**self.flight(100, 20, 500, 300, 10, 5), **self.flight(150, 20, 700, 1100, -10, -5)}
        assert max(ball_path.rally_path(ball, [100], 90, 175)) == 119


class TestBallSize:
    def test_reads_the_narrow_side_of_what_moved(self):
        empty = np.full((400, 400, 3), 120, np.uint8)
        picture = empty.copy()
        cv2.ellipse(picture, (200, 200), (30, 12), 0, 0, 360, (20, 20, 20), -1)
        assert ball_path.ball_size(empty, picture, empty, 200, 200) == pytest.approx(25, abs=3)
        assert ball_path.ball_size(empty, empty, empty, 200, 200) is None

    def test_a_flight_too_small_for_our_court_is_another_court_s(self):
        part = [(q, 100.0, 100.0) for q in range(10)]
        small = {ball_path.size_key(*p): 8.0 for p in part}
        assert ball_path.too_small(part, small, lambda *_: 20.0)
        assert not ball_path.too_small(part, {k: 19.0 for k in small}, lambda *_: 20.0)
        # Too few read to say.
        assert not ball_path.too_small(part, dict(list(small.items())[:3]), lambda *_: 20.0)

    def test_leaves_out_what_was_rejected(self):
        ball = TestBallPath.flight(100, 60, 500, 500, 12, -8)
        wrong = {q: (2500.0 + q, 300.0) for q in range(100, 160)}
        path = ball_path.rally_path(wrong, [100], 90, 170, ball, wrong)
        assert all(p[0] < 2000 for p in path.values()) and 130 in path


class TestRanges:
    def test_joins_the_frames_close_enough_to_read_through(self):
        assert ball_path.ranges([1, 2, 3, 8, 30, 31]) == [(1, 8), (30, 31)]


def test_the_decoder_reads_the_frame_asked_when_the_container_starts_before_the_video(tmp_path):
    raw, video = tmp_path / "raw.mp4", tmp_path / "late.mp4"
    writer = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"mp4v"), 50, (64, 48))
    rng = np.random.default_rng(0)
    for _ in range(30):
        writer.write(cv2.GaussianBlur(rng.integers(0, 255, (48, 64, 3), np.uint8), (5, 5), 0))
    writer.release()
    # The sound starts first: the container's start is not the first frame's, which ffmpeg's -ss counts from.
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(raw), "-f", "lavfi", "-i", "sine=d=0.6", "-c:v", "libx264", "-crf", "0", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "-output_ts_offset", "0.5", str(video)], check=True)
    assert float(decode.probe(video, "-show_entries", "format=start_time", "-of", "csv=p=0")) < 0.49
    whole = list(decode.frames(video, width=64))

    for frame in (0, 1, 20):
        process = ball_path.decoder(video, ball_path.frame_times(video), frame, 1)
        picture = np.frombuffer(process.stdout.read(64 * 48 * 3), np.uint8).reshape(48, 64, 3)
        process.wait()
        assert int(np.argmin([np.abs(p.astype(int) - picture).mean() for p in whole])) == frame


def small_video(path, count=30):
    raw = path.with_suffix(".raw.mp4")
    writer = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"mp4v"), 50, (64, 48))
    rng = np.random.default_rng(1)
    for _ in range(count):
        writer.write(cv2.GaussianBlur(rng.integers(0, 255, (48, 64, 3), np.uint8), (5, 5), 0))
    writer.release()
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(raw), "-c:v", "libx264", "-crf", "0", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


class TestPictures:
    def test_a_gpu_decoder_refused_gives_way_to_the_cpu(self, tmp_path, monkeypatch):
        video = small_video(tmp_path / "m.mp4")
        whole = list(decode.frames(video, width=64))
        # A decoder the machine cannot start, as a GPU busy with other work refuses one.
        monkeypatch.setattr(decode, "hardware", lambda video: ("-hwaccel", "nosuchdevice"))

        got = list(ball_path.pictures(video, ball_path.frame_times(video), 10, 8))

        assert len(got) == 8 and all(int(np.argmin([np.abs(p.astype(int) - g).mean() for p in whole])) == 10 + k for k, g in enumerate(got))

    def test_a_video_ending_before_its_frames_fails_instead_of_freezing_or_skipping(self, tmp_path):
        video = small_video(tmp_path / "m.mp4")
        times = ball_path.frame_times(video)
        # Its index counts 10 frames more than it gives.
        longer = np.concatenate([times, times[-1] + np.arange(1, 11) / 50])

        with pytest.raises(RuntimeError, match="stops at frame 30"):
            list(ball_path.pictures(video, longer, 20, 15))

    def test_the_last_frame_counted_may_be_missing(self, tmp_path):
        video = small_video(tmp_path / "m.mp4")
        times = ball_path.frame_times(video)
        longer = np.concatenate([times, [times[-1] + 0.02]])

        assert len(list(ball_path.pictures(video, longer, 25, 10))) == 5
