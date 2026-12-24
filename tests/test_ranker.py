import json

import numpy as np

from volleyball_stats.ranker import BODY, body, features, fit, mirrored, reads_width, scores


class TestRanker:
    def test_fit_learns_to_pick_the_right_candidate(self):
        # The right candidate is the one with the bigger second feature, whatever the first.
        rng = np.random.default_rng(0)
        touches = []
        for _ in range(400):
            n = int(rng.integers(2, 5))
            x = np.hstack([rng.normal(size=(n, 2)), np.zeros((n, BODY))])
            touches.append((x, int(np.argmax(x[:, 1]))))
        model = fit(touches)

        x = np.hstack([[[2.0, -1.0], [0.0, 2.0], [-2.0, 0.0]], np.zeros((3, BODY))])
        assert int(np.argmax(scores(model, x))) == 1
        assert json.loads(json.dumps(model)) == model and fit(touches) == model

    def test_body_tells_the_pose_from_the_ball_and_the_moves_in_box_heights(self):
        box, pose = (100.0, 200.0, 140.0, 300.0), np.zeros((17, 3))
        pose[9] = (110, 250, 0.5)
        other = ((400.0, 200.0, 440.0, 300.0), np.ones((17, 3)))

        x = body((120, 230), box, [[other, (box, pose)], [other], []], np.array([[50.0, 0.0], [-1000.0, 20.0]]), [None, (90.0, 200.0, 130.0, 310.0), None, None])

        assert x.shape == (BODY,)
        points = x[:153].reshape(3, 17, 3)
        assert np.allclose(points[0, 9], [-0.05, 0.1, 0.5]) and not points[1:].any()
        assert np.allclose(x[153:157], [0.5, 0, -3, 0.2])
        assert np.allclose(x[157:].reshape(4, 4), [[0] * 4, [-0.1, 0.1, 0, 1], [0] * 4, [0] * 4])

    def test_a_mirror_swaps_left_and_right_and_gives_them_back(self):
        x = np.random.default_rng(0).normal(size=(2, 40 + BODY))
        seen = mirrored(x)

        assert np.allclose(mirrored(seen), x) and np.allclose(seen[:, :40], x[:, :40])
        points, own = seen[:, 40:193].reshape(2, 3, 17, 3), x[:, 40:193].reshape(2, 3, 17, 3)
        assert np.allclose(points[:, :, 9], own[:, :, 10] * [-1, 1, 1]) and np.allclose(points[:, :, 0], own[:, :, 0] * [-1, 1, 1])

    def test_features_repeat_for_touches_below_the_head(self):
        args = ((100, 150), "pass", (0.0, 0.1, 7), 0.0, 0, (90, 100, 130, 300), 200, 0.2, True, 3.0)
        below = features(*args)
        attack = features(*args[:1], "attack", *args[2:])
        assert len(below) == len(attack) == 40
        assert below[:17] == below[17:34] and attack[17:34] == [0.0] * 17

    def test_the_ball_width_comes_last_and_old_weights_read_their_own_columns(self):
        args = ((100, 150), "pass", (0.0, 0.1, 7), 0.0, 0, (90, 100, 130, 300), 200, 0.2, True, 3.0)
        unmeasured, near, far = features(*args), features(*args, width=0.1), features(*args, width=0.9)
        assert unmeasured[34:] == [0.0] * 6
        assert near[34:] == [1.0, 0.1, 0.1] * 2 and far[34:] == [1.0, 0.6, 0.2] * 2
        assert features(*args[:1], "attack", *args[2:], width=0.1)[34:] == [1.0, 0.1, 0.1, 0.0, 0.0, 0.0]
        old = {"w": [1.0] * 34, "mean": [0.0] * 34, "std": [1.0] * 34}
        assert not reads_width(old) and reads_width({"mean": [0.0] * 40})
        assert np.allclose(scores(old, np.array([near, far])), [sum(near[:34])] * 2)


def test_a_benchmark_s_copy_reads_the_order_fit_without_its_match(tmp_path, monkeypatch):
    from volleyball_stats import ranker

    monkeypatch.setenv(ranker.OVERRIDE, str(tmp_path))
    assert ranker.weights(tmp_path / "outputs" / "matches" / "m") == tmp_path / "m.json"


def test_reads_the_order_trained_again_in_the_outputs_folder_before_the_code_s(tmp_path, monkeypatch):
    from volleyball_stats import analysis, ranker

    shipped = tmp_path / "code" / "attribution_ranker.json"
    shipped.parent.mkdir()
    shipped.write_text('{"net": [1]}\n')
    monkeypatch.setattr(ranker, "WEIGHTS", shipped)
    monkeypatch.setattr(analysis, "modules", lambda: [])
    match = tmp_path / "outputs" / "matches" / "m"
    match.mkdir(parents=True)
    assert ranker.weights(match) == shipped
    before = analysis.fingerprint(match)

    learned = tmp_path / "outputs" / ranker.LEARNED
    learned.parent.mkdir()
    learned.write_text('{"net": [1]}\n')
    assert ranker.weights(match) == learned
    # The same weights moved: no match made late by it.
    assert analysis.fingerprint(match) == before
    learned.write_text('{"net": [2]}\n')
    assert analysis.fingerprint(match) != before
    # A linear one, trained here before the network.
    learned.write_text('{"w": [1]}\n')
    assert ranker.weights(match) == shipped
