import json

import numpy as np
import pytest

from volleyball_stats import decode, gesture, gesture_training, match, trainings
from volleyball_stats.court import Calibration
from volleyball_stats.players import Row

FPS = 50.0
WINDOWS = [(100, 400)]
TYPED = [(110, 500, 400, "serve", "left"), (200, 1500, 600, "pass", "right"), (260, 1600, 500, "set", "right"), (900, 30, 40, "attack", "left")]


def box(frame: int, track: int, x1: float, y1: float, x2: float, y2: float) -> Row:
    return Row(frame, track, (x1, y1, x2, y2), 0.9, (0.0, 0.0), (0.0, 0.0), "")


def table(touchers=(7, None, 8, None), boxes=None):
    boxes = boxes if boxes is not None else {110: {7: (450, 200, 550, 500)}, 200: {3: (1400, 500, 1500, 700), 4: (100, 100, 200, 300)}}
    return gesture.table(TYPED, list(touchers), WINDOWS, FPS, Calibration(np.eye(3)), {}, boxes, (3840, 2160))


class TestTable:
    def test_each_contact_s_place_in_its_rally(self):
        found = table()

        assert [(t["index"], t["count"], t["prev_type"], t["next_type"]) for t in found[:3]] == [(0, 3, "start", "pass"), (1, 3, "serve", "set"), (2, 3, "pass", "end")]
        assert found[1]["prev_s"] == pytest.approx(90 / FPS) and found[2]["side_run"] == 2 and found[3]["count"] == 1 and found[3]["rally"] < 0

    def test_the_crop_holds_the_credited_box_else_the_nearest_else_a_box_around_the_ball(self):
        found = table()

        assert found[0]["crop"] == [500 - 195, 350 - 195, 390] and found[0]["has_box"]
        assert found[1]["crop"][2] == 360 and found[1]["has_box"]
        assert found[3]["crop"] == [0, 0, 780] and not found[3]["has_box"]

    def test_the_boxes_near_the_contacts_by_frame_and_track(self):
        rows = [box(109, 7, 1, 2, 3, 4), box(110, 7, 5, 6, 7, 8), box(500, 1, 0, 0, 1, 1)]

        assert gesture.boxes_near(rows, {110}) == {109: {7: (1, 2, 3, 4)}, 110: {7: (5, 6, 7, 8)}}

    def test_what_the_heads_read_a_row_a_contact(self):
        tab = gesture.tabular(table())

        assert tab.shape == (4, gesture.TAB) and tab[0, gesture.LABELS.index("serve")] == 1 and tab[1, gesture.LABELS.index("pass")] == 1


class TestTypedBy:
    def test_the_best_touch_class_none_left_out(self):
        p = np.zeros((2, len(gesture.LABELS)), np.float32)
        p[0, gesture.NONE], p[0, gesture.LABELS.index("dig")] = 0.9, 0.1
        p[1, gesture.LABELS.index("set")] = 1

        assert gesture.typed_by(p, ["pass", "attack"]) == ["dig", "set"]


class TestByRules:
    def test_without_the_model_its_training_still_reads_the_rules_types(self, tmp_path, monkeypatch):
        monkeypatch.setattr(decode, "size", lambda _: (3840, 2160))
        rows = [box(110, 7, 450, 200, 550, 500)]

        match.by_rules(tmp_path / "v.mp4", tmp_path, TYPED, [7, None, 8, None], WINDOWS, rows, Calibration(np.eye(3)), FPS)
        # What the later steps make of the types changes nothing of it.
        (tmp_path / "actions.csv").write_text("frame,x,y,type,side,track\n110,500,400,relance,left,7\n", encoding="utf-8")

        found = gesture_training.contacts(tmp_path, tmp_path / "v.mp4")
        assert [(t["frame"], t["rules"], t["type"]) for t in found] == [(t[0], t[3], t[3]) for t in TYPED]
        assert found[0]["has_box"] and found[0]["track"] == 7


class TestClips:
    def test_cut_once_by_contact_and_crop_while_the_video_is_the_same(self, tmp_path, monkeypatch):
        video = tmp_path / "match.mp4"
        video.write_bytes(b"video")
        asked = []

        def crops(path, wanted, make):
            asked.append(sorted(wanted))
            for f in sorted(wanted):
                yield f, [make(np.full((y2 - y1, x2 - x1, 3), f % 251, np.uint8)) for x1, y1, x2, y2 in wanted[f]]

        monkeypatch.setattr(decode, "crops", crops)
        rows = table()
        store, at = gesture.clips(video, rows[:2], tmp_path / "cache")
        assert store.shape[0] == 2 and int(store[at[1]][0, 0, 0, 0]) == (200 - 21) % 251 and len(asked) == 1

        store, at = gesture.clips(video, rows, tmp_path / "cache")
        assert store.shape[0] == 4 and asked[1][0] == 260 - 21 and int(store[at[0]][-1, 0, 0, 0]) == (110 + 24) % 251

        gesture.clips(video, rows, tmp_path / "cache")
        assert len(asked) == 2
        del store  # Windows cuts no file a view holds open
        video.write_bytes(b"another video")
        gesture.clips(video, rows, tmp_path / "cache")
        assert len(asked) == 3

    def test_cut_again_when_the_data_is_lost_or_short_never_read_black(self, tmp_path, monkeypatch):
        video = tmp_path / "match.mp4"
        video.write_bytes(b"video")
        asked = []

        def crops(path, wanted, make):
            asked.append(len(wanted))
            for f in sorted(wanted):
                yield f, [make(np.full((y2 - y1, x2 - x1, 3), 200, np.uint8)) for x1, y1, x2, y2 in wanted[f]]

        monkeypatch.setattr(decode, "crops", crops)
        rows, cache = table(), tmp_path / "cache"
        gesture.clips(video, rows[:3], cache)
        assert len(gesture.known(video, cache)) == 3
        (cache / "clips.u8").unlink()
        assert gesture.known(video, cache) == {}

        store, at = gesture.clips(video, rows, cache)
        assert len(asked) == 2 and store.shape[0] == 4 and all(int(store[k].min()) == 200 for k in at)
        del store
        with open(cache / "clips.u8", "r+b") as f:
            f.truncate(gesture.NBYTES * 2)
        store, _ = gesture.clips(video, rows[:1], cache)
        assert len(asked) == 3 and store.shape[0] == 1


    def test_cut_again_whole_once_the_clips_no_longer_asked_outnumber_the_others(self, tmp_path, monkeypatch):
        video = tmp_path / "match.mp4"
        video.write_bytes(b"video")
        monkeypatch.setattr(decode, "crops", lambda path, wanted, make: ((f, [make(np.full((y2 - y1, x2 - x1, 3), 9, np.uint8)) for x1, y1, x2, y2 in wanted[f]]) for f in sorted(wanted)))
        rows, cache = table(), tmp_path / "cache"
        gesture.clips(video, rows, cache)

        store, at = gesture.clips(video, rows[:1], cache)

        assert store.shape[0] == 1 and len(gesture.known(video, cache)) == 1 and (cache / "clips.u8").stat().st_size == gesture.NBYTES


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


class TestLabels:
    def test_the_nearest_checked_touch_none_without_left_out_for_another_kind_or_out_of_the_rallies(self, tmp_path):
        found = gesture_training.truth(make(tmp_path, "a", [1]), FPS)
        contacts = [{"frame": 112}, {"frame": 205}, {"frame": 260}, {"frame": 600}, {"frame": 90}]

        assert gesture_training.labels(found, contacts, FPS).tolist() == [gesture.LABELS.index("serve"), gesture.LABELS.index("dig"), -1, -1, gesture.NONE]
        assert gesture_training.labels(found, [{"frame": 300}], FPS).tolist() == [gesture.NONE]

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
        (folder / trainings.REFUSED).write_text(json.dumps({"matches": signature}), encoding="utf-8")
        assert gesture_training.due(a) == []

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

    def test_weights_that_cannot_be_read_leave_the_rules_types(self, tmp_path, monkeypatch):
        match = tmp_path / "matches" / "a"
        match.mkdir(parents=True)
        (match / gesture.FILE).write_text("{}", encoding="utf-8")
        (tmp_path / gesture.WEIGHTS).mkdir(parents=True)
        (tmp_path / gesture.WEIGHTS / gesture.MODEL).write_bytes(b"cut short")
        typed = [(10, 0.5, 0.5, "pass", None)]
        said = []

        kept = gesture.retype(tmp_path / "v.mp4", match, typed, [None], [(0, 100)], [], None, {}, 50.0, told=said.append)

        assert kept == typed and not (match / gesture.FILE).exists() and "rules' types kept" in said[0]


class TestFolds:
    def test_the_match_the_weights_are_told_on_is_held_out_alone(self):
        assert gesture_training.folds(2, 1) == [[1], [0]]
        assert gesture_training.folds(4, 3) == [[3], [0], [1], [2]]
        # The others share the folds left.
        assert gesture_training.folds(7, 4) == [[4], [0, 3], [1, 5], [2, 6]]


class TestLearnFrom:
    """The training with its models faked: a model is how many of a match's six touches it types right, the first ones."""

    TOUCHES = ["serve", "pass", "set", "attack", "dig", "set"]
    FRAMES = [110, 150, 200, 250, 300, 350]

    def weights(self, folder, matches: dict) -> None:
        folder.mkdir(parents=True)
        for name in (gesture.CONFIG, gesture.MODEL):
            (folder / name).touch()
        (folder / trainings.TRAINED).write_text(json.dumps({"matches": matches}), encoding="utf-8")

    def run(self, tmp_path, monkeypatch, new: int, **others: int):
        """A training on two matches whose fold models type `new` touches right, the weights in place (`current`) and
        kept aside (`previous`) those of `others`; whether it replaced the weights, and what it saved."""
        checked = [{"rally": 0, "type": kind, "t": frame / FPS} for kind, frame in zip(self.TOUCHES, self.FRAMES)]
        a, _ = make(tmp_path, "a", [1], checked), make(tmp_path, "b", [1], checked)
        saved = []
        right = {"new": new, gesture.WEIGHTS.parent.name: others.get("current"), trainings.PREVIOUS.name: others.get("previous")}
        typed = lambda count: gesture.onehot(self.TOUCHES[:count] + ["block"] * (len(self.TOUCHES) - count), gesture.LABELS)  # noqa: E731
        monkeypatch.setattr(gesture, "device", lambda: "cpu")
        monkeypatch.setattr(decode, "fps", lambda _: FPS)
        monkeypatch.setattr(gesture_training, "contacts", lambda *_: [{"frame": frame, "rules": "relance"} for frame in self.FRAMES])
        monkeypatch.setattr(gesture, "known", lambda *_: {})
        monkeypatch.setattr(gesture, "key", lambda c: str(c["frame"]))
        monkeypatch.setattr(gesture, "clips", lambda video, rows, *_: (np.zeros((len(rows), 1), np.uint8), list(range(len(rows)))))
        monkeypatch.setattr(gesture, "tabular", lambda rows: np.zeros((len(rows), gesture.TAB), np.float32))
        monkeypatch.setattr(gesture_training, "fit", lambda *_: "new")
        monkeypatch.setattr(gesture_training, "fit_heads", lambda *_: [])
        monkeypatch.setattr(gesture, "load", lambda folder, on: type("Net", (), {"heads": [], "name": folder.parent.name})())
        monkeypatch.setattr(gesture, "scores", lambda net, *_: typed(right[getattr(net, "name", net)]))
        monkeypatch.setattr(gesture, "stacked", lambda heads, p, *_: p)
        monkeypatch.setattr(gesture_training, "save", lambda net, heads, folder, about: saved.append(about))
        found = gesture_training.sources(a)
        return gesture_training.learn_from(found, tmp_path, tmp_path / gesture.WEIGHTS, told=lambda _: None, share=lambda _: None), saved

    def test_trained_when_it_types_more_touches_right_than_the_rules(self, tmp_path, monkeypatch):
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
