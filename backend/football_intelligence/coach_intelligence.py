"""
Coach Intelligence Module — formation, tactical changes, substitution impact.

Analyzes:
  - Starting formation (from team positions)
  - Tactical shape / playing style
  - Formation changes over time
  - Substitutions and their impact
  - Pre/post substitution metrics comparison

Substitution impact compares measurable indicators in the 10-minute window
before vs after substitution. If insufficient data: "Insufficient evidence".
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from enum import Enum
from .event_provenance import Provenance


class ImpactAssessment(str, Enum):
    POSITIVE = "Positive impact"
    NEUTRAL = "Neutral"
    NEGATIVE = "Negative impact"
    INSUFFICIENT = "Insufficient evidence"


@dataclass
class SubstitutionEvent:
    timestamp: float  # seconds
    minute: float
    player_out_track_id: Optional[int] = None
    player_in_track_id: Optional[int] = None
    detected_from: str = "heuristic"  # how we detected it

    def to_dict(self) -> dict:
        return {
            "timestamp": round(self.timestamp, 2),
            "minute": round(self.minute, 1),
            "player_out_track_id": self.player_out_track_id,
            "player_in_track_id": self.player_in_track_id,
            "detected_from": self.detected_from,
        }


@dataclass
class SubstitutionImpact:
    substitution_ref: int  # index into substitutions list
    before_metrics: Dict[str, float] = field(default_factory=dict)
    after_metrics: Dict[str, float] = field(default_factory=dict)
    impact_assessment: ImpactAssessment = ImpactAssessment.INSUFFICIENT
    supporting_metrics: Dict[str, str] = field(default_factory=dict)
    confidence: float = 0.0
    provenance: Provenance = Provenance.NOT_AVAILABLE

    def to_dict(self) -> dict:
        return {
            "substitution_ref": self.substitution_ref,
            "before_metrics": {k: round(v, 3) for k, v in self.before_metrics.items()},
            "after_metrics": {k: round(v, 3) for k, v in self.after_metrics.items()},
            "impact_assessment": self.impact_assessment.value,
            "supporting_metrics": self.supporting_metrics,
            "confidence": round(self.confidence, 3),
            "provenance": self.provenance.value,
        }


@dataclass
class CoachIntelligence:
    starting_formation: str = "NOT DETERMINED"
    tactical_shape: str = "NOT DETERMINED"
    playing_style: str = "NOT DETERMINED"
    formation_changes: List[dict] = field(default_factory=list)
    substitutions: List[SubstitutionEvent] = field(default_factory=list)
    substitution_impacts: List[SubstitutionImpact] = field(default_factory=list)
    confidence: float = 0.0
    provenance: Provenance = Provenance.NOT_AVAILABLE
    substitution_evidence: str = "UNAVAILABLE — no temporal substitution evidence supplied"

    def to_dict(self) -> dict:
        return {
            "starting_formation": self.starting_formation,
            "tactical_shape": self.tactical_shape,
            "playing_style": self.playing_style,
            "formation_changes": self.formation_changes,
            "substitutions": [s.to_dict() for s in self.substitutions],
            "substitution_impacts": [i.to_dict() for i in self.substitution_impacts],
            "confidence": round(self.confidence, 3),
            "provenance": self.provenance.value,
            "substitution_evidence": self.substitution_evidence,
        }


class CoachIntelligenceEngine:
    """Generates coach intelligence from match analysis data."""

    def analyze_coach(self, analysis_result: dict, match_timeline: list = None) -> CoachIntelligence:
        """Analyze coach decisions from match analysis.

        Args:
            analysis_result: Full result from VisionPipeline.analyze_video()
            match_timeline: Optional timeline of events

        Returns:
            CoachIntelligence with formations and substitutions
        """
        intel = CoachIntelligence()
        formation = analysis_result.get("formation", {})
        players = analysis_result.get("players", {})
        events = analysis_result.get("events", [])
        video_info = analysis_result.get("video_info", {})
        duration = video_info.get("duration", 0)

        # ── Starting Formation ─────────────────────────────
        t1_count = formation.get("team1_count", 0)
        t2_count = formation.get("team2_count", 0)
        if t1_count > 0:
            intel.starting_formation = "NOT DETERMINED — player count is not formation evidence"
            intel.tactical_shape = f"{t1_count} vs {t2_count} لاعبين"
            intel.confidence = 0.3
            intel.provenance = Provenance.HEURISTIC

        # ── Playing Style (from event distribution) ─────────
        event_counts = {}
        for ev in events:
            etype = ev.get("event_type", "")
            event_counts[etype] = event_counts.get(etype, 0) + 1

        if event_counts:
            total_events = sum(event_counts.values())
            sprint_pct = event_counts.get("sprint", 0) / max(total_events, 1) * 100
            pass_pct = event_counts.get("pass", 0) / max(total_events, 1) * 100
            pressure_pct = event_counts.get("pressure", 0) / max(total_events, 1) * 100

            style_parts = []
            if sprint_pct > 30:
                style_parts.append("سرعة عالية")
            if pass_pct > 30:
                style_parts.append("اعتماد على التمرير")
            if pressure_pct > 20:
                style_parts.append("ضغط دفاعي")
            intel.playing_style = " + ".join(style_parts) if style_parts else "نمط لعب غير محدد"

        # ── Formation Changes ───────────────────────────────
        # Detect formation changes by tracking team count over time
        # (simplified — would need per-frame team counts)
        intel.formation_changes = []  # Would require temporal formation tracking

        # ── Substitutions ───────────────────────────────────
        # Detect track appearances/disappearances as potential substitutions
        intel.substitutions = self._detect_substitutions(players, duration)

        # ── Substitution Impact ──────────────────────────────
        if intel.substitutions and events:
            for i, sub in enumerate(intel.substitutions):
                impact = self.analyze_substitution_impact(
                    events, sub.timestamp, duration, window_seconds=600,  # 10 minutes
                )
                impact.substitution_ref = i
                intel.substitution_impacts.append(impact)

        return intel

    def _estimate_formation(self, player_count: int) -> str:
        """Estimate formation string from player count."""
        if player_count >= 10:
            return "4-3-3 (estimated)"
        elif player_count >= 8:
            return "4-2-2 (estimated)"
        elif player_count >= 6:
            return f"{player_count} لاعبين (جزئي)"
        else:
            return f"{player_count} لاعبين (غير كافي)"

    def _detect_substitutions(self, players: dict, duration: float) -> List[SubstitutionEvent]:
        """Detect potential substitutions from track appearance/disappearance.

        A substitution is suspected when:
          - A track disappears and a new track appears at a similar position
          - This happens after the first 15 minutes (not early game setup)
        """
        subs = []
        if not players or duration < 900:  # Less than 15 minutes
            return subs

        # Track length alone cannot distinguish a substitution from occlusion,
        # camera cut, missed detection, or a player entering the scene.
        # Do not manufacture a timestamp or substitution event.
        return subs

    def analyze_substitution_impact(
        self,
        events: list,
        sub_timestamp: float,
        duration: float,
        window_seconds: int = 600,
    ) -> SubstitutionImpact:
        """Compare measurable indicators before vs after substitution.

        Args:
            events: List of events from the match
            sub_timestamp: When the substitution happened (seconds)
            duration: Total match duration
            window_seconds: Comparison window (default 10 minutes = 600s)

        Returns:
            SubstitutionImpact with before/after metrics and assessment
        """
        impact = SubstitutionImpact(substitution_ref=0)

        window_start = max(sub_timestamp - window_seconds, 0)
        window_end = min(sub_timestamp + window_seconds, duration)

        if window_end - sub_timestamp < 30 or sub_timestamp - window_start < 30:
            impact.impact_assessment = ImpactAssessment.INSUFFICIENT
            impact.confidence = 0.0
            impact.supporting_metrics = {"reason": "بيانات غير كافية قبل/بعد التبديل"}
            return impact

        # Count events before and after
        before_events = [e for e in events if window_start <= e.get("timestamp", 0) < sub_timestamp]
        after_events = [e for e in events if sub_timestamp <= e.get("timestamp", 0) <= window_end]

        before_counts = {}
        after_counts = {}
        for ev in before_events:
            etype = ev.get("event_type", "")
            before_counts[etype] = before_counts.get(etype, 0) + 1
        for ev in after_events:
            etype = ev.get("event_type", "")
            after_counts[etype] = after_counts.get(etype, 0) + 1

        impact.before_metrics = before_counts
        impact.after_metrics = after_counts

        # Compare key metrics
        before_total = sum(before_counts.values())
        after_total = sum(after_counts.values())
        before_sprints = before_counts.get("sprint", 0)
        after_sprints = after_counts.get("sprint", 0)
        before_pressure = before_counts.get("pressure", 0)
        after_pressure = after_counts.get("pressure", 0)

        changes = []
        if after_sprints > before_sprints:
            changes.append(f"ركضات سريعة: {before_sprints} → {after_sprints} (زيادة)")
        elif after_sprints < before_sprints:
            changes.append(f"ركضات سريعة: {before_sprints} → {after_sprints} (انخفاض)")

        if after_pressure > before_pressure:
            changes.append(f"ضغط دفاعي: {before_pressure} → {after_pressure} (زيادة)")
        elif after_pressure < before_pressure:
            changes.append(f"ضغط دفاعي: {before_pressure} → {after_pressure} (انخفاض)")

        impact.supporting_metrics = {
            "before_window": f"{window_start:.0f}s - {sub_timestamp:.0f}s",
            "after_window": f"{sub_timestamp:.0f}s - {window_end:.0f}s",
            "total_events_before": str(before_total),
            "total_events_after": str(after_total),
            "changes": "; ".join(changes) if changes else "لا تغيير ملحوظ",
        }

        # Assessment
        if before_total == 0 and after_total == 0:
            impact.impact_assessment = ImpactAssessment.INSUFFICIENT
            impact.confidence = 0.1
            impact.provenance = Provenance.NOT_AVAILABLE
        elif after_total > before_total * 1.3:
            impact.impact_assessment = ImpactAssessment.POSITIVE
            impact.confidence = 0.3
            impact.provenance = Provenance.HEURISTIC
        elif after_total < before_total * 0.7:
            impact.impact_assessment = ImpactAssessment.NEGATIVE
            impact.confidence = 0.3
            impact.provenance = Provenance.HEURISTIC
        else:
            impact.impact_assessment = ImpactAssessment.NEUTRAL
            impact.confidence = 0.2
            impact.provenance = Provenance.HEURISTIC

        return impact
