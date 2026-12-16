import json
from pathlib import Path
import pytest

ARTIFACT = Path(__file__).resolve().parents[2] / 'reports/match-analysis/local-artifacts/real-acceptance-20261026.json'


def test_real_replay_artifact_contract():
    artifact = json.loads(ARTIFACT.read_text(encoding='utf-8'))
    replay = artifact['replay_artifact']
    assert artifact['match_id'] == replay['match_id']
    assert artifact['run_id'] == replay['run_id']
    assert len(replay['observations']) == 2476
    assert len(replay['tracks']) == 59
    assert replay['confirmed_identities'] == {}
    assert replay['calibration']['validated'] is False
