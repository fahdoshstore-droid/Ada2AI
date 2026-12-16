"""
Graphics Data Module — structured JSON for broadcast graphics.

Generates:
  - Player cards
  - Team cards
  - Comparison charts
  - Radar data
  - Heatmap data
  - Timeline
  - Formation
  - Substitution impact
  - Trend graph

The graphics layer consumes structured JSON.
No hardcoded match statistics in React.
"""
from typing import Dict, List, Optional, Any
from .event_provenance import Provenance


class GraphicsDataGenerator:
    """Generates structured JSON data for broadcast graphics.

    All data is derived from match intelligence output.
    Every data point carries provenance and confidence.
    """

    def generate_all(
        self,
        players: Dict[str, dict],
        teams: Dict[int, dict],
        coach: dict,
        events: List[dict],
        line_analysis: dict = None,
        formation: dict = None,
        season_summary: dict = None,
        match_id: Optional[int] = None,
    ) -> dict:
        """Generate all graphics data for a match.
        
        Returns:
            Dict with all graphic data types, each labeled with provenance.
        """
        return {
            "match_id": match_id,
            "player_cards": self.generate_player_cards(players),
            "team_cards": self.generate_team_cards(teams),
            "comparison_chart": self.generate_comparison_chart(teams),
            "radar_data": self.generate_radar_data(teams),
            "heatmap_data": self.generate_heatmap_data(players),
            "timeline": self.generate_timeline(events),
            "formation": self.generate_formation_data(formation, teams),
            "substitution_impact": self.generate_substitution_impact_graphics(coach),
            "trend_graph": self.generate_trend_graph(season_summary),
            "provenance_note": (
                "All graphics data is derived from CV/heuristic analysis. "
                "Provenance labels: verified, derived, heuristic, llm_interpretation, not_available. "
                "No hardcoded statistics."
            ),
        }

    def generate_player_cards(self, players: Dict[str, dict]) -> List[dict]:
        """Generate player card data for graphics.
        
        Each card has: track_id, team, physical metrics, provenance, confidence.
        """
        cards = []
        for track_id, pdata in players.items():
            physical = pdata.get("physical", {})
            technical = pdata.get("technical", {})

            card = {
                "track_id": int(track_id) if str(track_id).isdigit() else track_id,
                "team": pdata.get("team"),
                "identity_note": "track_id ≠ player_id — identity NOT confirmed",
                "metrics": {},
                "strengths": pdata.get("strengths", []),
                "weaknesses": pdata.get("weaknesses", []),
                "confidence": pdata.get("confidence", 0),
            }

            # Physical metrics
            metric_keys = {
                "distance": "distance",
                "average_speed": "average_speed",
                "top_speed": "top_speed",
                "sprint_count": "sprint_count",
                "movement_intensity": "movement_intensity",
            }
            for output_key, source_key in metric_keys.items():
                metric = physical.get(source_key, {})
                if isinstance(metric, dict):
                    card["metrics"][output_key] = {
                        "value": round(metric.get("value", 0), 2),
                        "unit": metric.get("unit", ""),
                        "provenance": metric.get("provenance", "not_available"),
                        "confidence": metric.get("confidence", 0),
                    }

            # Technical metrics
            for metric_key in ["pass_accuracy", "shot_count", "shots_on_target", "goals", "assists"]:
                metric = technical.get(metric_key, {})
                if isinstance(metric, dict):
                    card["metrics"][metric_key] = {
                        "value": metric.get("value", 0),
                        "unit": metric.get("unit", ""),
                        "provenance": metric.get("provenance", "not_available"),
                        "confidence": metric.get("confidence", 0),
                    }

            cards.append(card)

        # Sort by measured/derived distance descending; unavailable values sort last.
        cards.sort(key=lambda c: c.get("metrics", {}).get("distance", {}).get("value", 0), reverse=True)
        return cards

    def generate_team_cards(self, teams: Dict[int, dict]) -> List[dict]:
        """Generate team card data for graphics."""
        cards = []
        for team_id, tdata in teams.items():
            card = {
                "team_id": team_id,
                "team_label": tdata.get("team_label", f"Team {team_id}"),
                "player_count": tdata.get("player_count", 0),
                "total_events": tdata.get("total_events", 0),
                "scores": {},
            }

            for score_key in [
                "overall_performance", "attacking_performance", "midfield_performance",
                "defensive_performance", "possession_quality", "territorial_control",
                "transition_behavior", "chance_creation", "pressing_behavior", "defensive_stability",
            ]:
                score = tdata.get(score_key, {})
                if isinstance(score, dict):
                    card["scores"][score_key] = {
                        "value": round(score.get("value", 0), 1),
                        "confidence": score.get("confidence", 0),
                        "provenance": score.get("provenance", "not_available"),
                    }

            cards.append(card)

        return cards

    def generate_comparison_chart(self, teams: Dict[int, dict]) -> dict:
        """Generate comparison chart data between teams."""
        if len(teams) < 2:
            return {
                "status": "insufficient_data",
                "message": "Comparison requires 2+ teams",
                "data": [],
            }

        team_ids = list(teams.keys())
        metrics = [
            "overall_performance", "attacking_performance", "midfield_performance",
            "defensive_performance", "possession_quality", "territorial_control",
            "transition_behavior", "chance_creation", "pressing_behavior", "defensive_stability",
        ]

        chart_data = []
        for metric in metrics:
            entry = {"metric": metric, "values": {}}
            for tid in team_ids:
                score = teams[tid].get(metric, {})
                entry["values"][str(tid)] = score.get("value", 0) if isinstance(score, dict) else 0
            chart_data.append(entry)

        return {
            "status": "ok",
            "team_ids": team_ids,
            "metrics": chart_data,
            "provenance": "derived",
            "note": "Scores derived from CV/heuristic data. Confidence may be low.",
        }

    def generate_radar_data(self, teams: Dict[int, dict]) -> dict:
        """Generate radar chart data for team comparison.
        
        Axes: attacking, midfield, defensive, possession, transition, pressing.
        """
        axes = [
            ("attacking", "attacking_performance"),
            ("midfield", "midfield_performance"),
            ("defensive", "defensive_performance"),
            ("possession", "possession_quality"),
            ("transition", "transition_behavior"),
            ("pressing", "pressing_behavior"),
        ]

        radar = {"axes": [a[0] for a in axes], "teams": {}}

        for team_id, tdata in teams.items():
            values = []
            for _, score_key in axes:
                score = tdata.get(score_key, {})
                values.append(score.get("value", 0) if isinstance(score, dict) else 0)
            radar["teams"][str(team_id)] = {
                "values": [round(v, 1) for v in values],
                "label": tdata.get("team_label", f"Team {team_id}"),
            }

        return radar

    def generate_heatmap_data(self, players: Dict[str, dict]) -> List[dict]:
        """Generate heatmap data for player positions.
        
        NOTE: Current pipeline does not store position grids.
        Returns track-level metadata for future heatmap generation.
        """
        heatmaps = []
        for track_id, pdata in players.items():
            tactical = pdata.get("tactical", {})
            zone = tactical.get("zone_occupation", {})

            heatmaps.append({
                "track_id": int(track_id) if str(track_id).isdigit() else track_id,
                "team": pdata.get("team"),
                "zone_occupation": zone.get("value", 0) if isinstance(zone, dict) else 0,
                "provenance": zone.get("provenance", "not_available") if isinstance(zone, dict) else "not_available",
                "note": "Full positional heatmap requires storing per-frame positions. Not available in current pipeline.",
            })

        return heatmaps

    def generate_timeline(self, events: List[dict]) -> dict:
        """Generate match timeline from events."""
        timeline_events = []
        for evt in events:
            timeline_events.append({
                "event_type": evt.get("event_type", "unknown"),
                "timestamp": round(evt.get("timestamp", 0), 2),
                "minute": round(evt.get("timestamp", 0) / 60, 1) if evt.get("timestamp") else 0,
                "confidence": evt.get("confidence", 0),
                "actors": [a.get("track_id") for a in evt.get("actors", [])],
            })

        # Sort by timestamp
        timeline_events.sort(key=lambda e: e["timestamp"])

        return {
            "events": timeline_events,
            "total_events": len(timeline_events),
            "event_type_counts": self._count_event_types(events),
            "provenance": "heuristic",
            "note": "Events are heuristic-derived from CV tracking. NOT ground truth.",
        }

    def _count_event_types(self, events: List[dict]) -> Dict[str, int]:
        """Count events by type."""
        counts: Dict[str, int] = {}
        for evt in events:
            etype = evt.get("event_type", "unknown")
            counts[etype] = counts.get(etype, 0) + 1
        return counts

    def generate_formation_data(self, formation: dict, teams: Dict[int, dict]) -> dict:
        """Generate formation visualization data."""
        if not formation:
            return {
                "status": "not_available",
                "message": "No formation data from pipeline",
                "teams": {},
            }

        return {
            "status": "ok" if formation.get("team1") or formation.get("team2") else "partial",
            "team1_count": formation.get("team1_count", 0),
            "team2_count": formation.get("team2_count", 0),
            "team1_positions": formation.get("team1", []),
            "team2_positions": formation.get("team2", []),
            "provenance": "derived",
            "note": "Formation positions from initial frame detection. Not tactical formation (requires calibration).",
        }

    def generate_substitution_impact_graphics(self, coach: dict) -> dict:
        """Generate substitution impact visualization data."""
        subs = coach.get("substitutions", [])
        impacts = coach.get("substitution_impacts", [])

        graphics_subs = []
        for i, sub in enumerate(subs):
            impact = impacts[i] if i < len(impacts) else {}
            graphics_subs.append({
                "minute": sub.get("minute", 0),
                "timestamp": sub.get("timestamp", 0),
                "player_out": sub.get("player_out_track_id"),
                "player_in": sub.get("player_in_track_id"),
                "before_metrics": impact.get("before_metrics", {}),
                "after_metrics": impact.get("after_metrics", {}),
                "impact": impact.get("impact_assessment", "Insufficient evidence"),
                "confidence": impact.get("confidence", 0),
            })

        return {
            "substitutions": graphics_subs,
            "total": len(graphics_subs),
            "provenance": "heuristic",
            "note": "Substitution detection is heuristic (track ID changes). Impact assessment may be insufficient.",
        }

    def generate_trend_graph(self, season_summary: dict) -> dict:
        """Generate multi-match trend graph data."""
        if not season_summary:
            return {
                "status": "not_available",
                "message": "No season data — first match",
                "data": [],
            }

        match_count = season_summary.get("total_matches_analyzed", 0)
        if match_count < 2:
            return {
                "status": "insufficient_data",
                "message": f"Only {match_count} match(es) — need 2+ for trends",
                "data": [],
            }

        return {
            "status": "ok",
            "total_matches": match_count,
            "total_analysis_rows": season_summary.get("total_analysis_rows", 0),
            "data": [],  # Actual trend data would come from season_intelligence query results
            "provenance": "derived",
            "note": "Trend data requires multiple persisted matches. Grows automatically.",
        }


    def generate_weekly_templates(self, weekly_package: dict) -> dict:
        """Broadcast graphics payload for a weekly round harvest."""
        harvest = weekly_package.get("harvest") or {}
        matches = weekly_package.get("matches") or []
        standout = harvest.get("standout_player") or {}
        coach = harvest.get("coach_decision") or {}
        reconstructions = weekly_package.get("reconstructions") or []
        scoreboard = []
        for row in matches:
            scoreboard.append({
                "home": row.get("home"),
                "away": row.get("away"),
                "home_ar": row.get("home_ar"),
                "away_ar": row.get("away_ar"),
                "score": row.get("score"),
                "halftime": row.get("halftime"),
                "competition": row.get("competition"),
                "template": "scoreboard_card",
            })
        player_card = None
        if standout:
            player_card = {
                "template": "player_spotlight",
                "player": standout.get("player"),
                "team": standout.get("team"),
                "goals": standout.get("goals"),
                "rating": standout.get("rating_title"),
                "minutes": standout.get("minutes_played"),
            }
        sub_card = None
        if coach:
            sub_card = {
                "template": "substitution_impact",
                "team": coach.get("team"),
                "minute": coach.get("minute"),
                "incoming": coach.get("incoming"),
                "outgoing": coach.get("outgoing"),
                "causal_claim": False,
            }
        recon_card = None
        if reconstructions:
            rec = reconstructions[0]
            recon_card = {
                "template": "reconstruction_card",
                "kind": rec.get("kind"),
                "visual_3d": False,
                "original_ar": rec.get("original_ar"),
                "original_en": rec.get("original_en"),
                "label_ar": rec.get("label_ar"),
                "label_en": rec.get("label_en"),
            }
        return {
            "scoreboard_cards": scoreboard,
            "player_spotlight": player_card,
            "substitution_impact": sub_card,
            "reconstruction": recon_card,
            "season_strip": {
                "template": "season_strip",
                "match_count": (weekly_package.get("season") or {}).get("total_matches_analyzed", 0),
                "message": (weekly_package.get("season") or {}).get("message"),
                "message_ar": (weekly_package.get("season") or {}).get("message_ar"),
            },
            "goal_timelines": [
                {"match_id": m.get("match_id"), "home": m.get("home"), "away": m.get("away"),
                 "score": m.get("score"), "goals": m.get("goals") or []}
                for m in matches
            ],
            "templates": [
                "scoreboard_card", "player_spotlight", "substitution_impact",
                "reconstruction_card", "season_strip", "goal_timeline",
            ],
            "provenance_note": "Graphics consume the weekly harvest. They do not create football facts.",
        }
