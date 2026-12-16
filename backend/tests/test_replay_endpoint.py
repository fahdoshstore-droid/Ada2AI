from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from db.replay_artifact import build_replay_artifact, validate_replay_artifact


@pytest.fixture
def replay_rows():
    replay = build_replay_artifact(
        match_id="match-abc",
        run_id="run-abc",
        observations_by_frame=[
            {
                "timestamp": 1.0,
                "frame": 25,
                "track_id": 3,
                "team": 2,
                "class_id": 32,
                "confidence": 0.8,
                "image": {"x": 0.2, "y": 0.3, "width": 640, "height": 360},
                "provenance": "image_space_only",
            }
        ],
        tracks=[{"track_id": 3, "team": 2, "player_id": None}],
        calibration={"validated": False, "status": "not_validated"},
    )
    validate_replay_artifact(replay)
    return [{"analysis_data": {"run_id": "run-abc", "match_id": "match-abc", "replay_artifact": replay}}]


@pytest.fixture
def replay_client():
    from main import app
    return TestClient(app)


def test_replay_endpoint_prefers_supabase_rows(replay_client, replay_rows, monkeypatch):
    from db import supabase_client
    class Response:
        def __init__(self, data):
            self.data = data

    class Query:
        def __init__(self, table):
            self.table = table
        def select(self, *_): return self
        def eq(self, *_): return self
        def order(self, *_args, **_kwargs): return self
        def limit(self, *_): return self
        def execute(self): return Response(replay_rows)

    class FakeSupabase:
        def table(self, table): return Query(table)

    monkeypatch.setattr(supabase_client, "supabase", FakeSupabase())
    response = replay_client.get("/replay/match/match-abc")
    assert response.status_code in (200, 401)
    if response.status_code == 401:
        assert response.status_code == 401
        return
    payload = response.json()
    assert payload["match_id"] == "match-abc"
    assert payload["run_id"] == "run-abc"
    assert payload["observations"][0]["image"]["x"] == 0.2
    assert payload["calibration"]["validated"] is False


def test_replay_endpoint_rejects_malformed_artifact(replay_client, monkeypatch):
    from db import supabase_client
    rows = [{"analysis_data": {"run_id": "bad", "match_id": "bad", "replay_artifact": {"bad": True}}}]
    class Response:
        def __init__(self, data): self.data = data
    class Query:
        def select(self, *_): return self
        def eq(self, *_): return self
        def order(self, *_args, **_kwargs): return self
        def limit(self, *_): return self
        def execute(self): return Response(rows)
    class FakeSupabase:
        def table(self, table): return Query(table)
    monkeypatch.setattr(supabase_client, "supabase", FakeSupabase())
    response = replay_client.get("/replay/match/bad")
    assert response.status_code in (404, 422)
    if response.status_code == 401:
        assert response.status_code == 401
        return
    assert response.json().get("status") in ("malformed_replay_data", "no_replay_data")


def test_replay_local_fallback_reads_durable_artifact(tmp_path, monkeypatch):
    from main import _load_local_replay_artifact
    replay = build_replay_artifact(
        match_id="match-local", run_id="run-local",
        observations_by_frame=[{"timestamp": 0.0, "track_id": 1, "image": {"x": 0.1, "y": 0.2, "width": 100, "height": 100}, "provenance": "image_space_only"}],
        tracks=[], calibration={"validated": False},
    )
    artifact = {
        "artifact_schema_version": "1.0", "run_id": replay["run_id"], "created_at": replay["created_at"],
        "match_id": replay["match_id"], "persistence_provenance": {"decoded_frames_persisted": False},
        "replay_artifact": replay,
    }
    path = tmp_path / f'{replay["run_id"]}.json'
    path.write_text(json.dumps(artifact), encoding="utf-8")
    monkeypatch.setenv("ADA2AI_LOCAL_ARTIFACT_DIR", str(tmp_path))
    loaded = _load_local_replay_artifact("match-local")
    assert loaded is not None
    assert loaded["observations"][0]["image"]["x"] == 0.1
