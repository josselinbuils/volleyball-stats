import time
from pathlib import Path

import pytest

from volleyball_stats import decode, jerseys, match as pipeline, web
from volleyball_stats.match import busiest, in_rallies, read_jerseys, report, review_page, settled_teams, side_by_side, slow_run_reasons, unseen_serves
from volleyball_stats.players import Row


class TestSlowRunReasons:
    def test_none_at_normal_priority_on_a_quiet_machine(self):
        assert slow_run_reasons(0, 6.0, 12) == []

    def test_names_a_low_priority_and_a_busy_machine(self):
        low, busy = slow_run_reasons(5, 28.0, 12)

        assert "nice 5" in low and "no_bg_nice" in low
        assert "28.0" in busy

    def test_lists_the_busiest_processes_first(self):
        shares = [float(line.split("%")[0].replace(",", ".")) for line in busiest(3)]

        assert len(shares) == 3 and shares == sorted(shares, reverse=True)


class TestUnseenServes:
    def test_a_window_with_no_serve_gets_the_one_of_the_player_deepest_behind_the_end_line(self):
        def row(track, x, box):
            return Row(100, track, box, 0.9, (0.0, 0.0), (x, 0.0), "left")

        rows = [row(1, -10.0, (10, 50, 30, 120)), row(2, -11.0, (40, 60, 60, 130)), row(3, -5.0, (100, 50, 120, 120))]
        windows = [(90, 400), (500, 800)]
        typed = [(150, 300, 100, "pass", "right"), (520, 0, 0, "serve", "left")]

        found, added = unseen_serves(windows, typed, [130], [(100, 400, -1), (510, 800, -1)], rows, 50.0)

        assert added == [(100, 50, 60)]
        assert found == windows

    def test_none_where_nobody_stands_behind_the_end_line(self):
        rows = [Row(100, 1, (10, 50, 30, 120), 0.9, (0.0, 0.0), (-5.0, 0.0), "left")]

        assert unseen_serves([(90, 400)], [], [], [(100, 400, -1)], rows, 50.0) == ([(90, 400)], [])


class TestTrack:
    def test_stopped_as_it_ends_it_leaves_neither_track_alone(self, tmp_path, monkeypatch):
        (tmp_path / "v.mp4").touch()
        rows = [Row(0, 1, (10, 50, 30, 120), 0.9, (20.0, 120.0), (-5.0, 0.0), "left")]
        monkeypatch.setattr(pipeline, "tracked", lambda *_, **__: iter([((1.0, 2.0), rows)]))
        monkeypatch.setattr(pipeline.players, "make_tracker", lambda fps: None)
        monkeypatch.setattr(pipeline.resume, "stamp", lambda *_: "k")
        monkeypatch.setattr(pipeline.resume, "start", lambda *_: None)
        kept, players = pipeline.write_csv, tmp_path / "players.csv"
        track = lambda: pipeline.track(tmp_path / "v.mp4", None, 50.0, tmp_path / "ball.csv", players)  # noqa: E731

        def stopped(*_):
            raise KeyboardInterrupt

        monkeypatch.setattr(pipeline, "write_csv", stopped)
        with pytest.raises(KeyboardInterrupt):
            track()
        assert [p.name for p in tmp_path.iterdir()] == ["v.mp4"]

        monkeypatch.setattr(pipeline, "write_csv", kept)
        track()
        assert players.exists() and (tmp_path / "ball.csv").exists()


class TestInRallies:
    def test_keeps_frames_inside_a_window_started_early(self):
        assert in_rallies([5, 8, 25, 31, 50, 70], [(10, 30), (60, 65)], lead=2) == [8, 25]


class TestReport:
    def test_summarizes_rallies_actions_and_timings(self):
        typed = [(10, 0, 0, "serve", "left"), (20, 0, 0, "pass", "right"), (650, 0, 0, "serve", "right")]

        text = report(Path("m.mp4"), 30.0, 18000, [(0, 300), (600, 1200)], typed, [15], {"ball": 120.0})

        assert "- Duration: 10.0 min" in text
        assert "- Rallies: 2, ball in play 0.5 min (5%), median rally 15.0 s" in text
        assert "- Contacts in rallies: 3, 1.5 per rally" in text
        assert "| serve | 1 | 1 |" in text and "| pass | 0 | 1 |" in text
        assert "ball 2.0 min" in text

    def test_splits_by_side_without_teams_and_says_teams_need_the_players(self):
        text = report(Path("m.mp4"), 30.0, 300, [], [], [], {})

        assert "| Action | Left of the net | Right of the net |" in text
        assert "Teams need the player tracks (--players)" in text
        assert "Player tracks" not in text

    def test_splits_by_team_with_a_section_per_set(self):
        typed = [(10, 0, 0, "serve", "left"), (20, 0, 0, "pass", "right"), (650, 0, 0, "serve", "left"), (660, 0, 0, "attack", "right")]

        text = report(Path("m.mp4"), 30.0, 18000, [(0, 300), (600, 1200)], typed, [], {}, {"Bègles": 7, "Team 2": 6}, ["Bègles", "Team 2"], [1, 2, 2, 1], [1, 2])

        assert "- Player tracks: 7 Bègles, 6 Team 2" in text
        assert "- Sets: 2" in text
        assert "| Action | Bègles | Team 2 |" in text and "| serve | 1 | 1 |" in text
        assert "Left of the net" not in text and "--players" not in text
        set_2 = text[text.index("## Set 2") :]
        assert "- Rallies: 1, contacts: 2" in set_2 and "| serve | 0 | 1 |" in set_2 and "| attack | 1 | 0 |" in set_2

    def test_has_no_set_sections_for_a_single_set(self):
        assert "## Set" not in report(Path("m.mp4"), 30.0, 300, [(0, 30)], [], [], {}, {}, ["A", "B"], [], [1])

    def test_handles_a_video_without_rallies(self):
        assert "- Rallies: 0, ball in play 0.0 min (0%)\n" in report(Path("m.mp4"), 30.0, 300, [], [], [], {})

    def test_heads_with_the_default_title_built_from_the_tables_names_and_the_date(self):
        text = report(Path("m.mp4"), 30.0, 300, [], [], [], {}, {}, ["ASPOM Bègles", "Team 2"], [], [], "2016-12-21")

        assert text.startswith("# Match ASPOM Bègles vs Team 2 · 21 December 2016\n")
        assert "| Action | ASPOM Bègles | Team 2 |" in text
        assert report(Path("m.mp4"), 30.0, 300, [], [], [], {}, {}, ["A", "B"], [], []).startswith("# Match A vs B\n")

    def test_heads_with_a_typed_title_or_the_video_name_without_teams(self):
        assert report(Path("m.mp4"), 30.0, 300, [], [], [], {}, {}, ["A", "B"], [], [], "2026-11-02", "Finale").startswith("# Finale · 2 November 2026\n")
        assert report(Path("m.mp4"), 30.0, 300, [], [], [], {}).startswith("# m\n")


class TestReadJerseys:
    def run(self, out, monkeypatch, height):
        reads = []
        monkeypatch.setattr(decode, "size", lambda video: (height * 16 // 9, height))
        monkeypatch.setattr(jerseys, "read", lambda match, video, share=None: reads.append(match) or [(5, 1, 25)])
        read_jerseys(out, out / "video.mp4")
        return reads

    def test_reads_sharp_footage_once(self, tmp_path, monkeypatch):
        assert self.run(tmp_path, monkeypatch, 2160) == [tmp_path]
        assert "25" in (tmp_path / jerseys.FILE).read_text(encoding="utf-8")
        assert self.run(tmp_path, monkeypatch, 2160) == []

    def test_leaves_small_footage_alone(self, tmp_path, monkeypatch):
        assert self.run(tmp_path, monkeypatch, 720) == []
        assert not (tmp_path / jerseys.FILE).exists()


class TestSettledTeams:
    def run(self, starts, sets):
        assigned, settling = [], []

        def assign(known):
            assigned.append(known)
            return f"sides {len(assigned)}"

        def settle(found):
            settling.append(found)
            return {"sets": sets}

        return settled_teams(assign, settle, starts), assigned, settling

    def test_finds_the_sides_again_with_set_starts_given_during_the_run(self):
        (found, settled), assigned, settling = self.run(None, ["0:00", "29:00"])

        assert assigned == [None, [0.0, 1740.0]]
        assert found == "sides 2" and settled == {"sets": ["0:00", "29:00"]}
        assert settling == ["sides 1", "sides 2"]

    def test_finds_them_once_when_the_set_starts_were_known(self):
        (found, _), assigned, settling = self.run([0.0, 1740.0], ["0:00", "29:00"])

        assert assigned == [[0.0, 1740.0]] and found == "sides 1" and settling == ["sides 1"]


class TestReviewPage:
    def test_makes_the_page_of_the_match(self, tmp_path, monkeypatch):
        made = []
        monkeypatch.setattr(web, "review_page", lambda *args, **kw: made.append(args))

        review_page(tmp_path, tmp_path / "video.mp4", tmp_path / "court.json")

        assert made == [(tmp_path, tmp_path / "video.mp4", tmp_path / "court.json")]

    def test_a_failure_only_warns_the_run_is_kept(self, tmp_path, monkeypatch, capsys):
        def fail(*args, **kw):
            raise ValueError("no pictures")

        monkeypatch.setattr(web, "review_page", fail)

        review_page(tmp_path, tmp_path / "video.mp4", tmp_path / "court.json")

        assert "no pictures" in capsys.readouterr().err


class TestSideBySide:
    @staticmethod
    def batched(frames):
        # Like the ball's step: results come in bursts, after their frames.
        held = []
        for f in frames:
            held.append(f * 10)
            if len(held) == 5:
                yield from held
                held.clear()
        yield from held

    def test_each_frames_results_together_in_order(self):
        out = list(side_by_side(iter(range(23)), [lambda fs: (f + 1 for f in fs), self.batched]))

        assert out == [(f + 1, f * 10) for f in range(23)]

    def test_a_steps_error_is_raised(self):
        def broken(frames):
            for f in frames:
                if f == 7:
                    raise ValueError("broken")
                yield f

        with pytest.raises(ValueError, match="broken"):
            list(side_by_side(iter(range(50)), [lambda fs: iter(fs), broken]))

    def test_stopping_early_ends_the_frames(self):
        closed = []

        def frames():
            try:
                yield from range(10_000)
            finally:
                closed.append(True)

        out = side_by_side(frames(), [lambda fs: iter(fs), self.batched])
        assert [next(out) for _ in range(3)] == [(0, 0), (1, 10), (2, 20)]
        out.close()
        for _ in range(50):
            if closed:
                break
            time.sleep(0.05)
        assert closed
