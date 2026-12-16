"""Ball possession: who (player + team) controls the ball at each moment.

Rule (heuristic, documented):
  * A player *controls* the ball when they are the nearest eligible player
    to it, within ``control_radius``, for ``confirm_frames`` consecutive
    observed frames. "Eligible" excludes referees/goalkeepers flagged as
    ``role == "other"`` by the team classifier; players whose team is
    unknown are eligible but carry ``team=None``.
  * While nobody is within the radius the ball is ``loose`` and the last
    controller is remembered (``last_track_id`` / ``last_team``).
  * A frame without a ball observation is ``unknown`` — never filled in.

Distances are metres on the pitch when a validated calibration exists
(``space="pitch"``), otherwise normalised image units (``space="image"``,
coarser and perspective-distorted; reported as such).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

CONTROLLED = "controlled"
LOOSE = "loose"
UNKNOWN = "unknown"

DEFAULT_RADIUS = {"pitch": 1.5, "image": 0.03}


@dataclass
class PlayerObs:
    track_id: int
    team: Optional[int]
    xy: Tuple[float, float]           # pitch metres or normalised image
    role: str = "team"


@dataclass
class PossessionState:
    frame: int
    timestamp: float
    status: str
    track_id: Optional[int] = None    # current controller (controlled only)
    team: Optional[int] = None
    last_track_id: Optional[int] = None
    last_team: Optional[int] = None
    ball_xy: Optional[Tuple[float, float]] = None


@dataclass
class PossessionSpell:
    """A continuous period of control by one player."""
    track_id: int
    team: Optional[int]
    start_frame: int
    start_ts: float
    end_frame: int
    end_ts: float
    start_ball: Tuple[float, float]
    end_ball: Tuple[float, float]

    @property
    def duration(self) -> float:
        return max(0.0, self.end_ts - self.start_ts)

    def to_dict(self) -> dict:
        return {
            "track_id": self.track_id,
            "team": self.team,
            "start_frame": self.start_frame,
            "end_frame": self.end_frame,
            "start_timestamp": round(self.start_ts, 3),
            "end_timestamp": round(self.end_ts, 3),
            "duration": round(self.duration, 3),
        }


class PossessionTracker:
    def __init__(self, space: str = "image", control_radius: Optional[float] = None,
                 confirm_frames: int = 2):
        if space not in DEFAULT_RADIUS:
            raise ValueError(f"unknown space {space}")
        self.space = space
        self.control_radius = control_radius if control_radius is not None else DEFAULT_RADIUS[space]
        self.confirm_frames = max(1, confirm_frames)
        self.reset()

    def reset(self):
        self.spells: List[PossessionSpell] = []
        self.states: List[PossessionState] = []
        self._current: Optional[PossessionSpell] = None
        self._candidate: Optional[int] = None
        self._candidate_count = 0
        self._last_tid: Optional[int] = None
        self._last_team: Optional[int] = None

    # ── per frame ──────────────────────────────────────────────
    def update(self, frame: int, timestamp: float, ball_xy: Optional[Tuple[float, float]],
               players: Sequence[PlayerObs]) -> Tuple[PossessionState, Optional[PossessionSpell]]:
        """Advance one frame. Returns (state, spell_just_closed_or_None)."""
        closed = None
        if ball_xy is None:
            # No evidence: keep the spell open (short detector gaps are
            # common) but report the frame as unknown.
            state = PossessionState(frame, timestamp, UNKNOWN,
                                    last_track_id=self._last_tid, last_team=self._last_team)
            self.states.append(state)
            return state, None

        eligible = [p for p in players if p.role != "other"]
        nearest, dist = None, math.inf
        for p in eligible:
            d = math.hypot(p.xy[0] - ball_xy[0], p.xy[1] - ball_xy[1])
            if d < dist:
                nearest, dist = p, d

        if nearest is not None and dist <= self.control_radius:
            if self._current is not None and nearest.track_id == self._current.track_id:
                self._extend(frame, timestamp, ball_xy)
                self._candidate, self._candidate_count = None, 0
            else:
                if self._candidate == nearest.track_id:
                    self._candidate_count += 1
                else:
                    self._candidate, self._candidate_count = nearest.track_id, 1
                if self._candidate_count >= self.confirm_frames:
                    closed = self._close()
                    self._current = PossessionSpell(
                        nearest.track_id, nearest.team, frame, timestamp,
                        frame, timestamp, tuple(ball_xy), tuple(ball_xy))
                    self._last_tid, self._last_team = nearest.track_id, nearest.team
                    self._candidate, self._candidate_count = None, 0
                elif self._current is not None:
                    # Still the old controller's spell until confirmed; the
                    # ball is contested.
                    pass
        else:
            closed = self._close()
            self._candidate, self._candidate_count = None, 0

        if self._current is not None:
            state = PossessionState(frame, timestamp, CONTROLLED, self._current.track_id,
                                    self._current.team, self._last_tid, self._last_team, tuple(ball_xy))
        else:
            state = PossessionState(frame, timestamp, LOOSE, None, None,
                                    self._last_tid, self._last_team, tuple(ball_xy))
        self.states.append(state)
        return state, closed

    def _extend(self, frame, ts, ball_xy):
        self._current.end_frame, self._current.end_ts = frame, ts
        self._current.end_ball = tuple(ball_xy)

    def _close(self) -> Optional[PossessionSpell]:
        spell, self._current = self._current, None
        if spell is not None:
            self.spells.append(spell)
        return spell

    def finish(self) -> Optional[PossessionSpell]:
        return self._close()

    # ── queries ────────────────────────────────────────────────
    def holder_at(self, frame: int) -> Optional[PossessionState]:
        lo, hi = 0, len(self.states) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            f = self.states[mid].frame
            if f == frame:
                return self.states[mid]
            if f < frame:
                lo = mid + 1
            else:
                hi = mid - 1
        return None

    def summary(self) -> dict:
        team_time: Dict[str, float] = {"1": 0.0, "2": 0.0, "unknown_team": 0.0}
        for s in self.spells:
            key = str(s.team) if s.team in (1, 2) else "unknown_team"
            team_time[key] += s.duration
        controlled = team_time["1"] + team_time["2"]
        counts = {CONTROLLED: 0, LOOSE: 0, UNKNOWN: 0}
        for st in self.states:
            counts[st.status] += 1
        return {
            "method": "nearest_eligible_player_within_radius",
            "provenance": "heuristic",
            "space": self.space,
            "control_radius": self.control_radius,
            "control_radius_unit": "m" if self.space == "pitch" else "normalised_image",
            "confirm_frames": self.confirm_frames,
            "frames": counts,
            "team_control_seconds": {k: round(v, 2) for k, v in team_time.items()},
            "team_share": {
                "1": round(team_time["1"] / controlled, 3) if controlled else None,
                "2": round(team_time["2"] / controlled, 3) if controlled else None,
            },
            "spells": [s.to_dict() for s in self.spells],
        }
