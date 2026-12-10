import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("progress_bench", Path(__file__).parents[1] / "benchmarks/progress.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


def test_reads_each_stage_s_hold_and_how_far_its_time_left_was():
    log = "\n".join([
        "::stage training",
        *["::progress 0.0000 part= left=60"] * 3,
        "::progress 0.0000 part= left=50 late=1",
        "::stage match 1/1",
        "::progress 0.5000 part=0.000 left=2",
        "a line of the pipeline",
        "::progress 0.7500 part=0.500 left=1",
    ])

    training, match = bench.measures(log)

    # Four seconds without moving nor counting, the time left a minute off while it told one.
    assert (training["seconds"], training["held"], training["counted"], training["off"], training["unknown"]) == (4, 3, False, [54, 55, 56], 1)
    assert (match["stage"], match["seconds"], match["held"], match["counted"], match["off"]) == ("match 1/1", 2, 0, True, [0, 0])
    assert (match["first"], match["last"]) == (0.5, 0.75)
    assert "longest hold 0:03" in bench.report("update", [training, match])


def test_a_log_telling_no_stage_gives_nothing():
    assert bench.measures("::progress 0.2500\nframe=1 time=00:00:01\n") == []
