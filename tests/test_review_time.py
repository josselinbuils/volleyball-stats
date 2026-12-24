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
    assert review_time.save_event("/name", {"team": 1, "identity": 3, "name": "Someone"}, 409) == {"save": "name", "status": 409, "card": "1:3"}


def test_a_naming_save_says_how_the_name_or_player_was_given_not_who():
    name = {"team": 0, "identity": 4, "name": "Someone", "how": "suggested", "rank": 1}
    assert review_time.save_event("/name", name, 200) == {"save": "name", "card": "0:4", "how": "suggested", "rank": 1}
    assert "how" not in review_time.save_event("/name", {**name, "how": "Someone"}, 200)
    touch = {"id": "touch:12", "choice": "player:1:4", "reason": "close", "proposed": "player:1:4"}
    assert review_time.save_event("/answer", touch, 200) == {"save": "answer", "id": "touch:12", "choice": "player:1:4", "reason": "close", "kept": True}
    assert review_time.save_event("/answer", {**touch, "choice": "nobody", "reason": "other"}, 200) == {"save": "answer", "id": "touch:12", "choice": "nobody", "kept": False}
    assert "kept" not in review_time.save_event("/answer", {**touch, "proposed": None}, 200)
    odd = {"odd": [{"track": 1, "frame": 2}] * 3, "rest": [{"track": 3, "frame": 4}], "to": [None] * 3, "owner": {"team": 1, "identity": 7}, "act": "pick", "rank": 0, "chance": 0.91234}
    assert review_time.save_event("/odd", odd, 200) == {"save": "odd", "card": "1:7", "odd": 3, "rest": 1, "act": "pick", "rank": 0, "chance": 0.912}


def test_a_beat_held_up_keeps_the_page_time_when_its_clock_is_near():
    assert review_time.beat_time({"t": 1000.0}, now=1010.0) == 1000.0
    assert review_time.beat_time({"t": 1000.0}, now=1000.0 + 2 * review_time.CLOCK_OFF_S) is None
    assert review_time.beat_time({}) is None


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


def test_a_question_s_clip_looping_on_alone_is_no_work():
    # Left on a question's clip for 5 min, then a rally watched as long without a touch: 10 Dec's questions told 13 min too many.
    looping = [{"t": 10.0 + 10 * k, "beat": 10.0, "tab": "questions", "playing": True} for k in range(30)]
    watched = [{"t": 410.0 + 10 * k, "beat": 10.0, "tab": "match", "playing": True} for k in range(30)]
    waited = [{"t": 800.0, "beat": 10.0, "tab": "questions", "playing": True, "busy": True}]

    # A late line (what was done comes with the next beat) counts at its own time.
    total = review_time.totals([*looping, {"t": 400.0, "save": "answer"}, *watched, *waited, {"t": 0.0, "save": "answer"}])

    assert total["by"] == {"match": 300, "questions": 60, "waiting": 10}


def test_what_the_page_did_keeps_the_fields_it_can_read_and_its_clock_when_near():
    body = {
        "tab": "match",
        "events": [
            {"t": 1000.5, "act": "fix", "what": "player", "by": "key", "since": 4.25, "rally": 341, "frame": 9000, "was": "0:3", "to": "<b>"},
            {"t": 1001, "act": "video", "what": "seek", "from": 10, "at": 10.06, "n": 3, "rally": True},
            {"t": 1e9, "act": "video", "what": "pause", "at": float("nan")},
            {"act": "fix", "what": "rm -rf"},
            {"act": "other", "what": "x"},
            "junk",
        ],
    }
    assert review_time.events(body, now=1010) == [
        (1000.5, {"fix": "player", "tab": "match", "by": "key", "since": 4.25, "rally": 341, "frame": 9000, "was": "0:3"}),
        (1001, {"video": "seek", "tab": "match", "at": 10.06, "from": 10.0, "n": 3}),
        (1010, {"video": "pause", "tab": "match"}),
    ]
    assert review_time.events({"events": "no"}) == []


def test_a_page_error_lands_in_the_app_log(capsys):
    from volleyball_stats import review_server

    assert review_server.page_error({"kind": "error", "text": "x is undefined", "detail": "at a\nat b", "page": "/review"}).status == 204
    err = capsys.readouterr().err
    assert "page error on /review: x is undefined" in err and "\n  at a\n  at b" in err


def test_each_match_s_time_by_tab_leaves_out_the_waits_and_the_matches_not_reviewed(tmp_path):
    for name, beats in (("2026-12-03-a-vs-b", [("names", False), ("names", False), ("match", False), ("match", True), ("rules", False)]), ("2026-12-07-c-vs-d", [("questions", False)]), ("2026-12-09-e-vs-f", [("rules", False)])):
        (tmp_path / name).mkdir()
        for tab, busy in beats:
            review_time.note(tmp_path / name, review_time.beat({"s": 10, "tab": tab, "busy": busy}))
    (tmp_path / "2026-12-10-g-vs-h").mkdir()
    (tmp_path / "notes.txt").write_text("x")
    assert review_time.by_match(tmp_path) == [
        {"match": "2026-12-07-c-vs-d", "by": {"names": 0, "questions": 10, "match": 0}},
        {"match": "2026-12-03-a-vs-b", "by": {"names": 20, "questions": 0, "match": 10}},
    ]
    assert review_time.by_match(tmp_path / "missing") == []
