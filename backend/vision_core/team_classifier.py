"""Conservative jersey-colour team assignment from existing person crops.

FIX (2026-11-05): the previous version filtered torso pixels with
``saturation >= 45``, which silently dropped low-saturation WHITE kits, so a
red-vs-white match collapsed both teams into one cluster (e.g. Ettifaq/Muharraq
produced a bogus 277/30 split). This version:

  * keeps the saturated red-hue path (red kits are still recognised),
  * adds a dedicated achromatic/bright path for WHITE kits (low saturation +
    high value), tolerating floodlight brightness and shadowed whites,
  * only samples the player TORSO (upper-middle crop), never the full box,
  * returns an explicit UNKNOWN state instead of forcing a team when the torso
    colour evidence is insufficient or ambiguous.

This is a heuristic signal — anonymous red/white grouping, never a verified
club identity.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Tuple

import cv2
import numpy as np


class JerseyColorTeamClassifier:
    """Classify torso colour into anonymous red / white / unknown."""

    # ── tuning (OpenCV HSV: H in [0,180], S,V in [0,255]) ──
    SAT_MIN = 45          # saturated-pixel threshold (chromatic)
    RED_HUE_LO = 10       # red hue lower bound (0-10 deg)
    RED_HUE_HI = 170      # red hue upper bound (170-180 deg; wraps to 0)
    WHITE_SAT_MAX = 40    # white = low saturation
    WHITE_VAL_MIN = 140   # white = bright (tolerates shadowed white)
    COLOR_FRAC = 0.16     # min fraction of torso pixels to assign a colour
    MIN_PIXELS = 60       # min accumulated torso pixels to classify a track

    def __init__(self, min_samples: int = 4):
        self.min_samples = min_samples
        self._red = defaultdict(int)     # track_id -> red pixel count
        self._white = defaultdict(int)   # track_id -> white pixel count
        self._total = defaultdict(int)   # track_id -> total torso pixels seen

    # ── torso crop (upper-middle of the player, not the full box) ──
    def _torso_crop(self, frame: np.ndarray, bbox: list) -> np.ndarray:
        height, width = frame.shape[:2]
        x1, y1, x2, y2 = [int(max(0, value)) for value in bbox]
        x1, x2 = min(x1, width - 1), min(x2, width)
        y1, y2 = min(y1, height - 1), min(y2, height)
        if x2 <= x1 or y2 <= y1:
            return np.empty((0, 0, 3), dtype=np.uint8)
        # upper-middle band = chest/torso (15%..62% of box height)
        return frame[
            y1 + int((y2 - y1) * 0.15): y1 + int((y2 - y1) * 0.62),
            x1 + int((x2 - x1) * 0.22): x1 + int((x2 - x1) * 0.78),
        ]

    def add_detection(self, frame: np.ndarray, bbox: list, track_id: int) -> None:
        if track_id < 0 or frame is None:
            return
        crop = self._torso_crop(frame, bbox)
        if crop.size == 0:
            return
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV).reshape(-1, 3)
        h = hsv[:, 0].astype(np.float32)
        s = hsv[:, 1].astype(np.float32)
        v = hsv[:, 2].astype(np.float32)

        red = (s >= self.SAT_MIN) & ((h <= self.RED_HUE_LO) | (h >= self.RED_HUE_HI))
        white = (s < self.WHITE_SAT_MAX) & (v >= self.WHITE_VAL_MIN)

        self._red[track_id] += int(red.sum())
        self._white[track_id] += int(white.sum())
        self._total[track_id] += int(h.shape[0])

    def classify(self) -> Tuple[Dict[int, int], dict]:
        assignments: Dict[int, int] = {}
        red_count = white_count = unknown_count = 0
        for tid, total in self._total.items():
            if total < self.MIN_PIXELS:
                unknown_count += 1
                continue
            red_r = self._red[tid] / total
            white_r = self._white[tid] / total
            if red_r >= self.COLOR_FRAC and red_r > white_r:
                assignments[tid] = 1
                red_count += 1
            elif white_r >= self.COLOR_FRAC and white_r > red_r:
                assignments[tid] = 2
                white_count += 1
            else:
                unknown_count += 1

        info = {
            "method": "jersey_torso_colour_rule_red_white",
            "provenance": "heuristic",
            "red_count": red_count,
            "white_count": white_count,
            "unknown_count": unknown_count,
            "tracks_considered": len(self._total),
            "fallback_used": False,
            "note": (
                "Anonymous red/white torso grouping; UNKNOWN returned when torso "
                "colour evidence is insufficient or ambiguous; not club identity."
            ),
            "validation_status": "not_validated_without_ground_truth",
            "validation_note": "No frame-level team labels were supplied.",
        }
        return assignments, info

    @staticmethod
    def _status(reason: str) -> dict:
        """Compatibility helper (kept for callers that expect a status dict)."""
        return {
            "method": "unknown",
            "provenance": "heuristic",
            "confidence": 0.0,
            "tracks_considered": 0,
            "cluster_sizes": [],
            "fallback_used": True,
            "reason": reason,
            "note": "Torso colour evidence insufficient; team labels remain anonymous.",
            "validation_status": "not_validated_without_ground_truth",
        }
