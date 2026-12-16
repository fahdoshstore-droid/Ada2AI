import json
from pathlib import Path
import pytest
from db import analysis_persistence
from db.replay_artifact import validate_replay_artifact

REAL_MATCH_ID = 'city-liverpool-05ny1bmo-Kk'
REAL_RUN_ID = 'real-acceptance-20261026'
SOURCE = Path(__file__).resolve().parents[2] / 'reports/match-analysis/local-artifacts/real-acceptance-20261026.json'


def _replay():
    return json.loads(SOURCE.read_text(encoding='utf-8'))['replay_artifact']


def test_persistence_adapter_targets_analysis_data():
    inserted = {}

    class Query:
        def __init__(self, table):
            self.table = table
        def select(self, *_args): return self
        def eq(self, *_args): return self
        def limit(self, *_args): return self
        def execute(self): return type('Response', (), {'data': []})
        def insert(self, row):
            inserted.update(row)
            return self
        def update(self, row):
            inserted.update(row)
            return self

    class FakeSupabase:
        def table(self, name): return Query(name)

    fake = FakeSupabase()
    replay = _replay()
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(analysis_persistence, 'supabase', fake)
    monkeypatch.setattr(analysis_persistence, 'validate_match_exists', lambda _match_id: True)
    try:
        result = analysis_persistence.persist_analysis_result(
            {
                'status': 'success',
                'replay_artifact': replay,
                'calibration': replay['calibration'],
                'confirmed_identities': replay['confirmed_identities'],
                'video_info': {'fps': 25, 'width': 640, 'height': 360, 'duration': 60.0},
                'players': {},
                'events': [],
                'event_counts': {},
            },
            REAL_MATCH_ID,
            match_intelligence=None,
            run_id=REAL_RUN_ID,
        )
    finally:
        monkeypatch.undo()
    assert result.get('supabase_enabled') is True
    assert result.get('match_id') == REAL_MATCH_ID
    assert result.get('store') == 'video_analyses.analysis_data'
    assert result.get('run_id') == REAL_RUN_ID
    row = inserted['analysis_data']
    assert row['match_id'] == REAL_MATCH_ID
    assert row['run_id'] == REAL_RUN_ID
    assert len(row['replay_artifact']['observations']) == len(replay['observations'])
    assert len(row['replay_artifact']['tracks']) == len(replay['tracks'])
    validate_replay_artifact(row['replay_artifact'])
