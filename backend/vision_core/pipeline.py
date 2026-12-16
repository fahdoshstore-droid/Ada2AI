"""
VisionPipeline — Unified Sports Vision Intelligence Pipeline

Single entry point for all sports video analysis.
Orchestrates: detection → tracking → pose → events → graph

Usage:
  config = VisionConfig(model_size="n", pose_enabled=True)
  pipeline = VisionPipeline(config)
  result = pipeline.analyze_video("match.mp4")
  result = pipeline.analyze_frame(frame_bgr_array)
"""

import cv2
import gc
import time
import asyncio
import logging
from pathlib import Path
from types import SimpleNamespace
from typing import List, Dict, Optional

logger = logging.getLogger("vision_core")

from .config import COCOClasses, VisionConfig
from .detector import SportsDetector, Detection, _get_model
from .tracker import SportsTracker
from .pose import PoseExtractor, PoseResult
from .events import EventExtractor, SemanticEvent
from .graph import SportsGraphBuilder
from .team_classifier import KitColourTeamClassifier, assign_goalkeepers
from .pitch import MatchOrientation, PitchCalibrationSet, PitchGeometry
from .pitch_auto import AutoCalibrationParams, AutoPitchCalibrator
from .ball import (SOURCE_FULL, SOURCE_TILED, BallCandidate, BallTrack, TiledBallDetector,
                   grass_around, to_detection)


def _iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


class VisionPipeline:
    """
    Unified Sports Vision Intelligence Pipeline.

    Single entry point that orchestrates all vision subsystems.
    Replaces fragmented yolo_analyzer.py + separate tracker + separate pipeline.
    """

    def __init__(self, config: VisionConfig = None):
        self.config = config or VisionConfig()
        self.detector = SportsDetector(self.config)
        self.tracker = SportsTracker(self.config)
        self.pose_extractor = PoseExtractor(self.config.pixels_per_meter)
        self.event_extractor = EventExtractor(self.config)
        self.geometry = PitchGeometry(self.config.pitch_length_m, self.config.pitch_width_m)
        self.team_classifier = self._new_team_classifier()
        self._graph_builder: Optional[SportsGraphBuilder] = None
        self._last_analysis: Optional[dict] = None
        self._replay_frame_observations: List[dict] = []
        # ── Intelligence caches (populated after analyze_video) ──
        self._results_cache: Dict[str, dict] = {}
        self._signature_cache: Dict[int, object] = {}
        self._dna_profiles_cache: Dict[int, object] = {}

    def _ball_model(self, track_model):
        """A second instance of the detection weights for tiled ball passes.

        Ultralytics models are not re-entrant: calling ``predict`` on the
        model whose ``track`` stream is running deadlocks. Same local weights
        file, loaded once.
        """
        if not hasattr(track_model, "predict"):
            return None
        if getattr(self, "_ball_model_cache", None) is None:
            try:
                from ultralytics import YOLO
                self._ball_model_cache = YOLO(self.config.detection_model_path)
            except Exception as exc:  # pragma: no cover - depends on local weights
                logger.warning("tiled ball detection disabled: %s", exc)
                return None
        return self._ball_model_cache

    def _calibration_source(self, pitch_calibration: Optional[dict]):
        """Manual labelled calibration if supplied, else automatic, else none."""
        spec = pitch_calibration if pitch_calibration is not None else self.config.pitch_calibration
        if spec:
            return PitchCalibrationSet.from_config(self.geometry, spec)
        if self.config.auto_pitch_calibration:
            return AutoPitchCalibrator(self.geometry, AutoCalibrationParams())
        return PitchCalibrationSet.from_config(self.geometry, None)

    def _new_team_classifier(self) -> KitColourTeamClassifier:
        return KitColourTeamClassifier(fit_window_seconds=self.config.team_fit_window_seconds)

    def analyze_video(self, video_path: str, team_assignment: str = "position",
                      pitch_calibration: Optional[dict] = None) -> dict:
        """
        Full video analysis: detect → track → pose → teams → events → graph.

        Args:
            video_path: Path to video file
            team_assignment: kept for API compatibility; teams always come
                from kit-colour clustering (no position-based guess).
            pitch_calibration: labelled pitch points/lines per frame range
                (see ``vision_core.pitch.PitchCalibrationSet.from_config``);
                defaults to ``config.pitch_calibration``.

        Returns:
            Complete analysis result dict
        """
        start_time = time.time()

        # Reset all subsystems
        self.tracker.reset()
        self.event_extractor.configure(None, None)
        self.team_classifier = self._new_team_classifier()
        self._replay_frame_observations = []
        calibration_set = self._calibration_source(pitch_calibration)
        auto_calibration = isinstance(calibration_set, AutoPitchCalibrator)
        frame_buffer: List[tuple] = []  # (frame, timestamp, detections, pitch_positions)

        # Open video
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return {"status": "failed", "error": f"Cannot open video: {video_path}"}

        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        self._graph_builder = SportsGraphBuilder(width, height)

        # Run tracking-enabled YOLO on video
        model = self.detector.model
        stride = self.config.frame_stride
        target_classes = self.config.detect_classes

        frame_idx = 0
        all_frame_results = []
        ball_track = BallTrack(width or 1, max_gap_frames=max(1, int(round(self.config.ball_max_gap_seconds * fps))))
        ball_model = self._ball_model(model) if self.config.ball_tiled_detection else None
        tiled_ball = (TiledBallDetector(ball_model, device=self.config.device, conf=self.config.ball_tile_confidence)
                      if ball_model is not None else None)

        # Use YOLO track mode for persistent IDs
        results = model.track(
            video_path,
            device=self.config.device,
            conf=self.config.confidence_threshold,
            iou=self.config.iou_threshold,
            classes=target_classes,
            tracker=f"{self.config.tracking_backend}.yaml",
            vid_stride=stride,
            stream=True,
            verbose=False,
        )

        processed_frames = 0
        for r in results:
            # The iterator is already sampled by ``vid_stride``. Preserve the
            # original frame index for timestamps and tracker continuity.
            if self.config.max_frames is not None and processed_frames >= self.config.max_frames:
                break

            timestamp = frame_idx / fps

            # Extract detections with track IDs
            detections = []
            if r.boxes is not None:
                for box in r.boxes:
                    track_id = int(box.id[0]) if box.id is not None else -1
                    det = Detection(
                        bbox=box.xyxy[0].tolist(),
                        confidence=float(box.conf[0]),
                        class_id=int(box.cls[0]),
                        track_id=track_id,
                    )
                    detections.append(det)

            frame_image = getattr(r, "orig_img", None)

            # Ball candidates: full-frame detections + tiled detections, kept
            # only on grass; the ball track picks one per frame after the loop.
            ball_cands = [BallCandidate(frame_idx, timestamp, tuple(d.bbox), d.confidence, SOURCE_FULL)
                          for d in detections if d.is_ball]
            if tiled_ball is not None and frame_image is not None:
                for bbox, conf in tiled_ball.detect(frame_image):
                    if not any(_iou(bbox, c.bbox) > 0.3 for c in ball_cands):
                        ball_cands.append(BallCandidate(frame_idx, timestamp, bbox, conf, SOURCE_TILED))
            if frame_image is not None:
                ball_cands = [c for c in ball_cands if grass_around(frame_image, c.bbox)]
            ball_track.add_frame(frame_idx, ball_cands)
            if frame_image is not None:
                for det in detections:
                    if det.is_person:
                        self.team_classifier.add_detection(frame_image, det.bbox, det.track_id, timestamp)

            # Automatic calibration: per shot, tracked between frames.
            if auto_calibration:
                calibration_set.update(frame_idx, frame_image)

            # Pitch coordinates of each player's foot point (validated
            # calibration of THIS frame only; otherwise nothing is projected).
            pitch_positions: Dict[int, tuple] = {}
            if calibration_set.calibration_for(frame_idx) is not None:
                for det in detections:
                    if det.is_person and det.track_id >= 0:
                        x1, _, x2, y2 = det.bbox
                        xy = calibration_set.project(frame_idx, (x1 + x2) / 2.0, y2)
                        if xy is not None:
                            pitch_positions[det.track_id] = xy

            # Update tracker
            self.tracker.update_from_results(detections, frame_idx, timestamp, fps, pitch_positions)

            # Pose estimation
            pose_results = []
            if self.config.pose_enabled:
                # Get the actual frame for pose
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
                ret, frame = cap.read()
                if ret:
                    raw_poses = self.detector.detect_pose(frame)
                    pose_results = self.pose_extractor.process_poses(raw_poses, detections)

            # Events need final teams (clustered over the whole clip) and the
            # match orientation, so they are extracted in a pass after the loop.
            frame_buffer.append((frame_idx, timestamp, detections, pitch_positions))

            # Capture compact replay observations while detections remain live.
            for det in detections:
                if not det.is_person:
                    continue
                cx, cy = det.center
                self._replay_frame_observations.append({
                    "timestamp": timestamp,
                    "frame": frame_idx,
                    "track_id": det.track_id,
                    "team": None,  # filled after team clustering
                    "class_id": det.class_id,
                    "confidence": det.confidence,
                    "pitch": self._replay_pitch(pitch_positions.get(det.track_id)),
                    "image": {"x": (cx / width) if width else None,
                              "y": (cy / height) if height else None,
                              "width": width,
                              "height": height,
                              "provenance": "image_space_only"},
                    "provenance": "real_tracking_replay",
                })

            # Store frame result
            frame_data = {
                "frame": frame_idx,
                "timestamp": round(timestamp, 3),
                "detections": [d.to_dict() for d in detections],
                "tracked_players": self.tracker.get_active_players(),
                "poses": [p.to_dict() for p in pose_results],
            }
            all_frame_results.append(frame_data)

            # Prune lost tracks periodically
            if frame_idx % 100 == 0:
                self.tracker.prune_lost()

            processed_frames += 1
            frame_idx += stride

        cap.release()

        # Team assignment: kit-colour clustering only. When it fails, teams
        # stay unknown (reported) instead of a left/right position guess.
        team_assignments, team_assignment_info = self.team_classifier.classify()
        roles = dict(self.team_classifier.roles)
        self.tracker.assign_teams(team_assignments, roles)
        for obs in self._replay_frame_observations:
            obs["team"] = team_assignments.get(obs["track_id"])

        # Which goal each team attacks, per half (configured, else inferred).
        orientation = MatchOrientation(
            self.geometry,
            self.config.second_half_start_seconds,
            self.config.team1_attacks_positive_x_first_half,
        )
        if calibration_set.validated:
            orientation.infer(
                (team_assignments[tid], orientation.period_of(ts), xy[0])
                for _, ts, _, pp in frame_buffer
                for tid, xy in pp.items() if tid in team_assignments
            )

        # Goalkeepers: "other" kits that stay in one penalty area join the
        # team defending that goal (needs pitch positions + orientation).
        goalkeeper_info = {"goalkeepers": {}, "reason": "no validated pitch calibration"}
        if calibration_set.validated:
            samples: Dict[int, list] = {}
            for _, ts, _, pp in frame_buffer:
                for tid, xy in pp.items():
                    samples.setdefault(tid, []).append((ts, xy[0], xy[1]))
            team_assignments, roles, goalkeeper_info = assign_goalkeepers(
                roles, team_assignments, samples, orientation.attacks_positive_x, orientation.period_of,
                self.geometry.length, self.geometry.width)
            if goalkeeper_info["goalkeepers"]:
                self.tracker.assign_teams(team_assignments, roles)
                for obs in self._replay_frame_observations:
                    obs["team"] = team_assignments.get(obs["track_id"])
        team_assignment_info = {**team_assignment_info, "goalkeepers": goalkeeper_info}

        # Event pass over the buffered frames. Team/role come from the
        # classifier (covers tracks the tracker has already pruned).
        team_view = {
            tid: SimpleNamespace(team=team_assignments.get(tid), role=role)
            for tid, role in roles.items()
        }
        if calibration_set.validated:
            self.event_extractor.configure(self.geometry, orientation)
        # One ball per frame from the ball track (detected or interpolated).
        ball_by_frame = ball_track.resolve()
        buffered = {f for f, _, _, _ in frame_buffer}
        ball_by_frame = {f: c for f, c in ball_by_frame.items() if f in buffered}
        ball_tracking = ball_track.stats(ball_by_frame, len(frame_buffer))
        self.event_extractor.ball_sources = {f: c.source for f, c in ball_by_frame.items()}
        for f_idx, ts, dets, _ in frame_buffer:
            dets = [d for d in dets if not d.is_ball]
            if f_idx in ball_by_frame:
                dets.append(to_detection(ball_by_frame[f_idx]))
            self.event_extractor.process_frame(
                frame_number=f_idx,
                timestamp=ts,
                detections=dets,
                tracks=team_view,
                frame_width=width,
                frame_height=height,
                projector=(lambda x, y, _f=f_idx: calibration_set.project(_f, x, y)),
            )
        self.event_extractor.finalize(self.tracker.all_tracks())
        frame_buffer.clear()

        # Build sports graph
        self._graph_builder.build_from_tracker(self.tracker.all_tracks(), fps)
        self._graph_builder.build_from_events(self.event_extractor.get_events())

        elapsed = time.time() - start_time

        # Compile results
        video_info = {
            "path": video_path,
            "fps": fps,
            "total_frames": total_frames,
            "width": width,
            "height": height,
            "duration": round(total_frames / fps, 2) if fps > 0 else 0,
        }
        analysis_info = {
            "frames_processed": len(all_frame_results),
            "frame_stride": stride,
            "device": self.config.device,
            "model": self.config.detection_model_path,
            "tracking": self.config.tracking_backend,
            "pose_enabled": self.config.pose_enabled,
            "processing_time_seconds": round(elapsed, 2),
        }
        calibration_info = calibration_set.to_dict()
        frames_covered = sum(
            1 for fr in all_frame_results if calibration_set.calibration_for(fr["frame"]) is not None
        )
        calibration_info["frame_coverage"] = round(frames_covered / len(all_frame_results), 4) \
            if all_frame_results else 0.0
        replay_artifact = self._build_replay_artifact(
            video_info=video_info,
            analysis_info=analysis_info,
            calibration=calibration_info,
        )
        players = {}
        for tid, track in self.tracker.all_tracks().items():
            if not (track.positions and track.positions[0].get("class_id") == 0):
                continue
            summary = self.tracker.get_track_summary(tid, fps) or {}
            summary["calibration_validated"] = bool(
                calibration_set.validated
                and summary.get("physical_metrics", {}).get("status") == "AVAILABLE"
            )
            players[str(tid)] = summary
        result = {
            "status": "success",
            "replay_artifact": replay_artifact,
            "video_info": video_info,
            "analysis_info": analysis_info,
            "players": players,
            "formation": self.tracker.get_formation_map(width, height),
            "positioning_evidence": (
                {
                    "status": "pitch_metres",
                    "provenance": "derived_from_homography",
                    "coordinate_space": "pitch_canonical_m",
                    "pitch_coordinates": "available",
                    "physical_distances_and_speeds": "available",
                    "frame_coverage": calibration_info["frame_coverage"],
                    "note": ("Foot points projected with a homography fitted to automatically detected and "
                             "verified pitch lines, per shot; frames without a verified calibration have no "
                             "pitch position." if auto_calibration else
                             "Foot points projected with a homography fitted to labelled pitch lines; "
                             "frames outside calibrated ranges have no pitch position."),
                }
                if calibration_set.validated else
                {
                    "status": "image_space_only",
                    "provenance": "derived",
                    "coordinate_space": "normalized_image",
                    "pitch_coordinates": "NOT_AVAILABLE",
                    "physical_distances_and_speeds": "NOT_AVAILABLE",
                    "reason": calibration_set.reason,
                    "note": "No validated pitch calibration; positions are normalized image coordinates only.",
                }
            ),
            "team_assignment": team_assignment_info,
            "calibration": calibration_info,
            "orientation": orientation.to_dict(),
            "possession": self.event_extractor.get_possession(),
            "pass_summary": self.event_extractor.get_pass_summary(),
            "confirmed_identities": {},
            "events": self.event_extractor.get_timeline(),
            "event_counts": self._count_events(),
            "ball_evidence": {**self.event_extractor.get_ball_evidence(), "tracking": ball_tracking},
            "ball_observations": self.event_extractor.get_ball_observations(),
            "tracking_quality": self._tracking_quality(fps),
            "graph": self._graph_builder.get_graph_ready_output(),
            "frames": all_frame_results[-10:] if len(all_frame_results) > 10 else all_frame_results,
        }

        self._last_analysis = result
        return result

    def analyze_frame(self, frame, frame_number: int = 0, timestamp: float = 0.0, fps: float = 25.0) -> dict:
        """
        Single frame analysis: detect + track + pose.

        Args:
            frame: BGR numpy array
            frame_number: Frame index
            timestamp: Time in seconds
            fps: Video FPS

        Returns:
            Frame analysis result
        """
        # Detect
        detections = self.detector.detect_frame(frame)

        # Track (if detections have track_ids from YOLO track mode)
        self.tracker._frame_width = frame.shape[1]
        self.tracker._frame_height = frame.shape[0]
        self.tracker.update_from_results(detections, frame_number, timestamp, fps)

        # Pose
        pose_results = []
        if self.config.pose_enabled:
            raw_poses = self.detector.detect_pose(frame)
            pose_results = self.pose_extractor.process_poses(raw_poses, detections)

        # Events
        h, w = frame.shape[:2]
        self.event_extractor.process_frame(
            frame_number=frame_number,
            timestamp=timestamp,
            detections=detections,
            tracks=self.tracker.tracks,
            frame_width=w,
            frame_height=h,
        )

        return {
            "status": "success",
            "frame": frame_number,
            "timestamp": round(timestamp, 3),
            "detections": [d.to_dict() for d in detections],
            "tracked_players": self.tracker.get_active_players(),
            "poses": [p.to_dict() for p in pose_results],
            "active_tracks": len(self.tracker.tracks),
        }

    def analyze_single_player(self, video_path: str, conf_threshold: float = None) -> dict:
        """
        Analyze dominant player movement (backward-compatible with legacy API).

        Args:
            video_path: Path to video file
            conf_threshold: Override confidence threshold

        Returns:
            Single player analysis (backward-compatible format)
        """
        result = self.analyze_video(video_path)

        if result["status"] != "success":
            return result

        players = result["players"]
        if not players:
            return {"status": "failed", "error": "No players detected"}

        # Find player with most frames
        main_tid = max(players.keys(), key=lambda tid: players[tid]["frames_visible"])
        main = players[main_tid]

        return {
            "status": "success",
            "track_id": int(main_tid),
            "total_distance_meters": main["total_distance_meters"],
            "average_speed_mps": main["average_speed_mps"],
            "max_speed_mps": main["max_speed_mps"],
            "frames_analyzed": result["analysis_info"]["frames_processed"],
            "video_info": result["video_info"],
        }

    def analyze_team(self, video_path: str, conf_threshold: float = None) -> dict:
        """
        Team formation analysis (backward-compatible with legacy API).

        Args:
            video_path: Path to video file
            conf_threshold: Override confidence threshold

        Returns:
            Team analysis (backward-compatible format)
        """
        result = self.analyze_video(video_path)

        if result["status"] != "success":
            return result

        return {
            "status": "success",
            "total_players_detected": len(result["players"]),
            "team1_count": result["formation"]["team1_count"],
            "team2_count": result["formation"]["team2_count"],
            "formation": result["formation"],
            "tracks": result["players"],
            "frames_analyzed": result["analysis_info"]["frames_processed"],
            "video_info": result["video_info"],
        }

    def _replay_pitch(self, xy) -> Optional[dict]:
        """Canonical metres -> centred metres of the configured pitch.

        The replay artifact is built with this pitch's size, so no rescaling
        to 105x68 is needed.
        """
        if xy is None:
            return None
        cx, cy = self.geometry.to_centered(xy[0], xy[1])
        return {"x": cx, "y": cy, "provenance": "homography"}

    def _build_replay_artifact(self, video_info: Optional[dict] = None, analysis_info: Optional[dict] = None,
                               calibration: Optional[dict] = None) -> Optional[dict]:
        """Build the compact replay artifact without changing run semantics."""
        if not self._replay_frame_observations:
            return None
        tracks = []
        for tid, track in self.tracker.all_tracks().items():
            if track.positions and track.positions[0].get("class_id") == COCOClasses.PERSON:
                tracks.append({"track_id": tid, "team": track.team, "player_id": None})
        try:
            from db.replay_artifact import build_replay_artifact
        except Exception:
            return None
        return build_replay_artifact(
            match_id="pending",
            run_id="pending",
            observations_by_frame=self._replay_frame_observations,
            tracks=tracks,
            calibration=calibration or {"is_calibrated": False, "validated": False, "status": "not_validated"},
            confirmed_identities={},
            pitch_length_m=self.geometry.length,
            pitch_width_m=self.geometry.width,
        )

    def _count_events(self) -> dict:
        """Count events by type."""
        counts = {}
        for event in self.event_extractor.events:
            etype = event.event_type
            counts[etype] = counts.get(etype, 0) + 1
        return counts

    def _tracking_quality(self, fps: float) -> dict:
        """Summarize measured person-track quality without claiming identity."""
        tracks = [
            t for t in self.tracker.all_tracks().values()
            if t.positions and t.positions[0].get("class_id") == 0
        ]
        summaries = [self.tracker.get_track_summary(t.track_id, fps) for t in tracks]
        summaries = [s for s in summaries if s]
        return {
            "person_tracks": len(summaries),
            "mean_frames_visible": round(sum(s["frames_visible"] for s in summaries) / len(summaries), 2)
            if summaries else 0.0,
            "mean_detection_confidence": round(sum(s["mean_detection_confidence"] for s in summaries) / len(summaries), 3)
            if summaries else 0.0,
            "tracks_with_gaps": sum(1 for s in summaries if s["max_observation_gap_seconds"] > (1.0 / max(fps, 1))),
            "provenance": "verified",
            "identity_confirmed": False,
            "note": "Measured ByteTrack observations; track_id is not player identity.",
        }

    def reset(self):
        """Reset all subsystems and free memory."""
        self.tracker.reset()
        self.event_extractor.reset()
        if self._graph_builder:
            self._graph_builder.reset()
        self._last_analysis = None
        gc.collect()

    def cleanup(self):
        """Force cleanup of all models and cached data. Call between long sessions."""
        from .detector import clear_model_cache
        clear_model_cache()
        self._model = None
        self._pose_model = None
        self._seg_model = None
        self._graph_builder = None
        self._last_analysis = None
        self._results_cache.clear()
        self._signature_cache.clear()
        self._dna_profiles_cache.clear()
        gc.collect()
        logger.info("VisionPipeline cleanup: models unloaded, memory freed")

    async def analyze_video_async(self, video_path: str, team_assignment: str = "position",
                                  pitch_calibration: Optional[dict] = None) -> dict:
        """Async wrapper for analyze_video. Runs in thread pool for non-blocking API."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.analyze_video, video_path, team_assignment, pitch_calibration)

    async def analyze_frame_async(self, frame, frame_number: int = 0, timestamp: float = 0.0, fps: float = 25.0) -> dict:
        """Async wrapper for analyze_frame."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.analyze_frame, frame, frame_number, timestamp, fps)
