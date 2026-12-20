import numpy as np
import pytest

from volleyball_stats import identity
from volleyball_stats.identity import (
    kept_cards,
    BREAK_S,
    CORE_S,
    LONGEST_S,
    Boxes,
    Previous,
    Segment,
    aims,
    cannot_links,
    covers,
    doubts,
    group,
    cut,
    answered_teams,
    ended_cuts,
    fill_in,
    finder,
    jersey_links,
    leftovers,
    line_up,
    lookup,
    name_links,
    named,
    number,
    on_court,
    resolve,
    sharpen,
    split,
    touch_identity,
)
from volleyball_stats.players import Row

FPS = 10.0


def row(frame: int, track: int, box=(0.0, 0.0, 10.0, 20.0), court=(0.0, 0.0)) -> Row:
    return Row(frame, track, box, 0.9, (0.0, 0.0), court)


class TestCovers:
    def test_gives_each_box_the_share_the_most_covering_other_box_hides(self):
        # Out of frame order: each frame's boxes compared among themselves, in the order they come.
        rows = [row(1, 1, (0.0, 0.0, 10.0, 10.0)), row(0, 7, (0.0, 0.0, 10.0, 10.0)), row(1, 2, (5.0, 0.0, 15.0, 10.0)), row(1, 3, (0.0, 0.0, 2.0, 10.0)), row(0, 8, (40.0, 0.0, 50.0, 10.0))]

        boxes = Boxes(rows)
        found = covers(boxes)

        # By track, then frame.
        assert dict(zip(zip(boxes.frame.tolist(), boxes.track.tolist()), found.tolist())) == {(1, 1): 0.5, (1, 2): 0.5, (1, 3): 1.0, (0, 7): 0.0, (0, 8): 0.0}

    def test_the_same_whatever_the_frames_compared_at_once(self, monkeypatch):
        rng = np.random.default_rng(0)
        corners = rng.uniform(0, 50, (200, 2))
        boxes = Boxes([row(k // 7, k % 7, (x, y, x + 20, y + 30)) for k, (x, y) in enumerate(corners.tolist())])

        whole = covers(boxes)
        monkeypatch.setattr("volleyball_stats.identity.CROWD_CELLS", 100)

        assert whole.max() > 0 and np.array_equal(covers(boxes), whole)

    def test_none_without_boxes(self):
        assert len(covers(Boxes([]))) == 0
        assert split(Boxes([]), covers(Boxes([]))) == []


class TestSplit:
    def test_cuts_a_track_in_the_middle_of_each_crowd_episode(self):
        # Track 2 stands in front of track 1 over frames 10-19.
        rows = [row(f, 1) for f in range(30)] + [row(f, 2) for f in range(10, 20)]

        boxes = Boxes(rows)
        segments = split(boxes, covers(boxes))

        assert [(s.track, s.start, s.end) for s in segments] == [(1, 0, 14), (2, 10, 14), (1, 15, 29), (2, 15, 19)]

    def test_keeps_a_track_whole_when_nobody_covers_it(self):
        rows = [row(f, 1) for f in range(30)] + [row(f, 2, (50.0, 0.0, 60.0, 20.0)) for f in range(30)]

        assert [(s.track, s.start, s.end) for s in split(Boxes(rows), covers(Boxes(rows)))] == [(1, 0, 29), (2, 0, 29)]

    def test_cuts_a_track_after_a_frame_the_user_gave(self):
        rows = [row(f, 1) for f in range(30)]

        assert [(s.track, s.start, s.end) for s in split(Boxes(rows), covers(Boxes(rows)), {1: [11]})] == [(1, 0, 11), (1, 12, 29)]


class TestCannotLinks:
    def test_blocks_teammates_seen_together_and_runs_too_fast(self):
        segments = [
            Segment(1, list(range(0, 20)), [(0.0, 0.0)] * 20, team=1),
            Segment(2, list(range(10, 30)), [(1.0, 0.0)] * 20, team=1),  # seen with 1
            Segment(3, list(range(25, 40)), [(0.5, 0.0)] * 15, team=1),  # 1 could run there, not 2
            Segment(4, list(range(25, 40)), [(-9.0, 4.0)] * 15, team=1),  # 9.8 m in 0.5 s from 1
            Segment(5, list(range(50, 60)), [(0.0, 0.0)] * 10, team=2),
        ]

        cannot = cannot_links(segments, FPS)

        # The other team's segment is never compared: teams are grouped apart.
        assert cannot == [{1, 3}, {0, 2, 3}, {1, 3}, {0, 1, 2}, set()]


class TestGroup:
    def test_two_players_split_into_pieces_become_two_identities(self):
        # Players A and B, seen together, lost, then seen together again; long pieces.
        rng = np.random.default_rng(0)
        a, b = np.eye(8)[0], np.eye(8)[1]
        v = np.array([a, b, a, b]) + 0.05 * rng.standard_normal((4, 8))
        v /= np.linalg.norm(v, axis=1, keepdims=True)
        length = int(LONGEST_S * FPS) + 20
        starts = np.array([0, 0, 2 * length, 2 * length])
        cannot = [{1}, {0}, {3}, {2}]

        found = group(v, np.ones(4), np.full(4, float(length)), starts, cannot, [], np.full(4, -1), FPS)

        assert found[0] == found[2] != found[1] == found[3]

    def test_must_links_join_pieces_the_embedding_keeps_apart(self):
        a, b = np.eye(8)[0], np.eye(8)[1]
        v = np.array([a, b])
        length = int(max(CORE_S, LONGEST_S) * FPS) + 20

        found = group(v, np.ones(2), np.full(2, float(length)), np.array([0, 2 * length]), [set(), set()], [(0, 1)], np.full(2, -1), FPS)

        assert found[0] == found[1] == 0

    def test_a_piece_leans_to_the_named_player_its_card_was(self):
        # A (named) and B seen together; a later piece a little closer to B, A's before.
        a, b = np.eye(8)[0], np.eye(8)[1]
        c = (0.45 * a + 0.55 * b) / np.linalg.norm(0.45 * a + 0.55 * b)
        length = int(max(CORE_S, LONGEST_S) * FPS) + 20
        args = (np.array([a, b, c]), np.ones(3), np.full(3, float(length)), np.array([0, 0, 3 * length]), [{1}, {0}, set()], [], np.full(3, -1), FPS)

        assert group(*args).tolist() == [0, 1, 1]
        assert group(*args, aim=np.array([0, -1, 0])).tolist() == [0, 1, 0]

    def test_pieces_of_a_card_of_no_one_join_a_player_or_none_never_one_of_their_own(self):
        # A player, then two long pieces alike that would make a card, one near the player.
        a, b = np.eye(8)[0], np.eye(8)[1]
        near = (0.9 * a + 0.1 * b) / np.linalg.norm(0.9 * a + 0.1 * b)
        length = int(max(CORE_S, LONGEST_S) * FPS) + 20
        args = (np.array([a, b, b, near]), np.ones(4), np.full(4, float(length)), np.array([0, 2 * length, 4 * length, 6 * length]), [set()] * 4, [], np.full(4, -1), FPS)

        assert group(*args).tolist() == [0, 1, 1, 0]
        assert group(*args, loose=np.array([False, True, True, True])).tolist() == [0, -1, -1, 0]

    def test_a_piece_of_a_card_of_no_one_joined_to_a_player_by_an_answer_stays_with_them(self):
        a, b = np.eye(8)[0], np.eye(8)[1]
        length = int(max(CORE_S, LONGEST_S) * FPS) + 20

        found = group(np.array([a, b]), np.ones(2), np.full(2, float(length)), np.array([0, 2 * length]), [set(), set()], [(0, 1)], np.full(2, -1), FPS, loose=np.array([False, True]))

        assert found.tolist() == [0, 0]

    def test_a_short_piece_like_no_free_player_gets_none(self):
        # A and B long and seen together; a short piece like B while B is seen elsewhere.
        a, b = np.eye(8)[0], np.eye(8)[1]
        length = int(max(CORE_S, LONGEST_S) * FPS) + 20
        v = np.array([a, b, b])

        found = group(v, np.ones(3), np.array([length, length, 10.0]), np.array([0, 0, 5]), [{1}, {0, 2}, {1}], [], np.full(3, -1), FPS)

        assert found.tolist() == [0, 1, -1]

    def test_identities_too_short_get_none(self):
        v = np.eye(8)[:1]

        assert group(v, np.ones(1), np.array([LONGEST_S * FPS - 1]), np.array([0]), [set()], [], np.array([-1]), FPS).tolist() == [-1]


class TestKeptCards:
    def test_a_named_card_stays_whole_and_takes_the_pieces_reading_its_number(self):
        piece = lambda track, start: Segment(track, list(range(start, start + 10)), [(0.0, 0.0)] * 10, team=1)  # noqa: E731
        # 0 the pin; 1, 2 on its card; 3 another card's, reading Ana's 7; 4 on her card reading Bea's 9;
        # 5 on her card, seen at once with 1 (longer); 6 on her card, answered elsewhere.
        segments = [piece(1, 0), piece(2, 100), piece(3, 200), piece(4, 300), piece(5, 400), piece(6, 100), piece(7, 500), piece(8, 600)]
        segments[1].frames = list(range(100, 130))
        before = [(1, 1), (1, 1), (1, 1), (1, 2), (1, 1), (1, 1), (1, 1), (1, 3)]
        names = [({"track": 1, "frame": 0}, "Ana"), ({"track": 8, "frame": 600}, "Bea")]
        cannot = [set() for _ in segments]
        cannot[1].add(5)
        cannot[5].add(1)

        found = kept_cards(segments, before, names, {"ana": 7, "bea": 9}, {3: 7, 4: 9}, {6}, cannot)

        assert sorted(map(sorted, found)) == [[0, 1, 2, 3], [4, 7]]


class TestNumber:
    @staticmethod
    def segments() -> list[Segment]:
        # Team 1 on the left at the serve (frame 0): back right (zone 1) and front right (zone 2),
        # a third player coming in later.
        return [
            Segment(1, [0, 1], [(-1.0, 3.0)] * 2, team=1, identity=7),
            Segment(2, [0, 1], [(-7.0, 3.0)] * 2, team=1, identity=4),
            Segment(3, [50, 51], [(-5.0, 0.0)] * 2, team=1, identity=9),
            Segment(4, [60, 61], [(-5.0, 0.0)] * 2, team=1, identity=7),
        ]

    def test_numbers_the_serving_line_up_by_zone_then_the_others_by_first_appearance(self):
        segments = self.segments()

        number(segments, 0, FPS)

        assert [s.identity for s in segments] == [2, 1, 3, 2]

    def test_a_rerun_keeps_the_previous_numbers(self):
        segments = self.segments()
        previous = Previous([(1, 0, 1, 1, 5)], {1: np.array([0, 1])})

        number(segments, 0, FPS, previous)

        # The previous 5 stays; the others come after it.
        assert [s.identity for s in segments] == [5, 6, 7, 5]

        # The number of a player gone names no other.
        segments = self.segments()
        number(segments, 0, FPS, Previous([(1, 0, 1, 1, 5), (9, 0, 1, 1, 8), (9, 0, 1, 2, 20)], {1: np.array([0, 1]), 9: np.array([0, 1])}))
        assert [s.identity for s in segments] == [5, 9, 10, 5]


class TestCut:
    def test_cuts_at_the_rallies_and_keeps_each_pieces_number(self):
        def piece(track: int, start: int, end: int, number_: int) -> Segment:
            return Segment(track, list(range(start, end + 1)), [(0.0, 0.0)] * (end - start + 1), team=1, identity=number_)

        segments = [piece(1, 0, 19, 3), piece(1, 20, 24, 5), piece(1, 25, 49, 3), piece(2, 10, 21, 3)]

        parts = sorted(cut(segments, [(10, 39)]), key=lambda s: (s.start, s.track))

        assert [(s.track, s.start, s.end, s.identity) for s in parts] == [
            (1, 0, 9, 3), (1, 10, 19, 3), (2, 10, 21, 3), (1, 20, 24, 5), (1, 25, 39, 3), (1, 40, 49, 3),
        ]


class TestFillIn:
    @staticmethod
    def piece(track: int, start: int, end: int, number_: int, team: int = 1) -> Segment:
        return Segment(track, list(range(start, end + 1)), [(0.0, 0.0)] * (end - start + 1), team=team, identity=number_)

    def test_a_piece_of_no_named_player_takes_the_one_off_court_then(self):
        # Six named players in the rally (10-49); 6's track breaks at 30, an unnamed 9 fills the gap.
        parts = [self.piece(k, 10, 49, k) for k in range(1, 6)] + [self.piece(6, 10, 29, 6), self.piece(7, 31, 49, 9)]

        filled = fill_in(parts, [(10, 49)], {1: {1, 2, 3, 4, 5, 6}})

        assert filled == [parts[-1]]
        assert parts[-1].identity == 6

    def test_none_when_a_named_player_is_not_seen_in_the_rally_two_are_missing_or_it_is_answered(self):
        five = [self.piece(k, 10, 49, k) for k in range(1, 6)]
        # A substitute's rally: 6 is never in it, the unnamed piece may be the one who came in.
        sub = five + [self.piece(7, 10, 49, 9)]
        # 5 and 6 both off court while the piece is on: either.
        two = [self.piece(k, 10, 49, k) for k in range(1, 5)] + [self.piece(5, 10, 20, 5), self.piece(6, 10, 20, 6), self.piece(7, 30, 49, 9)]
        answered = five + [self.piece(6, 10, 29, 6), self.piece(7, 31, 49, 9)]

        assert fill_in(sub, [(10, 49)], {1: {1, 2, 3, 4, 5, 6}}) == []
        assert fill_in(two, [(10, 49)], {1: {1, 2, 3, 4, 5, 6}}) == []
        assert fill_in(answered, [(10, 49)], {1: {1, 2, 3, 4, 5, 6}}, {7: [(31, 49)]}) == []
        assert sub[-1].identity == two[-1].identity == answered[-1].identity == 9

    def test_between_two_rallies_with_the_same_six_but_a_long_break(self):
        six = {1: {1, 2, 3, 4, 5, 6}}

        def match(second: int) -> list[Segment]:
            rallies = [self.piece(k, a, b, k) for k in range(1, 7) for a, b in ((10, 49), (second, second + 39))]
            return rallies + [self.piece(k, 50, second - 1, k) for k in range(1, 6)] + [self.piece(7, 50, second - 1, 9)]

        short, long_ = match(60), match(int(10 + 49 + BREAK_S * FPS + 2))
        changed = match(60)
        changed[1].identity = 8  # 8 plays the second rally for 1: a substitution.

        assert fill_in(short, [(10, 49), (60, 99)], six, fps=FPS) == [short[-1]]
        assert fill_in(changed, [(10, 49), (60, 99)], {1: six[1] | {8}}, fps=FPS) == []
        assert fill_in(long_, [(10, 49), (long_[1].start, long_[1].end)], six, fps=FPS) == []

    def test_two_unnamed_pieces_at_once_take_nothing(self):
        parts = [self.piece(k, 10, 49, k) for k in range(1, 6)] + [self.piece(6, 10, 29, 6), self.piece(7, 31, 49, 9), self.piece(8, 35, 40, 0)]

        assert fill_in(parts, [(10, 49)], {1: {1, 2, 3, 4, 5, 6}}) == []


class TestLineUp:
    RALLIES = [(100 * k, 100 * k + 49) for k in range(5)]
    LEFT = [1] * 5

    def piece(self, track: int, start: int, end: int, identity: int, **given) -> Segment:
        return Segment(track, list(range(start, end + 1)), [(-3.0, 0.0)] * (end - start + 1), team=1, identity=identity, **given)

    def match(self, *odd: Segment) -> list[Segment]:
        """1 to 6 in every rally, but 6 away from the third after its frame 220, `odd` there instead."""
        return [self.piece(k, a, 220 if (k, a) == (6, 200) else b, k) for a, b in self.RALLIES for k in range(1, 7)] + list(odd)

    def test_one_outside_the_lineup_is_the_player_missing_from_it(self):
        parts = self.match(self.piece(7, 221, 249, 9), self.piece(8, 225, 249, 0))

        # One piece at a time takes them, and the rallies alone are looked at.
        assert line_up(parts, self.RALLIES, self.LEFT, fps=FPS) == [parts[-2]]
        assert (parts[-2].identity, parts[-1].identity) == (6, 0)

    def test_the_runner_up_when_several_are_missing(self):
        def odd(**given) -> list[Segment]:
            parts = self.match(self.piece(7, 221, 249, 9, **given))
            return [p for p in parts if (p.track, p.start) != (5, 200)]

        near, far = odd(runner_up=5), odd(runner_up=4)
        assert line_up(near, self.RALLIES, self.LEFT, fps=FPS) == [near[-1]] and near[-1].identity == 5
        assert line_up(far, self.RALLIES, self.LEFT, fps=FPS) == []

    def test_not_an_answered_one_nor_a_player_who_came_in_nor_one_of_another_set(self):
        answered = self.match(self.piece(7, 221, 249, 9))
        assert line_up(answered, self.RALLIES, self.LEFT, {7: [(221, 249)]}, FPS) == []

        # 9 plays the last three rallies for 6: neither is clearly of the lineup.
        came = [p for p in self.match(*[self.piece(7, a, b, 9) for a, b in self.RALLIES[2:]]) if p.track != 6 or p.start < 200]
        assert line_up(came, self.RALLIES, self.LEFT, fps=FPS) == []

        # A set of its own, seven players in it.
        assert line_up(self.match(self.piece(7, 221, 249, 9)), self.RALLIES, [1, 1, 2, 1, 1], fps=FPS) == []


class TestAnswers:
    segments = [
        Segment(1, list(range(0, 10)), [(0.0, 0.0)] * 10, team=1),
        Segment(1, list(range(20, 30)), [(0.0, 0.0)] * 10, team=1),
        Segment(2, list(range(0, 10)), [(0.0, 0.0)] * 10, team=1),
    ]

    def test_refers_to_a_track_a_piece_of_it_or_a_previous_identity(self):
        before = [(1, 3), None, (1, 3)]

        assert resolve({"track": 1}, self.segments, before) == [0, 1]
        assert resolve({"track": 1, "frame": 18}, self.segments, before) == [1]
        assert resolve({"team": 1, "identity": 3}, self.segments, before) == [0, 2]

    def test_jersey_numbers_part_two_numbers(self):
        jerseys = {(5, 1): 12, (25, 1): 12, (5, 2): 7}

        assert jersey_links(self.segments, jerseys) == [[[2], [0, 1]]]

    def test_finder_answers_as_lookup_does(self):
        table = [(1, 0, 10, 1, 3), (1, 20, 30, 2, 0), (1, 40, 50, 2, 7), (2, 5, 9, 1, 4)]
        find = finder(table)

        for track in (1, 2, 3, None):
            for frame in range(-2, 60):
                assert find(track, frame) == lookup(table, track, frame), (track, frame)

    def test_the_end_of_the_match_cuts_the_tracks_still_there(self):
        rows = [row(50, 1), row(150, 1), row(50, 2)]

        assert ended_cuts(Boxes(rows), 100) == {1: [99]}

    def test_a_piece_answered_on_the_other_team_links_to_its_number_there(self):
        segments = [Segment(1, [5], [(0.0, 0.0)], team=2), Segment(2, [5000], [(0.0, 0.0)], team=1), Segment(3, [9000], [(0.0, 0.0)], team=2)]
        jerseys = {(5, 1): 25, (5000, 2): 25, (9000, 3): 7}

        assert jersey_links(segments, jerseys) == [[[2], [0]]]
        answered_teams(segments, [[0, 1]])

        assert [s.team for s in segments] == [2, 2, 2]
        assert jersey_links(segments, jerseys) == [[[2], [0, 1]]]

    def test_an_answer_moves_the_piece_given_and_not_its_whole_number(self):
        jerseys = {(5, 1): 12, (25, 1): 12, (5, 2): 7}

        assert jersey_links(self.segments, jerseys, [[0, 1, 2]]) == []
        assert jersey_links(self.segments, jerseys, [[0, 1], [1, 2]]) == []
        assert jersey_links(self.segments, jerseys, [[0, 2]]) == []


    def test_names_join_the_same_name_whatever_the_case_and_part_two_names(self):
        names = [({"track": 1, "frame": 5}, "Julie"), ({"track": 1, "frame": 25}, "julie "), ({"track": 2, "frame": 5}, "Léa")]

        assert name_links(self.segments, names, [None] * 3) == ([[0, 1]], [[[0, 1], [2]]])

    def test_each_piece_aims_at_the_name_its_card_had_before(self):
        # Julie's pin on piece 0, Léa's on piece 1; piece 2 on Julie's card, then on a card holding both.
        names = [({"track": 1, "frame": 5}, "Julie"), ({"track": 1, "frame": 25}, "Léa")]

        assert aims(self.segments, names, [(1, 3), (1, 4), (1, 3)]).tolist() == [0, 1, 0]
        assert aims(self.segments, names, [(1, 3), (1, 3), (1, 3)]).tolist() == [0, 1, -1]


class TestNamed:
    def test_names_the_identity_holding_each_entrys_piece_the_first_entry_winning(self):
        table = [(1, 0, 10, 1, 3), (1, 11, 30, 1, 5), (2, 0, 30, 2, 1)]
        names = [
            {"ref": {"track": 1, "frame": 20}, "name": "Julie", "jersey": 7},
            {"ref": {"track": 1, "frame": 25}, "name": "Léa", "jersey": None},
            {"ref": {"track": 2, "frame": 5}, "name": None, "jersey": 4},
        ]

        assert named(table, names) == {(1, 5): {"name": "Julie", "jersey": 7}, (2, 1): {"name": None, "jersey": 4}}

    def test_keeps_the_jersey_number_given_on_either_card_of_a_player_joined(self):
        table = [(1, 0, 30, 1, 5)]
        names = [
            {"ref": {"track": 1, "frame": 5}, "name": "Jade", "jersey": None},
            {"ref": {"track": 1, "frame": 15}, "name": "Léa", "jersey": 8},
            {"ref": {"track": 1, "frame": 25}, "name": "Jade", "jersey": 10},
        ]

        assert named(table, names) == {(1, 5): {"name": "Jade", "jersey": 10}}


class TestLookup:
    def test_takes_the_segment_holding_the_frame_else_the_nearest(self):
        table = [(1, 0, 10, 1, 3), (1, 11, 30, 1, 5), (1, 31, 50, 1, 0), (2, 0, 30, 2, 1)]

        assert lookup(table, 1, 15) == (1, 5)
        assert lookup(table, 2, 40) == (2, 1)
        assert lookup(table, 3, 15) is None

    def test_a_segment_without_identity_lends_no_neighbours_number(self):
        table = [(1, 0, 10, 1, 3), (1, 11, 30, 1, 0)]

        assert lookup(table, 1, 20) is None


class TestTouchIdentity:
    def test_a_piece_without_identity_takes_its_tracks_nearest_one_within_the_limit(self):
        table = [(1, 0, 10, 1, 3), (1, 11, 30, 1, 0), (1, 31, 40, 1, 5), (1, 41, 200, 1, 0)]

        assert touch_identity(table, 1, 20, FPS) == (1, 3)
        assert touch_identity(table, 1, 29, FPS) == (1, 5)
        assert touch_identity(table, 1, 15, FPS) == (1, 3)
        assert touch_identity(table, 1, 150, FPS) is None
        assert touch_identity(table, 2, 20, FPS) is None
        assert touch_identity(table, 1, 35, FPS) == (1, 5)


class TestSharpen:
    def test_weights_the_direction_telling_confirmed_players_apart(self):
        # Two players confirmed by answers differ along x; everyone varies as much along y.
        v = np.array([[1.0, 1.0], [1.0, -1.0], [-1.0, 1.0], [-1.0, -1.0], [0.0, 1.0]]) / np.sqrt(2)
        sharp = sharpen(v, np.ones(5), [(0, 1), (2, 3)], share=0.5)

        assert abs(sharp[0, 0]) > abs(sharp[0, 1])
        assert np.allclose(np.linalg.norm(sharp, axis=1), 1)

    def test_leaves_the_vectors_without_two_confirmed_players(self):
        v = np.eye(3)

        assert np.array_equal(sharpen(v, np.ones(3), [(0, 1)]), v)


class TestJerseyLinks:
    def test_two_numbers_part_their_pieces_and_one_number_joins_none(self):
        # Number 10 on tracks 1 and 2 at the same time, then on track 3 later; number 8 on track 4.
        segments = [Segment(1, list(range(0, 10)), []), Segment(2, list(range(5, 15)), []), Segment(3, list(range(20, 30)), []), Segment(4, list(range(0, 10)), [])]
        for s in segments:
            s.team = 1

        assert jersey_links(segments, {(0, 1): 10, (5, 2): 10, (20, 3): 10, (0, 4): 8}) == [[[3], [0, 1, 2]]]

    def test_a_number_mostly_read_on_the_other_team_links_nobody(self):
        # Number 38 on team 2's track 1 for 100 frames, on team 1's track 2 for 10 (a player on the wrong side), 16 on team 1's track 3.
        segments = [Segment(1, list(range(0, 100)), [], team=2), Segment(2, list(range(100, 110)), [], team=1), Segment(3, list(range(100, 110)), [], team=1)]
        jerseys = {(0, 1): 38, (100, 2): 38, (100, 3): 16}

        assert jersey_links(segments, jerseys) == []
        segments[1].frames = list(range(100, 200))
        assert jersey_links(segments, jerseys) == [[[2], [1]]]


class TestDoubts:
    def test_leaves_out_the_answered_pieces_keeping_their_doubt(self):
        # Two identities of team 1 and a third piece between them, answered or not.
        segments = [
            Segment(1, list(range(0, 50)), [(0.0, 0.0)] * 50, team=1, identity=1),
            Segment(2, list(range(0, 50)), [(1.0, 0.0)] * 50, team=1, identity=2),
            Segment(3, list(range(100, 150)), [(0.5, 0.0)] * 50, team=1, identity=1),
        ]
        v = np.array([[1.0, 0.0], [0.0, 1.0], [0.7071, 0.7071]])
        cannot = [{1}, {0}, set()]
        asked = doubts(segments, v, np.ones(3), cannot, FPS, {})
        assert [q["track"] for q in asked["segments"]] == [3]
        answered = doubts(segments, v, np.ones(3), cannot, FPS, {}, {2})
        assert answered["segments"] == []
        assert segments[2].runner_up == 2 and segments[2].confidence < 1


class TestLeftovers:
    def test_an_unnamed_sliver_of_a_team_s_time_is_no_card(self):
        seconds = {(2, 1): 2700.0, (2, 2): 2500.0, (2, 3): 2900.0, (2, 18): 93.0, (2, 19): 90.0, (1, 4): 100.0, (1, 5): 120.0}
        assert leftovers(seconds, {(2, 19): {"name": "Noé"}}) == {(2, 18)}

    def test_time_on_court_adds_each_identity_s_pieces(self):
        # track, start, end, team, identity; identity 0 is no one.
        table = [(1, 0, 49, 1, 3), (2, 100, 149, 1, 3), (3, 0, 24, 2, 3), (4, 0, 99, 1, 0)]
        assert on_court(table, 50.0) == {(1, 3): 2.0, (2, 3): 0.5}


class TestEmbedCache:
    def test_the_cache_is_closed_before_it_is_written_again(self, tmp_path, monkeypatch):
        # Windows replaces no file still open, even by the process writing it.
        from contextlib import contextmanager

        from volleyball_stats import ball, decode, files, identity
        from volleyball_stats.players import Row

        rows = [Row(f, t, (x, 10.0, x + 30, 90.0), 0.9, (25.0, 90.0), (0.0, 0.0)) for t, x in ((1, 5.0), (2, 45.0)) for f in (0, 1)]
        boxes = Boxes(rows)
        segments = split(boxes, covers(boxes))
        monkeypatch.setattr(ball, "default_device", lambda: "cpu")
        monkeypatch.setattr(identity, "load_reid", lambda device: None)
        monkeypatch.setattr(identity, "describe", lambda crops, model, device: np.ones((len(crops), identity.DIM)))
        monkeypatch.setattr(decode, "frames_at", lambda video, wanted: ((f, np.zeros((120, 80, 3), np.uint8)) for f in sorted(wanted)))
        cache = tmp_path / "embeddings.npz"
        identity.embed(tmp_path / "v.mp4", segments[:1], cache)
        opened, load = [], np.load
        monkeypatch.setattr(np, "load", lambda *a, **k: opened.append(load(*a, **k)) or opened[-1])
        replacing = files.replacing

        @contextmanager
        def closed_first(path, mode):
            assert all(z.fid is None for z in opened)
            with replacing(path, mode) as f:
                yield f

        monkeypatch.setattr(files, "replacing", closed_first)
        vectors, counts = identity.embed(tmp_path / "v.mp4", segments, cache)
        assert opened and vectors.shape == (2, identity.DIM)

        # Both are kept when an answer leaves one: taken back, it needs no pass over the video.
        identity.embed(tmp_path / "v.mp4", segments[1:], cache)
        monkeypatch.setattr(decode, "frames_at", lambda *_: pytest.fail("decoded again"))
        identity.embed(tmp_path / "v.mp4", segments, cache)


def test_a_piece_said_no_player_takes_its_track_but_what_answers_or_a_name_tie_to_a_player():
    from volleyball_stats.identity import Refs, not_players

    seg = lambda track, a, b: Segment(track, list(range(a, b)), [(0.0, 0.0)] * (b - a), team=1)  # noqa: E731
    # Track 8: a referee's, but a piece left unmarked on a card (20-30), one on a named card last run (30-40) and one
    # past the owner's cut (50-60); track 9 untouched.
    segments = [seg(8, 0, 10), seg(8, 10, 20), seg(8, 20, 30), seg(8, 30, 40), seg(8, 40, 50), seg(8, 50, 60), seg(9, 0, 10)]
    before = [None, (1, 3), (1, 3), (1, 4), (1, 3), (1, 3), (1, 4)]
    answers = {"not_player": [{"track": 8, "frame": 5}], "cut": [{"track": 8, "frame": 50}], "log": [{"rest": [{"track": 8, "frame": 25}]}]}
    names = [({"track": 9, "frame": 5}, "Léa")]
    assert not_players(segments, Refs(segments, before), answers, names) == {0, 1, 4}
    assert not_players(segments, Refs(segments, before), {}, names) == set()
    # The other pieces of a card discarded whole go alone, but those tied to a player.
    answers = {**answers, "not_player": [{"track": 8, "frame": f, "card": True} for f in (5, 25, 35)]}
    assert not_players(segments, Refs(segments, before), answers, names) == {0}


def test_a_piece_the_user_named_is_never_given_to_the_one_the_lineup_misses(monkeypatch):
    rows = [Row(frame, track, (100.0 * track, 100.0, 100.0 * track + 40, 200.0), 0.9, (0.0, 0.0), (-2.0 - track, 0.0)) for track in (1, 2) for frame in range(200)]
    monkeypatch.setattr(identity, "embed", lambda video, segments, cache, share: (np.eye(8)[[s.track for s in segments]], np.ones(len(segments))))
    kept = []
    monkeypatch.setattr(identity, "line_up", lambda pieces, windows, left, answered, fps: kept.append(answered) or [])

    identity.identify(None, rows, [(0, 199)], [1], FPS, names=[({"track": 2, "frame": 50}, "Julie")])
    identity.identify(None, rows, [(0, 199)], [1], FPS)

    assert kept == [{2: [(0, 199)]}, {}]
