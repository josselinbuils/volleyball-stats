import importlib.util
import json
from pathlib import Path

import numpy as np

from volleyball_stats import ranker, trainings

spec = importlib.util.spec_from_file_location("ranker_bench", Path(__file__).parents[1] / "benchmarks/attribution/ranker.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)

# An order crediting the candidate with the bigger second feature, the right one of `touches`, and its opposite.
GOOD, BAD = ({"w": [0.0, sign], "mean": [0.0, 0.0], "std": [1.0, 1.0]} for sign in (1.0, -1.0))


def touches(match: str, right=np.argmax, count: int = bench.NEW) -> list[dict]:
    """Touches of `match` as the training reads them, the rule crediting the first candidate."""
    rng = np.random.default_rng(len(match))
    found = []
    for _ in range(count):
        x = rng.normal(size=(3, 2))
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

        assert bench.settled(found, touches("a") + touches("b"), outputs / ranker.LEARNED, 0.01, True)

        (entry,) = trainings.history(outputs)
        assert (entry["held"], entry["of"], entry["current"]) == ("b", bench.NEW, bench.NEW) and entry["new"] > entry["none"]

    def test_a_match_is_new_again_once_its_review_went_on(self, tmp_path):
        found, outputs = folders(tmp_path, GOOD)
        (found[1] / bench.SUMMARY).write_text(json.dumps({"touches": 30, "fit": 30}), encoding="utf-8")
        data = touches("a") + touches("b", count=bench.NEW + 30)

        assert bench.settled(found, data, outputs / ranker.LEARNED, 0.01, True)
        assert bench.settled(found, data[:-1], outputs / ranker.LEARNED, 0.01, True) is None

    def test_not_kept_when_it_clearly_loses_to_the_order_in_place_there(self, tmp_path):
        found, outputs = folders(tmp_path, GOOD)

        assert not bench.settled(found, touches("a", np.argmin) + touches("b"), outputs / ranker.LEARNED, 0.01, True)

    def test_the_order_of_before_comes_back_when_the_one_in_place_clearly_loses_to_it_there(self, tmp_path):
        found, outputs = folders(tmp_path, BAD, GOOD)

        assert bench.settled(found, touches("a") + touches("b"), outputs / ranker.LEARNED, 0.01, True)

        assert json.loads((outputs / ranker.LEARNED).read_text(encoding="utf-8")) == GOOD
        assert trainings.history(outputs)[0]["restored"]

    def test_nothing_to_tell_it_on_without_a_match_new_to_it_or_with_a_single_one(self, tmp_path):
        found, outputs = folders(tmp_path, GOOD)

        assert bench.settled(found[:1], touches("a"), outputs / ranker.LEARNED, 0.01, True) is None
        assert bench.settled(found[1:], touches("b"), outputs / ranker.LEARNED, 0.01, True) is None
        assert trainings.history(outputs) == []
