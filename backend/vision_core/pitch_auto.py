"""Automatic pitch calibration for broadcast football video.

Classical pipeline, no learned weights:

1. **Features** (``extract_pitch_features``): grass is segmented by colour,
   thin bright structures on the grass are isolated with a morphological
   top-hat, straight segments are found with a probabilistic Hough transform
   and merged into lines, and the centre circle is fitted as an ellipse from
   what is left once the straight lines are removed.
2. **Labelling** (``calibrate_frame``): lines are split into the two pitch
   directions (along the length = constant Y, across = constant X). A
   broadcast camera on the main stand fixes the order: lines higher in the
   picture have smaller Y (far touchline first) and lines further right have
   larger X. Every order-preserving assignment of two lines of each family to
   pitch-model lines gives a homography (centre-circle views get their own
   construction from the ellipse, the halfway line and a touchline). Each
   hypothesis is scored by how many *other* detected lines and the circle it
   explains, including whether each segment falls inside the extent of the
   model line it is assigned to.
3. **Verification**: the best hypotheses are relabelled and refitted with
   ``vision_core.pitch.fit_pitch_homography`` (over-determined, residual
   thresholds) and must explain at least ``min_independent_features`` pitch
   features (a line = 1, the centre circle = 2). If two different homographies
   explain the same evidence equally well the frame is reported as ambiguous.
   Anything that fails is NOT_AVAILABLE with a reason; nothing is guessed.
4. **Video** (``AutoPitchCalibrator``): the broadcast camera pans, zooms and
   cuts. Shot boundaries are found from colour-histogram jumps; the first
   frames of a shot get a full search, later frames are tracked by relabelling
   the new frame's lines with the previous homography and refitting. Close-ups
   (too little grass) and frames without enough lines are NOT_AVAILABLE.

Assumptions (reported in ``to_dict``): the camera views the pitch from the
side (main-stand broadcast view) with goal A (X=0) on the left of the picture,
matching the canonical frame in ``vision_core.pitch``. Behind-the-goal views
are not supported and will normally fail verification.
"""
from __future__ import annotations

import itertools
import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from .pitch import (
    CALIBRATED,
    CENTRE_CIRCLE_RADIUS,
    GOAL_AREA_DEPTH,
    GOAL_AREA_HALF_WIDTH,
    NOT_AVAILABLE,
    PENALTY_AREA_DEPTH,
    PENALTY_AREA_HALF_WIDTH,
    PitchCalibration,
    PitchGeometry,
    fit_pitch_homography,
)

PARTIAL = "PARTIAL"
FAMILY_Y = "Y"  # lines along the pitch length: constant Y (touchlines, box sides)
FAMILY_X = "X"  # lines across the pitch: constant X (goal lines, box fronts, halfway)


# ──────────────────────────────────────────────────────────────────────────
# Parameters
# ──────────────────────────────────────────────────────────────────────────
@dataclass
class AutoCalibrationParams:
    min_grass_fraction: float = 0.30        # below: close-up / crowd shot
    max_lines_per_family: int = 6           # longest lines used to form hypotheses
    hypothesis_tol_m: float = 1.5           # a line is explained if within this
    track_tol_m: float = 4.0                # label tolerance with last frame's homography
    extent_margin_m: float = 3.0            # a segment may overhang its model line by this
    circle_tol_m: float = 0.6               # mean |r - 9.15| of the fitted ellipse
    min_independent_features: int = 5       # lines (1 each) + centre circle (2)
    ambiguity_margin_m: float = 3.0         # two solutions this far apart = ambiguous
    shot_cut_distance: float = 0.40         # Bhattacharyya distance between frames
    research_interval: int = 5              # processed frames between failed full searches
    track_memory_frames: int = 5            # keep tracking from the last good frame this long
    top_hypotheses: int = 12                # refined after scoring
    min_model_on_lines: float = 0.80        # share of projected markings on white pixels
    min_lines_explained: float = 0.60       # share of detected segment length on a marking


# ──────────────────────────────────────────────────────────────────────────
# Small projective helpers
# ──────────────────────────────────────────────────────────────────────────
def _hline(p: Sequence[float], q: Sequence[float]) -> np.ndarray:
    l = np.cross([p[0], p[1], 1.0], [q[0], q[1], 1.0])
    n = math.hypot(l[0], l[1])
    return l / n if n > 0 else l


def _intersect(l1: np.ndarray, l2: np.ndarray) -> Optional[np.ndarray]:
    p = np.cross(l1, l2)
    if abs(p[2]) < 1e-9:
        return None
    return p[:2] / p[2]


def _project(H: np.ndarray, pts: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Project (M,2) points with one (3,3) or a batch (N,3,3) of homographies."""
    ph = np.concatenate([pts, np.ones((len(pts), 1))], axis=1)  # (M,3)
    v = ph @ np.swapaxes(H, -1, -2)                              # (...,M,3)
    w = v[..., 2]
    safe = np.where(np.abs(w) < 1e-12, 1e-12, w)
    return v[..., :2] / safe[..., None], w


def _ellipse_ok(ellipse) -> bool:
    (cx, cy), (d1, d2), ang = ellipse
    return bool(np.isfinite([cx, cy, d1, d2, ang]).all() and min(d1, d2) >= 2.0)


def _ellipse_conic(ellipse) -> np.ndarray:
    (cx, cy), (d1, d2), ang = ellipse
    a, b = d1 / 2.0, d2 / 2.0
    t = math.radians(ang)
    c, s = math.cos(t), math.sin(t)
    R = np.array([[c, s], [-s, c]])
    Q = R.T @ np.diag([1.0 / (a * a), 1.0 / (b * b)]) @ R
    c0 = np.array([cx, cy])
    C = np.zeros((3, 3))
    C[:2, :2] = Q
    C[:2, 2] = C[2, :2] = -Q @ c0
    C[2, 2] = c0 @ Q @ c0 - 1.0
    return C


def _ellipse_points(ellipse, n: int = 24) -> np.ndarray:
    (cx, cy), (d1, d2), ang = ellipse
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    th = math.radians(ang)
    x = (d1 / 2) * np.cos(t)
    y = (d2 / 2) * np.sin(t)
    return np.stack([cx + x * math.cos(th) - y * math.sin(th),
                     cy + x * math.sin(th) + y * math.cos(th)], axis=1)


def _sampson(C: np.ndarray, pts: np.ndarray) -> np.ndarray:
    ph = np.concatenate([pts, np.ones((len(pts), 1))], axis=1)
    Cx = ph @ C
    f = np.einsum("ij,ij->i", Cx, ph)
    g = 2.0 * np.hypot(Cx[:, 0], Cx[:, 1])
    return np.abs(f) / np.maximum(g, 1e-9)


def _line_conic(l: np.ndarray, C: np.ndarray) -> List[np.ndarray]:
    """Intersections of a homogeneous line with a conic (0 or 2 points).

    Works for lines whose normal (a, b) is non-zero; the parametrisation uses
    the foot of the perpendicular from the origin.
    """
    a, b, c = l
    n2 = a * a + b * b
    if n2 < 1e-18:
        return []
    p0 = np.array([-a * c / n2, -b * c / n2, 1.0])
    d = np.array([-b, a, 0.0])
    qa = d @ C @ d
    qb = 2 * (p0 @ C @ d)
    qc = p0 @ C @ p0
    if abs(qa) < 1e-15:
        return []
    disc = qb * qb - 4 * qa * qc
    if disc <= 0:
        return []
    r = math.sqrt(disc)
    return [(p0 + s * d)[:2] for s in ((-qb - r) / (2 * qa), (-qb + r) / (2 * qa))]


def _tangent_points(v: np.ndarray, C: np.ndarray) -> List[np.ndarray]:
    """Points where the tangents from homogeneous point v touch conic C."""
    return _line_conic(C @ v, C)


def _batched_homography(img: np.ndarray, pit: np.ndarray, img_scale: float) -> Tuple[np.ndarray, np.ndarray]:
    """Exact image->pitch homographies from 4 correspondences, batched.

    img, pit: (N,4,2). Returns (H (N,3,3), ok (N,)). Coordinates are scaled to
    O(1) before solving to keep the 8x8 systems well conditioned.
    """
    s_i, s_p = 1.0 / img_scale, 1.0 / 100.0
    x, y = img[..., 0] * s_i, img[..., 1] * s_i
    X, Y = pit[..., 0] * s_p, pit[..., 1] * s_p
    N = img.shape[0]
    A = np.zeros((N, 8, 8))
    b = np.zeros((N, 8))
    for k in range(4):
        A[:, 2 * k, 0], A[:, 2 * k, 1], A[:, 2 * k, 2] = x[:, k], y[:, k], 1
        A[:, 2 * k, 6], A[:, 2 * k, 7] = -X[:, k] * x[:, k], -X[:, k] * y[:, k]
        b[:, 2 * k] = X[:, k]
        A[:, 2 * k + 1, 3], A[:, 2 * k + 1, 4], A[:, 2 * k + 1, 5] = x[:, k], y[:, k], 1
        A[:, 2 * k + 1, 6], A[:, 2 * k + 1, 7] = -Y[:, k] * x[:, k], -Y[:, k] * y[:, k]
        b[:, 2 * k + 1] = Y[:, k]
    det = np.linalg.det(A)
    ok = np.isfinite(det) & (np.abs(det) > 1e-12)
    H = np.full((N, 3, 3), np.nan)
    if ok.any():
        h = np.linalg.solve(A[ok], b[ok][..., None])[..., 0]
        Hn = np.concatenate([h, np.ones((h.shape[0], 1))], axis=1).reshape(-1, 3, 3)
        Ti = np.diag([s_i, s_i, 1.0])
        Tp_inv = np.diag([1 / s_p, 1 / s_p, 1.0])
        H[ok] = Tp_inv @ Hn @ Ti
    return H, ok


# ──────────────────────────────────────────────────────────────────────────
# Pitch model as seen by the matcher
# ──────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class ModelLine:
    name: str           # name in PitchGeometry.lines()
    family: str         # FAMILY_Y (constant Y) or FAMILY_X (constant X)
    value: float        # the constant coordinate
    lo: float           # extent along the other coordinate
    hi: float


def pitch_model(geometry: PitchGeometry) -> Tuple[List[ModelLine], List[float], List[float]]:
    """Model lines plus the sorted distinct Y and X values of each family."""
    L, W = geometry.length, geometry.width
    cy = W / 2
    pa, pw = PENALTY_AREA_DEPTH, PENALTY_AREA_HALF_WIDTH
    ga, gw = GOAL_AREA_DEPTH, GOAL_AREA_HALF_WIDTH
    m: List[ModelLine] = [
        ModelLine("touchline_y0", FAMILY_Y, 0.0, 0.0, L),
        ModelLine("touchline_yW", FAMILY_Y, W, 0.0, L),
    ]
    for side, (lo, hi), (glo, ghi) in (("x0", (0.0, pa), (0.0, ga)), ("xL", (L - pa, L), (L - ga, L))):
        m += [
            ModelLine(f"penalty_box_{side}_side_low", FAMILY_Y, cy - pw, lo, hi),
            ModelLine(f"penalty_box_{side}_side_high", FAMILY_Y, cy + pw, lo, hi),
            ModelLine(f"goal_area_{side}_side_low", FAMILY_Y, cy - gw, glo, ghi),
            ModelLine(f"goal_area_{side}_side_high", FAMILY_Y, cy + gw, glo, ghi),
        ]
    m += [
        ModelLine("goal_line_x0", FAMILY_X, 0.0, 0.0, W),
        ModelLine("goal_area_x0_front", FAMILY_X, ga, cy - gw, cy + gw),
        ModelLine("penalty_box_x0_front", FAMILY_X, pa, cy - pw, cy + pw),
        ModelLine("halfway_line", FAMILY_X, L / 2, 0.0, W),
        ModelLine("penalty_box_xL_front", FAMILY_X, L - pa, cy - pw, cy + pw),
        ModelLine("goal_area_xL_front", FAMILY_X, L - ga, cy - gw, cy + gw),
        ModelLine("goal_line_xL", FAMILY_X, L, 0.0, W),
    ]
    y_vals = sorted({ml.value for ml in m if ml.family == FAMILY_Y})
    x_vals = sorted({ml.value for ml in m if ml.family == FAMILY_X})
    return m, y_vals, x_vals


# ──────────────────────────────────────────────────────────────────────────
# Feature extraction
# ──────────────────────────────────────────────────────────────────────────
@dataclass
class DetectedLine:
    p1: Tuple[float, float]
    p2: Tuple[float, float]
    support_px: float
    family: Optional[str] = None

    @property
    def homog(self) -> np.ndarray:
        return _hline(self.p1, self.p2)

    @property
    def length(self) -> float:
        return math.hypot(self.p2[0] - self.p1[0], self.p2[1] - self.p1[1])

    @property
    def deviation_from_horizontal(self) -> float:
        ang = math.degrees(math.atan2(self.p2[1] - self.p1[1], self.p2[0] - self.p1[0])) % 180.0
        return min(ang, 180.0 - ang)

    def samples(self, n: int = 3) -> np.ndarray:
        t = np.linspace(0.0, 1.0, n)[:, None]
        return np.array(self.p1) * (1 - t) + np.array(self.p2) * t

    def to_dict(self) -> dict:
        return {"p1": [round(v, 1) for v in self.p1], "p2": [round(v, 1) for v in self.p2],
                "family": self.family, "length_px": round(self.length, 1)}


@dataclass
class PitchFeatures:
    shape: Tuple[int, int]
    grass_fraction: float
    grass_centroid: Optional[Tuple[float, float]]
    grass_samples: np.ndarray
    lines: List[DetectedLine] = field(default_factory=list)
    ellipse: Optional[tuple] = None          # cv2 RotatedRect ((cx,cy),(d1,d2),angle)
    line_mask: Optional[np.ndarray] = None
    grass_mask: Optional[np.ndarray] = None
    _dist: Optional[np.ndarray] = None

    def distance_to_line_pixels(self) -> np.ndarray:
        """Per-pixel distance to the nearest detected line pixel."""
        if self._dist is None:
            inv = np.where(self.line_mask > 0, 0, 255).astype(np.uint8)
            self._dist = cv2.distanceTransform(inv, cv2.DIST_L2, 3)
        return self._dist

    @property
    def conic(self) -> Optional[np.ndarray]:
        return None if self.ellipse is None else _ellipse_conic(self.ellipse)

    def family(self, fam: str) -> List[DetectedLine]:
        return [l for l in self.lines if l.family == fam]


def _grass_mask(hsv: np.ndarray) -> np.ndarray:
    h, w = hsv.shape[:2]
    m = cv2.inRange(hsv, (30, 40, 30), (90, 255, 255))
    k = max(5, (min(h, w) // 30) | 1)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    out = np.zeros_like(m)
    if n <= 1:
        return out
    biggest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    comp = np.where(lab == biggest, 255, 0).astype(np.uint8)
    # Fill holes left by players and lines.
    contours, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(out, contours, -1, 255, thickness=cv2.FILLED)
    return out


def _line_mask(frame: np.ndarray, hsv: np.ndarray, grass: np.ndarray) -> np.ndarray:
    h, w = grass.shape
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    k = max(9, (w // 90) | 1)
    tophat = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    bright = (tophat > 25) & (hsv[..., 1] < 90) & (hsv[..., 2] > 110)
    region = cv2.dilate(grass, np.ones((7, 7), np.uint8)) > 0
    mask = np.where(bright & region, 255, 0).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    small = np.where(stats[:, cv2.CC_STAT_AREA] < 12)[0]
    if len(small) > 1:
        mask[np.isin(lab, small[small > 0])] = 0
    return mask


def _merge_segments(segs: np.ndarray, w: int) -> List[DetectedLine]:
    segs = sorted((tuple(map(float, s)) for s in segs),
                  key=lambda s: -math.hypot(s[2] - s[0], s[3] - s[1]))
    dist_tol = max(4.0, w / 200.0)   # thick, blurred lines give parallel segments
    gap_tol = w / 12.0
    clusters: List[dict] = []
    for x1, y1, x2, y2 in segs:
        ang = math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180.0
        placed = False
        for c in clusters:
            d_ang = abs(ang - c["angle"])
            d_ang = min(d_ang, 180.0 - d_ang)
            if d_ang > 2.5:
                continue
            l = c["line"]
            if abs(l @ [x1, y1, 1.0]) >= dist_tol or abs(l @ [x2, y2, 1.0]) >= dist_tol:
                continue
            # Collinear but far apart (e.g. a goal-area side and the bottom of
            # the centre circle, both near Y=43 m) are different features.
            d = np.array([-l[1], l[0]])
            t_seg = sorted((d @ [x1, y1], d @ [x2, y2]))
            t_c = np.array(c["pts"]) @ d   # cluster extent along the CURRENT direction
            if t_seg[0] > t_c.max() + gap_tol or t_seg[1] < t_c.min() - gap_tol:
                continue
            c["pts"].extend([(x1, y1), (x2, y2)])
            c["support"] += math.hypot(x2 - x1, y2 - y1)
            vx, vy, x0, y0 = cv2.fitLine(np.array(c["pts"], np.float32), cv2.DIST_L2, 0, 0.01, 0.01).ravel()
            c["line"] = _hline((x0, y0), (x0 + vx, y0 + vy))
            placed = True
            break
        if not placed:
            clusters.append({"angle": ang, "line": _hline((x1, y1), (x2, y2)),
                             "pts": [(x1, y1), (x2, y2)],
                             "support": math.hypot(x2 - x1, y2 - y1)})
    lines: List[DetectedLine] = []
    for c in clusters:
        pts = np.array(c["pts"], dtype=np.float32)
        vx, vy, x0, y0 = cv2.fitLine(pts, cv2.DIST_L2, 0, 0.01, 0.01).ravel()
        t = (pts[:, 0] - x0) * vx + (pts[:, 1] - y0) * vy
        p1 = (float(x0 + vx * t.min()), float(y0 + vy * t.min()))
        p2 = (float(x0 + vx * t.max()), float(y0 + vy * t.max()))
        lines.append(DetectedLine(p1, p2, float(c["support"])))
    return lines


def _fit_centre_ellipse(mask: np.ndarray, lines: List[DetectedLine], w: int):
    """Fit the centre-circle ellipse from line pixels not on straight lines."""
    residual = mask.copy()
    th = max(5, w // 160)
    for l in lines:
        cv2.line(residual, tuple(int(round(v)) for v in l.p1), tuple(int(round(v)) for v in l.p2), 0, th)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(residual, 8)
    comps = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= 30]
    comps = sorted(comps, key=lambda i: -stats[i, cv2.CC_STAT_AREA])[:8]
    if not comps:
        return None
    ys_all, xs_all = np.nonzero(mask)
    all_pts = np.stack([xs_all, ys_all], axis=1).astype(np.float64)
    best, best_key = None, None
    groups = [[i] for i in comps] + [list(p) for p in itertools.combinations(comps, 2)]
    for g in groups:
        ys, xs = np.nonzero(np.isin(lab, g))
        if len(xs) < 40:
            continue
        pts = np.stack([xs, ys], axis=1).astype(np.float32)
        if len(pts) > 3000:
            pts = pts[np.linspace(0, len(pts) - 1, 3000).astype(int)]
        try:
            ell = cv2.fitEllipse(pts)
        except cv2.error:
            continue
        (cx, cy), (d1, d2), ang = ell
        if not (np.isfinite([cx, cy, d1, d2]).all()) or min(d1, d2) < 6 or max(d1, d2) < w * 0.05 \
                or max(d1, d2) > w * 1.2:
            continue
        # Refine on all line pixels near the ellipse (restores the flat arcs
        # removed with the straight lines), twice.
        ok = True
        for _ in range(2):
            C = _ellipse_conic(ell)
            near = all_pts[_sampson(C, all_pts) < 3.0]
            if len(near) < 40:
                ok = False
                break
            ell = cv2.fitEllipse(near.astype(np.float32))
            if not _ellipse_ok(ell):
                ok = False
                break
        if not ok:
            continue
        C = _ellipse_conic(ell)
        near = all_pts[_sampson(C, all_pts) < 2.0]
        if len(near) < 40:
            continue
        # Angular coverage in the ellipse's own frame (a full circle, not the
        # penalty arc).
        (cx, cy), (d1, d2), ang = ell
        th_r = math.radians(ang)
        dx, dy = near[:, 0] - cx, near[:, 1] - cy
        u = (dx * math.cos(th_r) + dy * math.sin(th_r)) / (d1 / 2)
        v = (-dx * math.sin(th_r) + dy * math.cos(th_r)) / (d2 / 2)
        bins = np.unique(((np.arctan2(v, u) + np.pi) / (2 * np.pi) * 16).astype(int) % 16)
        coverage = len(bins) / 16.0
        if coverage < 0.75:
            continue
        # A circle cut by the image border fits unreliably; skip it.
        bx, by, bw, bh = cv2.boundingRect(_ellipse_points(ell, 72).astype(np.float32))
        H_img, W_img = mask.shape
        if bx < -0.02 * W_img or by < -0.02 * H_img or bx + bw > 1.02 * W_img or by + bh > 1.02 * H_img:
            continue
        rms = float(np.sqrt(np.mean(_sampson(C, near) ** 2)))
        key = (coverage, len(near), -rms)
        if best_key is None or key > best_key:
            best, best_key = ell, key
    return best


def _vp_deviation(line: DetectedLine, v: np.ndarray) -> float:
    """Pixels by which a segment misses the direction towards vanishing point v."""
    m = (np.array(line.p1) + np.array(line.p2)) / 2
    l2 = np.cross([m[0], m[1], 1.0], v)
    n = math.hypot(l2[0], l2[1])
    if n < 1e-12:
        return 0.0
    l2 = l2 / n
    return max(abs(l2 @ [*line.p1, 1.0]), abs(l2 @ [*line.p2, 1.0]))


def _vanishing_point(lines: List[DetectedLine], tol: float) -> Optional[np.ndarray]:
    """RANSAC over line pairs; needs >= 3 consistent lines to be meaningful."""
    best, best_support = None, 0.0
    for a, b in itertools.combinations(lines, 2):
        v = np.cross(a.homog, b.homog)
        if np.linalg.norm(v) < 1e-12:
            continue
        v = v / np.linalg.norm(v)
        cons = [l for l in lines if _vp_deviation(l, v) < tol]
        support = sum(l.length for l in cons)
        if len(cons) >= 3 and support > best_support:
            best, best_support = v, support
    return best


def _split_families(lines: List[DetectedLine], w: int = 1280) -> None:
    """Along-length (constant Y) vs across (constant X) lines.

    Primary: vanishing points. The best-supported vanishing point (>= 3
    lines) defines one family; the remaining lines form the other (refined by
    their own vanishing point when they have one). The family whose lines are
    on average nearer the horizontal is the along-length one (touchlines and
    box sides on a main-stand camera). Fallback with too few lines: the first
    clear gap in the angle to the horizontal.
    """
    if not lines:
        return
    tol = max(2.5, w / 400.0)
    v1 = _vanishing_point(lines, tol)
    if v1 is not None:
        rest = [l for l in lines if _vp_deviation(l, v1) >= tol]
        v2 = _vanishing_point(rest, tol) if len(rest) >= 3 else None
        if v2 is not None:
            # Every line joins the vanishing point it fits better.
            g1 = [l for l in lines if _vp_deviation(l, v1) <= _vp_deviation(l, v2)]
            rest = [l for l in lines if _vp_deviation(l, v1) > _vp_deviation(l, v2)]
        else:
            g1 = [l for l in lines if _vp_deviation(l, v1) < tol]
        dev1 = np.average([l.deviation_from_horizontal for l in g1], weights=[l.length for l in g1])
        dev2 = (np.average([l.deviation_from_horizontal for l in rest], weights=[l.length for l in rest])
                if rest else 90.0)
        fam1, fam2 = (FAMILY_Y, FAMILY_X) if dev1 <= dev2 else (FAMILY_X, FAMILY_Y)
        for l in g1:
            l.family = fam1
        for l in rest:
            l.family = fam2
        return
    devs = sorted(l.deviation_from_horizontal for l in lines)
    threshold = 30.0
    for a, b in zip(devs, devs[1:]):
        mid = (a + b) / 2
        if b - a >= 8.0 and 12.0 <= mid <= 70.0:
            threshold = mid
            break
    for l in lines:
        l.family = FAMILY_Y if l.deviation_from_horizontal < threshold else FAMILY_X


def extract_pitch_features(frame_bgr: np.ndarray) -> PitchFeatures:
    """Grass, straight pitch lines and the centre-circle ellipse of a frame."""
    h, w = frame_bgr.shape[:2]
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    grass = _grass_mask(hsv)
    frac = float(np.count_nonzero(grass)) / float(h * w)
    ys, xs = np.nonzero(grass)
    if len(xs):
        centroid = (float(xs.mean()), float(ys.mean()))
        idx = np.linspace(0, len(xs) - 1, min(len(xs), 60)).astype(int)
        samples = np.stack([xs[idx], ys[idx]], axis=1).astype(np.float64)
    else:
        centroid, samples = None, np.zeros((0, 2))
    feats = PitchFeatures(shape=(h, w), grass_fraction=frac, grass_centroid=centroid, grass_samples=samples)
    if not len(xs):
        return feats
    mask = _line_mask(frame_bgr, hsv, grass)
    segs = cv2.HoughLinesP(mask, 1, np.pi / 360, threshold=max(25, w // 50),
                           minLineLength=max(25, w // 30), maxLineGap=max(6, w // 100))
    lines = _merge_segments(segs[:, 0, :], w) if segs is not None else []
    lines = [l for l in lines if l.length >= max(40.0, w / 22.0)]
    ell = _fit_centre_ellipse(mask, lines, w)
    if ell is not None:
        C = _ellipse_conic(ell)
        # Drop "lines" that are really flat stretches of the ellipse.
        lines = [l for l in lines if np.mean(_sampson(C, l.samples(9)) < 3.0) < 0.6]
    _split_families(lines, w)
    feats.lines = lines
    feats.ellipse = ell
    feats.line_mask = mask
    feats.grass_mask = grass
    return feats


# ──────────────────────────────────────────────────────────────────────────
# Hypothesis scoring
# ──────────────────────────────────────────────────────────────────────────
def _model_samples(g: PitchGeometry, step: float = 0.15) -> np.ndarray:
    """Dense points on every pitch marking (lines, centre circle, penalty arcs)."""
    pts = []
    for a, b in g.lines().values():
        n = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) / step))
        pts.append(np.linspace(a, b, n))
    L, cy, R = g.length, g.width / 2, CENTRE_CIRCLE_RADIUS
    t = np.linspace(0, 2 * np.pi, int(2 * np.pi * R / step), endpoint=False)
    pts.append(np.stack([L / 2 + R * np.cos(t), cy + R * np.sin(t)], 1))
    for spot, side in ((11.0, 1), (L - 11.0, -1)):
        X = spot + R * np.cos(t)
        keep = (X - PENALTY_AREA_DEPTH) > 0 if side > 0 else (X < L - PENALTY_AREA_DEPTH)
        pts.append(np.stack([X[keep], (cy + R * np.sin(t))[keep]], 1))
    return np.concatenate(pts)


@dataclass
class _Assignment:
    explained: np.ndarray      # (N, nl) bool
    label: np.ndarray          # (N, nl) index into model lines
    dist: np.ndarray           # (N, nl) metres
    valid: np.ndarray          # (N,) hypothesis geometrically plausible
    circle_ok: np.ndarray      # (N,) bool
    circle_err: np.ndarray     # (N,) metres


class _Matcher:
    def __init__(self, geometry: PitchGeometry, feats: PitchFeatures, params: AutoCalibrationParams):
        self.g = geometry
        self.f = feats
        self.p = params
        self.model, self.y_vals, self.x_vals = pitch_model(geometry)
        self.lines = feats.lines
        self.samples = np.concatenate([l.samples(3) for l in self.lines]) if self.lines else np.zeros((0, 2))
        self.fam = np.array([l.family == FAMILY_Y for l in self.lines], dtype=bool)
        self.ell_pts = _ellipse_points(feats.ellipse, 24) if feats.ellipse is not None else None
        # same[i, k]: segments i and k lie on one image line (fragments of one
        # pitch line). Two non-collinear segments can never share a label.
        nl = len(self.lines)
        self.same = np.eye(nl, dtype=bool)
        tol = max(4.0, feats.shape[1] / 200.0) * 1.5
        for i, k in itertools.combinations(range(nl), 2):
            li, lk = self.lines[i], self.lines[k]
            hi, hk = li.homog, lk.homog
            close = max(abs(hi @ [*lk.p1, 1.0]), abs(hi @ [*lk.p2, 1.0]),
                        abs(hk @ [*li.p1, 1.0]), abs(hk @ [*li.p2, 1.0])) < tol
            self.same[i, k] = self.same[k, i] = close
        self.model_samples = _model_samples(geometry)

    # -- scoring ----------------------------------------------------------
    def assign(self, H: np.ndarray, tol: float, margin: Optional[float] = None) -> _Assignment:
        margin = self.p.extent_margin_m if margin is None else margin
        N, nl = H.shape[0], len(self.lines)
        L, W = self.g.length, self.g.width
        valid = np.all(np.isfinite(H.reshape(N, -1)), axis=1)
        Hs = np.where(valid[:, None, None], H, np.eye(3))
        # Horizon / mirror checks on line samples and grass.
        pts = np.concatenate([self.samples, self.f.grass_samples]) if len(self.f.grass_samples) else self.samples
        P, w = _project(Hs, pts)
        same_side = (np.all(w > 0, axis=1) | np.all(w < 0, axis=1))
        valid &= same_side
        detH = np.linalg.det(Hs)
        wsign = np.sign(w[:, 0])
        valid &= (detH * wsign) > 0  # orientation preserving: no mirrored pitch
        if len(self.f.grass_samples):
            G = P[:, len(self.samples):, :]
            # Grass pixels next to the horizon map with huge uncertainty, so
            # only most (not all) of the grass has to land on/near the pitch.
            inside = (G[..., 0] > -20) & (G[..., 0] < L + 20) & (G[..., 1] > -20) & (G[..., 1] < W + 20)
            valid &= inside.mean(axis=1) >= 0.85
        S = P[:, :len(self.samples), :].reshape(N, nl, 3, 2) if nl else np.zeros((N, 0, 3, 2))
        explained = np.zeros((N, nl), bool)
        label = np.full((N, nl), -1, int)
        dist = np.full((N, nl), np.inf)
        for j, ml in enumerate(self.model):
            is_y = ml.family == FAMILY_Y
            rows = self.fam if is_y else ~self.fam
            if not rows.any():
                continue
            SX, SY = S[..., 0][:, rows, :], S[..., 1][:, rows, :]
            val, along = (SY, SX) if is_y else (SX, SY)
            d = np.max(np.abs(val - ml.value), axis=2)
            inside = np.all((along >= ml.lo - margin) & (along <= ml.hi + margin), axis=2)
            d = np.where(inside, d, np.inf)
            cur = dist[:, rows]
            better = d < cur
            cur = np.where(better, d, cur)
            lab = np.where(better, j, label[:, rows])
            dist[:, rows] = cur
            label[:, rows] = lab
        explained = dist < tol
        circle_ok = np.zeros(N, bool)
        circle_err = np.full(N, np.inf)
        if self.ell_pts is not None:
            E, we = _project(Hs, self.ell_pts)
            r = np.hypot(E[..., 0] - L / 2, E[..., 1] - W / 2)
            err = np.abs(r - CENTRE_CIRCLE_RADIUS)
            circle_err = np.where(np.all(we * wsign[:, None] > 0, axis=1), err.mean(axis=1), np.inf)
            circle_ok = (circle_err < 1.0) & (np.where(np.isfinite(err), err, np.inf).max(axis=1) < 2.5)
        return _Assignment(explained, label, dist, valid, circle_ok, circle_err)

    def score(self, a: _Assignment) -> np.ndarray:
        """+1 per distinct model line explained, -1 per contradiction (two
        non-collinear segments given one label), -0.5 per unexplained segment,
        +2 for the centre circle."""
        N, nl = a.explained.shape
        unique = np.zeros(N)
        conflicts = np.zeros(N)
        for i in range(nl):
            dup = np.zeros(N, bool)
            clash = np.zeros(N, bool)
            for k in range(i):
                shared = a.explained[:, k] & a.explained[:, i] & (a.label[:, k] == a.label[:, i])
                if self.same[i, k]:
                    dup |= shared
                else:
                    clash |= shared
            unique += a.explained[:, i] & ~dup & ~clash
            conflicts += clash
        unexplained = (~a.explained).sum(axis=1)
        s = unique - conflicts - 0.5 * unexplained + 2.0 * a.circle_ok
        return np.where(a.valid, s, -np.inf)

    def consistent_labels(self, a: _Assignment) -> Dict[int, int]:
        """Line index -> model index for hypothesis 0, conflicts resolved by
        keeping, per label, the collinear group with the most support."""
        groups: Dict[int, List[int]] = {}
        for i in range(a.explained.shape[1]):
            if a.explained[0, i]:
                groups.setdefault(int(a.label[0, i]), []).append(i)
        out: Dict[int, int] = {}
        for j, idx in groups.items():
            best, best_sup = [], -1.0
            for i in idx:
                grp = [k for k in idx if self.same[i, k]]
                sup = sum(self.lines[k].support_px for k in grp)
                if sup > best_sup:
                    best, best_sup = grp, sup
            for k in best:
                out[k] = j
        return out

    def coverage(self, H: np.ndarray, radius: float = 3.0) -> Tuple[float, float, int]:
        """(model_on_lines, lines_explained, n_model_samples) for homography H.

        model_on_lines: fraction of the pitch markings projected into the
        visible grass that land on detected white-line pixels.
        lines_explained: length-weighted share of detected straight segments
        lying within ``radius`` of a projected marking.
        """
        h, w = self.f.shape
        Hinv = np.linalg.inv(H)
        P, wv = _project(Hinv, self.model_samples)
        ref = H @ [w / 2, h / 2, 1.0]
        front = wv * np.sign(ref[2]) > 0
        x, y = P[:, 0], P[:, 1]
        inside = front & (x >= 0) & (x < w - 1) & (y >= 0) & (y < h - 1)
        xi, yi = x[inside].astype(int), y[inside].astype(int)
        if self.f.grass_mask is not None:
            keep = self.f.grass_mask[yi, xi] > 0
            xi, yi = xi[keep], yi[keep]
        n = len(xi)
        if n == 0:
            return 0.0, 0.0, 0
        dist = self.f.distance_to_line_pixels()
        on = float(np.mean(dist[yi, xi] <= radius))
        # Share of detected straight-segment length that a projected marking
        # explains (raw white pixels would count kits, ad text and logos).
        canvas = np.zeros((h, w), np.uint8)
        canvas[yi, xi] = 255
        near = cv2.dilate(canvas, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(radius) + 3,) * 2)) > 0
        tot = hit = 0.0
        for l in self.lines:
            pts = l.samples(max(2, int(l.length / 4)))
            xs = np.clip(pts[:, 0].astype(int), 0, w - 1)
            ys = np.clip(pts[:, 1].astype(int), 0, h - 1)
            tot += l.length
            hit += l.length * float(np.mean(near[ys, xs]))
        explained = hit / tot if tot > 0 else 0.0
        return on, explained, n

    # -- hypothesis generation ---------------------------------------------
    def _ordered(self, fam: str) -> List[int]:
        idx = [i for i, l in enumerate(self.lines) if l.family == fam]
        idx = sorted(idx, key=lambda i: -self.lines[i].support_px)[: self.p.max_lines_per_family]
        cx, cy = self.f.grass_centroid
        def key(i):
            a, b, c = self.lines[i].homog
            if fam == FAMILY_Y:
                return -(a * cx + c) / b if abs(b) > 1e-9 else 0.0
            return -(b * cy + c) / a if abs(a) > 1e-9 else 0.0
        return sorted(idx, key=key)

    def line_hypotheses(self) -> np.ndarray:
        ys, xs = self._ordered(FAMILY_Y), self._ordered(FAMILY_X)
        if len(ys) < 2 or len(xs) < 2:
            return np.zeros((0, 3, 3))
        inter = {}
        for a in ys:
            for b in xs:
                inter[(a, b)] = _intersect(self.lines[a].homog, self.lines[b].homog)
        img, pit = [], []
        for a1, a2 in itertools.combinations(ys, 2):
            for b1, b2 in itertools.combinations(xs, 2):
                quad = [inter[(a1, b1)], inter[(a1, b2)], inter[(a2, b1)], inter[(a2, b2)]]
                if any(q is None for q in quad):
                    continue
                for yv1, yv2 in itertools.combinations(self.y_vals, 2):
                    for xv1, xv2 in itertools.combinations(self.x_vals, 2):
                        img.append(quad)
                        pit.append([(xv1, yv1), (xv2, yv1), (xv1, yv2), (xv2, yv2)])
        if not img:
            return np.zeros((0, 3, 3))
        H, ok = _batched_homography(np.array(img, float), np.array(pit, float), float(self.f.shape[1]))
        return H[ok]

    def circle_hypotheses(self) -> List[np.ndarray]:
        """Centre-circle views: ellipse + halfway line + touchline(s)."""
        if self.f.ellipse is None:
            return []
        C = self.f.conic
        L, W = self.g.length, self.g.width
        cy, R = W / 2, CENTRE_CIRCLE_RADIUS
        (ecx, ecy), _, _ = self.f.ellipse
        out = []
        ys = [i for i, l in enumerate(self.lines) if l.family == FAMILY_Y]
        for hi, hl in enumerate(self.lines):
            if hl.family != FAMILY_X:
                continue
            h = hl.homog
            pts = _line_conic(h, C)
            if len(pts) != 2:
                continue
            p_top, p_bot = sorted(pts, key=lambda p: p[1])
            above, below = [], []
            for i in ys:
                a, b, c = self.lines[i].homog
                if abs(b) < 1e-9:
                    continue
                yl = -(a * ecx + c) / b
                inter = _intersect(self.lines[i].homog, h)
                if inter is None:
                    continue
                (above if yl < min(p_top[1], ecy) else below if yl > max(p_bot[1], ecy) else []).append(inter)
            for t_top in [None] + above:
                for t_bot in [None] + below:
                    if t_top is None and t_bot is None:
                        continue
                    H = self._circle_homography(C, h, p_top, p_bot, t_top, t_bot, L, cy, R, W)
                    if H is not None:
                        out.append(H)
        return out

    @staticmethod
    def _circle_homography(C, h, p_top, p_bot, t_top, t_bot, L, cy, R, W):
        d = np.array([-h[1], h[0]])
        p0 = (np.asarray(p_top) + np.asarray(p_bot)) / 2
        obs = [(p_top, cy - R), (p_bot, cy + R)]
        if t_top is not None:
            obs.append((t_top, 0.0))
        if t_bot is not None:
            obs.append((t_bot, W))
        s = np.array([(np.asarray(p) - p0) @ d for p, _ in obs])
        Y = np.array([y for _, y in obs])
        # Y = (a s + b) / (c s + 1)  ->  a s + b - c s Y = Y
        M = np.stack([s, np.ones_like(s), -s * Y], axis=1)
        sol, *_ = np.linalg.lstsq(M, Y, rcond=None)
        a, b, c = sol
        den = c * s + 1
        if np.any(np.abs(den) < 1e-9):
            return None
        if np.max(np.abs((a * s + b) / den - Y)) > 1.0:
            return None
        vB = np.array([c * p0[0] - d[0], c * p0[1] - d[1], c])
        q = _tangent_points(vB, C)
        if len(q) != 2:
            return None
        q_left, q_right = sorted(q, key=lambda p: p[0])
        img = [p_top, p_bot, q_left, q_right] + [p for p, _ in obs[2:]]
        pit = [(L / 2, cy - R), (L / 2, cy + R), (L / 2 - R, cy), (L / 2 + R, cy)] + \
              [(L / 2, y) for _, y in obs[2:]]
        H, _ = cv2.findHomography(np.array(img, np.float64), np.array(pit, np.float64), 0)
        return H


# ──────────────────────────────────────────────────────────────────────────
# Single-frame calibration
# ──────────────────────────────────────────────────────────────────────────
@dataclass
class FrameCalibration:
    calibration: PitchCalibration
    labels: List[str] = field(default_factory=list)
    circle_used: bool = False
    circle_error_m: Optional[float] = None
    independent_features: int = 0
    method: str = "none"           # search | tracked | none
    model_on_lines: Optional[float] = None
    lines_explained: Optional[float] = None

    @property
    def validated(self) -> bool:
        return self.calibration.validated

    def to_dict(self) -> dict:
        d = self.calibration.to_dict()
        d.update({"labels": self.labels, "circle_used": self.circle_used,
                  "circle_error_m": None if self.circle_error_m is None else round(self.circle_error_m, 3),
                  "independent_features": self.independent_features, "method": self.method,
                  "model_on_lines": None if self.model_on_lines is None else round(self.model_on_lines, 3),
                  "lines_explained": None if self.lines_explained is None else round(self.lines_explained, 3)})
        return d


def _failed(geometry: PitchGeometry, reason: str) -> FrameCalibration:
    return FrameCalibration(PitchCalibration(geometry=geometry, reason=reason))


def _refine(matcher: _Matcher, H0: np.ndarray, tol0: float, method: str) -> FrameCalibration:
    """Relabel with H, refit with fit_pitch_homography; repeat."""
    g, p = matcher.g, matcher.p
    H = H0
    tol = tol0
    last: Optional[FrameCalibration] = None
    L, W = g.length, g.width
    for _ in range(3):
        a = matcher.assign(H[None], tol)
        if not a.valid[0]:
            break
        lines_spec, labels = [], []
        chosen = matcher.consistent_labels(a)
        for i, l in enumerate(matcher.lines):
            if i in chosen:
                name = matcher.model[chosen[i]].name
                lines_spec.append({"image": [list(l.p1), list(l.p2)], "line": name})
                labels.append(name)
        points_spec = []
        circle_used = bool(a.circle_ok[0]) and matcher.f.ellipse is not None
        if circle_used:
            C = matcher.f.conic
            Hinv = np.linalg.inv(H)
            # Tangents from the vanishing point of the Y=const lines touch the
            # circle on the halfway line; from that of the X=const lines, at
            # its two ends along the length.
            for vdir, names, key in (((1.0, 0.0, 0.0), ("centre_circle_halfway_low", "centre_circle_halfway_high"), 1),
                                     ((0.0, 1.0, 0.0), ("centre_circle_x0_side", "centre_circle_xL_side"), 0)):
                tp = _tangent_points(Hinv @ np.array(vdir), C)
                if len(tp) != 2:
                    circle_used = False
                    break
                proj, _ = _project(H, np.array(tp))
                order = np.argsort(proj[:, key])
                for k, nm in zip(order, names):
                    points_spec.append({"image": [float(tp[k][0]), float(tp[k][1])], "landmark": nm})
            if not circle_used:
                points_spec = []
        cal = fit_pitch_homography(g, points_spec, lines_spec)
        n_feat = len(set(labels)) + (2 if circle_used else 0)
        fc = FrameCalibration(cal, sorted(set(labels)), circle_used,
                              float(a.circle_err[0]) if circle_used else None, n_feat, method)
        if not cal.validated:
            if last is None:
                return fc
            break
        last = fc
        H = cal.homography
        tol = p.hypothesis_tol_m
    if last is None:
        return _failed(g, "no consistent line labelling")
    # Final independent checks on the accepted homography.
    if last.independent_features < p.min_independent_features:
        last.calibration.status = NOT_AVAILABLE
        last.calibration.reason = (f"only {last.independent_features} pitch features explained "
                                   f"(need {p.min_independent_features})")
        return last
    if last.circle_used:
        a = matcher.assign(last.calibration.homography[None], p.hypothesis_tol_m)
        last.circle_error_m = float(a.circle_err[0])
        if not last.circle_error_m < p.circle_tol_m:
            last.calibration.status = NOT_AVAILABLE
            last.calibration.reason = f"centre circle does not fit (mean error {last.circle_error_m:.2f} m)"
            return last
    a = matcher.assign(last.calibration.homography[None], p.hypothesis_tol_m)
    if not a.valid[0]:
        last.calibration.status = NOT_AVAILABLE
        last.calibration.reason = "homography maps the visible grass off the pitch"
        return last
    # Global check: the whole projected pitch model must sit on white lines,
    # and the white lines must be explained by the model.
    on, explained, n = matcher.coverage(last.calibration.homography)
    last.model_on_lines, last.lines_explained = on, explained
    if n < 50 or on < p.min_model_on_lines or explained < p.min_lines_explained:
        last.calibration.status = NOT_AVAILABLE
        last.calibration.reason = (f"projected pitch markings do not match the image "
                                   f"({on:.0%} on white lines, {explained:.0%} of white lines explained)")
    return last


def _signature(H: np.ndarray, feats: PitchFeatures) -> Optional[np.ndarray]:
    pts = feats.grass_samples if len(feats.grass_samples) else np.array([[0.0, 0.0]])
    P, _ = _project(H, pts)
    return P


def calibrate_frame(
    frame_bgr: Optional[np.ndarray] = None,
    geometry: Optional[PitchGeometry] = None,
    params: Optional[AutoCalibrationParams] = None,
    *,
    features: Optional[PitchFeatures] = None,
    previous_homography: Optional[np.ndarray] = None,
) -> FrameCalibration:
    """Calibrate one frame. With ``previous_homography`` the lines are first
    labelled by tracking; otherwise (or if tracking fails) a full search runs."""
    geometry = geometry or PitchGeometry()
    params = params or AutoCalibrationParams()
    feats = features if features is not None else extract_pitch_features(frame_bgr)
    if feats.grass_fraction < params.min_grass_fraction:
        return _failed(geometry, f"insufficient pitch visible ({feats.grass_fraction:.0%} grass): "
                                 "close-up or non-pitch shot")
    if not feats.lines and feats.ellipse is None:
        return _failed(geometry, "no pitch lines detected")
    matcher = _Matcher(geometry, feats, params)

    if previous_homography is not None:
        fc = _refine(matcher, previous_homography, params.track_tol_m, "tracked")
        if fc.validated:
            return fc

    n_y = sum(1 for l in feats.lines if l.family == FAMILY_Y)
    n_x = len(feats.lines) - n_y
    hyps = [matcher.line_hypotheses()]
    circ = matcher.circle_hypotheses()
    if circ:
        hyps.append(np.array(circ))
    H = np.concatenate([h for h in hyps if len(h)]) if any(len(h) for h in hyps) else np.zeros((0, 3, 3))
    if len(H) == 0:
        return _failed(geometry, f"not enough lines to form a hypothesis ({n_y} along-length, "
                                 f"{n_x} across-width{', centre circle' if feats.ellipse is not None else ''})")
    a = matcher.assign(H, params.hypothesis_tol_m)
    s = matcher.score(a)
    order = np.argsort(-s)
    candidates: List[FrameCalibration] = []
    seen: List[np.ndarray] = []
    for idx in order:
        if not np.isfinite(s[idx]) or len(seen) >= params.top_hypotheses:
            break
        sig = _signature(H[idx], feats)
        if any(np.max(np.hypot(*(sig - o).T)) < 1.0 for o in seen):
            continue
        seen.append(sig)
        candidates.append(_refine(matcher, H[idx], params.hypothesis_tol_m, "search"))
    good = [c for c in candidates if c.validated]
    if not good:
        reasons = Counter(c.calibration.reason for c in candidates if c.calibration.reason)
        why = reasons.most_common(1)[0][0] if reasons else "no plausible line labelling"
        return _failed(geometry, f"no verified labelling: {why}")
    good.sort(key=lambda c: (-c.independent_features, c.calibration.mean_residual_m or 0.0))
    best = good[0]
    best_sig = _signature(best.calibration.homography, feats)
    for other in good[1:]:
        if other.independent_features < best.independent_features:
            break
        o_sig = _signature(other.calibration.homography, feats)
        if np.max(np.hypot(*(best_sig - o_sig).T)) > params.ambiguity_margin_m:
            fc = _failed(geometry, "ambiguous: two different line labellings explain the frame equally well")
            fc.labels = best.labels
            return fc
    return best


# ──────────────────────────────────────────────────────────────────────────
# Video: shot boundaries, per-shot calibration, tracking
# ──────────────────────────────────────────────────────────────────────────
def _frame_histogram(frame_bgr: np.ndarray) -> np.ndarray:
    h, w = frame_bgr.shape[:2]
    small = cv2.resize(frame_bgr, (160, max(1, int(160 * h / w))), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [30, 16], [0, 180, 0, 256])
    cv2.normalize(hist, hist, 1.0, 0.0, cv2.NORM_L1)
    return hist


@dataclass
class Shot:
    index: int
    frame_start: int
    frame_end: int
    frames: int = 0
    calibrated: int = 0
    residuals: List[float] = field(default_factory=list)
    reasons: Counter = field(default_factory=Counter)

    def to_dict(self) -> dict:
        if self.calibrated == 0:
            status = NOT_AVAILABLE
        elif self.calibrated == self.frames:
            status = CALIBRATED
        else:
            status = PARTIAL
        return {
            "shot_index": self.index,
            "frame_start": self.frame_start,
            "frame_end": self.frame_end,
            "frames_processed": self.frames,
            "frames_calibrated": self.calibrated,
            "status": status,
            "validated": self.calibrated > 0,
            "mean_residual_m": round(float(np.mean(self.residuals)), 3) if self.residuals else None,
            "reasons": dict(self.reasons.most_common(5)),
        }


class AutoPitchCalibrator:
    """Per-frame automatic calibration over a video.

    Exposes the same read interface as ``PitchCalibrationSet``
    (``validated``, ``status``, ``reason``, ``calibration_for``, ``project``,
    ``to_dict``) so the pipeline treats manual and automatic calibration alike.
    Call ``update(frame_idx, frame)`` for each processed frame, in order.
    """

    def __init__(self, geometry: PitchGeometry, params: Optional[AutoCalibrationParams] = None):
        self.geometry = geometry
        self.params = params or AutoCalibrationParams()
        self.shots: List[Shot] = []
        self._by_frame: Dict[int, PitchCalibration] = {}
        self._prev_hist: Optional[np.ndarray] = None
        self._prev_H: Optional[np.ndarray] = None   # last verified homography in this shot
        self._since_good = 0                          # processed frames since it was verified
        self._since_search = 10 ** 9
        self.frames_processed = 0

    # -- update -------------------------------------------------------------
    def is_cut(self, frame_bgr: np.ndarray) -> bool:
        hist = _frame_histogram(frame_bgr)
        cut = self._prev_hist is None or \
            cv2.compareHist(self._prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA) > self.params.shot_cut_distance
        self._prev_hist = hist
        return cut

    def update(self, frame_idx: int, frame_bgr: Optional[np.ndarray]) -> FrameCalibration:
        if frame_bgr is None or getattr(frame_bgr, "size", 0) == 0:
            fc = _failed(self.geometry, "no frame image")
            self._record(frame_idx, fc, cut=False)
            return fc
        cut = self.is_cut(frame_bgr)
        if cut:
            self._prev_H = None
            self._since_search = 10 ** 9
        try:
            fc = self._calibrate(frame_bgr)
        except Exception as exc:  # one bad frame must not stop a whole match
            fc = _failed(self.geometry, f"calibration error on this frame: {type(exc).__name__}")
            self._prev_H = None
        self._record(frame_idx, fc, cut)
        return fc

    def _calibrate(self, frame_bgr: np.ndarray) -> FrameCalibration:
        feats = extract_pitch_features(frame_bgr)
        if self._prev_H is not None:
            # Track; calibrate_frame falls back to a full search if tracking fails.
            fc = calibrate_frame(geometry=self.geometry, params=self.params, features=feats,
                                 previous_homography=self._prev_H)
            if fc.method != "tracked":
                self._since_search = 0
        elif self._since_search >= self.params.research_interval or \
                feats.grass_fraction < self.params.min_grass_fraction or \
                (not feats.lines and feats.ellipse is None):
            # (close-ups and line-free frames return before any search)
            fc = calibrate_frame(geometry=self.geometry, params=self.params, features=feats)
            self._since_search = 0
        else:
            fc = _failed(self.geometry, "tracking lost; waiting before the next full search")
            self._since_search += 1
        # Keep the last verified homography for a few frames, so a frame lost
        # to occlusion or motion blur does not end tracking for the whole shot.
        if fc.validated:
            self._prev_H, self._since_good = fc.calibration.homography, 0
        else:
            self._since_good += 1
            if self._since_good > self.params.track_memory_frames:
                self._prev_H = None
        return fc

    def _record(self, frame_idx: int, fc: FrameCalibration, cut: bool) -> None:
        self.frames_processed += 1
        if cut or not self.shots:
            self.shots.append(Shot(len(self.shots), frame_idx, frame_idx))
        shot = self.shots[-1]
        shot.frame_end = frame_idx
        shot.frames += 1
        if fc.validated:
            shot.calibrated += 1
            shot.residuals.append(fc.calibration.mean_residual_m or 0.0)
            self._by_frame[frame_idx] = fc.calibration
        else:
            shot.reasons[fc.calibration.reason or "failed"] += 1

    # -- PitchCalibrationSet-compatible read interface ---------------------
    @property
    def validated(self) -> bool:
        return bool(self._by_frame)

    @property
    def frames_calibrated(self) -> int:
        return len(self._by_frame)

    @property
    def status(self) -> str:
        if not self._by_frame:
            return NOT_AVAILABLE
        return CALIBRATED if self.frames_calibrated == self.frames_processed else PARTIAL

    @property
    def reason(self) -> Optional[str]:
        if self.frames_processed == 0:
            return "no frames processed"
        reasons = Counter()
        for s in self.shots:
            reasons.update(s.reasons)
        if not reasons:
            return None
        top = "; ".join(f"{r} ({n} frames)" for r, n in reasons.most_common(3))
        return top if not self._by_frame else f"some frames not calibrated: {top}"

    def calibration_for(self, frame: int) -> Optional[PitchCalibration]:
        return self._by_frame.get(frame)

    def project(self, frame: int, x: float, y: float):
        cal = self._by_frame.get(frame)
        return cal.project(x, y) if cal else None

    def to_dict(self) -> dict:
        rate = self.frames_calibrated / self.frames_processed if self.frames_processed else 0.0
        return {
            "status": self.status,
            "validated": self.validated,
            "is_calibrated": self.validated,
            "reason": self.reason,
            "method": "auto_pitch_lines_homography",
            "assumptions": "main-stand broadcast view, goal A (X=0) on the left of the picture",
            "pitch_length_m": self.geometry.length,
            "pitch_width_m": self.geometry.width,
            "coordinate_frame": "canonical: X=0 goal A .. X=L goal B; Y=0 touchline left of a player facing goal B",
            "frames_processed": self.frames_processed,
            "frames_calibrated": self.frames_calibrated,
            "calibration_success_rate": round(rate, 4),
            "shots": [s.to_dict() for s in self.shots],
            "segments": [s.to_dict() for s in self.shots],
        }
