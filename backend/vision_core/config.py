"""
VisionConfig — Unified configuration for the Sports Vision Pipeline

Single source of truth for all vision parameters.
"""

import os
import torch
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional


def _env_float(name: str, default: float) -> float:
    """Read a float setting from the environment, falling back on bad input."""
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _detect_device() -> str:
    """Detect best available compute device. Priority: MPS > CUDA > CPU."""
    if torch.backends.mps.is_available() and torch.backends.mps.is_built():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


# ── COCO Class Mapping (validated) ──────────────────────
class COCOClasses:
    """COCO dataset class IDs. Validated against ultralytics COCO mapping."""
    PERSON = 0
    BICYCLE = 1
    CAR = 2
    MOTORCYCLE = 3
    BUS = 5
    TRAIN = 6
    TRUCK = 7
    SPORTS_BALL = 32  # Fixed: was 37 in legacy code (37 = cell phone)
    TENNIS_RACKET = 43
    FRISBEE = 29
    BASEBALL_BAT = 34
    BASEBALL_GLOVE = 35
    SKATEBOARD = 36
    SURFBOARD = 40
    SKIS = 30
    SNOWBOARD = 31
    KITE = 38

    @classmethod
    def sports_relevant(cls) -> list[int]:
        """Classes relevant to sports analysis."""
        return [
            cls.PERSON,
            cls.SPORTS_BALL,
            cls.TENNIS_RACKET,
            cls.FRISBEE,
            cls.BASEBALL_BAT,
            cls.BASEBALL_GLOVE,
            cls.SKATEBOARD,
            cls.SURFBOARD,
        ]


@dataclass
class VisionConfig:
    """Unified configuration for the Sports Vision Pipeline."""

    # ── Model ──────────────────────────────────
    model_size: str = "n"              # n(nano) s(small) m(medium) l(large) x(xlarge)
    model_name: str = "yolo11"         # yolo11 (latest stable)
    confidence_threshold: float = 0.4  # Detection confidence
    iou_threshold: float = 0.45        # NMS IoU threshold

    # ── Device ────────────────────────────────
    device: str = field(default_factory=_detect_device)

    # ── Tracking ──────────────────────────────
    tracking_backend: str = "bytetrack"  # bytetrack (default) | botsort
    track_buffer: int = 30              # Frames to keep lost tracks
    match_thresh: float = 0.8          # Matching threshold for tracker

    # ── Pose ──────────────────────────────────
    pose_enabled: bool = False         # Enable pose estimation
    pose_model_size: str = "n"         # Pose model size

    # ── Segmentation ──────────────────────────
    segmentation_enabled: bool = False  # Enable instance segmentation

    # ── Frame Processing ──────────────────────
    frame_stride: int = 1              # Process every N frames
    max_frames: Optional[int] = None   # Max frames to process (None = all)

    # ── Output ────────────────────────────────
    # Legacy constant. No longer used for speed/distance: physical metrics
    # are computed only from homography-projected pitch coordinates.
    pixels_per_meter: float = 100.0

    # ── Pitch geometry & match orientation ───
    # Pitch size in metres (env: PITCH_LENGTH_M / PITCH_WIDTH_M).
    pitch_length_m: float = field(default_factory=lambda: _env_float("PITCH_LENGTH_M", 105.0))
    pitch_width_m: float = field(default_factory=lambda: _env_float("PITCH_WIDTH_M", 68.0))
    # Labelled pitch landmarks/lines per frame range (see vision_core.pitch).
    # None -> pitch coordinates and physical metrics are NOT_AVAILABLE.
    pitch_calibration: Optional[dict] = None
    # Without a manual calibration, detect and label pitch lines per shot
    # (vision_core.pitch_auto). Frames that fail verification stay NOT_AVAILABLE.
    auto_pitch_calibration: bool = True
    # Ball: tiled (slicing-aided) detection with the same model, then a ball
    # track that links detections and fills gaps up to this many seconds.
    ball_tiled_detection: bool = True
    ball_tile_confidence: float = 0.15
    ball_max_gap_seconds: float = 0.5
    # Seconds (video time) at which the second half starts; None = one period.
    second_half_start_seconds: Optional[float] = None
    # True if team 1 attacks the canonical X=L goal in the first half.
    # None -> inferred from team positions (reported as inferred).
    team1_attacks_positive_x_first_half: Optional[bool] = None
    # Team clustering uses kit colours seen in the first N seconds.
    team_fit_window_seconds: float = 90.0
    save_detections: bool = True       # Save detection JSON

    # ── Classes ───────────────────────────────
    detect_classes: list[int] = field(
        default_factory=lambda: [COCOClasses.PERSON, COCOClasses.SPORTS_BALL]
    )

    @property
    def detection_model_path(self) -> str:
        """Resolve bundled weights independently of the process cwd.

        The API is commonly started from the repository root (or by a
        process manager), while the weights live beside ``backend/main.py``.
        Returning the existing absolute asset path prevents an accidental
        network download in production.
        """
        filename = f"{self.model_name}{self.model_size}.pt"
        bundled = Path(__file__).resolve().parents[1] / filename
        return str(bundled) if bundled.exists() else filename

    @property
    def pose_model_path(self) -> str:
        filename = f"{self.model_name}{self.pose_model_size}-pose.pt"
        bundled = Path(__file__).resolve().parents[1] / filename
        return str(bundled) if bundled.exists() else filename

    @property
    def seg_model_path(self) -> str:
        filename = f"{self.model_name}{self.pose_model_size}-seg.pt"
        bundled = Path(__file__).resolve().parents[1] / filename
        return str(bundled) if bundled.exists() else filename

    def __post_init__(self):
        if self.model_size not in ("n", "s", "m", "l", "x"):
            raise ValueError(f"Invalid model_size: {self.model_size}")
        if self.tracking_backend not in ("bytetrack", "botsort"):
            raise ValueError(f"Invalid tracking_backend: {self.tracking_backend}")
        if self.pitch_length_m <= 0 or self.pitch_width_m <= 0:
            raise ValueError("pitch dimensions must be positive")
        if self.pitch_width_m > self.pitch_length_m:
            raise ValueError("pitch_width_m must not exceed pitch_length_m")
