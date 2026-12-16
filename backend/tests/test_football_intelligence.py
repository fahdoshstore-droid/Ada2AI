"""
Ada2AI Football Intelligence Tests — comprehensive unit + integration tests.

Tests:
  1. Event provenance classification
  2. Player intelligence (physical/technical/tactical metrics + insights)
  3. Team intelligence (scoring with components, confidence, provenance)
  4. Line analysis (defense/midfield/attack)
  5. Coach intelligence (formation, substitutions, impact assessment)
  6. Season intelligence (insufficient data, multi-match comparison)
  7. AI reconstruction (counterfactual labeling)
  8. Editorial engine (story selection, script structure)
  9. Graphics data (all types generated, no hardcoded stats)
  10. Player identity (track_id ≠ player_id, confirmation workflow)
  11. Match intelligence orchestrator (end-to-end with mock data)
  12. Data integrity (no fake metrics, provenance exists, confidence exists)
  13. API endpoints (match intelligence, season, calibration, identity)
"""

import os
import sys
import warnings

warnings.filterwarnings("ignore")
os.environ.setdefault("PILOT_MODE", "disabled")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ═══════════════════════════════════════════════════════════════════
# TEST 1: Event Provenance
# ═══════════════════════════════════════════════════════════════════

def test_event_provenance_classification():
    """Events are correctly classified by provenance level."""
    from football_intelligence.event_provenance import (
        Provenance, classify_event, enrich_events_with_provenance,
        EVENT_PROVENANCE_MAP,
    )
    
    # Sprint events should be DERIVED
    prov = classify_event("sprint", confidence=0.8)
    assert prov.level == Provenance.DERIVED, f"Sprint should be DERIVED, got {prov.level}"
    
    # Pass events should be HEURISTIC
    prov = classify_event("pass", confidence=0.5)
    assert prov.level == Provenance.HEURISTIC, f"Pass should be HEURISTIC, got {prov.level}"
    
    # Goal should be NOT_AVAILABLE (can't detect from CV)
    prov = classify_event("goal")
    assert prov.level == Provenance.NOT_AVAILABLE, f"Goal should be NOT_AVAILABLE, got {prov.level}"
    
    # Enrich a list of events
    events = [
        {"event_type": "pass", "timestamp": 1.0, "frame": 30, "confidence": 0.5, "actors": [], "location": {}, "metadata": {}},
        {"event_type": "sprint", "timestamp": 2.0, "frame": 60, "confidence": 0.7, "actors": [{"track_id": 1}], "location": {}, "metadata": {}},
    ]
    enriched = enrich_events_with_provenance(events)
    assert len(enriched) == 2
    assert "provenance" in enriched[0], "Enriched events must have provenance"
    assert enriched[0]["provenance"]["level"] in ["heuristic", "derived"]
    
    # Verify EVENT_PROVENANCE_MAP covers key events
    expected_events = ["pass", "shot", "goal", "assist", "tackle", "interception", "possession", "sprint"]
    for evt in expected_events:
        assert evt in EVENT_PROVENANCE_MAP, f"Event type '{evt}' missing from provenance map"


# ═══════════════════════════════════════════════════════════════════
# TEST 2: Player Intelligence
# ═══════════════════════════════════════════════════════════════════

def test_player_intelligence_basic():
    """Player intelligence generates metrics with provenance from track data."""
    from football_intelligence.player_intelligence import PlayerIntelligenceEngine
    
    engine = PlayerIntelligenceEngine(pixels_per_meter=100.0, calibrated=False)
    
    track_summary = {
        "track_id": 1,
        "team": 1,
        "frames_visible": 150,
        "total_distance_meters": 5000.0,
        "average_speed_mps": 3.0,
        "max_speed_mps": 6.0,
    }
    event_counts = {"pass": 10, "sprint": 5, "shot": 2}
    
    intel = engine.analyze_player(1, track_summary, event_counts)
    
    assert intel.track_id == 1
    assert intel.team == 1
    
    # Physical metrics should have values
    assert "distance" in intel.physical, "Must have distance metric"
    assert intel.physical["distance"].value > 0, "Distance must be > 0"
    assert intel.physical["distance"].provenance.value in ["derived", "not_available"]
    
    # Technical metrics — pass_accuracy should be NOT_AVAILABLE (can't verify from CV)
    if "pass_accuracy" in intel.technical:
        assert intel.technical["pass_accuracy"].provenance.value == "not_available", \
            "pass_accuracy must be NOT_AVAILABLE (not measurable from CV)"
    
    # Confidence should be reasonable
    assert 0 <= intel.confidence <= 1, f"Confidence {intel.confidence} out of range"


def test_player_intelligence_no_fake_metrics():
    """Player intelligence must NOT fabricate goals/assists/tackles."""
    from football_intelligence.player_intelligence import PlayerIntelligenceEngine
    from football_intelligence.event_provenance import Provenance
    
    engine = PlayerIntelligenceEngine()
    track_summary = {"track_id": 1, "team": 1, "frames_visible": 100,
                      "total_distance_meters": 3000, "average_speed_mps": 2.0,
                      "max_speed_mps": 5.0}
    
    intel = engine.analyze_player(1, track_summary, {})
    
    # Goals, assists, tackles should NOT have positive values with VERIFIED provenance
    for metric_key in ["goals", "assists", "tackles", "interceptions", "shots_on_target"]:
        if metric_key in intel.technical:
            metric = intel.technical[metric_key]
            if metric.provenance == Provenance.VERIFIED and metric.value > 0:
                assert False, f"{metric_key} must NOT be VERIFIED with positive value — can't measure from CV"

    serialized = intel.to_dict()
    assert "weaknesses" in serialized
    assert " weaknesses" not in serialized


# ═══════════════════════════════════════════════════════════════════
# TEST 3: Team Intelligence
# ═══════════════════════════════════════════════════════════════════

def test_team_intelligence_scoring():
    """Team scores have components, confidence, provenance, and formula."""
    from football_intelligence.team_intelligence import TeamIntelligenceEngine
    from football_intelligence.event_provenance import Provenance
    
    engine = TeamIntelligenceEngine()
    
    team_players = {
        "1": {"track_id": 1, "team": 1, "frames_visible": 100, "total_distance_meters": 4000, "average_speed_mps": 2.5, "max_speed_mps": 5.0},
        "2": {"track_id": 2, "team": 1, "frames_visible": 80, "total_distance_meters": 3000, "average_speed_mps": 2.0, "max_speed_mps": 4.0},
    }
    events = [
        {"event_type": "pass", "timestamp": 1.0, "confidence": 0.5, "actors": [{"track_id": 1, "team": 1}], "location": {}, "metadata": {}, "provenance": {"level": "heuristic", "confidence": 0.5}},
        {"event_type": "shot", "timestamp": 2.0, "confidence": 0.6, "actors": [{"track_id": 2, "team": 1}], "location": {}, "metadata": {}, "provenance": {"level": "heuristic", "confidence": 0.6}},
    ]
    
    intel = engine.analyze_team(1, "Team A", team_players, events)
    
    assert intel.team_id == 1
    assert intel.player_count == 2
    
    # Overall score should have components and provenance
    overall = intel.overall_performance
    assert isinstance(overall.value, (int, float))
    assert overall.confidence >= 0, "Confidence must be >= 0"
    assert overall.provenance in Provenance, "Must have valid provenance"
    
    # If no data, confidence should be 0
    empty_intel = engine.analyze_team(99, "Empty", {}, [])
    assert empty_intel.overall_performance.confidence == 0


# ═══════════════════════════════════════════════════════════════════
# TEST 4: Line Analysis
# ═══════════════════════════════════════════════════════════════════

def test_line_analysis():
    """Line analysis produces defense/midfield/attack with provenance."""
    from football_intelligence.line_analysis import LineAnalysisEngine
    
    engine = LineAnalysisEngine()
    
    players = {
        "1": {"track_id": 1, "team": 1, "frames_visible": 100, "total_distance_meters": 3000, "average_speed_mps": 2.0, "max_speed_mps": 4.0},
    }
    formation = {"team1": [[100, 200]], "team2": [[300, 400]], "team1_count": 1, "team2_count": 1}
    
    result = engine.analyze_lines(players, formation)
    result_dict = result  # analyze_lines returns dict directly
    
    assert "defense" in result_dict, "Must have defense analysis"
    assert "midfield" in result_dict, "Must have midfield analysis"
    assert "attack" in result_dict, "Must have attack analysis"
    
    # Most metrics should be NOT_AVAILABLE without calibration
    for line_name in ["defense", "midfield", "attack"]:
        line_data = result_dict[line_name]
        assert isinstance(line_data, dict), f"{line_name} must be a dict"


# ═══════════════════════════════════════════════════════════════════
# TEST 5: Coach Intelligence
# ═══════════════════════════════════════════════════════════════════

def test_coach_intelligence_substitutions():
    """Coach intelligence detects substitutions and assesses impact."""
    from football_intelligence.coach_intelligence import CoachIntelligenceEngine, ImpactAssessment
    
    engine = CoachIntelligenceEngine()
    
    analysis_result = {
        "events": [
            {"event_type": "pass", "timestamp": 100, "frame": 3000, "confidence": 0.5, "actors": [{"track_id": 1}], "location": {}, "metadata": {}},
        ],
        "players": {
            "1": {"track_id": 1, "team": 1, "frames_visible": 200, "total_distance_meters": 4000, "average_speed_mps": 2.5, "max_speed_mps": 5.0},
        },
        "formation": {"team1": [], "team2": [], "team1_count": 5, "team2_count": 5},
        "video_info": {"fps": 30, "duration": 600},
    }
    
    coach = engine.analyze_coach(analysis_result=analysis_result)
    coach_dict = coach.to_dict()
    
    # Must have formation and substitution fields
    assert "starting_formation" in coach_dict
    assert "substitutions" in coach_dict
    assert "substitution_impacts" in coach_dict
    
    # If no substitutions, impacts should be empty or insufficient
    if len(coach_dict["substitutions"]) == 0:
        assert len(coach_dict["substitution_impacts"]) == 0


# ═══════════════════════════════════════════════════════════════════
# TEST 6: Season Intelligence
# ═══════════════════════════════════════════════════════════════════

def test_season_intelligence_insufficient_data():
    """Season intelligence returns INSUFFICIENT DATA when < 2 matches."""
    from football_intelligence.season_intelligence import SeasonIntelligenceEngine
    
    # No Supabase client → no data
    engine = SeasonIntelligenceEngine(supabase_client=None)
    
    result = engine.query("most_improved_player")
    assert result.status == "insufficient_data", \
        f"Should be insufficient_data with no Supabase, got {result.status}"
    
    result2 = engine.query("team_trajectory")
    assert result2.status == "insufficient_data"
    
    # Summary should show 0 matches
    summary = engine.get_summary()
    assert summary["total_matches_analyzed"] == 0
    assert summary["status"] == "insufficient_data"


def test_season_intelligence_unknown_query():
    """Unknown query type returns error."""
    from football_intelligence.season_intelligence import SeasonIntelligenceEngine
    
    engine = SeasonIntelligenceEngine(supabase_client=None)
    result = engine.query("nonexistent_query")
    assert result.status == "error"


# ═══════════════════════════════════════════════════════════════════
# TEST 7: AI Reconstruction
# ═══════════════════════════════════════════════════════════════════

def test_ai_reconstruction_counterfactual_labeling():
    """AI reconstruction labels alternatives as SIMULATION / COUNTERFACTUAL."""
    from football_intelligence.ai_reconstruction import AIReconstructionEngine
    from football_intelligence.event_provenance import Provenance
    
    engine = AIReconstructionEngine()
    
    events = [
        {"event_type": "shot", "timestamp": 150.0, "frame": 4500, "confidence": 0.7,
         "actors": [{"track_id": 1, "team": 1}], "location": {"x": 100, "y": 200}, "metadata": {}},
    ]
    
    reconstructions = engine.reconstruct_multiple(events, max_reconstructions=1)
    assert len(reconstructions) == 1
    
    recon = reconstructions[0]
    recon_dict = recon.to_dict()
    
    # Must have warning label
    assert "SIMULATION" in recon_dict["warning"] or "COUNTERFACTUAL" in recon_dict["warning"], \
        "Reconstruction must warn it's counterfactual"
    
    # Provenance must be LLM_INTERPRETATION
    assert recon.provenance == Provenance.LLM_INTERPRETATION
    
    # Must have original, decision, and alternatives
    assert recon.original != ""
    assert recon.decision != ""
    assert len(recon.alternatives) > 0
    
    # Each alternative must have label containing SIMULATION/COUNTERFACTUAL
    for alt in recon.alternatives:
        assert "SIMULATION" in alt.label or "COUNTERFACTUAL" in alt.label


# ═══════════════════════════════════════════════════════════════════
# TEST 8: Editorial Engine
# ═══════════════════════════════════════════════════════════════════

def test_editorial_engine_stories_and_script():
    """Editorial engine generates story cards and weekly script."""
    from football_intelligence.editorial_engine import EditorialEngine
    
    engine = EditorialEngine()
    
    players = {
        "1": {
            "track_id": 1, "team": 1, "confidence": 0.5,
            "physical": {
                "total_distance": {"name": "Total Distance", "value": 5000, "unit": "m", "provenance": "derived", "confidence": 0.7},
                "top_speed": {"name": "Top Speed", "value": 6.0, "unit": "m/s", "provenance": "derived", "confidence": 0.6},
            },
            "technical": {},
            "tactical": {},
            "strengths": ["High movement volume"],
            "weaknesses": [],
        },
    }
    teams = {
        1: {
            "team_id": 1, "team_label": "Team A", "player_count": 1, "total_events": 3,
            "overall_performance": {"value": 45.0, "score_components": {}, "confidence": 0.4, "provenance": "derived", "formula": "weighted_avg"},
        },
    }
    coach = {
        "starting_formation": "4-3-3",
        "substitutions": [],
        "substitution_impacts": [],
    }
    events = [
        {"event_type": "pass", "timestamp": 10, "confidence": 0.5, "actors": [{"track_id": 1}], "location": {}, "metadata": {}, "provenance": {"level": "heuristic", "confidence": 0.5}},
    ]
    
    stories = engine.generate_stories(players, teams, coach, events)
    assert len(stories) > 0, "Must generate at least one story"
    
    # Each story must have provenance
    for story in stories:
        assert story.story_type != ""
        assert story.headline != ""
        assert story.provenance is not None
    
    # Generate script
    script = engine.generate_script(
        match_id=1, stories=stories, players=players, teams=teams,
        coach=coach, line_analysis={}, reconstructions=[], season_summary={},
    )
    script_dict = script.to_dict()
    
    # Script must have all 9 sections
    assert len(script_dict["sections"]) == 9, f"Expected 9 sections, got {len(script_dict['sections'])}"
    section_ids = [s["id"] for s in script_dict["sections"]]
    expected_ids = ["opening", "main_story", "player_spotlight", "team_analysis",
                    "coach_decision", "tactical_case", "season_trend", "ai_reconstruction", "closing"]
    for sid in expected_ids:
        assert sid in section_ids, f"Missing section: {sid}"


# ═══════════════════════════════════════════════════════════════════
# TEST 9: Graphics Data
# ═══════════════════════════════════════════════════════════════════

def test_graphics_data_generation():
    """Graphics data generator produces all types with provenance."""
    from football_intelligence.graphics_data import GraphicsDataGenerator
    
    gen = GraphicsDataGenerator()
    
    players = {
        "1": {
            "track_id": 1, "team": 1, "confidence": 0.5,
            "physical": {"total_distance": {"value": 5000, "unit": "m", "provenance": "derived", "confidence": 0.7}},
            "technical": {"pass_accuracy": {"value": 0, "unit": "%", "provenance": "not_available", "confidence": 0}},
            "tactical": {},
            "strengths": [], "weaknesses": [],
        },
    }
    teams = {
        1: {
            "team_id": 1, "team_label": "Team A", "player_count": 1, "total_events": 2,
            "overall_performance": {"value": 40, "score_components": {}, "confidence": 0.3, "provenance": "derived", "formula": ""},
            "attacking_performance": {"value": 30, "score_components": {}, "confidence": 0.2, "provenance": "derived", "formula": ""},
            "midfield_performance": {"value": 35, "score_components": {}, "confidence": 0.2, "provenance": "derived", "formula": ""},
            "defensive_performance": {"value": 25, "score_components": {}, "confidence": 0.2, "provenance": "derived", "formula": ""},
        },
    }
    coach = {"substitutions": [], "substitution_impacts": []}
    events = [{"event_type": "pass", "timestamp": 1.0, "confidence": 0.5, "actors": [], "location": {}, "metadata": {}}]
    
    graphics = gen.generate_all(players, teams, coach, events, match_id=1)
    
    # Must have all graphic types
    expected_keys = ["player_cards", "team_cards", "comparison_chart", "radar_data",
                     "heatmap_data", "timeline", "formation", "substitution_impact", "trend_graph"]
    for key in expected_keys:
        assert key in graphics, f"Missing graphics key: {key}"
    
    # Player cards must have provenance
    for card in graphics["player_cards"]:
        for metric in card.get("metrics", {}).values():
            assert "provenance" in metric, "Each metric must have provenance"


# ═══════════════════════════════════════════════════════════════════
# TEST 10: Player Identity
# ═══════════════════════════════════════════════════════════════════

def test_player_identity_track_not_player():
    """track_id is NOT player_id — unconfirmed tracks have player_id=None."""
    from football_intelligence.player_identity import PlayerIdentityEngine, IdentityStatus
    
    engine = PlayerIdentityEngine()
    
    # No roster → unconfirmed
    candidate = engine.suggest_from_roster(
        track_id=1, team_id=1, track_summary={"frames_visible": 100},
    )
    assert candidate.status == IdentityStatus.UNCONFIRMED
    assert candidate.suggested_player_id is None, "Unconfirmed should have no player_id"
    
    # get_player_id must return None for unconfirmed
    assert engine.get_player_id(1) is None, "Unconfirmed track must have player_id=None"
    
    # After human confirmation, player_id is set
    engine.confirm_identity(track_id=1, player_id=42)
    assert engine.get_player_id(1) == 42, "Confirmed track must have player_id=42"
    
    # Identity report
    report = engine.get_identity_report()
    assert report["confirmed"] >= 1
    assert report["total_tracks"] >= 1


def test_player_identity_roster_assisted():
    """Roster-assisted identity creates candidates (not confirmed)."""
    from football_intelligence.player_identity import PlayerIdentityEngine, MatchRoster, IdentityStatus
    
    engine = PlayerIdentityEngine()
    
    # Set roster
    roster = MatchRoster(team_id=1)
    roster.add_player(jersey_number=10, player_id=99, name="Star Player")
    engine.set_roster(1, roster)
    
    # Suggest with jersey number
    candidate = engine.suggest_from_roster(
        track_id=1, team_id=1, jersey_number=10,
        track_summary={"frames_visible": 100},
    )
    assert candidate.status == IdentityStatus.CANDIDATE, "Roster match should be CANDIDATE"
    assert candidate.suggested_player_id == 99
    assert candidate.confidence == 0.8
    
    # Still needs human confirmation
    assert engine.get_player_id(1) is None, "Candidate must NOT be auto-confirmed"


# ═══════════════════════════════════════════════════════════════════
# TEST 11: Match Intelligence Orchestrator (Integration)
# ═══════════════════════════════════════════════════════════════════

def test_match_intelligence_orchestrator():
    """Full orchestrator generates all intelligence from mock analysis result."""
    from football_intelligence.match_intelligence import MatchIntelligenceEngine
    
    # Mock analysis result (simulates VisionPipeline.analyze_video output)
    mock_result = {
        "status": "success",
        "video_info": {"fps": 30, "width": 1920, "height": 1080, "frame_count": 9000, "duration": 300},
        "analysis_info": {"frames_processed": 9000, "device": "cpu", "model": "yolo11n", "tracking": "bytetrack"},
        "players": {
            "1": {"track_id": 1, "team": 1, "frames_visible": 200, "total_distance_meters": 5000, "average_speed_mps": 2.5, "max_speed_mps": 5.0},
            "2": {"track_id": 2, "team": 2, "frames_visible": 180, "total_distance_meters": 4000, "average_speed_mps": 2.0, "max_speed_mps": 4.5},
        },
        "formation": {"team1": [[100, 200], [150, 300]], "team2": [[800, 200], [850, 300]], "team1_count": 2, "team2_count": 2},
        "events": [
            {"event_type": "pass", "timestamp": 10.0, "frame": 300, "confidence": 0.5, "actors": [{"track_id": 1, "team": 1}], "location": {"x": 100, "y": 200}, "metadata": {}},
            {"event_type": "sprint", "timestamp": 50.0, "frame": 1500, "confidence": 0.7, "actors": [{"track_id": 2, "team": 2}], "location": {"x": 800, "y": 200}, "metadata": {}},
        ],
        "event_counts": {"pass": 1, "sprint": 1},
        "graph": {"metadata": {"total_players": 2, "total_events": 2}},
    }
    
    engine = MatchIntelligenceEngine(pixels_per_meter=100.0, calibrated=False, supabase_client=None)
    result = engine.generate_match_intelligence(mock_result, match_id=1)
    
    assert result["status"] == "success"
    assert result["match_id"] == 1
    
    # Must have all intelligence sections
    assert "players" in result, "Must have player intelligence"
    assert "teams" in result, "Must have team intelligence"
    assert "lines" in result, "Must have line analysis"
    assert "coach" in result, "Must have coach intelligence"
    assert "season" in result, "Must have season intelligence"
    assert "reconstructions" in result, "Must have AI reconstructions"
    assert "editorial" in result, "Must have editorial content"
    assert "graphics" in result, "Must have graphics data"
    
    # Editorial must have stories and script
    editorial = result["editorial"]
    assert "stories" in editorial
    assert "script" in editorial
    
    # Data quality must note track_id ≠ player_id
    dq = result["data_quality"]
    assert "track_id" in dq["track_id_note"].lower(), "Must note track_id ≠ player_id"
    assert dq["player_identity_confirmed"] == False, "Identity must NOT be confirmed by default"
    
    # Calibration must be labeled
    assert "calibration" in result
    assert "calibrated" in result["calibration"]


# ═══════════════════════════════════════════════════════════════════
# TEST 12: Data Integrity
# ═══════════════════════════════════════════════════════════════════

def test_no_fake_player_identity_in_intelligence():
    """Match intelligence must NOT assign player_id to any track."""
    from football_intelligence.match_intelligence import MatchIntelligenceEngine
    
    mock_result = {
        "status": "success",
        "players": {"1": {"track_id": 1, "team": 1, "frames_visible": 100, "total_distance_meters": 3000, "average_speed_mps": 2.0, "max_speed_mps": 4.0}},
        "events": [], "event_counts": {}, "formation": {}, "video_info": {}, "analysis_info": {},
    }
    
    engine = MatchIntelligenceEngine(supabase_client=None)
    result = engine.generate_match_intelligence(mock_result, match_id=1)
    
    # No player should have a confirmed player_id
    for track_id, player in result["players"].items():
        # Players dict should not contain player_id field, or it should be None
        assert "player_id" not in player or player.get("player_id") is None, \
            f"Track {track_id} must NOT have a player_id assigned"


def test_provenance_exists_on_all_metrics():
    """Every metric in player intelligence has a provenance field."""
    from football_intelligence.match_intelligence import MatchIntelligenceEngine
    
    mock_result = {
        "status": "success",
        "players": {"1": {"track_id": 1, "team": 1, "frames_visible": 100, "total_distance_meters": 3000, "average_speed_mps": 2.0, "max_speed_mps": 4.0}},
        "events": [], "event_counts": {}, "formation": {}, "video_info": {}, "analysis_info": {},
    }
    
    engine = MatchIntelligenceEngine(supabase_client=None)
    result = engine.generate_match_intelligence(mock_result, match_id=1)
    
    for track_id, player in result["players"].items():
        for category in ["physical", "technical", "tactical"]:
            for metric_name, metric in player.get(category, {}).items():
                assert "provenance" in metric, \
                    f"Player {track_id} {category}.{metric_name} missing provenance"
                assert "confidence" in metric, \
                    f"Player {track_id} {category}.{metric_name} missing confidence"


# ═══════════════════════════════════════════════════════════════════
# TEST 13: API Endpoints
# ═══════════════════════════════════════════════════════════════════

def test_api_season_intelligence_endpoint():
    """GET /season/intelligence returns summary (no Supabase → insufficient)."""
    from fastapi.testclient import TestClient
    from main import app
    
    client = TestClient(app)
    resp = client.get("/season/intelligence")
    assert resp.status_code == 200
    data = resp.json()
    assert "total_matches_analyzed" in data
    assert data["status"] in ["ok", "insufficient_data"]


def test_api_season_intelligence_query():
    """GET /season/intelligence?query=most_improved_player returns result."""
    from fastapi.testclient import TestClient
    from main import app
    
    client = TestClient(app)
    resp = client.get("/season/intelligence?query=most_improved_player")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] in ["ok", "insufficient_data", "error"]
    assert "query" in data


def test_api_calibration_manual_endpoint():
    """POST /calibration/manual rejects insufficient correspondences."""
    from fastapi.testclient import TestClient
    from main import app
    
    client = TestClient(app)
    # Only 2 correspondences — should fail
    resp = client.post("/calibration/manual", json=[
        {"image_x": 0, "image_y": 0, "pitch_x": -52.5, "pitch_y": -34, "landmark_name": "corner"},
        {"image_x": 100, "image_y": 0, "pitch_x": 52.5, "pitch_y": -34, "landmark_name": "corner"},
    ])
    assert resp.status_code == 400, "Should reject < 4 correspondences"


def test_api_identity_report_endpoint():
    """GET /identity/report returns identity status report."""
    from fastapi.testclient import TestClient
    from main import app
    
    client = TestClient(app)
    resp = client.get("/identity/report")
    assert resp.status_code == 200
    data = resp.json()
    assert "total_tracks" in data
    assert "confirmed" in data


def test_api_match_intelligence_endpoints_require_match():
    """Match intelligence endpoints return no_data or error without persisted data."""
    from fastapi.testclient import TestClient
    from main import app
    
    client = TestClient(app)
    # Use a match_id that won't have data
    resp = client.get("/intelligence/match/99999/players")
    # Should return 200 with status no_data or error (Supabase may be available)
    assert resp.status_code in [200, 500]
    data = resp.json()
    assert "status" in data


# ═══════════════════════════════════════════════════════════════════
# TEST 14: Calibration Module
# ═══════════════════════════════════════════════════════════════════

def test_calibration_uncalibrated_mode():
    """Uncalibrated calibration returns pixels_per_meter=100 with NOT VALIDATED label."""
    from calibration.calibrator import PitchCalibrator, CalibrationMode
    
    calibrator = PitchCalibrator()
    result = calibrator.uncalibrated()
    
    assert result.mode == CalibrationMode.UNCALIBRATED
    assert not result.is_calibrated
    assert result.pixels_per_meter == 100.0
    assert not result.validated
    
    # Image-to-pitch should return pixel/meter conversion (no transform)
    pitch_x, pitch_y = calibrator.image_to_pitch(100, 200, result)
    assert pitch_x == 100 / 100.0  # pixels / pixels_per_meter
    assert pitch_y == 200 / 100.0


def test_calibration_manual_homography():
    """Manual calibration with 4+ correspondences produces homography."""
    from calibration.calibrator import PitchCalibrator, CalibrationMode
    
    calibrator = PitchCalibrator()
    
    # 4 corner correspondences
    correspondences = [
        {"image": (0, 0), "pitch": (-52.5, -34), "landmark": "top_left"},
        {"image": (1920, 0), "pitch": (52.5, -34), "landmark": "top_right"},
        {"image": (0, 1080), "pitch": (-52.5, 34), "landmark": "bottom_left"},
        {"image": (1920, 1080), "pitch": (52.5, 34), "landmark": "bottom_right"},
    ]
    
    result = calibrator.calibrate_manual(correspondences)
    
    assert result.mode == CalibrationMode.MANUAL_HOMOGRAPHY
    assert result.is_calibrated
    assert result.homography is not None
    
    # Test image-to-pitch transform
    center_pitch = calibrator.image_to_pitch(960, 540, result)
    # Center of image should map near center of pitch (0, 0)
    assert abs(center_pitch[0]) < 5.0, f"Center X should be near 0, got {center_pitch[0]}"
    assert abs(center_pitch[1]) < 5.0, f"Center Y should be near 0, got {center_pitch[1]}"


def test_calibration_requires_independent_landmarks_for_validation():
    """A fitted homography is not validated without independent landmarks."""
    from calibration.calibrator import PitchCalibrator

    calibrator = PitchCalibrator()
    result = calibrator.calibrate_manual([
        {"image": (0, 0), "pitch": (-52.5, -34)},
        {"image": (1920, 0), "pitch": (52.5, -34)},
        {"image": (0, 1080), "pitch": (-52.5, 34)},
        {"image": (1920, 1080), "pitch": (52.5, 34)},
    ])
    result = calibrator.validate(result, [])
    assert result.is_calibrated
    assert not result.validated
    assert result.validation_status == "not_validated"
    assert calibrator.validated_image_to_pitch(960, 540, result) is None


def test_real_pipeline_positioning_is_image_space_only_without_calibration():
    """Production track summaries expose inspectable positions without pitch claims."""
    from football_intelligence.player_intelligence import PlayerIntelligenceEngine

    intel = PlayerIntelligenceEngine(calibrated=False).analyze_player(
        4,
        {"track_id": 4, "team": 1, "frames_visible": 20,
         "total_distance_meters": 100, "average_speed_mps": 2, "max_speed_mps": 3,
         "calibration_validated": False,
         "image_position": {"mean_x": 0.4, "mean_y": 0.6}},
        {},
    )
    assert intel.physical["distance"].provenance.value == "not_available"
    assert intel.physical["average_speed"].provenance.value == "not_available"
    assert intel.tactical["image_position_x"].provenance.value == "derived"
    assert intel.tactical["positioning"].provenance.value == "not_available"


def test_jersey_colour_team_assignment_is_anonymous_and_deterministic():
    """Colour grouping improves team separation without creating identities."""
    import numpy as np
    from vision_core.team_classifier import JerseyColorTeamClassifier

    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    classifier = JerseyColorTeamClassifier(min_samples=4)
    boxes = [
        (1, [20, 20, 60, 120], (0, 0, 220)),
        (2, [80, 20, 120, 120], (0, 0, 220)),
        (3, [200, 20, 240, 120], (220, 0, 0)),
        (4, [260, 20, 300, 120], (220, 0, 0)),
    ]
    for track_id, bbox, colour in boxes:
        x1, y1, x2, y2 = bbox
        frame[y1:y2, x1:x2] = colour
        classifier.add_detection(frame, bbox, track_id)

    assignments, info = classifier.classify()
    assert set(assignments) == {1, 2, 3, 4}
    assert assignments[1] == assignments[2]
    assert assignments[3] == assignments[4]
    assert assignments[1] != assignments[3]
    assert info["provenance"] == "heuristic"
    assert "identity" not in info or info.get("identity") is not True


def test_ball_track_is_never_selected_as_possession_player():
    """Ball detections cannot become player/event actors."""
    from vision_core.config import VisionConfig, COCOClasses
    from vision_core.detector import Detection
    from vision_core.events import EventExtractor
    from vision_core.tracker import TrackState

    player = TrackState(track_id=1)
    player.positions.append({"center": [100, 100], "class_id": COCOClasses.PERSON})
    ball = TrackState(track_id=2)
    ball.positions.append({"center": [101, 101], "class_id": COCOClasses.SPORTS_BALL})
    extractor = EventExtractor(VisionConfig())
    selected = extractor._find_nearest_player(
        {"x": 0.101, "y": 0.101}, {1: player, 2: ball}, 1000, 1000
    )
    assert selected == 1


def test_ball_evidence_marks_ball_events_unavailable_without_observations():
    """A detector gap must not become fabricated zero-quality event data."""
    from vision_core.config import VisionConfig
    from vision_core.events import EventExtractor

    extractor = EventExtractor(VisionConfig())
    for frame in range(5):
        extractor.process_frame(frame, frame / 25, [], {}, 320, 180)
    evidence = extractor.get_ball_evidence()
    assert evidence["status"] == "insufficient_for_ball_events"
    assert set(evidence["unavailable_events"]) == {"pass", "possession", "shot", "transition"}


def test_short_track_is_not_fabricated_as_substitution():
    """A short-lived track is not sufficient substitution evidence."""
    from football_intelligence.coach_intelligence import CoachIntelligenceEngine

    result = CoachIntelligenceEngine().analyze_coach({
        "formation": {"team1_count": 8, "team2_count": 8},
        "players": {"17": {"frames_visible": 8}},
        "events": [],
        "video_info": {"duration": 1800},
    })
    assert result.substitutions == []
    assert "UNAVAILABLE" in result.substitution_evidence
