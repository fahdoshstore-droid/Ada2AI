"""Ada2Physique video form analysis (Phase 2).

Single-camera, side-view analysis built on MediaPipe pose landmarks. The numeric
core (``signals``, ``rdl``) is pure numpy so it can be unit-tested without any
vision dependency; ``landmarks`` / ``render`` import cv2 / mediapipe lazily.
"""
