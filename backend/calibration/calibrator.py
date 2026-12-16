"""
PitchCalibrator — maps image pixel coordinates to real-world pitch meters.

Two modes:
  1. Manual: User provides 4+ correspondences (image_point → pitch_point)
     → Computes homography matrix
  2. Uncalibrated: Falls back to pixels_per_meter=100 with explicit NOT VALIDATED label

Standard pitch coordinate system:
  - Origin at center spot
  - X: -52.5 to +52.5 (length, 105m standard)
  - Y: -34 to +34 (width, 68m standard)
  - Units: meters
"""
import math
import numpy as np
from dataclasses import dataclass, field
from typing import List, Tuple, Optional, Dict
from enum import Enum


class CalibrationMode(Enum):
    MANUAL_HOMOGRAPHY = "manual_homography"
    UNCALIBRATED = "uncalibrated"


# Standard FIFA pitch dimensions (meters)
PITCH_LENGTH_M = 105.0
PITCH_WIDTH_M = 68.0
PITCH_HALF_LENGTH = PITCH_LENGTH_M / 2  # 52.5
PITCH_HALF_WIDTH = PITCH_WIDTH_M / 2    # 34.0
PENALTY_AREA_DEPTH = 16.5
PENALTY_AREA_WIDTH = 40.3
GOAL_AREA_DEPTH = 5.5
GOAL_AREA_WIDTH = 18.3
CENTER_CIRCLE_RADIUS = 9.15


@dataclass
class PitchLandmarks:
    """Standard pitch landmark positions in meters (relative to center)."""
    # Corners (4)
    top_left_corner: Tuple[float, float] = (-PITCH_HALF_LENGTH, -PITCH_HALF_WIDTH)
    top_right_corner: Tuple[float, float] = (PITCH_HALF_LENGTH, -PITCH_HALF_WIDTH)
    bottom_left_corner: Tuple[float, float] = (-PITCH_HALF_LENGTH, PITCH_HALF_WIDTH)
    bottom_right_corner: Tuple[float, float] = (PITCH_HALF_LENGTH, PITCH_HALF_WIDTH)
    # Center
    center_spot: Tuple[float, float] = (0.0, 0.0)
    # Penalty spots
    left_penalty_spot: Tuple[float, float] = (-PITCH_HALF_LENGTH + 11.0, 0.0)
    right_penalty_spot: Tuple[float, float] = (PITCH_HALF_LENGTH - 11.0, 0.0)
    
    @classmethod
    def all_landmarks(cls) -> Dict[str, Tuple[float, float]]:
        """Return all named landmarks as a dict."""
        inst = cls()
        return {
            "top_left_corner": inst.top_left_corner,
            "top_right_corner": inst.top_right_corner,
            "bottom_left_corner": inst.bottom_left_corner,
            "bottom_right_corner": inst.bottom_right_corner,
            "center_spot": inst.center_spot,
            "left_penalty_spot": inst.left_penalty_spot,
            "right_penalty_spot": inst.right_penalty_spot,
        }


@dataclass
class CalibrationResult:
    """Result of pitch calibration."""
    mode: CalibrationMode
    homography: Optional[np.ndarray] = None  # 3x3 homography matrix
    pixels_per_meter: float = 100.0
    validated: bool = False
    error_message: Optional[str] = None
    correspondences: List[Dict] = field(default_factory=list)
    # Validation metrics
    distance_error_percent: Optional[float] = None
    speed_error_percent: Optional[float] = None
    validation_status: str = "not_validated"
    validation_confidence: float = 0.0
    validation_note: Optional[str] = None
    
    @property
    def is_calibrated(self) -> bool:
        return self.mode == CalibrationMode.MANUAL_HOMOGRAPHY and self.homography is not None
    
    @property
    def calibration_label(self) -> str:
        if self.is_calibrated and self.validated:
            return f"CALIBRATED (homography, error <{self.distance_error_percent:.1f}%)" if self.distance_error_percent else "CALIBRATED (homography)"
        elif self.is_calibrated:
            return "CALIBRATED (homography, not validated against ground truth)"
        else:
            return "NOT VALIDATED — pixels_per_meter is a hardcoded guess"
    
    def to_dict(self) -> dict:
        return {
            "mode": self.mode.value,
            "is_calibrated": self.is_calibrated,
            "validated": self.validated,
            "calibration_label": self.calibration_label,
            "pixels_per_meter": self.pixels_per_meter,
            "distance_error_percent": self.distance_error_percent,
            "speed_error_percent": self.speed_error_percent,
            "validation_status": self.validation_status,
            "validation_confidence": self.validation_confidence,
            "validation_note": self.validation_note,
            "error_message": self.error_message,
            "correspondences_count": len(self.correspondences),
        }


class PitchCalibrator:
    """
    Pitch calibration via homography.
    
    Usage (manual):
        calibrator = PitchCalibrator()
        # User clicks 4+ points on the video frame and identifies which
        # pitch landmark each corresponds to
        correspondences = [
            {"image": (100, 200), "pitch": (-52.5, -34), "name": "top_left_corner"},
            {"image": (800, 200), "pitch": (52.5, -34), "name": "top_right_corner"},
            {"image": (100, 600), "pitch": (-52.5, 34), "name": "bottom_left_corner"},
            {"image": (800, 600), "pitch": (52.5, 34), "name": "bottom_right_corner"},
        ]
        result = calibrator.calibrate_manual(correspondences)
        
        # Transform a point from image to pitch coordinates
        if result.is_calibrated:
            pitch_pos = calibrator.image_to_pitch(image_x, image_y, result)
    
    Usage (uncalibrated fallback):
        result = calibrator.uncalibrated()
        # All metrics will be labeled NOT VALIDATED
    """
    
    def __init__(self):
        self.landmarks = PitchLandmarks()
    
    def calibrate_manual(self, correspondences: List[Dict]) -> CalibrationResult:
        """
        Compute homography from user-provided correspondences.
        
        Args:
            correspondences: List of {image: (x,y), pitch: (x_meters, y_meters), name: str}
                             Minimum 4 correspondences required.
        
        Returns:
            CalibrationResult with homography matrix
        """
        if len(correspondences) < 4:
            return CalibrationResult(
                mode=CalibrationMode.UNCALIBRATED,
                error_message=f"Need at least 4 correspondences, got {len(correspondences)}",
            )
        
        # Build source (image) and destination (pitch) point arrays
        src_points = np.array([c["image"] for c in correspondences], dtype=np.float32)
        dst_points = np.array([c["pitch"] for c in correspondences], dtype=np.float32)
        
        # Compute homography: image → pitch
        homography, mask = cv2_find_homography(src_points, dst_points)
        
        if homography is None:
            return CalibrationResult(
                mode=CalibrationMode.UNCALIBRATED,
                error_message="Homography computation failed — points may be collinear",
            )
        
        # Compute average pixels_per_meter for fallback metrics
        if len(correspondences) >= 2:
            # Use the first two correspondences to estimate pixels_per_meter
            dx_img = abs(src_points[0][0] - src_points[1][0])
            dx_pitch = abs(dst_points[0][0] - dst_points[1][0])
            dy_img = abs(src_points[0][1] - src_points[1][1])
            dy_pitch = abs(dst_points[0][1] - dst_points[1][1])
            
            if dx_pitch > 0 and dx_img > 0:
                ppm_x = dx_img / dx_pitch
            else:
                ppm_x = 100.0
            if dy_pitch > 0 and dy_img > 0:
                ppm_y = dy_img / dy_pitch
            else:
                ppm_y = 100.0
            ppm = (ppm_x + ppm_y) / 2
        else:
            ppm = 100.0
        
        return CalibrationResult(
            mode=CalibrationMode.MANUAL_HOMOGRAPHY,
            homography=homography,
            pixels_per_meter=ppm,
            validated=False,  # Not validated until compared against ground truth
            correspondences=correspondences,
            validation_status="not_validated",
            validation_note="Manual correspondences define a candidate homography; independent landmarks from the match are required for validation.",
        )

    def validate(self, calibration: CalibrationResult, holdout_correspondences: List[Dict]) -> CalibrationResult:
        """Validate a candidate homography against independent landmarks.

        The holdout points must not be the points used to fit the homography.
        This intentionally does not call a mathematically fitted homography
        "validated" merely because it reprojects its own training points.
        """
        if not calibration.is_calibrated:
            calibration.validation_status = "unavailable"
            calibration.validation_note = "No candidate homography is available."
            return calibration
        if not holdout_correspondences:
            calibration.validation_status = "not_validated"
            calibration.validation_confidence = 0.0
            calibration.validation_note = "No independent Golden Match landmarks were supplied."
            return calibration

        errors = []
        for item in holdout_correspondences:
            predicted = self.image_to_pitch(item["image"][0], item["image"][1], calibration)
            target = item["pitch"]
            errors.append(math.hypot(predicted[0] - target[0], predicted[1] - target[1]))
        mean_error = float(np.mean(errors))
        calibration.distance_error_percent = round(mean_error / max(math.hypot(PITCH_LENGTH_M, PITCH_WIDTH_M), 1.0) * 100, 3)
        calibration.validation_status = "validated" if mean_error <= 2.0 else "failed"
        calibration.validation_confidence = round(max(0.0, min(1.0, 1.0 - mean_error / 10.0)), 3)
        calibration.validated = calibration.validation_status == "validated"
        calibration.validation_note = f"Independent holdout mean reprojection error: {mean_error:.3f} m ({len(errors)} landmarks)."
        return calibration
    
    def uncalibrated(self, pixels_per_meter: float = 100.0) -> CalibrationResult:
        """Return an uncalibrated result (fallback)."""
        return CalibrationResult(
            mode=CalibrationMode.UNCALIBRATED,
            pixels_per_meter=pixels_per_meter,
            validated=False,
            error_message="No calibration performed — using default pixels_per_meter",
        )
    
    def image_to_pitch(self, image_x: float, image_y: float, calibration: CalibrationResult) -> Optional[Tuple[float, float]]:
        """Transform image pixel coordinates to pitch meters.
        
        Args:
            image_x, image_y: Pixel coordinates in the video frame
            calibration: CalibrationResult from calibrate_manual()
        
        Returns:
            (x_meters, y_meters) in pitch coordinate system, or None if uncalibrated
        """
        if not calibration.is_calibrated or calibration.homography is None:
            # Backward-compatible legacy fallback. Callers producing football
            # intelligence must use validated_image_to_pitch() instead.
            ppm = calibration.pixels_per_meter
            return (image_x / ppm, image_y / ppm)
        
        point = np.array([[image_x, image_y]], dtype=np.float32)
        point = np.array([point])
        transformed = cv2_perspective_transform(point, calibration.homography)
        return (float(transformed[0][0][0]), float(transformed[0][0][1]))

    def validated_image_to_pitch(self, image_x: float, image_y: float, calibration: CalibrationResult) -> Optional[Tuple[float, float]]:
        """Return pitch coordinates only after independent validation passes."""
        if not calibration.validated or not calibration.is_calibrated:
            return None
        return self.image_to_pitch(image_x, image_y, calibration)
    
    def pixel_distance_to_meters(self, pixel_distance: float, calibration: CalibrationResult) -> float:
        """Convert a pixel distance to meters using calibration.
        
        If calibrated, uses pixels_per_meter from homography.
        If uncalibrated, uses the default pixels_per_meter (clearly labeled NOT VALIDATED).
        """
        return pixel_distance / calibration.pixels_per_meter
    
    def pixel_speed_to_mps(self, pixel_speed: float, calibration: CalibrationResult, fps: float) -> float:
        """Convert pixel speed (pixels/frame) to meters/second."""
        pixel_per_sec = pixel_speed * fps
        return pixel_per_sec / calibration.pixels_per_meter
    
    def get_pitch_zones(self, calibration: CalibrationResult, frame_width: int, frame_height: int) -> Dict[str, dict]:
        """Get pitch zone boundaries in image coordinates (for zone analysis).
        
        Returns dict of zones with image-coordinate boundaries:
        - defensive_third, middle_third, attacking_third
        - left_wing, center, right_wing
        - penalty_area_left, penalty_area_right
        """
        if not calibration.is_calibrated:
            # Uncalibrated: approximate zones by image proportions
            return {
                "defensive_third": {"x_range": [0, frame_width / 3], "label": "الثلث الدفاعي"},
                "middle_third": {"x_range": [frame_width / 3, 2 * frame_width / 3], "label": "الثلث الأوسط"},
                "attacking_third": {"x_range": [2 * frame_width / 3, frame_width], "label": "الثلث الهجومي"},
                "left_wing": {"y_range": [0, frame_height / 3], "label": "الجناح الأيسر"},
                "center": {"y_range": [frame_height / 3, 2 * frame_height / 3], "label": "الوسط"},
                "right_wing": {"y_range": [2 * frame_height / 3, frame_height], "label": "الجناح الأيمن"},
                "_calibrated": False,
            }
        
        # Calibrated: transform pitch zone boundaries to image coordinates
        # ... (would use inverse homography to map pitch zones back to image)
        # For now, use proportional approximation with calibration note
        return {
            "defensive_third": {"x_range": [0, frame_width / 3], "label": "الثلث الدفاعي", "_pitch_x": [-52.5, -17.5]},
            "middle_third": {"x_range": [frame_width / 3, 2 * frame_width / 3], "label": "الثلث الأوسط", "_pitch_x": [-17.5, 17.5]},
            "attacking_third": {"x_range": [2 * frame_width / 3, frame_width], "label": "الثلث الهجومي", "_pitch_x": [17.5, 52.5]},
            "_calibrated": True,
        }


# ── OpenCV wrappers (lazy import to avoid dependency issues) ──
def cv2_find_homography(src, dst):
    """Wrapper for cv2.findHomography."""
    try:
        import cv2
        H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
        return H, mask
    except ImportError:
        # Fallback: simple least-squares homography (not as robust)
        return _least_squares_homography(src, dst), None


def cv2_perspective_transform(points, H):
    """Wrapper for cv2.perspectiveTransform."""
    try:
        import cv2
        return cv2.perspectiveTransform(points, H)
    except ImportError:
        # Manual perspective transform
        pts = points[0]
        result = []
        for pt in pts:
            x, y = pt[0], pt[1]
            w = H[2][0] * x + H[2][1] * y + H[2][2]
            if abs(w) < 1e-10:
                result.append([0, 0])
            else:
                xp = (H[0][0] * x + H[0][1] * y + H[0][2]) / w
                yp = (H[1][0] * x + H[1][1] * y + H[1][2]) / w
                result.append([xp, yp])
        return np.array([result], dtype=np.float32)


def _least_squares_homography(src, dst):
    """Compute homography using least-squares (fallback when cv2 unavailable)."""
    n = len(src)
    A = []
    b = []
    for i in range(n):
        x, y = src[i]
        xp, yp = dst[i]
        A.append([x, y, 1, 0, 0, 0, -xp*x, -xp*y])
        A.append([0, 0, 0, x, y, 1, -yp*x, -yp*y])
        b.append(xp)
        b.append(yp)
    A = np.array(A, dtype=np.float64)
    b = np.array(b, dtype=np.float64)
    try:
        h, *_ = np.linalg.lstsq(A, b, rcond=None)
        H = np.array([
            [h[0], h[1], h[2]],
            [h[3], h[4], h[5]],
            [h[6], h[7], 1.0],
        ])
        return H
    except Exception:
        return None
