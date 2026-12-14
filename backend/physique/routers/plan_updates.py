"""Subscriptions (no payment) + plan-update requests with AI drafts approved by the coach.

Flow
    athlete  -> inserts a 'pending' physique_subscriptions row (direct, RLS) for one of the coach's offers
    coach    -> POST /subscriptions/{id}/confirm            (activates via the service-only SQL function)
    athlete  -> POST /plan-updates {kind, note}              (needs an ACTIVE subscription)
    coach    -> POST /plan-updates/{id}/draft                (AI draft, stored in a coach-only table)
    coach    -> POST /plan-updates/{id}/decision {approve}   (approve = apply to programs / nutrition)

Nothing here moves money. Every write uses the service role *after* the checks below; the
unapproved AI draft is never readable by the athlete (separate table, coach-only RLS).
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ..deps import AuthUser, require_athlete, require_coach
from ..supabase_service import get_athlete_profile, get_service_client

log = logging.getLogger("physique.plan_updates")
router = APIRouter()

REQ = "physique_plan_update_requests"
DRAFTS = "physique_plan_update_drafts"
DAILY_LIMIT = 5


class PlanUpdateCreate(BaseModel):
    kind: Literal["training", "nutrition"]
    note: str = Field(..., min_length=3, max_length=1000)


class SubscribeRequest(BaseModel):
    offer_id: str = Field(..., min_length=8, max_length=64)


class Decision(BaseModel):
    approve: bool
    coach_note: Optional[str] = Field(None, max_length=1000)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _notify(client, recipient: str, actor: str, type_: str, title: str, body: str, entity_type: str, entity_id: str) -> None:
    """Best-effort in-app notification (existing physique_notifications); never fails the request."""
    try:
        client.table("physique_notifications").insert({
            "recipient_id": recipient, "actor_id": actor, "type": type_, "title": title,
            "body": body, "entity_type": entity_type, "entity_id": entity_id,
        }).execute()
    except Exception:  # noqa: BLE001
        log.exception("notification %s failed", type_)


def _one(client, table: str, **eq) -> Optional[dict[str, Any]]:
    q = client.table(table).select("*")
    for k, v in eq.items():
        q = q.eq(k, v)
    res = q.limit(1).execute()
    return res.data[0] if res.data else None


# ───────────────────────── subscription request (athlete) ─────────────────────────
@router.post("/subscriptions", status_code=status.HTTP_201_CREATED)
def request_subscription(body: SubscribeRequest, user: AuthUser = Depends(require_athlete)) -> dict[str, Any]:
    """Create (or re-open) a 'pending' subscription to one of the athlete's own coach's active offers."""
    client = get_service_client()
    offer = _one(client, "physique_coach_offers", id=body.offer_id)
    if not offer or not offer.get("is_active"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Offer not found")
    if not _one(client, "physique_coach_athletes", athlete_id=user.uid, coach_id=offer["coach_id"], status="active"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only subscribe to an offer from your own coach")
    existing = _one(client, "physique_subscriptions", athlete_id=user.uid, coach_id=offer["coach_id"])
    if existing and existing["status"] in ("pending", "active"):
        raise HTTPException(status.HTTP_409_CONFLICT, f"You already have a {existing['status']} subscription")
    if existing:  # cancelled / expired / paused -> ask again
        client.table("physique_subscriptions").update({"status": "pending", "offer_id": offer["id"], "ended_at": None}).eq("id", existing["id"]).execute()
        sub = _one(client, "physique_subscriptions", id=existing["id"])
    else:
        res = client.table("physique_subscriptions").insert({
            "athlete_id": user.uid, "coach_id": offer["coach_id"], "offer_id": offer["id"], "status": "pending"}).execute()
        if not res.data:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Could not create the subscription request")
        sub = res.data[0]
    name = ((get_athlete_profile(user.uid) or {}).get("display_name") or "").strip() or "Athlete"
    _notify(client, offer["coach_id"], user.uid, "subscription_requested", "Subscription requested",
            f"{name} · {offer.get('name', 'package')}", "subscription", sub["id"])
    return sub


# ───────────────────────── subscription confirmation (coach) ─────────────────────────
@router.post("/subscriptions/{subscription_id}/confirm")
def confirm_subscription(subscription_id: str, user: AuthUser = Depends(require_coach)) -> dict[str, Any]:
    client = get_service_client()
    sub = _one(client, "physique_subscriptions", id=subscription_id)
    if not sub or sub["coach_id"] != user.uid:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subscription not found")
    if sub["status"] == "active":
        return sub
    if sub["status"] != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "This subscription has already been handled.")
    try:
        client.rpc("physique_activate_subscription", {"p_subscription_id": subscription_id}).execute()
    except Exception as exc:  # noqa: BLE001
        log.exception("activation failed for %s", subscription_id)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Could not activate the subscription") from exc
    _notify(client, sub["athlete_id"], user.uid, "subscription_active", "Subscription confirmed",
            "Your coach confirmed your subscription.", "subscription", subscription_id)
    return _one(client, "physique_subscriptions", id=subscription_id) or {**sub, "status": "active"}


# ───────────────────────── request (athlete) ─────────────────────────
@router.post("/plan-updates", status_code=status.HTTP_201_CREATED)
def create_request(body: PlanUpdateCreate, user: AuthUser = Depends(require_athlete)) -> dict[str, Any]:
    client = get_service_client()
    sub = _one(client, "physique_subscriptions", athlete_id=user.uid, status="active")
    if not sub:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "An active subscription is required")
    rel = _one(client, "physique_coach_athletes", athlete_id=user.uid, coach_id=sub["coach_id"], status="active")
    if not rel:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You need an active coach to request an update.")

    open_ = client.table(REQ).select("id").eq("athlete_id", user.uid).eq("kind", body.kind) \
        .in_("status", ["requested", "draft_ready"]).limit(1).execute()
    if open_.data:
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have an open request of this type")
    since = (_now() - timedelta(days=1)).isoformat()
    today = client.table(REQ).select("id").eq("athlete_id", user.uid).gte("created_at", since).execute()
    if len(today.data or []) >= DAILY_LIMIT:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, f"Daily limit of {DAILY_LIMIT} requests reached")

    res = client.table(REQ).insert({
        "athlete_id": user.uid, "coach_id": sub["coach_id"], "subscription_id": sub["id"],
        "kind": body.kind, "note": body.note.strip(), "status": "requested",
    }).execute()
    if not res.data:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Could not create the request")
    row = res.data[0]
    name = ((get_athlete_profile(user.uid) or {}).get("display_name") or "").strip() or "Athlete"
    label = "training program" if body.kind == "training" else "nutrition plan"
    _notify(client, sub["coach_id"], user.uid, "plan_update_requested", "Plan update requested",
            f"{name} asked to update the {label}.", "plan_update", row["id"])
    return row


# ───────────────────────── AI draft (coach) ─────────────────────────
TRAIN_SYSTEM = (
    "You are an elite bodybuilding program designer. Revise the athlete's training program according "
    "to their request, keeping what works. Use realistic gym exercises. Return JSON only."
)
TRAIN_SCHEMA = (
    '{"name": string, "goal": string, "duration_weeks": int, "days": [{"day_number": int, "name": string, '
    '"focus": string, "blocks": [{"exercise_name": string, "sets": int, "reps": string, "rpe": number, '
    '"rest_seconds": int, "tempo": string, "technique_notes": string}]}], "rationale": string}'
)
NUTR_SYSTEM = (
    "You are an elite bodybuilding nutrition coach. Revise the athlete's daily targets according to their "
    "request and current data. Be safe and evidence-based. Return JSON only."
)
NUTR_SCHEMA = (
    '{"goal": string, "calories_kcal": int, "protein_g": number, "carbs_g": number, "fat_g": number, '
    '"water_ml": int, "meal_timing_notes": string, "rationale": string}'
)
GOALS = {"bulk", "cut", "recomp", "prep", "maintain"}


def _context(client, athlete_id: str, kind: str) -> dict[str, Any]:
    ath = get_athlete_profile(athlete_id) or {}
    ctx: dict[str, Any] = {k: ath.get(k) for k in ("goal", "experience_level", "training_frequency", "height_cm", "competition_category")}
    last = client.table("physique_check_ins").select("bodyweight_kg,check_in_date").eq("athlete_id", athlete_id).limit(1).execute()
    if last.data:
        ctx["latest_bodyweight_kg"] = last.data[0].get("bodyweight_kg")
    asg = client.table("physique_assignments").select("*").eq("athlete_id", athlete_id) \
        .eq("assignment_type", "program" if kind == "training" else "nutrition").eq("is_active", True).limit(1).execute()
    cur = asg.data[0] if asg.data else None
    if kind == "training" and cur and cur.get("program_id"):
        prog = _one(client, "physique_programs", id=cur["program_id"]) or {}
        days = client.table("physique_program_days").select("*").eq("program_id", cur["program_id"]).execute().data or []
        out = []
        for d in sorted(days, key=lambda x: x.get("day_number", 0)):
            blocks = client.table("physique_program_blocks").select("exercise_name,sets,reps,rpe,rest_seconds") \
                .eq("day_id", d["id"]).execute().data or []
            out.append({"day": d.get("name"), "focus": d.get("focus"), "blocks": blocks})
        ctx["current_program"] = {"name": prog.get("name"), "days": out}
    if kind == "nutrition" and cur and cur.get("nutrition_plan_id"):
        plan = _one(client, "physique_nutrition_plans", id=cur["nutrition_plan_id"]) or {}
        tgt = client.table("physique_nutrition_targets").select("*").eq("plan_id", cur["nutrition_plan_id"]).limit(1).execute().data
        ctx["current_nutrition"] = {"goal": plan.get("goal"), "targets": tgt[0] if tgt else None}
    return ctx


def _clean_training(d: dict[str, Any]) -> dict[str, Any]:
    days_in = d.get("days")
    if not isinstance(days_in, list) or not 1 <= len(days_in) <= 7:
        raise ValueError("draft must have 1-7 training days")
    days = []
    for i, day in enumerate(days_in, 1):
        blocks = []
        for b in (day.get("blocks") or [])[:12]:
            name = str(b.get("exercise_name") or "").strip()[:120]
            if not name:
                continue
            blocks.append({
                "exercise_name": name,
                "sets": max(1, min(10, int(b.get("sets") or 3))),
                "reps": str(b.get("reps") or "8-12")[:20],
                "rpe": max(1.0, min(10.0, float(b.get("rpe") or 8))),
                "rest_seconds": max(0, min(600, int(b.get("rest_seconds") or 90))),
                "tempo": (str(b.get("tempo"))[:20] if b.get("tempo") else None),
                "technique_notes": (str(b.get("technique_notes"))[:500] if b.get("technique_notes") else None),
            })
        if not blocks:
            raise ValueError(f"day {i} has no exercises")
        days.append({"day_number": i, "name": str(day.get("name") or f"Day {i}")[:80],
                     "focus": (str(day.get("focus"))[:80] if day.get("focus") else None), "blocks": blocks})
    return {"name": str(d.get("name") or "Updated program")[:120], "goal": str(d.get("goal") or "")[:60] or None,
            "duration_weeks": max(1, min(52, int(d.get("duration_weeks") or 8))), "days": days,
            "rationale": str(d.get("rationale") or "")[:1500]}


def _clean_nutrition(d: dict[str, Any]) -> dict[str, Any]:
    def num(key: str, lo: float, hi: float) -> float:
        v = float(d.get(key))
        if not lo <= v <= hi:
            raise ValueError(f"{key} out of range")
        return v
    goal = str(d.get("goal") or "").lower()
    return {"goal": goal if goal in GOALS else None, "calories_kcal": int(num("calories_kcal", 1000, 6000)),
            "protein_g": num("protein_g", 50, 400), "carbs_g": num("carbs_g", 0, 800), "fat_g": num("fat_g", 20, 250),
            "water_ml": int(num("water_ml", 1000, 8000)),
            "meal_timing_notes": str(d.get("meal_timing_notes") or "")[:1500],
            "rationale": str(d.get("rationale") or "")[:1500]}


def _own_request(client, request_id: str, coach_uid: str) -> dict[str, Any]:
    row = _one(client, REQ, id=request_id)
    if not row or row["coach_id"] != coach_uid:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found.")
    return row


@router.post("/plan-updates/{request_id}/draft")
def make_draft(request_id: str, user: AuthUser = Depends(require_coach)) -> dict[str, Any]:
    client = get_service_client()
    row = _own_request(client, request_id, user.uid)
    if row["status"] not in ("requested", "draft_ready"):
        raise HTTPException(status.HTTP_409_CONFLICT, "This request has already been handled.")
    from ..ai_provider import analyze_json  # lazy: only needed here

    kind = row["kind"]
    prompt = f"Athlete request: {row['note']}\nAthlete data (JSON): {_context(client, row['athlete_id'], kind)}"
    system, schema = (TRAIN_SYSTEM, TRAIN_SCHEMA) if kind == "training" else (NUTR_SYSTEM, NUTR_SCHEMA)
    try:
        parsed, result = analyze_json(prompt, system, schema)
    except Exception as exc:  # noqa: BLE001
        log.warning("plan draft: AI provider unavailable: %s", exc)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The AI draft isn't available right now. Please try again in a few minutes.",
        ) from exc
    try:
        draft = _clean_training(parsed) if kind == "training" else _clean_nutrition(parsed)
    except (ValueError, TypeError) as exc:
        log.warning("plan draft: invalid AI output: %s", exc)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "The AI draft wasn't usable. Please generate it again."
        ) from exc

    client.table(DRAFTS).delete().eq("request_id", request_id).execute()
    client.table(DRAFTS).insert({"request_id": request_id, "draft": draft, "model": result.model}).execute()
    client.table(REQ).update({"status": "draft_ready"}).eq("id", request_id).execute()
    return {"request_id": request_id, "kind": kind, "draft": draft, "model": result.model}


# ───────────────────────── approve / reject (coach) ─────────────────────────
def _library_ids(client) -> dict[str, str]:
    rows = client.table("physique_exercise_library").select("id,name").execute().data or []
    return {str(r["name"]).strip().lower(): r["id"] for r in rows}


def _switch_assignment(client, row: dict[str, Any], coach: str, kind: str, ref_col: str, ref_id: str) -> None:
    """Insert the new active assignment first, then retire the previous ones (never leaves the athlete empty)."""
    atype = "program" if kind == "training" else "nutrition"
    old = client.table("physique_assignments").select("id").eq("athlete_id", row["athlete_id"]) \
        .eq("assignment_type", atype).eq("is_active", True).execute().data or []
    client.table("physique_assignments").insert({
        "coach_id": coach, "athlete_id": row["athlete_id"], "assignment_type": atype,
        ref_col: ref_id, "is_active": True,
    }).execute()
    for o in old:
        client.table("physique_assignments").update({"is_active": False, "ends_on": date.today().isoformat()}).eq("id", o["id"]).execute()


def _apply_training(client, row: dict[str, Any], coach: str, d: dict[str, Any]) -> str:
    prog = client.table("physique_programs").insert({
        "created_by": coach, "athlete_id": row["athlete_id"], "name": d["name"], "goal": d.get("goal"),
        "description": d.get("rationale") or None, "duration_weeks": d["duration_weeks"],
        "days_per_week": len(d["days"]), "is_template": False, "status": "active",
    }).execute().data[0]
    try:
        lib = _library_ids(client)
        for day in d["days"]:
            drow = client.table("physique_program_days").insert({
                "program_id": prog["id"], "day_number": day["day_number"], "name": day["name"], "focus": day.get("focus"),
            }).execute().data[0]
            for idx, b in enumerate(day["blocks"]):
                client.table("physique_program_blocks").insert({
                    "day_id": drow["id"], "exercise_id": lib.get(b["exercise_name"].lower()), "order_index": idx,
                    **{k: b[k] for k in ("exercise_name", "sets", "reps", "rpe", "rest_seconds", "tempo", "technique_notes")},
                }).execute()
        _switch_assignment(client, row, coach, "training", "program_id", prog["id"])
    except Exception:
        try:  # leave nothing half-built behind
            client.table("physique_programs").delete().eq("id", prog["id"]).execute()
        except Exception:  # noqa: BLE001
            log.exception("cleanup of program %s failed", prog["id"])
        raise
    return prog["id"]


def _apply_nutrition(client, row: dict[str, Any], coach: str, d: dict[str, Any]) -> str:
    kcal = d["calories_kcal"]
    pct = lambda g, k: max(0, min(100, round(g * k * 100 / kcal)))  # noqa: E731
    p, c = pct(d["protein_g"], 4), pct(d["carbs_g"], 4)
    plan = client.table("physique_nutrition_plans").insert({
        "created_by": coach, "athlete_id": row["athlete_id"], "name": f"Updated plan {date.today().isoformat()}",
        "goal": d.get("goal"), "protein_ratio_pct": p, "carb_ratio_pct": c, "fat_ratio_pct": max(0, min(100, 100 - p - c)),
        "meal_timing_notes": d.get("meal_timing_notes") or None, "is_template": False, "status": "active",
    }).execute().data[0]
    try:
        client.table("physique_nutrition_targets").insert({
            "plan_id": plan["id"], "target_date": date.today().isoformat(), "calories_kcal": kcal,
            "protein_g": d["protein_g"], "carbs_g": d["carbs_g"], "fat_g": d["fat_g"], "water_ml": d["water_ml"],
            "notes": d.get("rationale") or None,
        }).execute()
        _switch_assignment(client, row, coach, "nutrition", "nutrition_plan_id", plan["id"])
    except Exception:
        try:
            client.table("physique_nutrition_plans").delete().eq("id", plan["id"]).execute()
        except Exception:  # noqa: BLE001
            log.exception("cleanup of plan %s failed", plan["id"])
        raise
    return plan["id"]


@router.post("/plan-updates/{request_id}/decision")
def decide(request_id: str, body: Decision, user: AuthUser = Depends(require_coach)) -> dict[str, Any]:
    client = get_service_client()
    row = _own_request(client, request_id, user.uid)
    label = "training program" if row["kind"] == "training" else "nutrition plan"
    if body.approve:
        if row["status"] != "draft_ready":
            raise HTTPException(status.HTTP_409_CONFLICT, "Generate and review a draft before approving")
        stored = _one(client, DRAFTS, request_id=request_id)
        if not stored:
            raise HTTPException(status.HTTP_409_CONFLICT, "Draft is missing; generate it again")
        try:
            ref = (_apply_training if row["kind"] == "training" else _apply_nutrition)(client, row, user.uid, stored["draft"])
        except Exception as exc:  # noqa: BLE001
            log.exception("apply failed for request %s", request_id)
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Could not apply the update. Nothing was changed.") from exc
        patch = {"status": "applied", "applied_ref": ref, "coach_note": body.coach_note, "decided_at": _now().isoformat()}
        _notify(client, row["athlete_id"], user.uid, "plan_update_applied", "Plan updated",
                f"Your coach updated your {label}.", "plan_update", request_id)
    else:
        if row["status"] not in ("requested", "draft_ready"):
            raise HTTPException(status.HTTP_409_CONFLICT, "This request has already been handled.")
        patch = {"status": "rejected", "coach_note": body.coach_note, "decided_at": _now().isoformat()}
        _notify(client, row["athlete_id"], user.uid, "plan_update_rejected", "Update not approved",
                (body.coach_note or f"Your coach did not change your {label}.")[:200], "plan_update", request_id)
    client.table(REQ).update(patch).eq("id", request_id).execute()
    return {**row, **patch}
