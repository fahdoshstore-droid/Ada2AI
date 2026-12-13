"""Router tests with an in-memory Supabase fake — ownership, limits, failure handling."""
import threading
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from physique.deps import AuthUser, require_athlete
from physique.routers import analysis as mod

ME = str(uuid.uuid4())
OTHER = str(uuid.uuid4())


class Q:
    def __init__(self, db, name):
        self.db, self.name, self.op, self.payload, self.flt = db, name, "select", None, []

    def select(self, *_):
        self.op = "select"; return self

    def insert(self, row):
        self.op, self.payload = "insert", row; return self

    def update(self, patch):
        self.op, self.payload = "update", patch; return self

    def eq(self, k, v):
        self.flt.append(lambda r: str(r.get(k)) == str(v)); return self

    def in_(self, k, vs):
        self.flt.append(lambda r: r.get(k) in vs); return self

    def lt(self, k, v):
        self.flt.append(lambda r: r.get(k) is not None and r[k] < v); return self

    def gte(self, k, v):
        self.flt.append(lambda r: r.get(k) is not None and r[k] >= v); return self

    def limit(self, _):
        return self

    def execute(self):
        rows = self.db.tables.setdefault(self.name, [])
        hit = [r for r in rows if all(f(r) for f in self.flt)]
        if self.op == "insert":
            row = {"id": str(uuid.uuid4()), "created_at": datetime.now(timezone.utc).isoformat(), "status": "queued", **self.payload}
            rows.append(row)
            hit = [row]
        elif self.op == "update":
            for r in hit:
                r.update(self.payload)
        return type("Res", (), {"data": [dict(r) for r in hit]})()


class Bucket:
    def __init__(self, files): self.files = files
    def download(self, path):
        if path not in self.files: raise FileNotFoundError(path)
        return self.files[path]
    def upload(self, path, data, opts=None): self.files[path] = data


class FakeClient:
    def __init__(self):
        self.tables, self.files = {}, {}
        self.storage = type("S", (), {"from_": lambda _s, b: Bucket(self.files)})()
    def table(self, name): return Q(self, name)


@pytest.fixture()
def env(monkeypatch):
    fake = FakeClient()
    monkeypatch.setattr(mod, "get_service_client", lambda: fake)
    monkeypatch.setattr(mod, "get_athlete_profile", lambda uid: {"athlete_id": uid, "height_cm": 180})
    monkeypatch.setattr(mod, "_slots", threading.BoundedSemaphore(2))
    app = FastAPI()
    app.include_router(mod.router)
    app.dependency_overrides[require_athlete] = lambda: AuthUser(uid=ME, email="a@b.c", user_type="athlete", role="athlete")
    return TestClient(app), fake


def video(uid=ME, name="x.mp4"):
    return f"{uid}/{name}"


def create(c, **kw):
    return c.post("/analysis", json={"video_path": video(), **kw})


def test_create_ok(env):
    c, fake = env
    r = create(c, load_kg=100)
    assert r.status_code == 201
    row = r.json()
    assert row["status"] == "queued" and row["athlete_id"] == ME and row["load_kg"] == 100


@pytest.mark.parametrize("path, code", [
    (f"{OTHER}/x.mp4", 403),            # someone else's folder
    (f"{ME}/../{OTHER}/x.mp4", 400),    # traversal
    (f"{ME}/sub/x.mp4", 400),           # nested path
    (f"{ME}/x.exe", 400),               # extension
    ("x.mp4", 400),
])
def test_create_rejects_bad_paths(env, path, code):
    c, _ = env
    assert c.post("/analysis", json={"video_path": path}).status_code == code


def test_create_rejects_unknown_movement_and_negative_load(env):
    c, _ = env
    assert create(c, movement="bench_press").status_code == 400
    assert create(c, load_kg=-5).status_code == 422


def test_one_open_analysis_at_a_time_and_stale_rows_dont_block(env):
    c, fake = env
    assert create(c).status_code == 201
    assert create(c).status_code == 409
    for r in fake.tables[mod.TABLE]:  # worker crashed long ago
        r["created_at"] = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    assert create(c).status_code == 201
    assert any(r["status"] == "failed" for r in fake.tables[mod.TABLE])


def test_daily_limit(env):
    c, fake = env
    fake.tables[mod.TABLE] = [
        {"id": str(uuid.uuid4()), "athlete_id": ME, "status": "done", "created_at": datetime.now(timezone.utc).isoformat()}
        for _ in range(mod.DAILY_LIMIT)
    ]
    assert create(c).status_code == 429


def test_run_success_stores_outputs_and_report(env, monkeypatch, tmp_path):
    c, fake = env
    row = create(c).json()
    fake.files[row["video_path"]] = b"\x00" * 1024
    calls = {}

    def fake_run(src, out_dir, **kw):
        calls.update(kw)
        import os
        os.makedirs(out_dir, exist_ok=True)
        v, i = os.path.join(out_dir, "a.mp4"), os.path.join(out_dir, "r.png")
        open(v, "wb").write(b"VID"); open(i, "wb").write(b"IMG")
        return type("O", (), {"report": {"status": "ok", "summary": {"reps": 3}}, "video_path": v, "image_path": i})()

    monkeypatch.setattr("physique.analysis.pipeline.run_analysis", fake_run)
    r = c.post(f"/analysis/{row['id']}/run")
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["status"] == "done" and done["report"]["summary"]["reps"] == 3
    assert done["annotated_video_path"] == f"{ME}/analysis/{row['id']}/annotated.mp4"
    assert fake.files[done["annotated_video_path"]] == b"VID" and fake.files[done["report_image_path"]] == b"IMG"
    assert calls["height_cm"] == 180 and calls["movement"] == "romanian_deadlift"
    # idempotent: a finished analysis is returned, not re-run
    calls.clear()
    assert c.post(f"/analysis/{row['id']}/run").json()["status"] == "done" and not calls


def _run_ok(c, fake, monkeypatch):
    row = create(c).json()
    fake.files[row["video_path"]] = b"\x00" * 64

    def fake_run(src, out_dir, **kw):
        import os
        os.makedirs(out_dir, exist_ok=True)
        v, i = os.path.join(out_dir, "a.mp4"), os.path.join(out_dir, "r.png")
        open(v, "wb").write(b"V"); open(i, "wb").write(b"I")
        return type("O", (), {"report": {"status": "ok", "reps": [{}, {}, {}]}, "video_path": v, "image_path": i})()

    monkeypatch.setattr("physique.analysis.pipeline.run_analysis", fake_run)
    return row


def test_active_coach_is_notified_once(env, monkeypatch):
    c, fake = env
    coach = str(uuid.uuid4())
    fake.tables["physique_coach_athletes"] = [{"coach_id": coach, "athlete_id": ME, "status": "active"}]
    monkeypatch.setattr(mod, "get_athlete_profile", lambda uid: {"athlete_id": uid, "height_cm": 180, "display_name": "Fahad"})
    row = _run_ok(c, fake, monkeypatch)
    assert c.post(f"/analysis/{row['id']}/run").status_code == 200
    c.post(f"/analysis/{row['id']}/run")  # idempotent re-run must not notify again
    notes = fake.tables["physique_notifications"]
    assert len(notes) == 1
    n = notes[0]
    assert (n["recipient_id"], n["actor_id"], n["type"]) == (coach, ME, "form_analysis_ready")
    assert n["entity_type"] == "video_analysis" and n["entity_id"] == row["id"]
    assert "Fahad" in n["body"] and "3 reps" in n["body"]


def test_no_notification_without_active_coach_or_for_ended_relation(env, monkeypatch):
    c, fake = env
    fake.tables["physique_coach_athletes"] = [{"coach_id": str(uuid.uuid4()), "athlete_id": ME, "status": "ended"}]
    row = _run_ok(c, fake, monkeypatch)
    assert c.post(f"/analysis/{row['id']}/run").json()["status"] == "done"
    assert not fake.tables.get("physique_notifications")


def test_notification_failure_never_breaks_the_analysis(env, monkeypatch):
    c, fake = env
    fake.tables["physique_coach_athletes"] = [{"coach_id": str(uuid.uuid4()), "athlete_id": ME, "status": "active"}]
    orig = fake.table
    fake.table = lambda name: (_ for _ in ()).throw(RuntimeError("db down")) if name == "physique_notifications" else orig(name)
    row = _run_ok(c, fake, monkeypatch)
    r = c.post(f"/analysis/{row['id']}/run")
    assert r.status_code == 200 and r.json()["status"] == "done"


def test_cannot_run_someone_elses_analysis(env):
    c, fake = env
    fake.tables[mod.TABLE] = [{"id": "abc", "athlete_id": OTHER, "status": "queued", "video_path": f"{OTHER}/x.mp4", "movement": "romanian_deadlift"}]
    assert c.post("/analysis/abc/run").status_code == 404
    assert fake.tables[mod.TABLE][0]["status"] == "queued"  # untouched


def test_user_facing_video_error_is_422_and_persisted(env, monkeypatch):
    c, fake = env
    row = create(c).json()
    fake.files[row["video_path"]] = b"junk"
    from physique.analysis.landmarks import VideoError

    def boom(*a, **k): raise VideoError("Video is 90s long; the limit is 60s.")

    monkeypatch.setattr("physique.analysis.pipeline.run_analysis", boom)
    r = c.post(f"/analysis/{row['id']}/run")
    assert r.status_code == 422 and "limit is 60s" in r.json()["detail"]
    stored = fake.tables[mod.TABLE][0]
    assert stored["status"] == "failed" and "limit is 60s" in stored["error"]
    # a failed analysis can be retried
    monkeypatch.setattr("physique.analysis.pipeline.run_analysis", lambda *a, **k: (_ for _ in ()).throw(VideoError("again")))
    assert c.post(f"/analysis/{row['id']}/run").status_code == 422


def test_unexpected_error_does_not_leak_internals(env, monkeypatch):
    c, fake = env
    row = create(c).json()
    fake.files[row["video_path"]] = b"junk"
    monkeypatch.setattr("physique.analysis.pipeline.run_analysis", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("/srv/secret/path boom")))
    r = c.post(f"/analysis/{row['id']}/run")
    assert r.status_code == 500 and "secret" not in r.text
    stored = fake.tables[mod.TABLE][0]
    assert stored["status"] == "failed" and "secret" not in stored["error"]


def test_busy_analyzer_returns_429_and_leaves_row_queued(env, monkeypatch):
    c, fake = env
    row = create(c).json()
    monkeypatch.setattr(mod, "_slots", threading.BoundedSemaphore(1))
    mod._slots.acquire()
    assert c.post(f"/analysis/{row['id']}/run").status_code == 429
    assert fake.tables[mod.TABLE][0]["status"] == "queued"


def test_oversized_video_is_rejected(env, monkeypatch):
    c, fake = env
    row = create(c).json()
    monkeypatch.setattr(mod, "MAX_MB", 0.0001)
    fake.files[row["video_path"]] = b"\x00" * 4096
    r = c.post(f"/analysis/{row['id']}/run")
    assert r.status_code == 422 and "too large" in r.json()["detail"]
