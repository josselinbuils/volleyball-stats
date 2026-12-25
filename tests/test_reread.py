import numpy as np
import pytest

from volleyball_stats import reread

FPS = 50.0


def looks(rng, players: list[int], width: int = 40) -> np.ndarray:
    """A look per piece: its player's (told by a faint direction of their own), under a much wider spread shared by all."""
    own = np.zeros((len(players), width))
    own[np.arange(len(players)), players] = 1.0
    shared = rng.normal(size=(len(players), 4)) * 3
    return np.concatenate([shared, own + rng.normal(size=own.shape) * 0.15], 1)


def side_by_side(count: int, each: int) -> tuple[list[int], np.ndarray, list[set[int]]]:
    """`each` moments with the `count` players on court at once: whose each piece is, when it starts, those it meets."""
    players = [p for _ in range(each) for p in range(count)]
    starts = np.repeat(np.arange(each) * 100, count)
    cannot = [{j for j in range(len(players)) if j != k and starts[j] == starts[k]} for k in range(len(players))]
    return players, starts, cannot


def again(x, label, starts, cannot, fixed=()):
    ones = np.ones(len(x))
    return reread.again(x, ones * 5, ones * 100, starts, np.array(label), cannot, set(fixed), FPS)


class TestAgain:
    def test_two_players_who_left_a_crossing_with_each_other_s_name_have_theirs_back(self):
        players, starts, cannot = side_by_side(6, 30)
        given = np.array(players)
        for k in range(len(given)):
            if starts[k] in (1000, 1500) and given[k] in (2, 4):
                given[k] = 6 - given[k]

        assert again(looks(np.random.default_rng(0), players), given, starts, cannot).tolist() == players

    def test_what_the_owner_said_stays_and_nobody_plays_twice_at_once(self):
        players, starts, cannot = side_by_side(6, 30)
        given = np.array(players)
        a, b = 10 * 6 + 2, 10 * 6 + 4
        given[a], given[b] = 4, 2
        found = again(looks(np.random.default_rng(0), players), given, starts, cannot, [a])

        assert found[a] == 4 and all(found[k] != found[j] for k in range(len(found)) for j in cannot[k] if found[k] >= 0)

    def test_a_piece_with_no_player_takes_the_one_it_looks_like_when_free(self):
        players, starts, cannot = side_by_side(6, 30)
        given = np.array(players)
        given[62] = -1

        assert again(looks(np.random.default_rng(0), players), given, starts, cannot).tolist() == players

    @pytest.mark.parametrize("label", ([], [0, 0, 0], [-1, -1, -1]))
    def test_with_fewer_than_two_players_nothing_moves(self, label):
        x = np.random.default_rng(0).normal(size=(len(label), 8))

        assert again(x, np.array(label, int), np.arange(len(label)), [set() for _ in label]).tolist() == label


def test_players_seen_once_each_keep_their_name():
    assert again(np.eye(8)[:4], [0, 1, 2, 3], np.zeros(4, int), [{0, 1, 2, 3} - {k} for k in range(4)]).tolist() == [0, 1, 2, 3]


def test_a_player_never_loses_their_last_piece():
    # The piece 0 is all of player 1 and looks like player 0's: it keeps its player.
    far = np.array([[0.1, 0.5], [0.1, 0.9], [0.1, 0.9]], np.float32)

    assert reread.exchanged(far, np.array([1, 0, 0]), np.ones(3), [set(), set(), set()], set()).tolist() == [1, 0, 0]


def test_a_chain_swaps_two_players_whole_and_stops_at_a_piece_that_stays():
    label, cannot = np.array([0, 1, 0, 1]), [{1}, {0, 2}, {1, 3}, {2}]

    assert reread.chain(0, 1, label, cannot, set()) == {0: 1, 1: 0, 2: 1, 3: 0}
    assert reread.chain(0, 1, label, cannot, {3}) is None


def test_how_far_a_piece_looks_leaves_out_those_starting_with_it():
    x = np.array([[1.0, 0.0], [1.0, 0.0], [0.0, 1.0]], np.float32)
    far = reread.distances(x, np.array([0, 0, 1]), np.array([5, 5, 9]), 2)

    # The first two start together: neither says how the other looks, and the last is player 1's only one.
    assert far[0, 0] == 0 and far[0, 1] == pytest.approx(1) and far[2, 1] == 0 and far[2, 0] == pytest.approx(1)
