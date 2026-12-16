"""Focused contracts for the reusable Ada2AI x TV operating model."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))


def test_source_validation_reports_media_and_does_not_guess_identity(tmp_path):
    from ingest_video import validate_video_source
    fixture = Path(__file__).parents[2] / "tests" / "fixtures" / "synthetic_football_match.mp4"
    result = validate_video_source(str(fixture), sample_seconds=[0, 1])
    assert result["exists"] is True
    assert result["decode_validation"]["status"] == "passed"
    assert result["match_identity"]["status"] == "unverified"
    assert result["football_content_validation"]["status"] == "human_or_external_review_required"


def test_evidence_fusion_keeps_sources_separate_and_rejects_unknown_provenance():
    from football_intelligence.evidence_fusion import build_evidence_fusion, claim
    result = {"video_info": {"duration": 4}, "analysis_info": {"frames_processed": 4},
              "players": {"1": {}}, "positioning_evidence": {"status": "image_space_only"},
              "team_assignment": {"provenance": "heuristic"},
              "ball_evidence": {"unavailable_events": ["pass"]}}
    fusion = build_evidence_fusion(result, {"score": {"value": "1-0", "provenance": "EXTERNAL VERIFIED"}})
    assert fusion["claims"]["anonymous_tracks"]["provenance"] == "DERIVED"
    assert fusion["claims"]["ball_events"]["provenance"] == "UNAVAILABLE"
    assert fusion["external_match_data"]["score"]["provenance"] == "EXTERNAL VERIFIED"
    try:
        claim(1, "test", "not-a-provenance")
        assert False, "unknown provenance must fail"
    except ValueError:
        pass


def test_tv_package_is_downstream_and_marks_presenter_media_unavailable():
    from football_intelligence.tv_package import build_tv_package
    package = build_tv_package({"editorial": {"stories": [{"headline": "x", "provenance": "HEURISTIC"}],
                                                   "script": {"sections": [{"content": "y"}]}},
                                "graphics": {"timeline": {"provenance": "DERIVED"}}})
    assert package["presenter_handoff"]["script_sections"][0]["content"] == "y"
    assert package["presenter_handoff"]["voice_audio"] == "UNAVAILABLE"
    assert package["story_cards"][0]["provenance"] == "HEURISTIC"


def test_run_artifact_retains_new_operating_model_layers():
    from db.run_artifact import build_run_artifact, round_trip_artifact
    result = {"status": "success", "video_info": {}, "analysis_info": {},
              "match_intelligence": {"evidence_fusion": {"schema_version": "1.0"},
                                      "tv_package": {"schema_version": "1.0"}}}
    restored = round_trip_artifact(build_run_artifact(result, run_id="operating-model"))
    assert restored["evidence_fusion"]["schema_version"] == "1.0"
    assert restored["tv_package"]["schema_version"] == "1.0"
    assert restored["identity_reconciliation"] == {}
    assert restored["ground_truth_reviews"] == []
