import json
import os

from volleyball_stats import trainings


def right(wrong: int, of: int = 100) -> list[bool]:
    """A hundred answers, the first `wrong` ones wrong."""
    return [k >= wrong for k in range(of)]


class TestRename:
    def test_a_match_renamed_stays_one_the_weights_know(self, tmp_path):
        folder = tmp_path / "learned" / "play"
        kept = trainings.previous(tmp_path, "play")
        for path in (folder / trainings.TRAINED, kept / trainings.TRAINED, folder / trainings.REFUSED):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"matches": {"old": "1", "other": "2"}, "held": 3}), encoding="utf-8")

        trainings.rename(tmp_path, "old", "new")

        for path in (folder / trainings.TRAINED, kept / trainings.TRAINED, folder / trainings.REFUSED):
            assert json.loads(path.read_text(encoding="utf-8")) == {"matches": {"new": "1", "other": "2"}, "held": 3}
        (folder / trainings.REFUSED).unlink()
        assert trainings.due({"new": "1", "other": "3"}, trainings.trained(folder, 1)["matches"], folder)


class TestWorse:
    def test_when_the_other_wins_more_of_the_answers_they_differ_on_than_chance_gives(self):
        assert trainings.worse(right(5), right(0))
        assert not trainings.worse(right(4), right(0))
        assert not trainings.worse(right(0), right(5))
        # 12 answers lost, 4 won back: 8 apart for 16 that differ, twice chance's 4.
        assert not trainings.worse(right(12), [k < 96 for k in range(100)])
        assert trainings.worse(right(13), [k < 96 for k in range(100)])

    def test_never_on_a_handful_of_answers(self):
        assert not trainings.worse([False] * 4, [True] * 4)
        assert not trainings.worse([], [])

    def test_never_with_as_many_right(self):
        # Worse in nine blocks by one answer, better in one by ten.
        new = [k % 10 > 0 for k in range(90)] + [True] * 10
        old = [True] * 90 + [False] * 10
        assert not trainings.worse(new, old, block=10)
        assert trainings.worse(new, [True] * 100, block=10)

    def test_answers_spoiled_together_count_once(self):
        assert not trainings.worse(right(40), right(0), block=10)
        assert trainings.worse(right(50), right(0), block=10)


class TestKnown:
    def known(self, tmp_path, in_place: dict, aside: dict) -> list[str]:
        folder = tmp_path / "learned" / "play"
        about = {folder: in_place, trainings.previous(tmp_path, "play"): aside}
        return list(trainings.known(tmp_path, "play", folder, about.get, "b"))

    def test_the_weights_in_place_and_the_ones_aside_that_never_saw_the_match(self, tmp_path):
        assert self.known(tmp_path, {"matches": {"a": ""}}, {"matches": {}}) == ["current", "previous"]
        assert self.known(tmp_path, {"matches": {"a": ""}}, {"matches": {"b": ""}}) == ["current"]
        assert self.known(tmp_path, {"matches": {"a": ""}}, {}) == ["current"]

    def test_none_once_the_ones_in_place_saw_it_or_without_any(self, tmp_path):
        assert self.known(tmp_path, {"matches": {"b": ""}}, {"matches": {}}) == []
        assert self.known(tmp_path, {}, {"matches": {}}) == []


class TestSettle:
    def settle(self, tmp_path, passed: bool = True, new: int = 10, **wrong: int) -> bool:
        """A training wrong on `new` answers of a hundred, the weights of `wrong` (by their KNOWN name) on theirs."""
        hits = {name: right(count) for name, count in {"new": new, **wrong}.items()}
        return trainings.settle(tmp_path, "play", tmp_path / "learned" / "play", "b", 80, hits, passed, told=lambda _: None)

    def weights(self, tmp_path):
        """Weights in place ("newer") and the ones they replaced kept aside ("older")."""
        model = tmp_path / "learned" / "play" / "model"
        model.parent.mkdir(parents=True)
        model.write_text("older")
        os.utime(model, (1, 1))
        trainings.keep([model], trainings.previous(tmp_path, "play"))
        model.write_text("newer")
        return model

    def test_a_training_replaces_the_weights_when_it_passed_its_own_check(self, tmp_path):
        assert self.settle(tmp_path)
        assert not self.settle(tmp_path, passed=False)

    def test_not_when_it_clearly_loses_to_the_weights_in_place(self, tmp_path):
        assert self.settle(tmp_path, current=6)
        assert not self.settle(tmp_path, current=5)

    def test_every_verdict_is_kept_as_counts(self, tmp_path):
        self.settle(tmp_path)
        self.settle(tmp_path, current=5)

        first, second = trainings.history(tmp_path)
        assert first == {"time": first["time"], "model": "play", "held": "b", "of": 100, "none": 80, "new": 90, "kept": True}
        assert (second["kept"], second["current"]) == (False, 95)

    def test_the_weights_of_before_come_back_as_new_when_those_in_place_clearly_lose_to_them(self, tmp_path):
        model = self.weights(tmp_path)

        assert self.settle(tmp_path, current=15, previous=10)

        assert model.read_text() == "older" and model.stat().st_mtime > 1
        assert not trainings.previous(tmp_path, "play").exists()
        assert trainings.history(tmp_path)[-1]["restored"]

    def test_then_the_training_is_told_from_them(self, tmp_path):
        self.weights(tmp_path)

        assert not self.settle(tmp_path, current=15, previous=5)

    def test_they_stay_aside_while_those_in_place_do_not_clearly_lose(self, tmp_path):
        model = self.weights(tmp_path)

        assert self.settle(tmp_path, current=12, previous=8)

        assert model.read_text() == "newer" and (trainings.previous(tmp_path, "play") / "model").read_text() == "older"
        assert "restored" not in trainings.history(tmp_path)[-1]


class TestSources:
    def test_not_a_video_too_small_for_the_models_to_run_on(self, tmp_path, monkeypatch):
        for name in ("big", "small"):
            (tmp_path / name).mkdir()
            (tmp_path / f"{name}.mp4").touch()
            (tmp_path / name / "source.json").write_text(json.dumps({"video": str(tmp_path / f"{name}.mp4")}), encoding="utf-8")
        monkeypatch.setattr(trainings.decode, "size", lambda video: (3840, 2160) if video.stem == "big" else (1920, 1080))
        assert [m.name for m, _ in trainings.sources(tmp_path / "big", lambda folder: True)] == ["big"]
