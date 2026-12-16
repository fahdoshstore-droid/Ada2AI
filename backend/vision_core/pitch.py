"""Pitch coordinates: image pixels -> metres on the pitch, per team.

Coordinate frames
-----------------
*Canonical pitch frame* (metres): the frame every projection lands in.
  X runs along the length, X=0 on one goal line ("goal A"), X=L on the other.
  Y runs across the width; Y=0 is the touchline on the LEFT of a player who
  faces the X=L goal, Y=W the touchline on the right.
  For a broadcast camera on the main stand with goal A on the left of the
  picture, Y=0 is therefore the FAR touchline and Y=W the near one.

*Team frame* (metres): the convention requested for analysis.
  x=0 is the team's own goal line, x=L the opponent's goal line,
  y=0 the left touchline when facing the opponent goal.
  A team attacking +X has (x, y) = (X, Y); a team attacking -X has
  (x, y) = (L - X, W - Y) (a 180-degree rotation, so left stays left).
  Which way each team attacks flips at half-time (``MatchOrientation``).

Calibration
-----------
A homography is fitted from *labelled* correspondences: pitch landmarks
(points) and/or pitch lines (two image points on the line + the line's name).
Lines are the usual input because broadcast frames rarely show four clean
landmarks but almost always show several line segments. The fit is accepted
(``validated``) only when it is over-determined and its residuals are small;
otherwise every projection returns ``None`` and callers must report
NOT_AVAILABLE. A broadcast camera pans and zooms, so one homography is valid
only for the frame range it was labelled on (``PitchCalibrationSet``).

Automatic detection and labelling of lines lives in ``vision_core.pitch_auto``
(per-shot calibration with frame-to-frame tracking); it feeds the same
``fit_pitch_homography`` so its output passes the same residual checks.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

NOT_AVAILABLE = "NOT_AVAILABLE"
CALIBRATED = "CALIBRATED"

# FIFA markings (metres); independent of the pitch length/width.
PENALTY_AREA_DEPTH = 16.5
PENALTY_AREA_HALF_WIDTH = 20.16
GOAL_AREA_DEPTH = 5.5
GOAL_AREA_HALF_WIDTH = 9.16
PENALTY_SPOT_DISTANCE = 11.0
GOAL_HALF_WIDTH = 3.66
CENTRE_CIRCLE_RADIUS = 9.15

Point = Tuple[float, float]


# ──────────────────────────────────────────────────────────────────────────
# Geometry
# ──────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class PitchGeometry:
    """Pitch dimensions plus named landmarks and lines in the canonical frame."""

    length: float = 105.0
    width: float = 68.0

    def __post_init__(self):
        if self.length <= 0 or self.width <= 0:
            raise ValueError("pitch dimensions must be positive")

    @property
    def half_length(self) -> float:
        return self.length / 2.0

    def landmarks(self) -> Dict[str, Point]:
        L, W = self.length, self.width
        cy = W / 2.0
        pa, pw = PENALTY_AREA_DEPTH, PENALTY_AREA_HALF_WIDTH
        ga, gw = GOAL_AREA_DEPTH, GOAL_AREA_HALF_WIDTH
        return {
            "corner_x0_y0": (0.0, 0.0),
            "corner_x0_yW": (0.0, W),
            "corner_xL_y0": (L, 0.0),
            "corner_xL_yW": (L, W),
            "halfway_y0": (L / 2, 0.0),
            "halfway_yW": (L / 2, W),
            "centre_spot": (L / 2, cy),
            "penalty_spot_x0": (PENALTY_SPOT_DISTANCE, cy),
            "penalty_spot_xL": (L - PENALTY_SPOT_DISTANCE, cy),
            "penalty_box_x0_corner_low": (pa, cy - pw),
            "penalty_box_x0_corner_high": (pa, cy + pw),
            "penalty_box_xL_corner_low": (L - pa, cy - pw),
            "penalty_box_xL_corner_high": (L - pa, cy + pw),
            "penalty_box_x0_goalline_low": (0.0, cy - pw),
            "penalty_box_x0_goalline_high": (0.0, cy + pw),
            "penalty_box_xL_goalline_low": (L, cy - pw),
            "penalty_box_xL_goalline_high": (L, cy + pw),
            "goal_area_x0_corner_low": (ga, cy - gw),
            "goal_area_x0_corner_high": (ga, cy + gw),
            "goal_area_xL_corner_low": (L - ga, cy - gw),
            "goal_area_xL_corner_high": (L - ga, cy + gw),
            "goal_x0_post_low": (0.0, cy - GOAL_HALF_WIDTH),
            "goal_x0_post_high": (0.0, cy + GOAL_HALF_WIDTH),
            "goal_xL_post_low": (L, cy - GOAL_HALF_WIDTH),
            "goal_xL_post_high": (L, cy + GOAL_HALF_WIDTH),
            "centre_circle_halfway_low": (L / 2, cy - CENTRE_CIRCLE_RADIUS),
            "centre_circle_halfway_high": (L / 2, cy + CENTRE_CIRCLE_RADIUS),
            "centre_circle_x0_side": (L / 2 - CENTRE_CIRCLE_RADIUS, cy),
            "centre_circle_xL_side": (L / 2 + CENTRE_CIRCLE_RADIUS, cy),
        }

    def lines(self) -> Dict[str, Tuple[Point, Point]]:
        """Named straight pitch lines as two canonical points each."""
        L, W = self.length, self.width
        cy = W / 2.0
        pa, pw = PENALTY_AREA_DEPTH, PENALTY_AREA_HALF_WIDTH
        ga, gw = GOAL_AREA_DEPTH, GOAL_AREA_HALF_WIDTH
        return {
            "goal_line_x0": ((0.0, 0.0), (0.0, W)),
            "goal_line_xL": ((L, 0.0), (L, W)),
            "touchline_y0": ((0.0, 0.0), (L, 0.0)),
            "touchline_yW": ((0.0, W), (L, W)),
            "halfway_line": ((L / 2, 0.0), (L / 2, W)),
            "penalty_box_x0_front": ((pa, cy - pw), (pa, cy + pw)),
            "penalty_box_xL_front": ((L - pa, cy - pw), (L - pa, cy + pw)),
            "penalty_box_x0_side_low": ((0.0, cy - pw), (pa, cy - pw)),
            "penalty_box_x0_side_high": ((0.0, cy + pw), (pa, cy + pw)),
            "penalty_box_xL_side_low": ((L - pa, cy - pw), (L, cy - pw)),
            "penalty_box_xL_side_high": ((L - pa, cy + pw), (L, cy + pw)),
            "goal_area_x0_front": ((ga, cy - gw), (ga, cy + gw)),
            "goal_area_xL_front": ((L - ga, cy - gw), (L - ga, cy + gw)),
            "goal_area_x0_side_low": ((0.0, cy - gw), (ga, cy - gw)),
            "goal_area_x0_side_high": ((0.0, cy + gw), (ga, cy + gw)),
            "goal_area_xL_side_low": ((L - ga, cy - gw), (L, cy - gw)),
            "goal_area_xL_side_high": ((L - ga, cy + gw), (L, cy + gw)),
        }

    def contains(self, X: float, Y: float, margin: float = 0.0) -> bool:
        return (-margin <= X <= self.length + margin) and (-margin <= Y <= self.width + margin)

    def to_centered(self, X: float, Y: float) -> Point:
        """Canonical -> centre-origin metres (the replay artifact's format)."""
        return (X - self.length / 2.0, Y - self.width / 2.0)


def _line_through(p: Point, q: Point) -> np.ndarray:
    return np.cross([p[0], p[1], 1.0], [q[0], q[1], 1.0])


# ──────────────────────────────────────────────────────────────────────────
# Homography fit
# ──────────────────────────────────────────────────────────────────────────
@dataclass
class PitchCalibration:
    """One fitted homography (image pixels -> canonical metres)."""

    geometry: PitchGeometry
    status: str = NOT_AVAILABLE
    reason: Optional[str] = None
    homography: Optional[np.ndarray] = None
    mean_residual_m: Optional[float] = None
    max_residual_m: Optional[float] = None
    n_points: int = 0
    n_lines: int = 0
    off_pitch_margin_m: float = 5.0
    _w_sign: float = 1.0

    @property
    def validated(self) -> bool:
        return self.status == CALIBRATED and self.homography is not None

    def project(self, x: float, y: float) -> Optional[Point]:
        """Image pixel -> canonical metres, or None if unavailable/implausible."""
        if not self.validated:
            return None
        H = self.homography
        v = H @ np.array([float(x), float(y), 1.0])
        w = v[2]
        # A point on the other side of the horizon maps through infinity.
        if abs(w) < 1e-12 or np.sign(w) != self._w_sign:
            return None
        X, Y = float(v[0] / w), float(v[1] / w)
        if not (math.isfinite(X) and math.isfinite(Y)):
            return None
        if not self.geometry.contains(X, Y, self.off_pitch_margin_m):
            return None
        return (X, Y)

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "validated": self.validated,
            "reason": self.reason,
            "mean_residual_m": None if self.mean_residual_m is None else round(self.mean_residual_m, 3),
            "max_residual_m": None if self.max_residual_m is None else round(self.max_residual_m, 3),
            "points": self.n_points,
            "lines": self.n_lines,
        }


def _normalizer(pts: np.ndarray) -> np.ndarray:
    """Hartley normalisation: centroid to origin, mean distance sqrt(2)."""
    c = pts.mean(axis=0)
    d = np.sqrt(((pts - c) ** 2).sum(axis=1)).mean()
    s = math.sqrt(2) / d if d > 1e-12 else 1.0
    return np.array([[s, 0, -s * c[0]], [0, s, -s * c[1]], [0, 0, 1.0]])


def fit_pitch_homography(
    geometry: PitchGeometry,
    points: Sequence[dict] = (),
    lines: Sequence[dict] = (),
    *,
    max_mean_residual_m: float = 1.0,
    max_single_residual_m: float = 2.5,
    min_equations: int = 10,
) -> PitchCalibration:
    """Fit image -> canonical-pitch homography from labelled correspondences.

    points: ``{"image": [x, y], "landmark": name}`` or ``{"image": .., "pitch": [X, Y]}``
    lines:  ``{"image": [[x1, y1], [x2, y2]], "line": name}`` (two image points
            anywhere on that pitch line; they need not be the line's ends).

    Each point and each line contributes two linear equations. The fit must be
    over-determined (default: >= 10 equations, i.e. five correspondences), so
    the residuals actually test the labelling; four correspondences always fit
    exactly and prove nothing.
    """
    result = PitchCalibration(geometry=geometry)
    landmarks = geometry.landmarks()
    named_lines = geometry.lines()

    img_pts: List[Point] = []   # every image point used (for normalisation)
    pit_pts: List[Point] = []
    point_pairs: List[Tuple[Point, Point]] = []
    line_pairs: List[Tuple[Tuple[Point, Point], np.ndarray]] = []

    try:
        for item in points or ():
            image = tuple(float(v) for v in item["image"])
            if "landmark" in item:
                if item["landmark"] not in landmarks:
                    result.reason = f"unknown landmark: {item['landmark']}"
                    return result
                pitch = landmarks[item["landmark"]]
            else:
                pitch = tuple(float(v) for v in item["pitch"])
            point_pairs.append((image, pitch))
            img_pts.append(image)
            pit_pts.append(pitch)
        for item in lines or ():
            name = item["line"]
            if name not in named_lines:
                result.reason = f"unknown pitch line: {name}"
                return result
            p1, p2 = (tuple(float(v) for v in pt) for pt in item["image"])
            if math.hypot(p1[0] - p2[0], p1[1] - p2[1]) < 5.0:
                result.reason = f"line {name}: image points too close"
                return result
            a, b = named_lines[name]
            line_pairs.append(((p1, p2), _line_through(a, b)))
            img_pts.extend([p1, p2])
            pit_pts.extend([a, b])
    except (KeyError, TypeError, ValueError) as exc:
        result.reason = f"malformed correspondence: {exc}"
        return result

    result.n_points, result.n_lines = len(point_pairs), len(line_pairs)
    n_eq = 2 * len(point_pairs) + 2 * len(line_pairs)
    if n_eq < min_equations:
        result.reason = (
            f"need at least {min_equations // 2} labelled points/lines "
            f"(got {len(point_pairs)} points + {len(line_pairs)} lines)"
        )
        return result

    Ti = _normalizer(np.array(img_pts))
    Tp = _normalizer(np.array(pit_pts))
    Tp_inv_T = np.linalg.inv(Tp).T

    rows = []
    for image, pitch in point_pairs:
        x, y, _ = Ti @ [image[0], image[1], 1.0]
        X, Y, _ = Tp @ [pitch[0], pitch[1], 1.0]
        rows.append([-x, -y, -1, 0, 0, 0, X * x, X * y, X])
        rows.append([0, 0, 0, -x, -y, -1, Y * x, Y * y, Y])
    for (p1, p2), m in line_pairs:
        mn = Tp_inv_T @ m  # line in normalised pitch coordinates
        for p in (p1, p2):
            x, y, _ = Ti @ [p[0], p[1], 1.0]
            # m^T H p = 0
            rows.append([mn[0] * x, mn[0] * y, mn[0],
                         mn[1] * x, mn[1] * y, mn[1],
                         mn[2] * x, mn[2] * y, mn[2]])
    A = np.array(rows, dtype=np.float64)
    _, s, Vt = np.linalg.svd(A)
    # Degenerate: the solution is not unique (e.g. all lines parallel,
    # three of four points collinear).
    if len(s) >= 9 and s[-2] < 1e-7 * s[0]:
        result.reason = "degenerate correspondences (lines parallel or points collinear)"
        return result
    Hn = Vt[-1].reshape(3, 3)
    H = np.linalg.inv(Tp) @ Hn @ Ti
    if abs(H[2, 2]) > 1e-12:
        H = H / H[2, 2]
    if not np.all(np.isfinite(H)) or abs(np.linalg.det(H)) < 1e-15:
        result.reason = "homography is singular"
        return result

    # Every labelled image point must sit on the same side of the horizon.
    ws = [(H @ [p[0], p[1], 1.0])[2] for p in img_pts]
    if min(ws) * max(ws) <= 0:
        result.reason = "labelled points straddle the horizon (inconsistent labels)"
        return result
    w_sign = float(np.sign(ws[0]))

    def proj(p: Point) -> Point:
        v = H @ [p[0], p[1], 1.0]
        return (v[0] / v[2], v[1] / v[2])

    residuals = []
    for image, pitch in point_pairs:
        X, Y = proj(image)
        residuals.append(math.hypot(X - pitch[0], Y - pitch[1]))
    for (p1, p2), m in line_pairs:
        norm = math.hypot(m[0], m[1])
        for p in (p1, p2):
            X, Y = proj(p)
            residuals.append(abs(m[0] * X + m[1] * Y + m[2]) / norm)

    result.mean_residual_m = float(np.mean(residuals))
    result.max_residual_m = float(np.max(residuals))
    if result.mean_residual_m > max_mean_residual_m or result.max_residual_m > max_single_residual_m:
        result.reason = (
            f"residual too large (mean {result.mean_residual_m:.2f} m, "
            f"max {result.max_residual_m:.2f} m); labels or lines are inconsistent"
        )
        return result

    result.homography = H
    result._w_sign = w_sign
    result.status = CALIBRATED
    return result


# ──────────────────────────────────────────────────────────────────────────
# Frame-ranged calibration (a broadcast camera moves)
# ──────────────────────────────────────────────────────────────────────────
@dataclass
class CalibrationSegment:
    frame_start: int
    frame_end: Optional[int]  # inclusive; None = until the end
    calibration: PitchCalibration

    def covers(self, frame: int) -> bool:
        return frame >= self.frame_start and (self.frame_end is None or frame <= self.frame_end)


@dataclass
class PitchCalibrationSet:
    geometry: PitchGeometry
    segments: List[CalibrationSegment] = field(default_factory=list)
    reason: Optional[str] = None

    @classmethod
    def from_config(cls, geometry: PitchGeometry, spec: Optional[dict]) -> "PitchCalibrationSet":
        """Build from ``{"segments": [{"frame_start", "frame_end", "points", "lines"}]}``.

        A spec without ``segments`` is treated as one segment for the whole
        video (static camera).
        """
        out = cls(geometry=geometry)
        if not spec:
            out.reason = "no pitch calibration supplied"
            return out
        raw = spec.get("segments") if isinstance(spec, dict) and "segments" in spec else [spec]
        for seg in raw or []:
            cal = fit_pitch_homography(geometry, seg.get("points") or (), seg.get("lines") or ())
            out.segments.append(CalibrationSegment(
                frame_start=int(seg.get("frame_start", 0) or 0),
                frame_end=None if seg.get("frame_end") is None else int(seg["frame_end"]),
                calibration=cal,
            ))
        if not out.segments:
            out.reason = "calibration spec has no segments"
        elif not out.validated:
            out.reason = "; ".join(sorted({s.calibration.reason or "failed" for s in out.segments}))
        return out

    @property
    def validated(self) -> bool:
        return any(s.calibration.validated for s in self.segments)

    @property
    def status(self) -> str:
        if not self.segments or not self.validated:
            return NOT_AVAILABLE
        if all(s.calibration.validated for s in self.segments):
            return CALIBRATED
        return "PARTIAL"

    def calibration_for(self, frame: int) -> Optional[PitchCalibration]:
        for seg in self.segments:
            if seg.covers(frame) and seg.calibration.validated:
                return seg.calibration
        return None

    def project(self, frame: int, x: float, y: float) -> Optional[Point]:
        cal = self.calibration_for(frame)
        return cal.project(x, y) if cal else None

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "validated": self.validated,
            "is_calibrated": self.validated,
            "reason": self.reason,
            "method": "labelled_pitch_lines_homography",
            "pitch_length_m": self.geometry.length,
            "pitch_width_m": self.geometry.width,
            "coordinate_frame": "canonical: X=0 goal A .. X=L goal B; Y=0 touchline left of a player facing goal B",
            "segments": [
                {"frame_start": s.frame_start, "frame_end": s.frame_end, **s.calibration.to_dict()}
                for s in self.segments
            ],
        }


# ──────────────────────────────────────────────────────────────────────────
# Orientation: which goal each team attacks, per half
# ──────────────────────────────────────────────────────────────────────────
class MatchOrientation:
    """Maps canonical metres to each team's frame, flipping at half-time."""

    MIN_SAMPLES = 20
    MIN_SEPARATION_M = 3.0

    def __init__(
        self,
        geometry: PitchGeometry,
        second_half_start_seconds: Optional[float] = None,
        team1_attacks_positive_x_first_half: Optional[bool] = None,
    ):
        self.geometry = geometry
        self.second_half_start = second_half_start_seconds
        # (team, period) -> True if the team attacks the X=L goal.
        self._attacks_pos: Dict[Tuple[int, int], bool] = {}
        self.provenance: Dict[int, str] = {}
        if team1_attacks_positive_x_first_half is not None:
            t1 = bool(team1_attacks_positive_x_first_half)
            self._set_period(1, t1, "configured")
            self._set_period(2, not t1, "configured")

    def _set_period(self, period: int, team1_pos: bool, provenance: str):
        self._attacks_pos[(1, period)] = team1_pos
        self._attacks_pos[(2, period)] = not team1_pos
        self.provenance[period] = provenance

    def period_of(self, timestamp: float) -> int:
        if self.second_half_start is not None and timestamp >= self.second_half_start:
            return 2
        return 1

    def attacks_positive_x(self, team: Optional[int], period: int) -> Optional[bool]:
        if team not in (1, 2):
            return None
        return self._attacks_pos.get((team, period))

    def infer(self, samples: Iterable[Tuple[int, int, float]]) -> None:
        """Infer missing directions from (team, period, canonical X) samples.

        The team whose players stand on average nearer X=0 defends X=0, i.e.
        attacks +X. Only used for periods not set explicitly; result marked
        "inferred_from_positions". If only one period can be inferred and the
        half-time is known, the other period is the flip.
        """
        sums: Dict[Tuple[int, int], List[float]] = {}
        for team, period, X in samples:
            if team in (1, 2) and X is not None:
                sums.setdefault((team, period), []).append(float(X))
        for period in (1, 2):
            if period in self.provenance:
                continue
            a, b = sums.get((1, period), []), sums.get((2, period), [])
            if len(a) < self.MIN_SAMPLES or len(b) < self.MIN_SAMPLES:
                continue
            ma, mb = float(np.mean(a)), float(np.mean(b))
            if abs(ma - mb) < self.MIN_SEPARATION_M:
                continue
            self._set_period(period, ma < mb, "inferred_from_positions")
        if self.second_half_start is not None:
            for p, q in ((1, 2), (2, 1)):
                if p in self.provenance and q not in self.provenance:
                    self._set_period(q, not self._attacks_pos[(1, p)], f"flipped_from_period_{p}")

    def to_team_frame(self, team: Optional[int], period: int, X: float, Y: float) -> Optional[Point]:
        pos = self.attacks_positive_x(team, period)
        if pos is None:
            return None
        if pos:
            return (X, Y)
        return (self.geometry.length - X, self.geometry.width - Y)

    def to_dict(self) -> dict:
        return {
            "second_half_start_seconds": self.second_half_start,
            "periods": {
                str(p): {
                    "team1_attacks": None if (1, p) not in self._attacks_pos
                    else ("X=L" if self._attacks_pos[(1, p)] else "X=0"),
                    "provenance": self.provenance.get(p, NOT_AVAILABLE),
                }
                for p in (1, 2)
            },
            "team_frame": "x=0 own goal line, x=L opponent goal line, y=0 left touchline facing the opponent goal",
        }


# ──────────────────────────────────────────────────────────────────────────
# Candidate line extraction (input for a labelling UI; NOT auto-labelling)
# ──────────────────────────────────────────────────────────────────────────
def extract_pitch_line_segments(frame_bgr: np.ndarray, min_length_px: int = 60) -> List[List[float]]:
    """Return candidate white-line segments ``[x1, y1, x2, y2]`` on grass.

    These are unlabelled; a human (or a future keypoint model) must name each
    one (``halfway_line`` etc.) before ``fit_pitch_homography`` can use it.
    """
    import cv2

    if frame_bgr is None or frame_bgr.size == 0:
        return []
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    grass = cv2.inRange(hsv, (30, 40, 30), (90, 255, 255))
    grass = cv2.morphologyEx(grass, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    white = cv2.inRange(hsv, (0, 0, 170), (180, 60, 255))
    mask = cv2.bitwise_and(white, grass)
    segs = cv2.HoughLinesP(mask, 1, np.pi / 360, threshold=40,
                           minLineLength=min_length_px, maxLineGap=12)
    if segs is None:
        return []
    return [[float(v) for v in s[0]] for s in segs]
