import numpy as np

from volleyball_stats import unseen
from volleyball_stats.attribution import Row

FPS = 50.0


class Flat:
    """A camera over the court: the pixels are its centimeters."""

    def to_court(self, points):
        return points / 100


def told(*contacts):
    return [(frame, 0, 0, kind, side) for frame, kind, side in contacts]


def walk(track, team, x, jump=None):
    """A player standing at `x` for 400 frames, off the ground round `jump`."""
    rows = []
    for f in range(400):
        up = 60 * max(0.0, 1 - ((f - jump) / 15) ** 2) if jump else 0.0
        rows.append(Row(frame=f, track=track, team=team, box=(x * 100, 300 - up, x * 100 + 50, 500 - up), conf=0.9, feet=(x * 100 + 25, 500 - up), court=(x, 1.0)))
    return rows


class TestMissing:
    def gaps(self, *contacts, windows=((0, 1000),)):
        typed = told(*contacts)
        return [(g.kind, g.tells, g.side) for g in unseen.missing(typed, [None] * len(typed), list(windows), 10, FPS)]

    def test_a_set_the_other_team_plays_low_or_nothing_follows(self):
        assert self.gaps((100, "set", "left"), (200, "dig", "right")) == [("attack", "low", "left")]
        assert self.gaps((100, "set", "left"), (200, "floor", "right")) == [("attack", "floor", "left")]
        assert self.gaps((100, "set", "left")) == [("attack", "end", "left")]
        assert self.gaps((100, "set", "left"), (160, "attack", "left"), (200, "dig", "right")) == []

    def test_a_reception_first_in_its_rally_hides_a_serve(self):
        assert self.gaps((100, "pass", "left")) == [("serve", "reception", "right")]
        assert self.gaps((50, "serve", "right"), (100, "pass", "left")) == []

    def test_a_serve_is_not_looked_for_in_the_rally_before(self):
        typed = told((50, "floor", "left"), (200, "pass", "left"))
        (gap,) = unseen.missing(typed, [None, None], [(0, 150), (190, 400)], 10, FPS)
        assert gap.first == 151

    def test_an_attack_long_after_its_first_touch_hides_a_set(self):
        assert self.gaps((100, "dig", "left"), (230, "attack", "left")) == [("set", "long", "left")]
        assert self.gaps((100, "dig", "left"), (180, "attack", "left")) == []


class TestTouches:

    def test_the_player_who_jumps_gets_the_attack(self, monkeypatch):
        monkeypatch.setattr(unseen.ranker, "scores", lambda model, x: 100 * x[:, 0])
        typed = told((100, "set", "left"), (200, "dig", "right"))
        rows = [*walk(1, "left", -2), *walk(2, "left", -3, jump=160), *walk(3, "right", 2, jump=150)]
        ball = np.full((400, 2), np.nan)

        (((frame, x, y, kind, side), track, whose),) = unseen.touches(typed, [1, None], [(50, 300)], unseen.Moments(rows, ball, [180], Flat(), FPS), 10, {"attack": None})

        assert abs(frame - 160) <= 3 and (kind, side, track) == ("attack", "left", 2) and whose > 0.9
        assert x == -275 and y < 300

    def test_nothing_is_added_when_no_moment_stands_out(self, monkeypatch):
        monkeypatch.setattr(unseen.ranker, "scores", lambda model, x: np.zeros(len(x)))
        typed = told((100, "set", "left"), (200, "dig", "right"))

        assert unseen.touches(typed, [1, None], [(50, 300)], unseen.Moments(walk(1, "left", -2), np.full((400, 2), np.nan), [], Flat(), FPS), 10, {"attack": None}) == []

    def doubled(self, typed, touchers, rows):
        return unseen.doubled(typed, touchers, [(0, 390)], unseen.Moments(rows, np.full((400, 2), np.nan), [], Flat(), FPS), 10, {"attack": None, "set": None})

    def test_the_attack_told_twice_is_the_one_of_the_jump(self, monkeypatch):
        monkeypatch.setattr(unseen.ranker, "scores", lambda model, x: 100 * x[:, 0])
        rows = [*walk(1, "left", -2), *walk(2, "left", -3, jump=160), *walk(3, "right", 2)]

        assert self.doubled(told((100, "set", "left"), (130, "attack", "left"), (160, "attack", "left"), (200, "dig", "right")), [1, 1, 2, 3], rows) == [1]
        assert self.doubled(told((100, "set", "left"), (160, "attack", "left"), (190, "attack", "left"), (230, "dig", "right")), [1, 2, 2, 3], rows) == [2]
        assert self.doubled(told((100, "set", "left"), (160, "attack", "left"), (200, "dig", "right")), [1, 2, 3], rows) == []

    def test_a_player_does_not_touch_twice_running(self, monkeypatch):
        monkeypatch.setattr(unseen.ranker, "scores", lambda model, x: np.zeros(len(x)))
        rows = [*walk(1, "left", -2), *walk(2, "left", -3)]

        assert self.doubled(told((100, "set", "left"), (120, "block", "left"), (170, "attack", "left")), [1, 1, 2], rows) == [1]
        # Another player's, or the rally's last: nothing tells which is right.
        assert self.doubled(told((100, "set", "left"), (120, "block", "left"), (170, "attack", "left")), [1, 2, 2], rows) == []
        assert self.doubled(told((100, "set", "left"), (120, "attack", "left")), [1, 1], rows) == []
        assert self.doubled(told((100, "block", "left"), (120, "dig", "left"), (170, "set", "left")), [1, 1, 2], rows) == []

    def test_the_shipped_weights_read_the_columns(self, tmp_path, monkeypatch):
        monkeypatch.delenv(unseen.OVERRIDE, raising=False)
        models = unseen.load(tmp_path)
        assert set(models) == set(unseen.SPANS)
        for model in models.values():
            assert unseen.ranker.scores(model, np.zeros((3, unseen.COLUMNS), np.float32)).shape == (3,)

    def test_the_columns_the_training_hides_are_the_ball_s(self):
        # Seen flying everywhere, or nowhere: only its columns, and all of them, tell the two apart.
        gap = unseen.after_set("low", told((100, "set", "left")), [1], 0, 200, FPS)
        rows = [*walk(1, "left", -2), *walk(2, "left", -3, jump=160)]
        flying = np.column_stack([np.linspace(0, 4000, 400), np.linspace(-900, 100, 400)])
        seen, hidden = (unseen.Moments(rows, ball, [180], Flat(), FPS).columns(gap)[0] for ball in (flying, np.full((400, 2), np.nan)))

        assert np.flatnonzero((seen != hidden).any(0)).tolist() == list(range(unseen.COLUMNS))[unseen.BALL]
        assert not hidden[:, unseen.BALL].any()

    def test_a_benchmark_s_run_does_without_the_step(self, tmp_path, monkeypatch):
        monkeypatch.setenv(unseen.OVERRIDE, unseen.OFF)
        assert unseen.load(tmp_path) is None

    def test_nothing_at_a_frame_a_contact_holds(self, monkeypatch):
        monkeypatch.setattr(unseen.ranker, "scores", lambda model, x: 100 * x[:, 0])
        typed = told((100, "set", "left"), (160, "dig", "right"))
        rows = [*walk(1, "left", -2), *walk(2, "left", -3, jump=160), *walk(3, "right", 2)]

        (((frame, *_), _, _),) = unseen.touches(typed, [1, None], [(50, 300)], unseen.Moments(rows, np.full((400, 2), np.nan), [], Flat(), FPS), 10, {"attack": None})

        assert 150 <= frame < 160


class TestCompleted:
    def completed(self, monkeypatch, typed, windows, rows):
        monkeypatch.setattr(unseen.ranker, "scores", lambda model, x: 100 * x[:, 0])
        sure = {}
        n = len(typed)
        found = unseen.completed(typed, [1] * n, [0.5] * n, sure, windows, unseen.Moments(rows, np.full((400, 2), np.nan), [], Flat(), FPS), 10, dict.fromkeys(("attack", "serve", "set")))
        return (*found, sure)

    def test_an_attack_ending_its_rally_stretches_it_never_into_the_next(self, monkeypatch):
        rows = [*walk(1, "left", -2), *walk(2, "left", -3, jump=160)]

        typed, touchers, gaps, windows, sure = self.completed(monkeypatch, told((100, "set", "left")), [(50, 120)], rows)
        assert [t[3] for t in typed] == ["set", "attack"] and touchers == [1, 2] and gaps == [0.5, None]
        assert windows == [(50, typed[1][0])] and list(sure) == [typed[1][0]]

        typed, _, _, windows, _ = self.completed(monkeypatch, told((100, "set", "left")), [(50, 120), (156, 300)], rows)
        assert all(t[0] < 146 for t in typed) and windows[1] == (156, 300)

    def test_a_serve_opens_its_rally_its_lead_before_the_window(self, monkeypatch):
        rows = [*walk(1, "left", -5), *walk(2, "right", 9, jump=120)]

        typed, _, _, windows, _ = self.completed(monkeypatch, told((200, "pass", "left")), [(190, 300)], rows)

        assert typed[0][3] == "serve" and windows == [(typed[0][0] + 10, 300)]
