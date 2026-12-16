"""Check-in image analysis — V0.1 visual progress intelligence."""
from __future__ import annotations

import base64
import logging
import time
from pathlib import PurePosixPath
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, status

from ..ai_provider import ImageInput, ProviderError, analyze_image_json
from ..deps import AuthUser, require_coach_or_athlete
from ..schemas import ImageAnalysisResponse
from ..supabase_service import get_service_client, is_assigned_coach

router = APIRouter()
logger = logging.getLogger("ada2physique.image_analysis")

ANALYSIS_VERSION = "v0.1"
ANALYSIS_TITLE = "AI Visual Analysis v0.1"
BUCKET = "physique-photos"
ANGLE_KEYS = ("front", "side", "back")
REPORT_KIND = "progress"

QUALITY_SYSTEM = (
    "You are a conservative athletic progress-image quality checker. "
    "You do not diagnose health or body composition. Judge only whether each image is suitable "
    "for visual comparison. Return strict JSON only."
)
QUALITY_SCHEMA = (
    '{"front":{"status":"PASS|WARNING|FAIL","confidence":number,"reason":string},'
    '"side":{"status":"PASS|WARNING|FAIL","confidence":number,"reason":string},'
    '"back":{"status":"PASS|WARNING|FAIL","confidence":number,"reason":string}}'
)
ANALYSIS_SYSTEM = (
    "You are an elite bodybuilding coach's visual progress assistant. "
    "Compare only like-for-like angles. Produce structured visual observations, not medical or "
    "body-composition diagnoses. Do not estimate exact body-fat percentage. Do not claim hidden "
    "anatomy or unsupported facts. Use UNCERTAIN whenever image quality, pose, lighting, or "
    "framing prevents a reliable conclusion. Return strict JSON only."
)
ANALYSIS_SCHEMA = (
    '{"baseline":{"available":boolean,"previous_check_in_id":string|null,"comparison_scope":string|null},'
    '"observations":[{"angle":"front|side|back","area":string,'
    '"trend":"IMPROVING|STABLE|DECREASING|UNCERTAIN","confidence":number,'
    '"observation":string,"evidence":string}],'
    '"summary":{"overall":string,"positive_changes":[string],"stable_areas":[string],'
    '"uncertain_areas":[string]}}'
)


def _label_from_path(path: str) -> Optional[str]:
    base = PurePosixPath(path).name.lower()
    for angle in ANGLE_KEYS:
        if angle in base:
            return angle
    return None


def _map_paths(photo_urls: list[str]) -> dict[str, str]:
    mapped: dict[str, str] = {}
    unmatched: list[str] = []
    for path in photo_urls:
        label = _label_from_path(path)
        if label:
            mapped.setdefault(label, path)
        else:
            unmatched.append(path)
    for angle, path in zip(ANGLE_KEYS, unmatched):
        mapped.setdefault(angle, path)
    return mapped


def _media_type(path: str) -> str:
    suffix = PurePosixPath(path).suffix.lower()
    return {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }.get(suffix, "image/jpeg")


def _download_image(client, path: str) -> ImageInput:
    try:
        signed = client.storage.from_(BUCKET).create_signed_url(path, 600)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not create secure image access",
        ) from exc
    url = signed.get("signedURL") or signed.get("signed_url")
    if not url:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not create secure image access",
        )
    try:
        with httpx.Client(timeout=30.0, follow_redirects=True) as http:
            response = http.get(url)
        response.raise_for_status()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not load check-in image",
        ) from exc
    return ImageInput(media_type=_media_type(path), data=base64.b64encode(response.content).decode())


def _load_check_in(client, check_in_id: str) -> dict:
    res = client.table("physique_check_ins").select("*").eq("id", check_in_id).limit(1).execute()
    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Check-in not found")
    return res.data[0]


def _authorize(check_in: dict, user: AuthUser) -> None:
    athlete_id = check_in["athlete_id"]
    if user.role == "athlete" and athlete_id != user.uid:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your check-in")
    if user.role == "coach" and not is_assigned_coach(user.uid, athlete_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not assigned to this athlete")


def _previous_check_in(client, check_in: dict) -> Optional[dict]:
    res = (
        client.table("physique_check_ins")
        .select("id,check_in_date,photo_urls")
        .eq("athlete_id", check_in["athlete_id"])
        .lt("check_in_date", check_in["check_in_date"])
        .neq("id", check_in["id"])
        .order("check_in_date", desc=True)
        .limit(1)
        .execute()
    )
    if not res.data:
        return None
    previous = res.data[0]
    if not previous.get("photo_urls"):
        return None
    return previous


def _existing_analysis(client, check_in_id: str) -> Optional[dict]:
    res = (
        client.table("physique_ai_reports")
        .select("*")
        .eq("source_ref", check_in_id)
        .eq("report_kind", REPORT_KIND)
        .ilike("title", ANALYSIS_TITLE)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    return res.data[0] if res.data else None


@router.post("/checkins/{check_in_id}/analyze", response_model=ImageAnalysisResponse)
def analyze_checkin_images(
    check_in_id: str,
    user: AuthUser = Depends(require_coach_or_athlete),
) -> ImageAnalysisResponse:
    started = time.monotonic()
    client = get_service_client()
    check_in = _load_check_in(client, check_in_id)
    _authorize(check_in, user)

    existing = _existing_analysis(client, check_in_id)
    if existing and existing["details"].get("status") == "COMPLETED":
        return ImageAnalysisResponse(**existing["details"])

    current_paths = _map_paths(check_in.get("photo_urls", []))
    missing = [angle for angle in ANGLE_KEYS if angle not in current_paths]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing required photo angles: {', '.join(missing)}",
        )

    previous = _previous_check_in(client, check_in)
    previous_paths = _map_paths(previous.get("photo_urls", [])) if previous else {}

    logger.info(
        "image_analysis_started check_in_id=%s athlete_id=%s",
        check_in_id,
        check_in["athlete_id"],
    )

    try:
        current_images = {
            angle: _download_image(client, current_paths[angle]) for angle in ANGLE_KEYS
        }
        previous_images = {
            angle: _download_image(client, previous_paths[angle])
            for angle in ANGLE_KEYS
            if angle in previous_paths
        }

        quality_prompt_parts: list[str] = []
        for angle in ANGLE_KEYS:
            quality_prompt_parts.append(
                f"Image {angle}: current check-in {check_in['check_in_date']}."
            )
        quality_prompt = (
            "Assess whether each image is usable for a like-for-like progress comparison. "
            + " ".join(quality_prompt_parts)
        )
        quality_result, _quality_ai = analyze_image_json(
            quality_prompt,
            QUALITY_SYSTEM,
            QUALITY_SCHEMA,
            [current_images[angle] for angle in ANGLE_KEYS],
        )

        usable_angles = [
            angle for angle in ANGLE_KEYS
            if quality_result.get(angle, {}).get("status") in ("PASS", "WARNING")
        ]
        failed_angles = [angle for angle in ANGLE_KEYS if angle not in usable_angles]
        if not usable_angles:
            raise ValueError("No usable images for analysis")

        analysis_prompt_parts = [
            f"Current check-in date: {check_in['check_in_date']}."
        ]
        if previous:
            analysis_prompt_parts.append(
                f"Previous comparable check-in date: {previous['check_in_date']}."
            )
        else:
            analysis_prompt_parts.append("Baseline not available.")
        analysis_prompt_parts.append(
            "Compare only front to front, side to side, and back to back. "
            "Use UNCERTAIN when visual evidence is weak. Do not estimate exact body fat."
        )

        vision_images: list[ImageInput] = []
        for angle in usable_angles:
            vision_images.append(current_images[angle])
            if angle in previous_images:
                vision_images.append(previous_images[angle])

        analysis_result, analysis_ai = analyze_image_json(
            " ".join(analysis_prompt_parts),
            ANALYSIS_SYSTEM,
            ANALYSIS_SCHEMA,
            vision_images,
        )

        details = {
            "id": existing["id"] if existing else None,
            "check_in_id": check_in_id,
            "athlete_id": check_in["athlete_id"],
            "analysis_version": ANALYSIS_VERSION,
            "status": "COMPLETED",
            "quality": quality_result,
            "baseline": analysis_result.get("baseline", {
                "available": bool(previous),
                "previous_check_in_id": previous["id"] if previous else None,
                "comparison_scope": "previous_checkin" if previous else None,
            }),
            "observations": analysis_result.get("observations", []),
            "summary": analysis_result.get("summary", {
                "overall": "Visual analysis completed.",
                "positive_changes": [],
                "stable_areas": [],
                "uncertain_areas": failed_angles,
            }),
            "model": analysis_ai.model,
            "error_message": None,
        }

        if existing:
            client.table("physique_ai_reports").update({
                "details": details,
                "summary": details["summary"]["overall"],
                "model_used": analysis_ai.model,
                "tokens_used": analysis_ai.tokens,
            }).eq("id", existing["id"]).execute()
            report_id = existing["id"]
        else:
            inserted = client.table("physique_ai_reports").insert({
                "athlete_id": check_in["athlete_id"],
                "report_kind": REPORT_KIND,
                "source_ref": check_in_id,
                "title": ANALYSIS_TITLE,
                "summary": details["summary"]["overall"],
                "details": details,
                "model_used": analysis_ai.model,
                "tokens_used": analysis_ai.tokens,
            }).execute().data
            report_id = inserted[0]["id"]
            details["id"] = report_id

        logger.info(
            "image_analysis_completed check_in_id=%s report_id=%s model=%s latency_ms=%d",
            check_in_id,
            report_id,
            analysis_ai.model,
            int((time.monotonic() - started) * 1000),
        )
        return ImageAnalysisResponse(**details)

    except ProviderError as exc:
        message = "AI visual analysis unavailable. Coach review can continue normally."
        if existing:
            existing_details = existing["details"]
            existing_details["status"] = "FAILED"
            existing_details["error_message"] = message
            client.table("physique_ai_reports").update({
                "details": existing_details,
                "summary": message,
            }).eq("id", existing["id"]).execute()
        logger.warning(
            "image_analysis_provider_failed check_in_id=%s type=%s",
            check_in_id,
            exc.error_type,
        )
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=message)

    except Exception as exc:
        message = "AI visual analysis unavailable. Coach review can continue normally."
        if existing:
            existing_details = existing["details"]
            existing_details["status"] = "FAILED"
            existing_details["error_message"] = message
            client.table("physique_ai_reports").update({
                "details": existing_details,
                "summary": message,
            }).eq("id", existing["id"]).execute()
        logger.warning(
            "image_analysis_failed check_in_id=%s error=%s",
            check_in_id,
            type(exc).__name__,
        )
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=message)


@router.get("/checkins/{check_in_id}/analysis", response_model=ImageAnalysisResponse)
def get_checkin_analysis(
    check_in_id: str,
    user: AuthUser = Depends(require_coach_or_athlete),
) -> ImageAnalysisResponse:
    client = get_service_client()
    check_in = _load_check_in(client, check_in_id)
    _authorize(check_in, user)
    existing = _existing_analysis(client, check_in_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found")
    details = existing["details"]
    if details.get("status") != "COMPLETED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Analysis not completed")
    details["id"] = existing["id"]
    return ImageAnalysisResponse(**details)
