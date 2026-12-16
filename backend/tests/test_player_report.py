import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from build_player_report import build_report  # noqa: E402
from build_match_report import build as build_match_report, validate_report_consistency  # noqa: E402


def test_non_participating_target_is_never_mapped_to_track():
    artifact = {
        "run_id": "run-2",
        "match_metadata": {"final_score": "3-4 AET"},
        "external_match_data": {
            "score": {"value": "Manchester City 3-4 Al Hilal AET"},
            "target_player": {
                "name": "Salem Al-Dawsari", "player_id": "salem-al-dawsari",
                "team": "Al Hilal", "status": "did_not_play", "minutes": 0,
                "provenance": "EXTERNAL VERIFIED", "evidence": "official roster evidence",
            },
        },
        "processing_metrics": {"frames_processed": 10},
        "per_track_player_summaries": {"1": {"track_id": 1}},
        "raw_ball_observations": [], "raw_event_rows": [], "unavailable_metrics": [],
    }
    report = build_report(artifact)
    assert report["player"]["track_ids"] == []
    assert report["player"]["minutes"] == 0
    assert report["kpis"]["provenance"] == "UNAVAILABLE"
    assert report["impact"]["classification"] == "UNAVAILABLE"


def test_match_report_keeps_extra_time_and_actual_match_layers():
    artifact = {
        "run_id": "run-2", "match_metadata": {"final_score": "3-4 AET"},
        "external_match_data": {
            "period_scores": {"halftime": "1-0", "after_90": "2-2", "extra_time": "1-2", "final": "3-4 AET"},
            "goals": {"first_half": [], "second_half": [], "extra_time": [{"minute": 112, "player": "Marcos Leonardo"}]},
            "match_stats": {"provenance": "EXTERNAL VERIFIED"}, "player_stats": {}, "sources": [],
        },
        "processing_metrics": {"frames_processed": 10}, "per_track_player_summaries": {},
        "raw_ball_observations": [], "raw_event_rows": [], "stories": [], "weekly_script": {}, "graphics_payload": {}, "unavailable_metrics": [],
    }
    report = build_match_report(artifact)
    assert report["result"]["after_90"] == "2-2"
    assert report["extra_time"]["goals"][0]["minute"] == 112
    assert report["team_kpi"]["provenance"] == "EXTERNAL VERIFIED"


def test_report_language_matches_retained_external_data():
    artifact = {
        "run_id": "run-enriched", "match_metadata": {"teams": {"home": "Bahrain", "away": "Saudi Arabia"}},
        "external_match_data": {
            "score": {"home": 0, "away": 2}, "period_scores": {"halftime": {"home": 0, "away": 1}},
            "goals": {"first_half": [{"minute": 16, "player": "Musab Al-Juwayr"}], "second_half": [{"minute": 78, "player": "Abdulrahman Al-Obood"}]},
            "match_stats": {"Bahrain": {"possession_pct": 54, "shots": 17}, "Saudi Arabia": {"possession_pct": 46, "shots": 10}, "provenance": "EXTERNAL VERIFIED"},
            "player_stats": {"Bahrain": [{"player": "Waleed Al Hayam", "rating_title": 7.3}], "Saudi Arabia": [{"player": "Ali Majrashi", "rating_title": 8.6}]},
            "coaches": {"Bahrain": "Dragan Talajic", "Saudi Arabia": "Herve Renard"}, "formations": {"Bahrain": "4-4-2", "Saudi Arabia": "4-3-3"},
            "substitutions": {"Bahrain": [{"minute": 65}], "Saudi Arabia": [{"minute": 61}]}, "sources": [],
        }, "processing_metrics": {}, "per_track_player_summaries": {}, "raw_ball_observations": [], "raw_event_rows": [], "unavailable_metrics": [],
    }
    report = build_match_report(artifact)
    validate_report_consistency(report)
    rendered = json.dumps(report, ensure_ascii=False).lower()
    assert "substitution timing is not present" not in rendered
    assert "player-stat table was not supplied" not in rendered


def test_arabic_acceptance_fixture_preserves_ltr_tokens_and_formations():
    artifact_path = Path(__file__).resolve().parents[2] / "reports/match-analysis/bahrain-saudi-mdNkud69R7o-evidence.json"
    report_path = Path(__file__).resolve().parents[2] / "reports/match-analysis/bahrain-saudi-mdNkud69R7o/match-intelligence-report-AR.html"
    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    report = json.loads((report_path.parent / "match-intelligence-report.json").read_text(encoding="utf-8"))
    assert artifact["external_enrichment"]["lineups"]["Bahrain"]["formation"] == "4-4-2"
    assert artifact["external_enrichment"]["lineups"]["Saudi Arabia"]["formation"] == "4-3-3"
    visible = report_path.read_text(encoding="utf-8")
    for token in ("0–2", "0–1", "16", "78", "54", "46", "النتيجة", "الأهداف", "أرقام المباراة", "تقييم اللاعبين", "قرار المدرب"):
        assert token in visible
    assert report["match"]["teams"]["home"] == "Bahrain"
