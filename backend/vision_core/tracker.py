"""
SportsTracker — ByteTrack-based persistent player tracking

Replaces legacy IoU-only PlayerTracker with Ultralytics built-in ByteTrack.
Exposes: track_id, bbox, velocity, acceleration, frame timestamps.

Speed and distance are computed ONLY from pitch coordinates (metres) produced
by a validated homography. Without them they are NOT_AVAILABLE: the old
``pixels_per_meter`` conversion produced numbers with no physical meaning.
"""
import math

import numpy as np
from typing import List, Dict, Optional
from dataclasses import dataclass, field
from .config import VisionConfig, COCOClasses


@dataclass
class TrackState:
    """Per-track state maintained across frames."""
    track_id: int
    positions: list = field(default_factory=list)     # [{frame, bbox, center, confidence}]
    disappeared: int = 0
    team: Optional[int] = None
    role: str = "unknown"   # team | other (referee/goalkeeper) | unknown
    velocities: list = field(default_factory=list)      # [{frame, vx, vy, speed}]
    accelerations: list = field(default_factory=list)   # [{frame, ax, ay}]

    @property
    def latest_position(self) -> Optional[dict]:
        return self.positions[-1] if self.positions else None

    @property
    def latest_velocity(self) -> Optional[dict]:
        return self.velocities[-1] if self.velocities else None

    @property
    def is_active(self) -> bool:
        return self.disappeared == 0


class SportsTracker:
    """
    Wraps Ultralytics tracking (ByteTrack/BotSort) and adds:
    - Persistent player IDs
    - Velocity & acceleration computation
    - Team assignment
    - Stable tracking under occlusion
    """

    def __init__(self, config: VisionConfig):
        self.config = config
        self.tracks: Dict[int, TrackState] = {}
        # Tracks pruned from the active set: kept so their whole-match
        # distance/speed and team survive (prune_lost used to delete them).
        self.finished: Dict[int, TrackState] = {}
        self._prev_timestamps: Dict[int, float] = {}  # track_id -> last timestamp

    # Velocity is measured over a window, not frame-to-frame: foot-point
    # jitter of ~0.3 m per frame would otherwise read as ~7 m/s at 25 fps.
    VELOCITY_WINDOW_S = (0.3, 0.5)   # (min span, window length)
    MAX_PLAUSIBLE_SPEED_MPS = 12.5   # faster = projection/ID error, dropped
    DISTANCE_STEP_S = 0.4            # path sampled at >= this spacing
    MAX_DISTANCE_GAP_S = 1.0         # occlusion gaps are not bridged

    def update_from_results(self, tracked_detections: list, frame_number: int, timestamp: float, fps: float,
                            pitch_positions: Optional[Dict[int, tuple]] = None):
        """Update tracks from detection results that include track_id.

        Called after YOLO tracking produces results with .id field.

        Args:
            tracked_detections: List of Detection objects with track_id set
            frame_number: Current frame index
            timestamp: Current frame timestamp (seconds)
            fps: Video FPS
            pitch_positions: track_id -> (X, Y) canonical metres of the foot
                point, only for detections a validated calibration projected
        """
        current_ids = set()
        dt = 1.0 / fps if fps > 0 else 0.033

        for det in tracked_detections:
            tid = det.track_id
            if tid < 0:
                continue  # Skip untracked detections

            current_ids.add(tid)
            pos_entry = {
                "frame": frame_number,
                "timestamp": round(timestamp, 4),
                "bbox": det.bbox,
                "center": det.center,
                "confidence": det.confidence,
                "class_id": det.class_id,
                "frame_width": getattr(self, "_frame_width", None),
                "frame_height": getattr(self, "_frame_height", None),
                "pitch": (pitch_positions or {}).get(tid),
            }

            if tid not in self.tracks and tid in self.finished:
                # The tracker re-used a pruned id: continue that track.
                self.tracks[tid] = self.finished.pop(tid)
            if tid not in self.tracks:
                self.tracks[tid] = TrackState(track_id=tid)
                self.tracks[tid].positions.append(pos_entry)
            else:
                track = self.tracks[tid]
                track.positions.append(pos_entry)
                track.disappeared = 0
                self._compute_velocity(track, dt)

        # Mark disappeared tracks
        for tid in list(self.tracks.keys()):
            if tid not in current_ids:
                self.tracks[tid].disappeared += 1

    def _compute_velocity(self, track: TrackState, dt: float):
        """Velocity (m/s): least-squares slope of pitch position over a window."""
        curr = track.positions[-1]
        if curr.get("pitch") is None:
            return
        curr_t = curr.get("timestamp", curr["frame"] * dt)
        min_span, window = self.VELOCITY_WINDOW_S
        samples = []
        for prev in reversed(track.positions):
            t = prev.get("timestamp", prev["frame"] * dt)
            if curr_t - t > window:
                break
            if prev.get("pitch") is not None:
                samples.append((t, prev["pitch"][0], prev["pitch"][1]))
        if len(samples) < 3 or curr_t - samples[-1][0] < min_span:
            return
        arr = np.array(samples, dtype=np.float64)
        tc = arr[:, 0] - arr[:, 0].mean()
        denom = float((tc ** 2).sum())
        if denom <= 0:
            return
        vx = float((tc * (arr[:, 1] - arr[:, 1].mean())).sum() / denom)
        vy = float((tc * (arr[:, 2] - arr[:, 2].mean())).sum() / denom)
        speed = math.hypot(vx, vy)
        if speed > self.MAX_PLAUSIBLE_SPEED_MPS:
            return

        vel_entry = {
            "frame": curr["frame"],
            "timestamp": round(curr_t, 4),
            "vx": round(vx, 3),
            "vy": round(vy, 3),
            "speed": round(speed, 3),
            "pitch": curr["pitch"],
            "unit": "m/s",
        }
        track.velocities.append(vel_entry)

        if len(track.velocities) >= 2:
            prev_vel = track.velocities[-2]
            dt_vel = vel_entry["timestamp"] - prev_vel["timestamp"]
            if 0 < dt_vel <= window:
                track.accelerations.append({
                    "frame": curr["frame"],
                    "timestamp": round(curr_t, 4),
                    "ax": round((vel_entry["vx"] - prev_vel["vx"]) / dt_vel, 3),
                    "ay": round((vel_entry["vy"] - prev_vel["vy"]) / dt_vel, 3),
                })

    def _pitch_distance(self, track: TrackState) -> Optional[float]:
        """Path length in metres over projected samples, or None."""
        samples = [(p.get("timestamp"), p["pitch"]) for p in track.positions
                   if p.get("pitch") is not None and p.get("timestamp") is not None]
        if len(samples) < 2:
            return None
        total, anchor, used = 0.0, samples[0], False
        for t, xy in samples[1:]:
            gap = t - anchor[0]
            if gap < self.DISTANCE_STEP_S:
                continue
            step = math.hypot(xy[0] - anchor[1][0], xy[1] - anchor[1][1])
            if gap <= self.MAX_DISTANCE_GAP_S and step / gap <= self.MAX_PLAUSIBLE_SPEED_MPS:
                total += step
                used = True
            anchor = (t, xy)
        return total if used else None

    def assign_teams_by_position(self, frame_width: int):
        """Assign teams based on x-position (simple heuristic)."""
        for tid, track in self.tracks.items():
            if track.latest_position:
                cx = track.latest_position["center"][0]
                track.team = 1 if cx < frame_width / 2 else 2

    def assign_teams(self, teams: Dict[int, int], roles: Optional[Dict[int, str]] = None):
        """Explicitly assign teams (and roles) by track_id."""
        tracks = self.all_tracks()
        for tid, team_id in teams.items():
            if tid in tracks:
                tracks[tid].team = team_id
                tracks[tid].role = "team"
        for tid, role in (roles or {}).items():
            if tid in tracks:
                tracks[tid].role = role
                if role not in ("team", "goalkeeper"):
                    tracks[tid].team = None

    def prune_lost(self, max_disappeared: int = None):
        """Remove tracks that have been lost for too long."""
        max_lost = max_disappeared or self.config.track_buffer
        to_remove = [tid for tid, t in self.tracks.items() if t.disappeared > max_lost]
        for tid in to_remove:
            self.finished[tid] = self.tracks.pop(tid)

    def all_tracks(self) -> Dict[int, TrackState]:
        """Active and pruned tracks of the whole video."""
        return {**self.finished, **self.tracks}

    def get_active_players(self) -> List[dict]:
        """Get all currently active (visible) players."""
        players = []
        for tid, track in self.tracks.items():
            if (track.is_active and track.latest_position
                    and track.latest_position.get("class_id") == COCOClasses.PERSON):
                pos = track.latest_position
                vel = track.latest_velocity
                players.append({
                    "track_id": tid,
                    "team": track.team,
                    "frame": pos["frame"],
                    "timestamp": pos.get("timestamp", 0),
                    "bbox": pos["bbox"],
                    "center": pos["center"],
                    "confidence": pos["confidence"],
                    "speed": vel["speed"] if vel else 0.0,
                    "vx": vel["vx"] if vel else 0.0,
                    "vy": vel["vy"] if vel else 0.0,
                })
        return players

    def get_formation_map(self, frame_width: int, frame_height: int) -> dict:
        """Generate formation map from track positions."""
        team1, team2 = [], []
        for tid, track in self.tracks.items():
            pos = track.latest_position
            if not pos or pos.get("class_id") != COCOClasses.PERSON:
                continue
            cx, cy = pos["center"]
            player = {
                "track_id": tid,
                "x": round(cx / frame_width, 3),
                "y": round(cy / frame_height, 3),
                "speed": track.latest_velocity["speed"] if track.latest_velocity else 0,
            }
            if track.team == 1:
                team1.append(player)
            elif track.team == 2:
                team2.append(player)

        return {
            "team1": team1,
            "team2": team2,
            "team1_count": len(team1),
            "team2_count": len(team2),
        }

    def get_track_summary(self, track_id: int, fps: float) -> Optional[dict]:
        """Get comprehensive summary for a single track."""
        track = self.tracks.get(track_id) or self.finished.get(track_id)
        if track is None:
            return None
        if not track.positions:
            return None

        distance_m = self._pitch_distance(track)
        speeds = [v["speed"] for v in track.velocities if v.get("speed") is not None]
        pitch_samples = sum(1 for p in track.positions if p.get("pitch") is not None)
        physical_available = distance_m is not None and bool(speeds)

        timestamps = [p.get("timestamp") for p in track.positions if p.get("timestamp") is not None]
        observation_gaps = [b - a for a, b in zip(timestamps, timestamps[1:]) if b >= a]
        confidences = [p.get("confidence", 0.0) for p in track.positions]
        image_x = [p["center"][0] for p in track.positions]
        image_y = [p["center"][1] for p in track.positions]
        frame_width = max((p.get("frame_width") or 0 for p in track.positions), default=0)
        frame_height = max((p.get("frame_height") or 0 for p in track.positions), default=0)

        # Get class_name from first position if available
        class_name = None
        if track.positions:
            class_id = track.positions[0].get("class_id")
            if class_id is not None:
                from .config import COCOClasses
                class_name = COCOClasses.__dict__.get(
                    next((k for k, v in COCOClasses.__dict__.items() if v == class_id), ""), str(class_id)
                )

        return {
            "track_id": track_id,
            "team": track.team,
            "class_id": track.positions[0].get("class_id") if track.positions else None,
            "class_name": class_name,
            "role": track.role,
            "frames_visible": len(track.positions),
            # Legacy flat keys stay numeric for existing consumers; 0.0 here
            # means NOT_AVAILABLE when physical_metrics.status says so.
            "total_distance_meters": round(distance_m, 2) if physical_available else 0.0,
            "average_speed_mps": round(sum(speeds) / len(speeds), 2) if physical_available else 0.0,
            "max_speed_mps": round(max(speeds), 2) if physical_available else 0.0,
            "physical_metrics": {
                "status": "AVAILABLE" if physical_available else "NOT_AVAILABLE",
                "distance_m": round(distance_m, 2) if physical_available else None,
                "average_speed_mps": round(sum(speeds) / len(speeds), 2) if physical_available else None,
                "max_speed_mps": round(max(speeds), 2) if physical_available else None,
                "pitch_samples": pitch_samples,
                "provenance": "derived_from_homography" if physical_available else "not_available",
                "reason": None if physical_available else "no validated pitch coordinates for this track",
            },
            "velocity_samples": len(track.velocities),
            "acceleration_samples": len(track.accelerations),
            "first_seen_timestamp": round(timestamps[0], 3) if timestamps else None,
            "last_seen_timestamp": round(timestamps[-1], 3) if timestamps else None,
            "max_observation_gap_seconds": round(max(observation_gaps), 3) if observation_gaps else 0.0,
            "mean_detection_confidence": round(sum(confidences) / len(confidences), 3) if confidences else 0.0,
            "image_position": {
                "mean_x": round(sum(image_x) / len(image_x) / frame_width, 4) if frame_width else None,
                "mean_y": round(sum(image_y) / len(image_y) / frame_height, 4) if frame_height else None,
                "provenance": "derived",
                "coordinate_space": "normalized_image",
            },
        }

    def reset(self):
        """Reset all tracking state."""
        self.tracks.clear()
        self.finished.clear()
        self._prev_timestamps.clear()
