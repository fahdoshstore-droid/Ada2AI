"""Subscriptions (no payment) + plan-update requests: authorisation, AI draft, apply on approval."""
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from physique.deps import AuthUser, require_athlete, require_coach
from physique.routers import plan_updates as mod

ATH, COACH, OTHER_COACH = (str(uuid.uuid4()) for _ in range(3))


class Q:
    def __init__(self, db, name):
        self.db, self.name, self.op, self.payload, self.flt = db, name, "select", None, []

    def select(self, *_): self.op = "select"; return self
    def insert(self, row): self.op, self.payload = "insert", row; return self
    def update(self, patch): self.op, self.payload = "update", patch; return self
    def delete(self): self.op = "delete"; return self
    def eq(self, k, v): self.flt.append(lambda r: str(r.get(k)) == str(v)); return self
    def in_(self, k, vs): self.flt.append(lambda r: r.get(k) in vs); return self
    def gte(self, k, v): self.flt.append(lambda r: r.get(k) is not None and r[k] >= v); return self
    def limit(self, _): return self

    def execute(self):
        if self.db.fail_on == (self.name, self.op):
            raise RuntimeError("db boom")
        rows = self.db.tables.setdefault(self.name, [])
        hit = [r for r in rows if all(f(r) for f in self.flt)]
        if self.op == "insert":
            row = {"id": str(uuid.uuid4()), "created_at": datetime.now(timezone.utc).isoformat(), **self.payload}
            rows.append(row); hit = [row]
        elif self.op == "update":
            for r in hit: r.update(self.payload)
        elif self.op == "delete":
            for r in hit: rows.remove(r)
        return SimpleNamespace(data=[dict(r) for r in hit])


class FakeClient:
    def __init__(self):
        self.tables, self.fail_on, self.rpcs = {}, None, []

    def table(self, name): return Q(self, name)

    def rpc(self, fn, args):
        self.rpcs.append((fn, args))
        def run():
            for r in self.tables.get("physique_subscriptions", []):
                if r["id"] == args["p_subscription_id"]:
                    r["status"] = "active"
            return SimpleNamespace(data=None)
        return SimpleNamespace(execute=run)


@pytest.fixture()
def env(monkeypatch):
    fake = FakeClient()
    monkeypatch.setattr(mod, "get_service_client", lambda: fake)
    monkeypatch.setattr(mod, "get_athlete_profile", lambda uid: {"athlete_id": uid, "display_name": "Fahad", "goal": "cut"})
    fake.tables["physique_subscriptions"] = [{"id": "sub1", "athlete_id": ATH, "coach_id": COACH, "status": "pending"}]
    fake.tables["physique_coach_athletes"] = [{"athlete_id": ATH, "coach_id": COACH, "status": "active"}]
    fake.tables["physique_exercise_library"] = [{"id": "lib-bench", "name": "Bench Press"}]
    app = FastAPI(); app.include_router(mod.router)
    who = {"role": "athlete"}
    app.dependency_overrides[require_athlete] = lambda: AuthUser(uid=ATH, email="a@x.y", user_type="athlete", role="athlete")
    app.dependency_overrides[require_coach] = lambda: AuthUser(uid=who.get("coach", COACH), email="c@x.y", user_type="coach", role="coach")
    return TestClient(app), fake, who


def activate(fake):
    fake.tables["physique_subscriptions"][0]["status"] = "active"


def new_request(c, kind="training", note="more chest volume"):
    return c.post("/plan-updates", json={"kind": kind, "note": note})


TRAIN = {"name": "Push focus", "goal": "cut", "duration_weeks": 8, "rationale": "more chest",
         "days": [{"day_number": 1, "name": "Push", "focus": "chest",
                   "blocks": [{"exercise_name": "Bench Press", "sets": 4, "reps": "8-10", "rpe": 8, "rest_seconds": 120},
                              {"exercise_name": "Cable Fly", "sets": 3, "reps": "12-15", "rpe": 9, "rest_seconds": 60}]}]}
NUTR = {"goal": "cut", "calories_kcal": 2400, "protein_g": 200, "carbs_g": 230, "fat_g": 70, "water_ml": 4000,
        "meal_timing_notes": "protein every 4h", "rationale": "deficit"}


def ai(monkeypatch, payload):
    monkeypatch.setattr("physique.ai_provider.analyze_json", lambda *a, **k: (payload, SimpleNamespace(model="test-model", tokens=1)))


# ── subscription request ──
def offer_env(fake, active=True, coach=COACH):
    fake.tables["physique_coach_offers"] = [{"id": "offer-00000001", "coach_id": coach, "name": "Monthly", "is_active": active}]
    fake.tables["physique_subscriptions"] = []


def test_subscribe_creates_pending_and_notifies_coach(env):
    c, fake, _ = env
    offer_env(fake)
    r = c.post("/subscriptions", json={"offer_id": "offer-00000001"})
    assert r.status_code == 201 and r.json()["status"] == "pending" and r.json()["coach_id"] == COACH
    n = fake.tables["physique_notifications"][0]
    assert (n["recipient_id"], n["type"]) == (COACH, "subscription_requested") and "Fahad" in n["body"]
    assert c.post("/subscriptions", json={"offer_id": "offer-00000001"}).status_code == 409


def test_subscribe_reopens_a_cancelled_one_instead_of_duplicating(env):
    c, fake, _ = env
    offer_env(fake)
    fake.tables["physique_subscriptions"] = [{"id": "old", "athlete_id": ATH, "coach_id": COACH, "status": "cancelled", "offer_id": None}]
    r = c.post("/subscriptions", json={"offer_id": "offer-00000001"})
    assert r.status_code == 201 and r.json()["id"] == "old" and r.json()["status"] == "pending"
    assert len(fake.tables["physique_subscriptions"]) == 1


def test_subscribe_rejects_inactive_offer_and_foreign_coach(env):
    c, fake, _ = env
    offer_env(fake, active=False)
    assert c.post("/subscriptions", json={"offer_id": "offer-00000001"}).status_code == 404
    offer_env(fake, coach=OTHER_COACH)
    assert c.post("/subscriptions", json={"offer_id": "offer-00000001"}).status_code == 403
    assert not fake.tables["physique_subscriptions"]


# ── subscription confirmation ──
def test_coach_confirms_own_pending_subscription_and_athlete_is_notified(env):
    c, fake, _ = env
    r = c.post("/subscriptions/sub1/confirm")
    assert r.status_code == 200 and r.json()["status"] == "active"
    assert fake.rpcs == [("physique_activate_subscription", {"p_subscription_id": "sub1"})]
    n = fake.tables["physique_notifications"][0]
    assert (n["recipient_id"], n["type"]) == (ATH, "subscription_active")
    assert c.post("/subscriptions/sub1/confirm").status_code == 200 and len(fake.rpcs) == 1  # idempotent


def test_other_coach_cannot_confirm(env):
    c, fake, who = env
    who["coach"] = OTHER_COACH
    assert c.post("/subscriptions/sub1/confirm").status_code == 404
    assert not fake.rpcs


def test_cannot_confirm_cancelled_subscription(env):
    c, fake, _ = env
    fake.tables["physique_subscriptions"][0]["status"] = "cancelled"
    assert c.post("/subscriptions/sub1/confirm").status_code == 409


# ── athlete request ──
def test_request_needs_active_subscription(env):
    c, fake, _ = env
    assert new_request(c).status_code == 403
    assert not fake.tables.get("physique_plan_update_requests")


def test_request_needs_active_roster_relation(env):
    c, fake, _ = env
    activate(fake); fake.tables["physique_coach_athletes"][0]["status"] = "ended"
    assert new_request(c).status_code == 403


def test_request_created_notifies_coach_and_blocks_duplicates(env):
    c, fake, _ = env
    activate(fake)
    r = new_request(c)
    assert r.status_code == 201 and r.json()["status"] == "requested" and r.json()["coach_id"] == COACH
    n = fake.tables["physique_notifications"][0]
    assert (n["recipient_id"], n["type"], n["entity_type"]) == (COACH, "plan_update_requested", "plan_update")
    assert "Fahad" in n["body"]
    assert new_request(c).status_code == 409                      # same kind still open
    assert new_request(c, kind="nutrition").status_code == 201    # other kind is fine


def test_request_validation_and_daily_limit(env):
    c, fake, _ = env
    activate(fake)
    assert c.post("/plan-updates", json={"kind": "training", "note": "x"}).status_code == 422
    assert c.post("/plan-updates", json={"kind": "bogus", "note": "valid note"}).status_code == 422
    fake.tables["physique_plan_update_requests"] = [
        {"id": str(i), "athlete_id": ATH, "kind": "training", "status": "applied",
         "created_at": datetime.now(timezone.utc).isoformat()} for i in range(mod.DAILY_LIMIT)]
    assert new_request(c).status_code == 429


# ── AI draft ──
def test_draft_is_stored_coach_only_and_status_moves(env, monkeypatch):
    c, fake, _ = env
    activate(fake); ai(monkeypatch, TRAIN)
    rid = new_request(c).json()["id"]
    r = c.post(f"/plan-updates/{rid}/draft")
    assert r.status_code == 200 and r.json()["draft"]["days"][0]["blocks"][0]["exercise_name"] == "Bench Press"
    assert fake.tables["physique_plan_update_drafts"][0]["request_id"] == rid
    assert fake.tables["physique_plan_update_requests"][0]["status"] == "draft_ready"


def test_other_coach_cannot_draft(env, monkeypatch):
    c, fake, who = env
    activate(fake); ai(monkeypatch, TRAIN)
    rid = new_request(c).json()["id"]
    who["coach"] = OTHER_COACH
    assert c.post(f"/plan-updates/{rid}/draft").status_code == 404


def test_invalid_ai_output_is_rejected_without_state_change(env, monkeypatch):
    c, fake, _ = env
    activate(fake); ai(monkeypatch, {"days": []})
    rid = new_request(c).json()["id"]
    assert c.post(f"/plan-updates/{rid}/draft").status_code == 502
    assert fake.tables["physique_plan_update_requests"][0]["status"] == "requested"
    assert not fake.tables.get("physique_plan_update_drafts")


def test_ai_outage_is_503_and_clean(env, monkeypatch):
    c, fake, _ = env
    activate(fake)
    def boom(*a, **k): raise RuntimeError("no provider")
    monkeypatch.setattr("physique.ai_provider.analyze_json", boom)
    rid = new_request(c).json()["id"]
    assert c.post(f"/plan-updates/{rid}/draft").status_code == 503
    assert fake.tables["physique_plan_update_requests"][0]["status"] == "requested"


def test_nutrition_draft_range_check(env, monkeypatch):
    c, fake, _ = env
    activate(fake); ai(monkeypatch, {**NUTR, "calories_kcal": 300})
    rid = new_request(c, kind="nutrition").json()["id"]
    assert c.post(f"/plan-updates/{rid}/draft").status_code == 502


# ── approve / reject ──
def prepared(c, fake, monkeypatch, kind="training", payload=TRAIN):
    activate(fake); ai(monkeypatch, payload)
    rid = new_request(c, kind=kind).json()["id"]
    assert c.post(f"/plan-updates/{rid}/draft").status_code == 200
    return rid


def test_approve_training_creates_program_switches_assignment_and_notifies(env, monkeypatch):
    c, fake, _ = env
    fake.tables["physique_assignments"] = [{"id": "old", "athlete_id": ATH, "assignment_type": "program", "program_id": "p-old", "is_active": True},
                                           {"id": "nut", "athlete_id": ATH, "assignment_type": "nutrition", "nutrition_plan_id": "n1", "is_active": True}]
    rid = prepared(c, fake, monkeypatch)
    r = c.post(f"/plan-updates/{rid}/decision", json={"approve": True, "coach_note": "nice"})
    assert r.status_code == 200 and r.json()["status"] == "applied"
    prog = fake.tables["physique_programs"][0]
    assert (prog["created_by"], prog["athlete_id"], prog["status"], prog["days_per_week"]) == (COACH, ATH, "active", 1)
    blocks = fake.tables["physique_program_blocks"]
    assert [b["exercise_name"] for b in blocks] == ["Bench Press", "Cable Fly"]
    assert blocks[0]["exercise_id"] == "lib-bench" and blocks[1]["exercise_id"] is None
    asg = {a["id"]: a for a in fake.tables["physique_assignments"]}
    assert asg["old"]["is_active"] is False and asg["nut"]["is_active"] is True      # only the program assignment retired
    new = [a for a in fake.tables["physique_assignments"] if a["id"] not in ("old", "nut")][0]
    assert new["program_id"] == prog["id"] and new["is_active"] is True and new["assignment_type"] == "program"
    assert fake.tables["physique_plan_update_requests"][0]["applied_ref"] == prog["id"]
    assert fake.tables["physique_notifications"][-1]["type"] == "plan_update_applied"


def test_approve_nutrition_creates_plan_and_targets(env, monkeypatch):
    c, fake, _ = env
    rid = prepared(c, fake, monkeypatch, kind="nutrition", payload=NUTR)
    assert c.post(f"/plan-updates/{rid}/decision", json={"approve": True}).status_code == 200
    plan = fake.tables["physique_nutrition_plans"][0]
    tgt = fake.tables["physique_nutrition_targets"][0]
    assert plan["status"] == "active" and plan["goal"] == "cut" and tgt["plan_id"] == plan["id"]
    assert (tgt["calories_kcal"], tgt["protein_g"], tgt["water_ml"]) == (2400, 200, 4000)
    assert plan["protein_ratio_pct"] + plan["carb_ratio_pct"] + plan["fat_ratio_pct"] == 100
    a = fake.tables["physique_assignments"][0]
    assert a["assignment_type"] == "nutrition" and a["nutrition_plan_id"] == plan["id"]


def test_cannot_approve_without_a_draft(env):
    c, fake, _ = env
    activate(fake)
    rid = new_request(c).json()["id"]
    assert c.post(f"/plan-updates/{rid}/decision", json={"approve": True}).status_code == 409
    assert not fake.tables.get("physique_programs")


def test_reject_notifies_athlete_and_changes_nothing(env, monkeypatch):
    c, fake, _ = env
    rid = prepared(c, fake, monkeypatch)
    r = c.post(f"/plan-updates/{rid}/decision", json={"approve": False, "coach_note": "Stay the course"})
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    n = fake.tables["physique_notifications"][-1]
    assert (n["recipient_id"], n["type"], n["body"]) == (ATH, "plan_update_rejected", "Stay the course")
    assert not fake.tables.get("physique_programs")
    assert c.post(f"/plan-updates/{rid}/decision", json={"approve": True}).status_code == 409   # already decided


def test_failed_apply_cleans_up_and_keeps_request_open(env, monkeypatch):
    c, fake, _ = env
    fake.tables["physique_assignments"] = [{"id": "old", "athlete_id": ATH, "assignment_type": "program", "program_id": "p-old", "is_active": True}]
    rid = prepared(c, fake, monkeypatch)
    fake.fail_on = ("physique_program_blocks", "insert")
    r = c.post(f"/plan-updates/{rid}/decision", json={"approve": True})
    assert r.status_code == 500 and "db boom" not in r.text
    fake.fail_on = None
    assert not fake.tables["physique_programs"]                                     # half-built program removed
    assert fake.tables["physique_assignments"][0]["is_active"] is True              # athlete keeps the old program
    assert fake.tables["physique_plan_update_requests"][0]["status"] == "draft_ready"


def test_other_coach_cannot_decide(env, monkeypatch):
    c, fake, who = env
    rid = prepared(c, fake, monkeypatch)
    who["coach"] = OTHER_COACH
    assert c.post(f"/plan-updates/{rid}/decision", json={"approve": True}).status_code == 404
