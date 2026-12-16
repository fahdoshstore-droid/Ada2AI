import json
import os
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from db.replay_artifact import validate_replay_artifact

REAL_MATCH_ID = 'city-liverpool-05ny1bmo-Kk'
REAL_RUN_ID = 'real-acceptance-20261026'
SOURCE = Path(__file__).resolve().parents[2] / 'reports/match-analysis/local-artifacts/real-acceptance-20261026.json'


@pytest.fixture
def client():
    from main import app
    return TestClient(app)


def test_replay_artifact_api_local_fallback(client, monkeypatch, tmp_path):
    monkeypatch.setenv('ADA2AI_LOCAL_ARTIFACT_DIR', str(SOURCE.parent))
    response = client.get(f'/replay/match/{REAL_MATCH_ID}')
    assert response.status_code == 200
    payload = response.json()
    assert payload['match_id'] == REAL_MATCH_ID
    assert payload['run_id'] == REAL_RUN_ID
    assert len(payload['observations']) > 0
    assert len(payload['tracks']) > 0
    validate_replay_artifact(payload)
    assert payload['supabase_available'] is False
    assert payload['local_artifact_fallback_used'] is True
