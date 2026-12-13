"""Video form analysis endpoints (Phase 2 MVP: Romanian deadlift).

Flow
    1. client uploads the video with the existing POST /uploads/sign (bucket physique-videos)
    2. POST /analysis            → validates ownership + limits, creates a 'queued' row
    3. POST /analysis/{id}/run   → runs the pipeline synchronously (≈ 1 min), stores the
                                   annotated video + report image, returns the finished row
Clients read rows directly from Supabase (RLS) and media via the existing /uploads/signed-url.
Writes happen here, with the service role, only after ownership checks — no new queue/cron.
"""
from __future__ import annotations

import logging
import os
import re
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ..deps import AuthUser, require_athlete
from ..supabase_service import get_athlete_profile, get_service_client

log = logging.getLogger("physique.analysis")
router = APIRouter()

TABLE = "physique_video_analyses"
BUCKET = "physique-videos"
ALLOWED_EXT = {"mp4", "mov", "m4v", "webm"}
MOVEMENTS = {"romanian_deadlift"}

MAX_MB = float(os.getenv("ANALYSIS_MAX_MB", "150"))
MAX_SECONDS = float(os.getenv("ANALYSIS_MAX_SECONDS", "60"))
DAILY_LIMIT = int(os.getenv("ANALYSIS_DAILY_LIMIT", "10"))
STALE_AFTER = timedelta(minutes=int(os.getenv("ANALYSIS_STALE_MINUTES", "15")))
_slots = threading.BoundedSemaphore(int(os.getenv("ANALYSIS_MAX_CONCURRENT", "2")))

_PATH_RE = re.compile(r"^[0-9a-fA-F-]{36}/[A-Za-z0-9._\-]{1,200}$")


class AnalysisCreate(BaseModel):
    video_path: str = Field(..., description="Storage path returned by /uploads/sign (physique-videos)")
    movement: str = "romanian_deadlift"
    load_kg: Optional[float] = Field(None, ge=0, le=1000)
    workout_log_id: Optional[str] = None


def validate_video_path(path: str, uid: str) -> str:
    """The video must be a direct child of the caller's own folder with a video extension."""
    if not _PATH_RE.match(path or "") or ".." in path:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "We couldn't find that video. Please upload it again.")
    if path.split("/", 1)[0].lower() != uid.lower():
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only check your own videos.")
    if path.rsplit(".", 1)[-1].lower() not in ALLOWED_EXT:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Please upload a video in one of these formats: {', '.join(sorted(ALLOWED_EXT))}.")
    return path


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _get_row(client, analysis_id: str) -> dict[str, Any]:
    res = client.table(TABLE).select("*").eq("id", analysis_id).limit(1).execute()
    if not res.data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Form check not found.")
    return res.data[0]


def _update(client, analysis_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    res = client.table(TABLE).update(patch).eq("id", analysis_id).execute()
    return (res.data or [{}])[0]


def _notify_coach(client, athlete_id: str, analysis_id: str, report: dict[str, Any]) -> None:
    """Tell the athlete's active coach a form check is ready (existing physique_notifications table).

    Best-effort: a notification problem must never fail or roll back a finished analysis.
    One analysis -> at most one notification, because /run returns early for finished rows.
    """
    try:
        rel = client.table("physique_coach_athletes").select("coach_id") \
            .eq("athlete_id", athlete_id).eq("status", "active").limit(1).execute()
        if not rel.data:
            return
        name = ((get_athlete_profile(athlete_id) or {}).get("display_name") or "").strip() or "Athlete"
        reps = len(report.get("reps") or [])
        ok = report.get("status") == "ok"
        client.table("physique_notifications").insert({
            "recipient_id": rel.data[0]["coach_id"],
            "actor_id": athlete_id,
            "type": "form_analysis_ready",
            "title": "New form check",
            "body": f"{name} · Romanian deadlift · " + (f"{reps} reps" if ok else "needs a clearer video"),
            "entity_type": "video_analysis",
            "entity_id": analysis_id,
        }).execute()
    except Exception:  # noqa: BLE001
        log.exception("coach notification failed for analysis %s", analysis_id)


@router.post("/analysis", status_code=status.HTTP_201_CREATED)
def create_analysis(body: AnalysisCreate, user: AuthUser = Depends(require_athlete)) -> dict[str, Any]:
    if body.movement not in MOVEMENTS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "That exercise isn't supported yet.")
    path = validate_video_path(body.video_path, user.uid)
    client = get_service_client()
    if get_athlete_profile(user.uid) is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Complete your athlete profile first")

    # fail rows abandoned by a crashed worker so they don't block the athlete forever
    stale = _iso(_now() - STALE_AFTER)
    client.table(TABLE).update({"status": "failed", "error": "Timed out. Please try again."}) \
        .eq("athlete_id", user.uid).in_("status", ["queued", "processing"]).lt("created_at", stale).execute()

    busy = client.table(TABLE).select("id").eq("athlete_id", user.uid).in_("status", ["queued", "processing"]).limit(1).execute()
    if busy.data:
        raise HTTPException(status.HTTP_409_CONFLICT, "A form check is already running. Please wait for it to finish.")
    today = client.table(TABLE).select("id").eq("athlete_id", user.uid).gte("created_at", _iso(_now() - timedelta(days=1))).execute()
    if len(today.data or []) >= DAILY_LIMIT:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, f"You've reached today's limit of {DAILY_LIMIT} form checks. Try again tomorrow.")

    row = {
        "athlete_id": user.uid,
        "movement": body.movement,
        "load_kg": body.load_kg,
        "video_path": path,
        "workout_log_id": body.workout_log_id,
        "status": "queued",
    }
    res = client.table(TABLE).insert(row).execute()
    if not res.data:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "We couldn't start the form check. Please try again.")
    return res.data[0]


@router.post("/analysis/{analysis_id}/run")
def run_analysis_endpoint(analysis_id: str, user: AuthUser = Depends(require_athlete)) -> dict[str, Any]:
    client = get_service_client()
    row = _get_row(client, analysis_id)
    if row["athlete_id"] != user.uid:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Form check not found.")  # don't reveal other athletes' ids
    if row["status"] == "done":
        return row
    if row["status"] == "processing":
        raise HTTPException(status.HTTP_409_CONFLICT, "This form check is already running.")
    if not _slots.acquire(blocking=False):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "The form check is busy right now. Try again in a minute.")

    started = time.monotonic()
    out_prefix = f"{user.uid}/analysis/{analysis_id}"
    _update(client, analysis_id, {"status": "processing", "started_at": _iso(_now()), "error": None})
    try:
        # lazy: heavy deps (numpy / cv2 / mediapipe) only load when an analysis actually runs
        from ..analysis.landmarks import VideoError
        from ..analysis.pipeline import run_analysis
        from ..analysis.rdl import VERSION

        try:
            data = client.storage.from_(BUCKET).download(row["video_path"])
        except Exception as exc:  # noqa: BLE001
            raise VideoError("Could not read the uploaded video. Please upload it again.") from exc
        if not data or len(data) > MAX_MB * 1024 * 1024:
            raise VideoError(f"Video is too large (limit {MAX_MB:.0f} MB).")

        athlete = get_athlete_profile(user.uid) or {}
        height = athlete.get("height_cm")
        with tempfile.TemporaryDirectory(prefix="physique-analysis-") as tmp:
            src = os.path.join(tmp, "input." + row["video_path"].rsplit(".", 1)[-1].lower())
            with open(src, "wb") as fh:
                fh.write(data)
            del data
            out = run_analysis(
                src, os.path.join(tmp, "out"), movement=row["movement"],
                height_cm=float(height) if height else None,
                load_kg=float(row["load_kg"]) if row.get("load_kg") is not None else None,
                max_seconds=MAX_SECONDS, date_text=_now().strftime("%d %b %Y"),
            )
            with open(out.video_path, "rb") as fh:
                client.storage.from_(BUCKET).upload(f"{out_prefix}/annotated.mp4", fh.read(),
                                                    {"content-type": "video/mp4", "upsert": "true"})
            with open(out.image_path, "rb") as fh:
                client.storage.from_(BUCKET).upload(f"{out_prefix}/report.png", fh.read(),
                                                    {"content-type": "image/png", "upsert": "true"})
        finished = _update(client, analysis_id, {
            "status": "done",
            "report": out.report,
            "annotated_video_path": f"{out_prefix}/annotated.mp4",
            "report_image_path": f"{out_prefix}/report.png",
            "analyzer_version": VERSION,
            "duration_ms": int((time.monotonic() - started) * 1000),
            "completed_at": _iso(_now()),
            "error": None,
        })
        _notify_coach(client, user.uid, analysis_id, out.report)
        return finished
    except Exception as exc:  # noqa: BLE001
        user_facing = type(exc).__name__ == "VideoError"
        if not user_facing:
            log.exception("analysis %s failed", analysis_id)
        _update(client, analysis_id, {
            "status": "failed",
            "error": str(exc) if user_facing else "The form check didn't work. Please try again with a shorter, clear side-view video.",
            "completed_at": _iso(_now()),
            "duration_ms": int((time.monotonic() - started) * 1000),
        })
        if user_facing:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "The form check failed. Please try again.")
    finally:
        _slots.release()
