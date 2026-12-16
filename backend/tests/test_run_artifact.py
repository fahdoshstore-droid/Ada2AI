"""Retention contract tests; no video/CV execution and no network calls."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from db.run_artifact import (  # noqa: E402
    build_run_artifact,
    find_run_artifact,
    round_trip_artifact,
    validate_run_artifact,
)


def sample_result():
    return {
        "status": "success",
        "video_info": {"path": "/tmp/match.mp4", "fps": 25, "width": 640, "height": 360, "duration": 12.0},
        "analysis_info": {"frames_processed": 12, "frame_stride": 25, "processing_time_seconds": 1.2, "device": "cpu", "model": "yolo11n", "tracking": "bytetrack"},
        "processing_config": {"frame_stride": 25, "confidence_threshold": 0.25},
        "players": {"7": {"track_id": 7, "frames_visible": 10, "positions": [{"frame": 1, "x": 0.4, "y": 0.5}], "provenance": "VERIFIED"}},
        "tracking_quality": {"provenance": "DERIVED", "gap_count": 1},
        "positioning_evidence": {"status": "image_space_only", "provenance": "DERIVED"},
        "team_assignment": {"method": "jersey_colour", "provenance": "HEURISTIC"},
        "ball_observations": [{"frame": 3, "timestamp": 0.12, "bbox": [1, 2, 3, 4], "confidence": 0.71, "provenance": "VERIFIED"}],
        "ball_evidence": {"status": "insufficient_for_ball_events", "provenance": "VERIFIED"},
        "events": [{"event_type": "pressure", "frame": 4, "provenance": {"level": "HEURISTIC"}}],
        "data_provenance": {"metric_classes": {"cv_measured": ["position"], "not_measured": ["pass"]}},
        "errors": [], "warnings": ["pitch calibration unavailable"],
        "match_intelligence": {
            "players": {"7": {"rating": {"value": "UNAVAILABLE", "provenance": "UNAVAILABLE"}}},
            "teams": {"1": {"summary": "team output"}},
            "lines": {"defense": {"provenance": "HEURISTIC"}},
            "coach": {"provenance": "UNAVAILABLE"},
            "season": {"status": "insufficient_data"},
            "calibration": {"status": "not_validated"},
            "data_quality": {"not_available_metrics": ["pass", "possession"]},
            "event_provenance": {"ball_evidence": {"status": "insufficient_for_ball_events"}},
            "editorial": {
                "stories": [{"headline": "Actual story text", "text": "Full story body retained"}],
                "script": {"sections": [{"id": "opening", "content": "Actual script section text"}]},
            },
            "graphics": {"heatmap_data": {"7": [{"x": 0.4, "y": 0.5}]}, "player_cards": [{"track_id": 7}]},
        },
    }


def test_complete_artifact_retains_all_layers_and_excludes_frames():
    result = sample_result()
    result["frames"] = [{"decoded": "transient"}]
    artifact = build_run_artifact(result, match_id="match-1", run_id="run-1")
    validate_run_artifact(artifact)
    assert artifact["run_id"] == "run-1"
    assert "frames" not in artifact["analysis_result"]
    assert artifact["per_track_player_summaries"]["7"]["positions"]
    assert artifact["raw_ball_observations"][0]["confidence"] == 0.71
    assert artifact["stories"][0]["text"] == "Full story body retained"
    assert artifact["weekly_script"]["sections"][0]["content"] == "Actual script section text"
    assert artifact["graphics_payload"]["heatmap_data"]["7"]


def test_provenance_and_unavailable_survive_json_round_trip():
    restored = round_trip_artifact(build_run_artifact(sample_result(), run_id="run-2"))
    assert restored["provenance"]["metric_classes"]["not_measured"] == ["pass"]
    assert restored["match_intelligence"]["coach"]["provenance"] == "UNAVAILABLE"
    assert "pass" in restored["unavailable_metrics"]


def test_restart_and_dashboard_run_id_retrieval():
    artifact = round_trip_artifact(build_run_artifact(sample_result(), run_id="run-restart"))
    # Simulate the JSONB row read after a process restart.
    rows = [{"analysis_data": json.loads(json.dumps(artifact))}]
    restored = find_run_artifact(rows, "run-restart")
    assert restored is not None
    assert restored["weekly_script"]["sections"][0]["content"] == "Actual script section text"
    assert find_run_artifact(rows, "missing") is None


def test_no_silent_loss_of_required_top_level_payloads():
    artifact = build_run_artifact(sample_result(), run_id="run-3")
    required_nonempty = [
        "per_track_player_summaries", "tracking_quality", "image_space_positions",
        "team_classification", "raw_ball_observations", "raw_event_rows", "event_provenance",
        "player_intelligence", "team_intelligence", "unit_tactical_intelligence",
        "coach_intelligence", "historical_season_intelligence", "stories", "weekly_script",
        "graphics_payload", "heatmap_data", "calibration", "provenance",
    ]
    for key in required_nonempty:
        assert key in artifact, key


def test_supabase_adapter_writes_one_complete_jsonb_artifact(monkeypatch):
    """The adapter sends the complete envelope, not a track-only projection."""
    import db.analysis_persistence as persistence

    class Response:
        def __init__(self, data):
            self.data = data

    class Query:
        def __init__(self, table, db):
            self.table_name, self.db = table, db
        def select(self, *_args): return self
        def eq(self, *_args): return self
        def limit(self, *_args): return self
        def order(self, *_args, **_kwargs): return self
        def execute(self):
            if self.table_name == "matches": return Response([{"id": "match-1", "home_team": "A", "away_team": "B", "match_date": "2026-01-01"}])
            if self.table_name == "video_analyses" and self.db.inserted is not None: return Response([{"id": "analysis-row"}])
            if self.table_name == "video_analyses": return Response([])
            return Response([])
        def insert(self, row): self.db.inserted = row; return self
        def update(self, row): self.db.updated = row; return self

    class FakeSupabase:
        inserted = None
        def table(self, name): return Query(name, self)

    fake = FakeSupabase()
    monkeypatch.setattr(persistence, "supabase", fake)
    result = persistence.persist_analysis_result(sample_result(), "match-1", match_intelligence=sample_result()["match_intelligence"])
    assert result["persisted"] == 1
    payload = fake.inserted["analysis_data"]
    assert payload["run_id"] == result["run_id"]
    assert payload["stories"][0]["text"] == "Full story body retained"
    assert payload["weekly_script"]["sections"][0]["content"] == "Actual script section text"
    assert payload["raw_ball_observations"][0]["frame"] == 3


def test_run_artifact_retains_replay_payload():
    replay = {
        "replay_schema_version": "1.0",
        "match_id": "match-replay",
        "run_id": "run-replay",
        "observations": [
            {"timestamp_sec": 1.0, "track_id": 1, "image": {"x": 0.1, "y": 0.2, "width": 100, "height": 100}, "provenance": "real_tracking_replay"}
        ],
        "tracks": [{"track_id": 1}],
        "calibration": {"validated": False},
        "confirmed_identities": {},
        "max_interpolation_gap_sec": 0.6,
        "provenance": "real_tracking",
    }
    result = sample_result()
    result["replay_artifact"] = replay
    payload = json.loads(json.dumps(build_run_artifact(result, run_id="run-replay")))
    assert payload["replay_artifact"]["run_id"] == "run-replay"
    assert payload["replay_artifact"]["observations"][0]["image"]["x"] == 0.1
    assert payload["replay_artifact"]["calibration"]["validated"] is False
