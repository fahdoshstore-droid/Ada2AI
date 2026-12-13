"""Synthetic side-view RDL pose series with known ground truth (for tests only)."""
from __future__ import annotations

import math

import numpy as np

from physique.analysis.models import (
    ANKLE, EAR, ELBOW, FOOT, HEEL, HIP, KNEE, NOSE, SHOULDER, WRIST, PoseSeries,
)

# segment lengths in px (frame 720x1280)
LS, LT, LTO, NECK, ARM = 250.0, 260.0, 320.0, 80.0, 400.0


def _ease(u: float) -> float:
    return 0.5 * (1 - math.cos(math.pi * min(max(u, 0.0), 1.0)))


def make_rdl_series(
    *,
    reps: int = 3,
    hinge_deg: float = 60.0,
    knee_flex_deg: float = 20.0,
    down_s: float = 2.5,
    up_s: float = 1.5,
    pause_s: float = 0.3,
    top_lean: float = 3.0,
    lead_s: float = 1.2,
    gap_s: float = 0.5,
    tail_s: float = 1.2,
    fps: float = 30.0,
    facing: int = 1,
    side: str = "left",
    bar_off_bottom: float = 0.03,  # fraction of shoulder→ankle span in front of mid-foot at the bottom
    bar_drift_extra: float = 0.0,  # extra sideways wiggle (fraction of L)
    side_on: bool = True,
    vis: float = 0.99,
    low_vis_frac: float = 0.0,
    noise_px: float = 1.5,
    seed: int = 0,
    width: int = 720,
    height: int = 1280,
) -> PoseSeries:
    rng = np.random.default_rng(seed)
    # lean target over time
    segs: list[tuple[str, float]] = [("hold", lead_s)]
    for i in range(reps):
        segs += [("down", down_s), ("pause", pause_s), ("up", up_s)]
        segs.append(("hold", gap_s if i < reps - 1 else tail_s))
    times, f_prof = [], []
    t0 = 0.0
    for kind, dur in segs:
        n = int(round(dur * fps))
        for k in range(n):
            u = (k + 1) / n
            f = {"hold": 0.0, "down": _ease(u), "pause": 1.0, "up": 1.0 - _ease(u)}[kind]
            f_prof.append(f)
        times.extend(t0 + np.arange(n) / fps)
        t0 += n / fps
    t = np.arange(len(f_prof)) / fps
    f = np.array(f_prof)
    T = len(t)

    theta = np.radians(top_lean + (hinge_deg - top_lean) * f)
    kflex = np.radians(5.0 + (knee_flex_deg - 5.0) * f)
    fx = float(facing)
    A = np.array([360.0, 1100.0])
    foot_mid_x = A[0] + fx * 30.0
    a1 = 0.4 * kflex
    K = A + LS * np.stack([fx * np.sin(a1), -np.cos(a1)], axis=1)
    a2 = a1 - kflex
    H = K + LT * np.stack([fx * np.sin(a2), -np.cos(a2)], axis=1)
    S = H + LTO * np.stack([fx * np.sin(theta), -np.cos(theta)], axis=1)
    psi = theta * 0.9 + np.radians(15.0)
    E = S + NECK * np.stack([fx * np.sin(psi), -np.cos(psi)], axis=1)
    Lspan = float(np.linalg.norm(S[0] - A))
    wig = bar_drift_extra * Lspan * np.sin(2 * math.pi * f) * (f > 0)
    Wx = foot_mid_x + fx * (bar_off_bottom * Lspan * f + wig)
    dx = Wx - S[:, 0]
    Wy = S[:, 1] + np.sqrt(np.maximum(ARM**2 - dx**2, 1.0))
    W = np.stack([Wx, Wy], axis=1)

    lm = np.zeros((T, 33, 4))
    other = "right" if side == "left" else "left"
    sep = (0.12 if side_on else 0.9) * LTO

    def put(idx: int, p: np.ndarray, v: float) -> None:
        lm[:, idx, 0] = (p[:, 0] + rng.normal(0, noise_px, T)) / width
        lm[:, idx, 1] = (p[:, 1] + rng.normal(0, noise_px, T)) / height
        lm[:, idx, 3] = v

    heel = np.tile(A + np.array([-fx * 40.0, 15.0]), (T, 1))
    foot = np.tile(A + np.array([fx * 100.0, 15.0]), (T, 1))
    ank = np.tile(A, (T, 1))
    for s, v, dxs in ((side, vis, 0.0), (other, min(vis, 0.55), sep * (-fx))):
        off = np.array([dxs, 0.0])
        put({"left": 7, "right": 8}[s], E + off, v)
        put({"left": 11, "right": 12}[s], S + off, v)
        put({"left": 13, "right": 14}[s], (S + W) / 2 + off, v)
        put({"left": 15, "right": 16}[s], W + off, v)
        put({"left": 23, "right": 24}[s], H + off, v)
        put({"left": 25, "right": 26}[s], K + off, v)
        put({"left": 27, "right": 28}[s], ank + off, v)
        put({"left": 29, "right": 30}[s], heel + off, v)
        put({"left": 31, "right": 32}[s], foot + off, v)
    put(NOSE, E + np.array([fx * 20.0, 10.0]), vis)

    if low_vis_frac > 0:
        bad = rng.random(T) < low_vis_frac
        lm[bad, :, 3] = 0.1

    return PoseSeries(
        t=t, lm=lm, fps=fps, width=width, height=height,
        frame_idx=np.arange(T), source_fps=fps, total_frames=T,
    )
