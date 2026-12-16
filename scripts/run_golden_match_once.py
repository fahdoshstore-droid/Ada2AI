#!/usr/bin/env python3
"""Run the existing Golden Match once and persist its complete run artifact."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / "backend" / ".env")

from vision_core import VisionConfig, VisionPipeline  # noqa: E402
from football_intelligence.match_intelligence import MatchIntelligenceEngine  # noqa: E402
from db.analysis_persistence import persist_analysis_result  # noqa: E402
from db.run_artifact import build_run_artifact, validate_run_artifact  # noqa: E402
from db.supabase_client import supabase  # noqa: E402

VIDEO = ROOT / "content-pipeline" / "input" / "match_05ny1bmo-Kk.mp4"
MATCH_ID = "8f4a40f5-e4c5-4675-a0a6-20131edbee1b"
OUTPUT = Path("/private/tmp/ada2ai_golden_match_run_artifact.json")
RESULT = Path("/private/tmp/ada2ai_golden_match_run_result.json")


def main() -> None:
    if not VIDEO.exists():
        raise SystemExit(f"video missing: {VIDEO}")
    run_id = str(uuid4())
    started = time.time()
    config = VisionConfig(
        model_name="yolo11",
        model_size="n",
        confidence_threshold=0.25,
        frame_stride=25,
        pixels_per_meter=100.0,
        pose_enabled=False,
        tracking_backend="bytetrack",
    )
    pipeline = VisionPipeline(config)
    result = pipeline.analyze_video(str(VIDEO))
    if result.get("status") != "success":
        raise SystemExit(json.dumps(result, ensure_ascii=False))
    result["processing_config"] = {
        "model_name": config.model_name,
        "model_size": config.model_size,
        "detection_model_path": config.detection_model_path,
        "confidence_threshold": config.confidence_threshold,
        "frame_stride": config.frame_stride,
        "pixels_per_meter": config.pixels_per_meter,
        "pose_enabled": config.pose_enabled,
        "tracking_backend": config.tracking_backend,
        "device": config.device,
    }
    intelligence = MatchIntelligenceEngine(
        pixels_per_meter=config.pixels_per_meter,
        calibrated=False,
    ).generate_match_intelligence(result, match_id=MATCH_ID)
    result["match_intelligence"] = intelligence
    result["data_provenance"] = {
        "source": "YOLO11n + ByteTrack (computer vision)",
        "llm_generated": False,
        "calibration": "NOT VALIDATED — image-space only",
        "metric_classes": {
            "cv_measured": ["position", "frames_visible", "raw_ball_observations"],
            "cv_derived": ["tracking summaries", "team grouping", "unit grouping"],
            "heuristic": ["team classification", "player/event heuristics"],
            "llm_interpretation": ["editorial outputs where generated"],
            "unavailable": intelligence.get("data_quality", {}).get("not_available_metrics", []),
        },
    }
    artifact = build_run_artifact(
        result,
        match_id=MATCH_ID,
        run_id=run_id,
        processing_config=result["processing_config"],
        match_metadata={
            "home_team": "Manchester City",
            "away_team": "Liverpool",
            "competition": "Emirates FA Cup",
            "match_date": "2026-04-04",
            "venue": "Etihad Stadium",
            "score": "4-0",
        },
    )
    validate_run_artifact(artifact)
    persistence = persist_analysis_result(
        result,
        MATCH_ID,
        config.pixels_per_meter,
        intelligence,
        run_id=run_id,
    )
    saved_artifact = artifact
    if persistence.get("rows"):
        candidate = persistence["rows"][0].get("analysis_data")
        if isinstance(candidate, dict):
            saved_artifact = candidate
    # This is a compact local evidence copy of the JSONB payload, not video.
    OUTPUT.write_text(json.dumps(saved_artifact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {
        "run_id": run_id,
        "duration": result.get("video_info", {}).get("duration"),
        "frames_processed": result.get("analysis_info", {}).get("frames_processed"),
        "processing_seconds": result.get("analysis_info", {}).get("processing_time_seconds"),
        "wall_seconds": round(time.time() - started, 2),
        "tracks": len(result.get("players", {})),
        "ball_observations": len(result.get("ball_observations", [])),
        "events": len(result.get("events", [])),
        "stories": len(intelligence.get("editorial", {}).get("stories", [])),
        "script_sections": len(intelligence.get("editorial", {}).get("script", {}).get("sections", [])),
        "graphics_keys": sorted(intelligence.get("graphics", {}).keys()),
        "artifact_bytes": OUTPUT.stat().st_size,
        "persistence": persistence,
        "supabase_client_enabled": supabase is not None,
    }
    RESULT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
