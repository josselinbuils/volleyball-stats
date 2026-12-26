from volleyball_stats import review_questions
from volleyball_stats.rekey import added_rallies, found, moved, moved_comments, overlaps, renamed_reports, retouched, with_reports
from volleyball_stats.review_answers import checked


class TestOverlaps:
    def test_most_overlapped(self):
        assert overlaps([(100, 200), (300, 400)], [(90, 130), (140, 260), (500, 600)], 0) == {0: 1}

    def test_lead_counts(self):
        assert overlaps([(100, 200)], [(205, 300)], 10) == {0: 0}


class TestMovedReferee:
    def test_the_referee_s_error_follows_its_rally(self):
        out = moved([{"id": "edit:1", "referee": [{"start": 100, "wrong": True}]}], [(100, 200)], [(90, 200)], 10)
        assert out[0]["referee"] == [{"start": 90, "wrong": True}]


class TestMovedComments:
    def test_comments_follow_their_rally_and_two_on_one_window_are_joined(self):
        comments = {100: "a", 300: "b", 500: "c", 150: "started by the review"}
        out = moved_comments(comments, [(100, 200), (300, 400), (500, 600)], [(90, 200), (290, 610)], 10)
        assert out == {90: "a", 150: "started by the review", 290: "b\nc"}


class TestMoved:
    def test_checked_rallies_now_one_keep_all_their_touches(self):
        lock = lambda start, *frames: {"id": "lock", "locked": [{"start": start, "touches": [{"frame": f, "team": 1, "type": "set"} for f in frames]}]}  # noqa: E731
        shown = lambda log: {a["start"]: a["touches"] and [t["frame"] for t in a["touches"]] for e in log for a in e.get("locked", [])}  # noqa: E731
        windows, whole = [(50, 250), (300, 400)], [(50, 400)]
        both = moved([lock(50, 60, 120), lock(300, 310), {"id": "edit:1", "checked": [50, 300]}], windows, whole, 10)
        assert shown(both) == {50: [60, 120, 310]} and checked(both) == [50]
        # One of them never checked: the rally is to check again, all its touches shown.
        one = moved([lock(50, 60, 120), {"id": "edit:1", "checked": [50]}], windows, whole, 10)
        assert shown(one) == {50: None} and checked(one) == []
        # Joined by the review, both under the first one's lock.
        joined = moved([{"id": "edit:0", "join": [{"start": 50}]}, lock(50, 60, 120, 310), {"id": "edit:1", "checked": [50]}], windows, whole, 10)
        assert shown(joined) == {50: [60, 120, 310]} and checked(joined) == [50]
        # A false window, no rally, asks nothing.
        false = moved([lock(50, 60, 120), {"id": "edit:1", "checked": [50], "rally": [{"start": 300, "play": False}]}], windows, whole, 10)
        assert shown(false) == {50: [60, 120]} and checked(false) == [50]

    def test_starts_moved(self):
        log = [{"id": "report:a", "added": [{"start": 100, "frame": 95, "team": 1, "type": "serve"}], "checked": [100, 300]}, {"id": "rally:100", "rally": [{"start": 300, "play": False}]}]
        out = moved(log, [(100, 200), (300, 400)], [(90, 200), (310, 400)], 10)
        assert out[0]["added"][0]["start"] == 90
        assert out[0]["checked"] == [90, 310]
        assert out[1]["rally"] == [{"start": 310, "play": False}]

    def test_answer_a_lead_late_moved(self):
        assert moved([{"id": "rally:100", "rally": [{"start": 110, "play": False}]}], [(100, 200)], [(90, 200)], 10)[0]["rally"][0]["start"] == 90

    def test_no_play_stays_off_a_rally_it_was_joined_to(self):
        # A false window 300-330 now the tail of the rally 100-330.
        log = [{"id": "rally:300", "rally": [{"start": 300, "play": False}], "added": [{"start": 300, "frame": 310, "team": 1, "type": "dig"}]}]
        out = moved(log, [(100, 290), (300, 330)], [(100, 330)], 10)
        assert out[0]["rally"][0]["start"] == 300
        assert out[0]["added"][0]["start"] == 100

    def test_no_play_goes_when_the_rally_it_was_joined_to_starts_there(self):
        # A false window 100-120 now the head of the rally 130-330.
        log = [{"id": "x", "rally": [{"start": 100, "play": False}], "winner": [{"start": 100, "winner": 1}, {"start": 130, "winner": 2}], "checked": [130]}]
        out = moved(log, [(100, 120), (130, 330)], [(100, 330)], 10)[0]
        assert (out["rally"], out["winner"], out["checked"]) == ([], [{"start": 100, "winner": 2}], [100])

    def test_unmatched_kept(self):
        assert moved([{"id": "x", "rally": [{"start": 100, "play": True}]}], [(100, 200)], [(500, 600)], 10)[0]["rally"][0]["start"] == 100

    def test_join_in_one_window_goes(self):
        log = [{"id": "x", "join": [{"start": 100}]}]
        assert moved(log, [(100, 200), (220, 300)], [(100, 300)], 10)[0]["join"] == []
        assert moved(log, [(100, 200), (220, 300)], [(100, 200), (220, 300)], 10)[0]["join"] == [{"start": 100}]

    def test_a_join_said_before_a_split_the_pipeline_now_makes_stays_on_the_last_part(self):
        log = [{"id": "x", "join": [{"start": 100}], "locked": [{"start": 100, "touches": []}]}, {"id": "y", "split": [{"frame": 205}]}]
        joined, split = moved(log, [(100, 300), (400, 500)], [(100, 200), (206, 300), (400, 500)], 10)
        assert (joined["join"], joined["locked"], split["split"]) == ([{"start": 206}], [], [])


class TestSplit:
    LOG = [{"id": "x", "split": [{"frame": 2000}], "checked": [1000, 2000], "winner": [{"start": 1000, "winner": 1}, {"start": 2000, "winner": 2}], "added": [{"start": 1000, "frame": 1500}]}]

    def move(self, after):
        out = moved(self.LOG, [(1000, 3000)], after, 20)[0]
        return out["split"], out["checked"], [w["start"] for w in out["winner"]], out["added"][0]["start"]

    def test_a_rally_the_pipeline_now_parts_itself_keeps_each_part_s_answers_and_its_split_goes(self):
        assert self.move([(1000, 1950), (1990, 3000)]) == ([], [1000, 1990], [1000, 1990], 1000)
        assert self.move([(990, 1950), (2005, 3000)]) == ([], [990, 2005], [990, 2005], 990)

    def test_one_still_whole_stays_split(self):
        assert self.move([(1005, 3002)]) == ([{"frame": 2000}], [1005, 2000], [1005, 2000], 1005)

    def test_a_part_no_longer_found_stays(self):
        assert self.move([(1000, 1950)]) == ([{"frame": 2000}], [1000, 2000], [1000, 2000], 1000)


class TestFound:
    def test_a_rally_the_review_added_now_found_moves_whole_and_its_split_goes(self):
        # The review split off 300 between the windows 100-200 and 500-600; its serve is at 250, its end 280.
        page = {"fps": 10, "rallies": [{"key": 100, "start": 10.0, "end": 20.0}, {"key": 300, "start": 25.0, "end": 28.0}, {"key": 500, "start": 50.0, "end": 60.0}]}
        before, after = [(100, 200), (500, 600)], [(100, 200), (245, 275), (500, 600)]
        added = added_rallies(page, before)
        assert added == {300: (250, 280)}
        adopted = found(added, before, after, 10)
        assert adopted == {300: 245}
        log = [{"id": "x", "split": [{"frame": 300}, {"frame": 550}], "end": [{"start": 300, "end": 280}], "pinned": [{"start": 300, "winner": 2}], "checked": [300]}]
        out = moved(log, before, after, 10, adopted)[0]
        assert out["split"] == [{"frame": 550}]
        assert out["end"] == [{"start": 245, "end": 280}]
        assert out["pinned"] == [{"start": 245, "winner": 2}]
        assert out["checked"] == [245]
        assert moved_comments({300: "a"}, before, after, 10, adopted) == {245: "a"}

    def test_a_new_window_over_an_old_one_adopts_nothing(self):
        assert found({300: (250, 280)}, [(100, 260)], [(100, 290)], 10) == {}


class TestReports:
    def test_renamed(self):
        page = lambda start: {"rallies": [{"start": start, "end": 20.0, "set": 1}], "contacts": [], "teams": None}  # noqa: E731
        keys = renamed_reports(page(10.0), page(9.5))
        assert len(keys) == 1
        assert list(keys) != list(keys.values())

    def test_a_report_at_the_rally_s_end_is_renamed(self):
        page = lambda start: {"rallies": [{"start": start, "end": 20.0, "set": 1}], "contacts": [], "teams": [{"name": "A"}, {"name": "B"}]}  # noqa: E731
        before, after = review_questions.unusual(page(10.0)), review_questions.unusual(page(9.5))
        assert "auto.noWinner" in [r["kind"] for r in before]
        assert renamed_reports(page(10.0), page(9.5)) == {b["key"]: a["key"] for b, a in zip(before, after)}

    def test_a_set_the_other_team_plays_next_on_a_checked_rally_is_renamed(self):
        touch = lambda t, kind, team: {"t": t, "type": kind, "team": team, "side": "left", "rally": 0, "result": "play", "person": None}  # noqa: E731
        page = lambda start: {"rallies": [{"start": start, "end": 20.0, "set": 1, "key": round(start * 50), "winner": 1}], "contacts": [touch(11, "serve", 2), touch(12, "pass", 1), touch(13, "set", 1), touch(14, "dig", 2)], "teams": None}  # noqa: E731
        report = lambda p: next(r["key"] for r in review_questions.unusual(p, {p["rallies"][0]["key"]}) if r["kind"] == "auto.setOver")  # noqa: E731
        assert renamed_reports(page(10.0), page(9.5))[report(page(10.0))] == report(page(9.5))

    def test_a_board_that_stood_still_is_renamed(self):
        # One reading after each rally, the same: the second is to replay.
        page = lambda start: {"fps": 50, "rallies": [{"start": 0.0, "end": 5.0, "set": 1}, {"start": start, "end": 20.0, "set": 1}, {"start": 30.0, "end": 40.0, "set": 1}], "contacts": [], "teams": None}  # noqa: E731
        texts = {f: ["3002"] for f in range(40 * 50)}
        still = lambda p: [r["key"] for r in review_questions.board_still(p, texts)]  # noqa: E731
        assert len(still(page(10.0))) == 1
        assert renamed_reports(page(10.0), page(9.5), texts)[still(page(10.0))[0]] == still(page(9.5))[0]

    def test_people_of_a_page_just_built(self):
        rallies = [{"start": 0.0, "end": 1.0, "set": 1}]
        contact = {"t": 0.1, "type": "serve", "team": 1, "side": "left", "rally": 0, "result": "error", "person": 0}
        people = {0: {"team": 1, "jersey": 10, "name": "Ana"}, 1: {"team": 1, "jersey": 10, "name": "Zoé"}}
        built = {"people": people, "rallies": rallies, "contacts": [contact]}
        read = {**built, "people": {str(p): q for p, q in people.items()}}
        assert renamed_reports(read, built)

    def test_ids(self):
        assert with_reports([{"id": "report:a+b"}, {"id": "touch:1"}], {"a": "c"}) == [{"id": "report:c+b"}, {"id": "touch:1"}]


def touch(frame, kind="set", side="left", team="1"):
    return {"frame": str(frame), "type": kind, "side": side, "team": team}


class TestRetouched:
    BEFORE = [touch(60, "serve"), touch(90, "pass"), touch(120), touch(150, "attack")]

    def moved(self, log, after, windows=((50, 250),)):
        return retouched(log, self.BEFORE, after, list(windows), 8, 12)

    def test_a_correction_follows_its_touch_a_few_frames_away(self):
        log = [
            {"id": "edit:1", "action": [{"frame": 120, "type": "dig"}], "touch": [{"frame": 150, "team": 1, "identity": None}]},
            {"id": "touch:90", "touch": [{"frame": 90, "team": 1, "identity": 4}]},
            {"id": "edit:2", "action": [{"frame": 150, "cause": 120}]},
        ]
        out = self.moved(log, [touch(60, "serve"), touch(87, "pass"), touch(122), touch(153, "attack")])
        assert out[0] == {"id": "edit:1", "action": [{"frame": 122, "type": "dig"}], "touch": [{"frame": 153, "team": 1, "identity": None}]}
        assert out[1] == {"id": "touch:87", "touch": [{"frame": 87, "team": 1, "identity": 4}]}
        assert out[2]["action"] == [{"frame": 153, "cause": 122}]

    def test_two_touches_never_go_to_one(self):
        log = [{"id": "edit:1", "touch": [{"frame": 120, "team": 1, "identity": 2}, {"frame": 150, "team": 2, "identity": None}]}]
        before = [touch(120), touch(126, "block", "right", "2")]
        out = retouched([{"id": "edit:1", "touch": [{"frame": 120, "team": 1, "identity": 2}, {"frame": 126, "team": 2, "identity": 5}]}], before, [touch(123), touch(128, "block", "right", "2")], [(50, 250)], 8, 12)
        assert [a["frame"] for a in out[0]["touch"]] == [123, 128]
        # The same touches at the same frames: nothing moves.
        assert self.moved(log, self.BEFORE) == log

    def test_a_corrected_touch_no_longer_found_is_one_the_review_added(self):
        log = [{"id": "edit:1", "action": [{"frame": 120, "type": "dig"}], "touch": [{"frame": 120, "team": 2, "identity": 3}, {"frame": 90, "team": 1, "identity": None}]}]
        out = self.moved(log, [touch(60, "serve"), touch(150, "attack")])
        assert out[0]["added"] == [{"start": 50, "frame": 120, "team": 2, "type": "dig"}]
        assert out[0]["touch"] == log[0]["touch"] and out[0]["action"] == log[0]["action"]
        # In the part of a split rally it falls in.
        out = self.moved([{"id": "edit:0", "split": [{"frame": 100}]}, *log], [touch(60, "serve")])
        assert out[1]["added"][0]["start"] == 100

    def test_a_rally_unchecked_since_lets_its_corrections_follow_their_touch(self):
        lock = {"id": "lock", "locked": [{"start": 50, "touches": [{"frame": 120, "team": 1, "type": "set"}]}]}
        log = [lock, {"id": "unlock", "locked": [{"start": 50, "touches": None}]}, {"id": "edit:1", "action": [{"frame": 120, "type": "dig"}]}]
        assert self.moved(log, [touch(60, "serve"), touch(122)])[2]["action"] == [{"frame": 122, "type": "dig"}]

    def test_a_record_said_wrong_follows_its_touch(self):
        log = [{"id": "report:x", "wrong": [{"frame": 150, "key": "jump"}]}]
        assert self.moved(log, [touch(60, "serve"), touch(153, "attack")])[0]["wrong"] == [{"frame": 153, "key": "jump"}]

    def test_the_touches_the_review_holds_itself_stay(self):
        # A rally checked, a touch added: the page shows them at their own frames, whatever the rerun finds.
        log = [
            {"id": "edit:1", "touch": [{"frame": 120, "team": 1, "identity": 3}, {"frame": 150, "team": 1, "identity": None}], "added": [{"start": 50, "frame": 200, "team": 1, "type": "dig"}]},
            {"id": "lock", "locked": [{"start": 50, "touches": [{"frame": 120, "team": 1, "type": "set"}, {"frame": 154, "team": 1, "type": "attack"}]}]},
        ]
        out = self.moved(log, [touch(60, "serve"), touch(122), touch(154, "attack"), touch(198, "dig")])
        assert out == log
