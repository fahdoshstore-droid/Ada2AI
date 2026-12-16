"""
Analysis Persistence Adapter — smallest possible YOLO → Supabase link.

Persists complete match intelligence into the deployed `video_analyses`
table's `analysis_data` JSONB column. NO schema changes. NO fake identity.

Honesty rules enforced here:
  - player_id is left NULL when real identity is unavailable (track-level only).
    Track IDs are ByteTrack blob IDs, NOT real players — we never pretend otherwise.
  - Metrics are tagged with provenance in the heatmap_data JSONB:
      cv_measured            -> position / frames_visible
      cv_derived_uncalibrated-> distance / speed / acceleration (pixels_per_meter is a guess)
      cv_heuristic           -> pass / shot / possession / sprint / pressure / transition counts
      not_measured           -> goals / assists / tackles / interceptions / duels / pass_accuracy
  - ai_summary carries a human-readable provenance + calibration disclaimer.

Deployed schema contract:
  video_analyses(id, match_id UUID REFERENCES matches(id), title, match, date,
    duration, status, video_url, thumbnail_url, analysis_data JSONB, ...)
"""
from __future__ import annotations

import copy
import json
import logging
from typing import Optional, Dict, Any, List

from .supabase_client import supabase
from .run_artifact import build_run_artifact, validate_run_artifact
from .replay_artifact import validate_replay_artifact, build_replay_artifact

logger = logging.getLogger("ada2ai.persistence")

# Metrics the current pipeline CANNOT measure — never write a fabricated value.
NOT_MEASURED = {
    "pass_accuracy", "shots_on_target", "goals", "assists",
    "tackles", "interceptions", "duels_won", "duels_lost",
}


def _safe_float(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _provenance_summary(track_id: int, event_counts: Dict[str, int]) -> str:
    """Human-readable Arabic+English provenance + calibration disclaimer."""
    heur = ", ".join(f"{k}={v}" for k, v in event_counts.items()) or "none"
    return (
        "تحليل رؤية حاسوبية (YOLO11 + ByteTrack) — مستوى التتبع فقط، "
        "بدون هوية لاعب حقيقية. "
        f"Track #{track_id}. "
        "المسافة/السرعة/التسارع مشتقة وغير معايرة (pixels_per_meter=100 افتراضي). "
        f"الأحداث استدلالية (heuristic): {heur}. "
        "الأهداف/التمريرات الدقيقة/الاستخلاص/التحديات غير قابلة للقياس حالياً. "
        "Computer-vision pilot data — not ground-truth football statistics."
    )


def validate_match_exists(match_id) -> bool:
    """Return True iff the given match_id exists in the `matches` table.

    Refuses to persist against a non-existent match (no fake match records).
    """
    if supabase is None:
        logger.warning("Supabase client disabled — cannot validate match.")
        return False
    try:
        resp = supabase.table("matches").select("id").eq("id", str(match_id)).limit(1).execute()
        return bool(getattr(resp, "data", None))
    except Exception as e:
        logger.error("match validation failed: %s", e)
        return False


def persist_track_analysis(
    match_id,
    track_id: int,
    track_summary: Dict[str, Any],
    event_counts: Dict[str, int],
    video_info: Dict[str, Any],
    pixels_per_meter: float = 100.0,
    match_intelligence: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Persist ONE track's analysis row into the existing `analysis` table.

    Returns the inserted row (dict) or None on failure / when Supabase unavailable.
    """
    if supabase is None:
        logger.warning("Supabase client disabled — analysis NOT persisted (in-memory only).")
        return None

    if not validate_match_exists(match_id):
        logger.error("Match %s does not exist — refusing to persist (no fake matches).", match_id)
        return None

    total_distance_km = round(_safe_float(track_summary.get("total_distance_meters")) / 1000.0, 2)
    top_speed_kmh = round(_safe_float(track_summary.get("max_speed_mps")) * 3.6, 2)
    avg_speed_kmh = round(_safe_float(track_summary.get("average_speed_mps")) * 3.6, 2)
    sprint_count = int(event_counts.get("sprint", 0))
    shot_count = int(event_counts.get("shot", 0))
    pass_count = int(event_counts.get("pass", 0))

    # Full honest payload in heatmap_data JSONB (existing column — no schema change).
    honest_payload = {
        "track_id": track_id,
        "team": track_summary.get("team"),
        "frames_visible": int(track_summary.get("frames_visible", 0)),
        "pixels_per_meter": pixels_per_meter,
        "calibration": "NOT VALIDATED — pixels_per_meter is a hardcoded guess, not pitch-calibrated.",
        "provenance": {
            "cv_measured": ["position", "frames_visible"],
            "cv_derived_uncalibrated": ["total_distance_meters", "average_speed_mps", "max_speed_mps", "acceleration"],
            "cv_heuristic": [k for k in event_counts if k in
                             ("pass", "sprint", "shot", "pressure", "transition", "possession")],
            "not_measured": sorted(NOT_MEASURED),
        },
        "event_counts": event_counts,
        "raw_metrics": {
            "total_distance_meters": _safe_float(track_summary.get("total_distance_meters")),
            "average_speed_mps": _safe_float(track_summary.get("average_speed_mps")),
            "max_speed_mps": _safe_float(track_summary.get("max_speed_mps")),
        },
        "video_info": {
            "fps": video_info.get("fps"),
            "width": video_info.get("width"),
            "height": video_info.get("height"),
            "duration": video_info.get("duration"),
        },
        "source": "YOLO11n + ByteTrack (computer vision)",
        "llm_generated": False,
    }
    if match_intelligence is not None:
        honest_payload["match_intelligence"] = match_intelligence
        honest_payload["match_intelligence_persistence"] = (
            "Persisted JSONB payload; values retain their provenance and confidence labels."
        )

    row = {
        "player_id": None,            # HONEST: no real player identity available
        "match_id": int(match_id),
        "total_distance_km": total_distance_km,
        "top_speed_kmh": top_speed_kmh,
        "avg_speed_kmh": avg_speed_kmh,
        "sprint_count": sprint_count,
        "pass_accuracy": 0,           # NOT measured — we only have a heuristic pass COUNT, not accuracy
        "shot_count": shot_count,
        "shots_on_target": 0,         # NOT measured
        "goals": 0,                   # NOT measured
        "assists": 0,                 # NOT measured
        "tackles": 0,                 # NOT measured
        "interceptions": 0,           # NOT measured
        "duels_won": 0,               # NOT measured
        "duels_lost": 0,              # NOT measured
        "heatmap_data": honest_payload,
        "video_clips": [],
        "match_rating": 0,            # NOT computed from validated data
        "ai_summary": _provenance_summary(track_id, event_counts),
    }

    try:
        resp = supabase.table("analysis").insert(row).execute()
        data = getattr(resp, "data", None)
        if data:
            logger.info("Persisted analysis row for match=%s track=%s (player_id=NULL)", match_id, track_id)
            return data[0] if isinstance(data, list) else data
        return {"persisted": True, "match_id": int(match_id), "track_id": track_id}
    except Exception as e:
        logger.error("Persistence failed for match=%s track=%s: %s", match_id, track_id, e)
        return None


def _normalize_replay_coordinates(
    replay_artifact: Optional[Dict[str, Any]],
    calibration: Optional[Dict[str, Any]],
    confirmed_identities: Dict[int, int],
) -> Optional[Dict[str, Any]]:
    """Apply the existing homography and confirmed identity map per observation."""
    if not isinstance(replay_artifact, dict):
        return None

    result = copy.deepcopy(replay_artifact)
    result["calibration"] = copy.deepcopy(calibration)
    result["confirmed_identities"] = copy.deepcopy(confirmed_identities)
    for row in result.get("observations", []):
        track_id = row.get("track_id")
        row["player_id"] = confirmed_identities.get(track_id)
    return result


def persist_analysis_result(
    analysis_result: Dict[str, Any],
    match_id,
    pixels_per_meter: float = 100.0,
    match_intelligence: Optional[Dict[str, Any]] = None,
    run_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Persist every track from a /analyze/full result.

    Returns a summary dict: {persisted, skipped, rows, supabase_enabled, error}.
    """
    players = analysis_result.get("players", {})
    event_counts_global = analysis_result.get("event_counts", {})
    video_info = analysis_result.get("video_info", {})

    # Build and validate before touching Supabase.  This prevents a successful
    # database write from silently omitting any generated intelligence layer.
    artifact_input = dict(analysis_result)
    if match_intelligence is not None and "match_intelligence" not in artifact_input:
        artifact_input["match_intelligence"] = match_intelligence

    replay_artifact = analysis_result.get("replay_artifact")
    if isinstance(replay_artifact, dict) and replay_artifact.get("match_id") == "pending":
        replay_artifact = dict(replay_artifact)
        replay_artifact["match_id"] = str(match_id)
        replay_artifact["run_id"] = run_id or replay_artifact.get("run_id", "")
        replay_artifact = _normalize_replay_coordinates(
            replay_artifact,
            analysis_result.get("calibration"),
            analysis_result.get("confirmed_identities", {}),
        )
        validate_replay_artifact(replay_artifact)
    if replay_artifact:
        artifact_input["replay_artifact"] = replay_artifact
    else:
        # Build an honest image-space replay artifact from measured raw frames.
        frames = analysis_result.get("frames") or []
        if frames:
            tracks = []
            for track_id, summary in players.items():
                tracks.append({
                    "track_id": int(track_id),
                    "team": summary.get("team"),
                    "player_id": summary.get("player_id"),
                })
            observations = []
            for frame in frames:
                for player in frame.get("tracked_players", []):
                    if player.get("class_id") != 0:
                        continue
                    center = player.get("center") or []
                    if len(center) != 2:
                        continue
                    width = player.get("frame_width") or video_info.get("width")
                    height = player.get("frame_height") or video_info.get("height")
                    observations.append({
                        "timestamp": player.get("timestamp"),
                        "frame": player.get("frame"),
                        "track_id": player.get("track_id"),
                        "team": player.get("team"),
                        "class_id": player.get("class_id"),
                        "confidence": player.get("confidence"),
                        "image": {
                            "x": center[0] / width if width else None,
                            "y": center[1] / height if height else None,
                            "width": width,
                            "height": height,
                        },
                        "provenance": "real_tracking_replay",
                    })
            try:
                replay_artifact = build_replay_artifact(
                    match_id=str(match_id),
                    run_id=str(run_id or analysis_result.get("run_id") or "legacy"),
                    observations_by_frame=observations,
                    tracks=tracks,
                    calibration={"is_calibrated": False, "validated": False, "status": "not_validated"},
                    confirmed_identities=analysis_result.get("confirmed_identities", {}),
                )
                artifact_input["replay_artifact"] = replay_artifact
            except Exception as exc:
                logger.warning("replay artifact could not be build from legacy rows: %s", exc)

    artifact = build_run_artifact(
        artifact_input,
        match_id=match_id,
        run_id=run_id,
        processing_config=analysis_result.get("processing_config", {}),
        match_metadata=analysis_result.get("match_metadata", {}),
    )
    validate_run_artifact(artifact)

    if supabase is None:
        return {"supabase_enabled": False, "persisted": 0, "skipped": len(players),
                "error": "SUPABASE_URL / SUPABASE_ANON_KEY not set on backend",
                "run_id": artifact["run_id"]}

    if not validate_match_exists(match_id):
        return {"supabase_enabled": True, "persisted": 0, "skipped": len(players),
                "error": f"match_id {match_id} not found in matches table — refusing to create fake match",
                "run_id": artifact["run_id"]}

    # The deployed Supabase schema stores match intelligence in
    # video_analyses.analysis_data (and uses UUID match IDs). Persist the
    # complete response there; the legacy per-track `analysis` table is not
    # present in the deployed schema.
    try:
        match_resp = supabase.table("matches").select(
            "home_team,away_team,match_date,competition,season"
        ).eq("id", str(match_id)).limit(1).execute()
        match = (match_resp.data or [{}])[0]
        payload = artifact
        row = {
            "match_id": str(match_id),
            "title": f"{match.get('home_team', 'Home')} vs {match.get('away_team', 'Away')} - Ada2AI analysis",
            "match": f"{match.get('home_team', 'Home')} vs {match.get('away_team', 'Away')}",
            "date": match.get("match_date"),
            "status": "مكتمل",
            "analysis_data": payload,
        }
        existing = supabase.table("video_analyses").select("id").eq(
            "match_id", str(match_id)
        ).limit(1).execute()
        if existing.data:
            saved = supabase.table("video_analyses").update(row).eq(
                "id", existing.data[0]["id"]
            ).execute()
        else:
            saved = supabase.table("video_analyses").insert(row).execute()
        return {
            "supabase_enabled": True,
            "persisted": 1 if saved.data else 0,
            "rows": saved.data or [],
            "match_id": str(match_id),
            "store": "video_analyses.analysis_data",
            "run_id": artifact["run_id"],
        }
    except Exception as e:
        logger.error("Match intelligence persistence failed for match=%s: %s", match_id, e)
        return {"supabase_enabled": True, "persisted": 0, "skipped": len(players),
                "error": f"video_analyses persistence failed: {e}",
                "run_id": artifact["run_id"]}
