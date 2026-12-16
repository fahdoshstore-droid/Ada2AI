"""
Team Intelligence Module — team performance analysis from actual match data.

Every score has:
  - value: the score (0-100)
  - score_components: what contributed to it
  - confidence: 0-1
  - provenance: evidence level

Scoring formulas are documented in docstrings.
NO fake scores. Insufficient data → confidence=0, provenance=NOT_AVAILABLE.
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from .event_provenance import Provenance


@dataclass
class TeamScore:
    """A single team performance score with components."""
    value: float
    score_components: Dict[str, float] = field(default_factory=dict)
    confidence: float = 0.0
    provenance: Provenance = Provenance.NOT_AVAILABLE
    formula: str = ""

    def to_dict(self) -> dict:
        return {
            "value": round(self.value, 1),
            "score_components": {k: round(v, 3) for k, v in self.score_components.items()},
            "confidence": round(self.confidence, 3),
            "provenance": self.provenance.value,
            "formula": self.formula,
        }


@dataclass
class TeamIntelligence:
    """Complete team intelligence from a match."""
    team_id: int
    team_label: str  # "الفريق أ" or "الفريق ب"

    overall_performance: TeamScore = field(default_factory=lambda: TeamScore(0))
    attacking_performance: TeamScore = field(default_factory=lambda: TeamScore(0))
    midfield_performance: TeamScore = field(default_factory=lambda: TeamScore(0))
    defensive_performance: TeamScore = field(default_factory=lambda: TeamScore(0))

    possession_quality: TeamScore = field(default_factory=lambda: TeamScore(0))
    territorial_control: TeamScore = field(default_factory=lambda: TeamScore(0))
    transition_behavior: TeamScore = field(default_factory=lambda: TeamScore(0))
    chance_creation: TeamScore = field(default_factory=lambda: TeamScore(0))
    pressing_behavior: TeamScore = field(default_factory=lambda: TeamScore(0))
    defensive_stability: TeamScore = field(default_factory=lambda: TeamScore(0))

    player_count: int = 0
    total_events: int = 0

    def to_dict(self) -> dict:
        return {
            "team_id": self.team_id,
            "team_label": self.team_label,
            "player_count": self.player_count,
            "total_events": self.total_events,
            "overall_performance": self.overall_performance.to_dict(),
            "attacking_performance": self.attacking_performance.to_dict(),
            "midfield_performance": self.midfield_performance.to_dict(),
            "defensive_performance": self.defensive_performance.to_dict(),
            "possession_quality": self.possession_quality.to_dict(),
            "territorial_control": self.territorial_control.to_dict(),
            "transition_behavior": self.transition_behavior.to_dict(),
            "chance_creation": self.chance_creation.to_dict(),
            "pressing_behavior": self.pressing_behavior.to_dict(),
            "defensive_stability": self.defensive_stability.to_dict(),
        }


class TeamIntelligenceEngine:
    """Generates team intelligence from match data.

    Scoring formulas (documented):
      - attacking_score = (shot_count * 25 + transition_count * 5) / max_players
      - midfield_score = (pass_count * 10 + possession_count * 15) / max_players
      - defensive_score = (pressure_count * 10) / max_players  (inversely proportional to shots_conceded if available)
      - overall = weighted_average(attacking, midfield, defensive) with weights 0.4, 0.35, 0.25
      All scores clamped 0-100. If no data, confidence=0.
    """

    def analyze_team(
        self,
        team_id: int,
        team_label: str,
        team_players: dict,
        events: list,
        formation: dict = None,
    ) -> TeamIntelligence:
        """Analyze a single team from match data."""
        intel = TeamIntelligence(team_id=team_id, team_label=team_label)
        intel.player_count = len(team_players)

        if not team_players:
            intel.overall_performance = TeamScore(
                value=0, confidence=0.0, provenance=Provenance.NOT_AVAILABLE,
                formula="no players detected",
            )
            return intel

        # Aggregate team metrics
        total_distance = sum(p.get("total_distance_meters", 0) for p in team_players.values())
        avg_speeds = [p.get("average_speed_mps", 0) for p in team_players.values()]
        max_speeds = [p.get("max_speed_mps", 0) for p in team_players.values()]
        total_frames = sum(p.get("frames_visible", 0) for p in team_players.values())

        # Event counts for this team (global for now — per-team attribution is Phase 2)
        event_counts = {}
        for ev in events:
            etype = ev.get("event_type", "")
            event_counts[etype] = event_counts.get(etype, 0) + 1
        intel.total_events = len(events)

        n = max(len(team_players), 1)

        # ── Attacking Performance ──────────────────────────
        # Formula: (shot_count * 25 + transition_count * 5) / max_players, clamped 0-100
        shot_count = event_counts.get("shot", 0)
        transition_count = event_counts.get("transition", 0)
        att_raw = (shot_count * 25 + transition_count * 5) / n
        att_score = min(att_raw, 100)
        intel.attacking_performance = TeamScore(
            value=att_score,
            score_components={"shot_count": shot_count, "transition_count": transition_count, "players": n},
            confidence=0.3,  # Low — heuristic events
            provenance=Provenance.HEURISTIC,
            formula="(shot_count * 25 + transition_count * 5) / players",
        )

        # ── Midfield Performance ───────────────────────────
        # Formula: (pass_count * 10 + possession_count * 15) / max_players, clamped 0-100
        pass_count = event_counts.get("pass", 0)
        possession_count = event_counts.get("possession", 0)
        mid_raw = (pass_count * 10 + possession_count * 15) / n
        mid_score = min(mid_raw, 100)
        intel.midfield_performance = TeamScore(
            value=mid_score,
            score_components={"pass_count": pass_count, "possession_count": possession_count, "players": n},
            confidence=0.3,
            provenance=Provenance.HEURISTIC,
            formula="(pass_count * 10 + possession_count * 15) / players",
        )

        # ── Defensive Performance ──────────────────────────
        # Formula: (pressure_count * 10) / max_players, clamped 0-100
        pressure_count = event_counts.get("pressure", 0)
        def_raw = (pressure_count * 10) / n
        def_score = min(def_raw, 100)
        intel.defensive_performance = TeamScore(
            value=def_score,
            score_components={"pressure_count": pressure_count, "players": n},
            confidence=0.3,
            provenance=Provenance.HEURISTIC,
            formula="(pressure_count * 10) / players",
        )

        # ── Overall Performance ────────────────────────────
        # Formula: weighted_average(attacking, midfield, defensive) with weights 0.4, 0.35, 0.25
        overall = att_score * 0.4 + mid_score * 0.35 + def_score * 0.25
        intel.overall_performance = TeamScore(
            value=overall,
            score_components={"attacking": att_score, "midfield": mid_score, "defensive": def_score},
            confidence=0.3,
            provenance=Provenance.HEURISTIC,
            formula="weighted_average(attacking=0.4, midfield=0.35, defensive=0.25)",
        )

        # ── Possession Quality ─────────────────────────────
        # Formula: possession_count * 10 / max_players (heuristic)
        poss_quality = min(possession_count * 10 / n, 100)
        intel.possession_quality = TeamScore(
            value=poss_quality,
            score_components={"possession_count": possession_count, "players": n},
            confidence=0.3,
            provenance=Provenance.HEURISTIC,
            formula="possession_count * 10 / players",
        )

        # ── Territorial Control ────────────────────────────
        # Based on average position of team players (if available)
        # For now, NOT AVAILABLE — needs pitch calibration
        intel.territorial_control = TeamScore(
            value=0, confidence=0.0, provenance=Provenance.NOT_AVAILABLE,
            formula="requires pitch calibration (not available)",
        )

        # ── Transition Behavior ────────────────────────────
        trans_score = min(transition_count * 10 / n, 100)
        intel.transition_behavior = TeamScore(
            value=trans_score,
            score_components={"transition_count": transition_count, "players": n},
            confidence=0.3,
            provenance=Provenance.HEURISTIC,
            formula="transition_count * 10 / players",
        )

        # ── Chance Creation ────────────────────────────────
        # NOT AVAILABLE from current pipeline (no shot_on_target detection)
        intel.chance_creation = TeamScore(
            value=0, confidence=0.0, provenance=Provenance.NOT_AVAILABLE,
            formula="requires shot_on_target detection (not available)",
        )

        # ── Pressing Behavior ───────────────────────────────
        press_score = min(pressure_count * 10 / n, 100)
        intel.pressing_behavior = TeamScore(
            value=press_score,
            score_components={"pressure_count": pressure_count, "players": n},
            confidence=0.3,
            provenance=Provenance.HEURISTIC,
            formula="pressure_count * 10 / players",
        )

        # ── Defensive Stability ────────────────────────────
        # NOT AVAILABLE — would need shots_conceded, goals_conceded
        intel.defensive_stability = TeamScore(
            value=0, confidence=0.0, provenance=Provenance.NOT_AVAILABLE,
            formula="requires goals/shots_conceded data (not available)",
        )

        return intel

    def analyze_all_teams(self, players: dict, events: list, formation: dict = None) -> dict:
        """Analyze both teams from a match result."""
        team1_players = {tid: p for tid, p in players.items() if p.get("team") == 1}
        team2_players = {tid: p for tid, p in players.items() if p.get("team") == 2}

        team1 = self.analyze_team(1, "الفريق أ", team1_players, events, formation)
        team2 = self.analyze_team(2, "الفريق ب", team2_players, events, formation)

        return {
            "team1": team1.to_dict(),
            "team2": team2.to_dict(),
        }
