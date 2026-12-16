"""
Ada2AI Vision API — Sports Intelligence Infrastructure

FastAPI server backed by unified VisionPipeline.
All analysis routes through a single pipeline: detect → track → pose → events → graph.
"""

import os
import tempfile
from pathlib import Path
from typing import Optional, List, Dict
import json

from dotenv import load_dotenv

# Local runs use backend/.env; deployed containers receive the same values from
# Compose/hosting environment variables. Load before importing auth and the
# Supabase client because both read configuration at import time.
load_dotenv(Path(__file__).resolve().parent / ".env")

from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from auth_middleware import AuthMiddleware

from vision_core import VisionConfig, VisionPipeline
from vision_core.config import COCOClasses
from sportid_routes import router as sportid_router
from db.analysis_persistence import persist_analysis_result, validate_match_exists
from ingest_video import validate_video_source


app = FastAPI(
    title="Ada2AI Vision API",
    description="Sports Intelligence Infrastructure — Unified Vision Pipeline",
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        os.getenv("CORS_ORIGIN", "http://localhost:3000"),
        "http://localhost:3000",
        "http://localhost:3001",
        "https://ada2ai.com",
        "https://www.ada2ai.com",
        os.getenv("VERCEL_URL", ""),
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)

# ── Auth Middleware (Closed Pilot Mode) ─────────────
app.add_middleware(AuthMiddleware)

# Include SportID routes
app.include_router(sportid_router)


# ── Pipeline Initialization ──────────────────────────
_pipeline: Optional[VisionPipeline] = None


async def _store_upload(upload: UploadFile, suffix: str) -> str:
    """Stream an upload into an application-owned, configurable directory."""
    upload_dir = Path(os.getenv("ADA2AI_UPLOAD_DIR", "/tmp/ada2ai/uploads"))
    upload_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False, dir=upload_dir) as tmp:
        while True:
            chunk = await upload.read(8 * 1024 * 1024)
            if not chunk:
                break
            tmp.write(chunk)
        return tmp.name


def get_pipeline() -> VisionPipeline:
    """Get or create the unified VisionPipeline."""
    global _pipeline
    if _pipeline is None:
        config = VisionConfig(
            model_name="yolo11",
            model_size="n",
            confidence_threshold=0.4,
            pose_enabled=False,
            tracking_backend="bytetrack",
        )
        _pipeline = VisionPipeline(config)
    return _pipeline


@app.on_event("startup")
async def startup_event():
    """Pre-warm models on startup."""
    print("[Startup] Initializing VisionPipeline...")
    pipeline = get_pipeline()
    # Force model load
    _ = pipeline.detector.model
    print("[Startup] Initializing SportID database...")
    from sportid_routes import init_db
    init_db()
    print("[Startup] Initialization complete.")


# ── Health ─────────────────────────────────────────────
@app.get("/")
async def root():
    return {"status": "ok", "message": "Ada2AI Vision API v3.0", "pipeline": "unified"}


@app.get("/health")
async def health():
    return {"status": "healthy", "pipeline": "vision_core"}


@app.post("/source/validate")
async def validate_source(video_path: str = Form(...), source_url: Optional[str] = Form(None)):
    """Validate media facts/decode without guessing match identity."""
    return validate_video_source(video_path, source_url=source_url)


@app.get("/validation/ground-truth")
async def list_ground_truth(run_id: Optional[str] = None, limit: int = 100):
    from human_validation.store import GroundTruthReviewStore
    return {"reviews": GroundTruthReviewStore().list(run_id=run_id, limit=min(max(limit, 1), 1000))}


@app.post("/validation/ground-truth")
async def append_ground_truth(review: dict):
    """Append analyst review; raw model output remains immutable."""
    if not review.get("run_id"):
        raise HTTPException(status_code=400, detail="run_id is required")
    from human_validation.store import GroundTruthReviewStore
    return {"status": "saved", "review": GroundTruthReviewStore().append(review)}


# ── Pydantic Models ───────────────────────────────────
class AnalysisConfig(BaseModel):
    conf_threshold: float = 0.4
    frame_interval: int = 5
    max_frames: Optional[int] = None
    pixels_per_meter: float = 100.0
    pose_enabled: bool = False
    tracking_backend: str = "bytetrack"


class SinglePlayerResponse(BaseModel):
    track_id: int
    total_distance_meters: float
    average_speed_mps: float
    max_speed_mps: float
    positions: List[Dict]
    frames_analyzed: int


class TeamAnalysisResponse(BaseModel):
    total_players_detected: int
    team1_count: int
    team2_count: int
    formation: Dict
    tracks: Dict


# ── Single Player Analysis ────────────────────────────
@app.post("/analyze/single")
async def analyze_single_player(
    video: UploadFile = File(...),
    conf_threshold: float = Form(0.4),
    frame_interval: int = Form(5),
    max_frames: Optional[int] = Form(None),
    pixels_per_meter: float = Form(100.0),
    pose_enabled: bool = Form(False),
):
    """
    Analyze dominant player movement in video.

    Uses unified VisionPipeline: detect → track → speed → distance.
    """
    tmp_path = await _store_upload(video, ".mp4")

    try:
        # Create a config for this request
        config = VisionConfig(
            model_name="yolo11",
            model_size="n",
            confidence_threshold=conf_threshold,
            frame_stride=frame_interval,
            max_frames=max_frames,
            pixels_per_meter=pixels_per_meter,
            pose_enabled=pose_enabled,
            tracking_backend="bytetrack",
        )
        pipeline = VisionPipeline(config)
        result = pipeline.analyze_single_player(tmp_path)

        if result.get("status") == "failed":
            raise HTTPException(status_code=400, detail=result.get("error", "Analysis failed"))

        return JSONResponse(result)
    finally:
        os.unlink(tmp_path)


# ── Team Analysis ─────────────────────────────────────
@app.post("/analyze/team")
async def analyze_team(
    video: UploadFile = File(...),
    conf_threshold: float = Form(0.4),
    frame_interval: int = Form(5),
    max_frames: Optional[int] = Form(None),
    pose_enabled: bool = Form(False),
):
    """
    Analyze team formations and coordination.

    Uses unified VisionPipeline: detect → track → team assignment → formation.
    """
    tmp_path = await _store_upload(video, ".mp4")

    try:
        config = VisionConfig(
            model_name="yolo11",
            model_size="n",
            confidence_threshold=conf_threshold,
            frame_stride=frame_interval,
            max_frames=max_frames,
            pose_enabled=pose_enabled,
        )
        pipeline = VisionPipeline(config)
        result = pipeline.analyze_team(tmp_path)

        if result.get("status") == "failed":
            raise HTTPException(status_code=400, detail=result.get("error", "Analysis failed"))

        return JSONResponse(result)
    finally:
        os.unlink(tmp_path)


# ── Single Frame Detection ────────────────────────────
@app.post("/detect/frame")
async def detect_frame(file: UploadFile = File(...)):
    """
    Detect players in a single image frame.
    """
    tmp_path = await _store_upload(file, ".jpg")

    try:
        import cv2
        pipeline = get_pipeline()
        frame = cv2.imread(tmp_path)
        if frame is None:
            raise HTTPException(status_code=400, detail="Could not read image")

        result = pipeline.analyze_frame(frame)

        return JSONResponse({
            "player_count": len(result.get("detections", [])),
            "players": result.get("detections", []),
            "tracked_players": result.get("tracked_players", []),
        })
    finally:
        os.unlink(tmp_path)


# ── Full Video Analysis (NEW — Phase 4-6) ────────────
@app.post("/analyze/full")
async def analyze_full_video(
    video: UploadFile = File(...),
    conf_threshold: float = Form(0.4),
    frame_stride: int = Form(1),
    pose_enabled: bool = Form(False),
    pixels_per_meter: float = Form(100.0),
    match_id: Optional[str] = Form(None),
    match_metadata_json: Optional[str] = Form(None),
    external_match_data_json: Optional[str] = Form(None),
    run_id: Optional[str] = Form(None),
    pitch_calibration_json: Optional[str] = Form(None),
    auto_pitch_calibration: bool = Form(True),
):
    """
    Full video analysis: detect → track → pose → events → graph.

    Pitch calibration: ``pitch_calibration_json`` (labelled lines/points per
    frame range, see vision_core.pitch) overrides everything; otherwise lines
    are detected and verified automatically per shot. Frames that fail
    verification have no pitch coordinates (NOT_AVAILABLE), never a guess.

    Returns complete intelligence output including:
    - Player tracking with velocity/acceleration
    - Formation analysis
    - Semantic events (pass, sprint, shot, pressure, transition, possession)
    - Graph-ready player and event nodes
    - Tactical zone analysis
    """
    tmp_path = await _store_upload(video, ".mp4")

    try:
        config = VisionConfig(
            model_name="yolo11",
            model_size="n",
            confidence_threshold=conf_threshold,
            frame_stride=frame_stride,
            pixels_per_meter=pixels_per_meter,
            pose_enabled=pose_enabled,
            tracking_backend="bytetrack",
            auto_pitch_calibration=auto_pitch_calibration,
        )
        manual_calibration = None
        if pitch_calibration_json:
            try:
                manual_calibration = json.loads(pitch_calibration_json)
            except json.JSONDecodeError as exc:
                raise HTTPException(status_code=400, detail=f"invalid pitch_calibration_json: {exc}")
            if not isinstance(manual_calibration, dict):
                raise HTTPException(status_code=400, detail="pitch_calibration_json must be a JSON object")
        pipeline = VisionPipeline(config)
        result = pipeline.analyze_video(tmp_path, pitch_calibration=manual_calibration)

        if result.get("status") == "failed":
            raise HTTPException(status_code=400, detail=result.get("error", "Analysis failed"))

        calibration = result.get("calibration") or {}
        calibrated = bool(calibration.get("validated"))

        # ── Enrich Intelligence Bridge with REAL data ──
        enrichment = _bridge.enrich(result)

        # Strip raw frames from response to keep it lean
        result.pop("frames", None)

        # Attach enrichment summary so frontend knows intelligence is ready
        result["intelligence_enrichment"] = enrichment

        # ── Enrich events with provenance tags (Phase 7) ──
        from football_intelligence.event_provenance import enrich_events_with_provenance
        if result.get("events"):
            result["events"] = enrich_events_with_provenance(result["events"])

        def _json_form(value: Optional[str]) -> dict:
            if not value:
                return {}
            try:
                parsed = json.loads(value)
                return parsed if isinstance(parsed, dict) else {}
            except json.JSONDecodeError as exc:
                raise HTTPException(status_code=400, detail=f"invalid JSON form value: {exc}")

        match_metadata = _json_form(match_metadata_json)
        external_match_data = _json_form(external_match_data_json)
        if match_metadata:
            result["match_metadata"] = match_metadata
        result["processing_config"] = {
            "confidence_threshold": conf_threshold,
            "frame_stride": frame_stride,
            "pixels_per_meter": pixels_per_meter,
            "pose_enabled": pose_enabled,
            "tracking_backend": "bytetrack",
            "pitch_calibration": "manual" if manual_calibration else ("auto" if auto_pitch_calibration else "off"),
        }

        # ── Generate match intelligence if match_id provided (Phases 8-15) ──
        if match_id:
            from football_intelligence.match_intelligence import MatchIntelligenceEngine
            mi_engine = MatchIntelligenceEngine(
                pixels_per_meter=pixels_per_meter,
                calibrated=calibrated,
            )
            match_ref = int(match_id) if str(match_id).isdigit() else str(match_id)
            match_intel = mi_engine.generate_match_intelligence(
                analysis_result=result,
                match_id=match_ref,
                external_match_data=external_match_data,
                calibration_result={
                    **calibration,
                    "calibration_label": (
                        f"{calibration.get('method')}: {calibration.get('status')}, "
                        f"{calibration.get('frame_coverage', 0):.0%} of frames"
                    ) if calibrated else None,
                },
            )
            result["match_intelligence"] = match_intel

        # ── Persist to Supabase (existing `analysis` table, no schema change) ──
        # match_id is REQUIRED to persist — we never create fake match records.
        # player_id is left NULL: YOLO track IDs are ByteTrack blob IDs, NOT real
        # players. Track-level analysis is preserved honestly.
        persistence = {"status": "skipped", "reason": "match_id not provided"}
        if match_id:
            try:
                persistence = persist_analysis_result(
                    result,
                    match_id,
                    pixels_per_meter,
                    result.get("match_intelligence"),
                    run_id=run_id,
                )
                persistence["status"] = "persisted" if persistence.get("persisted", 0) > 0 else "no_tracks_or_match_invalid"
            except Exception as e:
                persistence = {"status": "error", "error": str(e)}
        result["persistence"] = persistence

        # Honest provenance banner for consumers (CV vs LLM separation).
        result["data_provenance"] = {
            "source": "YOLO11n + ByteTrack (computer vision)",
            "llm_generated": False,
            "calibration": (
                f"VALIDATED homography ({calibration.get('method')}, status {calibration.get('status')}, "
                f"{calibration.get('frame_coverage', 0):.0%} of frames). Distance/speed only from those frames."
                if calibrated else
                f"NOT AVAILABLE — {calibration.get('reason') or 'no verified pitch calibration'}. "
                "Distance and speed are not reported."
            ),
            "metric_classes": {
                "cv_measured": ["position", "frames_visible"],
                ("cv_derived_from_homography" if calibrated else "not_available_uncalibrated"):
                    ["distance", "speed", "acceleration"],
                "cv_heuristic": ["pass", "sprint", "shot", "pressure", "transition", "possession"],
                "not_measured": ["goals", "assists", "tackles", "interceptions", "duels", "pass_accuracy", "shots_on_target"],
            },
        }

        return JSONResponse(result)
    finally:
        os.unlink(tmp_path)


# ── Match Selection (pilot: list existing matches for analysis linking) ──
@app.get("/matches")
async def list_matches_for_analysis():
    """List existing matches so the frontend can pick one before /analyze/full.

    Reads from the existing `matches` table only. Never creates matches.
    Used to satisfy the match-linking requirement without a match-management UI.
    """
    from db.supabase_client import supabase as _sb
    if _sb is None:
        return JSONResponse({"matches": [], "supabase_enabled": False,
                             "error": "SUPABASE_URL / SUPABASE_ANON_KEY not set on backend"})
    try:
        resp = _sb.table("matches").select(
            "id,home_team,away_team,match_date,venue,competition,season,is_completed"
        ).order("match_date", desc=True).limit(50).execute()
        matches = []
        for row in (resp.data or []):
            has_replay = False
            analysis_rows = _sb.table("video_analyses").select("analysis_data").eq(
                "match_id", str(row.get("id"))
            ).limit(10).execute()
            for analysis_row in (analysis_rows.data or []):
                payload = (analysis_row or {}).get("analysis_data")
                if isinstance(payload, dict) and isinstance(payload.get("replay_artifact"), dict):
                    has_replay = True
                    break
            row["has_replay"] = has_replay
            matches.append(row)
        return JSONResponse({"matches": matches, "supabase_enabled": True})
    except Exception as e:
        return JSONResponse({"matches": [], "supabase_enabled": True, "error": str(e)}, status_code=500)


# ── Replay Artifact Retrieval (same persisted run, no replay recompute) ──
@app.get("/replay/match/{match_id}")
async def get_replay_artifact(match_id: str):
    """Return the persisted replay artifact for one analyzed match.

    Uses the same video_analyses.analysis_data store as Match Intelligence, with
    the documented read-only local run-artifact fallback. It intentionally does
    not reconstruct motion from the intelligence summary.
    """
    try:
        from db.supabase_client import supabase as _sb
        from db.replay_artifact import find_latest_replay_for_match, normalize_replay_artifact, validate_replay_artifact
        replay = None
        replay_rows = []
        if _sb is not None:
            try:
                response = _sb.table("video_analyses").select("analysis_data").eq(
                    "match_id", str(match_id)
                ).order("created_at", desc=True).limit(10).execute()
                replay_rows = response.data or []
            except Exception:
                replay_rows = []
            replay = find_latest_replay_for_match(replay_rows, match_id)
        if replay is None:
            replay = _load_local_replay_artifact(match_id)
        if replay is None:
            local_run = _load_local_run_artifact(match_id)
            if isinstance(local_run, dict):
                replay = local_run.get("replay_artifact")
        if replay is not None:
            replay = normalize_replay_artifact(replay)
            validate_replay_artifact(replay)
        if replay is None:
            return JSONResponse(
                {"status": "no_replay_data", "match_id": match_id},
                status_code=404,
            )
        replay["supabase_available"] = bool(_sb)
        replay["local_artifact_fallback_used"] = (
            not bool(_sb) or (
                (replay.get("persistence_provenance") or {}).get("store") == "local_run_artifact_fallback"
            )
        )
        return replay
    except ValueError as exc:
        return JSONResponse(
            {"status": "malformed_replay_data", "match_id": match_id, "error": str(exc)},
            status_code=422,
        )
    except Exception as exc:
        return JSONResponse(
            {"status": "error", "error": str(exc)}, status_code=500
        )


# ── Persisted Analysis Lookup (dashboard reads back from Supabase) ──
@app.get("/analysis/match/{match_id}")
async def get_persisted_analysis(match_id: str):
    """Read back persisted CV analysis rows for a match (from existing `analysis` table).

    Returns track-level rows (player_id NULL) with honest provenance in heatmap_data.
    """
    from db.supabase_client import supabase as _sb
    if _sb is None:
        return JSONResponse({"analysis": [], "supabase_enabled": False})
    try:
        resp = _sb.table("video_analyses").select("*").eq("match_id", str(match_id)).order("created_at", desc=True).execute()
        return JSONResponse({"analysis": [r.get("analysis_data") for r in (resp.data or [])], "supabase_enabled": True, "match_id": match_id})
    except Exception as e:
        return JSONResponse({"analysis": [], "supabase_enabled": True, "error": str(e)}, status_code=500)


# ── Vision Config ─────────────────────────────────────
@app.get("/config")
async def get_current_config():
    """Get current vision pipeline configuration."""
    pipeline = get_pipeline()
    config = pipeline.config
    return {
        "model": config.detection_model_path,
        "device": config.device,
        "confidence_threshold": config.confidence_threshold,
        "tracking_backend": config.tracking_backend,
        "pose_enabled": config.pose_enabled,
        "segmentation_enabled": config.segmentation_enabled,
        "frame_stride": config.frame_stride,
        "sports_ball_class": COCOClasses.SPORTS_BALL,
        "detect_classes": config.detect_classes,
    }


# ── Intelligence Layer Routes ─────────────────────────
from intelligence.ontology import FootballOntology
from intelligence.bridge import IntelligenceBridge
from intelligence.schemas import GRAPH_SCHEMA
from copilot import ScoutCopilot
from feedback import FeedbackStore, ScoutFeedback

_ontology = FootballOntology()
_bridge = IntelligenceBridge(_ontology)
_feedback_store = FeedbackStore()

# Legacy copilot V1 (kept for backward compat)
_copilot = ScoutCopilot(
    _ontology,
    _bridge.role_engine,
    _bridge.dna_engine,
    _bridge.similarity_engine,
    _bridge.scout_engine,
)


# ── Ontology ──────────────────────────────────────────
@app.get("/intelligence/ontology")
async def get_ontology():
    """Get full football ontology (roles, concepts, events)."""
    return _ontology.to_dict()


@app.get("/intelligence/ontology/roles")
async def get_ontology_roles():
    """Get all tactical role definitions."""
    return {rid: {"ar": r.name_ar, "en": r.name_en, "traits": r.key_traits, "zones": r.zone_tendency}
            for rid, r in _ontology.get_all_roles().items()}


@app.get("/intelligence/ontology/concepts")
async def get_ontology_concepts():
    """Get all tactical concept definitions."""
    return {cid: {"ar": c.name_ar, "en": c.name_en, "triggers": c.event_triggers}
            for cid, c in _ontology.get_all_concepts().items()}


@app.get("/intelligence/ontology/events")
async def get_ontology_events():
    """Get all event category definitions."""
    return {eid: {"ar": e.name_ar, "en": e.name_en, "derived_from": e.derived_from}
            for eid, e in _ontology.get_all_event_categories().items()}


# ── Role Evaluation ───────────────────────────────────
class RoleEvalRequest(BaseModel):
    target_role: str


@app.post("/intelligence/roles/evaluate/{track_id}")
async def evaluate_player_role(track_id: int, request: RoleEvalRequest):
    """
    Evaluate a specific player (from latest full analysis) against a role.
    Data source: IntelligenceBridge — populated by /analyze/full → enrich()
    """
    if not _bridge.has_data():
        raise HTTPException(status_code=404, detail="Run /analyze/full first. No analysis data available.")

    result = _bridge.evaluate_role(track_id, request.target_role)
    if result is None:
        raise HTTPException(status_code=400, detail=f"Player {track_id} not found or role '{request.target_role}' invalid.")

    return result


# ── DNA Profiles ──────────────────────────────────────
@app.get("/intelligence/dna")
async def get_dna_traits():
    """Get all available DNA trait definitions."""
    from intelligence.dna import DNA_TRAITS
    return DNA_TRAITS

# ── Player Intelligence Summary ──────────────────────
@app.get("/intelligence/player/{track_id}")
async def get_player_intelligence(track_id: int):
    """
    Get complete intelligence summary for a player.
    Combines DNA, role fit, temporal profile, and recommendations.
    Data source: IntelligenceBridge — populated by /analyze/full.
    """
    if not _bridge.has_data():
        raise HTTPException(status_code=404, detail="No analysis data available. Run /analyze/full first.")

    # Gather all intelligence for this player
    dna_profiles = _bridge._dna_profiles
    dna = dna_profiles.get(track_id)
    if dna is None:
        raise HTTPException(status_code=404, detail=f"Player {track_id} not found in analysis data.")

    # Role evaluations for all roles
    roles = {}
    for rid, r in _ontology.get_all_roles().items():
        try:
            result = _bridge.evaluate_role(track_id, rid)
            if result:
                roles[rid] = result
        except Exception:
            pass

    # Temporal profile
    temporal = _bridge.get_temporal_profile(track_id)

    # Explanation
    try:
        explain = _bridge.explain("role_fit", {"track_id": track_id, "role": list(roles.keys())[0] if roles else "unknown"})
    except Exception:
        explain = None

    return {
        "track_id": track_id,
        "dna": {
            "team": dna.team,
            "traits": dna.traits,
            "labels": dna.labels,
            "consistency_score": dna.consistency_score,
        },
        "role_fits": roles,
        "temporal_profile": temporal,
        "explanation": explain,
    }

@app.get("/intelligence/players")
async def get_all_players_intelligence():
    """
    Get intelligence summary for ALL players from latest analysis.
    Returns list of {track_id, team, labels, consistency, best_role, role_score}.
    """
    if not _bridge.has_data():
        raise HTTPException(status_code=404, detail="No analysis data available. Run /analyze/full first.")

    players = []
    for track_id, dna in _bridge._dna_profiles.items():
        # Find best role fit
        best_role = None
        best_score = 0
        for rid, r in _ontology.get_all_roles().items():
            try:
                result = _bridge.evaluate_role(track_id, rid)
                if result and result.get("score", 0) > best_score:
                    best_score = result["score"]
                    best_role = rid
            except Exception:
                pass

        players.append({
            "track_id": track_id,
            "team": dna.team,
            "labels": dna.labels,
            "consistency_score": dna.consistency_score,
            "best_role": best_role,
            "best_role_score": round(best_score, 3) if best_score else None,
        })

    return {"players": players}


# ── Similarity ────────────────────────────────────────
class SimilarityRequest(BaseModel):
    source_id: int
    top_n: int = 5


@app.post("/intelligence/similarity")
async def find_similar_players(request: SimilarityRequest):
    """Find stylistically similar players from latest analysis.
    Data source: IntelligenceBridge — REAL DNA profiles only."""
    if not _bridge.has_data():
        raise HTTPException(status_code=404, detail="Run /analyze/full first. No DNA profiles available.")

    result = _bridge.find_similar(request.source_id, top_n=request.top_n)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Player {request.source_id} not found or no candidates available.")

    return result


# ── Scout Recommendations ─────────────────────────────
class ScoutRecRequest(BaseModel):
    club_id: str
    target_role: str
    top_n: int = 5


@app.post("/intelligence/recommend")
async def scout_recommend(request: ScoutRecRequest):
    """Generate contextual recruitment recommendations.
    Data source: IntelligenceBridge — REAL signatures + DNA + ClubIdentity.
    style_weights NOW populated from ClubIdentityEngine (was empty dict before)."""
    if not _bridge.has_data():
        raise HTTPException(status_code=404, detail="Run /analyze/full first. No player data available.")

    result = _bridge.recommend(request.club_id, request.target_role, top_n=request.top_n)
    if result is None:
        raise HTTPException(status_code=404, detail="No complete player profiles or club identity available.")

    return result


# ── Copilot ───────────────────────────────────────────
class CopilotRequest(BaseModel):
    query: str


@app.post("/intelligence/copilot")
async def copilot_query(request: CopilotRequest):
    """
    Arabic-first natural language football intelligence.
    Data source: IntelligenceBridge — REAL data only.

    Examples:
      "اعطني أفضل جناح للتحولات السريعة"
      "لاعب يشبه #7 في التحرك"
      "أنسب محور لنظام الضغط العالي"
    """
    if not _bridge.has_data():
        raise HTTPException(status_code=404, detail="Run /analyze/full first. No analysis data available.")

    # Build profiles dict from bridge caches (REAL data)
    profiles = {}
    for pid, sig in _bridge.get_all_signatures().items():
        dna = _bridge.get_dna(pid)
        if dna:
            profiles[pid] = (sig, dna)

    response = _copilot.query(request.query, player_profiles=profiles)
    return {
        "answer": response.answer_ar,
        "data": response.data,
        "citations": response.citations,
        "query_type": response.query_type,
    }


# ── Feedback ──────────────────────────────────────────
class FeedbackNoteRequest(BaseModel):
    player_id: int
    note: str
    source: str = "scout"


class FeedbackVerdictRequest(BaseModel):
    player_id: int
    role_id: str
    accepted: bool
    note: str = ""
    corrected_role: Optional[str] = None


class FeedbackCorrectionRequest(BaseModel):
    player_id: int
    corrected_role: str
    corrected_score: float
    note: str = ""


@app.post("/intelligence/feedback/note")
async def add_feedback_note(request: FeedbackNoteRequest):
    """Add a scout/coach note on a player."""
    fb = _feedback_store.add_note(request.player_id, request.note, request.source)
    return {"status": "saved", "feedback_id": fb.feedback_id}


@app.post("/intelligence/feedback/verdict")
async def add_feedback_verdict(request: FeedbackVerdictRequest):
    """Accept or reject a recommendation."""
    if request.accepted:
        fb = _feedback_store.accept_recommendation(request.player_id, request.role_id, request.note)
    else:
        fb = _feedback_store.reject_recommendation(
            request.player_id, request.role_id, request.note,
            corrected_role=request.corrected_role or "",
        )
    return {"status": "saved", "feedback_id": fb.feedback_id, "type": fb.feedback_type}


@app.post("/intelligence/feedback/correction")
async def add_feedback_correction(request: FeedbackCorrectionRequest):
    """Add a tactical correction from a coach."""
    fb = _feedback_store.add_correction(request.player_id, request.corrected_role, request.corrected_score, request.note)
    return {"status": "saved", "feedback_id": fb.feedback_id}


@app.get("/intelligence/feedback/insights")
async def get_feedback_insights():
    """Get feedback-driven intelligence insights."""
    return _feedback_store.get_insights()


@app.get("/intelligence/feedback/player/{player_id}")
async def get_player_feedback(player_id: int):
    """Get all feedback for a specific player."""
    feedbacks = _feedback_store.get_for_player(player_id)
    return {"player_id": player_id, "feedbacks": [f.to_dict() for f in feedbacks]}


# ── Graph Schema ──────────────────────────────────────
@app.get("/intelligence/graph/schema")
async def get_graph_schema():
    """Get graph-ready data architecture (schema only — no DB deployed)."""
    return GRAPH_SCHEMA


# ── Temporal Intelligence (new — via Bridge) ─────────
@app.get("/intelligence/temporal/{player_id}")
async def get_temporal_profile(player_id: int):
    """Get temporal evolution profile for a player. REAL data from Bridge."""
    if not _bridge.has_data():
        raise HTTPException(status_code=404, detail="Run /analyze/full first.")
    result = _bridge.get_temporal_profile(player_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"No temporal data for player {player_id}.")
    return result


# ── Match Timeline (new — via Bridge) ───────────────
@app.get("/intelligence/timeline")
async def get_match_timeline():
    """Get match narrative from real event timeline. REAL data from Bridge."""
    if not _bridge.has_data():
        raise HTTPException(status_code=404, detail="Run /analyze/full first.")
    result = _bridge.get_match_timeline()
    if result is None:
        raise HTTPException(status_code=404, detail="No match timeline available.")
    return result


# ── Explainability (new — via Bridge) ────────────────
class ExplainRequest(BaseModel):
    output_type: str  # role_fit | dna | similarity | recommendation | timeline
    data: dict


@app.post("/intelligence/explain")
async def explain_intelligence(request: ExplainRequest):
    """Explain any intelligence output with evidence + confidence."""
    result = _bridge.explain(request.output_type, request.data)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result)
    return result


# ── Intelligence Status ──────────────────────────────
@app.get("/intelligence/status")
async def get_intelligence_status():
    """Check what intelligence data is currently available."""
    return {
        "has_data": _bridge.has_data(),
        "signatures_count": len(_bridge._signatures),
        "dna_profiles_count": len(_bridge._dna_profiles),
        "events_count": len(_bridge._events_timeline),
        "match_meta": _bridge.get_match_meta(),
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5001)

# ═════════════════════════════════════════════════════════════════════
# FOOTBALL INTELLIGENCE ENDPOINTS (Phases 12-16)
# ═════════════════════════════════════════════════════════════════════

from football_intelligence.match_intelligence import MatchIntelligenceEngine
from football_intelligence.season_intelligence import SeasonIntelligenceEngine
from football_intelligence.player_identity import PlayerIdentityEngine, MatchRoster
from calibration.calibrator import PitchCalibrator, CalibrationMode, CalibrationResult
from db.supabase_client import supabase as _supabase_client


def _get_supabase():
    """Get Supabase client if available, else None."""
    try:
        return _supabase_client
    except Exception:
        return None



def _load_local_replay_artifact(match_id: str):
    """Read-only local replay fallback using the same run-artifact layout."""
    local_dir = os.getenv("ADA2AI_LOCAL_ARTIFACT_DIR", "")
    root = Path(local_dir).resolve() if local_dir else None
    if not root or not root.is_dir():
        return None
    candidates = [root / f"{match_id}.json"]
    candidates.extend(path for path in root.glob("*.json") if path not in candidates)
    for path in candidates:
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            continue
        if str(payload.get("match_id") or "") != str(match_id):
            continue
        replay = payload.get("replay_artifact")
        if isinstance(replay, dict):
            return replay
    return None


def _load_local_run_artifact(run_id: str):
    """Read-only lookup of a complete artifact in ADA2AI_LOCAL_ARTIFACT_DIR.

    Used when Supabase is unavailable or the run was never persisted remotely.
    Does not change RLS or remote write behavior.
    """
    local_dir = os.getenv("ADA2AI_LOCAL_ARTIFACT_DIR", "")
    if not local_dir:
        return None
    root = Path(local_dir).resolve()
    if not root.is_dir():
        return None
    candidates = [root / f"{run_id}.json"]
    candidates.extend(p for p in root.glob("*.json") if p not in candidates)
    for candidate in candidates:
        if candidate.parent != root or not candidate.is_file():
            continue
        try:
            from db.run_artifact import validate_run_artifact
            payload = json.loads(candidate.read_text(encoding="utf-8"))
            validate_run_artifact(payload)
            if payload.get("run_id") == run_id:
                return payload
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            continue
    return None


def _get_match_intelligence_engine(calibrated: bool = False):
    """Create a MatchIntelligenceEngine with current settings."""
    return MatchIntelligenceEngine(
        pixels_per_meter=100.0,
        calibrated=calibrated,
        supabase_client=_get_supabase(),
    )


# ── Full Match Intelligence ─────────────────────────

@app.post("/intelligence/match/analyze")
async def analyze_match_intelligence(
    match_id: Optional[str] = Form(None),
    video_path: Optional[str] = Form(None),
    calibrated: bool = Form(False),
):
    """Full match intelligence pipeline: CV → events → player/team/coach/line analysis → editorial → graphics.

    If video_path is provided, runs the vision pipeline first.
    If match_id is provided, tries to use cached/persisted analysis.
    """
    import time
    t0 = time.time()

    # If video_path provided, run the full vision pipeline
    analysis_result = None
    if video_path and os.path.exists(video_path):
        pipeline = get_pipeline()
        analysis_result = pipeline.analyze_video(video_path)
    else:
        # Try to get persisted analysis for this match
        if match_id is not None:
            try:
                sb = _get_supabase()
                if sb:
                    resp = sb.table("video_analyses").select("*").eq("match_id", str(match_id)).execute()
                    if resp.data:
                        persisted_intelligence = _persisted_match_intelligence(resp.data)
                        if persisted_intelligence is not None:
                            persisted_intelligence["processing_time_seconds"] = round(time.time() - t0, 2)
                            return persisted_intelligence
                        analysis_result = _reconstruct_from_persisted(resp.data)
            except Exception:
                pass

    if analysis_result is None:
        return JSONResponse(
            status_code=400,
            content={
                "status": "error",
                "error": "No analysis available. Provide video_path or ensure match_id has persisted analysis.",
            },
        )

    # Generate match intelligence
    # The pipeline's own verified calibration decides; the legacy form flag
    # cannot mark an uncalibrated analysis as calibrated.
    pipeline_calibration = analysis_result.get("calibration") or {}
    calibrated = bool(pipeline_calibration.get("validated"))
    engine = _get_match_intelligence_engine(calibrated=calibrated)
    intelligence = engine.generate_match_intelligence(
        analysis_result=analysis_result,
        match_id=match_id,
        calibration_result=pipeline_calibration or None,
    )

    processing_time = time.time() - t0
    intelligence["processing_time_seconds"] = round(processing_time, 2)

    return intelligence


def _reconstruct_from_persisted(rows: list) -> dict:
    """Reconstruct an analysis result dict from persisted analysis rows."""
    # Full match intelligence is persisted in the existing JSONB column by
    # /analyze/full. Prefer it so a restart does not silently downgrade the
    # dashboard to track-only data.
    for row in rows:
        payload = row.get("heatmap_data") or {}
        if isinstance(payload, dict) and isinstance(payload.get("match_intelligence"), dict):
            persisted = payload["match_intelligence"]
            return {
                "status": "success",
                "players": persisted.get("players", {}),
                "events": persisted.get("events", []),
                "event_counts": {},
                "formation": {},
                "video_info": {},
                "match_intelligence": persisted,
                "analysis_info": {"reconstructed_from_persisted": True},
            }
    players = {}
    for row in rows:
        track_id = row.get("track_id") or row.get("id")
        if track_id is None:
            continue
        players[str(track_id)] = {
            "track_id": track_id,
            "team": row.get("team"),
            "frames_visible": 0,  # Not persisted
            "total_distance_meters": (row.get("total_distance_km") or 0) * 1000,
            "average_speed_mps": (row.get("avg_speed_kmh") or 0) / 3.6,
            "max_speed_mps": (row.get("top_speed_kmh") or 0) / 3.6,
        }
    return {
        "status": "success",
        "players": players,
        "events": [],
        "event_counts": {},
        "formation": {},
        "video_info": {},
        "analysis_info": {"reconstructed_from_persisted": True},
    }


def _persisted_match_intelligence(rows: list) -> Optional[dict]:
    """Return the complete persisted intelligence payload, if available."""
    for row in rows:
        payload = row.get("heatmap_data") or {}
        if isinstance(payload, dict) and isinstance(payload.get("match_intelligence"), dict):
            return _sanitize_persisted_ball_metrics(payload["match_intelligence"])
        payload = row.get("analysis_data")
        if isinstance(payload, dict):
            return _sanitize_persisted_ball_metrics(payload.get("match_intelligence") or payload)
    return None


def _sanitize_persisted_ball_metrics(intelligence: dict) -> dict:
    """Prevent older persisted payloads from presenting ball metrics as facts.

    Older analyses predate ball evidence diagnostics. Until a raw evidence
    record is present, all ball-dependent outputs remain explicitly unavailable
    at read time; this does not rewrite the Supabase row.
    """
    import copy
    result = copy.deepcopy(intelligence)
    evidence = result.get("event_provenance", {}).get("ball_evidence")
    sufficient = isinstance(evidence, dict) and evidence.get("status") == "sufficient_for_ball_events"
    if sufficient:
        return result

    unavailable = {"pass", "possession", "shot", "transition"}
    event_provenance = result.setdefault("event_provenance", {})
    event_provenance["unavailable_events"] = sorted(
        set(event_provenance.get("unavailable_events", [])) | unavailable
    )
    event_provenance["ball_evidence"] = evidence or {
        "status": "insufficient_for_ball_events",
        "provenance": "not_available",
        "note": "Persisted payload predates raw ball-evidence diagnostics.",
    }
    data_quality = result.setdefault("data_quality", {})
    data_quality["unavailable_events"] = sorted(unavailable)
    metrics = set(data_quality.get("not_available_metrics", []))
    metrics.update({"pass_count", "shot_count", "possession", "transition"})
    data_quality["not_available_metrics"] = sorted(metrics)

    for player in (result.get("players", {}) or {}).values():
        technical = player.get("technical", {}) if isinstance(player, dict) else {}
        for key in ("pass_count", "shot_count"):
            metric = technical.get(key)
            if isinstance(metric, dict):
                metric.update({
                    "value": 0,
                    "provenance": "not_available",
                    "confidence": 0,
                    "evidence": "UNAVAILABLE — no sufficient raw ball evidence persisted",
                })
    return result


def _persisted_match_payload(rows: list) -> Optional[dict]:
    """Build the complete dashboard payload from a persisted analysis row."""
    for row in rows:
        payload = row.get("analysis_data")
        if not isinstance(payload, dict):
            continue
        intelligence = payload.get("match_intelligence")
        if not isinstance(intelligence, dict):
            continue
        result = dict(intelligence)
        # Retain raw CV fields alongside the interpreted intelligence so a
        # restart does not erase events, formation, or provenance context.
        for key in ("events", "event_counts", "formation", "video_info", "analysis_info", "data_provenance"):
            if key in payload:
                result[key] = payload[key]
        result["persistence"] = payload.get("persistence_provenance", {})
        return result
    return None


@app.get("/intelligence/match/{match_id}")
async def get_persisted_match_intelligence(match_id: str):
    """Return the complete persisted match intelligence dashboard payload."""
    sb = _get_supabase()
    if not sb:
        return JSONResponse({"status": "error", "error": "Supabase not available"}, status_code=503)
    try:
        resp = sb.table("video_analyses").select("*").eq("match_id", str(match_id)).limit(1).execute()
        payload = _persisted_match_payload(resp.data or [])
        if payload is None:
            return {"status": "no_data", "match_id": match_id}
        payload["match_id"] = match_id
        return payload
    except Exception as e:
        return JSONResponse({"status": "error", "error": str(e)}, status_code=500)


# ── Player Intelligence ──────────────────────────────

@app.get("/intelligence/match/{match_id}/players")
async def get_match_player_intelligence(match_id: str):
    """Get player intelligence for a specific match."""
    try:
        sb = _get_supabase()
        if not sb:
            return {"status": "error", "error": "Supabase not available"}
        resp = sb.table("video_analyses").select("*").eq("match_id", str(match_id)).execute()
        if not resp.data:
            return {"status": "no_data", "match_id": match_id, "players": {}}
        intel = _persisted_match_intelligence(resp.data)
        if intel is None:
            analysis_result = _reconstruct_from_persisted(resp.data)
            engine = _get_match_intelligence_engine()
            intel = engine.generate_match_intelligence(analysis_result, match_id)
        return {
            "status": "success",
            "match_id": match_id,
            "players": intel.get("players", {}),
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


@app.get("/intelligence/run/{run_id}")
async def get_persisted_run_artifact(run_id: str):
    """Return the complete durable artifact for one analysis run.

    The run_id is stored inside video_analyses.analysis_data so this endpoint
    requires no schema change.  Filtering is performed after the scoped
    match-table query because the Supabase client contract differs by version.

    If the remote table has no matching run (or the lookup fails), a
    read-only local file in ADA2AI_LOCAL_ARTIFACT_DIR is returned. This
    does not change RLS or remote writes.
    """
    sb = _get_supabase()
    if sb:
        try:
            from db.run_artifact import find_run_artifact
            resp = sb.table("video_analyses").select("analysis_data").execute()
            payload = find_run_artifact(resp.data or [], run_id)
            if payload is not None:
                return payload
        except Exception:
            payload = _load_local_run_artifact(run_id)
            if payload is not None:
                return payload
            return JSONResponse(
                status_code=500,
                content={"status": "error", "error": "run_artifact_lookup_failed"},
            )
        payload = _load_local_run_artifact(run_id)
        if payload is not None:
            return payload
        return {"status": "no_data", "run_id": run_id}
    payload = _load_local_run_artifact(run_id)
    if payload is not None:
        return payload
    return JSONResponse({"status": "error", "error": "Supabase not available"}, status_code=503)


# ── Team Intelligence ────────────────────────────────

@app.get("/intelligence/match/{match_id}/teams")
async def get_match_team_intelligence(match_id: str):
    """Get team intelligence for a specific match."""
    try:
        sb = _get_supabase()
        if not sb:
            return {"status": "error", "error": "Supabase not available"}
        resp = sb.table("video_analyses").select("*").eq("match_id", str(match_id)).execute()
        if not resp.data:
            return {"status": "no_data", "match_id": match_id, "teams": {}}
        intel = _persisted_match_intelligence(resp.data)
        if intel is None:
            analysis_result = _reconstruct_from_persisted(resp.data)
            engine = _get_match_intelligence_engine()
            intel = engine.generate_match_intelligence(analysis_result, match_id)
        return {
            "status": "success",
            "match_id": match_id,
            "teams": intel.get("teams", {}),
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


# ── Line Analysis ────────────────────────────────────

@app.get("/intelligence/match/{match_id}/lines")
async def get_match_line_analysis(match_id: str):
    """Get line/unit analysis for a specific match."""
    try:
        sb = _get_supabase()
        if not sb:
            return {"status": "error", "error": "Supabase not available"}
        resp = sb.table("video_analyses").select("*").eq("match_id", str(match_id)).execute()
        if not resp.data:
            return {"status": "no_data", "match_id": match_id, "lines": {}}
        intel = _persisted_match_intelligence(resp.data)
        if intel is None:
            analysis_result = _reconstruct_from_persisted(resp.data)
            engine = _get_match_intelligence_engine()
            intel = engine.generate_match_intelligence(analysis_result, match_id)
        return {
            "status": "success",
            "match_id": match_id,
            "lines": intel.get("lines", {}),
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


# ── Coach Intelligence ───────────────────────────────

@app.get("/intelligence/match/{match_id}/coach")
async def get_match_coach_intelligence(match_id: str):
    """Get coach intelligence for a specific match."""
    try:
        sb = _get_supabase()
        if not sb:
            return {"status": "error", "error": "Supabase not available"}
        resp = sb.table("video_analyses").select("*").eq("match_id", str(match_id)).execute()
        if not resp.data:
            return {"status": "no_data", "match_id": match_id, "coach": {}}
        intel = _persisted_match_intelligence(resp.data)
        if intel is None:
            analysis_result = _reconstruct_from_persisted(resp.data)
            engine = _get_match_intelligence_engine()
            intel = engine.generate_match_intelligence(analysis_result, match_id)
        return {
            "status": "success",
            "match_id": match_id,
            "coach": intel.get("coach", {}),
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


# ── Editorial (Stories + Script) ─────────────────────

@app.get("/intelligence/match/{match_id}/editorial")
async def get_match_editorial(match_id: str):
    """Get weekly editorial (stories + script) for a specific match."""
    try:
        sb = _get_supabase()
        if not sb:
            return {"status": "error", "error": "Supabase not available"}
        resp = sb.table("video_analyses").select("*").eq("match_id", str(match_id)).execute()
        if not resp.data:
            return {"status": "no_data", "match_id": match_id, "editorial": {}}
        intel = _persisted_match_intelligence(resp.data)
        if intel is None:
            analysis_result = _reconstruct_from_persisted(resp.data)
            engine = _get_match_intelligence_engine()
            intel = engine.generate_match_intelligence(analysis_result, match_id)
        return {
            "status": "success",
            "match_id": match_id,
            "editorial": intel.get("editorial", {}),
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


# ── Graphics Data ────────────────────────────────────

@app.get("/intelligence/match/{match_id}/graphics")
async def get_match_graphics(match_id: str):
    """Get graphics data for a specific match."""
    try:
        sb = _get_supabase()
        if not sb:
            return {"status": "error", "error": "Supabase not available"}
        resp = sb.table("video_analyses").select("*").eq("match_id", str(match_id)).execute()
        if not resp.data:
            return {"status": "no_data", "match_id": match_id, "graphics": {}}
        intel = _persisted_match_intelligence(resp.data)
        if intel is None:
            analysis_result = _reconstruct_from_persisted(resp.data)
            engine = _get_match_intelligence_engine()
            intel = engine.generate_match_intelligence(analysis_result, match_id)
        return {
            "status": "success",
            "match_id": match_id,
            "graphics": intel.get("graphics", {}),
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


# ── Season Intelligence ───────────────────────────────

@app.get("/season/intelligence")
async def get_season_intelligence(query: Optional[str] = None):
    """Get season intelligence summary or run a specific query.

    Query params:
      ?query=most_improved_player
      ?query=team_trajectory
      ?query=current_vs_previous_match
      etc.

    Without query param: returns summary of available data.
    """
    engine = SeasonIntelligenceEngine(supabase_client=_get_supabase())
    if query:
        result = engine.query(query)
        return result.to_dict()
    else:
        return engine.get_summary()


# ── Calibration ──────────────────────────────────────

class CalibrationCorrespondence(BaseModel):
    image_x: float
    image_y: float
    pitch_x: float  # meters
    pitch_y: float  # meters
    landmark_name: str = ""


@app.post("/calibration/manual")
async def set_manual_calibration(correspondences: List[CalibrationCorrespondence]):
    """Set manual pitch calibration from image-to-pitch correspondences.

    Requires at least 4 correspondences for homography.
    """
    if len(correspondences) < 4:
        return JSONResponse(
            status_code=400,
            content={"error": "Need at least 4 correspondences for homography"},
        )

    calibrator = PitchCalibrator()
    corr_list = [
        {
            "image": (c.image_x, c.image_y),
            "pitch": (c.pitch_x, c.pitch_y),
            "landmark": c.landmark_name,
        }
        for c in correspondences
    ]

    result = calibrator.calibrate_manual(corr_list)
    return {
        "status": "calibrated" if result.is_calibrated else "failed",
        "calibration": result.to_dict(),
    }


# ── Player Identity ──────────────────────────────────

class IdentityConfirmation(BaseModel):
    track_id: int
    player_id: int


class RosterEntry(BaseModel):
    jersey_number: int
    player_id: int
    name: str = ""
    position: str = ""


_identity_engine = PlayerIdentityEngine()


@app.post("/identity/roster/{team_id}")
async def set_team_roster(team_id: int, entries: List[RosterEntry]):
    """Set the match roster for a team (for roster-assisted identity)."""
    roster = MatchRoster(team_id=team_id)
    for entry in entries:
        roster.add_player(entry.jersey_number, entry.player_id, entry.name, entry.position)
    _identity_engine.set_roster(team_id, roster)
    return {"status": "ok", "team_id": team_id, "players_loaded": len(entries)}


@app.post("/identity/confirm")
async def confirm_player_identity(confirmation: IdentityConfirmation):
    """Human confirms a track_id → player_id mapping."""
    _identity_engine.confirm_identity(confirmation.track_id, confirmation.player_id)
    return {"status": "confirmed", "track_id": confirmation.track_id, "player_id": confirmation.player_id}


@app.post("/identity/reject/{track_id}")
async def reject_identity(track_id: int):
    """Human rejects an AI identity suggestion."""
    _identity_engine.reject_identity(track_id)
    return {"status": "rejected", "track_id": track_id}


@app.get("/identity/report")
async def get_identity_report():
    """Get the current identity mapping report."""
    return _identity_engine.get_identity_report()
