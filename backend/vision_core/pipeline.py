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
from typing import List, Dict, Optional

logger = logging.getLogger("vision_core")

from .config import COCOClasses, VisionConfig
from .detector import SportsDetector, Detection, _get_model
from .tracker import SportsTracker
from .pose import PoseExtractor, PoseResult
from .events import EventExtractor, SemanticEvent
from .graph import SportsGraphBuilder
from .team_classifier import JerseyColorTeamClassifier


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
        self.team_classifier = JerseyColorTeamClassifier()
        self._graph_builder: Optional[SportsGraphBuilder] = None
        self._last_analysis: Optional[dict] = None
        self._replay_frame_observations: List[dict] = []
        # ── Intelligence caches (populated after analyze_video) ──
        self._results_cache: Dict[str, dict] = {}
        self._signature_cache: Dict[int, object] = {}
        self._dna_profiles_cache: Dict[int, object] = {}

    def analyze_video(self, video_path: str, team_assignment: str = "position") -> dict:
        """
        Full video analysis: detect → track → pose → events → graph.

        Args:
            video_path: Path to video file
            team_assignment: "position" (x-based) or "none"

        Returns:
            Complete analysis result dict
        """
        start_time = time.time()

        # Reset all subsystems
        self.tracker.reset()
        self.event_extractor.reset()
        self.team_classifier = JerseyColorTeamClassifier()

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
            if frame_image is not None:
                for det in detections:
                    if det.is_person:
                        self.team_classifier.add_detection(frame_image, det.bbox, det.track_id)

            # Update tracker
            self.tracker.update_from_results(detections, frame_idx, timestamp, fps)

            # Pose estimation
            pose_results = []
            if self.config.pose_enabled:
                # Get the actual frame for pose
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
                ret, frame = cap.read()
                if ret:
                    raw_poses = self.detector.detect_pose(frame)
                    pose_results = self.pose_extractor.process_poses(raw_poses, detections)

            # Event extraction
            self.event_extractor.process_frame(
                frame_number=frame_idx,
                timestamp=timestamp,
                detections=detections,
                tracks=self.tracker.tracks,
                frame_width=width,
                frame_height=height,
            )

            # Capture compact replay observations while detections remain live.
            for det in detections:
                if not det.is_person:
                    continue
                track = self.tracker.tracks.get(det.track_id)
                team = track.team if track else None
                cx, cy = det.center
                self._replay_frame_observations.append({
                    "timestamp": timestamp,
                    "frame": frame_idx,
                    "track_id": det.track_id,
                    "team": team,
                    "class_id": det.class_id,
                    "confidence": det.confidence,
                    "pitch": None,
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

        # Team assignment: jersey evidence first, position split only as an
        # explicitly reported fallback. Team labels remain anonymous.
        team_assignments, team_assignment_info = self.team_classifier.classify()
        if team_assignments:
            self.tracker.assign_teams(team_assignments)
        else:
            self.tracker.assign_teams_by_position(width)

        # Build sports graph
        self._graph_builder.build_from_tracker(self.tracker.tracks, fps)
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
        replay_artifact = self._build_replay_artifact(
            video_info=video_info,
            analysis_info=analysis_info,
        )
        result = {
            "status": "success",
            "replay_artifact": replay_artifact,
            "video_info": video_info,
            "analysis_info": analysis_info,
            "players": {
                str(tid): {**(self.tracker.get_track_summary(tid, fps) or {}), "calibration_validated": False}
                for tid, track in self.tracker.tracks.items()
                if track.positions and track.positions[0].get("class_id") == 0
            },
            "formation": self.tracker.get_formation_map(width, height),
            "positioning_evidence": {
                "status": "image_space_only",
                "provenance": "derived",
                "coordinate_space": "normalized_image",
                "pitch_coordinates": "unavailable",
                "physical_distances_and_speeds": "unavailable",
                "note": "Broadcast pitch landmarks were not independently validated; positions are normalized image coordinates only.",
            },
            "team_assignment": team_assignment_info,
            "calibration": {"validated": False, "is_calibrated": False, "status": "not_validated"},
            "confirmed_identities": {},
            "events": self.event_extractor.get_timeline(),
            "event_counts": self._count_events(),
            "ball_evidence": self.event_extractor.get_ball_evidence(),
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

    def _build_replay_artifact(self, video_info: Optional[dict] = None, analysis_info: Optional[dict] = None) -> Optional[dict]:
        """Build the compact replay artifact without changing run semantics."""
        if not self._replay_frame_observations:
            return None
        tracks = []
        for tid, track in self.tracker.tracks.items():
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
            calibration={"is_calibrated": False, "validated": False, "status": "not_validated"},
            confirmed_identities={},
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
            t for t in self.tracker.tracks.values()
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

    async def analyze_video_async(self, video_path: str, team_assignment: str = "position") -> dict:
        """Async wrapper for analyze_video. Runs in thread pool for non-blocking API."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.analyze_video, video_path, team_assignment)

    async def analyze_frame_async(self, frame, frame_number: int = 0, timestamp: float = 0.0, fps: float = 25.0) -> dict:
        """Async wrapper for analyze_frame."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.analyze_frame, frame, frame_number, timestamp, fps)
