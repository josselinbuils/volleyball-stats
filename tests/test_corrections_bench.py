import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("corrections_bench", Path(__file__).parents[1] / "benchmarks/corrections/bench.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


def test_one_pipeline_touch_never_stands_for_two_of_the_review_s():
    # Two truth touches 4 frames apart, one pipeline touch between: the nearer takes it, the other is an add.
    assert bench.pair([100, 104], [103], 10) == {1: 0}


def test_the_nearest_pairs_go_first_whatever_the_order():
    assert bench.pair([100, 110], [108, 101], 10) == {0: 1, 1: 0}
    assert bench.pair([100], [200], 10) == {}
