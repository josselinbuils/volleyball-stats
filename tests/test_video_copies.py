import json
import subprocess
import sys

import numpy as np
import pytest

from volleyball_stats import framing, video_copies


def clip(path, seconds=2, size="640x360", rate=50):
    command = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={size}:r={rate}:d={seconds}", "-f", "lavfi", "-i", f"sine=d={seconds}", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(path)]
    subprocess.run(command, check=True)


def stream(path):
    run = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name,height,r_frame_rate", "-of", "csv=p=0", str(path)]
    return subprocess.run(run, capture_output=True, text=True, check=True, encoding="utf-8", errors="replace").stdout.strip()


def test_makes_the_copies_on_the_sources_timeline_with_its_sound(tmp_path):
    video = tmp_path / "m.mp4"
    clip(video)

    made = video_copies.make(video, {"map": [], "camera": []})

    assert stream(made["light"]) == "h264,1440,50/1"
    assert stream(made["small"]) == "h264,720,50/1"
    assert all(video_copies.current(key, path) for key, path in made.items())
    assert all(video_copies.duration(path) == pytest.approx(2.0, abs=0.1) for path in made.values())
    assert sorted(p.name for p in (tmp_path / "reencoded").iterdir()) == ["m_1440p.mp4", "m_720p.mp4"]
    sound = ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(made["light"])]
    assert subprocess.run(sound, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip() == "aac"


@pytest.mark.parametrize("rate, played", [(30, "30/1"), (60, "50/1")])
def test_the_copies_play_the_sources_frames_a_second_50_at_most(tmp_path, rate, played):
    video = tmp_path / "m.mp4"
    clip(video, seconds=1, rate=rate)

    made = video_copies.make(video, {"map": [], "camera": []})

    assert [stream(path).split(",")[2] for path in made.values()] == [played, played]
    assert all(video_copies.duration(path) == pytest.approx(1.0, abs=0.1) for path in made.values())


def test_a_copy_at_a_former_height_is_not_as_made_today_one_at_a_former_rate_is(tmp_path):
    def copy(name, size, rate):
        path = tmp_path / name
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={size}:r={rate}:d=0.2", "-c:v", "libx264", "-preset", "ultrafast", str(path)], check=True)
        return path

    assert video_copies.current("light", copy("slower.mp4", "64x1440", 25))
    assert not video_copies.current("light", copy("lower.mp4", "64x1080", 50))
    assert not video_copies.current("light", tmp_path / "gone.mp4")


def test_a_copy_cut_short_does_not_appear(tmp_path, monkeypatch):
    video = tmp_path / "m.mp4"
    clip(video)
    monkeypatch.setattr(video_copies, "TOLERANCE_S", -1.0)

    with pytest.raises(RuntimeError, match="lasts"):
        video_copies.make(video, {"map": [], "camera": []})

    assert sorted(p.name for p in tmp_path.iterdir()) == ["m.mp4", "reencoded"] and not any((tmp_path / "reencoded").iterdir())


def test_a_decoder_stopping_early_fails_the_copy_instead_of_freezing_its_end(tmp_path, monkeypatch):
    video = tmp_path / "m.mp4"
    clip(video)
    reading = video_copies.reading
    # The decoder gives up after half a second of the two.
    monkeypatch.setattr(video_copies, "reading", lambda *args: [*reading(*args)[:-1], "-frames:v", "25", "-"])

    with pytest.raises(RuntimeError, match="ends at 0.5"):
        video_copies.make(video, {"map": [], "camera": []})

    assert not any((tmp_path / "reencoded").iterdir())


def test_an_encoder_stopping_midway_says_why(tmp_path, monkeypatch):
    video = tmp_path / "m.mp4"
    clip(video)
    # The encoder takes a frame, then finds no room.
    stops = "import sys; sys.stdin.buffer.read(5_000_000); sys.exit('No space left on device')"
    monkeypatch.setattr(video_copies, "writing", lambda *args: [sys.executable, "-c", stops])

    with pytest.raises(RuntimeError, match="No space left on device"):
        video_copies.make(video, {"map": [], "camera": []})

    assert not any((tmp_path / "reencoded").iterdir())


def test_a_frame_is_cut_where_the_camera_looks():
    # A 16x8 picture, its luma the column's number: zoomed 2x on its right half's middle.
    w, h = 16, 8
    luma = np.tile(np.arange(w, dtype=np.uint8) * 10, (h, 1))
    frame = np.concatenate([luma.ravel(), np.full(w * h // 2, 128, np.uint8)])

    out = np.frombuffer(video_copies.cut(frame, (w, h), (w, h), np.array([0.75, 0.5, 2.0])), np.uint8)

    columns = out[: w * h].reshape(h, w)[h // 2]
    # The right half's 8 columns, each shown twice, at sub-pixel precision.
    assert columns[0] == pytest.approx(80 - 2.5, abs=2) and columns[-1] == pytest.approx(150 + 2.5, abs=3)
    assert np.all(np.diff(columns.astype(int)) >= 0)


def test_the_copies_play_along_their_map(tmp_path):
    video = tmp_path / "m.mp4"
    clip(video, seconds=4)
    # The first second, the next at x2, half a second at half speed, a held frame, a cut to the last second.
    pieces = [[0, 1, 0, 1], [1, 2, 1, 1.5], [2, 2.5, 1.5, 2.5], [2.5, 2.5, 2.5, 3.5], [3.5, 4, 3.5, 4]]

    made = video_copies.make(video, {"map": pieces, "camera": []})

    assert video_copies.duration(made["light"]) == pytest.approx(4, abs=0.1)
    # The cut's fade: black at the cut.
    frame = subprocess.run(["ffmpeg", "-v", "error", "-ss", "3.5", "-i", str(made["light"]), "-frames:v", "1", "-vf", "scale=64:36", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    assert np.frombuffer(frame, np.uint8).mean() < 30
    sound = ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=duration", "-of", "csv=p=0", str(made["light"])]
    assert float(subprocess.run(sound, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout) == pytest.approx(4, abs=0.1)


def test_how_they_were_made_goes_with_its_copy_only(tmp_path):
    light = tmp_path / "m_1440p.mp4"
    light.write_bytes(b"made")
    camera = framing.camera_spans(np.array([[0.5, 0.5, 1.0], [0.4, 0.5, 1.5], [0.5, 0.5, 1.0]]))
    made = {"map": [[0, 10, 0, 10]], "camera": camera}

    video_copies.record(tmp_path, light, made)

    assert video_copies.recorded(tmp_path, light) == made
    light.write_bytes(b"made again")
    assert video_copies.recorded(tmp_path, light) is None
    assert video_copies.recorded(tmp_path, tmp_path / "other.mp4") is None


def test_the_record_sits_beside_the_copies_which_the_other_machine_makes_its_own(tmp_path):
    match, copies = tmp_path / "match", tmp_path / "data" / "reencoded"
    match.mkdir()
    copies.mkdir(parents=True)
    light = copies / "m_1440p.mp4"
    light.write_bytes(b"made here")
    made = {"map": [[0, 10, 0, 10]], "camera": []}
    # Copies made before 6 Dec: their record in the match's folder.
    (match / video_copies.MADE).write_text(json.dumps({"light": light.name, "size": light.stat().st_size, **made}), encoding="utf-8")
    assert video_copies.recorded(match, light) == made and not video_copies.made_otherwise(match, light)

    # The other machine's record comes with the match: its copies are not these.
    (match / video_copies.MADE).write_text(json.dumps({"light": light.name, "size": 123, **made}), encoding="utf-8")
    assert video_copies.recorded(match, light) is None and video_copies.made_otherwise(match, light)

    video_copies.record(match, light, made)
    assert (copies / video_copies.MADE).exists() and video_copies.recorded(match, light) == made and not video_copies.made_otherwise(match, light)
    # Copies from before the record: not cut, the page zooms itself.
    (copies / video_copies.MADE).unlink()
    (match / video_copies.MADE).unlink()
    assert video_copies.recorded(match, light) is None and not video_copies.made_otherwise(match, light)
