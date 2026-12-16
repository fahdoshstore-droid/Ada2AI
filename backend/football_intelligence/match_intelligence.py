"""
Match Intelligence Orchestrator — single entry point for the full
football intelligence pipeline.

Combines:
  - Event provenance enrichment
  - Player intelligence
  - Team intelligence
  - Line/unit analysis
  - Coach intelligence
  - Season intelligence
  - AI reconstruction
  - Editorial engine (stories + script)
  - Graphics data

Input: VisionPipeline.analyze_video() result dict + match_id + calibration
Output: Complete match intelligence dict
"""
from typing import Dict, List, Optional
from .event_provenance import (
    Provenance, enrich_events_with_provenance, classify_event,
)
from .player_intelligence import PlayerIntelligenceEngine
from .team_intelligence import TeamIntelligenceEngine
from .line_analysis import LineAnalysisEngine
from .coach_intelligence import CoachIntelligenceEngine
from .season_intelligence import SeasonIntelligenceEngine
from .ai_reconstruction import AIReconstructionEngine
from .editorial_engine import EditorialEngine
from .graphics_data import GraphicsDataGenerator


class MatchIntelligenceEngine:
    """Orchestrates all football intelligence modules.

    Single entry point: generate_match_intelligence()
    """

    def __init__(
        self,
        pixels_per_meter: float = 100.0,
        calibrated: bool = False,
        supabase_client=None,
    ):
        self.player_engine = PlayerIntelligenceEngine(
            pixels_per_meter=pixels_per_meter,
            calibrated=calibrated,
        )
        self.team_engine = TeamIntelligenceEngine()
        self.line_engine = LineAnalysisEngine()
        self.coach_engine = CoachIntelligenceEngine()
        self.season_engine = SeasonIntelligenceEngine(supabase_client=supabase_client)
        self.reconstruction_engine = AIReconstructionEngine(calibrated=calibrated)
        self.editorial_engine = EditorialEngine()
        self.graphics_generator = GraphicsDataGenerator()
        self.calibrated = calibrated

    def generate_match_intelligence(
        self,
        analysis_result: dict,
        match_id: Optional[int] = None,
        calibration_result: dict = None,
        external_match_data: dict = None,
    ) -> dict:
        """Generate complete match intelligence from pipeline output.

        Args:
            analysis_result: Output from VisionPipeline.analyze_video()
            match_id: Optional match ID for persistence/season queries
            calibration_result: Optional calibration result dict

        Returns:
            Complete match intelligence dict with all modules' output.
        """
        if analysis_result.get("status") == "failed":
            return {
                "status": "failed",
                "error": analysis_result.get("error", "Unknown error"),
                "match_intelligence": None,
            }

        players_data = analysis_result.get("players", {})
        events = analysis_result.get("events", [])
        event_counts = analysis_result.get("event_counts", {})
        ball_evidence = analysis_result.get("ball_evidence", {})
        unavailable_events = set(ball_evidence.get("unavailable_events", []))
        formation = analysis_result.get("formation", {})
        video_info = analysis_result.get("video_info", {})

        # Calibration status
        calibrated = False
        calibration_label = "NOT VALIDATED (pixels_per_meter=100, uncalibrated)"
        if calibration_result and calibration_result.get("is_calibrated") and calibration_result.get("validated"):
            calibrated = True
            calibration_label = calibration_result.get("calibration_label", "Calibrated")
        elif calibration_result and calibration_result.get("is_calibrated"):
            calibration_label = "CANDIDATE HOMOGRAPHY — NOT VALIDATED"

        # 1. Enrich events with provenance
        enriched_events = enrich_events_with_provenance(events)

        # 2. Player intelligence
        player_intel = self.player_engine.analyze_all_players(
            players_data, event_counts, formation, unavailable_events,
        )

        # 3. Team intelligence
        # Group players by team
        team_groups: Dict[int, dict] = {}
        for track_id, summary in players_data.items():
            team = summary.get("team")
            if team is not None:
                team_groups.setdefault(team, {})[track_id] = summary

        team_intel = {}
        for team_id, team_players in team_groups.items():
            label = f"الفريق {chr(0x0623 + team_id - 1)}" if team_id <= 2 else f"Team {team_id}"
            team_intel[team_id] = self.team_engine.analyze_team(
                team_id, label, team_players, enriched_events, formation,
            )

        # If no teams detected, create a single group
        if not team_intel and players_data:
            team_intel[0] = self.team_engine.analyze_team(
                0, "All Players", players_data, enriched_events, formation,
            )

        # 4. Line analysis
        line_intel = self.line_engine.analyze_lines(
            players_data, formation,
        )

        # 5. Coach intelligence
        coach_intel = self.coach_engine.analyze_coach(
            analysis_result=analysis_result,
            match_timeline=enriched_events,
        )

        # 6. Season intelligence summary
        season_summary = self.season_engine.get_summary()

        # 7. AI reconstruction
        reconstructions = self.reconstruction_engine.reconstruct_multiple(
            enriched_events,
            match_context={
                "teams": list(team_intel.keys()),
                "formation": formation,
            },
            max_reconstructions=5,
        )

        # 8. Editorial engine — stories + script
        player_dicts = {tid: pi.to_dict() for tid, pi in player_intel.items()}
        team_dicts = {tid: ti.to_dict() for tid, ti in team_intel.items()}
        coach_dict = coach_intel.to_dict()
        line_dict = line_intel  # analyze_lines returns dict directly

        stories = self.editorial_engine.generate_stories(
            players=player_dicts,
            teams=team_dicts,
            coach=coach_dict,
            events=enriched_events,
            line_analysis=line_dict,
            season_summary=season_summary,
        )

        script = self.editorial_engine.generate_script(
            match_id=match_id,
            stories=stories,
            players=player_dicts,
            teams=team_dicts,
            coach=coach_dict,
            line_analysis=line_dict,
            reconstructions=[r.to_dict() for r in reconstructions],
            season_summary=season_summary,
        )

        # 9. Graphics data
        graphics = self.graphics_generator.generate_all(
            players=player_dicts,
            teams=team_dicts,
            coach=coach_dict,
            events=enriched_events,
            line_analysis=line_dict,
            formation=formation,
            season_summary=season_summary,
            match_id=match_id,
        )

        result = {
            "status": "success",
            "match_id": match_id,
            "external_match_data": external_match_data or {},
            "calibration": {
                "calibrated": calibrated,
                "label": calibration_label,
                "status": (calibration_result or {}).get("validation_status", "not_validated"),
                "confidence": (calibration_result or {}).get("validation_confidence", 0.0),
                "note": (calibration_result or {}).get("validation_note", "No independent Golden Match landmark validation supplied."),
            },
            "event_provenance": {
                "total_events": len(enriched_events),
                "provenance_counts": self._count_provenance(enriched_events),
                "ball_evidence": ball_evidence,
                "unavailable_events": sorted(unavailable_events),
            },
            "players": player_dicts,
            "teams": team_dicts,
            "lines": line_dict,
            "coach": coach_dict,
            "season": season_summary,
            "reconstructions": [r.to_dict() for r in reconstructions],
            "editorial": {
                "stories": [s.to_dict() for s in stories],
                "script": script.to_dict(),
            },
            "graphics": graphics,
            "data_quality": {
                "calibrated": calibrated,
                "calibration_validation": {
                    "status": (calibration_result or {}).get("validation_status", "not_validated"),
                    "confidence": (calibration_result or {}).get("validation_confidence", 0.0),
                },
                "player_identity_confirmed": False,
                "team_assignment": analysis_result.get("team_assignment", {
                    "method": "unknown",
                    "provenance": "unavailable",
                    "note": "Team assignment method was not supplied by the vision pipeline.",
                }),
                "track_id_note": "track_id is NOT player_id — identity not confirmed",
                "provenance_levels_present": list(self._count_provenance(enriched_events).keys()),
                "ball_evidence": ball_evidence,
                "unavailable_events": sorted(unavailable_events),
                "tracking_quality": analysis_result.get("tracking_quality", {
                    "provenance": "not_available",
                    "note": "Tracking quality diagnostics were not supplied by the vision pipeline.",
                }),
                "positioning_evidence": analysis_result.get("positioning_evidence", {
                    "status": "image_space_only",
                    "provenance": "derived",
                    "pitch_coordinates": "unavailable",
                }),
                "not_available_metrics": [
                    "pass_accuracy", "shots_on_target", "goals", "assists",
                    "tackles", "interceptions", "duels_won", "duels_lost",
                ],
            },
        }
        # Downstream product contracts consume one canonical evidence index.
        # They never promote heuristic CV output to verified football facts.
        from .evidence_fusion import build_evidence_fusion
        from .tv_package import build_tv_package
        result["evidence_fusion"] = build_evidence_fusion(
            analysis_result, external_data=external_match_data,
        )
        result["tv_package"] = build_tv_package(
            result, match_metadata=analysis_result.get("match_metadata", {}),
        )
        return result

    def _count_provenance(self, events: List[dict]) -> Dict[str, int]:
        """Count events by provenance level."""
        counts: Dict[str, int] = {}
        for evt in events:
            prov = evt.get("provenance", {})
            if isinstance(prov, dict):
                level = prov.get("level", "unknown")
            else:
                level = str(prov)
            counts[level] = counts.get(level, 0) + 1
        return counts
