#!/usr/bin/env python3
"""Run one arbitrary match through the canonical Ada2AI product path.

Match identity and external statistics are supplied as JSON; this runner does
not contain team-specific defaults and never turns CV track IDs into players.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Optional
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from ingest_video import validate_video_source  # noqa: E402
from vision_core import VisionConfig, VisionPipeline  # noqa: E402
from football_intelligence.match_intelligence import MatchIntelligenceEngine  # noqa: E402
from db.run_artifact import build_run_artifact, validate_run_artifact  # noqa: E402
from db.analysis_persistence import persist_analysis_result  # noqa: E402
from calibration.calibrator import PitchCalibrator  # noqa: E402


def load_json(path: Optional[str]) -> dict:
    if not path:
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"expected JSON object: {path}")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description="Ada2AI canonical one-match runner")
    parser.add_argument("--input", required=True, help="local match video")
    parser.add_argument("--match-metadata", help="JSON object with verified match identity")
    parser.add_argument("--external-data", help="JSON object with sourced match statistics")
    parser.add_argument("--output", required=True, help="canonical artifact JSON output")
    parser.add_argument("--match-id")
    parser.add_argument("--frame-stride", type=int, default=1)
    parser.add_argument("--confidence", type=float, default=0.4)
    parser.add_argument("--max-frames", type=int, default=None, help="Cap processed sampled frames; None = whole video at stride")
    parser.add_argument("--source-url", help="Original public source URL for provenance")
    args = parser.parse_args()

    video = Path(args.input).resolve()
    source = validate_video_source(str(video), source_url=args.source_url)
    if source["decode_validation"]["status"] != "passed":
        raise SystemExit(json.dumps({"status": "source_validation_failed", "source": source}, ensure_ascii=False))
    metadata = load_json(args.match_metadata)
    external = load_json(args.external_data)
    run_id = str(uuid4())
    config = VisionConfig(confidence_threshold=args.confidence, frame_stride=args.frame_stride, max_frames=args.max_frames, pose_enabled=False)
    started = time.time()
    result = VisionPipeline(config).analyze_video(str(video))
    if result.get("status") != "success":
        raise SystemExit(json.dumps(result, ensure_ascii=False))
    result["match_metadata"] = metadata
    result["external_match_data"] = external
    result["source_validation"] = source
    result["processing_config"] = {
        "model_name": config.model_name, "model_size": config.model_size,
        "detection_model_path": config.detection_model_path,
        "confidence_threshold": config.confidence_threshold,
        "frame_stride": config.frame_stride, "device": config.device,
        "tracking_backend": config.tracking_backend, "pose_enabled": config.pose_enabled,
        "max_frames": args.max_frames,
    }
    video_info = result.get("video_info") or {}
    analysis_info = result.get("analysis_info") or {}
    total_frames = int(video_info.get("total_frames") or 0)
    fps = float(video_info.get("fps") or 0) or None
    processed = int(analysis_info.get("frames_processed") or 0)
    span_frames = processed * max(args.frame_stride, 1)
    result["processing_config"]["coverage"] = {
        "frame_stride": args.frame_stride,
        "max_frames": args.max_frames,
        "source_frames": total_frames,
        "frames_processed": processed,
        "nominal_sample_hz": round(fps / args.frame_stride, 4) if fps else None,
        "timeline_span_seconds": round(min(span_frames / fps, float(video_info.get("duration") or 0)), 2) if fps else None,
        "frame_density": round(processed / total_frames, 6) if total_frames else None,
        "temporal_coverage": round(min(span_frames / total_frames, 1.0), 4) if total_frames else None,
        "note": "Sampled full-source pass. frame_density < 1 means not every source frame was detected; temporal_coverage describes how far into the file the sampled window reached. This is not a claim that clip = 90-minute match clock.",
    }
    calibration = PitchCalibrator().uncalibrated().to_dict()
    result["calibration"] = calibration
    intelligence = MatchIntelligenceEngine(
        pixels_per_meter=config.pixels_per_meter, calibrated=False,
    ).generate_match_intelligence(result, match_id=args.match_id, calibration_result=calibration, external_match_data=external)
    result["match_intelligence"] = intelligence
    artifact = build_run_artifact(
        result, match_id=args.match_id, run_id=run_id,
        processing_config=result["processing_config"], match_metadata=metadata,
    )
    validate_run_artifact(artifact)
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(artifact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    persistence = {"status": "deferred", "reason": "Supabase adapter is optional for local execution"}
    if args.match_id:
        persistence = persist_analysis_result(result, args.match_id, config.pixels_per_meter, intelligence, run_id=run_id)
    print(json.dumps({"status": "success", "run_id": run_id,
                      "source": source["metadata"],
                      "frames_processed": artifact["processing_metrics"]["frames_processed"],
                      "tracks": len(artifact["per_track_player_summaries"]),
                      "elapsed_seconds": round(time.time() - started, 2),
                      "artifact": str(output), "persistence": persistence}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
