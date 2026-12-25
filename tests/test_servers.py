import numpy as np
import pytest

from volleyball_stats import identity, servers
from volleyball_stats.players import Row
from volleyball_stats.servers import Serve

FPS = 50.0


def serves(order: list[int | None], team: int = 1, turn: int = 1, start: int = 0) -> list[Serve]:
    """Two teams serving in turn, `team` by the players of `order`, each `turn` serves long, the other one by 11 to 16."""
    out = []
    for k, who in enumerate(order):
        out += [Serve(start + 1000 * k + 100 * n, team, 1, who) for n in range(turn)]
        out.append(Serve(start + 1000 * k + 500, 3 - team, 1, 11 + k % 6))
    return out


class TestTold:
    def test_the_one_whose_turn_it_is(self):
        order = [1, 2, 3, 4, 5, 6, 1, None, 3, 4, None, 6, 1]

        assert servers.told(serves(order)) == {7000: 2, 10000: 5}

    def test_every_serve_of_their_turn(self):
        found = serves([1, 2, 3, 4, 5, 6, 1, 2, 3], turn=3)
        found = [s._replace(who=None) if s.frame in (7100, 7200) else s for s in found]

        assert servers.told(found) == {7100: 2, 7200: 2}

    def test_a_missed_turn_and_a_wrong_name_do_not_lose_the_order(self):
        # The turn of 3 is missed the first time, 5 is taken for 1 once.
        assert servers.told(serves([1, 2, 4, 5, 6, 1, 2, 3, 4, 1, 6, 1, None, 3])) == {12000: 2}

    @pytest.mark.parametrize("order", ([1, 2, 3, 4, 5, 6, 1, 2], [1, 2, None, 4, 5, 6], [1, 2, 3, 4, 5, 1, 2, None]))
    def test_nothing_when_all_are_seen_or_the_order_is_not_known(self, order):
        assert servers.told(serves(order)) == {}

    def test_each_set_has_its_own_order(self):
        first, second = serves([1, 2, 3, 4, 5, 6, 1]), [s._replace(set=2) for s in serves([1, 3, 2, 4, 5, 6, 1, None], start=50_000)]

        assert servers.told(first + second) == {57000: 3}


class TestUnseen:
    BOX = (100.0, 100.0, 150.0, 200.0)

    def test_someone_on_the_court_with_the_ball_far_from_them(self):
        assert servers.unseen((400.0, 100.0), self.BOX, (4.5, 2.0)) and servers.unseen((400.0, 100.0), self.BOX, (-4.5, 2.0))

    def test_not_a_server_behind_the_line_nor_one_with_the_ball_at_hand(self):
        assert not servers.unseen((400.0, 100.0), self.BOX, (9.5, 2.0)) and not servers.unseen((125.0, 60.0), self.BOX, (4.5, 2.0))


class TestSettle:
    def rows(self, tracks: dict[int, int] | None = None) -> list[dict]:
        """Nine rallies, their serves by turns of two teams of six, the players' numbers their tracks'."""
        out = []
        for s in serves([1, 2, 3, 4, 5, 6, 1, 2, 3]):
            track = (tracks or {}).get(s.frame, s.who)
            out.append({"frame": s.frame, "x": 0, "y": 0, "type": "serve", "track": str(track), "gap": "0.4", "sure": "0.9", "team": str(s.team), "identity": track})
            out.append({"frame": s.frame + 40, "x": 0, "y": 0, "type": "pass", "track": "4", "gap": "0.4", "sure": "0.9", "team": str(3 - s.team), "identity": 4})
        return out

    def boxes(self) -> identity.Boxes:
        """Everyone behind the line with the ball in hand, but track 40, on the court far from it."""
        place = lambda track: ((500.0, 0.0, 550.0, 100.0), (4.0, 0.0)) if track == 40 else ((-20.0, -20.0, 20.0, 80.0), (9.5, 0.0))  # noqa: E731
        return identity.Boxes([Row(frame, track, place(track)[0], 0.9, (0.0, 0.0), place(track)[1]) for track in [*range(1, 7), *range(11, 17), 40] for frame in range(0, 9000, 5)])

    def settled(self, rows: list[dict]) -> list[dict]:
        servers.settle(rows, self.boxes(), [(s["frame"], s["frame"] + 100) for s in rows if s["type"] == "serve"], [1] * 18, FPS)
        return rows

    def test_a_teammate_on_the_court_gives_the_serve_to_the_one_whose_turn_it_is(self):
        rows = self.settled(self.rows({7000: 40}))

        row = next(r for r in rows if r["frame"] == 7000)
        assert (row["track"], row["gap"], row["sure"], row["identity"]) == ("", "", "", 2)
        assert [r for r in rows if r["frame"] != 7000] == [r for r in self.rows() if r["frame"] != 7000]

    def test_nobody_known_when_the_order_does_not_tell(self):
        rows = self.rows({3000: 40})[:14]
        self.settled(rows)

        assert [(r["track"], r["identity"]) for r in rows if r["frame"] == 3000] == [("", "")]

    def test_a_serve_whose_ball_has_no_place_keeps_its_server(self):
        rows = [{**r, "x": "", "y": ""} for r in self.rows()]

        assert self.settled([dict(r) for r in rows]) == rows

    def test_a_serve_told_so_stays_so(self):
        once = self.settled(self.rows({7000: 40}))

        assert self.settled([dict(r) for r in once]) == once


def test_a_players_place_by_their_nearest_box():
    boxes = identity.Boxes([Row(f, t, (float(f), 0.0, 1.0, 1.0), 0.9, (0.0, 0.0), (float(t), 0.0)) for t in (3, 5) for f in (10, 20)])

    assert boxes.at(5, 18, 5) == ([20.0, 0.0, 1.0, 1.0], [5.0, 0.0]) and boxes.at(5, 40, 5) is None and boxes.at(4, 10, 5) is None


def test_the_likeliest_order_is_followed_through_a_turn_told_twice():
    sure = lambda who: np.log(np.where(np.arange(6) == who, 0.95, 0.01))[None]  # noqa: E731

    assert servers.in_order([sure(k) for k in (0, 1, 1, 2, 3, 4, 5, 0)]) == [0, 1, 1, 2, 3, 4, 5, 0]
