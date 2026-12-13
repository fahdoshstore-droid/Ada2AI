"""End-to-end analysis: video file → pose series → metrics → annotated video + report image."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Optional

from .landmarks import VideoError, extract_pose_series

ANALYZABLE_MOVEMENTS = {"romanian_deadlift": "Romanian Deadlift"}


@dataclass
class PipelineOutput:
    report: dict[str, Any]
    video_path: str
    image_path: str


def run_analysis(
    video_path: str,
    out_dir: str,
    *,
    movement: str,
    height_cm: Optional[float] = None,
    load_kg: Optional[float] = None,
    model_path: Optional[str] = None,
    max_seconds: float = 60.0,
    date_text: str = "",
) -> PipelineOutput:
    if movement not in ANALYZABLE_MOVEMENTS:
        raise VideoError(f"'{movement}' is not supported yet. Supported: {', '.join(ANALYZABLE_MOVEMENTS)}")
    from .render import render_annotated_video, render_report_png
    from .rdl import analyze_rdl

    series = extract_pose_series(video_path, model_path=model_path, max_seconds=max_seconds)
    result = analyze_rdl(series, height_cm=height_cm, load_kg=load_kg)
    os.makedirs(out_dir, exist_ok=True)
    video_out = os.path.join(out_dir, "annotated.mp4")
    image_out = os.path.join(out_dir, "report.png")
    render_annotated_video(video_path, series, result, video_out)
    render_report_png(result.report, image_out, title=ANALYZABLE_MOVEMENTS[movement], date_text=date_text)
    return PipelineOutput(report=result.report, video_path=video_out, image_path=image_out)
