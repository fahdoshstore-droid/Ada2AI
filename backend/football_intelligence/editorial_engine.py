"""
Weekly Editorial Engine — identifies the most important stories from a match
and generates a structured weekly script.

Story selection: player of the week, most improved, biggest tactical change,
best substitution, worst decision, most dominant team, most misleading statistic,
biggest defensive improvement, player under pressure, tactical surprise.

The script is generated from verified/derived data ONLY.
No fabricated statistics. If data is insufficient → story marked as
INSUFFICIENT EVIDENCE.
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from .event_provenance import Provenance


@dataclass
class StoryCard:
    """A single editorial story card."""
    story_type: str
    headline: str
    evidence: List[str] = field(default_factory=list)
    statistics: Dict[str, float] = field(default_factory=dict)
    affected_players: List[int] = field(default_factory=list)  # track_ids
    affected_team: Optional[int] = None
    confidence: float = 0.0
    provenance: Provenance = Provenance.NOT_AVAILABLE
    visual_recommendation: str = ""

    def to_dict(self) -> dict:
        return {
            "story_type": self.story_type,
            "headline": self.headline,
            "evidence": self.evidence,
            "statistics": {k: round(v, 3) for k, v in self.statistics.items()},
            "affected_players": self.affected_players,
            "affected_team": self.affected_team,
            "confidence": round(self.confidence, 3),
            "provenance": self.provenance.value,
            "visual_recommendation": self.visual_recommendation,
        }


@dataclass
class WeeklyScript:
    """Structured weekly program script."""
    match_id: Optional[int] = None
    sections: List[Dict] = field(default_factory=list)
    story_cards: List[StoryCard] = field(default_factory=list)
    total_duration_estimate_minutes: float = 0.0
    confidence: float = 0.0
    provenance: Provenance = Provenance.NOT_AVAILABLE

    def to_dict(self) -> dict:
        return {
            "match_id": self.match_id,
            "sections": self.sections,
            "story_cards": [c.to_dict() for c in self.story_cards],
            "total_duration_estimate_minutes": round(self.total_duration_estimate_minutes, 1),
            "confidence": round(self.confidence, 3),
            "provenance": self.provenance.value,
        }


class EditorialEngine:
    """Generates weekly editorial content from match intelligence.

    Input: Match intelligence (player, team, coach, line analysis)
    Output: Story cards + structured weekly script

    Rules:
      - Script generated from verified/derived data only
      - Insufficient data → "INSUFFICIENT EVIDENCE" in the script
      - LLM interpretation clearly labeled
      - No fabricated statistics
    """

    # Script structure as specified in Phase 14
    SCRIPT_SECTIONS = [
        ("opening", "Opening", 1.0),
        ("main_story", "Main Story", 3.0),
        ("player_spotlight", "Player Spotlight", 2.5),
        ("team_analysis", "Team Analysis", 3.0),
        ("coach_decision", "Coach Decision", 2.5),
        ("tactical_case", "Tactical Case", 3.0),
        ("season_trend", "Season Trend", 2.0),
        ("ai_reconstruction", "AI Reconstruction", 2.5),
        ("closing", "Closing", 1.0),
    ]

    def generate_stories(
        self,
        players: Dict[str, dict],
        teams: Dict[int, dict],
        coach: dict,
        events: List[dict],
        line_analysis: dict = None,
        season_summary: dict = None,
    ) -> List[StoryCard]:
        """Select the most important stories from match data.
        
        Args:
            players: Player intelligence dicts keyed by track_id
            teams: Team intelligence dicts keyed by team_id
            coach: Coach intelligence dict
            events: Event list from pipeline
            line_analysis: Line/unit analysis dict
            season_summary: Season intelligence summary dict
        
        Returns:
            List of StoryCard objects, sorted by confidence
        """
        stories: List[StoryCard] = []

        # 1. Player of the Week
        stories.append(self._player_of_the_week(players))

        # 2. Most Dominant Team
        stories.append(self._most_dominant_team(teams))

        # 3. Best Substitution (from coach intelligence)
        stories.append(self._best_substitution(coach))

        # 4. Most Active Player
        stories.append(self._most_active_player(players))

        # 5. Tactical Surprise (from line analysis)
        stories.append(self._tactical_surprise(line_analysis, teams))

        # 6. Player Under Pressure (from events)
        stories.append(self._player_under_pressure(players, events))

        # 7. Season Trend (from season summary)
        stories.append(self._season_trend_story(season_summary))

        # Sort by confidence descending
        stories.sort(key=lambda s: s.confidence, reverse=True)
        return stories

    def generate_script(
        self,
        match_id: Optional[int],
        stories: List[StoryCard],
        players: Dict[str, dict],
        teams: Dict[int, dict],
        coach: dict,
        line_analysis: dict = None,
        reconstructions: List[dict] = None,
        season_summary: dict = None,
    ) -> WeeklyScript:
        """Generate structured weekly script from stories and match data.
        
        Script structure:
          1. Opening → 2. Main story → 3. Player spotlight → 4. Team analysis →
          5. Coach decision → 6. Tactical case → 7. Season trend →
          8. AI reconstruction → 9. Closing
        """
        reconstructions = reconstructions or []
        season_summary = season_summary or {}

        sections = []
        total_duration = 0.0

        for section_id, section_title, duration in self.SCRIPT_SECTIONS:
            content = self._generate_section(
                section_id, section_title, stories, players, teams,
                coach, line_analysis, reconstructions, season_summary,
            )
            sections.append({
                "id": section_id,
                "title": section_title,
                "duration_minutes": duration,
                "content": content,
            })
            total_duration += duration

        # Overall confidence = average of story confidences
        avg_conf = sum(s.confidence for s in stories) / max(len(stories), 1)

        return WeeklyScript(
            match_id=match_id,
            sections=sections,
            story_cards=stories,
            total_duration_estimate_minutes=total_duration,
            confidence=round(avg_conf, 3),
            provenance=Provenance.DERIVED if avg_conf > 0.1 else Provenance.NOT_AVAILABLE,
        )

    def _player_of_the_week(self, players: Dict[str, dict]) -> StoryCard:
        """Select player with highest match impact."""
        if not players:
            return StoryCard(
                story_type="player_of_the_week",
                headline="INSUFFICIENT EVIDENCE — no player data available",
                confidence=0.0,
            )

        best_track = None
        best_score = -1
        best_data = None

        for track_id, pdata in players.items():
            # Score based on distance, speed, and confidence
            physical = pdata.get("physical", {})
            distance_metric = physical.get("distance", physical.get("total_distance", {}))
            dist = distance_metric.get("value", 0) if isinstance(distance_metric, dict) else 0
            top_speed = physical.get("top_speed", {}).get("value", 0) if isinstance(physical.get("top_speed"), dict) else 0
            confidence = pdata.get("confidence", 0)

            score = (dist / 1000.0) * 0.5 + top_speed * 0.3 + confidence * 0.2

            if score > best_score:
                best_score = score
                best_track = track_id
                best_data = pdata

        if best_data is None or best_score <= 0:
            return StoryCard(
                story_type="player_of_the_week",
                headline="INSUFFICIENT EVIDENCE — no player metrics available",
                confidence=0.0,
            )

        physical = best_data.get("physical", {})
        dist_val = physical.get("distance", physical.get("total_distance", {}))
        speed_val = physical.get("top_speed", {})

        return StoryCard(
            story_type="player_of_the_week",
            headline=f"Track #{best_track} — highest activity profile in the match",
            evidence=[
                f"Total distance: {dist_val.get('value', 0):.1f} {dist_val.get('unit', 'm')}" if isinstance(dist_val, dict) else "",
                f"Top speed: {speed_val.get('value', 0):.1f} {speed_val.get('unit', 'm/s')}" if isinstance(speed_val, dict) else "",
                f"Confidence: {best_data.get('confidence', 0):.2f}",
                "NOTE: track_id is NOT player_id — identity not confirmed",
            ],
            statistics={
                "total_distance_m": dist_val.get("value", 0) if isinstance(dist_val, dict) else 0,
                "top_speed_mps": speed_val.get("value", 0) if isinstance(speed_val, dict) else 0,
                "confidence": best_data.get("confidence", 0),
            },
            affected_players=[int(best_track)] if best_track else [],
            confidence=min(0.6, best_data.get("confidence", 0)),
            provenance=Provenance.DERIVED,
            visual_recommendation="Player movement heatmap + speed timeline",
        )

    def _most_dominant_team(self, teams: Dict[int, dict]) -> StoryCard:
        """Select team with highest overall performance."""
        if not teams:
            return StoryCard(
                story_type="most_dominant_team",
                headline="INSUFFICIENT EVIDENCE — no team data available",
                confidence=0.0,
            )

        best_team = None
        best_score = -1

        for team_id, tdata in teams.items():
            overall = tdata.get("overall_performance", {})
            score = overall.get("value", 0) if isinstance(overall, dict) else 0
            if score > best_score:
                best_score = score
                best_team = team_id

        if best_team is None or best_score <= 0:
            return StoryCard(
                story_type="most_dominant_team",
                headline="INSUFFICIENT EVIDENCE — team scores not available",
                confidence=0.0,
            )

        tdata = teams[best_team]
        overall = tdata.get("overall_performance", {})

        return StoryCard(
            story_type="most_dominant_team",
            headline=f"Team {best_team} — highest overall performance score",
            evidence=[
                f"Overall score: {overall.get('value', 0):.1f}" if isinstance(overall, dict) else "",
                f"Player count: {tdata.get('player_count', 0)}",
                f"Total events: {tdata.get('total_events', 0)}",
                f"Confidence: {overall.get('confidence', 0):.2f}" if isinstance(overall, dict) else "",
            ],
            statistics={
                "overall_score": overall.get("value", 0) if isinstance(overall, dict) else 0,
                "player_count": tdata.get("player_count", 0),
                "total_events": tdata.get("total_events", 0),
            },
            affected_team=best_team,
            confidence=min(0.5, overall.get("confidence", 0)) if isinstance(overall, dict) else 0,
            provenance=Provenance.DERIVED,
            visual_recommendation="Team comparison radar chart",
        )

    def _best_substitution(self, coach: dict) -> StoryCard:
        """Select best substitution from coach intelligence."""
        subs = coach.get("substitutions", [])
        impacts = coach.get("substitution_impacts", [])

        if not subs:
            return StoryCard(
                story_type="best_substitution",
                headline="No substitutions detected in this match",
                confidence=0.0,
            )

        # Find the substitution with the most positive impact
        best_impact = None
        best_idx = -1
        for i, imp in enumerate(impacts):
            assessment = imp.get("impact_assessment", "")
            if "Positive" in assessment:
                best_impact = imp
                best_idx = i
                break

        if best_impact is None:
            return StoryCard(
                story_type="best_substitution",
                headline=f"{len(subs)} substitution(s) detected — no positive impact confirmed",
                evidence=[f"Substitutions detected: {len(subs)}", "All impacts: Insufficient evidence or neutral"],
                confidence=0.1,
                provenance=Provenance.NOT_AVAILABLE,
            )

        sub_ref = best_impact.get("substitution_ref", 0)
        sub = subs[sub_ref] if sub_ref < len(subs) else {}

        return StoryCard(
            story_type="best_substitution",
            headline=f"Substitution at min {sub.get('minute', 0):.0f} — Positive impact detected",
            evidence=[
                f"Before metrics: {best_impact.get('before_metrics', {})}",
                f"After metrics: {best_impact.get('after_metrics', {})}",
                f"Impact: {best_impact.get('impact_assessment', '')}",
                f"Confidence: {best_impact.get('confidence', 0):.2f}",
            ],
            statistics={
                "minute": sub.get("minute", 0),
                "confidence": best_impact.get("confidence", 0),
            },
            confidence=best_impact.get("confidence", 0),
            provenance=Provenance.HEURISTIC,
            visual_recommendation="Before/after substitution comparison chart",
        )

    def _most_active_player(self, players: Dict[str, dict]) -> StoryCard:
        """Select player with highest movement volume."""
        if not players:
            return StoryCard(
                story_type="most_active_player",
                headline="INSUFFICIENT EVIDENCE — no player data",
                confidence=0.0,
            )

        best_track = None
        best_dist = 0

        for track_id, pdata in players.items():
            physical = pdata.get("physical", {})
            dist = physical.get("distance", physical.get("total_distance", {}))
            val = dist.get("value", 0) if isinstance(dist, dict) else 0
            if val > best_dist:
                best_dist = val
                best_track = track_id

        if best_track is None or best_dist <= 0:
            return StoryCard(
                story_type="most_active_player",
                headline="INSUFFICIENT EVIDENCE — no movement data",
                confidence=0.0,
            )

        return StoryCard(
            story_type="most_active_player",
            headline=f"Track #{best_track} — highest movement volume ({best_dist:.0f} m)",
            evidence=[
                f"Total distance: {best_dist:.0f} m (from tracking, uncalibrated)",
                "NOTE: track_id ≠ player_id",
            ],
            statistics={"total_distance_m": best_dist},
            affected_players=[int(best_track)] if best_track else [],
            confidence=0.4,
            provenance=Provenance.DERIVED,
            visual_recommendation="Distance bar chart comparing all players",
        )

    def _tactical_surprise(self, line_analysis: dict, teams: Dict[int, dict]) -> StoryCard:
        """Identify a tactical surprise from line analysis."""
        if not line_analysis:
            return StoryCard(
                story_type="tactical_surprise",
                headline="INSUFFICIENT EVIDENCE — no line analysis available",
                confidence=0.0,
            )

        # Check if any line has unexpected metrics
        defense = line_analysis.get("defense", {})
        midfield = line_analysis.get("midfield", {})
        attack = line_analysis.get("attack", {})

        surprises = []
        for line_name, line_data in [("defense", defense), ("midfield", midfield), ("attack", attack)]:
            if isinstance(line_data, dict):
                for metric_name, metric_data in line_data.items():
                    if isinstance(metric_data, dict):
                        prov = metric_data.get("provenance", "")
                        val = metric_data.get("value", 0)
                        if prov != "not_available" and val > 0:
                            surprises.append(f"{line_name}.{metric_name}: {val:.1f}")

        if not surprises:
            return StoryCard(
                story_type="tactical_surprise",
                headline="INSUFFICIENT EVIDENCE — line metrics not available (require calibration)",
                confidence=0.0,
            )

        return StoryCard(
            story_type="tactical_surprise",
            headline=f"{len(surprises)} notable line metric(s) detected",
            evidence=surprises[:5],
            confidence=0.2,
            provenance=Provenance.DERIVED,
            visual_recommendation="Formation diagram with line metrics overlay",
        )

    def _player_under_pressure(self, players: Dict[str, dict], events: List[dict]) -> StoryCard:
        """Identify player who faced the most pressure events."""
        if not events:
            return StoryCard(
                story_type="player_under_pressure",
                headline="INSUFFICIENT EVIDENCE — no events to analyze",
                confidence=0.0,
            )

        pressure_counts: Dict[int, int] = {}
        for evt in events:
            if evt.get("event_type") == "pressure":
                for actor in evt.get("actors", []):
                    tid = actor.get("track_id")
                    if tid is not None:
                        pressure_counts[tid] = pressure_counts.get(tid, 0) + 1

        if not pressure_counts:
            return StoryCard(
                story_type="player_under_pressure",
                headline="No pressure events detected in this match",
                confidence=0.1,
                provenance=Provenance.NOT_AVAILABLE,
            )

        most_pressured = max(pressure_counts, key=pressure_counts.get)
        count = pressure_counts[most_pressured]

        return StoryCard(
            story_type="player_under_pressure",
            headline=f"Track #{most_pressured} — faced {count} pressure event(s)",
            evidence=[
                f"Pressure events: {count}",
                "Pressure detected via track proximity heuristic",
                "NOTE: track_id ≠ player_id",
            ],
            statistics={"pressure_events": count},
            affected_players=[most_pressured],
            confidence=0.3,
            provenance=Provenance.HEURISTIC,
            visual_recommendation="Pressure event timeline for this player",
        )

    def _season_trend_story(self, season_summary: dict) -> StoryCard:
        """Generate season trend story from season intelligence."""
        if not season_summary:
            return StoryCard(
                story_type="season_trend",
                headline="INSUFFICIENT EVIDENCE — no season data yet",
                confidence=0.0,
            )

        match_count = season_summary.get("total_matches_analyzed", 0)
        status = season_summary.get("status", "insufficient_data")

        if status == "insufficient_data" or match_count < 2:
            return StoryCard(
                story_type="season_trend",
                headline=f"Season intelligence: {match_count} match(es) — requires 2+ for trends",
                evidence=[f"Matches analyzed: {match_count}", "Trend analysis requires multiple matches"],
                confidence=0.0,
                provenance=Provenance.NOT_AVAILABLE,
            )

        return StoryCard(
            story_type="season_trend",
            headline=f"Season trend available across {match_count} matches",
            evidence=[
                f"Total matches: {match_count}",
                f"Total analysis rows: {season_summary.get('total_analysis_rows', 0)}",
                f"Total player tracks: {season_summary.get('total_player_tracks', 0)}",
            ],
            confidence=0.4,
            provenance=Provenance.DERIVED,
            visual_recommendation="Multi-match trend graph",
        )

    def _generate_section(
        self,
        section_id: str,
        section_title: str,
        stories: List[StoryCard],
        players: Dict[str, dict],
        teams: Dict[int, dict],
        coach: dict,
        line_analysis: dict,
        reconstructions: List[dict],
        season_summary: dict,
    ) -> str:
        """Generate text content for a single script section."""
        if section_id == "opening":
            team_count = len(teams)
            player_count = len(players)
            return (f"Welcome to the weekly football intelligence program. "
                    f"This analysis covers {team_count} team(s) and {player_count} tracked player(s). "
                    f"All metrics are labeled by provenance: VERIFIED, DERIVED, HEURISTIC, or NOT_AVAILABLE.")

        elif section_id == "main_story":
            if stories:
                top = stories[0]
                return (f"Main story: {top.headline}. "
                        f"Evidence: {'; '.join(top.evidence[:3])}. "
                        f"Confidence: {top.confidence:.2f}.")
            return "No main story identified — insufficient data."

        elif section_id == "player_spotlight":
            player_story = next((s for s in stories if s.story_type == "player_of_the_week"), None)
            if player_story:
                return (f"Player spotlight: {player_story.headline}. "
                        f"Statistics: {player_story.statistics}. "
                        f"NOTE: track_id is NOT player_id — identity not confirmed.")
            return "No player spotlight available — insufficient data."

        elif section_id == "team_analysis":
            if teams:
                lines = []
                for tid, tdata in teams.items():
                    overall = tdata.get("overall_performance", {})
                    val = overall.get("value", 0) if isinstance(overall, dict) else 0
                    conf = overall.get("confidence", 0) if isinstance(overall, dict) else 0
                    lines.append(f"Team {tid}: overall={val:.1f} (confidence={conf:.2f})")
                return "Team analysis: " + " | ".join(lines)
            return "No team analysis available."

        elif section_id == "coach_decision":
            subs = coach.get("substitutions", [])
            if subs:
                return (f"Coach analysis: {len(subs)} substitution(s) detected. "
                        f"Formation: {coach.get('starting_formation', 'NOT DETERMINED')}. "
                        f"Impact assessments: "
                        f"{[i.get('impact_assessment', '') for i in coach.get('substitution_impacts', [])]}")
            return "No coach decisions detected."

        elif section_id == "tactical_case":
            if line_analysis:
                parts = []
                for line_name in ["defense", "midfield", "attack"]:
                    line = line_analysis.get(line_name, {})
                    if isinstance(line, dict):
                        available = [k for k, v in line.items() if isinstance(v, dict) and v.get("provenance") != "not_available"]
                        if available:
                            parts.append(f"{line_name}: {len(available)} metric(s) available")
                        else:
                            parts.append(f"{line_name}: NOT AVAILABLE (requires calibration)")
                return "Tactical case: " + " | ".join(parts)
            return "Tactical case: NOT AVAILABLE — requires pitch calibration."

        elif section_id == "season_trend":
            if season_summary:
                match_count = season_summary.get("total_matches_analyzed", 0)
                return (f"Season trend: {match_count} match(es) analyzed. "
                        f"Status: {season_summary.get('status', 'unknown')}. "
                        f"System becomes more useful as real matches accumulate.")
            return "Season trend: INSUFFICIENT DATA — first match, no historical comparison."

        elif section_id == "ai_reconstruction":
            if reconstructions:
                top = reconstructions[0]
                return (f"AI Reconstruction: {top.get('original', '')} "
                        f"Decision: {top.get('decision', '')} "
                        f"Alternatives: {len(top.get('alternatives', []))} scenario(s). "
                        f"WARNING: All alternatives are SIMULATION / COUNTERFACTUAL — not historical facts.")
            return "No reconstruction candidates — insufficient event data."

        elif section_id == "closing":
            return ("That concludes this week's football intelligence report. "
                    "All data is labeled by provenance. No fabricated statistics. "
                    "The system improves automatically as more matches are analyzed.")

        return f"{section_title}: section not generated."


    def generate_weekly_round_script(self, harvest_package: dict) -> WeeklyScript:
        """Wrap a weekly harvest into the 9 presenter sections.

        Section ids stay: opening, main_story, player_spotlight, team_analysis,
        coach_decision, tactical_case, season_trend, ai_reconstruction, closing.
        """
        script = (harvest_package or {}).get("script") or {}
        incoming = script.get("sections") or []
        by_id = {s.get("id"): s for s in incoming if isinstance(s, dict)}
        sections = []
        total = 0.0
        for section_id, section_title, duration in self.SCRIPT_SECTIONS:
            src = by_id.get(section_id) or {}
            content = src.get("content") or src.get("content_ar") or "INSUFFICIENT EVIDENCE"
            sections.append({
                "id": section_id,
                "title": src.get("title") or section_title,
                "title_ar": src.get("title_ar") or "",
                "duration_minutes": src.get("duration_minutes", duration),
                "content": content,
                "content_ar": src.get("content_ar") or "",
            })
            total += float(src.get("duration_minutes", duration) or 0)
        stories = harvest_package.get("stories") or []
        cards = []
        for story in stories:
            if not isinstance(story, dict):
                continue
            cards.append(StoryCard(
                story_type=story.get("story_type") or "round",
                headline=story.get("headline") or "",
                evidence=[story.get("why_it_matters") or ""],
                confidence=0.6 if story.get("headline") else 0.0,
                provenance=Provenance.DERIVED,
                visual_recommendation=story.get("visual_recommendation") or "",
            ))
        avg = sum(c.confidence for c in cards) / max(len(cards), 1)
        return WeeklyScript(
            match_id=None,
            sections=sections,
            story_cards=cards,
            total_duration_estimate_minutes=total,
            confidence=round(avg, 3),
            provenance=Provenance.DERIVED if cards else Provenance.NOT_AVAILABLE,
        )
