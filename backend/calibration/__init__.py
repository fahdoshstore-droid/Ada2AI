"""
Pitch Calibration Module — maps image coordinates to pitch coordinates.

Supports:
  1. Manual calibration: user clicks 4+ pitch landmarks (corners, center)
  2. Automatic calibration: field line detection (future Phase 2)
  3. Fallback: uncalibrated (pixels_per_meter=100, clearly labeled NOT VALIDATED)

Standard football pitch dimensions (FIFA):
  - Length: 100-110m (105m standard)
  - Width: 64-75m (68m standard)
  - Penalty area: 16.5m deep, 40.3m wide
  - Goal area: 5.5m deep, 18.3m wide
  - Center circle radius: 9.15m
"""
from .calibrator import PitchCalibrator, CalibrationResult, PitchLandmarks

__all__ = ["PitchCalibrator", "CalibrationResult", "PitchLandmarks"]
