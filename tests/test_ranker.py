import numpy as np

from volleyball_stats.ranker import features, fit, reads_width, scores


class TestRanker:
    def test_fit_learns_to_pick_the_right_candidate(self):
        # The right candidate is the one with the bigger second feature, whatever the first.
        rng = np.random.default_rng(0)
        touches = []
        for _ in range(40):
            x = rng.normal(size=(3, 2))
            touches.append((x, int(np.argmax(x[:, 1]))))
        model = fit(touches, steps=500, rate=0.2)

        x = np.array([[5.0, -1.0], [0.0, 2.0], [-3.0, 0.0]])
        assert int(np.argmax(scores(model, x))) == 1

    def test_fit_steps_as_the_sum_of_each_touch_s_gradient(self):
        # Touches with 2 to 5 candidates: the weights of a loop over them, a touch at a time.
        rng = np.random.default_rng(1)
        touches = [(rng.normal(size=(n, 4)), int(rng.integers(n))) for n in rng.integers(2, 6, size=60)]
        allx = np.vstack([x for x, _ in touches])
        xs = [(x - allx.mean(0)) / (allx.std(0) + 1e-6) for x, _ in touches]
        w = np.zeros(4)
        for _ in range(200):
            grad = 0.01 * w
            for x, (_, y) in zip(xs, touches):
                p = np.exp(x @ w - (x @ w).max())
                grad += (x.T @ (p / p.sum()) - x[y]) / len(xs)
            w -= 0.05 * grad

        assert np.allclose(fit(touches, steps=200)["w"], w, rtol=1e-9, atol=1e-12)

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
        assert not reads_width(old) and reads_width({"w": [0.0] * 40})
        assert np.allclose(scores(old, np.array([near, far])), [sum(near[:34])] * 2)


def test_reads_the_order_trained_again_in_the_outputs_folder_before_the_code_s(tmp_path, monkeypatch):
    from volleyball_stats import analysis, ranker

    shipped = tmp_path / "code" / "attribution_ranker.json"
    shipped.parent.mkdir()
    shipped.write_text('{"w": [1]}\n')
    monkeypatch.setattr(ranker, "WEIGHTS", shipped)
    monkeypatch.setattr(analysis, "modules", lambda: [])
    match = tmp_path / "outputs" / "matches" / "m"
    match.mkdir(parents=True)
    assert ranker.weights(match) == shipped
    before = analysis.fingerprint(match)

    learned = tmp_path / "outputs" / ranker.LEARNED
    learned.parent.mkdir()
    learned.write_text('{"w": [1]}\n')
    assert ranker.weights(match) == learned
    # The same weights moved: no match made late by it.
    assert analysis.fingerprint(match) == before
    learned.write_text('{"w": [2]}\n')
    assert analysis.fingerprint(match) != before
