import numpy as np

from volleyball_stats import faces
from volleyball_stats.faces import Head, Held, blurred, covered, head_of, head_of_face, kept


def keypoints(**seen: tuple[float, float]) -> np.ndarray:
    names = ["nose", "left_eye", "right_eye", "left_ear", "right_ear", "left_shoulder", "right_shoulder"]
    out = np.zeros((17, 3))
    for name, (x, y) in seen.items():
        out[names.index(name)] = (x, y, 0.9)
    return out


class TestHeadOf:
    def test_centres_the_head_on_the_face_and_sizes_it_by_the_shoulders(self):
        head = head_of(np.array([100, 100, 200, 400]), keypoints(nose=(150, 130), left_eye=(145, 125), right_eye=(155, 125), left_shoulder=(120, 170), right_shoulder=(180, 170)))

        assert head.w == 0.75 * 60
        assert abs(head.x - 150) < 1 and head.y < 130
        assert head.h == faces.TALL * head.w

    def test_puts_the_head_above_the_shoulders_of_a_person_seen_from_behind(self):
        head = head_of(np.array([100, 100, 200, 400]), keypoints(left_shoulder=(120, 170), right_shoulder=(180, 170)))

        assert head.x == 150 and head.y == 170 - 0.9 * head.w

    def test_falls_back_on_the_top_of_the_box_and_is_never_wider_than_it(self):
        head = head_of(np.array([0, 0, 20, 400]), np.zeros((17, 3)))

        assert head.w == 20 and head.y == 0.6 * 20 and head.box == (0, 0, 20, 400)


def test_a_face_found_alone_is_its_head_lower_part_and_on_no_box():
    head = head_of_face(np.array([100, 100, 20, 24, *[0] * 11]))

    assert head.box is None and head.w > 20 and head.y < 112


def test_kept_spares_the_head_of_the_person_whose_box_overlaps_a_consented_one_best():
    near = Head(10, 10, 10, 12, (0, 0, 20, 60))
    beside = Head(14, 10, 10, 12, (4, 0, 24, 60))
    alone = Head(15, 12, 10, 12)

    assert kept([near, beside, alone], [(0, 0, 20, 58)]) == [beside, alone]
    assert kept([near, beside, alone], [(100, 0, 120, 60)]) == [near, beside, alone]


def test_held_carries_a_head_missed_on_a_few_frames_growing_then_lets_it_go():
    held = Held(frames=2)
    head = Head(50, 50, 10, 12)

    assert held([head]) == [head]
    carried = held([])
    assert len(carried) == 1 and carried[0].w > head.w
    assert len(held([])) == 1
    assert held([]) == []


def test_held_carries_nothing_while_the_head_is_found_near_where_it_was():
    held = Held()
    held([Head(50, 50, 10, 12)])

    assert held([Head(53, 50, 10, 12)]) == [Head(53, 50, 10, 12)]


def test_blurred_hides_the_head_with_its_margin_and_leaves_the_rest():
    rng = np.random.default_rng(0)
    frame = rng.integers(0, 255, (200, 200, 3), np.uint8)
    head = Head(100, 100, 40, 50)

    out = blurred(frame, [head])

    a, b = head.axes()
    inside = np.s_[int(100 - 0.9 * b) : int(100 + 0.9 * b), int(100 - 0.6 * a) : int(100 + 0.6 * a)]
    assert out[inside].std() < frame[inside].std() / 4
    assert (out[:20] == frame[:20]).all() and (out[:, :20] == frame[:, :20]).all()
    assert covered(frame.shape, [head])[100, int(100 + 0.95 * a)] and not covered(frame.shape, [head])[100, int(100 + 1.1 * a)]


def test_blurred_takes_heads_cut_by_the_frame_edge():
    frame = np.full((100, 100, 3), 128, np.uint8)

    assert blurred(frame, [Head(0, 0, 30, 36), Head(200, 200, 30, 36)]).shape == frame.shape


def test_find_in_view_gives_the_heads_in_the_film_frame_pixels():
    source = np.zeros((2160, 3840, 3), np.uint8)
    source[995:1006, 2995:3006] = 255
    finder = faces.Finder.__new__(faces.Finder)

    def bright(frames, imgsz):
        ys, xs = np.nonzero(frames[0][..., 0] > 128)
        x, y = xs.mean(), ys.mean()
        return [[Head(float(x), float(y), 30 * faces.SCALE, 36 * faces.SCALE, (x - 15.0, y, x + 15.0, y + 90))]]

    finder.find = bright
    z, roll = 1280 / 1400, np.radians(4)
    r = z * np.array([[np.cos(roll), -np.sin(roll)], [np.sin(roll), np.cos(roll)]])
    m = np.hstack([r, (np.array([360, 640]) - r @ np.array([2900, 1100]))[:, None]])

    (head,) = finder.find_in_view(source, m, (720, 1280))

    x, y = m @ np.array([3000, 1000, 1])
    assert abs(head.x - x) < 2 and abs(head.y - y) < 2
    assert (head.w, head.h) == (30, 36) and abs(head.box[0] - (head.x - 15 / faces.SCALE)) < 1e-6


def test_held_grows_a_head_by_its_age_not_compounding():
    held = Held(frames=10)
    held([Head(50, 50, 10, 12)])
    for _ in range(9):
        held([])

    (last,) = held([])
    assert last.w == 10 * (1 + 10 * faces.HOLD_GROWTH)


def test_a_face_on_a_body_is_dropped_but_not_a_small_one_behind_it():
    person = Head(100, 30, 40, 50, (60, 0, 140, 300))

    assert faces.on_body(Head(100, 200, 40, 48), [person])
    assert not faces.on_body(Head(100, 200, 12, 15), [person])
    assert not faces.on_body(Head(300, 200, 40, 48), [person])


def test_a_face_wider_than_a_head_of_the_tallest_person_is_dropped():
    person = Head(100, 30, 40, 50, (60, 0, 140, 300))

    assert faces.on_body(Head(400, 100, 120, 150), [person])
    assert not faces.on_body(Head(400, 100, 120, 150), [])
