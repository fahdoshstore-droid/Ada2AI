"""Durable, compact run-artifact contract.

The artifact deliberately excludes decoded frame buffers.  It retains every
structured output returned by the CV/intelligence run, including editorial text
and graphics data, with one run_id linking the complete result.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import uuid4


ARTIFACT_SCHEMA_VERSION = "1.0"
UNAVAILABLE = "UNAVAILABLE"


def build_run_artifact(
    analysis_result: Dict[str, Any],
    *,
    match_id: Optional[Any] = None,
    run_id: Optional[str] = None,
    processing_config: Optional[Dict[str, Any]] = None,
    match_metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build the complete JSON-safe artifact without decoded video frames."""
    source = deepcopy(analysis_result or {})
    source.pop("frames", None)
    rid = run_id or str(uuid4())
    intel = source.get("match_intelligence") or {}
    video_info = source.get("video_info") or {}
    analysis_info = source.get("analysis_info") or {}

    # Keep the complete source/intelligence objects intact.  The named fields
    # make the retention contract queryable and reviewable without guessing at
    # nested locations.
    artifact = {
        "artifact_schema_version": ARTIFACT_SCHEMA_VERSION,
        "run_id": rid,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "match_id": match_id,
        "match_metadata": deepcopy(match_metadata or {}),
        "run_metadata": {
            "status": source.get("status"),
            "run_id": rid,
            "match_id": match_id,
            "analysis_info": deepcopy(analysis_info),
        },
        "processing_config": deepcopy(processing_config or {}),
        "source_video_metadata": deepcopy(video_info),
        "source_validation": deepcopy(source.get("source_validation", {})),
        "processing_metrics": {
            "frames_processed": analysis_info.get("frames_processed", video_info.get("frames_processed")),
            "processing_time_seconds": analysis_info.get("processing_time_seconds"),
            "duration_seconds": video_info.get("duration"),
        },
        "per_track_player_summaries": deepcopy(source.get("players", {})),
        "tracking_quality": deepcopy(source.get("tracking_quality", {})),
        "image_space_positions": deepcopy(source.get("positioning_evidence", {})),
        "team_classification": deepcopy(source.get("team_assignment", {})),
        "raw_ball_observations": deepcopy(source.get("ball_observations", [])),
        "ball_evidence": deepcopy(source.get("ball_evidence", {})),
        "raw_event_rows": deepcopy(source.get("events", [])),
        "event_provenance": deepcopy((intel or {}).get("event_provenance", source.get("event_provenance", {}))),
        "external_match_data": deepcopy((intel or {}).get("external_match_data", source.get("external_match_data", {}))),
        "evidence_fusion": deepcopy((intel or {}).get("evidence_fusion", source.get("evidence_fusion", {}))),
        "player_intelligence": deepcopy((intel or {}).get("players", {})),
        "player_reports": deepcopy(source.get("player_reports", {})),
        "team_intelligence": deepcopy((intel or {}).get("teams", {})),
        "unit_tactical_intelligence": deepcopy((intel or {}).get("lines", source.get("lines", {}))),
        "coach_intelligence": deepcopy((intel or {}).get("coach", source.get("coach", {}))),
        "historical_season_intelligence": deepcopy((intel or {}).get("season", source.get("season", {}))),
        "stories": deepcopy((intel or {}).get("editorial", {}).get("stories", [])),
        "weekly_script": deepcopy((intel or {}).get("editorial", {}).get("script", {})),
        "graphics_payload": deepcopy((intel or {}).get("graphics", source.get("graphics", {}))),
        "tv_package": deepcopy((intel or {}).get("tv_package", source.get("tv_package", {}))),
        "identity_reconciliation": deepcopy(source.get("identity_reconciliation", {})),
        "confirmed_identities": deepcopy(source.get("confirmed_identities", {})),
        "ground_truth_reviews": deepcopy(source.get("ground_truth_reviews", [])),
        "heatmap_data": deepcopy(((intel or {}).get("graphics", {}) or {}).get("heatmap_data", {})),
        "calibration": deepcopy((intel or {}).get("calibration", source.get("calibration", {}))),
        "replay_artifact": deepcopy(source.get("replay_artifact")),
        "provenance": deepcopy(source.get("data_provenance", {})),
        "data_quality": deepcopy((intel or {}).get("data_quality", source.get("data_quality", {}))),
        "unavailable_metrics": deepcopy(
            ((intel or {}).get("data_quality", {}) or {}).get(
                "not_available_metrics",
                ((source.get("data_provenance", {}) or {}).get("metric_classes", {}) or {}).get("not_measured", []),
            )
        ),
        "errors": deepcopy(source.get("errors", [])),
        "warnings": deepcopy(source.get("warnings", [])),
        # Compatibility fields used by the existing dashboard/API readers.
        "analysis_result": source,
        "match_intelligence": intel,
        "persistence_provenance": {
            "store": "video_analyses.analysis_data",
            "artifact_schema_version": ARTIFACT_SCHEMA_VERSION,
            "run_id": rid,
            "decoded_frames_persisted": False,
            "player_identity_confirmed": False,
        },
    }
    return artifact


def validate_run_artifact(artifact: Dict[str, Any]) -> None:
    """Raise ValueError if a complete artifact contract is violated."""
    required = {
        "artifact_schema_version", "run_id", "run_metadata", "processing_config",
        "source_video_metadata", "processing_metrics", "per_track_player_summaries",
        "tracking_quality", "image_space_positions", "team_classification",
        "raw_ball_observations", "ball_evidence", "raw_event_rows", "event_provenance",
        "external_match_data", "evidence_fusion",
        "player_intelligence", "team_intelligence", "unit_tactical_intelligence",
        "coach_intelligence", "historical_season_intelligence", "stories", "weekly_script",
        "graphics_payload", "tv_package", "identity_reconciliation", "ground_truth_reviews",
        "heatmap_data", "calibration", "provenance",
        "unavailable_metrics", "errors", "warnings", "persistence_provenance",
    }
    missing = sorted(required - set(artifact))
    if missing:
        raise ValueError(f"run artifact missing required fields: {', '.join(missing)}")
    if not artifact.get("run_id"):
        raise ValueError("run artifact must have a run_id")
    if artifact["persistence_provenance"].get("decoded_frames_persisted") is not False:
        raise ValueError("decoded frame buffers must not be persisted")


def round_trip_artifact(artifact: Dict[str, Any]) -> Dict[str, Any]:
    """JSON round-trip helper used by persistence tests and local validation."""
    import json
    validate_run_artifact(artifact)
    restored = json.loads(json.dumps(artifact, ensure_ascii=False, allow_nan=False))
    validate_run_artifact(restored)
    return restored


def find_run_artifact(rows: list, run_id: str) -> Optional[Dict[str, Any]]:
    """Find a complete artifact in rows returned from video_analyses."""
    for row in rows or []:
        payload = row.get("analysis_data") if isinstance(row, dict) else None
        if isinstance(payload, dict) and payload.get("run_id") == run_id:
            return payload
    return None
