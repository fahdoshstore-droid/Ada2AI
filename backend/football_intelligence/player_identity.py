"""
Player Identity Framework — bridges track_id to real player_id.

Architecture:
  PLAYER RECORD (real-world person)
       ↕
  PLAYER IDENTITY (confirmed/unconfirmed mapping)
       ↕
  TRACKS (CV blob IDs from ByteTrack)

track_id is NOT player_id.
ByteTrack IDs are blob IDs, not real players.

Identity mechanisms (in order of reliability):
  1. Jersey OCR (most reliable but requires clear jersey numbers)
  2. Roster-assisted (match roster → jersey numbers → track association)
  3. Visual re-identification (appearance-based, less reliable)
  4. Manual confirmation (AI candidate → human confirms)

If fully automatic identity is not reliable:
  AI candidate → human confirmation

Never fabricate identity. Unconfirmed tracks get player_id=None.
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from enum import Enum
from .event_provenance import Provenance


class IdentityStatus(str, Enum):
    CONFIRMED = "confirmed"           # Human-confirmed or OCR-verified
    CANDIDATE = "candidate"           # AI suggested, awaiting confirmation
    UNCONFIRMED = "unconfirmed"       # No identity suggestion
    NOT_APPLICABLE = "not_applicable"  # Track too short for identity


@dataclass
class PlayerIdentityCandidate:
    """A suggested identity for a track.
    
    AI generates this candidate; a human must confirm it.
    """
    track_id: int
    suggested_player_id: Optional[int] = None
    suggested_jersey_number: Optional[int] = None
    suggested_name: Optional[str] = None
    confidence: float = 0.0
    method: str = "none"  # "ocr", "roster", "visual_reid", "manual"
    status: IdentityStatus = IdentityStatus.UNCONFIRMED
    evidence: str = ""

    def to_dict(self) -> dict:
        return {
            "track_id": self.track_id,
            "suggested_player_id": self.suggested_player_id,
            "suggested_jersey_number": self.suggested_jersey_number,
            "suggested_name": self.suggested_name,
            "confidence": round(self.confidence, 3),
            "method": self.method,
            "status": self.status.value,
            "evidence": self.evidence,
        }


@dataclass
class MatchRoster:
    """Roster for a match — maps jersey numbers to player records.
    
    This is the ground truth roster provided before the match.
    Used for roster-assisted identity.
    """
    team_id: int
    players: Dict[int, dict] = field(default_factory=dict)  # jersey_number → {player_id, name, position}

    def add_player(self, jersey_number: int, player_id: int, name: str = "", position: str = ""):
        """Add a player to the roster."""
        self.players[jersey_number] = {
            "player_id": player_id,
            "name": name,
            "position": position,
        }

    def lookup_jersey(self, jersey_number: int) -> Optional[dict]:
        """Look up a player by jersey number."""
        return self.players.get(jersey_number)

    def to_dict(self) -> dict:
        return {
            "team_id": self.team_id,
            "players": {str(k): v for k, v in self.players.items()},
        }


class PlayerIdentityEngine:
    """Manages player identity from track_id to real player_id.

    The engine NEVER fabricates identity. It can only suggest candidates
    based on available evidence. Final confirmation requires human input.

    Workflow:
      1. AI generates candidates (from OCR, roster, or visual reid)
      2. Human reviews and confirms/rejects
      3. Confirmed mappings are persisted
      4. Unconfirmed tracks keep player_id=None
    """

    def __init__(self):
        self.candidates: Dict[int, PlayerIdentityCandidate] = {}
        self.rosters: Dict[int, MatchRoster] = {}  # team_id → roster
        self.confirmed_mappings: Dict[int, int] = {}  # track_id → player_id

    def set_roster(self, team_id: int, roster: MatchRoster):
        """Set the roster for a team."""
        self.rosters[team_id] = roster

    def suggest_from_roster(
        self,
        track_id: int,
        team_id: int,
        jersey_number: Optional[int] = None,
        track_summary: dict = None,
    ) -> PlayerIdentityCandidate:
        """Suggest player identity from roster.
        
        Args:
            track_id: The CV track ID
            team_id: Team ID
            jersey_number: Jersey number if detected (from OCR)
            track_summary: Track data for additional evidence
        
        Returns:
            PlayerIdentityCandidate with suggested identity or unconfirmed
        """
        track_summary = track_summary or {}

        # If we have a jersey number and a roster, try to match
        if jersey_number is not None and team_id in self.rosters:
            roster = self.rosters[team_id]
            player_info = roster.lookup_jersey(jersey_number)
            if player_info:
                candidate = PlayerIdentityCandidate(
                    track_id=track_id,
                    suggested_player_id=player_info["player_id"],
                    suggested_jersey_number=jersey_number,
                    suggested_name=player_info.get("name"),
                    confidence=0.8,  # High confidence if jersey OCR is reliable
                    method="roster+ocr",
                    status=IdentityStatus.CANDIDATE,  # Still needs human confirmation
                    evidence=f"Jersey #{jersey_number} matched to roster: {player_info.get('name', 'unknown')}. "
                             f"Awaiting human confirmation.",
                )
                self.candidates[track_id] = candidate
                return candidate

        # No jersey number or no roster — unconfirmed
        frames_visible = track_summary.get("frames_visible", 0)
        if frames_visible < 10:
            status = IdentityStatus.NOT_APPLICABLE
            evidence = f"Track too short ({frames_visible} frames) for identity assignment."
        else:
            status = IdentityStatus.UNCONFIRMED
            evidence = (
                f"No jersey OCR or roster match available. "
                f"Track has {frames_visible} frames. "
                f"player_id remains NULL. "
                f"Identity requires manual confirmation or jersey OCR."
            )

        candidate = PlayerIdentityCandidate(
            track_id=track_id,
            confidence=0.0,
            method="none",
            status=status,
            evidence=evidence,
        )
        self.candidates[track_id] = candidate
        return candidate

    def suggest_all(
        self,
        players: Dict[str, dict],
        team_id: int = None,
    ) -> Dict[int, PlayerIdentityCandidate]:
        """Generate identity candidates for all tracks.
        
        Args:
            players: Player summaries from pipeline (track_id → summary)
            team_id: Optional team ID for roster lookup
        
        Returns:
            Dict of track_id → PlayerIdentityCandidate
        """
        results = {}
        for track_id_str, summary in players.items():
            try:
                track_id = int(track_id_str)
            except (ValueError, TypeError):
                continue

            team = summary.get("team", team_id)
            candidate = self.suggest_from_roster(
                track_id=track_id,
                team_id=team,
                track_summary=summary,
            )
            results[track_id] = candidate

        return results

    def confirm_identity(self, track_id: int, player_id: int):
        """Human confirms a track_id → player_id mapping.
        
        Only call this after human review.
        """
        self.confirmed_mappings[track_id] = player_id
        if track_id in self.candidates:
            self.candidates[track_id].status = IdentityStatus.CONFIRMED
            self.candidates[track_id].suggested_player_id = player_id
            self.candidates[track_id].confidence = 1.0
            self.candidates[track_id].evidence += " — HUMAN CONFIRMED."

    def reject_identity(self, track_id: int):
        """Human rejects an AI identity suggestion."""
        if track_id in self.candidates:
            self.candidates[track_id].status = IdentityStatus.UNCONFIRMED
            self.candidates[track_id].suggested_player_id = None
            self.candidates[track_id].evidence += " — Human rejected AI suggestion."

    def get_player_id(self, track_id: int) -> Optional[int]:
        """Get confirmed player_id for a track.
        
        Returns None if identity is not confirmed.
        NEVER returns an unconfirmed suggestion.
        """
        return self.confirmed_mappings.get(track_id)

    def get_identity_report(self) -> dict:
        """Generate a summary of identity status across all tracks."""
        total = len(self.candidates)
        confirmed = sum(1 for c in self.candidates.values() if c.status == IdentityStatus.CONFIRMED)
        candidates = sum(1 for c in self.candidates.values() if c.status == IdentityStatus.CANDIDATE)
        unconfirmed = sum(1 for c in self.candidates.values() if c.status == IdentityStatus.UNCONFIRMED)
        not_applicable = sum(1 for c in self.candidates.values() if c.status == IdentityStatus.NOT_APPLICABLE)

        return {
            "total_tracks": total,
            "confirmed": confirmed,
            "candidates_awaiting_confirmation": candidates,
            "unconfirmed": unconfirmed,
            "not_applicable": not_applicable,
            "identity_confidence": confirmed / max(total, 1),
            "rosters_loaded": len(self.rosters),
            "note": (
                f"{confirmed}/{total} tracks have confirmed player identity. "
                f"{candidates} have AI candidates awaiting human confirmation. "
                f"{unconfirmed} have no identity suggestion. "
                f"player_id is NULL for all unconfirmed tracks."
            ),
            "provenance": Provenance.DERIVED.value if confirmed > 0 else Provenance.NOT_AVAILABLE.value,
        }
