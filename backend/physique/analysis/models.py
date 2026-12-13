from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

# MediaPipe pose landmark indices (33-point model).
NOSE = 0
EAR = {"left": 7, "right": 8}
SHOULDER = {"left": 11, "right": 12}
ELBOW = {"left": 13, "right": 14}
WRIST = {"left": 15, "right": 16}
HIP = {"left": 23, "right": 24}
KNEE = {"left": 25, "right": 26}
ANKLE = {"left": 27, "right": 28}
HEEL = {"left": 29, "right": 30}
FOOT = {"left": 31, "right": 32}


@dataclass
class PoseSeries:
    """Per-frame pose landmarks for one video.

    ``lm`` is (T, 33, 4): x, y (normalised 0..1 of the *processed* frame), z, visibility.
    Rows are only the frames that were analysed (``frame_idx`` maps back to the source).
    """

    t: np.ndarray  # (T,) seconds
    lm: np.ndarray  # (T, 33, 4)
    fps: float  # effective analysed frame-rate
    width: int  # processed frame size in px
    height: int
    frame_idx: np.ndarray  # (T,) index of each row in the source video
    source_fps: float = 0.0
    total_frames: int = 0


@dataclass
class AnalysisResult:
    """JSON-serialisable ``report`` plus the arrays the renderer needs."""

    report: dict[str, Any]
    signals: dict[str, np.ndarray] = field(default_factory=dict)
