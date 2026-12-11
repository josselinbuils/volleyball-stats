import json
from dataclasses import replace

import cv2
import numpy as np
import pytest

from volleyball_stats import court
from volleyball_stats.court import LANDMARKS, LINES, UNSNAPPED, Calibration, Clicks, calibrate, distort, draw_grid, find, fit, gyms, magnifier, match, overlay, pinhole, placed, refine, undistort


class TestFit:
    # A plausible sideline camera: court meters to pixels.
    H = np.array([[60.0, -20.0, 640.0], [5.0, 30.0, 400.0], [0.0, 0.03, 1.0]])

    def project(self, names):
        court = np.array([LANDMARKS[n] for n in names])
        pixels = cv2.perspectiveTransform(court.reshape(-1, 1, 2), self.H).reshape(-1, 2)
        return {n: tuple(p) for n, p in zip(names, pixels)}

    def test_recovers_the_homography_and_maps_both_ways(self):
        calibration = fit(self.project(list(LANDMARKS)))

        assert calibration.error < 1e-3
        court = np.array([[3.0, -4.5], [-9.0, 4.5]])
        assert np.allclose(calibration.to_court(calibration.to_image(court)), court)
        assert np.allclose(calibration.to_image(court), cv2.perspectiveTransform(court.reshape(-1, 1, 2), self.H).reshape(-1, 2))

    def test_reports_the_reprojection_error_of_a_shifted_landmark(self):
        points = self.project(["corner_left_far", "corner_right_far", "corner_left_near", "corner_right_near", "center_near"])
        x, y = points["center_near"]
        points["center_near"] = (x + 6.0, y)

        calibration = fit(points)

        # The shift is within the RANSAC threshold, so it spreads over the fit.
        assert 1.0 < calibration.error < 6.0

    def test_rejects_unknown_names_and_too_few_points(self):
        with pytest.raises(ValueError, match="Unknown"):
            fit({"corner_left_far": (0, 0), "corner_right_far": (1, 0), "corner_left_near": (0, 1), "nope": (1, 1)})
        with pytest.raises(ValueError, match="At least 4"):
            fit(self.project(["corner_left_far", "corner_right_far", "corner_left_near"]))


class TestCheck:
    def test_refuses_a_video_of_another_frame_size(self):
        calibration = Calibration(np.eye(3), size=[3840, 2160])

        calibration.check((3840, 2160))
        Calibration(np.eye(3)).check((1920, 1080))
        with pytest.raises(ValueError):
            calibration.check((1920, 1080))


class TestLens:
    K = [[800.0, 0.0, 640.0], [0.0, 800.0, 360.0], [0.0, 0.0, 1.0]]

    @pytest.mark.parametrize("lens", [{"model": "fisheye", "K": K, "D": [-0.05, 0.01, 0.0, 0.0]}, {"model": "standard", "K": K, "D": [-0.3, 0.1, 0.0, 0.0]}])
    def test_undistort_inverts_distort(self, lens):
        pixels = np.array([[100.0, 80.0], [640.0, 360.0], [1200.0, 700.0]])

        assert np.allclose(undistort(distort(pixels, lens), lens), pixels, atol=0.1)
        assert not np.allclose(distort(pixels, lens)[0], pixels[0], atol=1.0)

    @pytest.mark.parametrize("lens", [{"model": "fisheye", "K": K, "D": [-0.05, 0.01, 0.0, 0.0]}, {"model": "standard", "K": K, "D": [-0.05, 0.01, 0.0, 0.0]}])
    def test_undistort_takes_a_slice_of_a_wider_array(self, lens):
        wider = np.array([[100.0, 80.0, 9.0], [640.0, 360.0, 9.0], [1200.0, 700.0, 9.0]])

        assert np.allclose(undistort(wider[:, :2], lens), undistort(wider[:, :2].copy(), lens))

    def test_calibration_with_a_lens_round_trips_and_saves(self, tmp_path):
        lens = {"model": "fisheye", "K": self.K, "D": [-0.05, 0.01, 0.0, 0.0]}
        calibration = Calibration(np.array([[60.0, -20.0, 640.0], [5.0, 30.0, 400.0], [0.0, 0.03, 1.0]]), lens, 0.5)
        court = np.array([[3.0, -4.5], [-9.0, 4.5]])

        calibration.save(tmp_path / "calibration.json")
        loaded = Calibration.load(tmp_path / "calibration.json")

        assert np.allclose(loaded.to_court(loaded.to_image(court)), court, atol=1e-6)
        assert loaded.lens == lens and loaded.error == 0.5
        assert json.loads((tmp_path / "calibration.json").read_text(encoding="utf-8"))["lens"]["model"] == "fisheye"

    def test_keeps_how_a_library_court_was_made(self, tmp_path):
        calibration = Calibration(np.eye(3), clicks={"center_near": [1.0, 2.0]}, points={"corner_left_far": [3.0, 4.0]}, colour=[1.0, 0.0, 0.0], template=[[5.0, 6.0]], size=[1280, 720])

        calibration.save(tmp_path / "courts" / "gym.json")
        loaded = Calibration.load(tmp_path / "courts" / "gym.json")

        assert (loaded.clicks, loaded.points, loaded.colour, loaded.template, loaded.size) == (calibration.clicks, calibration.points, [1.0, 0.0, 0.0], [[5.0, 6.0]], [1280, 720])


class TestPinhole:
    # A camera 8 m from the court's centre line, 3 m up, looking down at it: court metres to pixels.
    K = np.array([[1540.0, 0.0, 1920.0], [0.0, 1540.0, 1080.0], [0.0, 0.0, 1.0]])

    def homography(self):
        tilt = np.radians(75)
        rotation = np.array([[1, 0, 0], [0, -np.cos(tilt), -np.sin(tilt)], [0, np.sin(tilt), -np.cos(tilt)]])
        t = -rotation @ np.array([0.0, -8.0, 3.0])
        return self.K @ np.c_[rotation[:, 0], rotation[:, 1], t]

    def test_finds_the_focal_length_of_the_camera_that_made_the_homography(self):
        lens = pinhole(self.homography() * 7.0, (3840, 2160))

        assert lens["K"][0][0] == pytest.approx(1540, rel=1e-6)
        assert lens["K"][0][2:] == [1920.0] and lens["D"] == [0.0] * 5

    def test_maps_like_the_court_without_a_lens(self):
        bare = Calibration(self.homography(), size=[3840, 2160])
        given = bare.with_lens((3840, 2160))
        points = np.array([[0.0, 0.0], [9.0, 4.5], [-6.0, -2.0]])

        assert np.allclose(given.to_image(points), bare.to_image(points), atol=1e-3)
        assert np.allclose(given.to_court(given.to_image(points)), points, atol=1e-6)

    def test_keeps_a_calibrated_lens(self):
        lens = {"model": "pinhole", "K": self.K.tolist(), "D": [0.1, 0, 0, 0, 0]}
        calibration = Calibration(self.homography(), lens=lens)

        assert calibration.with_lens((3840, 2160)) is calibration


class TestSnapping:
    """A synthetic sideline view: blue court lines on a yellow floor, and red-orange decoy lines 15 px
    beside both sidelines, which a colour-blind snap would take."""

    CORNERS = {"corner_left_far": (240, 250), "corner_right_far": (1040, 250), "corner_left_near": (80, 600), "corner_right_near": (1200, 600)}

    def court(self, corners=None):
        corners = corners or self.CORNERS
        names = list(corners)
        h = cv2.getPerspectiveTransform(np.float32([LANDMARKS[n] for n in names]), np.float32([corners[n] for n in names]))
        return h, {n: tuple(cv2.perspectiveTransform(np.array([[p]], float), h)[0, 0]) for n, p in LANDMARKS.items() if not n.startswith("post")}

    def image(self, corners=None):
        h, truth = self.court(corners)
        image = np.full((720, 1280, 3), (60, 200, 230), np.uint8)
        for offset in (-15, 15):
            for side in ("far", "near"):
                ends = np.array([truth[f"corner_left_{side}"], truth[f"corner_right_{side}"]]) + (0, offset)
                cv2.line(image, *[tuple(np.round(p * 16).astype(int)) for p in ends], (0, 80, 255), 3, cv2.LINE_AA, 4)
        for line in LINES:
            ends = [tuple(np.round(np.array(truth[n]) * 16).astype(int)) for n in (line[0], line[-1])]
            cv2.line(image, *ends, (255, 100, 0), 3, cv2.LINE_AA, 4)
        return image, truth

    def clicks(self, truth):
        rng = np.random.default_rng(0)
        angles = rng.uniform(0, 2 * np.pi, len(truth))
        return {n: (x + 15 * np.cos(a), y + 15 * np.sin(a)) for (n, (x, y)), a in zip(truth.items(), angles)}

    def test_snaps_clicks_15_px_off_to_the_lines_of_the_court_colour(self):
        image, truth = self.image()

        points, colour, on_lines = refine(image, self.clicks(truth))

        assert set(points) == set(truth) - UNSNAPPED
        assert max(np.hypot(*np.subtract(points[n], truth[n])) for n in points) < 0.5
        # Blue on yellow: more blue, less red than the floor.
        assert colour[0] > 0 > colour[2]
        assert len(on_lines) > 1000

    def test_finds_a_stored_court_after_the_camera_moved_and_refuses_another(self):
        image, truth = self.image()
        court = calibrate(image, self.clicks(truth))
        moved = cv2.getRotationMatrix2D((640, 360), 1.5, 1.0)
        moved[:, 2] += (40, -25)

        calibration, found, accepted = match(cv2.warpAffine(image, moved, (1280, 720), borderMode=cv2.BORDER_REPLICATE), court)

        assert accepted and found > 0.9
        assert max(np.hypot(*np.subtract(p, moved @ [*truth[n], 1.0])) for n, p in calibration.points.items()) < 1.0
        other = cv2.warpPerspective(image, cv2.getPerspectiveTransform(np.float32([[0, 0], [1280, 0], [0, 720], [1280, 720]]), np.float32([[300, 100], [980, 100], [0, 720], [1280, 720]])), (1280, 720))
        assert not match(other, court)[2]
        assert not match(np.full_like(image, 128), court)[2]

    def test_finds_a_court_among_its_gym_s_views_and_the_courts_stored_before_views(self, tmp_path):
        image, truth = self.image()
        court = calibrate(image, self.clicks(truth))
        court.save(tmp_path / "gym" / "match.json")
        replace(court, size=[3840, 2160]).save(tmp_path / "gym" / "other_camera.json")
        replace(court, size=[3840, 2160]).save(tmp_path / "hall.json")
        (tmp_path / "old.json").write_text('{"moved": "gym"}', encoding="utf-8")
        said = []

        assert find(image, tmp_path, said.append)[0] == "gym"
        assert [s.split(":")[0] for s in said] == ["gym/match", "gym/other_camera", "hall"]
        assert gyms(tmp_path) == ["gym", "hall"]

    def test_keeps_the_nearest_miss_to_place_from_and_puts_each_landmark_where_the_court_does(self, tmp_path):
        image, truth = self.image()
        court = calibrate(image, self.clicks(truth))
        court.save(tmp_path / "gym" / "match.json")
        missed = []

        assert find(np.full_like(image, 128), tmp_path, gym="gym", missed=missed) is None
        assert [gym for _, gym, _ in missed] == ["gym"]
        points = placed(court, (1280, 720))
        assert set(points) == set(LANDMARKS)
        assert max(np.hypot(*np.subtract(points[n], truth[n])) for n in truth if n not in UNSNAPPED) < 1.0
        # A post where it was clicked, else left out (its distance from the sideline differs by gym), as a point off the frame.
        assert points["post_near"] is None and placed(replace(court, clicks={"post_near": [640.04, 700]}))["post_near"] == [640.0, 700.0]
        assert placed(court, (100, 100))["corner_right_near"] is None

    def test_finds_a_stored_court_filmed_from_elsewhere_in_the_gym(self):
        image, truth = self.image()
        court = calibrate(image, self.clicks(truth))
        # The camera turned 5° right, 2° down and 1° round: the court about 100 px from where it was, beyond the slide.
        k = np.array(pinhole(court.homography, (1280, 720))["K"])
        turned = k @ cv2.Rodrigues(np.radians([2.0, 5.0, 1.0]))[0] @ np.linalg.inv(k)
        other = cv2.warpPerspective(image, turned, (1280, 720), borderMode=cv2.BORDER_REPLICATE)
        moved = cv2.perspectiveTransform(np.array([list(truth.values())], float), turned)[0]

        assert not match(other, court, far=False)[2]
        calibration, found, accepted = match(other, court)

        assert accepted and found > 0.93
        assert np.median(np.hypot(*(calibration.to_image(calibration.landmarks(list(truth))) - moved).T)) < 1.0

    def test_a_snap_beyond_the_reach_keeps_the_click(self):
        image, truth = self.image()
        clicks = self.clicks(truth)

        calibration = calibrate(image, clicks, reach=0.0)

        assert calibration.points == {}
        assert calibrate(image, clicks).points != {}

    def test_a_snap_onto_another_line_is_taken_back(self, monkeypatch):
        image, truth = self.image()
        exact = {n: truth[n] for n in ("corner_left_far", "corner_right_far", "corner_left_near", "attack_left_near", "attack_right_near", "corner_right_near")}
        snapped = {"attack_left_far": (truth["attack_left_far"][0] + 29, truth["attack_left_far"][1])}
        monkeypatch.setattr("volleyball_stats.court.refine", lambda *_: (dict(snapped), np.ones(3), np.zeros((0, 2))))

        calibration = calibrate(image, {**exact, "attack_left_far": truth["attack_left_far"]})

        assert calibration.points == {} and calibration.error < 0.1

    def test_refuses_a_court_whose_fit_is_too_far_off(self, monkeypatch):
        image, truth = self.image()
        court = calibrate(image, self.clicks(truth))
        off = calibrate(image, self.clicks(truth))
        off.error = 3.5
        monkeypatch.setattr("volleyball_stats.court.calibrate", lambda *_, **__: off)

        assert not match(image, court)[2]

    def test_draws_the_court_for_checking(self):
        image, truth = self.image()
        calibration = calibrate(image, self.clicks(truth))

        drawn = overlay(image, calibration)

        assert drawn.shape == image.shape and np.any(drawn != image)


class TestClicks:
    def test_places_skips_and_undoes_in_landmark_order(self):
        clicks = Clicks(["a", "b", "c"])

        clicks.click(1.0, 2.0)
        clicks.skip()
        clicks.click(3.0, 4.0)

        assert clicks.points == {"a": (1.0, 2.0), "c": (3.0, 4.0)} and clicks.current is None
        clicks.undo()
        clicks.undo()
        assert clicks.points == {"a": (1.0, 2.0)} and clicks.current == "b"
        clicks.click(5.0, 6.0)
        assert clicks.points == {"a": (1.0, 2.0), "b": (5.0, 6.0)} and clicks.current == "c"


class TestMagnifier:
    def test_zooms_around_the_center_with_a_cross_through_it(self):
        image = np.zeros((80, 100, 3), dtype=np.uint8)
        image[30, 40] = 255

        inset = magnifier(image, (40.2, 29.8), radius=2, zoom=3)

        assert inset.shape == (15, 15, 3)
        # The center pixel fills rows and columns 6-8; the cross runs along row and column 7.
        assert inset[6, 6].tolist() == [255, 255, 255]
        assert inset[7, 0].tolist() == [0, 0, 255]
        assert inset[0, 0].tolist() == [0, 0, 0]

    def test_pads_past_the_image_edges(self):
        inset = magnifier(np.full((80, 100, 3), 255, dtype=np.uint8), (-5, 0), radius=2, zoom=3)

        assert inset.shape == (15, 15, 3)
        assert inset[0, 0].tolist() == [0, 0, 0]
        assert inset[14, 14].tolist() == [255, 255, 255]


class TestDrawGrid:
    def test_enlarges_and_draws_lines_every_step(self):
        frame = np.zeros((100, 200, 3), dtype=np.uint8)

        out = draw_grid(frame, origin=(300, 400), scale=2, step=50)

        assert out.shape == (200, 400, 3)
        # A grid line at source x = 50 lands on output column 100.
        assert out[150, 100].tolist() == [0, 255, 255]
        assert out[150, 101].tolist() == [0, 0, 0]


@pytest.mark.parametrize("model", ["fisheye", "standard"])
def test_undistorts_no_points(model):
    # OpenCV answers None to none: `match` sliding a court over a picture where a line is found nowhere.
    assert undistort(np.empty((0, 2)), {"model": model, "K": TestLens.K, "D": [0.0] * 4}).shape == (0, 2)


def test_clicks_placed_by_hand_do_not_snap_onto_a_line_beside_and_posts_leave_a_lined_fit(monkeypatch):
    """3 Dec match at Bègles: two far clicks snapped 56-71 px at 4K onto another sport's line, the court drawn there; and a
    gym's posts stand further out than POST."""
    clicks = {n: (100.0 * x + 1000, 40.0 * y + 500) for n, (x, y) in court.LANDMARKS.items() if not n.startswith("center")}
    clicks["post_near"] = (1000.0, 500 + 40 * (court.WIDTH / 2 + 1.2))  # the posts 1.2 m out, not POST
    wrong = {"corner_left_far": (clicks["corner_left_far"][0], clicks["corner_left_far"][1] - 25)}
    seen = {}

    def refine(image, guesses, lens, colour, reach):
        seen["reach"] = reach
        return (wrong if reach > court.CLICK_REACH else {}), np.ones(3), np.empty((0, 2))

    monkeypatch.setattr(court, "refine", refine)
    image = np.zeros((720, 1280, 3), np.uint8)
    loose = court.calibrate(image, clicks)
    tight = court.calibrate(image, clicks, hand=True)
    assert seen["reach"] == court.CLICK_REACH and loose.points == {n: list(p) for n, p in wrong.items()}
    assert tight.points == {} and tight.error < 0.01 and "post_near" in tight.clicks


def test_clicks_placed_by_hand_all_enter_the_fit_once_5_snap(monkeypatch):
    """RANSAC's absolute threshold left out snapped landmarks a lens-less fit misses by more; the clicks that did not snap
    were left out too."""
    truth = {n: (100.0 * x + 1000, 40.0 * y + 500) for n, (x, y) in court.LANDMARKS.items() if not n.startswith("post")}
    snapped = {n: truth[n] for n in ("corner_left_far", "corner_right_far", "corner_left_near", "corner_right_near", "attack_left_far")}
    fitted = []
    real = court.fit

    def fit(points, lens=None, ransac=True, attack=court.ATTACK):
        fitted.append((set(points), ransac))
        return real(points, lens, ransac, attack)

    monkeypatch.setattr(court, "refine", lambda image, guesses, lens, colour, reach: (dict(snapped), np.ones(3), np.empty((0, 2))))
    monkeypatch.setattr(court, "fit", fit)
    image = np.zeros((720, 1280, 3), np.uint8)
    court.calibrate(image, truth)
    assert fitted[-1] == (set(snapped), True)
    court.calibrate(image, truth, hand=True)
    assert fitted[-1] == (set(truth), False)


def test_a_gym_s_attack_lines_are_drawn_where_they_are_painted():
    """Bègles: its attack lines 3.1 m from the net as its corners place them; fitted at 3 m, the drawn lines missed every
    click by up to 20 px at 4K. A court painted to the rule keeps 3 m, and nothing moves without the lens."""
    lens = {"model": "fisheye", "K": [[1539.0, 0.0, 1924.0], [0.0, 1535.0, 1073.0], [0.0, 0.0, 1.0]], "D": [0.34, 0.21, -0.11, 0.18]}
    view = court.Calibration(np.array([[125.7, -148.8, 1927.4], [-1.3, -28.7, 800.0], [-0.0005, -0.077, 1.0]]), lens)
    for painted in (3.1, 3.0):
        clicks = {n: tuple(view.to_image(np.array([xy]))[0]) for n, xy in court.landmarks(painted).items() if not n.startswith("post")}
        found = court.fit_painted(clicks, lens)
        assert found.attack == pytest.approx(painted, abs=0.006) and found.error < 0.5
        assert court.fit_painted(clicks).attack == court.ATTACK


def test_the_check_picture_rings_the_clicks_the_lines_miss():
    """A click the fitted court misses is shown, in red, rather than lines that seem moved away from it."""
    view = court.Calibration(np.array([[60.0, -10.0, 640.0], [0.0, -20.0, 400.0], [0.0, -0.01, 1.0]]))
    clicks = {n: tuple(view.to_image(np.array([xy]))[0]) for n, xy in court.LANDMARKS.items() if not n.startswith("post")}
    image = np.zeros((720, 1280, 3), np.uint8)
    red = lambda picture: int(((picture[..., 2] > 200) & (picture[..., 0] < 100) & (picture[..., 1] < 100)).sum())  # noqa: E731
    assert red(court.check_image(image, view, clicks=clicks)) == 0
    clicks["attack_left_near"] = (clicks["attack_left_near"][0] + 15, clicks["attack_left_near"][1])
    assert red(court.check_image(image, view, clicks=clicks)) > 50


class TestGyms:
    def view(self, folder, gym, name, picture=True):
        Calibration(np.eye(3), size=[1280, 720]).save(folder / gym / f"{name}.json")
        if picture:
            (folder / gym / f"{name}.jpg").write_bytes(b"jpeg")

    def test_renames_merges_and_deletes_a_gym_leaving_its_old_places_for_the_backups_to_follow(self, tmp_path):
        self.view(tmp_path, "dorat", "a")
        self.view(tmp_path, "aspom", "b", picture=False)
        Calibration(np.eye(3)).save(tmp_path / "old.json")

        court.rename(tmp_path, "aspom", "dorat")
        court.rename(tmp_path, "old", "dorat")

        assert court.library(tmp_path) == [{"name": "dorat", "label": "dorat", "views": 3, "picture": True}]
        assert json.loads((tmp_path / "aspom" / "b.json").read_text()) == {"moved": "dorat"}
        assert (tmp_path / "dorat" / "old.json").exists()
        # Only its case changed: the same folder, the name as typed.
        court.rename(tmp_path, "dorat", "Dorat")
        assert court.library(tmp_path)[0]["label"] == "Dorat" and court.shown(tmp_path, "dorat") == "Dorat"
        court.rename(tmp_path, "dorat", "Bègles")
        assert court.picture(tmp_path, "begles") == tmp_path / "begles" / "a.jpg"
        assert court.shown(tmp_path, "begles") == "Bègles" and court.label(tmp_path, "dorat") is None
        court.forget(tmp_path, "begles")
        assert court.library(tmp_path) == [] and court.picture(tmp_path, "begles") is None
        assert json.loads((tmp_path / "begles" / "a.json").read_text()) == {"moved": None}
        assert court.shown(tmp_path, "begles") == "Begles" and court.shown(tmp_path, "salle_2b") == "Salle 2b"
        with pytest.raises(ValueError):
            court.rename(tmp_path, "begles", "?!")

    def test_a_new_gym_keeps_its_name_as_typed_one_it_joins_its_own(self, tmp_path):
        court.name_new(tmp_path, "gymnase_dorat", "Gymnase Dorat")
        assert court.shown(tmp_path, "gymnase_dorat") == "Gymnase Dorat"
        self.view(tmp_path, "gymnase_dorat", "a")
        court.name_new(tmp_path, "gymnase_dorat", "gymnase dorat")
        assert court.library(tmp_path)[0]["label"] == "Gymnase Dorat"
        self.view(tmp_path, "aspom", "b")
        assert court.library(tmp_path)[0] == {"name": "aspom", "label": None, "views": 1, "picture": True}

    def test_a_gym_s_name_is_the_same_on_every_system(self):
        assert court.gym_name(" Gymnase Dorat, Bègles ") == "gymnase_dorat_begles"
        assert court.gym_name("../..") == ""

    def test_looks_only_in_the_gym_named(self, tmp_path, monkeypatch):
        self.view(tmp_path, "dorat", "a")
        self.view(tmp_path, "other", "b")
        seen = []
        monkeypatch.setattr(court, "identify", lambda image, library, say, sure, missed: seen.append((sorted(library), sure)))

        court.find(np.zeros((720, 1280, 3), np.uint8), tmp_path, gym="dorat")

        assert seen == [(["dorat/a"], True)]
