import json

import numpy as np

from volleyball_stats import play_training, playing, trainings

RALLIES = [{"key": 100, "start": 10.0, "end": 20.0}, {"key": 200, "start": 40.0, "end": 50.0}]
CONTACTS = [{"rally": 0, "type": "serve", "t": 10.0}, {"rally": 0, "type": "attack", "t": 16.0}, {"rally": 0, "type": "floor", "t": 17.0}, {"rally": 1, "type": "serve", "t": 40.0}]


def make(outputs, name: str, checked: list[int], video: bool = True, rallies: list[dict] = RALLIES):
    """A match folder with its review's page, the rallies of `checked` checked and its video beside the outputs."""
    match = outputs / "matches" / name
    (match / "review").mkdir(parents=True)
    (match / "review" / "data.js").write_text("window.MATCH = " + json.dumps({"rallies": rallies, "contacts": CONTACTS}) + ";", encoding="utf-8")
    (match / "identity_answers.json").write_text(json.dumps({"log": [{"id": "ok", "checked": checked}]}), encoding="utf-8")
    path = outputs / f"{name}.mp4"
    if video:
        path.write_bytes(b"video")
    (match / "source.json").write_text(json.dumps({"video": str(path), "court": "court.json"}), encoding="utf-8")
    return match


def weights(outputs, matches: dict[str, str], folder=playing.WEIGHTS) -> None:
    folder = outputs / folder
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("config.json", playing.MODEL):
        (folder / name).touch()
    (folder / trainings.TRAINED).write_text(json.dumps({"matches": matches}), encoding="utf-8")


class TestSpans:
    def test_each_rally_s_serve_last_player_touch_and_end(self, tmp_path):
        match = make(tmp_path, "a", [100, 200])

        assert play_training.spans(match) == [(10.0, 16.0, 20.0), (40.0, 40.0, 50.0)]

    def test_none_while_a_rally_is_unchecked_or_the_page_is_missing(self, tmp_path):
        assert play_training.spans(make(tmp_path, "a", [100])) is None
        assert play_training.spans(tmp_path / "matches" / "nowhere") is None


class TestLabels:
    def test_play_from_the_serve_to_just_after_the_last_touch_no_play_later_unsure_between(self):
        label, sure = play_training.labels([(10.0, 16.0, 20.0)], 8 * 60)
        at = lambda seconds: round(seconds * playing.FPS - playing.T / 2)  # noqa: E731

        assert label[at(12)] == 1 and sure[at(12)]
        assert label[at(5)] == 0 and sure[at(5)] and label[at(25)] == 0 and sure[at(25)]
        assert not sure[at(18)] and not sure[at(10)]
        assert len(label) == 8 * 60 - playing.T + 1


class TestDue:
    def test_the_matches_fully_checked_whose_video_is_here(self, tmp_path):
        a, b = make(tmp_path, "a", [100, 200]), make(tmp_path, "b", [100])
        make(tmp_path, "c", [100, 200], video=False)

        assert [m.name for m, _ in play_training.due(a)] == ["a"]
        assert [m.name for m, _ in play_training.due(b)] == ["a"]

    def test_nothing_once_the_weights_know_them(self, tmp_path):
        a = make(tmp_path, "a", [100, 200])
        weights(tmp_path, play_training.signature(play_training.sources(a)))

        assert play_training.due(a) == []

    def test_again_when_a_match_is_checked_or_its_rallies_change(self, tmp_path):
        a = make(tmp_path, "a", [100, 200])
        weights(tmp_path, play_training.signature(play_training.sources(a)))
        make(tmp_path, "b", [100, 200], rallies=[{**RALLIES[0], "end": 22.0}, RALLIES[1]])

        assert [m.name for m, _ in play_training.due(a)] == ["a", "b"]

    def test_never_on_fewer_matches_than_the_weights_know(self, tmp_path):
        a = make(tmp_path, "a", [100, 200])
        weights(tmp_path, {"a": "old", "elsewhere": "known"})

        assert play_training.due(a) == []


class TestFrames:
    def test_kept_and_read_back_while_the_video_is_the_same(self, tmp_path, monkeypatch):
        video = tmp_path / "match.mp4"
        video.write_bytes(b"video")
        made = [np.full((playing.HEIGHT, playing.WIDTH, 3), k, np.uint8) for k in range(3)]
        calls = []
        monkeypatch.setattr(playing, "frames", lambda v: calls.append(v) or iter(made))

        first = play_training.frames(video, tmp_path / "cache", "match")
        again = play_training.frames(video, tmp_path / "cache", "match")

        assert first.shape == (3, playing.HEIGHT, playing.WIDTH, 3) and [int(f[0, 0, 0]) for f in again] == [0, 1, 2] and len(calls) == 1

        del first, again  # Windows replaces no file a view holds open
        video.write_bytes(b"another video")
        play_training.frames(video, tmp_path / "cache", "match")
        assert len(calls) == 2

    def test_made_again_for_another_format_never_read_through_the_wrong_shape(self, tmp_path, monkeypatch):
        video = tmp_path / "match.mp4"
        video.write_bytes(b"video")
        calls = []
        monkeypatch.setattr(playing, "frames", lambda v: calls.append(v) or iter([np.zeros((playing.HEIGHT, playing.WIDTH, 3), np.uint8)]))
        play_training.frames(video, tmp_path / "cache", "match")
        note = tmp_path / "cache" / "match.json"
        # A note written before it named the format: the one used since.
        note.write_text(json.dumps({k: v for k, v in json.loads(note.read_text(encoding="utf-8")).items() if k != "format"}), encoding="utf-8")
        play_training.frames(video, tmp_path / "cache", "match")
        assert len(calls) == 1

        monkeypatch.setattr(playing, "FPS", playing.FPS * 2)
        play_training.frames(video, tmp_path / "cache", "match")
        assert len(calls) == 2


class TestHeldOut:
    def test_the_last_match_the_weights_do_not_know_as_it_is(self, tmp_path):
        a, _ = make(tmp_path, "a", [100, 200]), make(tmp_path, "b", [100, 200])
        make(tmp_path, "c", [100, 200])
        found = play_training.sources(a)
        weights(tmp_path, {**play_training.signature(found), "b": "old"})

        assert play_training.held_out(found, tmp_path / playing.WEIGHTS)[0].name == "b"
        assert play_training.held_out(found, tmp_path / "none")[0].name == "c"

    def test_one_they_never_saw_before_one_changed_since_they_are_told_from_it_only_there(self, tmp_path):
        a = make(tmp_path, "a", [100, 200])
        make(tmp_path, "b", [100, 200])
        found = play_training.sources(a)
        weights(tmp_path, {"b": "old"})

        assert play_training.held_out(found, tmp_path / playing.WEIGHTS)[0].name == "a"

    def test_none_with_a_single_match(self, tmp_path):
        a = make(tmp_path, "a", [100, 200])

        assert play_training.held_out(play_training.sources(a), tmp_path / playing.WEIGHTS) is None


class TestPlaced:
    def test_the_sure_clips_the_windows_hold_as_they_are(self):
        label, sure = play_training.labels([(10.0, 16.0, 20.0)], 8 * 60)
        right = play_training.placed([(10 * 50, 17 * 50)], 50.0, label, sure)

        assert right == sure.sum()
        assert play_training.placed([], 50.0, label, sure) < right
        assert play_training.placed([(30 * 50, 40 * 50)], 50.0, label, sure) < play_training.placed([], 50.0, label, sure)


class TestLearn:
    def run(self, tmp_path, monkeypatch, model: int, none: int, **others: int):
        """A training on two matches, the newest held out: of its 4000 sure clips, the model trained without it misplaces
        one in each of `model` blocks, the weights `check` is given (`others`, by name) in theirs; with no model `none`
        clips are right."""
        a, _ = make(tmp_path, "a", [100, 200]), make(tmp_path, "b", [100, 200])
        trained = []

        def check(found, held, *_, known):
            right = {name: np.arange(4000) % play_training.BLOCK > 0 for name in ("model", *known)}
            for name, wrong in {"model": model, **others}.items():
                right[name][wrong * play_training.BLOCK :] = True
            return {"held": held[0].name, **{name: int(hits.sum()) for name, hits in right.items()}, "none": none, "of": 4000}, {"new": right.pop("model"), **right}

        monkeypatch.setattr(playing, "device", lambda: "cpu")
        monkeypatch.setattr(play_training, "frames", lambda *_: None)
        monkeypatch.setattr(play_training, "check", check)
        monkeypatch.setattr(play_training, "train", lambda found, *_, **options: trained.append(options))
        found = play_training.sources(a)
        return play_training.learn(found, tmp_path, tmp_path / playing.WEIGHTS, 1), trained, a

    def test_trained_when_the_held_out_match_is_placed_better_than_with_no_model(self, tmp_path, monkeypatch):
        done, trained, a = self.run(tmp_path, monkeypatch, 10, 3989)

        assert done and [t["checked"] for t in trained] == [{"held": "b", "model": 3990, "none": 3989, "of": 4000}]
        assert trained[0]["aside"] is None
        assert play_training.due(a)

    def test_drops_the_frames_of_a_match_gone_from_this_machine(self, tmp_path, monkeypatch):
        cache = tmp_path / play_training.CACHE
        cache.mkdir(parents=True)
        for kept in ("a.u8", "a.json", "gone.u8", "gone.json"):
            (cache / kept).touch()

        self.run(tmp_path, monkeypatch, 10, 3989)

        assert sorted(p.name for p in cache.iterdir()) == ["a.json", "a.u8"]

    def test_kept_and_not_tried_again_otherwise(self, tmp_path, monkeypatch):
        done, trained, a = self.run(tmp_path, monkeypatch, 10, 3990)

        assert not done and not trained
        assert play_training.due(a) == []
        make(tmp_path, "c", [100, 200])
        assert [m.name for m, _ in play_training.due(a)] == ["a", "b", "c"]

    def test_the_weights_it_replaces_are_kept_aside_once_told_on_a_match_they_never_saw(self, tmp_path, monkeypatch):
        weights(tmp_path, {"a": "known"})

        done, trained, _ = self.run(tmp_path, monkeypatch, 10, 3000, current=6)

        assert done and trained[0]["checked"]["current"] == 3994
        assert trained[0]["aside"] == trainings.previous(tmp_path, play_training.NAME)

    def test_kept_when_the_training_clearly_loses_to_them_there(self, tmp_path, monkeypatch):
        weights(tmp_path, {"a": "known"})

        done, trained, a = self.run(tmp_path, monkeypatch, 10, 3000, current=5)

        assert not done and not trained and play_training.due(a) == []
        assert not trainings.history(tmp_path)[-1]["kept"]

    def test_the_weights_of_before_come_back_when_those_in_place_clearly_lose_to_them_there(self, tmp_path, monkeypatch):
        weights(tmp_path, {"a": "known"})
        weights(tmp_path, {}, trainings.previous(tmp_path, play_training.NAME))

        done, _, _ = self.run(tmp_path, monkeypatch, 10, 3000, current=15, previous=10)

        assert done and play_training.trained(tmp_path / playing.WEIGHTS)["matches"] == {}
        assert trainings.history(tmp_path)[-1]["restored"]

    def test_weights_that_saw_the_match_held_out_are_not_told_on_it(self, tmp_path, monkeypatch):
        weights(tmp_path, {"a": "known", "b": "as it was"})

        done, trained, _ = self.run(tmp_path, monkeypatch, 10, 3000)

        assert done and trained[0]["aside"] is None


def test_a_card_short_of_memory_trains_on_fewer_clips_at_a_time(tmp_path, monkeypatch):
    import torch

    seen = []

    class Tiny(torch.nn.Module):
        """Runs out of memory above 2 clips at a time, as a smaller card would."""

        def __init__(self):
            super().__init__()
            self.weight = torch.nn.Parameter(torch.zeros(2))

        def forward(self, pixel_values):
            seen.append(len(pixel_values))
            if len(pixel_values) > 2:
                raise torch.OutOfMemoryError("CUDA out of memory")
            return type("Out", (), {"logits": pixel_values.mean(dim=(1, 2, 3, 4))[:, None] * self.weight})()

        def save_pretrained(self, folder):
            folder.mkdir(parents=True, exist_ok=True)
            for name in ("config.json", playing.MODEL):
                (folder / name).write_text("{}")

    monkeypatch.setattr(play_training, "base", lambda size: Tiny())
    monkeypatch.setattr(play_training, "frames", lambda *_: np.zeros((40, playing.HEIGHT, playing.WIDTH, 3), np.uint8))
    monkeypatch.setattr(play_training, "spans", lambda match: [])
    monkeypatch.setattr(play_training, "labels", lambda found, count: (np.arange(count - playing.T + 1) % 2, np.ones(count - playing.T + 1, bool)))
    monkeypatch.setattr(play_training, "SMALL_BATCH", play_training.BATCH)
    told = []

    play_training.train([(tmp_path / "a", tmp_path / "a.mp4")], tmp_path, steps=2, on="cpu", told=told.append, folder=tmp_path / "w")

    # 8 refused, then 4, then 2 at a time for good: every step's 8 clips still counted.
    assert seen == [8, 4, 2, 2, 2, 2, 2, 2, 2, 2]
    assert sum("short of memory" in line for line in told) == 2
    assert (tmp_path / "w" / trainings.TRAINED).exists()


def test_a_match_already_scored_by_the_weights_in_place_is_not_scored_again(tmp_path):
    match = make(tmp_path, "a", [100, 200])
    weights(tmp_path, {})
    folder = tmp_path / playing.WEIGHTS

    assert not play_training.scored(match, folder)
    for made, same in ((playing.stamp(folder), True), (1, False)):
        np.savez(match / playing.FILE, starts=np.array([0]), p=np.array([0.5]), fps=8, T=16, weights=made)
        assert play_training.scored(match, folder) is same
    assert not play_training.scored(match, tmp_path / "nowhere")
