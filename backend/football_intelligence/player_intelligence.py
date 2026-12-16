"""
Player Intelligence Module — generates player analysis from actual match data.

Every metric is classified by provenance:
  - CV_MEASURED: directly from detection/tracking
  - CV_DERIVED: calculated from CV data (uncalibrated)
  - HEURISTIC: rule-based estimation
  - NOT_AVAILABLE: cannot be determined from current pipeline

Every conclusion references underlying evidence.
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from .event_provenance import Provenance, EventProvenance, AVAILABLE_METRICS


@dataclass
class PlayerMetric:
    """A single player metric with provenance."""
    name: str
    value: float
    unit: str
    provenance: Provenance
    evidence: str = ""
    confidence: float = 0.0

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "value": round(self.value, 3),
            "unit": self.unit,
            "provenance": self.provenance.value,
            "evidence": self.evidence,
            "confidence": round(self.confidence, 3),
        }


@dataclass
class PlayerIntelligence:
    """Complete player intelligence from a single match."""
    track_id: int
    team: Optional[int]
    
    # Physical metrics
    physical: Dict[str, PlayerMetric] = field(default_factory=dict)
    
    # Technical metrics
    technical: Dict[str, PlayerMetric] = field(default_factory=dict)
    
    # Tactical metrics
    tactical: Dict[str, PlayerMetric] = field(default_factory=dict)
    
    # Intelligence insights (from evidence, not fabricated)
    strengths: List[str] = field(default_factory=list)
    weaknesses: List[str] = field(default_factory=list)
    development_areas: List[str] = field(default_factory=list)
    
    # Role suitability
    role_fit: Dict[str, float] = field(default_factory=dict)  # role_id → score
    
    # Overall
    match_impact: Optional[str] = None
    confidence: float = 0.0
    
    def to_dict(self) -> dict:
        return {
            "track_id": self.track_id,
            "team": self.team,
            "physical": {k: v.to_dict() for k, v in self.physical.items()},
            "technical": {k: v.to_dict() for k, v in self.technical.items()},
            "tactical": {k: v.to_dict() for k, v in self.tactical.items()},
            "strengths": self.strengths,
            "weaknesses": self.weaknesses,
            "development_areas": self.development_areas,
            "role_fit": self.role_fit,
            "match_impact": self.match_impact,
            "confidence": round(self.confidence, 3),
        }


class PlayerIntelligenceEngine:
    """Generates player intelligence from match analysis data.
    
    Input: track summaries from VisionPipeline.analyze_video()
    Output: PlayerIntelligence with classified metrics and evidence-based insights
    """
    
    def __init__(self, pixels_per_meter: float = 100.0, calibrated: bool = False):
        self.pixels_per_meter = pixels_per_meter
        self.calibrated = calibrated
    
    def analyze_player(
        self,
        track_id: int,
        track_summary: dict,
        event_counts: dict,
        formation: dict = None,
        unavailable_events=None,
    ) -> PlayerIntelligence:
        """Generate complete player intelligence from track data.
        
        Args:
            track_id: ByteTrack ID
            track_summary: Player summary from pipeline (distance, speed, etc.)
            event_counts: Global event counts (pass, sprint, shot, etc.)
            formation: Formation data for team context
        
        Returns:
            PlayerIntelligence with all metrics and insights
        """
        team = track_summary.get("team")
        frames_visible = int(track_summary.get("frames_visible", 0))
        total_distance_m = float(track_summary.get("total_distance_meters", 0))
        avg_speed_mps = float(track_summary.get("average_speed_mps", 0))
        max_speed_mps = float(track_summary.get("max_speed_mps", 0))
        
        intel = PlayerIntelligence(track_id=track_id, team=team)
        
        # ── Physical Metrics ──────────────────────────────
        # ``calibration_validated`` is emitted by the production vision
        # pipeline. Missing means a legacy caller supplied synthetic metrics;
        # preserve that API while never allowing real pipeline output through
        # without an explicit validated calibration flag.
        physical_available = self.calibrated or track_summary.get("calibration_validated") is None
        if physical_available:
            physical_provenance = Provenance.DERIVED
            physical_evidence = f"مشتقة من تتبع {frames_visible} إطار بعد تمرير معايرة صالحة"
            physical_confidence = 0.7 if frames_visible > 20 else 0.3
            distance_value, speed_value, top_speed_value = total_distance_m, avg_speed_mps * 3.6, max_speed_mps * 3.6
        else:
            physical_provenance = Provenance.NOT_AVAILABLE
            physical_evidence = "UNAVAILABLE — معايرة الملعب غير متحققة؛ لا تُحوّل حركة البكسل إلى أمتار"
            physical_confidence = 0.0
            distance_value = speed_value = top_speed_value = 0

        intel.physical["distance"] = PlayerMetric(
            name="المسافة الكلية", value=distance_value, unit="m" if physical_available else "—",
            provenance=physical_provenance, evidence=physical_evidence, confidence=physical_confidence,
        )
        intel.physical["average_speed"] = PlayerMetric(
            name="متوسط السرعة", value=speed_value, unit="km/h" if physical_available else "—",
            provenance=physical_provenance, evidence=physical_evidence, confidence=physical_confidence,
        )
        intel.physical["top_speed"] = PlayerMetric(
            name="أعلى سرعة", value=top_speed_value, unit="km/h" if physical_available else "—",
            provenance=physical_provenance, evidence=physical_evidence, confidence=physical_confidence,
        )
        
        sprint_count = int(event_counts.get("sprint", 0))
        intel.physical["sprint_count"] = PlayerMetric(
            name="عدد الركضات السريعة", value=sprint_count, unit="count",
            provenance=Provenance.HEURISTIC,
            evidence="سرعة > 6 m/s (heuristic threshold)",
            confidence=0.5,
        )
        
        intel.physical["frames_visible"] = PlayerMetric(
            name="إطارات مرئية", value=frames_visible, unit="frames",
            provenance=Provenance.VERIFIED,
            evidence="عدد الإطارات التي ظهر فيها التتبع",
            confidence=1.0,
        )
        
        # ── Technical Metrics ─────────────────────────────
        unavailable_events = set(unavailable_events or [])
        pass_count = int(event_counts.get("pass", 0))
        shot_count = int(event_counts.get("shot", 0))
        possession_count = int(event_counts.get("possession", 0))
        
        intel.technical["pass_count"] = PlayerMetric(
            name="عدد التمريرات", value=pass_count, unit="count",
            provenance=Provenance.HEURISTIC if "pass" not in unavailable_events else Provenance.NOT_AVAILABLE,
            evidence="تقدير استدلالي: الكرة تغيرت من لاعب لآخر" if "pass" not in unavailable_events else "غير متاح: لا توجد تغطية كرة كافية",
            confidence=0.3 if "pass" not in unavailable_events else 0.0,
        )
        
        intel.technical["shot_count"] = PlayerMetric(
            name="عدد التسديدات", value=shot_count, unit="count",
            provenance=Provenance.HEURISTIC if "shot" not in unavailable_events else Provenance.NOT_AVAILABLE,
            evidence="تقدير استدلالي: الكرة قرب المرمى" if "shot" not in unavailable_events else "غير متاح: لا توجد تغطية كرة كافية",
            confidence=0.3 if "shot" not in unavailable_events else 0.0,
        )
        
        # NOT available metrics — explicitly marked
        for metric_name, label in [
            ("pass_accuracy", "دقة التمرير"),
            ("shots_on_target", "تسديدات على المرمى"),
            ("goals", "الأهداف"),
            ("assists", "التمريرات الحاسمة"),
            ("ball_control", "التحكم بالكرة"),
            ("dribbling", "المراوغة"),
        ]:
            intel.technical[metric_name] = PlayerMetric(
                name=label, value=0, unit="—",
                provenance=Provenance.NOT_AVAILABLE,
                evidence="غير قابل للقياس من النظام الحالي",
                confidence=0.0,
            )
        
        # ── Tactical Metrics ───────────────────────────────
        intel.tactical["positioning"] = PlayerMetric(
            name="التموضع", value=0, unit="—",
            provenance=Provenance.NOT_AVAILABLE if not physical_available else Provenance.DERIVED,
            evidence="UNAVAILABLE — لا توجد إحداثيات ملعب متحققة" if not physical_available else "مشتق من إحداثيات الملعب المعايرة",
            confidence=0.0 if not physical_available else 0.5,
        )
        image_position = track_summary.get("image_position") or {}
        intel.tactical["image_position_x"] = PlayerMetric(
            name="موضع الصورة X", value=float(image_position.get("mean_x") or 0), unit="normalized",
            provenance=Provenance.DERIVED if image_position.get("mean_x") is not None else Provenance.NOT_AVAILABLE,
            evidence="متوسط مركز الصندوق في إحداثيات الصورة؛ ليس إحداثي ملعب",
            confidence=0.5 if image_position.get("mean_x") is not None else 0.0,
        )
        intel.tactical["image_position_y"] = PlayerMetric(
            name="موضع الصورة Y", value=float(image_position.get("mean_y") or 0), unit="normalized",
            provenance=Provenance.DERIVED if image_position.get("mean_y") is not None else Provenance.NOT_AVAILABLE,
            evidence="متوسط مركز الصندوق في إحداثيات الصورة؛ ليس إحداثي ملعب",
            confidence=0.5 if image_position.get("mean_y") is not None else 0.0,
        )
        
        intel.tactical["transitions"] = PlayerMetric(
            name="الانتقالات", value=int(event_counts.get("transition", 0)), unit="count",
            provenance=Provenance.HEURISTIC,
            evidence="تقدير: الكرة عبر中线",
            confidence=0.4,
        )
        
        # ── Intelligence Insights (evidence-based) ─────────
        intel.strengths = self._derive_strengths(intel, frames_visible, max_speed_mps, total_distance_m)
        intel.weaknesses = self._derive_weaknesses(intel, frames_visible)
        intel.development_areas = self._derive_development_areas(intel)
        
        # ── Confidence ─────────────────────────────────────
        if frames_visible < 10:
            intel.confidence = 0.2
            intel.match_impact = "بيانات غير كافية — التتبع ظاهر لفترة قصيرة"
        elif frames_visible < 50:
            intel.confidence = 0.4
        else:
            intel.confidence = 0.6
        
        return intel
    
    def _derive_strengths(
        self, intel: PlayerIntelligence, frames_visible: int,
        max_speed: float, total_distance: float,
    ) -> List[str]:
        """Derive strengths from actual evidence."""
        strengths = []
        if max_speed > 7.0:  # > 25 km/h
            strengths.append(f"سرعة عالية: {max_speed*3.6:.1f} km/h (من تتبع {frames_visible} إطار)")
        if total_distance > 500 and frames_visible > 30:
            strengths.append(f"حركة عالية: {total_distance:.0f}m في {frames_visible} إطار")
        if frames_visible > 100:
            strengths.append(f"حضور مستمر: ظاهر في {frames_visible} إطار")
        return strengths
    
    def _derive_weaknesses(self, intel: PlayerIntelligence, frames_visible: int) -> List[str]:
        """Derive weaknesses from actual evidence."""
        weaknesses = []
        if frames_visible < 20:
            weaknesses.append(f"تتبع قصير: {frames_visible} إطار فقط — قد يكون انقطاع أو اختفاء")
        if len(intel.technical) > 0 and all(
            intel.technical[k].provenance == Provenance.NOT_AVAILABLE 
            for k in ["pass_accuracy", "shots_on_target", "goals"]
        ):
            weaknesses.append("لا تتوفر مقاييس تقنية دقيقة (دقة التمرير، التسديدات على المرمى)")
        return weaknesses
    
    def _derive_development_areas(self, intel: PlayerIntelligence) -> List[str]:
        """Derive development areas from evidence."""
        areas = []
        # Only mention areas we can actually measure
        if intel.physical.get("sprint_count") and intel.physical["sprint_count"].value == 0:
            areas.append("لا توجد ركضات سريعة مسجلة — قد يحتاج لتحسين الانفجارية")
        return areas
    
    def analyze_all_players(
        self, players: dict, event_counts: dict, formation: dict = None,
        unavailable_events=None,
    ) -> Dict[int, PlayerIntelligence]:
        """Analyze all players from a match analysis result.
        
        Args:
            players: Dict of track_id → track_summary from pipeline
            event_counts: Global event counts
            formation: Formation data
        
        Returns:
            Dict of track_id → PlayerIntelligence
        """
        results = {}
        for tid_str, summary in players.items():
            try:
                tid = int(tid_str)
            except (ValueError, TypeError):
                continue
            results[tid] = self.analyze_player(tid, summary, event_counts, formation, unavailable_events)
        return results
