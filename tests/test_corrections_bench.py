import importlib.util
import json
import sys
from pathlib import Path

import pytest

from volleyball_stats import ranker, unseen

spec = importlib.util.spec_from_file_location("corrections_bench", Path(__file__).parents[1] / "benchmarks/corrections/bench.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


def test_one_pipeline_touch_never_stands_for_two_of_the_review_s():
    # Two truth touches 4 frames apart, one pipeline touch between: the nearer takes it, the other is an add.
    assert bench.pair([100, 104], [103], 10) == {1: 0}


def test_the_nearest_pairs_go_first_whatever_the_order():
    assert bench.pair([100, 110], [108, 101], 10) == {0: 1, 1: 0}
    assert bench.pair([100], [200], 10) == {}


class TestRun:
    @staticmethod
    def asked(tmp_path, monkeypatch, *arguments) -> dict:
        """The weights a run asked with `arguments` reads: the environment its pipeline starts with."""
        match = tmp_path / "matches" / "m"
        (match / "review").mkdir(parents=True)
        (match / "identity_answers.json").write_text("{}", encoding="utf-8")
        (match / "review" / "data.js").touch()
        (match / "source.json").write_text(json.dumps({"video": "v.mp4", "court": "c.json"}), encoding="utf-8")
        monkeypatch.setattr(bench, "MATCHES", tmp_path / "matches")
        monkeypatch.setattr(bench, "BASE", tmp_path / "runs")
        # Set then deleted: put back as they were once the test ends.
        for variable in (ranker.OVERRIDE, unseen.OVERRIDE):
            monkeypatch.setenv(variable, "")
            monkeypatch.delenv(variable)
        found = {}

        class Started(Exception):
            pass

        def rerun(*_):
            found.update({v: bench.os.environ.get(v) for v in (ranker.OVERRIDE, unseen.OVERRIDE)})
            raise Started

        monkeypatch.setattr(bench.learn, "rerun", rerun)
        monkeypatch.setattr(bench.os, "chdir", lambda _: None)
        monkeypatch.setattr(sys, "argv", ["bench.py", "run", "r", *arguments])
        with pytest.raises(Started):
            bench.main()
        return found

    def test_nothing_changes_unless_asked(self, tmp_path, monkeypatch):
        assert self.asked(tmp_path, monkeypatch) == {ranker.OVERRIDE: None, unseen.OVERRIDE: None}

    def test_without_the_unseen_touches_and_with_the_order_fit_without_the_match(self, tmp_path, monkeypatch):
        (tmp_path / "m.json").write_text("{}", encoding="utf-8")

        assert self.asked(tmp_path, monkeypatch, "--no-unseen", "--order", str(tmp_path)) == {ranker.OVERRIDE: str(tmp_path.resolve()), unseen.OVERRIDE: unseen.OFF}

    def test_refused_without_the_match_s_order(self, tmp_path, monkeypatch):
        with pytest.raises(SystemExit, match="no order for m"):
            self.asked(tmp_path, monkeypatch, "--order", str(tmp_path))

    @staticmethod
    def earlier(tmp_path, tracks: str) -> None:
        """A match on the tracks "a", and an earlier run of it on `tracks`, the wrists it read kept."""
        for folder, players in ((tmp_path / "matches/m", "a"), (tmp_path / "runs/m/runs/before/m", tracks)):
            folder.mkdir(parents=True)
            (folder / "players.csv").write_text(players, encoding="utf-8")
        (folder / "wrists.json").write_text("read", encoding="utf-8")

    def test_starts_from_what_an_earlier_run_read(self, tmp_path, monkeypatch):
        self.earlier(tmp_path, "a")

        self.asked(tmp_path, monkeypatch, "--caches", "before")

        assert (tmp_path / "runs/m/runs/r/m/wrists.json").read_text(encoding="utf-8") == "read"

    def test_refused_on_other_player_tracks(self, tmp_path, monkeypatch):
        self.earlier(tmp_path, "b")

        with pytest.raises(SystemExit, match="other player tracks"):
            self.asked(tmp_path, monkeypatch, "--caches", "before")

        assert not (tmp_path / "runs/m/runs/r").exists()

    def test_refused_without_the_run(self, tmp_path, monkeypatch):
        with pytest.raises(SystemExit, match="No run 'before' of m"):
            self.asked(tmp_path, monkeypatch, "--caches", "before")
