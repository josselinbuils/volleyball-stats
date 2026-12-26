import base64
import gzip
import json
import subprocess
import sys

import pytest

from volleyball_stats import import_match, lens
from volleyball_stats.import_match import Chapter, concat_list, probe, recordings, videos


class TestImport:
    @staticmethod
    def chapter(folder, stamp, number, seconds=2, keyframe=25):
        path = folder / f"DJI_{stamp}_{number:04d}_D.MP4"
        lavfi = ["-f", "lavfi", "-i", f"testsrc2=size=64x36:rate=25:duration={seconds}", "-f", "lavfi", "-i", f"sine=duration={seconds}"]
        subprocess.run(["ffmpeg", "-v", "error", *lavfi, "-c:v", "libx264", "-g", str(keyframe), "-c:a", "aac", "-y", str(path)], check=True)
        return path

    @classmethod
    def card(cls, tmp_path):
        folder = tmp_path / "card" / "DCIM" / "DJI_001"
        folder.mkdir(parents=True)
        for k in range(3):
            cls.chapter(folder, f"2026110221043{k * 2}", k + 2)
        (folder / "DJI_20261102210430_0002_D.LRF").write_bytes(b"proxy")
        (folder / "._DJI_20261102210430_0002_D.MP4").write_bytes(b"macos")
        return tmp_path / "card"

    @staticmethod
    def run(monkeypatch, tmp_path, *args):
        argv = ["import_match", *args, "--data", str(tmp_path / "data"), "--out", str(tmp_path / "outputs")]
        monkeypatch.setattr(sys, "argv", argv)
        import_match.main()

    def test_joins_a_card_into_a_folder_named_like_the_hosted_page(self, tmp_path, monkeypatch):
        self.run(monkeypatch, tmp_path, str(self.card(tmp_path)), "--teams", "AVIA 01,ASPOM 02:rouge")
        name = "2026-11-02-avia-01-vs-aspom-02"

        video = probe(tmp_path / "data" / name / f"{name}.mp4")
        assert video.frames == 150
        saved = json.loads((tmp_path / "outputs" / name / "teams.json").read_text(encoding="utf-8"))
        assert saved["date"] == "2026-11-02"
        assert [t["name"] for t in saved["teams"]] == ["AVIA 01", "ASPOM 02"]
        assert saved["teams"][1]["colour"]
        assert (tmp_path / "outputs" / name / "start.jpg").exists()
        assert sorted(p.name for p in (tmp_path / "data" / name).iterdir()) == [f"{name}.mp4"]

    def test_tells_the_copy_s_progress_then_the_index_s(self, tmp_path, monkeypatch, capsys):
        self.run(monkeypatch, tmp_path, str(self.card(tmp_path)), "--teams", "A,B")

        out = capsys.readouterr().out.splitlines()
        stages = [line for line in out if line.startswith("::stage ")]
        shares = [float(line.split()[1]) for line in out if line.startswith("::progress ")]
        assert stages == ["::stage copy", "::stage index"]
        assert shares and shares == sorted(shares) and shares[-1] > 0.5

    def test_re_encodes_smaller_where_it_can_keeping_every_frame_and_the_sound(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setattr(import_match.decode, "compact", lambda bitrate: ["-c:v", "libx264", "-preset", "ultrafast", "-fps_mode", "passthrough"])
        card = self.card(tmp_path)
        chapters = [probe(p) for p in videos(card)]
        assert import_match.needed(chapters) == 2 * sum(c.path.stat().st_size for c in chapters) * import_match.COMPACT_SHARE
        self.run(monkeypatch, tmp_path, str(card), "--teams", "A,B")

        stages = [line for line in capsys.readouterr().out.splitlines() if line.startswith("::stage ")]
        assert stages == ["::stage encode", "::stage index"]
        video = tmp_path / "data" / "2026-11-02-a-vs-b" / "2026-11-02-a-vs-b.mp4"
        assert probe(video).frames == 150
        streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(video)], capture_output=True, text=True).stdout.split()
        assert streams == ["video", "audio"]

    def test_copies_when_the_encoder_refuses_the_match(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setattr(import_match.decode, "compact", lambda bitrate: ["-c:v", "no_such_encoder"])
        self.run(monkeypatch, tmp_path, str(self.card(tmp_path)), "--teams", "A,B")

        stages = [line for line in capsys.readouterr().out.splitlines() if line.startswith("::stage ")]
        assert stages == ["::stage encode", "::stage copy", "::stage index"]
        assert probe(tmp_path / "data" / "2026-11-02-a-vs-b" / "2026-11-02-a-vs-b.mp4").frames == 150

    def test_copies_where_it_cannot_re_encode(self, monkeypatch):
        monkeypatch.setattr(import_match.decode, "nvenc", lambda codec: False)
        assert import_match.decode.compact(95e6) is None
        monkeypatch.setattr(import_match.decode, "nvenc", lambda codec: codec == "hevc")
        assert import_match.decode.compact(95e6) == import_match.decode.COMPACT
        assert import_match.decode.compact(20e6) is None

    def test_joins_videos_picked_together(self, tmp_path, monkeypatch):
        card = self.card(tmp_path)
        picked = sorted(p for p in (card / "DCIM" / "DJI_001").glob("*.MP4") if not p.name.startswith("."))
        assert videos([picked[2], picked[0]]) == [picked[0], picked[2]]
        self.run(monkeypatch, tmp_path, str(picked[0]), str(picked[1]), "--teams", "A,B")
        assert probe(tmp_path / "data" / "2026-11-02-a-vs-b" / "2026-11-02-a-vs-b.mp4").frames == 100

    def test_joins_a_video_that_does_not_say_its_frames(self, tmp_path, monkeypatch):
        card = self.card(tmp_path)
        whole = sorted((card / "DCIM" / "DJI_001").glob("DJI*.MP4"))[0]
        fragmented = tmp_path / "20261102.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(whole), "-c", "copy", "-movflags", "frag_keyframe+empty_moov+default_base_moof", str(fragmented)], check=True)
        assert probe(fragmented).frames == 0
        self.run(monkeypatch, tmp_path, str(fragmented), "--teams", "A,B", "--date", "02/11/2026")
        assert probe(tmp_path / "data" / "2026-11-02-a-vs-b" / "2026-11-02-a-vs-b.mp4").frames == 50

    def test_cuts_from_the_keyframe_before_the_start(self, tmp_path, monkeypatch):
        self.run(monkeypatch, tmp_path, str(self.card(tmp_path)), "--teams", "A,B", "--from", "2.4", "--to", "5", "--date", "03/11/2026")

        video = probe(tmp_path / "data" / "2026-11-03-a-vs-b" / "2026-11-03-a-vs-b.mp4")
        assert 2.5 <= video.duration <= 3.1

    def test_cuts_a_video_whose_keyframes_are_far_apart(self, tmp_path, monkeypatch):
        card = [str(self.chapter(tmp_path, f"2026110221040{k}", k, 6, 125)) for k in (0, 6)]
        self.run(monkeypatch, tmp_path, *card, "--teams", "A,B", "--from", "10.5", "--to", "12")

        # From the second one's start, 4.5 s before.
        assert probe(tmp_path / "data" / "2026-11-02-a-vs-b" / "2026-11-02-a-vs-b.mp4").duration == pytest.approx(6, abs=0.2)

    @pytest.mark.parametrize("encoded", [False, True])
    @pytest.mark.parametrize("cut", [[], ["--from", "2.4"]])
    def test_starts_on_its_first_frame(self, tmp_path, monkeypatch, encoded, cut):
        # The encoder's delay left 60 ms before it: the review showed every touch 3 frames early.
        monkeypatch.setattr(import_match.decode, "compact", lambda bitrate: ["-c:v", "libx264", "-g", "10", "-fps_mode", "passthrough"] if encoded else None)
        self.run(monkeypatch, tmp_path, str(self.card(tmp_path)), "--teams", "A,B", *cut)

        video = tmp_path / "data" / "2026-11-02-a-vs-b" / "2026-11-02-a-vs-b.mp4"
        times = import_match.decode.listed_times(video)
        assert times[0] == pytest.approx(0, abs=1e-6)
        assert len(times) == probe(video).frames

    def test_the_sound_moves_with_the_first_frame(self, tmp_path):
        whole, late = self.chapter(tmp_path, "20261102210400", 0), tmp_path / "late.mp4"
        # The picture 0.5 s after the start, the sound 0.2 s: 0.3 s apart.
        delayed = ["-itsoffset", "0.5", "-i", str(whole), "-itsoffset", "0.2", "-i", str(whole), "-map", "0:v", "-map", "1:a"]
        subprocess.run(["ffmpeg", "-v", "error", *delayed, "-c", "copy", "-copyts", str(late)], check=True)

        def last(stream: str) -> float:
            return max(float(t.strip(",")) for t in import_match.decode.probe(late, "-select_streams", stream, "-show_entries", "packet=pts_time", "-of", "csv=p=0").split())

        size, picture, sound = late.stat().st_size, last("v:0"), last("a:0")
        import_match.start_at_zero(late)

        assert import_match.decode.listed_times(late)[0] == pytest.approx(0, abs=1e-6)
        assert picture - last("v:0") == pytest.approx(0.5, abs=0.002)
        assert sound - last("a:0") == pytest.approx(0.5, abs=0.002)
        assert late.stat().st_size == size

    def test_a_cut_needs_its_share_of_the_room(self, tmp_path):
        chapters = [probe(self.chapter(tmp_path, "20261102210400", 0, 4))]
        whole = import_match.needed(chapters, as_is=True)
        assert whole == 2 * chapters[0].path.stat().st_size
        assert import_match.needed(chapters, 1.0, 3.0, as_is=True) == pytest.approx(whole / 2)
        assert import_match.needed(chapters, 3.0, 99.0, as_is=True) == pytest.approx(whole / 4)

    def test_refuses_a_video_already_imported(self, tmp_path, monkeypatch):
        card = self.card(tmp_path)
        self.run(monkeypatch, tmp_path, str(card), "--teams", "A,B")

        with pytest.raises(SystemExit):
            self.run(monkeypatch, tmp_path, str(card), "--teams", "A,B")

    def test_asks_which_recording_when_the_card_holds_several(self, tmp_path, monkeypatch, capsys):
        card = self.card(tmp_path)
        self.chapter(card / "DCIM" / "DJI_001", "20261102230000", 9)

        with pytest.raises(SystemExit):
            self.run(monkeypatch, tmp_path, str(card), "--teams", "A,B")
        assert "2 recordings" in capsys.readouterr().err

        self.run(monkeypatch, tmp_path, str(card), "--teams", "A,B", "--recording", "2")
        assert probe(tmp_path / "data" / "2026-11-02-a-vs-b" / "2026-11-02-a-vs-b.mp4").frames == 50

    def test_keeps_the_camera_its_card_names(self, tmp_path, monkeypatch):
        card = self.card(tmp_path)
        first = sorted((card / "DCIM" / "DJI_001").glob("DJI_*.MP4"))[0]
        tags = ["-movflags", "use_metadata_tags", "-metadata", "com.apple.quicktime.make=Apple", "-metadata", "com.apple.quicktime.model=iPhone 15"]
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(first), "-c", "copy", *tags, "-y", str(tmp_path / "tagged.mp4")], check=True)
        (tmp_path / "tagged.mp4").replace(first)
        self.run(monkeypatch, tmp_path, str(card), "--teams", "A,B")

        filmed = json.loads((tmp_path / "outputs" / "2026-11-02-a-vs-b" / lens.CAMERA).read_text(encoding="utf-8"))
        assert filmed == {"model": "Apple iPhone 15", "size": [64, 36], "fps": 25.0}

    def test_keeps_all_the_card_s_files_say_of_themselves(self, tmp_path, monkeypatch):
        card = self.card(tmp_path)
        first = sorted((card / "DCIM" / "DJI_001").glob("DJI_*.MP4"))[0]
        tags = ["-timecode", "21:04:30:00", "-metadata", "comment=ISO 400 1/250"]
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(first), "-c", "copy", *tags, "-y", str(tmp_path / "tagged.mp4")], check=True)
        (tmp_path / "tagged.mp4").replace(first)
        self.run(monkeypatch, tmp_path, str(card), "--teams", "A,B", "--from", "0:01")

        folder = tmp_path / "outputs" / "2026-11-02-a-vs-b" / import_match.RECORDING
        kept = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
        assert kept["from"] == 1.0
        assert [c["file"] for c in kept["chapters"]] == [f"DJI_2026110221043{k * 2}_000{k + 2}_D.MP4" for k in range(3)]
        assert kept["chapters"][0]["probe"]["format"]["tags"]["comment"] == "ISO 400 1/250"
        assert "/moov/udta" in [b["box"] for b in kept["chapters"][0]["boxes"]]
        assert b"ISO 400 1/250" in base64.b64decode(kept["chapters"][0]["boxes"][0]["bytes"])
        [timecode] = kept["chapters"][0]["data"]
        assert gzip.decompress((folder / timecode["file"]).read_bytes())
        assert kept["chapters"][1]["data"] == []

    def test_refuses_a_team_without_a_name(self, tmp_path, monkeypatch):
        with pytest.raises(SystemExit):
            self.run(monkeypatch, tmp_path, str(self.card(tmp_path)), "--teams", "A")

    def test_previews_a_picture_of_the_joined_recording(self, tmp_path):
        chapters = recordings([probe(p) for p in videos(self.card(tmp_path))])[0]
        for at in (0.0, 3.0, 6.0, 99.0):
            assert import_match.frame_at(chapters, at, 32)[:2] == b"\xff\xd8"

    def test_finds_only_the_videos_in_the_camera_s_order(self, tmp_path):
        assert [p.name[-10:] for p in videos(self.card(tmp_path))] == ["0002_D.MP4", "0003_D.MP4", "0004_D.MP4"]


class TestConcatList:
    chapters = [Chapter(import_match.Path(f"/c/{k}.mp4"), 10.0, 0) for k in range(3)]

    def test_lists_every_chapter_without_a_cut(self):
        assert concat_list(self.chapters, None, None) == "".join(f"file '{import_match.Path(f'/c/{k}.mp4').resolve().as_posix()}'\n" for k in range(3))

    def test_leaves_out_the_chapters_outside_the_cut_and_cuts_inside_the_others(self):
        c = [import_match.Path(f"/c/{k}.mp4").resolve().as_posix() for k in range(3)]
        assert concat_list(self.chapters, 12.5, 25.0) == f"file '{c[1]}'\ninpoint 2.500\nfile '{c[2]}'\noutpoint 5.000\n"

    def test_previews_inside_the_chapter_holding_the_time(self, monkeypatch):
        asked = []
        monkeypatch.setattr(import_match.subprocess, "run", lambda command, **_: asked.append(command) or subprocess.CompletedProcess(command, 0, b"\xff\xd8"))
        for at in (12.5, 30.0):
            import_match.frame_at(self.chapters, at)
        assert [(c[c.index("-i") + 1], c[c.index("-ss") + 1]) for c in asked] == [(str(import_match.Path("/c/1.mp4")), "2.50"), (str(import_match.Path("/c/2.mp4")), "10.00")]

    def test_quotes_an_apostrophe(self):
        assert "it'\\''s" in concat_list([Chapter(import_match.Path("/it's.mp4"), 1.0, 0)], None, None)


class TestRecordings:
    @staticmethod
    def at(stamp, duration=290.0):
        return Chapter(import_match.Path(f"DJI_{stamp}_0001_D.MP4"), duration, 0)

    def test_chapters_following_each_other_are_one_recording(self):
        assert len(recordings([self.at("20261102210430", 289.9), self.at("20261102210921"), self.at("20261102211412")])) == 1

    def test_a_pause_starts_a_new_recording(self):
        assert [len(g) for g in recordings([self.at("20261102210430"), self.at("20261102220000")])] == [1, 1]

    def test_a_gopro_s_chapters_go_together_its_recordings_apart(self, tmp_path):
        # Its names count the chapter before the recording: in name order they mix.
        for name in ("GX010012", "GX010013", "GX020012", "GX020013", "GX030013"):
            (tmp_path / f"{name}.MP4").touch()
        found = recordings([Chapter(p, 700.0, 0) for p in videos(tmp_path)])
        assert [[c.path.stem for c in g] for g in found] == [["GX010012", "GX020012"], ["GX010013", "GX020013", "GX030013"]]

    def test_names_without_a_time_are_one_recording(self):
        chapters = [Chapter(import_match.Path("a.mp4"), 10.0, 0), Chapter(import_match.Path("b.mp4"), 10.0, 0)]
        assert len(recordings(chapters)) == 1


def test_names_the_match_by_the_date_given_and_refuses_one_that_is_no_date():
    chapters = [Chapter(import_match.Path("DJI_20261102210430_0001_D.MP4"), 10.0, 0)]

    assert import_match.named(chapters, ["A", "B"], "03/12/2026")[1] == "2026-12-03"
    assert import_match.named(chapters, ["A", "B"])[1] == "2026-11-02"
    with pytest.raises(ValueError):
        import_match.named(chapters, ["A", "B"], "garbage")


def test_finds_a_phone_s_videos_in_a_folder_as_a_camera_s(tmp_path):
    for name in ("IMG_0002.MOV", "IMG_0001.mp4", "notes.txt", ".hidden/IMG_0000.mov"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_bytes(b"")

    assert [p.name for p in videos(tmp_path)] == ["IMG_0001.mp4", "IMG_0002.MOV"]
