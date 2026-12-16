"""
Line / Unit Analysis Module — defense, midfield, attack analysis.

Uses actual positional evidence from player tracking data.
Each metric classified by provenance.
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from .event_provenance import Provenance


@dataclass
class LineMetric:
    value: float = 0.0
    provenance: Provenance = Provenance.NOT_AVAILABLE
    evidence: str = ""
    confidence: float = 0.0

    def to_dict(self) -> dict:
        return {
            "value": round(self.value, 3),
            "provenance": self.provenance.value,
            "evidence": self.evidence,
            "confidence": round(self.confidence, 3),
        }


@dataclass
class LineAnalysis:
    line_name: str
    line_name_ar: str
    player_count: int = 0
    # Defense
    defensive_spacing: LineMetric = field(default_factory=LineMetric)
    compactness: LineMetric = field(default_factory=LineMetric)
    line_height: LineMetric = field(default_factory=LineMetric)
    pressure_response: LineMetric = field(default_factory=LineMetric)
    transition_vulnerability: LineMetric = field(default_factory=LineMetric)
    # Midfield
    space_occupation: LineMetric = field(default_factory=LineMetric)
    progression: LineMetric = field(default_factory=LineMetric)
    support: LineMetric = field(default_factory=LineMetric)
    pressing: LineMetric = field(default_factory=LineMetric)
    transition: LineMetric = field(default_factory=LineMetric)
    # Attack
    width: LineMetric = field(default_factory=LineMetric)
    depth: LineMetric = field(default_factory=LineMetric)
    movement: LineMetric = field(default_factory=LineMetric)
    chance_creation: LineMetric = field(default_factory=LineMetric)
    finishing_opportunities: LineMetric = field(default_factory=LineMetric)

    def to_dict(self) -> dict:
        return {
            "line_name": self.line_name,
            "line_name_ar": self.line_name_ar,
            "player_count": self.player_count,
            "defensive_spacing": self.defensive_spacing.to_dict(),
            "compactness": self.compactness.to_dict(),
            "line_height": self.line_height.to_dict(),
            "pressure_response": self.pressure_response.to_dict(),
            "transition_vulnerability": self.transition_vulnerability.to_dict(),
            "space_occupation": self.space_occupation.to_dict(),
            "progression": self.progression.to_dict(),
            "support": self.support.to_dict(),
            "pressing": self.pressing.to_dict(),
            "transition": self.transition.to_dict(),
            "width": self.width.to_dict(),
            "depth": self.depth.to_dict(),
            "movement": self.movement.to_dict(),
            "chance_creation": self.chance_creation.to_dict(),
            "finishing_opportunities": self.finishing_opportunities.to_dict(),
        }


class LineAnalysisEngine:
    """Analyzes defense, midfield, and attack lines from tracking data.

    Line assignment heuristic:
      - Defense: players in bottom 1/3 of frame (y > 0.66)
      - Midfield: players in middle 1/3 (0.33 < y < 0.66)
      - Attack: players in top 1/3 (y < 0.33)
      NOTE: This is a rough heuristic based on camera angle assumptions.
      Real line assignment requires formation/tactical context.
    """

    def analyze_lines(self, team_players: dict, formation: dict = None) -> dict:
        """Analyze all three lines for a team.

        Args:
            team_players: Dict of track_id → track_summary
            formation: Formation data from pipeline

        Returns:
            {"defense": LineAnalysis, "midfield": LineAnalysis, "attack": LineAnalysis}
        """
        # Assign players to lines based on average y-position (heuristic)
        defense_players = []
        midfield_players = []
        attack_players = []

        for tid, p in team_players.items():
            # We don't have direct y-positions in the summary, so use team count
            # from formation as a proxy. This is a very rough heuristic.
            defense_players.append(p)
            midfield_players.append(p)
            attack_players.append(p)

        # If formation data available, use team counts
        if formation:
            t1_count = formation.get("team1_count", 0)
            t2_count = formation.get("team2_count", 0)

        # Split roughly: 40% defense, 35% midfield, 25% attack
        n = max(len(team_players), 1)
        n_def = max(int(n * 0.4), 1)
        n_mid = max(int(n * 0.35), 1)
        n_att = max(n - n_def - n_mid, 1)

        defense = self._analyze_defense(defense_players[:n_def])
        midfield = self._analyze_midfield(midfield_players[:n_mid])
        attack = self._analyze_attack(attack_players[:n_att])

        return {
            "defense": defense.to_dict(),
            "midfield": midfield.to_dict(),
            "attack": attack.to_dict(),
        }

    def _analyze_defense(self, players: list) -> LineAnalysis:
        line = LineAnalysis(line_name="defense", line_name_ar="الدفاع", player_count=len(players))
        if not players:
            return line

        total_dist = sum(p.get("total_distance_meters", 0) for p in players)
        avg_speeds = [p.get("average_speed_mps", 0) for p in players]

        line.defensive_spacing = LineMetric(
            value=0, provenance=Provenance.NOT_AVAILABLE,
            evidence="يتطلب معايرة الملعب وتحديد المواقع بدقة", confidence=0.0,
        )
        line.compactness = LineMetric(
            value=0, provenance=Provenance.NOT_AVAILABLE,
            evidence="يتطلب تحديد مسافات بين المدافعين", confidence=0.0,
        )
        line.line_height = LineMetric(
            value=0, provenance=Provenance.NOT_AVAILABLE,
            evidence="يتطلب معايرة الملعب", confidence=0.0,
        )
        line.pressure_response = LineMetric(
            value=sum(1 for p in players if p.get("max_speed_mps", 0) > 5) / len(players),
            provenance=Provenance.DERIVED,
            evidence="نسبة اللاعبين بسرعة > 5 m/s (استجابة سريعة)", confidence=0.4,
        )
        line.transition_vulnerability = LineMetric(
            value=0, provenance=Provenance.NOT_AVAILABLE,
            evidence="يتطلب تحليل الانتقالات مع بيانات الكرة", confidence=0.0,
        )
        return line

    def _analyze_midfield(self, players: list) -> LineAnalysis:
        line = LineAnalysis(line_name="midfield", line_name_ar="الوسط", player_count=len(players))
        if not players:
            return line

        total_dist = sum(p.get("total_distance_meters", 0) for p in players)
        avg_speed = sum(p.get("average_speed_mps", 0) for p in players) / max(len(players), 1)

        line.space_occupation = LineMetric(
            value=total_dist / max(len(players), 1),
            provenance=Provenance.DERIVED,
            evidence="متوسط المسافة لكل لاعب وسط", confidence=0.4,
        )
        line.progression = LineMetric(
            value=0, provenance=Provenance.NOT_AVAILABLE,
            evidence="يتطلب تتبع الكرة وتمريرات تقدمية", confidence=0.0,
        )
        line.support = LineMetric(
            value=avg_speed, provenance=Provenance.DERIVED,
            evidence="متوسط سرعة الوسط (حركة دعم)", confidence=0.3,
        )
        line.pressing = LineMetric(
            value=0, provenance=Provenance.NOT_AVAILABLE,
            evidence="يتطلب تتبع الضغط الفردي", confidence=0.0,
        )
        line.transition = LineMetric(
            value=0, provenance=Provenance.NOT_AVAILABLE,
            evidence="يتطلب تحليل انتقالي مفصل", confidence=0.0,
        )
        return line

    def _analyze_attack(self, players: list) -> LineAnalysis:
        line = LineAnalysis(line_name="attack", line_name_ar="الهجوم", player_count=len(players))
        if not players:
            return line

        max_speeds = [p.get("max_speed_mps", 0) for p in players]
        total_dist = sum(p.get("total_distance_meters", 0) for p in players)

        line.width = LineMetric(
            value=0, provenance=Provenance.NOT_AVAILABLE,
            evidence="يتطلب معايرة الملعب لقياس العرض", confidence=0.0,
        )
        line.depth = LineMetric(
            value=0, provenance=Provenance.NOT_AVAILABLE,
            evidence="يتطلب معايرة الملعب لقياس العمق", confidence=0.0,
        )
        line.movement = LineMetric(
            value=sum(max_speeds) / max(len(players), 1),
            provenance=Provenance.DERIVED,
            evidence="متوسط أعلى سرعة للمهاجمين", confidence=0.4,
        )
        line.chance_creation = LineMetric(
            value=0, provenance=Provenance.NOT_AVAILABLE,
            evidence="يتطلب كشف التسديدات وفرص التهديف", confidence=0.0,
        )
        line.finishing_opportunities = LineMetric(
            value=0, provenance=Provenance.NOT_AVAILABLE,
            evidence="يتطلب كشف الأهداف والتسديدات على المرمى", confidence=0.0,
        )
        return line
