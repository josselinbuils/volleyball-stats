"""Court calibration: image pixels to court coordinates in meters and back.

Court frame, in meters on the floor: origin at the center of the court under the net, x along the
length (net at x = 0, end lines at x = ±9, positive to the right as seen from the camera), y across
the width (sidelines at y = ±4.5, positive toward the camera, so far sideline y = -4.5). The
landmarks are the painted line intersections, taken at the line centers (lines are 5 cm wide, so
the model is off by up to 2.5 cm), plus the net post bases.

A court is calibrated once from rough clicks, snapped to the painted lines of the video's median
frame (players removed) and stored under its gym's name, a view per camera placement (`courts/GYM/VIDEO.json`); later
videos of the same court find it on their own.

    uv run python -m volleyball_stats.court click VIDEO [--out CLICKS_JSON]
    uv run python -m volleyball_stats.court fit CLICKS_JSON VIDEO [--lens LENS_JSON] [--court NAME | --out PATH]
    uv run python -m volleyball_stats.court auto VIDEO [--courts DIR] [--out PATH] [--gym NAME]
    uv run python -m volleyball_stats.court grid VIDEO [--frame N] [--crop X,Y,W,H] [--scale S]

CLICKS_JSON maps landmark names to image pixels: {"corner_left_far": [x, y], ...}. LENS_JSON holds
OpenCV intrinsics for the video resolution: {"model": "fisheye" | "standard", "K": 3x3, "D": [...]}.
"""

import argparse
import base64
import json
import re
import unicodedata
from dataclasses import dataclass, field, replace
from pathlib import Path

import cv2
import numpy as np

from volleyball_stats import decode, files

LENGTH, WIDTH, ATTACK = 18.0, 9.0, 3.0
# FIVB: 0.5-1 m outside the sidelines; measure the gym's.
POST = 0.75
LANDMARKS: dict[str, tuple[float, float]] = {
    "corner_left_far": (-LENGTH / 2, -WIDTH / 2),
    "attack_left_far": (-ATTACK, -WIDTH / 2),
    "center_far": (0.0, -WIDTH / 2),
    "attack_right_far": (ATTACK, -WIDTH / 2),
    "corner_right_far": (LENGTH / 2, -WIDTH / 2),
    "corner_left_near": (-LENGTH / 2, WIDTH / 2),
    "attack_left_near": (-ATTACK, WIDTH / 2),
    "center_near": (0.0, WIDTH / 2),
    "attack_right_near": (ATTACK, WIDTH / 2),
    "corner_right_near": (LENGTH / 2, WIDTH / 2),
    "post_far": (0.0, -WIDTH / 2 - POST),
    "post_near": (0.0, WIDTH / 2 + POST),
}
# Metres from the net where a gym's attack lines may be painted, as its corners place them, and the share of the error a fit
# on them must save: Bègles' are at 3.1 m (its clicks 10.5 px RMS at 4K with 3 m, 2.5 with 3.1; on every match of that gym,
# the white attack line 20 px outside the drawn one), a court painted to the rule stays at ATTACK.
PAINTED = (2.8, 3.3)
PAINTED_GAIN = 0.6


def landmarks(attack: float = ATTACK) -> dict[str, tuple[float, float]]:
    """LANDMARKS, the attack lines `attack` metres from the net."""
    return {n: (np.sign(x) * attack, y) if n.startswith("attack_") else (x, y) for n, (x, y) in LANDMARKS.items()}


# Painted lines as the landmarks along them, in order.
LINES = (
    ("corner_left_far", "attack_left_far", "center_far", "attack_right_far", "corner_right_far"),
    ("corner_left_near", "attack_left_near", "center_near", "attack_right_near", "corner_right_near"),
    ("corner_left_far", "corner_left_near"),
    ("attack_left_far", "attack_left_near"),
    ("center_far", "center_near"),
    ("attack_right_far", "attack_right_near"),
    ("corner_right_far", "corner_right_near"),
)
# ponytail: a camera aligned with the net sees the center line edge-on behind the near post, whose
# padding edges then pass for it: center_* keep their clicks. Snap them for other camera placements.
UNSNAPPED = {"center_far", "center_near", "post_far", "post_near"}
# RANSAC inlier threshold: snapped or hand-read landmarks are within a few pixels.
RANSAC_PX = 10.0
COURTS = Path("outputs/courts")
BACKGROUND_FRAMES = 25
# Pixel values are for 720p and scale with the frame height.
# Search half-width around the guess, then around the line found: clicks are within ±20 px.
BANDS = (30, 8)
# Lines are traced this far from the guess: straight fits stay close to curved lines without a lens model.
WINDOW = 150
# A line pixel's contrast in the lines' colour, grey levels.
LINE_MIN = 8.0
INLIER_PX = 1.5
SAMPLES = 400
# Share of a window's samples in the frame that must lie on the line.
MIN_SHARE = 0.25
# Largest angle between a line found and its projection through the guesses' homography.
MAX_ANGLE = 10.0
# A second parallel line in the first band with this share of the best one's samples makes the
# window ambiguous: the click is kept rather than snapped to the wrong line.
AMBIGUOUS = 0.5
# Line samples kept per stored court, and how far `match` slides (px) and turns (degrees, 1° steps)
# them to follow a nudged camera.
TEMPLATE = 1000
SEARCH = 90
ROLL = 3
# A stored court matches a new frame when its line samples land on the frame's lines (±2 px) and
# most of its refined landmarks are found again. Set on benchmarks/court.
MATCH_FOUND = 0.6
MATCH_LANDMARKS = 0.75
# Pixels at 720p: a landmark snapped further than this from where the camera's move puts it is another line (second ASPOM
# match: a false snap at 27). A fit's error may reach MATCH_WORSE times the stored court's plus MATCH_ERROR: without a lens
# a good one is already 9-14 px on the club's, while that false snap took 1.1 px to 17 at 4K.
MATCH_REACH = 10.0
# Pixels at 720p: a snapped landmark this far from the fit took another line, its click is kept (Eysines 3 vs ASPOM 2:
# attack_left_far snapped 87 px at 4K onto another sport's line, the court at 25.7 px RMS against 6.5 on the clicks, its
# 3D heights 0.9 m low). A good fit without a lens is 9-14 px RMS at 4K.
SNAP_WORST = 15.0
# Pixels at 720p: how far a click placed by hand (the app's dialog, its x4 magnifier, or `click`) may snap. 3 Dec match at
# Bègles: with BANDS[0] the far sideline's clicks snapped 56-71 px at 4K onto another sport's line above it, the court
# drawn there; the right snaps moved 3-4 px.
CLICK_REACH = 10.0
MATCH_WORSE = 3.0
MATCH_ERROR = 1.0
# A court `match`'s slide misses (the camera elsewhere in the gym: another spot, height or zoom) is looked for as the
# camera moved (metres along the court, across it and up, degrees of tilt, pan and roll): from POSE_STARTS starting places
# (`camera_moved`), POSE_TRIES random steps of POSE_STEP at a time down to POSE_FINEST, each its line samples scored by
# their closeness to the frame's lines within each of POSE_REACH (px at 720p, coarse to fine). Its share of samples on a
# line must reach POSE_FOUND, POSE_SURE when the gym is known: on the 5 matches at Bègles, each found on the others' courts
# (benchmarks/court `gyms`), a right one landed 0.94-1.00 of them, a wrong one 0.56-0.87. Its landmarks must stay within
# POSE_SHIFT px at 720p of the stored ones (median; between those 5 matches 12-67, the court of another gym or a far
# sideline of this one 200 and more), MATCH_LANDMARKS of them snapped again and its error within MATCH_WORSE's.
POSE_STARTS = 6
POSE_GRID = 160
POSE_GRID_STEP = 8
POSE_GRID_ROLL = 4.0
POSE_STEP = (1.0, 1.0, 0.5, 3.0, 3.0, 1.5)
POSE_FINEST = (0.1, 0.1, 0.05, 0.3, 0.3, 0.2)
POSE_TRIES = 96
POSE_ROUNDS = 20
POSE_REACH = (40, 20, 10, 5)
POSE_FOUND = 0.93
POSE_SURE = 0.8
POSE_SHIFT = 120.0

Lens = dict
Points = dict[str, tuple[float, float]]


def zone(x: float, y: float) -> int:
    """Volleyball zone of (x, y) in its half, seen from that half's end line: front row 4-3-2 and
    back row 5-6-1 from left to right. A point off the court takes the nearest zone."""
    # Thirds of the width from the far sideline: the left half's players face the net, their
    # left hand toward the far sideline; the right half's toward the near one.
    third = min(2, max(0, int((y + WIDTH / 2) // (WIDTH / 3))))
    if x > 0:
        third = 2 - third
    return (4, 3, 2)[third] if abs(x) < ATTACK else (5, 6, 1)[third]


def pinhole(homography: np.ndarray, size: tuple[int, int]) -> Lens:
    """A lens without distortion for a court fitted without one: square pixels, the centre of the picture, the focal
    length the homography's two court axes give, at right angles and of one length (within 2-4% of the calibrated one on
    our courts); a 90 degree wide view when they give none."""
    width, height = size
    h = np.array([[1, 0, -width / 2], [0, 1, -height / 2], [0, 0, 1]]) @ np.asarray(homography, float)
    h /= np.linalg.norm(h[:, 0])
    a = np.array([h[0, 0] * h[0, 1] + h[1, 0] * h[1, 1], h[0, 1] ** 2 + h[1, 1] ** 2 - h[0, 0] ** 2 - h[1, 0] ** 2])
    b = np.array([h[2, 0] * h[2, 1], h[2, 1] ** 2 - h[2, 0] ** 2])
    inverse_square = -(a @ b) / (a @ a) if a @ a > 0 else 0.0
    focal = 1 / np.sqrt(inverse_square) if inverse_square > 0 else width / 2
    return {"model": "pinhole", "K": [[focal, 0.0, width / 2], [0.0, focal, height / 2], [0.0, 0.0, 1.0]], "D": [0.0] * 5}


def undistort(points: np.ndarray, lens: Lens) -> np.ndarray:
    """Distorted pixels to pinhole pixels of the same intrinsics."""
    k, d = np.array(lens["K"], float), np.array(lens["D"], float)
    # A copy: OpenCV reads a slice of a wider array as if it were contiguous.
    src = np.array(points, float).reshape(-1, 1, 2)
    if not len(src):
        # OpenCV answers None to no points (a line found nowhere on a frame `match` slid the court over).
        return src.reshape(-1, 2)
    if lens["model"] == "fisheye":
        return cv2.fisheye.undistortPoints(src, k, d, P=k).reshape(-1, 2)
    return cv2.undistortPoints(src, k, d, P=k).reshape(-1, 2)


def distort(points: np.ndarray, lens: Lens) -> np.ndarray:
    """Pinhole pixels back to the distorted image."""
    k, d = np.array(lens["K"], float), np.array(lens["D"], float)
    normalized = (np.asarray(points, float).reshape(-1, 2) - k[:2, 2]) / np.diag(k)[:2]
    if lens["model"] == "fisheye":
        return cv2.fisheye.distortPoints(normalized.reshape(-1, 1, 2), k, d).reshape(-1, 2)
    rays = np.c_[normalized, np.ones(len(normalized))]
    return cv2.projectPoints(rays, np.zeros(3), np.zeros(3), k, d)[0].reshape(-1, 2)


def apply_homography(h: np.ndarray, points: np.ndarray) -> np.ndarray:
    homogeneous = cv2.convertPointsToHomogeneous(np.asarray(points, float).reshape(-1, 2)).reshape(-1, 3) @ h.T
    return homogeneous[:, :2] / homogeneous[:, 2:]


@dataclass
class Calibration:
    """`homography` maps court meters to undistorted pixels; `error` is the fit's RMS residual in px.

    A calibration made from a video also keeps how it was made, for `match`: the rough clicks, the
    refined landmarks, the lines' unit BGR contrast, image points on the lines found, and the frame
    size.
    """

    homography: np.ndarray
    lens: Lens | None = None
    error: float = 0.0
    clicks: dict[str, list[float]] = field(default_factory=dict)
    points: dict[str, list[float]] = field(default_factory=dict)
    colour: list[float] | None = None
    template: list[list[float]] = field(default_factory=list)
    size: list[int] | None = None
    # Where this gym's attack lines are painted, in court metres (`fit_painted`); positions keep the rule's ATTACK.
    attack: float = ATTACK

    def landmarks(self, names) -> np.ndarray:
        """The court metres of the landmarks `names`, as painted in this gym."""
        placed = landmarks(self.attack)
        return np.array([placed[n] for n in names], float)

    def to_image(self, points: np.ndarray) -> np.ndarray:
        pixels = apply_homography(self.homography, points)
        return distort(pixels, self.lens) if self.lens else pixels

    def to_court(self, points: np.ndarray) -> np.ndarray:
        pixels = undistort(points, self.lens) if self.lens else np.asarray(points, float).reshape(-1, 2)
        return apply_homography(np.linalg.inv(self.homography), pixels)

    def in_front(self, points: np.ndarray, y: float) -> np.ndarray:
        """Whether each image point is under the image of the line `y` meters toward the camera:
        low and in front of it. A ball in the air over the court is above it, however high, whereas
        its floor projection can land anywhere, behind the camera too."""
        xs = np.linspace(-15, 15, 301)
        line = self.to_image(np.c_[xs, np.full_like(xs, y)])
        order = np.argsort(line[:, 0])
        return np.asarray(points)[:, 1] > np.interp(np.asarray(points)[:, 0], line[order, 0], line[order, 1])

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        files.write_text(path, json.dumps({**vars(self), "homography": self.homography.tolist()}, indent=2))

    @classmethod
    def load(cls, path: Path) -> "Calibration":
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(**{**data, "homography": np.array(data["homography"])})

    def with_lens(self, size: tuple[int, int]) -> "Calibration":
        """This calibration, a `pinhole` lens given when it was fitted without one: for what needs the camera."""
        return self if self.lens else replace(self, lens=pinhole(self.homography, tuple(self.size or size)))

    def check(self, size: tuple[int, int]) -> None:
        """ValueError unless made on frames of `size` (width, height), when its size is known: on
        another copy of the video, every player lands off the court."""
        if self.size and list(self.size) != list(size):
            raise ValueError(f"The court calibration was made on {self.size[0]}x{self.size[1]} frames, the video is {size[0]}x{size[1]}: use the video it was made on")


def fit(image_points: Points, lens: Lens | None = None, ransac: bool = True, attack: float = ATTACK) -> Calibration:
    """Homography from named landmarks located in the image, RANSAC over the named points unless
    `ransac` is False (least squares, for rough clicks); the attack lines `attack` metres from the net."""
    unknown = set(image_points) - set(LANDMARKS)
    if unknown:
        raise ValueError(f"Unknown landmarks: {sorted(unknown)}")
    if len(image_points) < 4:
        raise ValueError("At least 4 landmarks are needed")
    placed = landmarks(attack)
    court = np.array([placed[name] for name in image_points])
    image = np.array(list(image_points.values()), float)
    if lens:
        image = undistort(image, lens)
    homography, _ = cv2.findHomography(court, image, cv2.RANSAC if ransac else 0, RANSAC_PX)
    if homography is None:
        raise ValueError("No homography fits the landmarks")
    error = float(np.sqrt(np.mean(np.sum((apply_homography(homography, court) - image) ** 2, axis=1))))
    return Calibration(homography, lens, error, attack=attack)


def fit_painted(image_points: Points, lens: Lens | None = None) -> Calibration:
    """`fit` by least squares, the attack lines where the points place them within PAINTED when that saves PAINTED_GAIN of
    the error (a gym's paint is not always the rule's): with the camera's lens (without, its bending passes for paint: the
    VNL clip's court, painted to the rule, read 2.93 m), two attack points and two corners at least; else at ATTACK."""
    rule = fit(image_points, lens, ransac=False)
    if not lens or sum(n.startswith("attack_") for n in image_points) < 2 or sum(n.startswith("corner_") for n in image_points) < 2:
        return rule
    best = min((fit(image_points, lens, ransac=False, attack=round(float(a), 3)) for a in np.arange(PAINTED[0], PAINTED[1] + 1e-9, 0.005)), key=lambda c: c.error)
    return best if best.error < PAINTED_GAIN * rule.error else rule


def background(video: Path, frames: int = BACKGROUND_FRAMES, tell=lambda _: None) -> np.ndarray:
    """Median of frames spread over the video: players and the ball vanish, a fixed camera's court stays. The share of
    the frames read told to `tell`."""
    cap = cv2.VideoCapture(str(video))
    stack = []
    for k, index in enumerate(np.linspace(0, cap.get(cv2.CAP_PROP_FRAME_COUNT) - 2, frames).astype(int)):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(index))
        ok, frame = cap.read()
        if ok:
            stack.append(frame)
        tell((k + 1) / frames)
    cap.release()
    if not stack:
        raise ValueError(f"Cannot read {video}")
    return np.median(np.stack(stack), axis=0).astype(np.uint8)


def contrast(image: np.ndarray) -> np.ndarray:
    """Each pixel's colour minus its neighbourhood median: thin lines of any colour stand out, the
    floor and wide shapes (glare, aprons, shadows) cancel, edges between two areas mostly too."""
    size = int(image.shape[0] / 48) | 1
    return image.astype(np.float32) - cv2.medianBlur(image, size).astype(np.float32)


def line_response(diff: np.ndarray, colour) -> np.ndarray:
    """Contrast (from `contrast`) along the lines' BGR colour, floored at 0."""
    unit = np.asarray(colour, np.float32) / np.linalg.norm(colour)
    return np.ascontiguousarray(np.maximum(diff @ unit, 0))


def trace(response: np.ndarray, path: np.ndarray, band: int) -> np.ndarray:
    """Position of the strongest `response` along the normal of `path` (N×2 image points) within
    ±band px of each point: the centroid of the run above half its peak, unbiased for any line
    width. NaN where weaker than LINE_MIN."""
    tangent = np.gradient(path, axis=0)
    normal = np.c_[-tangent[:, 1], tangent[:, 0]] / np.linalg.norm(tangent, axis=1, keepdims=True)
    offsets = np.arange(-band, band + 1, dtype=np.float32)
    xy = (path[:, None, :] + offsets[None, :, None] * normal[:, None, :]).astype(np.float32)
    profile = cv2.remap(response, xy[..., 0], xy[..., 1], cv2.INTER_LINEAR, borderValue=0)
    peak, index = profile.argmax(axis=1)[:, None], np.arange(len(offsets))
    below = profile < 0.5 * profile.max(axis=1, keepdims=True)
    right = np.where(below & (index > peak), index, len(offsets)).min(axis=1, keepdims=True)
    left = np.where(below & (index < peak), index, -1).max(axis=1, keepdims=True)
    weights = np.where((index > left) & (index < right), profile, 0)
    shift = (weights * offsets).sum(axis=1) / np.maximum(weights.sum(axis=1), 1e-6)
    found = path + shift[:, None] * normal
    found[profile.max(axis=1) < LINE_MIN] = np.nan
    return found


def fit_line(points: np.ndarray, tolerance: float, rng: np.random.Generator, expected: np.ndarray):
    """Robust straight line through points (N×2, NaN rows ignored) within MAX_ANGLE of the unit
    direction `expected`: (point, direction, inlier mask), or None."""
    valid = np.flatnonzero(~np.isnan(points[:, 0]))
    if len(valid) < 2:
        return None
    cos = np.cos(np.radians(MAX_ANGLE))
    best = np.zeros(len(points), bool)
    for _ in range(100):
        p, q = points[rng.choice(valid, 2, replace=False)]
        d = q - p
        if not d.any() or abs(d @ expected) < cos * np.linalg.norm(d):
            continue
        inliers = np.abs((points - p) @ (np.array([-d[1], d[0]]) / np.linalg.norm(d))) < tolerance
        if inliers.sum() > best.sum():
            best = inliers
    if best.sum() < 2:
        return None
    vx, vy, x0, y0 = cv2.fitLine(points[best].astype(np.float32), cv2.DIST_L2, 0, 0.01, 0.01).ravel()
    return np.array([x0, y0]), np.array([vx, vy]), best


def windows(name: str) -> list[np.ndarray]:
    """Court samples of the lines through a landmark, out to the neighbouring landmarks."""
    out = []
    for line in LINES:
        if name in line:
            i = line.index(name)
            ends = LANDMARKS[line[max(i - 1, 0)]], LANDMARKS[line[min(i + 1, len(line) - 1)]]
            out.append(np.linspace(*ends, SAMPLES))
    return out


def snap_line(response: np.ndarray, path: np.ndarray, lens: Lens | None, scale: float, rng: np.random.Generator):
    """Straight fit to the painted line near `path`, traced within the first band, then within the
    second around the first fit: (point, direction, image points on the line); the line is in
    undistorted pixels with a lens."""
    flat = (lambda p: undistort(p, lens)) if lens else (lambda p: p)
    expected = flat(path[[0, -1]])
    expected = (expected[1] - expected[0]) / np.linalg.norm(expected[1] - expected[0])
    line = None
    for band in BANDS:
        if line:
            p, d = line[:2]
            onto = p + ((flat(path) - p) @ d)[:, None] * d
            path = distort(onto, lens) if lens else onto
        image_points = trace(response, path, round(band * scale))
        traced = image_points.copy()
        ok = ~np.isnan(traced[:, 0])
        traced[ok] = flat(traced[ok])
        first = line is None
        line = fit_line(traced, INLIER_PX * scale, rng, expected)
        if line is None:
            return None
        if first:
            traced[line[2]] = np.nan
            other = fit_line(traced, INLIER_PX * scale, rng, expected)
            if other and other[2].sum() >= AMBIGUOUS * line[2].sum():
                return None
    p, d, inliers = line
    return (p, d, image_points[inliers]) if inliers.sum() >= MIN_SHARE * len(path) else None


def refine(image: np.ndarray, guesses: Points, lens: Lens | None = None, colour=None, reach: float = BANDS[0]) -> tuple[Points, np.ndarray, np.ndarray]:
    """Snap rough landmark guesses to the painted lines of `image`.

    Each line landmark becomes the intersection of straight fits to its two lines, traced within
    WINDOW px of the guess along the court lines projected through the guesses' homography and
    shifted onto the guess. The lines are told apart from the floor's other lines by their colour,
    learnt near the guesses unless given. Returns the refined landmarks (those whose two lines were
    found, within `reach` of their guess, at 720p), the lines' unit BGR contrast and the image points
    found on the lines.
    """
    scale = image.shape[0] / 720
    height, width = image.shape[:2]
    diff = contrast(image)
    rng = np.random.default_rng(0)
    calibration = fit(lined(guesses), lens, ransac=False)
    paths = {}
    for name, guess in guesses.items():
        if name in UNSNAPPED:
            continue
        shift = np.array(guess) - calibration.to_image(np.array([LANDMARKS[name]]))[0]
        two = []
        for court in windows(name):
            path = calibration.to_image(court) + shift
            path = path[np.linalg.norm(path - guess, axis=1) <= WINDOW * scale]
            two.append(path[(path[:, 0] >= 0) & (path[:, 0] < width) & (path[:, 1] >= 0) & (path[:, 1] < height)])
        if len(two) == 2 and min(map(len, two)) >= 2:
            paths[name] = two

    def support(response: np.ndarray) -> int:
        """Samples on straight lines along the expected directions."""
        total = 0
        for path in (p for two in paths.values() for p in two):
            expected = (path[-1] - path[0]) / np.linalg.norm(path[-1] - path[0])
            line = fit_line(trace(response, path, round(BANDS[0] * scale)), INLIER_PX * scale, rng, expected)
            total += line[2].sum() if line else 0
        return total

    if colour is None:
        # The floor's other lines (other sports, wood grain) also peak near the guesses: group the
        # peaks by colour and keep the colour whose lines run along the court.
        strength = np.linalg.norm(diff, axis=2)
        peaks = np.concatenate([trace(strength, p, round(BANDS[0] * scale)) for two in paths.values() for p in two])
        peaks = peaks[~np.isnan(peaks[:, 0])].astype(np.float32)
        colours = cv2.remap(diff, peaks[:, :1], peaks[:, 1:], cv2.INTER_LINEAR)[:, 0]
        units = colours / np.linalg.norm(colours, axis=1, keepdims=True)
        cv2.setRNGSeed(0)
        _, labels, _ = cv2.kmeans(units, 3, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 0.01), 3, cv2.KMEANS_PP_CENTERS)
        groups = [np.median(colours[labels.ravel() == k], axis=0) for k in range(3) if np.any(labels == k)]
        colour = max(groups, key=lambda c: support(line_response(diff, c)))
    colour = np.asarray(colour, np.float32) / np.linalg.norm(colour)
    response = line_response(diff, colour)

    refined, on_lines = {}, [np.empty((0, 2))]
    for name, two in paths.items():
        lines = [snap_line(response, path, lens, scale, rng) for path in two]
        on_lines += [line[2] for line in lines if line]
        if all(lines):
            (p, d), (q, e) = [line[:2] for line in lines]
            point = p + np.linalg.solve(np.c_[d, -e], q - p)[0] * d
            point = distort(point, lens)[0] if lens else point
            if np.linalg.norm(point - guesses[name]) <= reach * scale:
                refined[name] = (float(point[0]), float(point[1]))
    return refined, colour, np.concatenate(on_lines)


def lined(clicks: Points) -> Points:
    """`clicks` but the posts when 4 line points are left: the posts' distance from the sidelines differs by gym (POST),
    they are fitted only when the lines alone cannot be."""
    lines = {n: p for n, p in clicks.items() if not n.startswith("post_")}
    return lines if len(lines) >= 4 else clicks


def calibrate(image: np.ndarray, clicks: Points, lens: Lens | None = None, colour=None, reach: float = BANDS[0], hand: bool = False, attack: float = ATTACK) -> Calibration:
    """Refine rough clicks on `image` and fit the court: rough clicks on the snapped landmarks alone when there are 5
    (4 fit exactly, whatever their error), else by least squares on them and the other clicks (RANSAC picks bad subsets of
    ±20 px clicks); clicks placed by hand (`hand`, snapping within CLICK_REACH) by least squares on all, each snap in place of its
    click (RANSAC's absolute threshold left out landmarks a lens-less fit misses by more), the attack lines where they are
    painted (`fit_painted`); else at `attack` (a stored court's). A snap far from the fit is taken back (SNAP_WORST). The
    calibration keeps both."""
    points, colour, on_lines = refine(image, clicks, lens, colour, CLICK_REACH if hand else reach)
    clicked = lined(clicks)
    while True:
        if hand:
            calibration = fit_painted({**clicked, **points}, lens)
        else:
            calibration = fit(points, lens, attack=attack) if len(points) >= 5 else fit({**clicked, **points}, lens, ransac=False, attack=attack)
        off = {n: float(np.hypot(*(calibration.to_image(calibration.landmarks([n]))[0] - p))) for n, p in points.items()}
        if not off or max(off.values()) <= SNAP_WORST * image.shape[0] / 720:
            break
        points.pop(max(off, key=off.get))
    calibration.clicks = {n: [float(v) for v in p] for n, p in clicks.items()}
    calibration.points = {n: list(p) for n, p in points.items()}
    calibration.colour = colour.tolist()
    step = max(1, len(on_lines) // TEMPLATE)
    calibration.template = np.round(on_lines[::step], 1).tolist()
    calibration.size = [image.shape[1], image.shape[0]]
    return calibration


def match(image: np.ndarray, court: Calibration, sure: bool = False, far: bool = True) -> tuple[Calibration | None, float, bool]:
    """Find a stored court on a frame of a new video, the camera possibly nudged or placed elsewhere in the gym.

    The court's line samples turn (±ROLL°) and slide (±SEARCH px) over the frame's lines to where
    most land on a line; its landmarks, moved alike, are refined, and those that do not snap follow
    the similarity fitted on those that do. A court that does not match so is looked for as filmed from elsewhere
    (`camera_moved`) unless not `far`, more loosely when `sure` it is this gym (the owner said so). Returns the new calibration, the
    share of line samples found, and whether the court matches (MATCH_*, POSE_*).
    """
    height, width = image.shape[:2]
    if court.size != [width, height] or not court.template:
        return None, 0.0, False
    scale = height / 720
    near = cv2.dilate((line_response(contrast(image), court.colour) >= LINE_MIN).astype(np.uint8), np.ones((5, 5), np.uint8))
    steps = np.arange(-SEARCH, SEARCH + 1, 3) * scale
    shifts = np.stack(np.meshgrid(steps, steps), axis=-1).reshape(-1, 2)
    centre = np.array([width, height]) / 2
    found, turn, shift = -1.0, None, None
    # ponytail: an exhaustive grid, about 0.5 s at 720p; coarse-to-fine if the ranges grow.
    for angle in np.radians(np.arange(-ROLL, ROLL + 1)):
        rotation = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
        turned = (np.array(court.template) - centre) @ rotation.T + centre
        xy = np.round(turned[None] + shifts[:, None]).astype(int)
        inside = (xy[..., 0] >= 0) & (xy[..., 0] < width) & (xy[..., 1] >= 0) & (xy[..., 1] < height)
        share = (inside & (near[xy[..., 1].clip(0, height - 1), xy[..., 0].clip(0, width - 1)] > 0)).mean(axis=1)
        if share.max() > found:
            found, turn, shift = float(share.max()), rotation, shifts[share.argmax()]
    stored = {n: np.array(p, float) for n, p in {**court.clicks, **court.points}.items()}
    seeds = {n: tuple((p - centre) @ turn.T + centre + shift) for n, p in stored.items()}
    points, _, _ = refine(image, seeds, court.lens, court.colour)
    common = [n for n in points if n in court.points]
    if len(common) >= 2:
        moved, _ = cv2.estimateAffinePartial2D(np.float32([court.points[n] for n in common]), np.float32([points[n] for n in common]))
        if moved is not None:
            seeds = {n: tuple(moved @ [*p, 1.0]) for n, p in stored.items()}
    calibration = calibrate(image, seeds, court.lens, court.colour, MATCH_REACH, attack=court.attack)
    accepted = found >= MATCH_FOUND and len(calibration.points) >= MATCH_LANDMARKS * len(court.points) and calibration.error <= MATCH_WORSE * court.error + MATCH_ERROR * scale
    if accepted or not far:
        return calibration, found, accepted
    moved = camera_moved(image, court)
    share = on_lines(near, court, moved)
    names = [n for n in LANDMARKS if not n.startswith("post_")]
    shift = np.median(np.linalg.norm(moved.to_image(court.landmarks(names)) - court.to_image(court.landmarks(names)), axis=1))
    fits = len(moved.points) >= MATCH_LANDMARKS * len(court.points) and moved.error <= MATCH_WORSE * court.error + MATCH_ERROR * scale
    if share >= (POSE_SURE if sure else POSE_FOUND) and shift <= POSE_SHIFT * scale and fits:
        return moved, share, True
    return calibration, found, accepted


def on_lines(near: np.ndarray, court: Calibration, calibration: Calibration) -> float:
    """The share of `court`'s line samples that `calibration` puts on a line of `near` (the frame's, widened)."""
    xy = np.round(calibration.to_image(court.to_court(np.array(court.template, float)))).astype(int)
    height, width = near.shape
    inside = (xy[:, 0] >= 0) & (xy[:, 0] < width) & (xy[:, 1] >= 0) & (xy[:, 1] < height)
    return float((inside & (near[xy[:, 1].clip(0, height - 1), xy[:, 0].clip(0, width - 1)] > 0)).mean())


def camera_moved(image: np.ndarray, court: Calibration, seed: int = 0) -> Calibration:
    """`court` on `image` filmed from elsewhere in the gym: the stored camera moved and turned (POSE_*) until its line
    samples, in court metres, land closest to the frame's lines; its landmarks there refined as `calibrate` does."""
    height, width = image.shape[:2]
    lens = court.lens or pinhole(court.homography, (width, height))
    k = np.array(lens["K"], float)
    # The stored camera: its turn and place over the floor, from the homography (court z = 0).
    a = np.linalg.inv(k) @ court.homography
    a /= np.linalg.norm(a[:, 0]) * np.sign(a[2, 2] or 1)
    turn = np.c_[a[:, 0], a[:, 1], np.cross(a[:, 0], a[:, 1])]
    u, _, vt = np.linalg.svd(turn)
    turn = u @ vt
    place = -turn.T @ a[:, 2]
    floor = np.c_[court.to_court(np.array(court.template, float)), np.ones(len(court.template))]
    lines = cv2.resize((line_response(contrast(image), court.colour) >= LINE_MIN).astype(np.uint8), (round(width * 720 / height), 720), interpolation=cv2.INTER_AREA)
    distance = cv2.distanceTransform((lines == 0).astype(np.uint8), cv2.DIST_L2, 3)

    def homographies(moves: np.ndarray, fix: np.ndarray = np.eye(3)) -> np.ndarray:
        out = np.empty((len(moves), 3, 3))
        for i, (dx, dy, dz, tilt, pan, roll) in enumerate(moves):
            r = _rotation(np.radians(tilt), np.radians(pan), np.radians(roll)) @ turn
            out[i] = k @ np.c_[r[:, 0], r[:, 1], -r @ (place + (dx, dy, dz))] @ fix
        return out

    # What the rigid camera misses of the stored homography (a lens-less court's guessed focal length), kept on every move.
    fix = np.linalg.inv(homographies(np.zeros((1, 6)))[0]) @ court.homography

    def project(each: np.ndarray, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """`points` (homogeneous court metres) through `each` homography: their pixels at 720p, and whether ahead."""
        projected = np.einsum("nij,pj->npi", each, points)
        ahead = projected[..., 2] > 1e-6
        pixels = projected[..., :2] / np.where(ahead, projected[..., 2], 1)[..., None]
        pixels = distort(pixels.reshape(-1, 2), lens).reshape(len(each), -1, 2) if court.lens else pixels
        return pixels * 720 / height, ahead

    names = [n for n in LANDMARKS if not n.startswith("post_")]
    corners = np.c_[court.landmarks(names), np.ones(len(names))]
    stored = court.to_image(court.landmarks(names)) * 720 / height

    def scores(moves: np.ndarray, reach: float) -> np.ndarray:
        each = homographies(moves, fix)
        pixels, ahead = project(each, floor)
        xy = np.round(pixels).astype(int)
        inside = ahead & (xy[..., 0] >= 0) & (xy[..., 0] < distance.shape[1]) & (xy[..., 1] >= 0) & (xy[..., 1] < distance.shape[0])
        d = np.where(inside, distance[xy[..., 1].clip(0, distance.shape[0] - 1), xy[..., 0].clip(0, distance.shape[1] - 1)], reach)
        # A move taking the court further than POSE_SHIFT puts it on another court's lines: left out.
        placed, seen = project(each, corners)
        near = seen.all(axis=1) & (np.median(np.linalg.norm(placed - stored, axis=2), axis=1) <= POSE_SHIFT)
        return np.where(near, np.maximum(0, 1 - d / reach).mean(axis=1), 0.0)

    # Starting places: the stored camera, and the best turns of a grid over pan, tilt (POSE_GRID px at 720p, every
    # POSE_GRID_STEP) and roll (POSE_GRID_ROLL degrees).
    focal = k[0, 0] * 720 / height
    pans = np.degrees(np.arctan(np.arange(-POSE_GRID, POSE_GRID + 1, POSE_GRID_STEP) / focal))
    rolls = np.arange(-POSE_GRID_ROLL, POSE_GRID_ROLL + 1, POSE_GRID_ROLL / 2)
    grid = np.array([(0, 0, 0, tilt, pan, roll) for tilt in pans for pan in pans for roll in rolls], float)
    graded = np.concatenate([scores(chunk, POSE_REACH[0]) for chunk in np.array_split(grid, max(1, len(grid) // 500))])
    starts = [np.zeros(6), *grid[np.argsort(-graded)[: POSE_STARTS - 1]]]
    rng = np.random.default_rng(seed)
    best, best_score = np.zeros(6), -1.0
    # ponytail: random descent from each start, about 5 s a stored court at 4K.
    for move in starts:
        step = np.array(POSE_STEP)
        for reach in POSE_REACH:
            score = scores(move[None], reach)[0]
            for _ in range(POSE_ROUNDS):
                tries = move + rng.normal(size=(POSE_TRIES, 6)) * step
                found = scores(tries, reach)
                if found.max() > score:
                    score, move = found.max(), tries[found.argmax()]
                else:
                    step *= 0.85
            step = np.maximum(step, POSE_FINEST) * 1.5
        if score > best_score:
            best, best_score = move, score
    homography = homographies(best[None], fix)[0]
    placed = Calibration(homography / homography[2, 2], court.lens)
    seeds = {n: tuple(p) for n, p in zip(names, placed.to_image(court.landmarks(names))) if 0 <= p[0] < width and 0 <= p[1] < height}
    return calibrate(image, seeds, court.lens, court.colour, MATCH_REACH, attack=court.attack)


def _rotation(tilt: float, pan: float, roll: float) -> np.ndarray:
    """A camera's turn by `tilt` (about its x axis), `pan` (y) and `roll` (z), radians."""
    ct, st, cp, sp, cr, sr = np.cos(tilt), np.sin(tilt), np.cos(pan), np.sin(pan), np.cos(roll), np.sin(roll)
    return np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]]) @ np.array([[1, 0, 0], [0, ct, -st], [0, st, ct]]) @ np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])


def views(courts: Path) -> list[Path]:
    """The stored courts: each view of each gym (`GYM/VIDEO.json`, or `GYM.json` as stored before views), its picture
    beside it (`VIDEO.jpg`). A view renamed, moved or deleted leaves `{"moved": GYM}` (null: deleted) at its old place:
    newer than the backups' copy, it replaces it there and on the other machine (the shared files are merged newest
    first, none removed)."""
    return [p for p in sorted(courts.rglob("*.json")) if "homography" in json.loads(p.read_text(encoding="utf-8"))]


def gym_of(courts: Path, view: Path) -> str:
    return view.relative_to(courts).parts[0].removesuffix(".json")


def gyms(courts: Path) -> list[str]:
    """The gyms' names in `courts`, for a new view to join its gym's others."""
    return sorted({gym_of(courts, p) for p in views(courts)})


def gym_name(text: str) -> str:
    """A gym's name as typed, as its folder: lower case ASCII, accents dropped, the rest `_` ("Gymnase Dorat, Bègles" ->
    "gymnase_dorat_begles"): the same on every system, whatever it does with accents in file names."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", plain.lower()).strip("_")


# A gym's name as typed ("Gymnase Dorat"), beside its views: `{"name": ...}`, null once the gym moved or went (a file
# left, as the views' `{"moved"}`, for the backups and the other machine to follow).
LABEL = ".name.json"


def label(courts: Path, gym: str) -> str | None:
    """`gym`'s name as typed, None when it was never given (a gym stored before) or no longer holds."""
    try:
        found = json.loads((courts / gym / LABEL).read_text(encoding="utf-8")).get("name")
    except (OSError, ValueError, AttributeError):
        return None
    return found if isinstance(found, str) and found.strip() else None


def shown(courts: Path, gym: str) -> str:
    """`gym` as the app shows it: its name as typed, else its folder's as words ("gymnase_dorat" -> "Gymnase Dorat")."""
    return label(courts, gym) or " ".join(word[:1].upper() + word[1:] for word in gym.split("_") if word)


def name(courts: Path, gym: str, text: str | None) -> None:
    """`text` kept as `gym`'s name as typed (None: forgotten)."""
    path = courts / gym / LABEL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"name": text.strip() if text else None}, ensure_ascii=False), encoding="utf-8")


def name_new(courts: Path, gym: str, text: str) -> None:
    """`text` kept as `gym`'s name when it has no view yet: a new gym's name as first typed (one it joins keeps its own)."""
    if not any(gym_of(courts, p) == gym for p in views(courts)):
        name(courts, gym, text)


def library(courts: Path) -> list[dict]:
    """Each gym, its views (newest first) and whether one has a picture, for the app to list them; `label` its name as
    typed, None when it was never given."""
    found: dict[str, list[Path]] = {}
    for view in views(courts):
        found.setdefault(gym_of(courts, view), []).append(view)
    return [
        {"name": gym, "label": label(courts, gym), "views": len(paths), "picture": any(p.with_suffix(".jpg").exists() for p in paths)}
        for gym, paths in sorted(found.items())
    ]


def picture(courts: Path, gym: str) -> Path | None:
    """The newest picture of `gym`'s views, None when none has one."""
    shown = [p.with_suffix(".jpg") for p in views(courts) if gym_of(courts, p) == gym and p.with_suffix(".jpg").exists()]
    return max(shown, key=lambda p: p.stat().st_mtime) if shown else None


# Pixels: a view's picture, for the app to tell the gyms apart.
PICTURE_WIDTH = 640


def store(courts: Path, gym: str, video: str, calibration: Calibration, image: np.ndarray | None = None) -> Path:
    """`calibration` stored as the view of `video` in `gym`, its lines drawn on `image` beside it."""
    path = courts / gym / f"{video}.json"
    calibration.save(path)
    if image is not None:
        files.write_image(path.with_suffix(".jpg"), check_image(image, calibration, width=PICTURE_WIDTH), [cv2.IMWRITE_JPEG_QUALITY, 80])
    return path


def rename(courts: Path, gym: str, text: str) -> None:
    """`gym` named `text`: every view of it moved into `text`'s folder (`gym_name`; joined to its views when it has some:
    the two gyms merged), its old places left as `{"moved": ...}`, for the backups and the other machine to follow; the
    name kept as typed, its case and accents too (the same folder: only the name changes)."""
    to = gym_name(text)
    if not to:
        raise ValueError("gym")
    name(courts, to, text)
    if to == gym:
        return
    name(courts, gym, None)
    for view in [p for p in views(courts) if gym_of(courts, p) == gym]:
        target = courts / to / (view.name if view.parent != courts else f"{gym}.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(view.read_bytes())
        shown = view.with_suffix(".jpg")
        if shown.exists():
            target.with_suffix(".jpg").write_bytes(shown.read_bytes())
            shown.unlink()
        view.write_text(json.dumps({"moved": to}), encoding="utf-8")


def forget(courts: Path, gym: str) -> None:
    """`gym`'s views deleted: `{"moved": null}` in their place, for the backups and the other machine to follow."""
    if (courts / gym / LABEL).exists():
        name(courts, gym, None)
    for view in [p for p in views(courts) if gym_of(courts, p) == gym]:
        view.write_text(json.dumps({"moved": None}), encoding="utf-8")
        view.with_suffix(".jpg").unlink(missing_ok=True)


def find(image: np.ndarray, courts: Path, say=lambda _: None, gym: str | None = None, missed: list | None = None) -> tuple[str, Calibration, bool] | None:
    """The stored court in `courts` that `image` matches best (`identify`): its gym, its calibration on `image`, and
    whether the camera stood elsewhere; None when none does. `gym`: only its views, looked for more loosely (the owner
    said it was filmed there). `missed` gets the views that did not match (`identify`), their name a gym's."""
    library = {p.relative_to(courts).with_suffix("").as_posix(): Calibration.load(p) for p in views(courts) if gym is None or gym_of(courts, p) == gym}
    near: list = []
    found = identify(image, library, say, sure=gym is not None, missed=near)
    if missed is not None:
        missed.extend((share, gym_of(courts, courts / f"{name}.json"), calibration) for share, name, calibration in near)
    return (gym_of(courts, courts / f"{found[0]}.json"), found[1], found[2]) if found else None


def identify(image: np.ndarray, library: dict[str, Calibration], say=lambda _: None, sure: bool = False, missed: list | None = None) -> tuple[str, Calibration, bool] | None:
    """The court of `library` that `image` matches best (`match`), its calibration on `image` and whether the camera stood
    elsewhere, None when none does: each one's score told to `say`. The camera nudged first, on every court; filmed from
    elsewhere only when none matches so (the slower search). `sure`: the library is the image's gym's views (`match`).
    `missed` gets each court not matched with the camera nudged: (its share of line samples found, its name, its calibration)."""
    for far in (False, True):
        best, best_found = None, 0.0
        for name, court in library.items():
            calibration, found, accepted = match(image, court, sure, far)
            if calibration is None:
                if not far:
                    say(f"{name}: other frame size")
                continue
            say(
                f"{name}{' (camera moved)' if far else ''}: line samples on lines {found:.0%}, {len(calibration.points)} landmarks snapped "
                f"({len(court.points)} when calibrated), RMS {calibration.error:.1f} px -> {'match' if accepted else 'no match'}"
            )
            if accepted and found > best_found:
                best, best_found = (name, calibration, far), found
            elif not accepted and not far and missed is not None:
                missed.append((found, name, calibration))
        if best:
            return best
    return None


def placed(calibration: Calibration, size: tuple[int, int] | None = None) -> dict[str, list[float] | None]:
    """Where `calibration` puts each landmark, None outside the frame of `size` (width, height): the points a placement by
    hand starts from, for the owner to move only the wrong ones. The posts where they were clicked, else None: their
    distance from the sidelines differs by gym (POST)."""
    names = [n for n in LANDMARKS if not n.startswith("post_")]
    found = dict(zip(names, calibration.to_image(calibration.landmarks(names)).tolist()))
    found.update({n: calibration.clicks.get(n) for n in LANDMARKS if n.startswith("post_")})
    inside = lambda p: p is not None and np.all(np.isfinite(p)) and (size is None or (0 <= p[0] < size[0] and 0 <= p[1] < size[1]))
    return {n: [round(float(p[0]), 1), round(float(p[1]), 1)] if inside(p) else None for n, p in found.items()}


def overlay(image: np.ndarray, calibration: Calibration) -> np.ndarray:
    """`image` with the court's lines as `calibration` sees them, to check it by eye."""
    out = image.copy()
    for line in LINES:
        for a, b in zip(line, line[1:]):
            path = calibration.to_image(np.linspace(*calibration.landmarks([a, b]), 40))
            cv2.polylines(out, [path.astype(np.int32)], False, (0, 255, 255), max(1, image.shape[0] // 1080), cv2.LINE_AA)
    return out


# How far a court line out of the picture is still drawn, beside it on a grey margin: a fraction of its width.
OUTSIDE = 0.2


# Pixels at 720p: a click placed by hand the drawn court misses by more is ringed in red on the check picture, a line to where
# the court puts it (a good one: 1-2 px; Bègles' attack lines fitted at 3 m, 7).
MISSED_PX = 3.0


def check_image(image: np.ndarray, calibration: Calibration, width: int = 1280, clicks: Points | None = None) -> np.ndarray:
    """`overlay` on a copy `width` pixels wide, its lines thick enough to see there; a line leaving the picture goes on
    in red over a grey margin around it, as far as OUTSIDE. Of `clicks` (placed by hand), those the lines miss by MISSED_PX
    are ringed in red: what to place again, rather than lines that seem moved."""
    scale = width / image.shape[1]
    shrunk = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    h, w = shrunk.shape[:2]
    paths = [calibration.to_image(np.linspace(*calibration.landmarks([a, b]), 40)) * scale for line in LINES for a, b in zip(line, line[1:])]
    every = np.concatenate(paths)
    reach = int(OUTSIDE * w)
    pad = [int(np.clip(v, 0, reach)) for v in (-every[:, 1].min(), every[:, 1].max() - h, -every[:, 0].min(), every[:, 0].max() - w)]
    pad = [p + 12 if p else 0 for p in pad]
    out = cv2.copyMakeBorder(shrunk, *pad, cv2.BORDER_CONSTANT, value=(90, 90, 90))
    origin = np.array([pad[2], pad[0]])
    for path in paths:
        seen = (path[:, 0] >= 0) & (path[:, 0] <= w) & (path[:, 1] >= 0) & (path[:, 1] <= h)
        for (p, q), a, b in zip(zip(path, path[1:]), seen, seen[1:]):
            colour = (0, 255, 255) if a and b else (60, 60, 255)
            cv2.line(out, tuple((p + origin).astype(int)), tuple((q + origin).astype(int)), colour, 2 if a and b else 3, cv2.LINE_AA)
    lined = [n for n in clicks or {} if not n.startswith("post")]
    for name, back in zip(lined, calibration.to_image(calibration.landmarks(lined)) if lined else []):
        click = np.asarray(calibration.points.get(name) or clicks[name], float)
        if np.hypot(*(back - click)) * 720 / image.shape[0] > MISSED_PX:
            at, to = tuple((click * scale + origin).astype(int)), tuple((back * scale + origin).astype(int))
            cv2.line(out, at, to, (60, 60, 255), 2, cv2.LINE_AA)
            cv2.circle(out, at, 9, (60, 60, 255), 2, cv2.LINE_AA)
    return out


class Clicks:
    """Landmarks named one by one: a click places the current one, skip and undo move along."""

    def __init__(self, names: list[str] = list(LANDMARKS)):
        self.names, self.points, self.index = names, {}, 0

    @property
    def current(self) -> str | None:
        return self.names[self.index] if self.index < len(self.names) else None

    def click(self, x: float, y: float) -> None:
        if self.current:
            self.points[self.current] = (x, y)
            self.index += 1

    def skip(self) -> None:
        self.index = min(self.index + 1, len(self.names))

    def undo(self) -> None:
        if self.index:
            self.index -= 1
            self.points.pop(self.names[self.index], None)


def magnifier(image: np.ndarray, center: tuple[float, float], radius: int = 25, zoom: int = 5) -> np.ndarray:
    """Zoomed view of `image` around `center`, with a cross through the center pixel."""
    height, width = image.shape[:2]
    x, y = min(max(round(center[0]), 0), width - 1), min(max(round(center[1]), 0), height - 1)
    padded = cv2.copyMakeBorder(image, radius, radius, radius, radius, cv2.BORDER_CONSTANT)
    patch = padded[y : y + 2 * radius + 1, x : x + 2 * radius + 1]
    inset = cv2.resize(patch, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_NEAREST)
    middle = radius * zoom + zoom // 2
    cv2.line(inset, (middle, 0), (middle, inset.shape[0]), (0, 0, 255), 1)
    cv2.line(inset, (0, middle), (inset.shape[1], middle), (0, 0, 255), 1)
    return inset


def draw_clicks(image: np.ndarray, clicks: Clicks, scale: float) -> np.ndarray:
    """The frame with the placed landmarks, the one to click and where it is on a court sketch."""
    out = image.copy()
    font = cv2.FONT_HERSHEY_SIMPLEX
    for name, (x, y) in clicks.points.items():
        p = round(x * scale), round(y * scale)
        cv2.drawMarker(out, p, (0, 255, 0), cv2.MARKER_CROSS, 14, 1)
        cv2.putText(out, name, (p[0] + 6, p[1] - 6), font, 0.4, (0, 255, 0), 1)

    def sketch(x: float, y: float) -> tuple[int, int]:
        return round(20 + (x + 10.5) * 10), round(40 + (y + 6) * 10)

    cv2.rectangle(out, (10, 30), (240, 170), (0, 0, 0), -1)
    for line in LINES:
        cv2.line(out, sketch(*LANDMARKS[line[0]]), sketch(*LANDMARKS[line[-1]]), (255, 255, 255), 1)
    cv2.line(out, sketch(*LANDMARKS["post_far"]), sketch(*LANDMARKS["post_near"]), (128, 128, 128), 1)
    if clicks.current:
        cv2.circle(out, sketch(*LANDMARKS[clicks.current]), 5, (0, 0, 255), -1)
        text = f"click {clicks.current}   s: skip (hidden)   u: undo   Enter: save"
    else:
        text = "all named   u: undo   Enter: save"
    cv2.putText(out, text, (10, 20), font, 0.55, (0, 0, 255), 2)
    return out


def click_landmarks(image: np.ndarray) -> Points:
    """Let the user click the landmarks in a window with a cross cursor and a zoomed view following
    it, cut from the full-resolution frame; Enter, q or Esc ends.

    Tk rather than an OpenCV window: OpenCV's macOS window cannot change the cursor and reports
    clicks offset from the arrow's tip.
    """
    import tkinter

    root = tkinter.Tk()
    root.title("court")
    height, width = image.shape[:2]
    scale = min(1.0, (root.winfo_screenwidth() - 100) / width, (root.winfo_screenheight() - 150) / height)
    shown = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    canvas = tkinter.Canvas(root, width=shown.shape[1], height=shown.shape[0], cursor="crosshair", highlightthickness=0)
    canvas.pack()
    frame_item = canvas.create_image(0, 0, anchor="nw")
    zoom_item = canvas.create_image(0, 0, anchor="nw")
    # Tk only shows the images Python still references.
    photos: dict[int, tkinter.PhotoImage] = {}
    clicks = Clicks()

    def show(item: int, array: np.ndarray) -> None:
        png = cv2.imencode(".png", array, [cv2.IMWRITE_PNG_COMPRESSION, 0])[1]
        photos[item] = tkinter.PhotoImage(data=base64.b64encode(png.tobytes()).decode())
        canvas.itemconfigure(item, image=photos[item])

    def redraw() -> None:
        show(frame_item, draw_clicks(shown, clicks, scale))

    def on_motion(event: tkinter.Event) -> None:
        inset = magnifier(image, (event.x / scale, event.y / scale))
        size = inset.shape[0]
        # Beside the cursor, flipped near the right and bottom edges so it never hides the target.
        x = event.x + 30 if event.x + 30 + size < shown.shape[1] else event.x - 30 - size
        y = event.y + 30 if event.y + 30 + size < shown.shape[0] else event.y - 30 - size
        canvas.coords(zoom_item, x, y)
        show(zoom_item, inset)

    def on_click(event: tkinter.Event) -> None:
        clicks.click(event.x / scale, event.y / scale)
        redraw()

    def on_key(action) -> None:
        action()
        redraw()

    canvas.bind("<Motion>", on_motion)
    canvas.bind("<Button-1>", on_click)
    root.bind("s", lambda _: on_key(clicks.skip))
    root.bind("u", lambda _: on_key(clicks.undo))
    for key in ("<Return>", "<Escape>", "q"):
        root.bind(key, lambda _: root.destroy())
    redraw()
    root.mainloop()
    return clicks.points


def read_frame(video: Path, index: int) -> np.ndarray:
    frame = decode.frame_at(video, index)
    if frame is None:
        raise ValueError(f"Cannot read frame {index} of {video}")
    return frame


def draw_grid(frame: np.ndarray, origin: tuple[int, int] = (0, 0), scale: int = 1, step: int = 50) -> np.ndarray:
    """Enlarge `frame` and draw pixel lines every `step` source pixels, labelled in source pixels."""
    out = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    height, width = frame.shape[:2]
    for x in range(-origin[0] % step, width, step):
        cv2.line(out, (x * scale, 0), (x * scale, height * scale), (0, 255, 255), 1)
        cv2.putText(out, str(x + origin[0]), (x * scale + 2, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 255), 1)
    for y in range(-origin[1] % step, height, step):
        cv2.line(out, (0, y * scale), (width * scale, y * scale), (0, 255, 255), 1)
        cv2.putText(out, str(y + origin[1]), (2, y * scale - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 255), 1)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Calibrate the court of a fixed-camera video.")
    sub = parser.add_subparsers(dest="command", required=True)
    click_parser = sub.add_parser("click", help="Click rough landmark positions on the video's median frame")
    click_parser.add_argument("video", type=Path)
    click_parser.add_argument("--out", type=Path, help="Defaults to outputs/court/VIDEO_clicks.json")
    fit_parser = sub.add_parser("fit", help="Refine the clicks on the video, fit and store the court")
    fit_parser.add_argument("clicks", type=Path)
    fit_parser.add_argument("video", type=Path)
    fit_parser.add_argument("--lens", type=Path)
    fit_parser.add_argument("--court", help="The gym's name in the court library: this video's view joins its others (defaults to the video's name)")
    fit_parser.add_argument("--courts", type=Path, default=COURTS)
    fit_parser.add_argument("--out", type=Path, help="Instead of the court library, or beside it with --court; its lines drawn on a .jpg beside it")
    fit_parser.add_argument("--background", type=Path, help="The median frame `auto --background` saved, instead of reading the video again")
    auto_parser = sub.add_parser("auto", help="Calibrate a video from the stored courts")
    auto_parser.add_argument("video", type=Path)
    auto_parser.add_argument("--courts", type=Path, default=COURTS)
    auto_parser.add_argument("--out", type=Path, help="Defaults to outputs/court/VIDEO.json")
    auto_parser.add_argument("--background", type=Path, help="Where to save the median frame, for `fit` should no court match")
    auto_parser.add_argument("--gym", help="Only this gym's views, looked for more loosely: the video was filmed there")
    grid_parser = sub.add_parser("grid", help="Write a frame with a labelled pixel grid")
    grid_parser.add_argument("video", type=Path)
    grid_parser.add_argument("--frame", type=int, default=0)
    grid_parser.add_argument("--crop", help="X,Y,W,H in pixels, with a finer grid")
    grid_parser.add_argument("--scale", type=int, default=1, help="Enlargement factor")
    grid_parser.add_argument("--out", type=Path, default=Path("outputs/court"))
    args = parser.parse_args()

    if args.command == "click":
        points = click_landmarks(background(args.video))
        out = args.out or Path("outputs/court") / f"{args.video.stem}_clicks.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(points, indent=2), encoding="utf-8")
        print(f"{len(points)} landmarks -> {out}")
    elif args.command == "fit":
        clicks = {n: tuple(p) for n, p in json.loads(args.clicks.read_text(encoding="utf-8")).items()}
        lens = json.loads(args.lens.read_text(encoding="utf-8")) if args.lens else None
        image = files.read_image(args.background) if args.background and args.background.exists() else background(args.video)
        if lens and lens.get("size") and list(lens["size"]) != [image.shape[1], image.shape[0]]:
            print(f"The lens was calibrated on {lens['size'][0]}x{lens['size'][1]} frames, the video is {image.shape[1]}x{image.shape[0]}: fitted without it")
            lens = None
        calibration = calibrate(image, clicks, lens, hand=True)
        reprojected = calibration.to_image(calibration.landmarks(clicks))
        print(f"{'landmark':20} {'snapped':>7} {'residual':>8}")
        for (name, click), back in zip(clicks.items(), reprojected):
            point = calibration.points.get(name)
            moved = f"{np.hypot(*np.subtract(point, click)):5.1f}px" if point else "   kept"
            print(f"{name:20} {moved} {np.hypot(*(back - (point or click))):8.1f}")
        painted = f", attack lines painted at {calibration.attack:.2f} m" if calibration.attack != ATTACK else ""
        print(f"{len(calibration.points)}/{len(clicks)} snapped to the lines, RMS {calibration.error:.1f} px{painted}")
        if args.court or not args.out:
            print(store(args.courts, args.court or args.video.stem, args.video.stem, calibration, image))
        if args.out:
            calibration.save(args.out)
            print(args.out)
        if args.out:
            files.write_image(args.out.with_suffix(".jpg"), check_image(image, calibration, clicks=clicks))
    elif args.command == "auto":
        image = background(args.video)
        if args.background:
            args.background.parent.mkdir(parents=True, exist_ok=True)
            files.write_image(args.background, image)
        out = args.out or Path("outputs/court") / f"{args.video.stem}.json"
        missed: list = []
        found = find(image, args.courts, print, args.gym, missed)
        # The nearest miss, for a placement by hand to start from (`placed`): its gym and its points.
        guess = out.with_name(f"{out.stem}_guess.json")
        if found is None:
            if missed:
                _, gym, near = max(missed, key=lambda m: m[0])
                guess.parent.mkdir(parents=True, exist_ok=True)
                guess.write_text(json.dumps({"gym": gym, "clicks": placed(near, (image.shape[1], image.shape[0]))}), encoding="utf-8")
            raise SystemExit(f"No stored court {'of ' + args.gym + ' ' if args.gym else ''}matches {args.video}: run `click` then `fit`.")
        guess.unlink(missing_ok=True)
        gym, best, far = found
        best.save(out)
        # Its gym, and whether the camera stood elsewhere: such a view joins the gym's once the owner runs the analysis on it.
        out.with_name(f"{out.stem}_gym.json").write_text(json.dumps({"gym": gym, "new": far}), encoding="utf-8")
        check = out.with_suffix(".jpg")
        files.write_image(check, check_image(image, best))
        print(f"{out}\nCheck the lines on {check}")
    else:
        frame = read_frame(args.video, args.frame)
        origin, step = (0, 0), 50
        if args.crop:
            x, y, w, h = map(int, args.crop.split(","))
            frame, origin, step = frame[y : y + h, x : x + w], (x, y), 10
        args.out.mkdir(parents=True, exist_ok=True)
        suffix = f"_{args.crop.replace(',', '_')}" if args.crop else ""
        path = args.out / f"{args.video.stem}_{args.frame}{suffix}_grid.png"
        files.write_image(path, draw_grid(frame, origin, args.scale, step))
        print(path)


if __name__ == "__main__":
    main()
