import json

import pytest

from volleyball_stats import review_time


def test_a_beat_keeps_what_it_says_capped(tmp_path):
    assert review_time.beat({"s": 10, "tab": "match", "at": 12.345, "rally": 900, "playing": True, "busy": False}) == {"beat": 10.0, "tab": "match", "at": 12.35, "rally": 900, "playing": True}
    assert review_time.beat({"s": 500, "tab": "names"})["beat"] == review_time.BEAT_MAX_S
    for bad in ({"s": 0, "tab": "match"}, {"s": 5, "tab": "other"}, {"tab": "match"}):
        with pytest.raises((ValueError, KeyError)):
            review_time.beat(bad)


def test_a_save_says_its_rallies_and_how_many_corrections_not_what(tmp_path):
    body = {"id": "edit:3", "choice": "report", "changes": {"touches": [{"frame": 1, "player": "1:3"}], "added": []}, "checked": [341], "unchecked": []}
    assert review_time.save_event("/answer", body, 200) == {"save": "answer", "id": "edit:3", "choice": "report", "checked": [341], "changes": {"touches": 1, "added": 0}}
    assert review_time.save_event("/name", {"team": 1, "identity": 3, "name": "Someone"}, 409) == {"save": "name", "status": 409}


def test_the_log_sums_the_beats_by_tab_waiting_apart(tmp_path):
    review_time.note(tmp_path, review_time.beat({"s": 10, "tab": "match", "rally": 1}))
    review_time.note(tmp_path, review_time.beat({"s": 10, "tab": "match", "busy": True}))
    review_time.note(tmp_path, review_time.save_event("/apply", {}, 200))
    (tmp_path / review_time.FILE).open("a").write("{not json\n")
    events = review_time.read(tmp_path)
    assert len(events) == 3 and all("t" in e for e in events)
    total = review_time.totals(events)
    assert total["seconds"] == 20 and total["by"] == {"match": 10, "waiting": 10} and len(total["days"]) == 1
    assert json.loads((tmp_path / review_time.FILE).read_text().splitlines()[2])["save"] == "apply"
