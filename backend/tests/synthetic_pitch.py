"""Render synthetic broadcast football frames with a known homography.

A pinhole camera stands on the main-stand side of the pitch (beyond the
Y=W touchline), so the picture follows the canonical convention of
``vision_core.pitch``: X grows to the right, the far touchline (Y=0) is at
the top. The true image->pitch homography is returned with every frame, so
tests can measure calibration error in metres. No real footage is used.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

import cv2
import numpy as np

from vision_core.pitch import (
    CENTRE_CIRCLE_RADIUS,
    PENALTY_SPOT_DISTANCE,
    PitchGeometry,
)


@dataclass
class Camera:
    target: Tuple[float, float]               # pitch point at the image centre
    position: Tuple[float, float, float] = (52.5, 68 + 35.0, 22.0)  # X, Y, height
    focal: float = 1100.0                     # pixels
    size: Tuple[int, int] = (1280, 720)       # width, height

    def pitch_to_image(self) -> np.ndarray:
        """Homography canonical metres -> pixels.

        World axes: X, Y on the pitch, Z pointing DOWN, which keeps (X, Y, Z)
        right-handed with the pitch's X-right / Y-towards-camera layout.
        """
        C = np.array([self.position[0], self.position[1], -self.position[2]])
        T = np.array([self.target[0], self.target[1], 0.0])
        z = T - C
        z /= np.linalg.norm(z)
        up = np.array([0.0, 0.0, -1.0])
        x = np.cross(z, up)
        x /= np.linalg.norm(x)
        y = np.cross(z, x)
        R = np.stack([x, y, z])
        t = -R @ C
        w, h = self.size
        K = np.array([[self.focal, 0, w / 2], [0, self.focal, h / 2], [0, 0, 1.0]])
        H = K @ np.column_stack([R[:, 0], R[:, 1], t])
        return H / H[2, 2]

    def image_to_pitch(self) -> np.ndarray:
        H = np.linalg.inv(self.pitch_to_image())
        return H / H[2, 2]


def _model_polylines(g: PitchGeometry) -> List[np.ndarray]:
    polys = [np.array(seg, float) for seg in g.lines().values()]
    L, W = g.length, g.width
    cy = W / 2
    t = np.linspace(0, 2 * np.pi, 361)
    polys.append(np.stack([L / 2 + CENTRE_CIRCLE_RADIUS * np.cos(t), cy + CENTRE_CIRCLE_RADIUS * np.sin(t)], 1))
    # Penalty arcs ("D"): the part of the 9.15 m circle outside each box.
    for spot_x, sign in ((PENALTY_SPOT_DISTANCE, 1), (L - PENALTY_SPOT_DISTANCE, -1)):
        tt = np.linspace(-np.pi, np.pi, 721)
        X = spot_x + CENTRE_CIRCLE_RADIUS * np.cos(tt)
        Y = cy + CENTRE_CIRCLE_RADIUS * np.sin(tt)
        keep = (X - 16.5) * sign > 0 if sign > 0 else (X - (L - 16.5)) * sign > 0
        polys.append(np.stack([X[keep], Y[keep]], 1))
    return polys


def render(camera: Camera, geometry: Optional[PitchGeometry] = None, *, players: int = 14,
           seed: int = 0, noise: float = 4.0, line_px: int = 3, grass_margin_m: float = 4.0,
           lines: bool = True) -> Tuple[np.ndarray, np.ndarray]:
    """Return (frame_bgr, true image->pitch homography)."""
    g = geometry or PitchGeometry()
    rng = np.random.default_rng(seed)
    w, h = camera.size
    Hp2i = camera.pitch_to_image()
    Hi2p = camera.image_to_pitch()
    xs, ys = np.meshgrid(np.arange(w) + 0.5, np.arange(h) + 0.5)
    pts = np.stack([xs.ravel(), ys.ravel(), np.ones(w * h)], 1) @ Hi2p.T
    wv = pts[:, 2]
    X = (pts[:, 0] / wv).reshape(h, w)
    Y = (pts[:, 1] / wv).reshape(h, w)
    ref = Hi2p @ [w / 2, h / 2, 1.0]  # the image centre looks at the pitch
    front = (wv * np.sign(ref[2]) > 0).reshape(h, w)
    on_grass = front & (X > -grass_margin_m) & (X < g.length + grass_margin_m) & \
        (Y > -grass_margin_m) & (Y < g.width + grass_margin_m)
    img = np.zeros((h, w, 3), np.float32)
    # Stands / ad boards: grey-blue with vertical texture.
    img[:] = (95, 80, 70)
    img[..., 0] += (np.arange(w) % 37 < 18)[None, :] * 25
    stripe = (np.floor(np.where(on_grass, X, 0) / 5.5).astype(int) % 2) == 0
    img[on_grass & stripe] = (45, 140, 50)
    img[on_grass & ~stripe] = (40, 118, 44)
    img = img.astype(np.uint8)
    if lines:
        for poly in _model_polylines(g):
            dense = []
            for a, b in zip(poly[:-1], poly[1:]):
                n = max(2, int(math.hypot(*(b - a)) / 0.25))
                dense.append(np.linspace(a, b, n))
            dense = np.concatenate(dense)
            ph = np.concatenate([dense, np.ones((len(dense), 1))], 1) @ Hp2i.T
            ok = ph[:, 2] > 0
            ip = ph[:, :2] / ph[:, 2:3]
            ip = ip[ok]
            ip = ip[(ip[:, 0] > -w) & (ip[:, 0] < 2 * w) & (ip[:, 1] > -h) & (ip[:, 1] < 2 * h)]
            if len(ip) > 1:
                cv2.polylines(img, [np.round(ip * 4).astype(np.int32)], False, (235, 238, 235),
                              line_px, cv2.LINE_AA, shift=2)
    # Players: upright boxes standing on random visible pitch points.
    colours = [(30, 30, 200), (240, 240, 240), (200, 120, 30), (20, 20, 20)]
    vis = np.argwhere(on_grass)
    for _ in range(players if len(vis) else 0):
        r, c = vis[rng.integers(len(vis))]
        foot = np.array([c, r], float)
        Xp, Yp = X[r, c], Y[r, c]
        p2 = Hp2i @ [Xp + 0.7, Yp, 1.0]
        scale = abs(p2[0] / p2[2] - foot[0]) / 0.7 + 1e-6  # pixels per metre here
        ph_, pw_ = int(1.8 * scale), max(3, int(0.55 * scale))
        col = colours[rng.integers(len(colours))]
        cv2.rectangle(img, (int(foot[0] - pw_ / 2), int(foot[1] - ph_)), (int(foot[0] + pw_ / 2), int(foot[1])),
                      col, -1)
    img = cv2.GaussianBlur(img, (3, 3), 0)
    if noise:
        img = np.clip(img.astype(np.float32) + rng.normal(0, noise, img.shape), 0, 255).astype(np.uint8)
    return img, Hi2p


def crowd_frame(size=(1280, 720), seed=0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    w, h = size
    img = rng.integers(40, 200, (h // 8, w // 8, 3)).astype(np.uint8)
    return cv2.resize(img, (w, h), interpolation=cv2.INTER_NEAREST)


def closeup_frame(size=(1280, 720), seed=0) -> np.ndarray:
    """Player close-up: a big shirt and face over blurred grass."""
    w, h = size
    img = np.zeros((h, w, 3), np.uint8)
    img[:] = (45, 130, 50)
    cv2.rectangle(img, (w // 3, h // 4), (2 * w // 3, h), (30, 30, 200), -1)
    cv2.circle(img, (w // 2, h // 5), h // 7, (140, 170, 210), -1)
    cv2.rectangle(img, (0, 0), (w, h // 6), (90, 80, 70), -1)
    rng = np.random.default_rng(seed)
    return np.clip(img + rng.normal(0, 4, img.shape), 0, 255).astype(np.uint8)


def pitch_error_m(H_est: np.ndarray, H_true: np.ndarray, frame_shape, g: Optional[PitchGeometry] = None):
    """Mean / max metres between estimated and true projections of on-pitch pixels."""
    g = g or PitchGeometry()
    h, w = frame_shape[:2]
    xs, ys = np.meshgrid(np.linspace(0, w - 1, 33), np.linspace(0, h - 1, 19))
    P = np.stack([xs.ravel(), ys.ravel(), np.ones(xs.size)], 1)
    t = P @ H_true.T
    e = P @ H_est.T
    ref = H_true @ [w / 2, h / 2, 1.0]
    ok = t[:, 2] * np.sign(ref[2]) > 0
    T = t[ok, :2] / t[ok, 2:3]
    E = e[ok, :2] / e[ok, 2:3]
    inside = (T[:, 0] >= 0) & (T[:, 0] <= g.length) & (T[:, 1] >= 0) & (T[:, 1] <= g.width)
    d = np.hypot(*(T[inside] - E[inside]).T)
    if d.size == 0:
        return float("nan"), float("nan")
    return float(d.mean()), float(d.max())
