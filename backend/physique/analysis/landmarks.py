"""Pose extraction (MediaPipe Tasks) and video helpers. cv2 / mediapipe are imported lazily."""
from __future__ import annotations

import os
from typing import Optional

import numpy as np

from .models import PoseSeries

DEFAULT_MODEL_PATH = os.getenv("POSE_MODEL_PATH", "/app/models/pose_landmarker_full.task")


class VideoError(ValueError):
    """User-facing problem with the uploaded video (unreadable, too long, …)."""


def probe_video(path: str) -> dict:
    import cv2

    cap = cv2.VideoCapture(path)
    try:
        if not cap.isOpened():
            raise VideoError("Could not open the video file. Use an MP4 or MOV recorded on your phone.")
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        ok, frame = cap.read()
        if not ok or frame is None:
            raise VideoError("The video has no readable frames.")
        h, w = frame.shape[:2]  # after automatic rotation handling
    finally:
        cap.release()
    if fps <= 1 or fps > 240:
        fps = 30.0
    return {"fps": fps, "frames": n, "width": w, "height": h, "duration": (n / fps) if n else 0.0}


def _model_file(model_path: Optional[str]) -> str:
    path = model_path or DEFAULT_MODEL_PATH
    if not os.path.isfile(path):
        raise RuntimeError(
            f"Pose model not found at {path}. Set POSE_MODEL_PATH (the Docker image downloads pose_landmarker_full.task)."
        )
    return path


def _row(res) -> np.ndarray:
    """MediaPipe result → (33, 4) [x, y, z, visibility]; NaN/0-vis row when nothing was found."""
    out = np.full((33, 4), np.nan)
    out[:, 3] = 0.0
    if res.pose_landmarks:
        for i, p in enumerate(res.pose_landmarks[0][:33]):
            vis = getattr(p, "visibility", None)
            if vis is None:
                vis = getattr(p, "presence", 1.0) or 0.0
            out[i] = (p.x, p.y, p.z, vis)
    return out


def _landmarker(model_path: str, running_mode):
    from mediapipe.tasks.python import BaseOptions, vision

    opts = vision.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=model_path),
        running_mode=running_mode,
        num_poses=1,
        min_pose_detection_confidence=0.5,
        min_pose_presence_confidence=0.5,
        min_tracking_confidence=0.5,
    )
    return vision.PoseLandmarker.create_from_options(opts)


def extract_pose_series(
    video_path: str,
    *,
    model_path: Optional[str] = None,
    max_side: int = 720,
    max_seconds: float = 60.0,
    target_fps: float = 30.0,
) -> PoseSeries:
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import vision

    info = probe_video(video_path)
    if info["duration"] > max_seconds + 0.5:
        raise VideoError(f"Video is {info['duration']:.0f}s long; the limit is {max_seconds:.0f}s. Trim it to one set.")
    src_fps = info["fps"]
    stride = max(1, int(round(src_fps / target_fps)))
    eff_fps = src_fps / stride
    scale = min(1.0, max_side / max(info["width"], info["height"]))
    out_w = int(round(info["width"] * scale)) // 2 * 2
    out_h = int(round(info["height"] * scale)) // 2 * 2

    rows, times, idxs = [], [], []
    cap = cv2.VideoCapture(video_path)
    try:
        with _landmarker(_model_file(model_path), vision.RunningMode.VIDEO) as lm:
            i = -1
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                i += 1
                if i % stride:
                    continue
                if (out_w, out_h) != (frame.shape[1], frame.shape[0]):
                    frame = cv2.resize(frame, (out_w, out_h), interpolation=cv2.INTER_AREA)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                ts_ms = int(round(i / src_fps * 1000))
                res = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)), ts_ms)
                rows.append(_row(res))
                times.append(i / src_fps)
                idxs.append(i)
                if times[-1] > max_seconds + 0.5:
                    break
    finally:
        cap.release()
    if len(rows) < 5:
        raise VideoError("The video is too short to analyse.")
    return PoseSeries(
        t=np.array(times) - times[0],
        lm=np.stack(rows),
        fps=float(eff_fps),
        width=out_w,
        height=out_h,
        frame_idx=np.array(idxs),
        source_fps=float(src_fps),
        total_frames=int(info["frames"]),
    )


def extract_pose_image(image_path: str, *, model_path: Optional[str] = None) -> np.ndarray:
    """Single-image helper (tests / diagnostics). Returns (33, 4)."""
    import mediapipe as mp
    from mediapipe.tasks.python import vision

    with _landmarker(_model_file(model_path), vision.RunningMode.IMAGE) as lm:
        return _row(lm.detect(mp.Image.create_from_file(image_path)))
