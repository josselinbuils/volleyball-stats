"""The heads to blur in the clips shared on social networks (docs/social.md): every person's whole head with a margin, found
on the 4K video around a film frame's view by the pose model (its face and shoulder keypoints, else the top of the person's
box) and by a face detector, left clear only for a person whose box is that of a club player who agreed (`kept`). Pixelated then blurred,
with a soft edge: nothing a sharpening gives back. Measured by benchmarks/faces.
"""

import math
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path

import cv2
import numpy as np

from volleyball_stats import files, tools, updates
from volleyball_stats.actions import POSE_MODEL

# The second detector, on faces only (YuNet, MIT, OpenCV's zoo): heads the pose model missed, and the check of a clip made.
FACES = Path("models/face_detection_yunet_2023mar.onnx")
FACES_URL = "https://github.com/opencv/opencv_zoo/raw/f12e12798e8314f7c074a6656816c048dcc95b7a/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
FACES_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"

# Found on the video around the film frame's view, not on the film frame: a margin on each side holds the people its edge
# cuts, a scale above the film's the far heads (benchmarks/faces: 25% of the heads from 12 px missed on the film frame, 6%
# so).
PAD = 0.1
SCALE = 1.5
# Low: a head blurred for nothing costs a patch of blur, one missed a person shown.
PERSON_CONF = 0.1
KEYPOINT_CONF = 0.3
FACE_CONF = 0.6
FACE_SCALE = 0.5
# A face found alone is dropped when it is a person's body read as a face (red shorts, a jersey's number, in a replay's zoom):
# on a box below its top BODY share and ON_BODY of its head's width at least, or wider than FACE_MAX of the tallest person.
BODY = 0.35
ON_BODY = 0.6
FACE_MAX = 0.35
# Around the head found, its share of the head's width on each side; a head is this much taller than wide.
MARGIN = 0.4
TALL = 1.25
# The soft edge, outside the margin, as a share of the head's width.
FEATHER = 0.15
# A detected person is a kept one when their boxes overlap this much, the best of the detections.
KEEP_IOU = 0.6
# A head missed is held where it was last seen this many frames (0.2 s at 50 fps), its width grown by this share of it a
# frame: a person moving keeps their face in it, never a blur swallowing the frame (it compounded at first: 3x in 0.2 s).
HOLD = 10
HOLD_GROWTH = 0.06


@dataclass(frozen=True)
class Head:
    """A head's centre and its width (`w`) and height (`h`) before the margin, with the box of the person it is on
    (None when the face detector alone found it)."""

    x: float
    y: float
    w: float
    h: float
    box: tuple[float, float, float, float] | None = None

    def axes(self) -> tuple[float, float]:
        """The blurred ellipse's half axes."""
        return self.w * (0.5 + MARGIN), self.h * (0.5 + MARGIN)

    def holds(self, x: float, y: float) -> bool:
        a, b = self.axes()
        return ((x - self.x) / a) ** 2 + ((y - self.y) / b) ** 2 <= 1


def head_of(box: np.ndarray, keypoints: np.ndarray) -> Head:
    """The head of a person by their box (x1, y1, x2, y2) and their 17 COCO keypoints (x, y, conf): the biggest of what each
    part says of its width (a head blurred too wide costs nothing), centred on the face keypoints, else above the shoulders,
    else at the box's top."""
    x1, y1, x2, y2 = (float(v) for v in box)
    seen = keypoints[:, 2] >= KEYPOINT_CONF
    face = keypoints[:5][seen[:5], :2]
    sizes = [0.14 * (y2 - y1)]
    shoulders = seen[5] and seen[6]
    if shoulders:
        sizes.append(0.75 * float(np.hypot(*(keypoints[5, :2] - keypoints[6, :2]))))
    if len(face) >= 2:
        sizes.append(1.3 * float(np.max(np.hypot(*(face[:, None] - face[None]).transpose(2, 0, 1)))))
    # Never wider than the person: a box cut by the frame's edge says less of the head than its height.
    w = min(max(sizes), x2 - x1) if x2 > x1 else max(sizes)
    if len(face):
        x, y = float(face[:, 0].mean()), float(face[:, 1].mean()) - 0.15 * w
    elif shoulders:
        x, y = float(keypoints[5:7, 0].mean()), float(keypoints[5:7, 1].mean()) - 0.9 * w
    else:
        x, y = (x1 + x2) / 2, y1 + 0.6 * w
    return Head(x, y, w, TALL * w, (x1, y1, x2, y2))


def head_of_face(face: np.ndarray) -> Head:
    """The head around a face YuNet found (x, y, w, h, …): the face is its lower part."""
    x, y, w, h = (float(v) for v in face[:4])
    size = 1.25 * max(w, h / 1.2)
    return Head(x + w / 2, y + h / 2 - 0.12 * h, size, TALL * size)


def face_detector():
    """YuNet, downloaded the first time (Diagnostics fetches it with the other models)."""

    def download(to: Path) -> None:
        with urllib.request.urlopen(FACES_URL, context=updates.tls(), timeout=60) as response:
            files.write_bytes(to, response.read())

    files.fetched(FACES, FACES_SHA256, download)
    return cv2.FaceDetectorYN.create(str(FACES), "", (320, 320), FACE_CONF, 0.3, 5000)


def faces_in(detector, frame: np.ndarray) -> np.ndarray:
    """The faces YuNet sees in a BGR frame, one row each (x, y, w, h, landmarks, score)."""
    detector.setInputSize((frame.shape[1], frame.shape[0]))
    _, found = detector.detect(frame)
    return found if found is not None else np.zeros((0, 15), np.float32)


class Finder:
    """The heads in frames: the pose model's people, and the faces none of them holds."""

    def __init__(self, device: str | None = None):
        from volleyball_stats.ball import default_device

        self.pose = tools.yolo()(str(POSE_MODEL))
        self.device = device or default_device()
        self.faces = face_detector()

    def find_in_view(self, source: np.ndarray, m: np.ndarray, size: tuple[int, int]) -> list[Head]:
        """The heads of the film frame of `size` (width, height) that the affine `m` (2x3) takes from the video frame
        `source`, in the film frame's pixels."""
        k = SCALE
        ox, oy = PAD * size[0], PAD * size[1]
        big = (round((size[0] + 2 * ox) * k), round((size[1] + 2 * oy) * k))
        around = k * m
        around[:, 2] += (k * ox, k * oy)
        zoom = float(np.hypot(*around[:, 0]))
        frame = cv2.warpAffine(source, around, big, flags=cv2.INTER_AREA if zoom < 1 else cv2.INTER_LINEAR)
        heads = self.find([frame], -(-max(big) // 32) * 32)[0]
        return [Head(h.x / k - ox, h.y / k - oy, h.w / k, h.h / k, h.box and (h.box[0] / k - ox, h.box[1] / k - oy, h.box[2] / k - ox, h.box[3] / k - oy)) for h in heads]

    def find(self, frames: list[np.ndarray], imgsz: int = 1280) -> list[list[Head]]:
        out = []
        # ponytail: half precision only on CUDA (15 ms less a frame on the 5080, same heads); untried on MPS.
        for frame, result in zip(frames, self.pose.predict(frames, imgsz=imgsz, conf=PERSON_CONF, classes=[0], device=self.device, half=self.device == "cuda", verbose=False)):
            boxes = result.boxes.xyxy.cpu().numpy()
            points = result.keypoints.data.cpu().numpy() if result.keypoints is not None else np.zeros((len(boxes), 17, 3))
            heads = [head_of(b, k) for b, k in zip(boxes, points)]
            small = cv2.resize(frame, None, fx=FACE_SCALE, fy=FACE_SCALE, interpolation=cv2.INTER_AREA) if FACE_SCALE != 1 else frame
            for face in faces_in(self.faces, small):
                head = head_of_face(np.concatenate([face[:4] / FACE_SCALE, face[4:]]))
                if not any(h.holds(head.x, head.y) for h in heads) and not on_body(head, heads):
                    heads.append(head)
            out.append(heads)
        return out


def on_body(face: Head, heads: list[Head]) -> bool:
    """Whether a face found alone is a person's body: on a box below its head, as wide as that head or near, or wider than
    a head of the tallest person can be."""
    people = [h for h in heads if h.box]
    if people and face.w > FACE_MAX * max(h.box[3] - h.box[1] for h in people):
        return True
    for h in people:
        x1, y1, x2, y2 = h.box
        if x1 <= face.x <= x2 and y1 + BODY * (y2 - y1) <= face.y <= y2 and face.w >= ON_BODY * h.w:
            return True
    return False


def iou(a, b) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)


def kept(heads: list[Head], keep: list[tuple[float, float, float, float]]) -> list[Head]:
    """The heads to blur: all but those of the people whose box best overlaps one of `keep` (the club's players who agreed, in
    the frame), by KEEP_IOU at least; a face found alone is always blurred."""
    spared = set()
    for box in keep:
        scores = [iou(h.box, box) if h.box else 0.0 for h in heads]
        if scores and max(scores) >= KEEP_IOU:
            spared.add(int(np.argmax(scores)))
    return [h for k, h in enumerate(heads) if k not in spared]


class Held:
    """Heads kept HOLD frames after they were last found, growing: a detection missed on a frame or two blurs nothing less."""

    def __init__(self, frames: int = HOLD):
        self.frames = frames
        self.last: list[tuple[Head, int]] = []

    def __call__(self, heads: list[Head]) -> list[Head]:
        carried = []
        for head, age in self.last:
            if age < self.frames and not any(math.hypot(h.x - head.x, h.y - head.y) < head.w for h in heads):
                carried.append((head, age + 1))
        self.last = [(h, 0) for h in heads] + carried
        grown = [replace(h, w=h.w * (1 + HOLD_GROWTH * age), h=h.h * (1 + HOLD_GROWTH * age)) for h, age in carried]
        return heads + grown


def covered(shape: tuple[int, ...], heads: list[Head]) -> np.ndarray:
    """Where the blur hides the picture whole: each head's ellipse with its margin."""
    mask = np.zeros(shape[:2], np.uint8)
    for h in heads:
        a, b = h.axes()
        cv2.ellipse(mask, (round(h.x), round(h.y)), (max(1, round(a)), max(1, round(b))), 0, 0, 360, 1, -1)
    return mask.astype(bool)


def blurred(frame: np.ndarray, heads: list[Head]) -> np.ndarray:
    """`frame` with each head pixelated into about five blocks across, blurred, its edge faded out beyond the margin."""
    out = frame.copy()
    rows, cols = frame.shape[:2]
    for h in heads:
        a, b = h.axes()
        f = max(1.0, FEATHER * h.w)
        x0, x1 = max(0, int(h.x - a - 2 * f)), min(cols, int(math.ceil(h.x + a + 2 * f)))
        y0, y1 = max(0, int(h.y - b - 2 * f)), min(rows, int(math.ceil(h.y + b + 2 * f)))
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        roi = out[y0:y1, x0:x1]
        block = max(2, round(h.w / 5))
        small = cv2.resize(roi, (max(1, (x1 - x0) // block), max(1, (y1 - y0) // block)), interpolation=cv2.INTER_AREA)
        hidden = cv2.GaussianBlur(cv2.resize(small, (x1 - x0, y1 - y0), interpolation=cv2.INTER_NEAREST), (0, 0), 0.8 * block)
        mask = np.zeros((y1 - y0, x1 - x0), np.float32)
        cv2.ellipse(mask, (round(h.x - x0), round(h.y - y0)), (round(a + f), round(b + f)), 0, 0, 360, 1.0, -1)
        mask = cv2.GaussianBlur(mask, (0, 0), f / 2.5)[..., None]
        out[y0:y1, x0:x1] = (roi * (1 - mask) + hidden * mask).astype(np.uint8)
    return out
