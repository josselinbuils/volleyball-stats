import json

import numpy as np
import pytest

from volleyball_stats import decode, gesture, gesture_training, trainings
from volleyball_stats.court import Calibration
from volleyball_stats.players import Row

FPS = 50.0
WINDOWS = [(100, 400)]
TYPED = [(110, 500, 400, "serve", "left"), (200, 1500, 600, "pass", "right"), (260, 1600, 500, "set", "right"), (900, 30, 40, "attack", "left")]


def box(frame: int, track: int, x1: float, y1: float, x2: float, y2: float) -> Row:
    return Row(frame, track, (x1, y1, x2, y2), 0.9, (0.0, 0.0), (0.0, 0.0), "")


def ball(count: int = 600, **places) -> np.ndarray:
    """A ball at (1000, 500) of the first and last frames, or at `places` (f110=(x, y))."""
    out = np.full((count, 2), np.nan)
    out[[0, -1]] = 1000.0, 500.0
    for name, place in places.items():
        out[int(name[1:])] = place
    return out


def views(windows=WINDOWS, track=None, rows=()):
    return gesture.views(windows, ball() if track is None else track, rows, FPS, (3840, 2160))


def table(touchers=(7, None, 8, None), new=()):
    return gesture.table(TYPED, list(touchers), WINDOWS, FPS, Calibration(np.eye(3)), {}, new)


def told(frames: list[int], **shares) -> gesture.Told:
    """What the networks tell at `frames`: nothing but at `shares` (f110=("serve", 0.9))."""
    out = np.zeros((len(frames), len(gesture.LABELS)), np.float32)
    out[:, gesture.NONE] = 1
    for name, (kind, share) in shares.items():
        k = frames.index(int(name[1:]))
        out[k, gesture.NONE], out[k, gesture.LABELS.index(kind)] = 1 - share, share
    return gesture.Told(np.array(frames, float), out)


class TestViews:
    def test_one_every_quarter_second_on_the_video_s_own_grid_over_the_rallies_and_round_them(self):
        seen = views()

        assert seen.middles[0] == 36 and seen.middles[-1] == 468 and set(np.diff(seen.middles)) == {12} and not (seen.middles % 12).any()
        # A rally starting a little sooner keeps them, two rallies close by share theirs.
        assert set(seen.middles) <= set(views([(95, 400)]).middles) and len(views([(100, 400), (410, 500)]).middles) == len(np.unique(views([(100, 500)]).middles))

    def test_round_the_ball_as_wide_as_the_players_near_it(self):
        rows = [box(f, 1, 900, 300, 1000, 600) for f in range(200)] + [box(f, 2, 900, 300, 1000, 700) for f in range(200, 600)]
        seen = views(rows=rows)

        assert seen.squares[0].tolist() == [685, 298, 1315, 928] and seen.squares[-1][2] - seen.squares[-1][0] == 840
        # The ball a little above its middle, straight between the frames that show it.
        assert seen.balls[0, 0] == pytest.approx([0.5, 0.3206], abs=1e-3)
        moved = views(track=ball(f0=(0, 500), f599=(5990, 500)))
        assert moved.balls[5, 1, 0] - moved.balls[5, 0, 0] == pytest.approx(60 / 420, abs=1e-3)

    def test_never_out_of_the_picture(self):
        seen = views(track=ball(f0=(0, 0), f599=(0, 0)))

        assert (seen.squares[:, :2] == 0).all()

    def test_none_without_a_ball(self):
        assert not len(views(track=np.full((600, 2), np.nan)).middles)

    def test_each_moment_told_by_two_views(self):
        numbers, frames = gesture.moments(views())

        assert frames[0].tolist() == [28.5, 34.5, 40.5, 46.5] and numbers[1, 0] == numbers[0, 2] and frames[1, 0] == frames[0, 2]


class TestWatched:
    @pytest.fixture
    def asked(self, monkeypatch):
        """The frames read, the video model faked: a view's value is its first frame's."""
        read = []

        def crops(path, wanted, make):
            read.append(sorted(wanted))
            for f in sorted(wanted):
                yield f, [make(np.full((y2 - y1, x2 - x1, 3), f % 251, np.uint8)) for x1, y1, x2, y2 in wanted[f]]

        monkeypatch.setattr(decode, "crops", crops)
        monkeypatch.setattr(gesture, "eye", lambda on: lambda clips, balls: np.full((len(clips), *gesture.VIEW), clips[:, :1, 0, 0, 0].reshape(-1, 1, 1, 1), np.float16))
        return read

    def test_watched_once_while_the_video_is_the_same(self, tmp_path, asked):
        video, cache = tmp_path / "match.mp4", tmp_path / "cache"
        video.write_bytes(b"video")
        store, at = gesture.watched(video, views(), cache, "cpu")
        assert store.shape[0] == 37 and [int(store[k, 0, 0, 0]) for k in at[:2]] == [36 - 21, 48 - 21] and len(asked) == 1

        # Only what a longer rally adds.
        store, at = gesture.watched(video, views([(100, 430)]), cache, "cpu")
        assert store.shape[0] == 40 and asked[1][0] == 480 - 21 and int(store[at[-1], 0, 0, 0]) == (504 - 21) % 251

        gesture.watched(video, views(), cache, "cpu")
        assert len(asked) == 2
        del store  # Windows cuts no file a view holds open
        video.write_bytes(b"another video")
        gesture.watched(video, views(), cache, "cpu")
        assert len(asked) == 3

    def test_watched_again_when_the_data_is_lost_or_short_never_read_empty(self, tmp_path, asked):
        video, cache = tmp_path / "match.mp4", tmp_path / "cache"
        video.write_bytes(b"video")
        gesture.watched(video, views(), cache, "cpu")
        with open(cache / "views.f16", "r+b") as f:
            f.truncate(gesture.NBYTES * 2)
        assert gesture.known(video, cache) == {}
        gesture.watched(video, views(), cache, "cpu")
        assert len(asked) == 2 and len(gesture.known(video, cache)) == 37

    def test_watched_again_when_its_rows_were_written_over_midway(self, tmp_path, monkeypatch, asked):
        video, cache = tmp_path / "match.mp4", tmp_path / "cache"
        video.write_bytes(b"video")
        gesture.watched(video, views(), cache, "cpu")
        video.write_bytes(b"another video")
        monkeypatch.setattr(gesture, "cut", lambda *_: (_ for _ in ()).throw(OSError("stopped")))
        with pytest.raises(OSError, match="stopped"):
            gesture.watched(video, views(), cache, "cpu")
        video.write_bytes(b"video")
        assert gesture.known(video, cache) == {}

    def test_whole_again_once_what_is_no_longer_asked_outnumbers_the_rest(self, tmp_path, asked):
        video, cache = tmp_path / "match.mp4", tmp_path / "cache"
        video.write_bytes(b"video")
        gesture.watched(video, views(), cache, "cpu")

        gesture.watched(video, views([(150, 160)]), cache, "cpu")

        assert len(gesture.known(video, cache)) == 13 and (cache / "views.f16").stat().st_size == 13 * gesture.NBYTES

    def test_the_clips_of_the_model_of_before_make_room(self, tmp_path, asked):
        video, cache = tmp_path / "match.mp4", tmp_path / "cache"
        video.write_bytes(b"video")
        cache.mkdir()
        for old in ("clips.u8", "index.json"):
            (cache / old).write_text("{}", encoding="utf-8")

        gesture.watched(video, views(), cache, "cpu")

        assert sorted(p.name for p in cache.iterdir()) == ["views.f16", "views.json"]

    def test_the_views_past_the_video_s_end_are_read_black(self, tmp_path, monkeypatch, asked):
        video = tmp_path / "match.mp4"
        video.write_bytes(b"video")
        crops = decode.crops
        monkeypatch.setattr(decode, "crops", lambda path, wanted, make: ((f, parts) for f, parts in crops(path, wanted, make) if f < 440))

        store, at = gesture.watched(video, views(), tmp_path / "cache", "cpu")

        assert store.shape[0] == 37 and int(store[at[-1], 0, 0, 0]) == (468 - 21) % 251 * (468 - 21 < 440)


class TestToldBy:
    def test_a_moment_s_share_over_the_views_and_the_networks(self):
        torch = pytest.importorskip("torch")
        seen = views([(100, 101)])
        net = gesture.networks(2).eval()
        store = np.random.default_rng(0).normal(size=(len(seen.middles), *gesture.VIEW)).astype(np.float16)

        found = gesture.told_by(net, store, list(range(len(store))), seen, "cpu")

        numbers, _ = gesture.moments(seen)
        with torch.no_grad():
            each = net(torch.from_numpy(store).float().reshape(1, len(store), -1, gesture.AXES).expand(2, -1, -1, -1)).softmax(3).mean(0).numpy()
        assert len(found.frames) == len(np.unique(numbers)) and (np.diff(found.frames) == 6).all() and np.allclose(found.shares.sum(1), 1, atol=1e-5)
        assert np.allclose(found.shares[2], (each[0, 2] + each[1, 0]) / 2, atol=1e-5)


class TestAdded:
    FRAMES = list(range(100, 402, 6))

    def test_the_moments_likely_a_touch_without_a_contact_by_them(self):
        shown = told(self.FRAMES, f112=("serve", 0.9), f154=("dig", 0.4), f160=("dig", 0.8), f220=("set", 0.2), f304=("attack", 0.7))

        found = gesture.added(shown, TYPED, WINDOWS, ball(f304=(700, 300)), Calibration(np.eye(3)), FPS)

        # The serve has its contact, 154 is the same touch as 160, 220 is hardly one.
        assert [(t[0], t[3]) for t in found] == [(160, "dig"), (304, "attack")] and found[1][1:3] == (700, 300)

    def test_none_out_of_the_rallies(self):
        assert gesture.added(told([600, 606], f600=("dig", 0.9)), TYPED, WINDOWS, ball(700), Calibration(np.eye(3)), FPS) == []


class TestReaching:
    def test_a_rally_goes_on_to_a_touch_found_after_its_end_short_of_the_next_one(self):
        windows = [(100, 400), (440, 600)]

        assert gesture.reaching(windows, FPS) == [(100, 423), (440, 675)] and gesture.reaching([], FPS) == []
        assert gesture.carried(windows, [300, 410, 660, 700], FPS) == [(100, 410), (440, 660)]


class TestTable:
    def test_each_contact_s_place_in_its_rally(self):
        found = table()

        assert [(t["index"], t["count"], t["prev_type"], t["next_type"]) for t in found[:3]] == [(0, 3, "start", "pass"), (1, 3, "serve", "set"), (2, 3, "pass", "end")]
        assert found[1]["prev_s"] == pytest.approx(90 / FPS) and found[2]["side_run"] == 2 and found[3]["count"] == 1 and found[3]["rally"] < 0

    def test_what_the_heads_read_a_row_a_contact(self):
        rows = table(new=[False, True, False, False])
        shown = told([98, 104, 110, 116, 122], f110=("serve", 0.9), f116=("serve", 0.3))

        x = gesture.columns(shown, rows, FPS)

        tab = x[:, gesture.SHOWN :]
        assert x.shape == (4, gesture.READ) and tab[0, gesture.LABELS.index("serve")] == 1 and tab[1, gesture.LABELS.index("pass")] == 1 and tab[:, -1].tolist() == [0, 1, 0, 0]
        assert np.exp(x[0, 0]) == pytest.approx(0.901) and x[0, len(gesture.LABELS) : gesture.SHOWN] == pytest.approx([0, 0, 0.3, 0])
        # No moment told near the attack out of the rallies.
        assert x[3, : len(gesture.LABELS)] == pytest.approx(np.log(0.05)) and gesture.columns(shown, [], FPS).shape == (0, gesture.READ)


class TestWholeRally:
    def test_what_is_read_of_each_moment(self):
        rows = table(new=[False, True, False, False])
        x = gesture.curve(told([104, 110, 116, 200], f110=("serve", 0.9)), rows, FPS)

        # The serve's contact by its moment; the pass, which the video alone shows, is no contact.
        assert x.shape == (4, gesture.CURVE) and x[:, len(gesture.LABELS)].tolist() == [0, 1, 0, 0] and x[1, len(gesture.LABELS) :].tolist() == [1, 0, 1, 0, 1, *[0] * 8]
        assert np.exp(3 * x[1, 0]) == pytest.approx(0.901)

    def test_a_rally_is_cut_where_moments_are_missing(self):
        assert gesture.stretches(np.array([104, 110, 116, 200, 206.0]), FPS) == [(0, 3), (3, 5)] and gesture.stretches(np.zeros(0), FPS) == []

    def test_a_moment_knows_what_comes_before_and_after_not_the_other_rallies_nor_what_fills_up(self):
        torch = pytest.importorskip("torch")
        net = gesture.readers(2).eval()
        x = torch.randn(2, 1, 60, gesture.CURVE)
        there = torch.arange(60).expand(2, 1, 60) < 40
        with torch.no_grad():
            alone = net(x[:, :, :40], there[:, :, :40])
            assert torch.allclose(net(x, there)[:, :, :40], alone, atol=1e-5)
            x[:, :, 30] += 5
            moved = (net(x[:, :, :40], there[:, :, :40]) - alone).abs().sum(3)[0, 0] > 1e-6
        assert moved[0] and moved[39]

    def test_told_again_for_each_moment_over_the_networks(self):
        pytest.importorskip("torch")
        seen = told([104, 110, 116, 200, 206], f110=("serve", 0.9))

        again = gesture.told_again(gesture.readers(3).eval(), seen, table(), FPS, "cpu")

        assert again.frames is seen.frames and again.shares.shape == seen.shares.shape and again.shares.sum(1) == pytest.approx(1)

    def test_what_is_told_of_the_contacts_beside_each_one_in_its_rally(self):
        rows = table()
        shares = np.eye(4, len(gesture.LABELS), dtype=np.float32)

        x = gesture.beside(shares, rows, FPS).reshape(4, 2 * gesture.BESIDE, -1)

        # Two before the set: the serve from the other side, 3 s sooner. None after it: the attack is out of its rally.
        assert x[2, 0].tolist() == [*shares[0], 1.5, 1, 0] and x[2, 1, -3:].tolist() == pytest.approx([0.6, 1, 1]) and x[2, 2].tolist() == [*[0] * len(gesture.LABELS), 2, 0, 0]
        assert gesture.columns(told([110]), rows, FPS, told([110])).shape == (4, gesture.WHOLE) and gesture.columns(told([110]), [], FPS, told([110])).shape == (0, gesture.WHOLE)


class TestSpans:
    def test_every_moment_of_a_rally_once_filled_up_with_none(self):
        rng = np.random.default_rng(0)
        cut = gesture_training.spans([(0, 300), (300, 305), (310, 400)], 999, rng)

        kept = cut[cut != 999]
        assert cut.shape[1] == gesture_training.SPAN and len(set(kept)) == len(kept) and set(range(20, 280)) <= set(kept) and not set(range(300, 310)) & set(kept)
        assert gesture_training.spans([], 999, rng).shape == (0, gesture_training.SPAN)


class TestFitReaders:
    def test_it_learns_what_the_moments_before_tell(self):
        torch = pytest.importorskip("torch")
        # A "dig" is what comes three moments after a mark, unseen itself.
        rng, x, y = np.random.default_rng(1), [], []
        for _ in range(2):
            at = np.sort(rng.choice(np.arange(5, 2900, 12), 200, replace=False))
            a, b = np.zeros((3000, gesture.CURVE), np.float32), np.full(3000, gesture.NONE)
            a[at, 0], b[at + 3] = 1, gesture.LABELS.index("dig")
            x.append(a)
            y.append(b)

        net = gesture_training.fit_readers(x, y, [[(0, 3000)]] * 2, [[0], []], "cpu")

        alone = gesture_training.part_of(net, gesture.readers, 0, gesture.MEMBERS)
        with torch.no_grad():
            found = alone(torch.from_numpy(x[0])[None, None].expand(gesture.MEMBERS, -1, -1, -1), torch.ones(gesture.MEMBERS, 1, 3000, dtype=torch.bool)).softmax(3).mean(0)[0].argmax(1).numpy()
        assert (found == y[0]).mean() > 0.99


class TestKinds:
    def test_the_likeliest_type_none_for_no_touch_and_no_floor_added(self):
        p = np.zeros((4, len(gesture.LABELS)), np.float32)
        p[0, [gesture.NONE, gesture.LABELS.index("dig")]] = 0.4, 0.3
        p[1, [gesture.NONE, gesture.LABELS.index("set")]] = 0.65, 0.35
        p[2:, gesture.LABELS.index("floor")] = 1

        assert gesture.kinds(p, [{"rules": "pass"}, {"rules": "attack"}, {"rules": "dig"}, {"rules": "dig", "new": True}]) == ["dig", None, "floor", None]


class TestRead:
    def read(self, tmp_path, monkeypatch, shares: np.ndarray, shown: gesture.Told):
        match = tmp_path / "matches" / "a"
        match.mkdir(parents=True)
        monkeypatch.setattr(decode, "size", lambda video: (3840, 2160))
        monkeypatch.setattr(gesture, "load", lambda folder, on: gesture.Model(None, None, None))
        monkeypatch.setattr(gesture, "watched", lambda video, seen, *_: (None, []))
        monkeypatch.setattr(gesture, "told_by", lambda *_: shown)
        monkeypatch.setattr(gesture, "judged", lambda *_: shares)
        found = gesture.read(tmp_path / "v.mp4", match, TYPED, [7, None, 8, None], WINDOWS, [], ball(), Calibration(np.eye(3)), lambda typed: {}, FPS, told=lambda _: None)
        return found[:2], json.loads((match / gesture.FILE).read_text(encoding="utf-8"))["contacts"]

    def test_the_types_what_is_no_touch_and_the_touches_added(self, tmp_path, monkeypatch):
        seen = np.zeros((5, len(gesture.LABELS)), np.float32)
        for row, kind in zip(seen, ("serve", "dig", "none", "attack", "attack")):
            row[gesture.LABELS.index(kind)] = 1

        (typed, source), kept = self.read(tmp_path, monkeypatch, seen, told([298, 304, 310], f304=("attack", 0.7)))

        assert [(t[0], t[3]) for t in typed] == [(110, "serve"), (200, "dig"), (304, "attack"), (900, "attack")] and source == [0, 1, None, 3]
        assert [(t["frame"], t["rules"], t["type"], t["new"], t["track"]) for t in kept] == [
            (110, "serve", "serve", False, 7), (200, "pass", "dig", False, None), (260, "set", "none", False, 8), (304, "attack", "attack", True, None), (900, "attack", "attack", False, None),
        ]  # fmt: skip
        # The training reads what the stage was given, not what it made of it.
        given, touchers = gesture_training.contacts(tmp_path / "matches" / "a")
        assert given == TYPED and touchers == [7, None, 8, None]

    def test_a_touch_added_after_the_rally_s_end_is_surer_than_one_inside(self, tmp_path, monkeypatch):
        shares = np.zeros((6, len(gesture.LABELS)), np.float32)
        for row in shares:
            row[[gesture.NONE, gesture.LABELS.index("dig")]] = 0.55, 0.45

        # Added at 304, in the rally, and at 430, 30 frames after its end.
        (typed, source), _ = self.read(tmp_path, monkeypatch, shares, told([298, 304, 310, 424, 430, 436], f304=("dig", 0.7), f430=("dig", 0.7)))

        assert [t[0] for t, given in zip(typed, source) if given is None] == [304]

    def test_weights_that_cannot_be_read_leave_the_rules_types(self, tmp_path, monkeypatch):
        match = tmp_path / "matches" / "a"
        match.mkdir(parents=True)
        (match / gesture.FILE).write_text("{}", encoding="utf-8")
        (tmp_path / gesture.WEIGHTS).mkdir(parents=True)
        (tmp_path / gesture.WEIGHTS / gesture.MODEL).write_bytes(b"cut short")
        monkeypatch.setattr(decode, "size", lambda video: (3840, 2160))
        said = []

        kept, source, windows = gesture.read(tmp_path / "v.mp4", match, TYPED, [None] * 4, WINDOWS, [], ball(), Calibration(np.eye(3)), lambda typed: {}, FPS, told=said.append)

        assert kept == TYPED and source == [0, 1, 2, 3] and windows == WINDOWS and "rules' types kept" in said[0]
        # Weights cut short stay so: the match waits for nothing, and what its training reads is there.
        assert not gesture.unread(match) and gesture_training.contacts(match) == (TYPED, [None] * 4)

    @pytest.mark.parametrize("error", [ConnectionError("no network"), OSError(28, "No space left on device"), MemoryError(), RuntimeError("MPS backend out of memory")])
    def test_a_match_the_video_model_could_not_read_for_now_waits_for_another_run(self, tmp_path, monkeypatch, error):
        def fails(*_):
            raise error

        match = tmp_path / "matches" / "a"
        match.mkdir(parents=True)
        monkeypatch.setattr(decode, "size", lambda video: (3840, 2160))
        monkeypatch.setattr(gesture, "load", lambda folder, on: None)
        monkeypatch.setattr(gesture, "watched", fails)
        gesture.read(tmp_path / "v.mp4", match, TYPED, [None] * 4, WINDOWS, [], ball(), Calibration(np.eye(3)), lambda typed: {}, FPS, told=lambda _: None)
        assert gesture.unread(match)


class TestByRules:
    def test_without_the_model_its_training_still_reads_the_rules_types(self, tmp_path):
        gesture.by_rules(tmp_path, TYPED, [7, None, 8, None])
        # What the later steps make of the types changes nothing of it.
        (tmp_path / "actions.csv").write_text("frame,x,y,type,side,track\n110,500,400,relance,left,7\n", encoding="utf-8")

        assert gesture_training.contacts(tmp_path) == (TYPED, [7, None, 8, None])


class TestSaved:
    def test_a_fold_s_networks_and_heads_read_back_as_they_were(self, tmp_path):
        torch = pytest.importorskip("torch")
        net, readers, heads = gesture.networks(2 * gesture.MEMBERS).eval(), gesture.readers(2 * gesture.MEMBERS).eval(), gesture.heads(2 * gesture.HEADS, gesture.WHOLE).eval()
        (tmp_path / "w").mkdir()

        gesture_training.save(gesture_training.model_of(net, readers, heads, 1, "cpu"), tmp_path / "w", {"matches": {"a": "1"}})
        back = gesture.load(tmp_path / "w", "cpu")

        x = torch.randn(2 * gesture.MEMBERS, 3, gesture.TIMES * gesture.PLACES, gesture.AXES)
        rows = torch.randn(2 * gesture.HEADS, 3, gesture.WHOLE)
        rally, there = torch.randn(2 * gesture.MEMBERS, 1, 40, gesture.CURVE), torch.ones(2 * gesture.MEMBERS, 1, 40, dtype=torch.bool)
        with torch.no_grad():
            assert torch.allclose(back.readers(rally[gesture.MEMBERS :], there[gesture.MEMBERS :]), readers(rally, there)[gesture.MEMBERS :], atol=1e-5)
            assert torch.allclose(back.networks(x[gesture.MEMBERS :]), net(x)[gesture.MEMBERS :], atol=1e-5) and torch.allclose(back.heads(rows[gesture.HEADS :]), heads(rows)[gesture.HEADS :], atol=1e-5)
        assert gesture_training.trained(tmp_path / "w") == {"matches": {"a": "1"}}

    def test_the_weights_of_before_the_whole_rally_was_read_still_serve(self, tmp_path):
        pytest.importorskip("torch")
        from safetensors.torch import save_file

        parts = {"networks": gesture.networks(gesture.MEMBERS), "heads": gesture.heads(gesture.HEADS, gesture.READ)}
        save_file({f"{name}.{k}": v for name, part in parts.items() for k, v in part.state_dict().items()}, str(tmp_path / gesture.MODEL))

        back = gesture.load(tmp_path, "cpu")
        rows = table()

        assert back.readers is None and gesture.judged(back.heads, gesture.columns(told([110]), rows, FPS), "cpu").shape == (4, len(gesture.LABELS))


RALLIES = [{"key": 1, "start": 2.0, "end": 8.0}]


def make(outputs, name: str, checked: list[int], contacts=None):
    """A match folder with its review's page (`checked` rallies checked), its actions.csv and its video."""
    match = outputs / "matches" / name
    (match / "review").mkdir(parents=True)
    contacts = contacts if contacts is not None else [{"rally": 0, "type": "serve", "t": 2.2}, {"rally": 0, "type": "dig", "t": 4.0}, {"rally": 0, "type": "fault", "t": 5.2}]
    (match / "review" / "data.js").write_text("window.MATCH = " + json.dumps({"rallies": RALLIES, "contacts": contacts}) + ";", encoding="utf-8")
    (match / "identity_answers.json").write_text(json.dumps({"log": [{"id": "ok", "checked": checked}]}), encoding="utf-8")
    (match / "actions.csv").write_text("frame,x,y,type,side,track\n", encoding="utf-8")
    (outputs / f"{name}.mp4").write_bytes(b"video")
    (match / "source.json").write_text(json.dumps({"video": str(outputs / f"{name}.mp4"), "court": "court.json"}), encoding="utf-8")
    return match


class TestMoments:
    def test_a_touch_none_in_a_checked_rally_left_out_elsewhere_and_round_a_touch(self):
        rallies = [{"start": 100, "end": 400, "touches": [(200, "dig"), (300, "fault")]}]
        frames = np.array([20.0, 60, 186, 194, 198, 203, 206, 212, 298, 410, 420])

        y = gesture_training.moments(rallies, frames, FPS)

        none, dig = gesture.NONE, gesture.LABELS.index("dig")
        assert y.tolist() == [-1, none, none, -1, dig, dig, -1, none, -1, none, -1]


    @pytest.mark.parametrize("fps", [25.0, 30.0, 50.0, 60.0])
    def test_each_touch_has_its_moments_at_any_frame_rate(self, fps):
        step = max(1, round(gesture.STEP_S * fps))
        # The moments' own grid (`gesture.moments`), and a touch anywhere on it.
        frames = step * (2 * np.arange(1, 200) - 0.5)
        for touch in range(round(4 * fps), round(4 * fps) + 2 * step):
            y = gesture_training.moments([{"start": 10, "end": 10**6, "touches": [(touch, "dig")]}], frames, fps)
            assert (y == gesture.LABELS.index("dig")).sum() >= 1


class TestRights:
    def test_a_touch_right_with_its_type_and_one_taken_back_by_one_made_up(self):
        rallies = [{"start": 100, "end": 400, "touches": [(110, "serve"), (200, "dig"), (300, "fault"), (350, "attack")]}, {"start": 500, "end": 600, "touches": [(510, "serve")]}]

        right = lambda found: gesture_training.rights(rallies, found, FPS).tolist()  # noqa: E731
        assert right([(112, "serve"), (201, "pass"), (300, "dig"), (352, "attack"), (505, "serve")]) == [True, False, True, True]
        assert right([(112, "serve"), (201, None), (260, "set"), (352, "attack"), (505, "serve")]) == [False, False, True, True]


class TestLabels:
    def test_the_nearest_checked_touch_none_without_left_out_for_another_kind_or_out_of_the_rallies(self, tmp_path):
        found = gesture_training.truth(make(tmp_path, "a", [1]), FPS)
        contacts = [{"frame": 112}, {"frame": 205}, {"frame": 260}, {"frame": 600}, {"frame": 90}]

        assert gesture_training.labels(found, contacts, FPS).tolist() == [gesture.LABELS.index("serve"), gesture.LABELS.index("dig"), -1, -1, gesture.NONE]
        assert gesture_training.labels(found, [{"frame": 300}], FPS).tolist() == [gesture.NONE]
        # One the video alone shows, the rally over: no touch.
        assert gesture_training.labels(found, [{"frame": 430, "new": True}, {"frame": 430}, {"frame": 900, "new": True}], FPS).tolist() == [gesture.NONE, -1, -1]

    def test_no_truth_while_a_rally_is_unchecked(self, tmp_path):
        assert gesture_training.truth(make(tmp_path, "a", []), FPS) is None


class TestDue:
    def test_two_matches_fully_checked_at_least(self, tmp_path):
        a = make(tmp_path, "a", [1])
        assert gesture_training.due(a) == []

        make(tmp_path, "b", [1])
        make(tmp_path, "c", [])
        assert [m.name for m, _ in gesture_training.due(a)] == ["a", "b"]

    def test_nothing_once_the_weights_know_them_or_refused_them(self, tmp_path):
        a, _ = make(tmp_path, "a", [1]), make(tmp_path, "b", [1])
        folder = tmp_path / gesture.WEIGHTS
        folder.mkdir(parents=True)
        signature = gesture_training.signature(gesture_training.sources(a))
        (folder / trainings.REFUSED).write_text(json.dumps({"matches": signature, "model": gesture.MODEL}), encoding="utf-8")
        assert gesture_training.due(a) == []

        # A refusal of the model of before tells nothing of this one.
        (folder / trainings.REFUSED).write_text(json.dumps({"matches": signature}), encoding="utf-8")
        assert len(gesture_training.due(a)) == 2

        (folder / trainings.REFUSED).unlink()
        (folder / gesture.MODEL).touch()
        (folder / trainings.TRAINED).write_text(json.dumps({"matches": signature}), encoding="utf-8")
        assert gesture_training.due(a) == []

        (folder / trainings.TRAINED).write_text(json.dumps({"matches": {**signature, "a": "old"}}), encoding="utf-8")
        assert len(gesture_training.due(a)) == 2


class TestWeights:
    def test_beside_the_matches_else_the_held_out_ones_of_the_match(self, tmp_path, monkeypatch):
        match = tmp_path / "matches" / "a"
        assert gesture.weights(match) == tmp_path / gesture.WEIGHTS

        (tmp_path / "held" / "a").mkdir(parents=True)
        (tmp_path / "held" / "a" / gesture.MODEL).touch()
        monkeypatch.setenv(gesture.OVERRIDE, str(tmp_path / "held"))
        assert gesture.weights(match) == tmp_path / "held" / "a"
        assert gesture.weights(tmp_path / "matches" / "b") == tmp_path / "held"


class TestFolds:
    def test_the_match_the_weights_are_told_on_is_held_out_alone(self):
        assert gesture_training.folds(2, 1) == [[1], [0]]
        assert gesture_training.folds(4, 3) == [[3], [0], [1], [2]]
        # The others share the folds left.
        assert gesture_training.folds(10, 4)[:3] == [[4], [0, 8], [1, 9]] and len(gesture_training.folds(10, 4)) == gesture_training.FOLDS


class TestLearnFrom:
    """The training with its networks faked: a model is how many of a match's six touches it finds, the first ones."""

    TOUCHES = ["serve", "pass", "set", "attack", "dig", "set"]
    FRAMES = [110, 150, 200, 250, 300, 350]

    def weights(self, folder, matches: dict) -> None:
        folder.mkdir(parents=True)
        (folder / gesture.MODEL).touch()
        (folder / trainings.TRAINED).write_text(json.dumps({"matches": matches}), encoding="utf-8")

    def run(self, tmp_path, monkeypatch, new: int, **others: int):
        """A training on two matches whose folds find `new` touches right, the weights in place (`current`) and
        kept aside (`previous`) those of `others`; whether it replaced the weights, and what it saved."""
        checked = [{"rally": 0, "type": kind, "t": frame / FPS} for kind, frame in zip(self.TOUCHES, self.FRAMES)]
        a, _ = make(tmp_path, "a", [1], checked), make(tmp_path, "b", [1], checked)
        saved = []
        right = {gesture.WEIGHTS.parent.name: others.get("current"), trainings.PREVIOUS.name: others.get("previous")}
        typed = [(frame, 0, 0, "relance", "left") for frame in self.FRAMES]

        def prepared(folder, video, cache, on, share):
            return gesture_training.Match(folder.name, folder, FPS, None, [], None, gesture_training.truth(folder, FPS), typed, [None] * 6, None, None, [])

        monkeypatch.setattr(gesture, "device", lambda: "cpu")
        monkeypatch.setattr(gesture_training, "prepared", prepared)
        monkeypatch.setattr(gesture_training, "fit", lambda *_: None)
        monkeypatch.setattr(gesture_training, "part_of", lambda *_: type("Net", (), {"to": lambda self, on: self})())
        monkeypatch.setattr(gesture_training, "fit_heads", lambda *_: None)
        monkeypatch.setattr(gesture_training, "fit_readers", lambda *_: None)
        monkeypatch.setattr(gesture_training, "tabled", lambda m, told: [{"frame": frame, "rules": "relance", "side": "left", "new": False} for frame in self.FRAMES])
        monkeypatch.setattr(gesture, "told_by", lambda *_: told([98, 104, 110]))
        monkeypatch.setattr(gesture, "told_again", lambda net, seen, *_: seen)
        monkeypatch.setattr(gesture, "columns", lambda told, rows, fps, again=None: np.zeros((len(rows), 1), np.float32))
        monkeypatch.setattr(gesture, "load", lambda folder, on: gesture.Model(None, None, right[folder.parent.name] if right[folder.parent.name] is not None else 1 / 0))
        monkeypatch.setattr(gesture, "judged", lambda heads, x, on: heads if isinstance(heads, int) else new)
        monkeypatch.setattr(gesture, "kinds", lambda count, rows: self.TOUCHES[:count] + ["block"] * (len(self.TOUCHES) - count))
        monkeypatch.setattr(gesture_training, "save", lambda model, folder, about: saved.append(about))
        (tmp_path / "matches" / "a" / "rallies.csv").write_text("start_frame,end_frame\n100,400\n", encoding="utf-8")
        (tmp_path / "matches" / "b" / "rallies.csv").write_text("start_frame,end_frame\n100,400\n", encoding="utf-8")
        found = gesture_training.sources(a)
        return gesture_training.learn_from(found, tmp_path, tmp_path / gesture.WEIGHTS, told=lambda _: None, share=lambda _: None), saved

    def test_trained_when_it_finds_more_touches_right_than_the_rules(self, tmp_path, monkeypatch):
        done, saved = self.run(tmp_path, monkeypatch, 6)

        assert done and saved[0]["gain"] == 12
        assert trainings.history(tmp_path) == [{"time": trainings.history(tmp_path)[0]["time"], "model": "gesture", "held": "b", "of": 6, "none": 0, "new": 6, "kept": True}]

    def test_refused_otherwise(self, tmp_path, monkeypatch):
        done, saved = self.run(tmp_path, monkeypatch, 0)

        assert not done and not saved and (tmp_path / gesture.WEIGHTS / trainings.REFUSED).exists()

    def test_the_weights_it_replaces_are_kept_aside_once_told_on_a_match_they_never_saw(self, tmp_path, monkeypatch):
        self.weights(tmp_path / gesture.WEIGHTS, {"a": "known"})

        done, saved = self.run(tmp_path, monkeypatch, 6, current=6)

        assert done and saved and gesture_training.trained(trainings.previous(tmp_path, gesture_training.NAME))["matches"] == {"a": "known"}
        assert trainings.history(tmp_path)[0]["current"] == 6

    def test_kept_when_the_training_clearly_loses_to_them_there(self, tmp_path, monkeypatch):
        self.weights(tmp_path / gesture.WEIGHTS, {"a": "known"})

        done, saved = self.run(tmp_path, monkeypatch, 1, current=6)

        assert not done and not saved and (tmp_path / gesture.WEIGHTS / trainings.REFUSED).exists()

    def test_the_weights_of_before_come_back_when_those_in_place_clearly_lose_to_them_there(self, tmp_path, monkeypatch):
        self.weights(tmp_path / gesture.WEIGHTS, {"a": "known"})
        self.weights(trainings.previous(tmp_path, gesture_training.NAME), {})

        done, _ = self.run(tmp_path, monkeypatch, 1, current=0, previous=6)

        assert not done and gesture_training.trained(tmp_path / gesture.WEIGHTS)["matches"] == {}
        assert trainings.history(tmp_path)[0]["restored"]

    def test_weights_that_cannot_be_read_are_not_told(self, tmp_path, monkeypatch):
        self.weights(tmp_path / gesture.WEIGHTS, {"a": "known"})

        done, _ = self.run(tmp_path, monkeypatch, 6)

        assert done and "current" not in trainings.history(tmp_path)[0]
