"""Minimal replay contract for tracked match motion.

Stores per-observation normalized coordinates plus calibration and identity
metadata inside the existing run artifact. This intentionally does not create a
new database table, pipeline, or reporting layer.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence
from datetime import datetime, timezone
from copy import deepcopy

REPLAY_SCHEMA_VERSION = "1.0"
DEFAULT_MAX_INTERPOLATION_GAP_SEC = 1.0


def _rounded(value: Any, digits: int = 5) -> Optional[float]:
    try:
        if value is None:
            return None
        return round(float(value), digits)
    except (TypeError, ValueError):
        return None


DEFAULT_PITCH_LENGTH_M = 105.0
DEFAULT_PITCH_WIDTH_M = 68.0


def _normalized_pitch(value: Optional[float], extent: float) -> Optional[float]:
    """Centred metres (-extent/2..extent/2) -> 0..1 along that pitch axis."""
    try:
        v = float(value)
        extent = float(extent)
    except (TypeError, ValueError):
        return None
    if extent <= 0 or not -extent / 2 <= v <= extent / 2:
        return None
    return round((v + extent / 2) / extent, 5)


def _normalized_pitch_x(value: Optional[float], length_m: float = DEFAULT_PITCH_LENGTH_M) -> Optional[float]:
    """Centred metres along the length -> 0..1 (default pitch 105 m)."""
    return _normalized_pitch(value, length_m)


def _normalized_pitch_y(value: Optional[float], width_m: float = DEFAULT_PITCH_WIDTH_M) -> Optional[float]:
    """Centred metres across the width -> 0..1 (default pitch 68 m)."""
    return _normalized_pitch(value, width_m)


def build_replay_artifact(
    *,
    match_id: str,
    run_id: str,
    observations_by_frame: Sequence[dict],
    tracks: list[dict],
    calibration: Optional[dict],
    confirmed_identities: Optional[Dict[str, int]] = None,
    max_interpolation_gap_sec: float = DEFAULT_MAX_INTERPOLATION_GAP_SEC,
    pitch_length_m: float = DEFAULT_PITCH_LENGTH_M,
    pitch_width_m: float = DEFAULT_PITCH_WIDTH_M,
) -> dict:
    """Build a compact replay artifact from the existing frame observations.

    Observation ``pitch`` values are centred metres on a pitch of
    ``pitch_length_m`` x ``pitch_width_m`` (the analysis' configured size);
    they are stored as 0..1 fractions of that pitch, and the size is recorded.
    """
    normalized: List[dict] = []
    for obs in observations_by_frame or []:
        timestamp = _rounded(obs.get("timestamp") if obs.get("timestamp") is not None else obs.get("timestamp_sec"), 3)
        if timestamp is None:
            continue
        row: dict = {
            "timestamp_sec": timestamp,
            "frame_index": _rounded(obs.get("frame") if obs.get("frame") is not None else obs.get("frame_index"), 0),
            "track_id": None,
            "player_id": None,
            "team": None,
            "confidence": _rounded(obs.get("confidence"), 4),
            "provenance": "unknown",
            "pitch": None,
            "image": None,
            "class_id": None,
            "calibration_applied": False,
        }
        if obs.get("track_id") is not None:
            row["track_id"] = int(obs["track_id"])
        if obs.get("player_id") is not None and confirmed_identities and str(obs["track_id"]) in confirmed_identities:
            row["player_id"] = int(confirmed_identities[str(obs["track_id"])])
        row["team"] = _rounded(obs.get("team"), 0)
        row["class_id"] = _rounded(obs.get("class_id"), 0)
        pitch = obs.get("pitch")
        if isinstance(pitch, dict) and pitch.get("x") is not None and pitch.get("y") is not None:
            x = _normalized_pitch_x(pitch["x"], pitch_length_m)
            y = _normalized_pitch_y(pitch["y"], pitch_width_m)
            if x is not None and y is not None:
                row["pitch"] = {"x": x, "y": y}
                row["calibration_applied"] = True
        image = obs.get("image")
        if isinstance(image, dict) and image.get("x") is not None:
            row["image"] = {
                "x": _rounded(image["x"]),
                "y": _rounded(image.get("y"), 6),
                "width": _rounded(image.get("width"), 0),
                "height": _rounded(image.get("height"), 0),
            }
        prov = str(obs.get("provenance") or "unknown")
        if pitch is not None:
            prov = "calibrated_" + prov
        elif image is not None:
            prov = "image_space_" + prov
        row["provenance"] = prov
        normalized.append(row)
    if any(a.get("timestamp_sec") is None for a in normalized):
        raise ValueError("all replay observations require timestamp_sec")
    normalized.sort(key=lambda ob: (ob["timestamp_sec"], ob["track_id"] is None, ob["track_id"] or -1))
    timestamps = [ob["timestamp_sec"] for ob in normalized]
    if any(b < a for a, b in zip(timestamps, timestamps[1:])):
        raise ValueError("replay observations are not ascending by timestamp_sec")

    calibration_payload = deepcopy(calibration or {"is_calibrated": False, "validated": False, "status": "not_validated"})

    return {
        "replay_schema_version": REPLAY_SCHEMA_VERSION,
        "match_id": str(match_id),
        "run_id": str(run_id),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "observations": normalized,
        "tracks": deepcopy(tracks or []),
        "calibration": calibration_payload,
        "confirmed_identities": deepcopy(confirmed_identities or {}),
        "max_interpolation_gap_sec": float(max_interpolation_gap_sec),
        "pitch_length_m": float(pitch_length_m),
        "pitch_width_m": float(pitch_width_m),
        "pitch_coordinate_space": "fraction_of_pitch: x=0 goal A .. 1 goal B, y=0 .. 1 across",
        "provenance": "real_tracking_replay",
    }


def validate_replay_artifact(artifact: Dict[str, Any]) -> None:
    """Validate the replay payload contract used by the dashboard."""
    if not isinstance(artifact, dict):
        raise ValueError("replay artifact must be a JSON object")
    missing = [key for key in (
        "replay_schema_version", "match_id", "run_id", "created_at", "observations", "tracks", "calibration",
        "confirmed_identities", "max_interpolation_gap_sec", "provenance") if key not in artifact]
    if missing:
        raise ValueError(f"replay artifact missing required fields: {', '.join(missing)}")
    if artifact["replay_schema_version"] != REPLAY_SCHEMA_VERSION:
        raise ValueError("unsupported replay schema version")
    timestamps: List[float] = []
    for index, item in enumerate(artifact["observations"]):
        if not isinstance(item, dict):
            raise ValueError(f"observation {index} is not an object")
        timestamp = item.get("timestamp_sec")
        if timestamp is None:
            raise ValueError(f"observation {index} has no timestamp_sec")
        timestamps.append(float(timestamp))
    if any(b < a for a, b in zip(timestamps, timestamps[1:])):
        raise ValueError("replay timestamps are not ascending")
    for index, item in enumerate(artifact["observations"]):
        image = item.get("image")
        if not image:
            continue
        x, y = image.get("x"), image.get("y")
        if x is not None and not 0.0 <= float(x) <= 1.0:
            raise ValueError(f"observation {index} has image x outside 0..1")
        if y is not None and not 0.0 <= float(y) <= 1.0:
            raise ValueError(f"observation {index} has image y outside 0..1")
        if image.get("width") is not None and float(image["width"]) <= 0:
            raise ValueError(f"observation {index} has invalid image width")
        if image.get("height") is not None and float(image["height"]) <= 0:
            raise ValueError(f"observation {index} has invalid image height")

    coordinates = sum(1 for ob in artifact["observations"] if isinstance(ob.get("pitch"), dict))
    missing_coordinates = len(artifact["observations"]) - coordinates
    artifact["coordinates_count"] = coordinates
    artifact["missing_positions_count"] = missing_coordinates
    if artifact["calibration"].get("validated") is not True and coordinates:
        raise ValueError("uncalibrated replay must not expose pitch coordinates")


def normalize_replay_artifact(artifact: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Normalize the persisted replay artifact without changing real observations."""
    if not isinstance(artifact, dict):
        return None

    # A run artifact can contain the replay payload at the top level, or nested
    # inside the compatibility analysis_data container. Preserve frame-derived
    # data and fill only the pending IDs from the durable run artifact.
    replay = artifact.get("replay_artifact")
    if not isinstance(replay, dict):
        nested = artifact.get("analysis_data")
        if isinstance(nested, dict) and isinstance(nested.get("replay_artifact"), dict):
            replay = nested.get("replay_artifact")
        elif isinstance(nested, dict) and nested.get("replay_schema_version"):
            replay = nested
        else:
            replay = artifact

    result = deepcopy(replay)
    result["match_id"] = result.get("match_id") if result.get("match_id") not in (None, "pending") else artifact.get("match_id")
    result["run_id"] = result.get("run_id") if result.get("run_id") not in (None, "pending") else artifact.get("run_id")
    confirmed = result.get("confirmed_identities") if result.get("confirmed_identities") is not None else artefact_confirmed_identities(artifact)
    result["confirmed_identities"] = deepcopy(confirmed or {})
    result["calibration"] = deepcopy(result.get("calibration") or {"validated": False, "is_calibrated": False, "status": "missing"})
    return result


def artefact_confirmed_identities(artifact: Optional[Dict[str, Any]]) -> Optional[Dict[str, int]]:
    """Resolve confirmed identities at the run-artifact level."""
    if not isinstance(artifact, dict):
        return None
    if isinstance(artifact.get("confirmed_identities"), dict):
        return deepcopy(artifact["confirmed_identities"])
    nested = artifact.get("analysis_data")
    if isinstance(nested, dict) and isinstance(nested.get("confirmed_identities"), dict):
        return deepcopy(nested.get("confirmed_identities"))
    return None


def find_replay_artifact(rows: Sequence[Any], run_id: str) -> Optional[dict]:
    """Find the latest complete replay payload by run_id."""
    candidates = []
    for row in rows or []:
        payload = (row or {}).get("analysis_data") if isinstance(row, dict) else None
        if not isinstance(payload, dict):
            continue
        replay = payload.get("replay_artifact")
        if isinstance(replay, dict) and replay.get("run_id") == run_id:
            candidates.append(replay)
    return sorted(candidates, key=lambda a: a.get("created_at") or "")[-1] if candidates else None


def find_latest_replay_for_match(rows: Sequence[Any], match_id: str) -> Optional[dict]:
    """Return the newest replay artifact persisted for one match."""
    candidates = []
    for row in rows or []:
        payload = (row or {}).get("analysis_data") if isinstance(row, dict) else None
        if not isinstance(payload, dict):
            continue
        if str(payload.get("match_id")) != str(match_id):
            continue
        replay = payload.get("replay_artifact")
        if isinstance(replay, dict):
            candidates.append(replay)
    return sorted(candidates, key=lambda a: a.get("created_at") or "")[-1] if candidates else None


def safe_player_label(track_id: int, player_id: Optional[int]) -> str:
    """Show confirmed identity only after explicit confirmation."""
    return f"P{player_id}" if player_id is not None else f"Track #{track_id}"
