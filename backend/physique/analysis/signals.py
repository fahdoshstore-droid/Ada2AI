"""Small numpy-only signal helpers (no scipy dependency)."""
from __future__ import annotations

import numpy as np


def interp_nan(x: np.ndarray) -> np.ndarray:
    """Linearly fill NaNs; leading/trailing NaNs take the nearest valid value."""
    x = np.asarray(x, dtype=float).copy()
    bad = ~np.isfinite(x)
    if bad.all():
        return x
    if bad.any():
        idx = np.arange(len(x))
        x[bad] = np.interp(idx[bad], idx[~bad], x[~bad])
    return x


def smooth(x: np.ndarray, win: int, passes: int = 2) -> np.ndarray:
    """Centred moving average (edge-padded), applied ``passes`` times (≈ gaussian)."""
    x = interp_nan(x)
    win = max(1, int(win) | 1)  # force odd
    if win == 1 or len(x) < 3:
        return x
    pad = win // 2
    k = np.ones(win) / win
    for _ in range(passes):
        xp = np.pad(x, pad, mode="edge")
        x = np.convolve(xp, k, mode="valid")
    return x


def angle_at(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Interior angle (degrees) at point ``b`` for arrays of 2-D points (T, 2)."""
    v1 = a - b
    v2 = c - b
    n1 = np.linalg.norm(v1, axis=-1)
    n2 = np.linalg.norm(v2, axis=-1)
    denom = np.where(n1 * n2 == 0, np.nan, n1 * n2)
    cos = np.clip(np.sum(v1 * v2, axis=-1) / denom, -1.0, 1.0)
    return np.degrees(np.arccos(cos))


def local_maxima(x: np.ndarray) -> np.ndarray:
    """Indices of strict-then-plateau local maxima (first index of a plateau)."""
    if len(x) < 3:
        return np.array([], dtype=int)
    d = np.diff(x)
    out = []
    i = 1
    n = len(x)
    while i < n - 1:
        if d[i - 1] > 0:
            j = i
            while j < n - 1 and d[j] == 0:
                j += 1
            if j < n - 1 and d[j] < 0:
                out.append(i)
            i = j + 1  # always advance
        else:
            i += 1
    return np.array(out, dtype=int)
