"""Canonical evidence fusion helpers.

This module does not promote one source over another. It stores the value,
source, provenance and evidence pointer so downstream reports can distinguish
external match facts, video-derived measurements and unavailable metrics.
"""
from copy import deepcopy
from typing import Any, Dict, Optional

ALLOWED_PROVENANCE = {
    "VERIFIED", "DERIVED", "MODEL_ESTIMATE", "HEURISTIC",
    "LLM_INTERPRETATION", "UNAVAILABLE", "EXTERNAL VERIFIED",
}


def claim(value: Any, source: str, provenance: str, confidence: Optional[float] = None,
          evidence: Optional[Any] = None, timestamp: Optional[float] = None) -> dict:
    """Return a serializable claim; reject unknown provenance labels."""
    if provenance not in ALLOWED_PROVENANCE:
        raise ValueError(f"unsupported provenance: {provenance}")
    item = {"value": value, "source": source, "provenance": provenance}
    if confidence is not None:
        item["confidence"] = round(float(confidence), 3)
    if evidence is not None:
        item["evidence"] = evidence
    if timestamp is not None:
        item["timestamp"] = timestamp
    return item


def build_evidence_fusion(analysis_result: Dict[str, Any],
                          external_data: Optional[Dict[str, Any]] = None) -> dict:
    """Build a reusable evidence index from one analysis result.

    External data is optional and is never inferred from CV output. The
    returned object is compact and safe to embed in the canonical run artifact.
    """
    result = analysis_result or {}
    video = result.get("video_info", {})
    info = result.get("analysis_info", {})
    ball = result.get("ball_evidence", {})
    unavailable = set(ball.get("unavailable_events", []))
    claims = {
        "frames_processed": claim(info.get("frames_processed"), "Ada2AI processing", "VERIFIED"),
        "anonymous_tracks": claim(len(result.get("players", {})), "YOLO11n + ByteTrack", "DERIVED"),
        "image_space_positions": claim(result.get("positioning_evidence", {}), "video/CV", "DERIVED"),
        "team_classification": claim(result.get("team_assignment", {}), "jersey-colour clustering", "HEURISTIC"),
        "ball_events": claim("UNAVAILABLE" if unavailable else "available", "ball evidence gate", "UNAVAILABLE" if unavailable else "DERIVED", evidence=ball),
    }
    return {
        "schema_version": "1.0",
        "match_metadata": deepcopy(result.get("match_metadata", {})),
        "source_video": deepcopy(video),
        "processing": deepcopy(info),
        "claims": claims,
        "external_match_data": deepcopy(external_data or {}),
        "unavailable": sorted(unavailable),
        "rules": [
            "track_id is not player_id",
            "external statistics remain separate from CV measurements",
            "missing evidence is UNAVAILABLE",
            "LLM interpretation is downstream and cannot become evidence",
        ],
    }
