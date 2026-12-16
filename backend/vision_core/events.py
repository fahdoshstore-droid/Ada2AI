"""
EventExtractor — Semantic football event intelligence

Transforms raw vision data into semantic events, built on ball possession:
  - possession  : a spell of one player controlling the ball (player + team)
  - pass        : control moves from player A to player B with ball travel;
                  outcome "successful" (same team), "failed" (opponent
                  received it) or "unknown" (a team is unknown)
  - dispossession: control moves to an opponent without the ball travelling
  - pressure    : opponents (never team-mates/referee) close to the holder
  - shot        : ball travelling fast towards a goal mouth   [pitch only]
  - transition  : ball crosses the halfway line                [pitch only]
  - sprint      : sustained high speed from pitch velocities   [pitch only]

All rules are deterministic heuristics (provenance "heuristic"). Events that
need real pitch geometry are NOT produced without a validated calibration
(see ``get_ball_evidence``) instead of being guessed in image space.

Locations: ``location`` is normalised 0-1 (canonical pitch when calibrated,
image otherwise; ``metadata.coordinate_space`` says which). Metres are in
``metadata.pitch_m`` (canonical) and ``metadata.team_frame_m``.
"""

import math
from typing import Callable, List, Dict, Optional, Tuple
from dataclasses import dataclass, field

from .config import VisionConfig, COCOClasses
from .pitch import GOAL_HALF_WIDTH, MatchOrientation, PitchGeometry
from .possession import CONTROLLED, PlayerObs, PossessionTracker

Projector = Callable[[float, float], Optional[Tuple[float, float]]]

# ── thresholds ──
MAX_PASS_GAP_S = 5.0
MIN_PASS_TRAVEL = {"pitch": 3.0, "image": 0.03}
PRESSURE_RADIUS = {"pitch": 5.0, "image": 0.06}
PRESSURE_RELEASE_S = 1.0
MIN_POSSESSION_S = 0.5
SHOT_MIN_SPEED_MPS = 12.0
SHOT_MAX_DISTANCE_M = 35.0
SHOT_GOAL_MARGIN_M = 2.0
SHOT_ATTRIBUTION_S = 1.5
SHOT_DEBOUNCE_S = 2.0
TRANSITION_HYSTERESIS_M = 2.0
SPRINT_SPEED_MPS = 7.0
SPRINT_MIN_DURATION_S = 1.0


@dataclass
class SemanticEvent:
    """A single semantic football event."""
    event_type: str
    timestamp: float          # seconds
    frame: int
    confidence: float         # 0-1 confidence in event detection
    actors: list              # [{track_id, role, team}]
    location: dict            # {x, y} normalized 0-1
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "event_type": self.event_type,
            "timestamp": round(self.timestamp, 3),
            "frame": self.frame,
            "confidence": round(self.confidence, 3),
            "actors": self.actors,
            "location": {k: round(v, 3) for k, v in self.location.items()},
            "metadata": self.metadata,
        }


class EventExtractor:
    """Extracts semantic events from per-frame detections + track teams."""

    def __init__(self, config: VisionConfig):
        self.config = config
        self.geometry: Optional[PitchGeometry] = None
        self.orientation: Optional[MatchOrientation] = None
        self.space = "image"
        self.events: List[SemanticEvent] = []
        self.possession = PossessionTracker(space=self.space)
        self._ball_observations: List[dict] = []
        self.ball_sources: Dict[int, str] = {}   # frame -> ball source (set by the pipeline)
        self.reset()

    # ── setup ──────────────────────────────────────────────────
    def configure(self, geometry: Optional[PitchGeometry] = None,
                  orientation: Optional[MatchOrientation] = None) -> None:
        """Switch to pitch-metre mode (call after a validated calibration)."""
        self.geometry = geometry
        self.orientation = orientation
        self.space = "pitch" if geometry is not None else "image"
        self.reset()

    def reset(self):
        """Reset event extraction state (keeps the configured space)."""
        self.events.clear()
        self.possession = PossessionTracker(space=self.space)
        self._prev_ball_img: Optional[dict] = None
        self._last_closed = None
        self._pressure_spell_key = None
        self._pressure_active = False
        self._pressure_last_ts = None
        self._ball_hist: List[Tuple[float, float, float]] = []
        self._last_shot_ts = -math.inf
        self._ball_side: Optional[int] = None
        self._frame_height = 1080
        self._frames_seen = 0
        self._ball_frames = 0
        self._ball_confidences: List[float] = []
        self._current_ball_gap = 0
        self._max_ball_gap = 0
        self._ball_gap_count = 0
        self._association_count = 0
        self._ball_observations.clear()

    # ── helpers ────────────────────────────────────────────────
    def _norm_location(self, xy: Tuple[float, float]) -> dict:
        if self.space == "pitch":
            return {"x": xy[0] / self.geometry.length, "y": xy[1] / self.geometry.width}
        return {"x": xy[0], "y": xy[1]}

    def _metres(self, xy, team: Optional[int], ts: float) -> dict:
        if self.space != "pitch":
            return {"coordinate_space": "normalized_image"}
        out = {"coordinate_space": "pitch_canonical",
               "pitch_m": {"x": round(xy[0], 2), "y": round(xy[1], 2)}}
        if self.orientation is not None and team in (1, 2):
            tf = self.orientation.to_team_frame(team, self.orientation.period_of(ts), xy[0], xy[1])
            if tf is not None:
                out["team_frame_m"] = {"team": team, "x": round(tf[0], 2), "y": round(tf[1], 2)}
        return out

    @staticmethod
    def _team_role(tracks: dict, tid: int) -> Tuple[Optional[int], str]:
        track = tracks.get(tid) if tracks else None
        if track is None:
            return None, "team"
        return getattr(track, "team", None), getattr(track, "role", "team") or "team"

    # ── main entry ─────────────────────────────────────────────
    def process_frame(
        self,
        frame_number: int,
        timestamp: float,
        detections: list,
        tracks: dict,
        frame_width: int = 1920,
        frame_height: int = 1080,
        projector: Optional[Projector] = None,
    ):
        """Process one frame.

        Args:
            detections: Detection objects of this frame (persons + ball)
            tracks: Dict[int, TrackState]; supplies ``team`` / ``role``
            projector: image pixel -> canonical metres for THIS frame (pitch
                mode). Returning None means "not projectable" for that point.
        """
        self._frame_height = frame_height
        self._frames_seen += 1
        ball_dets = [d for d in detections if d.is_ball]
        person_dets = [d for d in detections if d.is_person and d.track_id >= 0]

        # ── ball observation (image) ──
        ball_det = None
        if ball_dets:
            if self._prev_ball_img is not None:
                ball_det = min(ball_dets, key=lambda d: (d.center[0] / frame_width - self._prev_ball_img["x"]) ** 2
                               + (d.center[1] / frame_height - self._prev_ball_img["y"]) ** 2)
            else:
                ball_det = max(ball_dets, key=lambda d: d.confidence)
            self._ball_observations.append({
                "frame": frame_number,
                "timestamp": round(timestamp, 3),
                "bbox": [round(float(v), 3) for v in ball_det.bbox],
                "center": [round(float(v), 3) for v in ball_det.center],
                "confidence": round(float(ball_det.confidence), 4),
                "class_id": ball_det.class_id,
                "source": self.ball_sources.get(frame_number, "detected_full_frame"),
                "provenance": ("INTERPOLATED between two detections of one ball track; not observed"
                               if self.ball_sources.get(frame_number) == "interpolated" else
                               "VERIFIED detector observation; not validated event evidence"),
            })
            self._ball_frames += 1
            self._ball_confidences.append(ball_det.confidence)
            self._current_ball_gap = 0
            self._prev_ball_img = {"x": ball_det.center[0] / frame_width,
                                   "y": ball_det.center[1] / frame_height}
        else:
            self._current_ball_gap += 1
            self._max_ball_gap = max(self._max_ball_gap, self._current_ball_gap)
            if self._current_ball_gap == 1:
                self._ball_gap_count += 1
            self._prev_ball_img = None

        # ── working-space positions ──
        def place(x_px: float, y_px: float) -> Optional[Tuple[float, float]]:
            if self.space == "pitch":
                return projector(x_px, y_px) if projector is not None else None
            return (x_px / frame_width, y_px / max(frame_height, 1))

        players: List[PlayerObs] = []
        for det in person_dets:
            x1, _, x2, y2 = det.bbox
            xy = place((x1 + x2) / 2.0, y2)  # foot point
            if xy is None:
                continue
            team, role = self._team_role(tracks, det.track_id)
            players.append(PlayerObs(det.track_id, team, xy, role))

        ball_xy = None
        if ball_det is not None:
            bx1, _, bx2, by2 = ball_det.bbox
            ball_xy = place((bx1 + bx2) / 2.0, by2)  # ground contact

        state, closed = self.possession.update(frame_number, timestamp, ball_xy, players)
        if state.status == CONTROLLED:
            self._association_count += 1
        if closed is not None:
            self._on_spell_closed(closed)
        current = self.possession._current
        if current is not None and current.start_frame == frame_number:
            self._on_spell_started(current)

        if state.status == CONTROLLED:
            self._detect_pressure(frame_number, timestamp, state, players)
        if self.space == "pitch" and ball_xy is not None:
            self._detect_shot(frame_number, timestamp, ball_xy, state)
            self._detect_transition(frame_number, timestamp, ball_xy, state)

    # ── possession / pass ──────────────────────────────────────
    def _on_spell_closed(self, spell):
        if spell.duration >= MIN_POSSESSION_S:
            self.events.append(SemanticEvent(
                event_type="possession",
                timestamp=spell.start_ts,
                frame=spell.start_frame,
                confidence=0.75,
                actors=[{"track_id": spell.track_id, "role": "holder", "team": spell.team}],
                location=self._norm_location(spell.start_ball),
                metadata={"duration": round(spell.duration, 2), "team": spell.team,
                          "provenance": "heuristic",
                          **self._metres(spell.start_ball, spell.team, spell.start_ts)},
            ))
        self._last_closed = spell

    def _on_spell_started(self, new):
        prev = self._last_closed
        if prev is None or prev.track_id == new.track_id:
            return
        gap = new.start_ts - prev.end_ts
        if gap > MAX_PASS_GAP_S:
            return
        travel = math.hypot(new.start_ball[0] - prev.end_ball[0], new.start_ball[1] - prev.end_ball[1])
        if prev.team in (1, 2) and new.team in (1, 2):
            same_team = prev.team == new.team
        else:
            same_team = None
        actors = [
            {"track_id": prev.track_id, "role": "passer", "team": prev.team},
            {"track_id": new.track_id, "role": "receiver", "team": new.team},
        ]
        base = {"passer_team": prev.team, "receiver_team": new.team,
                "duration": round(max(gap, 0.0), 2), "provenance": "heuristic",
                "distance": round(travel, 3),
                "distance_unit": "m" if self.space == "pitch" else "normalized_image",
                **self._metres(prev.end_ball, prev.team, prev.end_ts)}
        if travel >= MIN_PASS_TRAVEL[self.space]:
            outcome = "unknown" if same_team is None else ("successful" if same_team else "failed")
            if outcome == "failed":
                actors[1]["role"] = "interceptor"
            self.events.append(SemanticEvent(
                event_type="pass", timestamp=prev.end_ts, frame=prev.end_frame,
                confidence=0.6 if outcome != "unknown" else 0.4,
                actors=actors, location=self._norm_location(prev.end_ball),
                metadata={**base, "outcome": outcome,
                          "ball_distance": round(travel, 4)},
            ))
        elif same_team is False:
            actors[0]["role"] = "dispossessed"
            actors[1]["role"] = "won_ball"
            self.events.append(SemanticEvent(
                event_type="dispossession", timestamp=new.start_ts, frame=new.start_frame,
                confidence=0.5, actors=actors, location=self._norm_location(new.start_ball),
                metadata=base,
            ))

    # ── pressure (opponents only) ──────────────────────────────
    def _detect_pressure(self, frame, ts, state, players):
        holder = next((p for p in players if p.track_id == state.track_id), None)
        spell_key = (state.track_id, self.possession._current.start_frame if self.possession._current else None)
        if spell_key != self._pressure_spell_key:
            self._pressure_spell_key = spell_key
            self._pressure_active = False
            self._pressure_last_ts = None
        if holder is None or holder.team not in (1, 2):
            return  # unknown team -> cannot tell opponents from team-mates
        radius = PRESSURE_RADIUS[self.space]
        pressers = []
        for p in players:
            if p.track_id == holder.track_id or p.role == "other" or p.team not in (1, 2):
                continue
            if p.team == holder.team:
                continue
            d = math.hypot(p.xy[0] - holder.xy[0], p.xy[1] - holder.xy[1])
            if d <= radius:
                pressers.append((p, d))
        if pressers:
            if not self._pressure_active:
                pressers.sort(key=lambda t: t[1])
                self.events.append(SemanticEvent(
                    event_type="pressure", timestamp=ts, frame=frame, confidence=0.6,
                    actors=[{"track_id": holder.track_id, "role": "under_pressure", "team": holder.team}]
                    + [{"track_id": p.track_id, "role": "presser", "team": p.team} for p, _ in pressers],
                    location=self._norm_location(holder.xy),
                    metadata={"nearby_count": len(pressers), "pressing_team": pressers[0][0].team,
                              "nearest_distance": round(pressers[0][1], 3),
                              "distance_unit": "m" if self.space == "pitch" else "normalized_image",
                              "provenance": "heuristic",
                              **self._metres(holder.xy, holder.team, ts)},
                ))
            self._pressure_active = True
            self._pressure_last_ts = ts
        elif self._pressure_active and self._pressure_last_ts is not None \
                and ts - self._pressure_last_ts >= PRESSURE_RELEASE_S:
            self._pressure_active = False

    # ── shot (pitch only) ──────────────────────────────────────
    def _ball_velocity(self, ts, xy) -> Optional[Tuple[float, float]]:
        self._ball_hist.append((ts, xy[0], xy[1]))
        self._ball_hist = [h for h in self._ball_hist if ts - h[0] <= 0.5]
        ref = next((h for h in self._ball_hist if 0.08 <= ts - h[0] <= 0.4), None)
        if ref is None:
            return None
        dt = ts - ref[0]
        return ((xy[0] - ref[1]) / dt, (xy[1] - ref[2]) / dt)

    def _detect_shot(self, frame, ts, ball_xy, state):
        vel = self._ball_velocity(ts, ball_xy)
        if vel is None or ts - self._last_shot_ts < SHOT_DEBOUNCE_S:
            return
        speed = math.hypot(*vel)
        if speed < SHOT_MIN_SPEED_MPS:
            return
        L, W = self.geometry.length, self.geometry.width
        lo, hi = W / 2 - GOAL_HALF_WIDTH - SHOT_GOAL_MARGIN_M, W / 2 + GOAL_HALF_WIDTH + SHOT_GOAL_MARGIN_M
        for goal_x, sign in ((L, 1.0), (0.0, -1.0)):
            vx = vel[0] * sign
            dist = abs(goal_x - ball_xy[0])
            if vx <= 0 or dist > SHOT_MAX_DISTANCE_M:
                continue
            t_cross = dist / vx
            y_cross = ball_xy[1] + vel[1] * t_cross
            if not lo <= y_cross <= hi:
                continue
            # Attribute: current holder, else the last controller if recent.
            tid, team = state.track_id, state.team
            if tid is None and self._last_closed is not None and ts - self._last_closed.end_ts <= SHOT_ATTRIBUTION_S:
                tid, team = self._last_closed.track_id, self._last_closed.team
            period = self.orientation.period_of(ts) if self.orientation else 1
            attacking_team = None
            if self.orientation is not None:
                for t in (1, 2):
                    pos = self.orientation.attacks_positive_x(t, period)
                    if pos is not None and pos == (goal_x == L):
                        attacking_team = t
            if team in (1, 2) and attacking_team is not None and team != attacking_team:
                continue  # ball played towards own goal: not a shot
            self._last_shot_ts = ts
            self.events.append(SemanticEvent(
                event_type="shot", timestamp=ts, frame=frame,
                confidence=min(0.8, 0.4 + (speed - SHOT_MIN_SPEED_MPS) / 40.0),
                actors=[{"track_id": tid, "role": "shooter", "team": team}] if tid is not None else [],
                location=self._norm_location(ball_xy),
                metadata={"ball_speed_mps": round(speed, 2), "distance_to_goal_m": round(dist, 2),
                          "target_goal": "X=L" if goal_x == L else "X=0",
                          "attacking_team": attacking_team if attacking_team is not None else team,
                          "projected_goal_line_y_m": round(y_cross, 2),
                          "provenance": "heuristic",
                          "caveat": "ground-plane projection; a lofted ball's position is approximate",
                          **self._metres(ball_xy, team, ts)},
            ))
            return

    # ── transition (pitch only) ────────────────────────────────
    def _detect_transition(self, frame, ts, ball_xy, state):
        half = self.geometry.length / 2.0
        if ball_xy[0] < half - TRANSITION_HYSTERESIS_M:
            side = 0
        elif ball_xy[0] > half + TRANSITION_HYSTERESIS_M:
            side = 1
        else:
            return
        prev, self._ball_side = self._ball_side, side
        if prev is None or prev == side:
            return
        team = state.team if state.team is not None else state.last_team
        meta = {"direction": "toward_X=L" if side == 1 else "toward_X=0",
                "team_in_possession": team, "provenance": "heuristic",
                "rule": "ball crossed the halfway line", **self._metres(ball_xy, team, ts)}
        if self.orientation is not None and team in (1, 2):
            pos = self.orientation.attacks_positive_x(team, self.orientation.period_of(ts))
            if pos is not None:
                meta["phase"] = "into_attacking_half" if pos == (side == 1) else "into_own_half"
        self.events.append(SemanticEvent(
            event_type="transition", timestamp=ts, frame=frame, confidence=0.7,
            actors=[{"track_id": state.track_id, "role": "carrier", "team": team}] if state.track_id is not None else [],
            location=self._norm_location(ball_xy), metadata=meta,
        ))

    # ── sprint (from pitch velocities, after tracking) ─────────
    def finalize(self, tracks: dict) -> None:
        """Close open spells and add sprint segments from pitch velocities."""
        spell = self.possession.finish()
        if spell is not None:
            self._on_spell_closed(spell)
        if self.space != "pitch":
            return
        for track in tracks.values():
            if getattr(track, "role", "team") == "other":
                continue
            run = []
            for vel in list(getattr(track, "velocities", [])) + [None]:
                if vel is not None and vel.get("speed") is not None and vel["speed"] >= SPRINT_SPEED_MPS \
                        and (not run or vel["timestamp"] - run[-1]["timestamp"] <= 0.5):
                    run.append(vel)
                    continue
                if run and run[-1]["timestamp"] - run[0]["timestamp"] >= SPRINT_MIN_DURATION_S:
                    peak = max(run, key=lambda v: v["speed"])
                    self.events.append(SemanticEvent(
                        event_type="sprint", timestamp=run[0]["timestamp"], frame=run[0]["frame"],
                        confidence=0.7, actors=[{"track_id": track.track_id, "role": "sprinter",
                                                 "team": getattr(track, "team", None)}],
                        location={"x": 0.0, "y": 0.0} if peak.get("pitch") is None
                        else self._norm_location(peak["pitch"]),
                        metadata={"speed_mps": round(peak["speed"], 2),
                                  "duration": round(run[-1]["timestamp"] - run[0]["timestamp"], 2),
                                  "provenance": "derived"},
                    ))
                run = [vel] if (vel is not None and vel.get("speed") is not None
                                and vel["speed"] >= SPRINT_SPEED_MPS) else []

    # ── compatibility helper ───────────────────────────────────
    def _find_nearest_player(
        self, pos: dict, tracks: dict, frame_width: int,
        frame_height: int, max_dist: float = 0.15
    ) -> Optional[int]:
        """Nearest PERSON track to a normalised image position (never the ball)."""
        nearest_tid, nearest_dist = None, max_dist
        for track in tracks.values():
            latest = track.latest_position if hasattr(track, "latest_position") else None
            if not isinstance(latest, dict) or latest.get("center") is None:
                continue
            if latest.get("class_id") != COCOClasses.PERSON:
                continue
            cx, cy = latest["center"]
            dist = math.hypot(pos["x"] - cx / frame_width, pos["y"] - cy / max(frame_height, 1))
            if dist < nearest_dist:
                nearest_dist, nearest_tid = dist, track.track_id
        return nearest_tid

    # ── outputs ────────────────────────────────────────────────
    def get_events(self, event_type: str = None) -> List[dict]:
        events = self.events
        if event_type:
            events = [e for e in events if e.event_type == event_type]
        return [e.to_dict() for e in events]

    def get_timeline(self) -> List[dict]:
        return [e.to_dict() for e in sorted(self.events, key=lambda e: e.timestamp)]

    def get_possession(self) -> dict:
        return self.possession.summary()

    def get_pass_summary(self) -> dict:
        out = {"1": {"successful": 0, "failed": 0, "unknown": 0},
               "2": {"successful": 0, "failed": 0, "unknown": 0},
               "unknown_team": {"successful": 0, "failed": 0, "unknown": 0}}
        for e in self.events:
            if e.event_type != "pass":
                continue
            team = e.metadata.get("passer_team")
            key = str(team) if team in (1, 2) else "unknown_team"
            out[key][e.metadata.get("outcome", "unknown")] += 1
        return {**out, "provenance": "heuristic",
                "note": "Outcome = receiver's team; not validated against event data."}

    def get_ball_evidence(self) -> dict:
        """Return raw ball coverage and conservative event availability."""
        coverage = self._ball_frames / self._frames_seen if self._frames_seen else 0.0
        sufficient = self._ball_frames >= 3 and coverage >= 0.5 and self._max_ball_gap <= 3
        if not sufficient:
            unavailable = ["pass", "possession", "shot", "transition"]
        elif self.space != "pitch":
            unavailable = ["shot", "transition"]
        else:
            unavailable = []
        return {
            "frames_seen": self._frames_seen,
            "ball_observed_frames": self._ball_frames,
            "coverage": round(coverage, 4),
            "max_gap_frames": self._max_ball_gap,
            "gap_count": self._ball_gap_count,
            "association_count": self._association_count,
            "mean_confidence": round(sum(self._ball_confidences) / len(self._ball_confidences), 4)
            if self._ball_confidences else None,
            "provenance": "verified",
            "status": "sufficient_for_ball_events" if sufficient else "insufficient_for_ball_events",
            "unavailable_events": unavailable,
            "event_space": self.space,
            "pitch_dependent_events": "available" if self.space == "pitch"
            else "NOT_AVAILABLE (shot, transition, sprint need a validated pitch calibration)",
            "note": "Raw detector observations only; gaps are not used to infer events.",
        }

    def get_ball_observations(self) -> List[dict]:
        return list(self._ball_observations)
