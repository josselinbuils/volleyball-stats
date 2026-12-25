import json
from pathlib import Path

import numpy as np
from volleyball_stats.attribution import COURT_MAX_M, CROSS_M, FAR, GAP_S, REACH, SIDE_M, WRIST_CONF, attribute, ball_speeds, box_at, by_wrists, court_metres, distance, gap_to_next, ranked, read_players, unreached, wrist_distance, wrist_order
from volleyball_stats.players import Row, write_csv

FPS = 30.0


def row(frame: int, track: int, box: tuple[float, float, float, float], team: str = "left", x: float = 0.0) -> Row:
    return Row(frame, track, box, 0.9, ((box[0] + box[2]) / 2, box[3]), (x, 0.0), team)


class TestDistance:
    def test_is_zero_inside_and_in_box_heights_outside(self):
        box = (100.0, 200.0, 140.0, 300.0)

        assert distance((120.0, 250.0), box) == 0
        assert distance((160.0, 250.0), box) == 0.2

    def test_the_reach_extends_the_box_upward_only(self):
        box = (100.0, 200.0, 140.0, 300.0)

        assert distance((120.0, 160.0), box, 0.5) == 0
        assert distance((120.0, 140.0), box, 0.5) == 0.1
        assert distance((120.0, 320.0), box, 0.5) == 0.2


class TestBoxAt:
    BOXES = {10: (0.0, 0.0, 10.0, 20.0), 14: (8.0, 0.0, 18.0, 20.0)}

    def test_takes_the_track_s_own_box(self):
        assert box_at(self.BOXES, 10, 5) == (0.0, 0.0, 10.0, 20.0)

    def test_interpolates_over_a_gap_and_holds_the_nearest_box_at_an_end(self):
        assert box_at(self.BOXES, 12, 5) == (4.0, 0.0, 14.0, 20.0)
        assert box_at(self.BOXES, 17, 5) == (8.0, 0.0, 18.0, 20.0)

    def test_is_none_beyond_the_gap(self):
        assert box_at(self.BOXES, 20, 5) is None


class TestAttribute:
    def test_picks_the_nearest_box_of_the_contact_s_side(self):
        # The opponent across the net is nearer to the ball in the image.
        rows = [row(50, 1, (100, 200, 140, 300)), row(50, 2, (200, 200, 240, 300)), row(50, 3, (150, 200, 190, 300), "right")]

        assert attribute([(50, 170, 250, "dig", "left"), (50, 170, 250, "dig", "right")], rows, FPS) == [1, 3]

    def test_floor_net_and_uncovered_contacts_have_no_player(self):
        rows = [row(50, 1, (100, 200, 140, 300))]

        typed = [(50, 120, 250, "floor", "left"), (50, 120, 250, "net", "left"), (50, 120, 250, "set", "right"), (200, 120, 250, "set", "left")]

        assert attribute(typed, rows, FPS) == [None, None, None, None]

    def test_an_attack_goes_to_the_player_under_the_ball_and_a_set_to_the_nearest_box(self):
        # The hitter's arm is outside her box: the ball is 0.3 heights above it. A teammate's box
        # top is level with the ball, 15 px to the side.
        hitter, teammate = row(50, 1, (100, 200, 140, 300)), row(50, 2, (145, 170, 185, 270))
        ball = (130, 170)

        assert 0.3 < REACH
        assert attribute([(50, *ball, "attack", "left"), (50, *ball, "set", "left")], [hitter, teammate], FPS) == [1, 2]

    def test_keeps_a_track_missing_at_the_contact_frame(self):
        # The toucher is lost 3 frames on each side of the contact, a teammate stands 1 height away.
        gap = round(GAP_S * FPS)
        rows = [row(f, 1, (100, 200, 140, 300)) for f in (47, 53)] + [row(f, 2, (240, 200, 280, 300)) for f in range(40, 60)]

        assert gap >= 3
        assert attribute([(50, 120, 250, "pass", "left")], rows, FPS) == [1]


    def test_leaves_out_a_track_standing_past_the_net_at_the_contact_frame(self):
        # Track 1 kept the left side of the player it followed first; it now shows a player of the
        # right side, at the net.
        rows = [row(50, 1, (100, 200, 140, 300), x=SIDE_M + 0.1), row(50, 2, (150, 200, 190, 300), x=-0.3)]

        assert attribute([(50, 120, 250, "block", "left")], rows, FPS) == [2]

    def test_takes_a_track_of_the_other_side_standing_well_inside_the_contact_side(self):
        # Track 2 kept the right side of the player it followed first; it now shows a left player.
        rows = [row(50, 1, (100, 200, 140, 300), x=-3.0), row(50, 2, (150, 200, 190, 300), "right", x=-CROSS_M - 0.5), row(50, 3, (195, 200, 235, 300), "right", x=-0.5)]

        assert attribute([(50, 170, 250, "set", "left")], rows, FPS) == [2]
        assert attribute([(50, 215, 250, "set", "left")], rows, FPS) == [2]

    def test_a_ball_inside_two_boxes_goes_to_the_bigger_one(self):
        # Track 2, nearer the camera, stands in front of track 1 and its box holds track 1's.
        rows = [row(50, 1, (100, 200, 140, 300)), row(50, 2, (90, 180, 160, 340))]

        assert attribute([(50, 120, 250, "pass", "left")], rows, FPS) == [2]

    def test_the_gap_to_the_next_candidate_measures_the_doubt(self):
        rows = [row(50, 1, (100, 200, 140, 300)), row(50, 2, (150, 200, 190, 300))]

        near, alone = ranked([(50, 145, 250, "set", "left"), (50, 120, 250, "set", "right")], rows + [row(50, 3, (0, 200, 40, 300), "right")], FPS)

        assert [round(d, 2) for d, _, _ in near] == [0.05, 0.05] and round(gap_to_next(near), 2) == 0.0
        assert gap_to_next(alone) is None


class TestUnreached:
    def test_a_touch_with_no_player_at_the_ball_is_none(self):
        rows = [row(50, 1, (100, 200, 140, 300)), row(60, 1, (100, 200, 140, 300))]
        # The ball 0.2 box heights to the side of the player, then high above the box and its reach.
        typed = [(50, 160, 250, "set", "left"), (60, 120, 200 - (REACH + FAR + 0.1) * 100, "attack", "left"), (60, 120, 50, "floor", "left")]

        assert unreached(typed, rows, FPS) == {60}

    def test_a_ball_at_the_nearest_player_s_feet_bounced_beside_them(self):
        rows = [row(50, 1, (100, 200, 140, 300))]

        assert unreached([(50, 120, 295, "dig", "left")], rows, FPS) == {50}
        assert unreached([(50, 120, 270, "dig", "left")], rows, FPS) == set()

    def test_a_serve_crossing_the_net_stays_with_no_player_at_the_ball(self):
        rows = [row(60, 1, (100, 200, 140, 300))]
        serve = (60, 120, 200 - (REACH + FAR + 0.1) * 100, "serve", "left")

        assert unreached([serve], rows, FPS, [70]) == set()
        assert unreached([serve], rows, FPS) == {60}


class TestCourtMetres:
    FEET = {1: {50: (0.0, 0.0)}, 2: {50: (3.0, 4.0)}, 3: {48: (1.0, 0.0)}}

    def test_counts_over_the_nearest_candidate_within_the_gap(self):
        found = [(0.0, 0.0, 1), (0.0, 0.0, 2), (0.0, 0.0, 3)]

        assert court_metres(np.array([0.0, 0.0, 1.0]), 50, found, self.FEET, 2) == {1: 0.0, 2: 5.0, 3: 1.0}

    def test_says_nothing_without_a_place_or_feet(self):
        found = [(0.0, 0.0, 1), (0.0, 0.0, 9)]

        assert court_metres(None, 50, found, self.FEET, 2) == {1: 0.0, 9: 0.0}
        assert court_metres(np.array([0.0, 0.0, 1.0]), 50, found, self.FEET, 2) == {1: 0.0, 9: 0.0}

    def test_stops_at_its_maximum(self):
        assert court_metres(np.array([0.0, 0.0, 1.0]), 50, [(0.0, 0.0, 1), (0.0, 0.0, 2)], {1: {50: (0.0, 0.0)}, 2: {50: (0.0, 40.0)}}, 2)[2] == COURT_MAX_M


class TestReadPlayers:
    def test_reads_back_what_players_writes(self, tmp_path):
        rows = [Row(7, 3, (10.5, 20.0, 30.0, 80.0), 0.912, (20.2, 80.0), (-2.5, 1.25), "left")]
        write_csv(rows, tmp_path / "players.csv")

        assert read_players(tmp_path / "players.csv") == rows


class TestWristDistance:
    def test_the_nearest_confident_wrist_of_the_matching_pose_in_box_heights(self):
        box = (100.0, 200.0, 140.0, 300.0)
        keypoints = np.zeros((17, 3))
        # Left wrist 20 px from the ball, right wrist 10 px but unsure.
        keypoints[9], keypoints[10] = (120, 270, WRIST_CONF), (120, 260, WRIST_CONF - 0.1)
        other = np.zeros((17, 3))
        other[9] = (120, 250, 1.0)

        assert wrist_distance((120, 250), box, [[(box, keypoints), ((300, 200, 340, 300), other)]]) == 0.2
        assert wrist_distance((120, 250), box, [[((300, 200, 340, 300), other)]]) is None


class TestWristOrder:
    def test_wrists_reorder_the_close_candidates_and_a_veto_sends_one_last(self):
        found = [(0.05, 0.05, 1), (0.1, 0.1, 2), (0.15, 0.15, 3), (0.9, 0.9, 4)]

        assert [c[2] for c in wrist_order(found, {1: 0.3, 2: 0.1, 3: None, 4: 0.0})] == [2, 1, 3, 4]
        assert [c[2] for c in wrist_order(found, {1: 0.6, 2: None, 3: 0.2, 4: None})] == [3, 2, 4, 1]

    def test_keeps_the_box_holding_the_ball_when_its_wrists_are_not_seen(self):
        found = [(0.0, 0.0, 1), (0.1, 0.1, 2)]

        assert [c[2] for c in wrist_order(found, {1: None, 2: 0.05})] == [1, 2]
        assert [c[2] for c in wrist_order(found, {1: 0.6, 2: 0.7})] == [1, 2]


class TestByWrists:
    def test_poses_kept_in_the_cache_reorder_without_the_video(self, tmp_path):
        rows = [Row(10, 1, (100.0, 200.0, 140.0, 300.0), 0.9, (120.0, 300.0), (-2.0, 0.0), "left"), Row(10, 2, (130.0, 200.0, 170.0, 300.0), 0.9, (150.0, 300.0), (-1.0, 0.0), "left")]
        far, near = np.zeros((17, 3)), np.zeros((17, 3))
        far[9], near[9] = (60, 250, 1.0), (151, 250, 1.0)
        cache = tmp_path / "wrists.json"
        cache.write_text(json.dumps({"10:135:250": [[[list(rows[0].box), far.tolist()], [list(rows[1].box), near.tolist()]]]}), encoding="utf-8")

        out = by_wrists(tmp_path / "none.mp4", [(10, 135, 250, "pass", "left")], [[(0.0, 0.0, 1), (0.0, 0.0, 2)]], rows, 50.0, cache)

        assert [c[2] for c in out[0]] == [2, 1]

    def test_the_learned_order_reads_the_ball_s_speeds(self):
        ball = np.full((30, 2), np.nan)
        ball[:10], ball[11:] = [(100 + 5 * f, 250) for f in range(10)], [(150, 250 - 10 * f) for f in range(19)]

        assert np.allclose(ball_speeds(ball, 10, 50.0), [[50, 0], [0, -100]])
        assert not ball_speeds(None, 10, 50.0).any() and not ball_speeds(ball[:5], 25, 50.0).any()

    def test_one_pass_poses_each_touch_on_its_three_frames(self, monkeypatch):
        from volleyball_stats import attribution

        # Frames 0 to 11 only; each part holds its frame's index, which the fake pose gives back.
        monkeypatch.setattr(attribution.decode, "size", lambda video: (2000, 1000))
        monkeypatch.setattr(attribution.decode, "crops", lambda video, wanted: ((f, [np.full((20, 20, 3), f, np.uint8) for _ in wanted[f]]) for f in sorted(wanted) if f < 12))
        monkeypatch.setattr(attribution, "poses_in", lambda model, part, x0, y0: [([float(part[0, 0, 0])], [[x0, y0]])])

        out = attribution.poses_of(None, Path("v.mp4"), [(5, 1, 2), (0, 3, 4), (6, 1, 2), (11, 5, 6)])

        frames = {k: [p[0][0][0] for p in v] for k, v in out.items()}
        assert frames == {"0:3:4": [0, 1], "5:1:2": [4, 5, 6], "6:1:2": [5, 6, 7], "11:5:6": [10, 11]}


class TestReadPlayersFields:
    HEADER = "frame,track,team,x1,y1,x2,y2,conf,feet_x,feet_y,court_x,court_y\n"

    def test_reads_every_field_as_the_csv_reader_does(self, tmp_path):
        path = tmp_path / "players.csv"
        path.write_text(self.HEADER + "3,7,left,1.5,2.25,3,4,0.9,5,6,-1.2,3.4\n4,8,right,1,2,3,4,0.8,5,6,7.5,8\n", encoding="utf-8")

        rows = read_players(path)

        assert rows == [
            Row(3, 7, (1.5, 2.25, 3.0, 4.0), 0.9, (5.0, 6.0), (-1.2, 3.4), "left"),
            Row(4, 8, (1.0, 2.0, 3.0, 4.0), 0.8, (5.0, 6.0), (7.5, 8.0), "right"),
        ]
        assert isinstance(rows[0].frame, int)

    def test_a_file_without_rows_gives_none(self, tmp_path):
        path = tmp_path / "players.csv"
        path.write_text(self.HEADER, encoding="utf-8")

        assert read_players(path) == []
