"""
AI Reconstruction Module — reconstructs important match situations and
generates counterfactual scenarios.

Purpose: EXPLANATION, not AI spectacle.

For a selected important event:
  ORIGINAL:        What happened
  DECISION:         What decision was made
  ALTERNATIVE:      What alternative action was available
  EXPECTED_EFFECT:  What the alternative could plausibly change

Counterfactuals are clearly labeled as SIMULATION / COUNTERFACTUAL.
Never presented as historical facts.
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from .event_provenance import Provenance


@dataclass
class ReconstructionScenario:
    """A single counterfactual reconstruction of a match situation."""
    label: str = "SIMULATION / COUNTERFACTUAL"
    description: str = ""
    expected_effect: str = ""
    probability_note: str = "Hypothetical — not verified"

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "description": self.description,
            "expected_effect": self.expected_effect,
            "probability_note": self.probability_note,
        }


@dataclass
class MatchSituationReconstruction:
    """Reconstruction of a specific match situation."""
    event_type: str
    timestamp: float
    frame: int
    actors: List[Dict] = field(default_factory=list)
    location: Dict = field(default_factory=dict)

    # Original situation
    original: str = ""
    decision: str = ""

    # Alternative scenarios
    alternatives: List[ReconstructionScenario] = field(default_factory=list)

    # Metadata
    confidence: float = 0.0
    provenance: Provenance = Provenance.LLM_INTERPRETATION
    evidence: str = ""

    def to_dict(self) -> dict:
        return {
            "event_type": self.event_type,
            "timestamp": round(self.timestamp, 2),
            "frame": self.frame,
            "actors": self.actors,
            "location": self.location,
            "original": self.original,
            "decision": self.decision,
            "alternatives": [a.to_dict() for a in self.alternatives],
            "confidence": round(self.confidence, 3),
            "provenance": self.provenance.value,
            "evidence": self.evidence,
            "warning": "ALL alternatives are SIMULATION / COUNTERFACTUAL — not historical facts.",
        }


class AIReconstructionEngine:
    """Generates counterfactual reconstructions for important match events.

    Only reconstructs events that are:
      1. Detected by CV (not fabricated)
      2. Classified as potentially impactful

    The reconstruction is EXPLANATORY, not predictive.
    All alternatives carry the SIMULATION / COUNTERFACTUAL label.
    """

    # Event types that are candidates for reconstruction
    RECONSTRUCTIBLE_EVENTS = {
        "shot", "pass", "transition", "pressure", "possession_change",
    }

    def __init__(self, calibrated: bool = False):
        self.calibrated = calibrated

    def identify_candidates(self, events: List[dict]) -> List[dict]:
        """Identify events that are candidates for reconstruction.
        
        Criteria:
          - Event type is in RECONSTRUCTIBLE_EVENTS
          - Event has reasonable confidence (> 0.3)
          - Event has actors
        """
        candidates = []
        for evt in events:
            etype = evt.get("event_type", "")
            conf = evt.get("confidence", 0)
            actors = evt.get("actors", [])
            if etype in self.RECONSTRUCTIBLE_EVENTS and conf > 0.3 and actors:
                candidates.append(evt)
        return candidates

    def reconstruct(self, event: dict, match_context: dict = None) -> MatchSituationReconstruction:
        """Reconstruct a single match situation with alternatives.
        
        Args:
            event: The event dict from the pipeline
            match_context: Optional context (score, time, formation)
        
        Returns:
            MatchSituationReconstruction with original + alternatives
        """
        match_context = match_context or {}
        etype = event.get("event_type", "unknown")
        timestamp = event.get("timestamp", 0.0)
        frame = event.get("frame", 0)
        actors = event.get("actors", [])
        location = event.get("location", {})

        recon = MatchSituationReconstruction(
            event_type=etype,
            timestamp=timestamp,
            frame=frame,
            actors=actors,
            location=location,
            provenance=Provenance.LLM_INTERPRETATION,
            confidence=min(event.get("confidence", 0.5), 0.7),
            evidence=f"Based on CV-detected event '{etype}' at t={timestamp:.1f}s "
                     f"with {len(actors)} actor(s). Reconstruction is hypothetical.",
        )

        # Build original description from event data
        recon.original = self._describe_original(event, match_context)
        recon.decision = self._describe_decision(event, match_context)

        # Generate alternatives based on event type
        recon.alternatives = self._generate_alternatives(event, match_context)

        return recon

    def reconstruct_multiple(
        self,
        events: List[dict],
        match_context: dict = None,
        max_reconstructions: int = 5,
    ) -> List[MatchSituationReconstruction]:
        """Reconstruct multiple events, limited to the most significant.
        
        Args:
            events: All events from the match
            match_context: Optional context
            max_reconstructions: Maximum number of reconstructions
        
        Returns:
            List of reconstructions, sorted by confidence
        """
        candidates = self.identify_candidates(events)
        # Sort by confidence descending
        candidates.sort(key=lambda e: e.get("confidence", 0), reverse=True)
        selected = candidates[:max_reconstructions]

        reconstructions = []
        for evt in selected:
            recon = self.reconstruct(evt, match_context)
            reconstructions.append(recon)

        return reconstructions

    def _describe_original(self, event: dict, context: dict) -> str:
        """Describe what happened in the original situation."""
        etype = event.get("event_type", "unknown")
        ts = event.get("timestamp", 0)
        actors = event.get("actors", [])
        actor_str = ", ".join(f"track #{a.get('track_id', '?')}" for a in actors) if actors else "unknown actors"

        descriptions = {
            "shot": f"At t={ts:.1f}s, {actor_str} attempted a shot. "
                    f"Ball trajectory and outcome were not verified by CV.",
            "pass": f"At t={ts:.1f}s, {actor_str} were involved in a pass event. "
                    f"Pass success/failure was not verified.",
            "transition": f"At t={ts:.1f}s, a transition event was detected involving {actor_str}. "
                          f"Direction and speed of transition from tracking data.",
            "pressure": f"At t={ts:.1f}s, pressure was detected on {actor_str}. "
                        f"Pressure intensity from proximity of tracks.",
            "possession_change": f"At t={ts:.1f}s, possession changed involving {actor_str}. "
                                  f"Detected from ball-track proximity heuristic.",
        }
        return descriptions.get(etype, f"At t={ts:.1f}s, a {etype} event occurred involving {actor_str}.")

    def _describe_decision(self, event: dict, context: dict) -> str:
        """Describe the decision that was made."""
        etype = event.get("event_type", "unknown")
        decisions = {
            "shot": "The player decided to shoot toward goal.",
            "pass": "The player decided to pass to a teammate.",
            "transition": "The team transitioned from one phase of play to another.",
            "pressure": "The pressing player committed to applying pressure.",
            "possession_change": "The team regained or lost possession.",
        }
        return decisions.get(etype, "A tactical decision was made during play.")

    def _generate_alternatives(self, event: dict, context: dict) -> List[ReconstructionScenario]:
        """Generate alternative scenarios for the event.
        
        These are HYPOTHETICAL and clearly labeled.
        """
        etype = event.get("event_type", "unknown")
        actors = event.get("actors", [])
        ts = event.get("timestamp", 0)

        alternatives = []

        if etype == "shot":
            alternatives.append(ReconstructionScenario(
                description=f"Instead of shooting, the player could have passed to a "
                           f"better-positioned teammate (if one was visible in tracking data).",
                expected_effect="Potential for higher-quality shot opportunity, but "
                               "pass execution risk exists.",
                probability_note="Hypothetical — depends on teammate positions at t={:.1f}s".format(ts),
            ))
            alternatives.append(ReconstructionScenario(
                description="Instead of shooting, the player could have retained possession "
                           "and reset the attack.",
                expected_effect="Lower immediate threat but maintained possession control.",
                probability_note="Hypothetical — no outcome data for this alternative.",
            ))

        elif etype == "pass":
            alternatives.append(ReconstructionScenario(
                description="Instead of the detected pass, a forward penetrating pass "
                           "could have been attempted.",
                expected_effect="Higher progression risk/reward — could create chance or lose possession.",
                probability_note="Hypothetical — forward passing lanes not verified.",
            ))
            alternatives.append(ReconstructionScenario(
                description="Instead of passing, the player could have dribbled to draw defenders.",
                expected_effect="Potential to create space, but dribble success not measurable from CV.",
                probability_note="Hypothetical — dribbling outcome unknown.",
            ))

        elif etype == "transition":
            alternatives.append(ReconstructionScenario(
                description="A slower, more controlled transition could have been attempted.",
                expected_effect="Lower risk of counter-attack but slower offensive setup.",
                probability_note="Hypothetical — transition speed tradeoff.",
            ))

        elif etype == "pressure":
            alternatives.append(ReconstructionScenario(
                description="Instead of committing to pressure, the player could have held "
                           "defensive shape.",
                expected_effect="Reduced pressing intensity but maintained defensive structure.",
                probability_note="Hypothetical — pressing effectiveness not measured.",
            ))

        else:
            alternatives.append(ReconstructionScenario(
                description="Alternative tactical decision could have been made at this moment.",
                expected_effect="Impact unknown — requires detailed tactical analysis.",
                probability_note="Hypothetical — generic alternative.",
            ))

        return alternatives


    def reconstruct_from_verified_timeline(self, reconstruction_card: dict) -> dict:
        """Wrap an analyst reconstruction card. Never fakes a 3D rebuild.

        Input must already be a clear case from goals + substitutions + score.
        """
        card = reconstruction_card or {}
        if not card:
            return {
                "status": "insufficient",
                "visual_3d": False,
                "warning": "ALL alternatives are SIMULATION / COUNTERFACTUAL — not historical facts.",
            }
        return {
            "status": "ok",
            "event_type": card.get("kind") or "timeline",
            "original": card.get("original_en") or card.get("original_ar") or "",
            "decision": card.get("alternative_en") or card.get("alternative_ar") or "",
            "alternatives": [
                ReconstructionScenario(
                    description=card.get("alternative_en") or card.get("alternative_ar") or "",
                    expected_effect="Reading of the match could change. Outcome is not recorded.",
                    probability_note="Hypothetical — not a second recorded match.",
                ).to_dict()
            ],
            "confidence": 0.45,
            "provenance": Provenance.LLM_INTERPRETATION.value,
            "evidence": card.get("evidence") or {},
            "visual_3d": False,
            "warning": "ALL alternatives are SIMULATION / COUNTERFACTUAL — not historical facts.",
        }
