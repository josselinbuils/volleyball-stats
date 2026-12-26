import json
import os

import pytest

from volleyball_stats import learn
from volleyball_stats.learn import from_answers, from_checked, near, record, report


class TestRecord:
    def test_the_replaced_scores_are_kept_with_the_run(self, tmp_path, monkeypatch):
        monkeypatch.setattr(learn, "scores", lambda *_, **__: {"who": (3, 4)})
        record(tmp_path, tmp_path, tmp_path)
        record(tmp_path, tmp_path, tmp_path, {"who": (2, 4)})
        first, second = json.loads((tmp_path / "learn.json").read_text(encoding="utf-8"))
        assert "before" not in first
        assert second["before"] == {"who": [2, 4]}


class TestNear:
    def test_within(self):
        assert near(100, [80, 104, 130], 5) == 104
        assert near(100, [80, 130], 5) is None


class TestReport:
    def test_change_shown(self):
        text = report({"a": (3, 5), "b": (1, 2)}, {"a": [2, 5], "b": [1, 2]})
        assert "3/5  (was 2/5)" in text
        assert "was" not in text.splitlines()[1]


class TestFromAnswers:
    def test_scores(self, tmp_path):
        (tmp_path / "identity_answers.json").write_text(json.dumps({
            "touch": [{"frame": 100, "team": 1, "identity": 3, "name": None}, {"frame": 300, "team": 2, "identity": None, "name": None}],
            "added": [{"start": 90, "frame": 205, "team": 1, "type": "set"}, {"start": 90, "frame": 400, "team": 1, "type": "set"}],
            "action": [{"frame": 100, "type": "pass"}],
            "rally": [{"start": 90, "play": True}, {"start": 500, "play": False}],
        }), encoding="utf-8")
        (tmp_path / "actions.csv").write_text("frame,type,team,identity\n100,pass,1,3\n200,set,1,4\n", encoding="utf-8")
        (tmp_path / "rallies.csv").write_text("start_frame,end_frame\n90,450\n", encoding="utf-8")
        (tmp_path / "identities.csv").write_text("track,start_frame,end_frame,team,identity\n", encoding="utf-8")

        out = from_answers(tmp_path, 50.0)

        assert out["attribution: answered touches"] == (1, 1)
        assert out["contacts: added touches found"] == (1, 2)
        assert out["contacts: false ones gone"] == (1, 1)
        assert out["actions: types set"] == (1, 1)
        assert out["rallies: kept"] == (1, 1)
        assert out["rallies: dropped"] == (1, 1)


class TestFromChecked:
    def test_bounces_after_the_rallys_end_leave_both_sides(self, tmp_path, monkeypatch):
        monkeypatch.setattr(learn, "players", lambda _: ([], {}))
        (tmp_path / "identity_answers.json").write_text(json.dumps({"log": [{"checked": [90]}]}), encoding="utf-8")
        # The pipeline's touch at 2 s and its bounce after the end (3 s), the review's the same.
        (tmp_path / "actions.csv").write_text("frame,type,team,identity\n100,pass,1,3\n175,floor,,\n", encoding="utf-8")
        page = {"rallies": [{"key": 90, "start": 1.8, "end": 3.0}], "people": {}, "contacts": [{"rally": 0, "t": 2.0, "type": "pass"}, {"rally": 0, "t": 3.5, "type": "floor"}]}

        out = from_checked(tmp_path, page, 50.0)

        assert out["checked: touches found"] == (1, 1)
        assert out["checked: pipeline touches kept"] == (1, 1)


class TestAnswered:
    def test_the_answered_matches_with_their_video(self, tmp_path, monkeypatch):
        monkeypatch.setattr(learn, "ROOT", tmp_path)
        (tmp_path / "a.mp4").touch()
        for name, answered, video in (("one", True, "a.mp4"), ("other", True, "a.mp4"), ("unanswered", False, "a.mp4"), ("no_video", True, "gone.mp4")):
            folder = tmp_path / "matches" / name
            folder.mkdir(parents=True)
            (folder / "source.json").write_text(json.dumps({"video": video, "court": "c.json"}), encoding="utf-8")
            if answered:
                (folder / "identity_answers.json").write_text("{}", encoding="utf-8")

        assert learn.answered(tmp_path / "matches") == [os.pathsep.join(map(str, (tmp_path / "matches" / n, tmp_path / "a.mp4", tmp_path / "c.json"))) for n in ("one", "other")]


class TestUpdate:
    def test_trains_once_then_brings_each_match_waiting_up_to_date(self, tmp_path, monkeypatch):
        a, b, c = (tmp_path / "matches" / n for n in "abc")
        for m in (a, b, c):
            m.mkdir(parents=True)
        done = []
        # The training makes `b` wait too; `c` is fully checked: only measured.
        found = iter([[(a, a, a), (c, c, c)], [(a, a, a), (b, b, b), (c, c, c)]])
        monkeypatch.setattr(learn, "waiting", lambda outputs: next(found))
        monkeypatch.setattr(learn, "train", lambda outputs, share=None: done.append("training"))
        monkeypatch.setattr(learn, "rerun", lambda m, v, court, on_share, update: done.append(f"rerun {m.name}"))
        monkeypatch.setattr(learn, "measured", lambda m, v, court, update, share=None: done.append(f"measured {m.name}"))
        monkeypatch.setattr(learn, "play_due", lambda m: False)
        monkeypatch.setattr(learn.review, "rebuilt", lambda m, v, court: done.append(f"pages {m.name}"))
        monkeypatch.setattr(learn.web, "page_data", lambda site: site.parent.name)
        monkeypatch.setattr(learn.review_answers, "reviewed", lambda page, log: page == "c")

        learn.update(tmp_path / "matches")

        assert done == ["training", "rerun a", "pages a", "rerun b", "pages b", "measured c"]

    def test_the_trainings_a_checked_match_brings_are_planned_from_the_start(self, tmp_path, monkeypatch, capsys):
        a, c = (tmp_path / "matches" / n for n in "ac")
        for m in (a, c):
            m.mkdir(parents=True)
        done = []
        monkeypatch.setattr(learn, "waiting", lambda outputs: [(a, a, a), (c, c, c)])
        monkeypatch.setattr(learn, "train", lambda outputs, share=None: done.append("training"))
        monkeypatch.setattr(learn, "rerun", lambda m, v, court, on_share, update: done.append(f"rerun {m.name}"))
        monkeypatch.setattr(learn, "measured", lambda m, v, court, update, share=None: done.append(f"measured {m.name}"))
        monkeypatch.setattr(learn, "play_due", lambda m: True)
        monkeypatch.setattr(learn, "gesture_due", lambda m: False)
        monkeypatch.setattr(learn, "train_play", lambda m, share=None: done.append(f"play {m.name}"))
        monkeypatch.setattr(learn.review, "rebuilt", lambda m, v, court: None)
        monkeypatch.setattr(learn.web, "page_data", lambda site: site.parent.name)
        monkeypatch.setattr(learn.review_answers, "reviewed", lambda page, log: page == "c")

        learn.update(tmp_path / "matches")

        assert done == ["training", "rerun a", "measured c", "play c"]
        # From its first second the time left counts the play model's training: 120 + 2 x 900 + 2100.
        first = next(line for line in capsys.readouterr().out.splitlines() if line.startswith(learn.jobs.PROGRESS))
        assert first.endswith(" left=4020")

    def test_only_the_match_named_after_the_same_training(self, tmp_path, monkeypatch):
        a, b = (tmp_path / "matches" / n for n in "ab")
        done = []
        monkeypatch.setattr(learn, "waiting", lambda outputs: [(a, a, a), (b, b, b)])
        monkeypatch.setattr(learn, "train", lambda outputs, share=None: done.append("training"))
        monkeypatch.setattr(learn, "rerun", lambda m, v, court, on_share, update: done.append(f"rerun {m.name}"))
        monkeypatch.setattr(learn, "play_due", lambda m: False)
        monkeypatch.setattr(learn.review, "rebuilt", lambda m, v, court: done.append(f"pages {m.name}"))
        monkeypatch.setattr(learn.web, "page_data", lambda site: None)
        monkeypatch.setattr(learn.review_answers, "reviewed", lambda page, log: False)
        monkeypatch.setattr(learn.review_answers, "load_log", lambda path: [])
        (tmp_path / "matches").mkdir()

        learn.update(tmp_path / "matches", "b")

        assert done == ["training", "rerun b", "pages b"]

    def test_a_match_that_fails_leaves_the_others_their_update(self, tmp_path, monkeypatch):
        a, b = (tmp_path / "matches" / n for n in "ab")
        done = []

        def rerun(m, v, court, on_share, update):
            if m == a:
                raise RuntimeError("no ball seen")
            done.append(m.name)

        (tmp_path / "matches").mkdir()
        monkeypatch.setattr(learn, "waiting", lambda outputs: [(a, a, a), (b, b, b)])
        monkeypatch.setattr(learn, "train", lambda outputs, share=None: None)
        monkeypatch.setattr(learn, "rerun", rerun)
        monkeypatch.setattr(learn.review, "rebuilt", lambda m, v, court: None)
        monkeypatch.setattr(learn.web, "page_data", lambda site: None)
        monkeypatch.setattr(learn.review_answers, "reviewed", lambda page, log: False)
        with pytest.raises(SystemExit, match="a: no ball seen"):
            learn.update(tmp_path / "matches")
        assert done == ["b"]

    def test_nothing_when_the_match_named_is_up_to_date(self, tmp_path, monkeypatch):
        a = tmp_path / "a"
        monkeypatch.setattr(learn, "waiting", lambda outputs: [(a, a, a)])
        monkeypatch.setattr(learn, "train", lambda outputs, share=None: pytest.fail("trained"))

        learn.update(tmp_path, "b")

    def test_nothing_when_every_match_is_up_to_date(self, tmp_path, monkeypatch):
        monkeypatch.setattr(learn, "waiting", lambda outputs: [])
        monkeypatch.setattr(learn, "train", lambda outputs, share=None: pytest.fail("trained"))

        learn.update(tmp_path)


class TestRerunTold:
    def test_tells_the_pipeline_s_share_and_its_step_s(self, tmp_path, monkeypatch):
        import subprocess

        match = tmp_path / "m"
        match.mkdir()
        (match / "rallies.csv").write_text("", encoding="utf-8")

        class Stopped:
            # Its steps told, then stopped: what comes after the pipeline is not this test's.
            args, returncode = ["match"], 1

            def __init__(self, *_, **__):
                self.stdout = iter(["::stage wrists\n", "::progress 0.3000 part=0.500 left=12\n", "::stage teams\n", "::progress 0.4000 part= left=9\n"])

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

        monkeypatch.setattr(learn, "scores", lambda *_, **__: {})
        monkeypatch.setattr(learn.subprocess, "Popen", Stopped)
        steps, whole, own = [], [], []
        with pytest.raises(subprocess.CalledProcessError):
            learn.rerun(match, tmp_path / "v.mp4", tmp_path / "c.json", steps.append, whole.append, on_part=own.append)
        # A step that counts nothing yet tells no share of its own: the review's bar holds.
        assert (steps, whole, own) == (["wrists", "teams"], [0.3, 0.4], [0.5])


class TestRerunFailed:
    def test_a_failed_rerun_keeps_the_windows_the_answers_name(self, tmp_path, monkeypatch):
        # The pipeline writes its rallies, then fails (a stage out of memory, stopped): the next rerun moves the answers
        # from the windows they were given on, not from the half-done run's.
        import subprocess

        match = tmp_path / "m"
        match.mkdir()
        (match / "rallies.csv").write_text("original", encoding="utf-8")

        class Failed:
            args, returncode, stdout = ["match"], 1, iter([])

            def __init__(self, *_, **__):
                (match / "rallies.csv").write_text("new", encoding="utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

        monkeypatch.setattr(learn, "scores", lambda *_, **__: {})
        monkeypatch.setattr(learn.subprocess, "Popen", Failed)
        for _ in range(2):
            with pytest.raises(subprocess.CalledProcessError):
                learn.rerun(match, tmp_path / "v.mp4", tmp_path / "c.json")
        assert (match / "before-rerun" / "rallies.csv").read_text(encoding="utf-8") == "original"
        # Put back: with the touches and points of before, it is them the review and the pages read.
        assert (match / "rallies.csv").read_text(encoding="utf-8") == "original" and not (match / "before-rerun" / "pending").exists()

    def test_answers_moved_but_the_tables_not_kept_come_back_with_them(self, tmp_path, monkeypatch):
        # The disk fills up once the answers name the new rallies: the old ones put back need the answers of before.
        match = tmp_path / "m"
        match.mkdir()
        window = lambda start: f"start_frame,end_frame\n{start},{start + 500}\n"  # noqa: E731
        (match / "rallies.csv").write_text(window(2000), encoding="utf-8")
        log = {"log": [{"id": "edit:1", "checked": [2000]}]}
        (match / "identity_answers.json").write_text(json.dumps(log), encoding="utf-8")

        class Run:
            args, returncode, stdout = ["match"], 0, iter([])

            def __init__(self, *_, **__):
                (match / "rallies.csv").write_text(window(2060), encoding="utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

        kept = learn.keep

        def full(folder):
            if (match / "rallies.csv").read_text(encoding="utf-8") != window(2000):
                raise OSError("disk full")
            kept(folder)

        monkeypatch.setattr(learn, "keep", full)
        monkeypatch.setattr(learn, "scores", lambda *_, **__: {})
        monkeypatch.setattr(learn.subprocess, "Popen", Run)
        monkeypatch.setattr(learn.decode, "fps", lambda video: 50.0)
        with pytest.raises(OSError):
            learn.rerun(match, tmp_path / "v.mp4", tmp_path / "c.json")
        assert (match / "rallies.csv").read_text(encoding="utf-8") == window(2000)
        assert json.loads((match / "identity_answers.json").read_text(encoding="utf-8")) == log

    def test_one_killed_part_way_is_put_back_as_the_match_opens(self, tmp_path):
        (tmp_path / "before-rerun").mkdir()
        for name in ("rallies.csv", "points.csv"):
            (tmp_path / name).write_text("before", encoding="utf-8")
        learn.keep(tmp_path)
        (tmp_path / "before-rerun" / "pending").touch()
        (tmp_path / "rallies.csv").write_text("after", encoding="utf-8")

        learn.put_back(tmp_path)
        assert (tmp_path / "rallies.csv").read_text(encoding="utf-8") == "before"
        # Once: what changed since stays.
        (tmp_path / "points.csv").write_text("applied", encoding="utf-8")
        learn.put_back(tmp_path)
        assert (tmp_path / "points.csv").read_text(encoding="utf-8") == "applied"

    def test_stopped_once_the_answers_moved_the_next_one_moves_them_from_there(self, tmp_path, monkeypatch):
        # The rally starts at 2000, then 2060 on a run whose page fails, then 2130: the answers and the comments end there.
        match = tmp_path / "m"
        (match / "review").mkdir(parents=True)
        window = lambda start: f"start_frame,end_frame\n{start},{start + 500}\n"  # noqa: E731
        (match / "rallies.csv").write_text(window(2000), encoding="utf-8")
        (match / "identity_answers.json").write_text(json.dumps({"log": [{"id": "edit:1", "checked": [2000]}]}), encoding="utf-8")
        (match / "rally_comments.json").write_text(json.dumps({"2000": "seen"}), encoding="utf-8")
        (match / "review" / "data.js").write_text(f"window.MATCH = {json.dumps({'fps': 50, 'rallies': [{'key': 2000, 'start': 40.0, 'end': 50.0, 'set': 1}], 'contacts': []})};\n", encoding="utf-8")
        starts = iter([2060, 2130])

        class Run:
            args, returncode, stdout = ["match"], 0, iter([])

            def __init__(self, *_, **__):
                (match / "rallies.csv").write_text(window(next(starts)), encoding="utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

        def fails(*_):
            raise OSError("disk full")

        monkeypatch.setattr(learn, "scores", lambda *_, **__: {})
        monkeypatch.setattr(learn, "record", lambda *_: {})
        monkeypatch.setattr(learn.subprocess, "Popen", Run)
        monkeypatch.setattr(learn.decode, "fps", lambda video: 50.0)
        monkeypatch.setattr("volleyball_stats.rekey.carry_reports", fails)
        with pytest.raises(OSError):
            learn.rerun(match, tmp_path / "v.mp4", tmp_path / "c.json")
        monkeypatch.setattr("volleyball_stats.rekey.carry_reports", lambda *_: 0)
        learn.rerun(match, tmp_path / "v.mp4", tmp_path / "c.json")
        assert json.loads((match / "identity_answers.json").read_text(encoding="utf-8"))["log"][0]["checked"] == [2130]
        assert json.loads((match / "rally_comments.json").read_text(encoding="utf-8")) == {"2130": "seen"}
        # A comment moves without any answer.
        (match / "identity_answers.json").unlink()
        starts = iter([2190])
        learn.rerun(match, tmp_path / "v.mp4", tmp_path / "c.json")
        assert json.loads((match / "rally_comments.json").read_text(encoding="utf-8")) == {"2190": "seen"}
