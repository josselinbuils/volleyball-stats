import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from volleyball_stats import ranker, trainings

spec = importlib.util.spec_from_file_location("ranker_bench", Path(__file__).parents[1] / "benchmarks/attribution/ranker.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)

# An order crediting the candidate with the bigger second feature, the right one of `touches`, and its opposite.
GOOD, BAD = ({"sizes": [2, 1, 1], "net": [[0.0, 0.0], [0.0], [0.0], [0.0], [0.0, sign]], "mean": [0.0, 0.0], "std": [1.0, 1.0]} for sign in (1.0, -1.0))


def touches(match: str, right=np.argmax, count: int = bench.NEW) -> list[dict]:
    """Touches of `match` as the training reads them, the rule crediting the first candidate."""
    rng = np.random.default_rng(len(match))
    found = []
    for _ in range(count):
        x = np.hstack([rng.normal(size=(3, 2)), np.zeros((3, ranker.BODY))])
        found.append({"group": f"{match} set 1", "tracks": [1, 2, 3], "x": x, "right": [k == right(x[:, 1]) for k in range(3)], "rule": 1})
    return found


def folders(tmp_path, in_place: dict, aside: dict | None = None) -> tuple[list[Path], Path]:
    """The matches a (the order in place was fit on its touches) and b (on none), the order `in_place` and the one kept `aside`."""
    outputs = tmp_path / "outputs"
    found = [outputs / "matches" / name for name in ("a", "b")]
    for folder in found:
        folder.mkdir(parents=True)
    (found[0] / bench.SUMMARY).write_text(json.dumps({"touches": bench.NEW}), encoding="utf-8")
    for path, model in ((outputs / ranker.LEARNED, in_place), (trainings.previous(outputs, bench.NAME) / ranker.LEARNED.name, aside)):
        if model:
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(model), encoding="utf-8")
    return found, outputs


class TestSettled:
    def test_told_on_the_newest_match_new_to_the_order_in_place(self, tmp_path):
        found, outputs = folders(tmp_path, GOOD)

        assert bench.settled(found, touches("a") + touches("b"), outputs / ranker.LEARNED, True)

        (entry,) = trainings.history(outputs)
        assert (entry["held"], entry["of"], entry["current"]) == ("b", bench.NEW, bench.NEW) and entry["new"] > entry["none"]

    def test_a_match_is_new_again_once_its_review_went_on(self, tmp_path):
        found, outputs = folders(tmp_path, GOOD)
        (found[1] / bench.SUMMARY).write_text(json.dumps({"touches": 30, "fit": 30}), encoding="utf-8")
        data = touches("a") + touches("b", count=bench.NEW + 30)

        assert bench.settled(found, data, outputs / ranker.LEARNED, True)
        assert bench.settled(found, data[:-1], outputs / ranker.LEARNED, True) is None

    def test_not_kept_when_it_clearly_loses_to_the_order_in_place_there(self, tmp_path):
        found, outputs = folders(tmp_path, GOOD)

        assert not bench.settled(found, touches("a", np.argmin) + touches("b"), outputs / ranker.LEARNED, True)

    def test_the_order_of_before_comes_back_when_the_one_in_place_clearly_loses_to_it_there(self, tmp_path):
        found, outputs = folders(tmp_path, BAD, GOOD)

        assert bench.settled(found, touches("a") + touches("b"), outputs / ranker.LEARNED, True)

        assert json.loads((outputs / ranker.LEARNED).read_text(encoding="utf-8")) == GOOD
        assert trainings.history(outputs)[0]["restored"]

    def test_nothing_to_tell_it_on_without_a_match_new_to_it_or_with_a_single_one(self, tmp_path):
        found, outputs = folders(tmp_path, GOOD)

        assert bench.settled(found[:1], touches("a"), outputs / ranker.LEARNED, True) is None
        assert bench.settled(found[1:], touches("b"), outputs / ranker.LEARNED, True) is None
        assert trainings.history(outputs) == []


class TestKeptAside:
    @pytest.mark.parametrize(("in_place", "aside"), [(GOOD, True), ({"w": [1.0, 0.0], "mean": [0.0, 0.0], "std": [1.0, 1.0]}, False)])
    def test_the_order_replaced_but_not_an_older_one_that_was_not_in_use(self, tmp_path, monkeypatch, in_place, aside):
        found, outputs = folders(tmp_path, in_place)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(ranker, "WEIGHTS", tmp_path / "shipped.json")
        ranker.WEIGHTS.write_text(json.dumps(GOOD), encoding="utf-8")
        monkeypatch.setattr(bench, "work", lambda *_: {"read": 1.0})
        monkeypatch.setattr(bench, "from_match", lambda match, *_, **__: touches(match.name))
        write = outputs / ranker.LEARNED
        monkeypatch.setattr(sys, "argv", ["ranker.py", *(bench.os.pathsep.join((str(f), "v.mp4")) for f in found), "--write", str(write), "--if-better"])

        bench.main()

        assert "touches" in json.loads(write.read_text(encoding="utf-8"))
        assert (trainings.previous(outputs, bench.NAME) / write.name).exists() is aside


def test_each_match_s_order_is_fit_without_it(tmp_path, monkeypatch):
    fitted = []
    monkeypatch.setattr(ranker, "fit", lambda rest: fitted.append(len(rest)) or {"net": len(fitted)})

    bench.held_orders([Path("a"), Path("b")], touches("a", count=3) + touches("b", count=5), tmp_path / "held")

    assert fitted == [5, 3] and sorted(p.name for p in (tmp_path / "held").iterdir()) == ["a.json", "b.json"]


class TestFolds:
    def test_whole_matches_held_out_with_enough_of_them_else_sets(self):
        data = [{"group": f"{m} set {s}"} for m in "abcdefg" for s in (1, 2)] + [{"group": "clip"}]

        held = bench.folds(data, list("abcdefg"))
        assert len(held) == bench.FOLDS and sorted(g for names in held for g in names) == sorted({d["group"] for d in data})
        assert all(({"a set 1", "a set 2"} <= names) == ("a set 1" in names) for names in held)

        assert bench.folds(data[:4], ["a", "b"]) == [{"a set 1"}, {"a set 2"}, {"b set 1"}, {"b set 2"}]
        assert bench.folds(data[:1], ["a"]) == [{"a set 1"}]


def test_a_training_starts_from_the_poses_and_widths_the_match_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "CACHE", tmp_path / "cache")
    match = tmp_path / "a"
    for folder in (bench.CACHE, match):
        folder.mkdir()
    (match / "wrists.json").write_text(json.dumps({"1:2:3": ["match"], "4:5:6": ["match"]}), encoding="utf-8")
    (bench.CACHE / "a_wrists.json").write_text(json.dumps({"4:5:6": ["kept"], "7:8:9": ["kept"]}), encoding="utf-8")

    bench.seeded(match)

    assert json.loads((bench.CACHE / "a_wrists.json").read_text(encoding="utf-8")) == {"1:2:3": ["match"], "4:5:6": ["kept"], "7:8:9": ["kept"]}
    assert not (bench.CACHE / "a_widths.json").exists()
