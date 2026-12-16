"""Ball detection: tiled (SAHI-style) inference on the existing model + a
ball track that links detections over time and fills short gaps.

The broadcast ball is a few pixels wide, so the full-frame pass of a COCO
detector rarely fires. ``TiledBallDetector`` runs the SAME model on
overlapping, enlarged tiles (slicing-aided inference, implemented here
without the ``sahi`` package) and merges the results with NMS.

Low-confidence tile detections include heads, boots and line crossings, so
``BallTrack`` keeps a candidate only when it belongs to a temporally
consistent tracklet (or is confident on its own), picks one ball per frame,
and linearly fills gaps of at most ``max_gap_seconds`` inside a tracklet.
Every ball position carries its provenance: ``detected_full_frame``,
``detected_tiled`` or ``interpolated``. Nothing is extrapolated beyond the
last detection.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from .config import COCOClasses
from .detector import Detection

SOURCE_FULL = "detected_full_frame"
SOURCE_TILED = "detected_tiled"
SOURCE_INTERP = "interpolated"


@dataclass
class BallCandidate:
    frame: int
    timestamp: float
    bbox: Tuple[float, float, float, float]
    confidence: float
    source: str

    @property
    def center(self) -> Tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)


def _nms(boxes: np.ndarray, scores: np.ndarray, iou: float = 0.3) -> List[int]:
    if len(boxes) == 0:
        return []
    idx = cv2.dnn.NMSBoxes([[float(b[0]), float(b[1]), float(b[2] - b[0]), float(b[3] - b[1])] for b in boxes],
                           [float(s) for s in scores], 0.0, iou)
    return [int(i) for i in np.array(idx).ravel()]


def grass_around(frame: np.ndarray, bbox: Sequence[float], min_fraction: float = 0.25) -> bool:
    """True if the neighbourhood of the box is mostly grass (rejects crowd,
    ad boards and on-screen graphics). A ball high in the air against the
    stands is rejected too; that is a known limitation."""
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = bbox
    r = max(8.0, 3.0 * max(x2 - x1, y2 - y1))
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    a, b = int(max(0, cx - r)), int(min(w, cx + r))
    c, d = int(max(0, cy - r)), int(min(h, cy + r))
    patch = frame[c:d, a:b]
    if patch.size == 0:
        return False
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    green = cv2.inRange(hsv, (30, 40, 30), (90, 255, 255))
    return float(np.count_nonzero(green)) / green.size >= min_fraction


class TiledBallDetector:
    """Slicing-aided ball detection with the pipeline's own model."""

    def __init__(self, model, *, device: str = "cpu", conf: float = 0.15, cols: int = 3, rows: int = 2,
                 overlap: float = 0.3, imgsz: int = 640):
        self.model = model
        self.device = device
        self.conf = conf
        self.cols, self.rows = cols, rows
        self.overlap = overlap
        self.imgsz = imgsz

    def tiles(self, w: int, h: int) -> List[Tuple[int, int, int, int]]:
        tw = min(w, int(round(w / self.cols * (1 + self.overlap))))
        th = min(h, int(round(h / self.rows * (1 + self.overlap))))
        xs = np.linspace(0, w - tw, self.cols).astype(int) if self.cols > 1 else [0]
        ys = np.linspace(0, h - th, self.rows).astype(int) if self.rows > 1 else [0]
        return [(int(x), int(y), tw, th) for y in ys for x in xs]

    def detect(self, frame: np.ndarray) -> List[Tuple[Tuple[float, float, float, float], float]]:
        h, w = frame.shape[:2]
        tiles = self.tiles(w, h)
        crops = [frame[y:y + th, x:x + tw] for x, y, tw, th in tiles]
        results = self.model.predict(crops, conf=self.conf, classes=[COCOClasses.SPORTS_BALL],
                                     imgsz=self.imgsz, device=self.device, verbose=False)
        boxes, scores = [], []
        for (x, y, _, _), r in zip(tiles, results):
            if r.boxes is None:
                continue
            for b in r.boxes:
                x1, y1, x2, y2 = b.xyxy[0].tolist()
                boxes.append([x1 + x, y1 + y, x2 + x, y2 + y])
                scores.append(float(b.conf[0]))
        if not boxes:
            return []
        boxes_a, scores_a = np.array(boxes), np.array(scores)
        keep = _nms(boxes_a, scores_a)
        return [(tuple(float(v) for v in boxes_a[i]), float(scores_a[i])) for i in keep]


@dataclass
class _Tracklet:
    points: List[BallCandidate] = field(default_factory=list)

    @property
    def last(self) -> BallCandidate:
        return self.points[-1]

    def predict(self, frame: int) -> Tuple[float, float]:
        p = self.last.center
        if len(self.points) >= 2:
            q = self.points[-2]
            dt = max(1, self.last.frame - q.frame)
            vx = (p[0] - q.center[0]) / dt
            vy = (p[1] - q.center[1]) / dt
            k = frame - self.last.frame
            return (p[0] + vx * k, p[1] + vy * k)
        return p

    @property
    def score(self) -> float:
        return sum(c.confidence for c in self.points)


class BallTrack:
    """Choose one ball per frame from candidates and fill short gaps.

    ``max_step_frac``: largest ball displacement per frame as a fraction of
    the frame width (a 35 m/s shot on a wide view is ~2% per frame at 25 fps).
    """

    def __init__(self, frame_width: int, *, max_gap_frames: int = 12, max_step_frac: float = 0.05,
                 min_tracklet: int = 3, solo_confidence: float = 0.5):
        self.w = frame_width
        self.max_gap = max_gap_frames
        self.step = max_step_frac * frame_width
        self.min_tracklet = min_tracklet
        self.solo = solo_confidence
        self._active: List[_Tracklet] = []
        self._done: List[_Tracklet] = []

    def add_frame(self, frame: int, candidates: List[BallCandidate]) -> None:
        # Retire tracklets that cannot be continued any more.
        still = []
        for t in self._active:
            (still if frame - t.last.frame <= self.max_gap else self._done).append(t)
        self._active = still
        used = set()
        for cand in sorted(candidates, key=lambda c: -c.confidence):
            best, best_d = None, None
            for t in self._active:
                if id(t) in used or t.last.frame >= frame:
                    continue
                gap = frame - t.last.frame
                px, py = t.predict(frame)
                d = float(np.hypot(cand.center[0] - px, cand.center[1] - py))
                if d <= self.step * gap + 6.0 and (best_d is None or d < best_d):
                    best, best_d = t, d
            if best is None:
                best = _Tracklet()
                self._active.append(best)
            best.points.append(cand)
            used.add(id(best))

    def resolve(self) -> Dict[int, BallCandidate]:
        """Frame -> chosen ball (detections and in-tracklet interpolations)."""
        tracklets = self._done + self._active
        kept = [t for t in tracklets
                if len(t.points) >= self.min_tracklet or max(c.confidence for c in t.points) >= self.solo]
        out: Dict[int, Tuple[float, BallCandidate]] = {}

        def offer(c: BallCandidate, score: float):
            if c.frame not in out or score > out[c.frame][0]:
                out[c.frame] = (score, c)

        for t in kept:
            s = t.score
            for a, b in zip(t.points, t.points[1:]):
                offer(a, s)
                for f in range(a.frame + 1, b.frame):
                    u = (f - a.frame) / (b.frame - a.frame)
                    box = tuple(av * (1 - u) + bv * u for av, bv in zip(a.bbox, b.bbox))
                    ts = a.timestamp * (1 - u) + b.timestamp * u
                    offer(BallCandidate(f, ts, box, 0.0, SOURCE_INTERP), s * 0.5)
            offer(t.points[-1], s)
        return {f: c for f, (_, c) in out.items()}

    def stats(self, chosen: Dict[int, BallCandidate], frames_processed: int) -> dict:
        by = {SOURCE_FULL: 0, SOURCE_TILED: 0, SOURCE_INTERP: 0}
        for c in chosen.values():
            by[c.source] = by.get(c.source, 0) + 1
        return {
            "frames_with_ball": len(chosen),
            "frames_processed": frames_processed,
            "ball_frame_coverage": round(len(chosen) / frames_processed, 4) if frames_processed else 0.0,
            "by_source": by,
            "tracklets_total": len(self._done) + len(self._active),
            "method": "full-frame + tiled (slicing-aided) detection, temporal tracklets, "
                      "linear fill of gaps inside a tracklet only",
        }


def to_detection(c: BallCandidate) -> Detection:
    return Detection(bbox=list(c.bbox), confidence=c.confidence, class_id=COCOClasses.SPORTS_BALL, track_id=-1)
