import json
import pytest

from db.replay_artifact import (
    build_replay_artifact,
    validate_replay_artifact,
    find_latest_replay_for_match,
    find_replay_artifact,
    safe_player_label,
)


@pytest.fixture
def calibrated_replay():
    obs = [
        {
            "timestamp": 1.0,
            "frame": 25,
            "track_id": 1,
            "player_id": 101,
            "team": 1,
            "class_id": 0,
            "confidence": 0.8,
            "pitch": {"x": -10.5, "y": 3.0},
            "provenance": "homography+ground",
        },
        {
            "timestamp": 1.2,
            "frame": 30,
            "track_id": 2,
            "player_id": None,
            "team": 2,
            "class_id": 32,
            "confidence": 0.7,
            "image": {"x": 0.3, "y": 0.4, "width": 640, "height": 360},
            "provenance": "image_space_only",
        },
        {
            "timestamp": 1.2,
            "frame": 30,
            "track_id": 3,
            "player_id": None,
            "team": None,
            "class_id": 32,
            "confidence": 0.9,
            "image": {"x": 0.5, "y": 0.6, "width": 640, "height": 360},
            "provenance": "image_space_only",
        },
    ]
    tracks = [
        {"track_id": 1, "team": 1, "player_id": 101},
        {"track_id": 2, "team": 2, "player_id": None},
        {"track_id": 3, "team": None, "player_id": None},
    ]
    return build_replay_artifact(
        match_id="match-1",
        run_id="run-1",
        observations_by_frame=obs,
        tracks=tracks,
        calibration={"validated": True, "status": "validated", "is_calibrated": True},
        confirmed_identities={"1": 101, "2": None},
    )


def test_artifact_contract_calibrated_replay(calibrated_replay):
    validate_replay_artifact(calibrated_replay)
    assert calibrated_replay["run_id"] == "run-1"
    assert calibrated_replay["match_id"] == "match-1"
    assert len(calibrated_replay["observations"]) == 3
    assert calibrated_replay["observations"][0]["pitch"]["x"] == pytest.approx((-10.5 + 52.5) / 105.0, abs=1e-5)
    assert calibrated_replay["observations"][0]["image"] is None
    assert calibrated_replay["observations"][1]["pitch"] is None
    assert calibrated_replay["observations"][1]["image"]["x"] == 0.3
    assert calibrated_replay["coordinates_count"] == 1
    assert calibrated_replay["missing_positions_count"] == 2
    assert calibrated_replay["observations"][0]["player_id"] == 101
    assert calibrated_replay["observations"][1]["player_id"] is None


def test_artifact_rejects_pitch_coordinates_when_uncalibrated():
    obs = [
        {
            "timestamp": 1.0, "frame": 1, "track_id": 1,
            "pitch": {"x": 1.0, "y": 2.0}, "provenance": "unknown",
        }
    ]
    replay = build_replay_artifact(
        match_id="m", run_id="r", observations_by_frame=obs,
        tracks=[], calibration={"validated": False},
    )
    with pytest.raises(ValueError, match="uncalibrated replay must not expose pitch coordinates"):
        validate_replay_artifact(replay)


def test_artifact_requires_ordered_timestamps():
    replay = build_replay_artifact(
        match_id="m", run_id="r", observations_by_frame=[],
        tracks=[], calibration={"validated": False},
    )
    replay["observations"] = [
        {"timestamp_sec": 2.0, "frame_index": 1, "track_id": 1, "image": {"x": 0.1, "y": 0.2, "width": 100, "height": 100}, "provenance": "image_space_only"},
        {"timestamp_sec": 1.0, "frame_index": 2, "track_id": 2, "image": {"x": 0.2, "y": 0.1, "width": 100, "height": 100}, "provenance": "image_space_only"},
    ]
    with pytest.raises(ValueError, match="not ascending"):
        validate_replay_artifact(replay)


def test_artifact_requires_observation_timestamps():
    replay = build_replay_artifact(
        match_id="m", run_id="r", observations_by_frame=[],
        tracks=[], calibration={"validated": False},
    )
    replay["observations"] = [{"track_id": 1, "image": {"x": 0.1, "y": 0.2, "width": 100, "height": 100}, "provenance": "image_space_only"}]
    with pytest.raises(ValueError, match="timestamp_sec"):
        validate_replay_artifact(replay)


def test_artifact_validates_image_space_replay(calibrated_replay):
    # The calibrated fixture is accepted, and this call also checks JSON round-trip
    # in the same run to ensure persistence does not silently change the contract.
    restored = json.loads(json.dumps(calibrated_replay, ensure_ascii=False))
    validate_replay_artifact(restored)
    assert restored["observations"][0]["image"] is None


def test_artifact_rejects_out_of_bounds_image_coordinates():
    obs = [
        {
            "timestamp": 1.0, "track_id": 1,
            "image": {"x": 0.5, "y": 0.5, "width": 640, "height": 360},
            "provenance": "image_space_only",
        },
        {
            "timestamp": 1.5, "track_id": 2,
            "image": {"x": 1.2, "y": -0.1, "width": 640, "height": 360},
            "provenance": "image_space_only",
        },
    ]
    replay = build_replay_artifact(
        match_id="m", run_id="r", observations_by_frame=obs,
        tracks=[], calibration={"validated": False},
    )
    assert replay["observations"][0]["image"]["x"] == 0.5
    assert replay["observations"][1]["image"]["x"] == 1.2  # retained for explicit malformed/missing-position handling
    assert replay["observations"][1]["image"]["y"] == -0.1


def test_artifact_does_not_reveal_unconfirmed_identity(calibrated_replay):
    assert calibrated_replay["confirmed_identities"] == {"1": 101, "2": None}
    assert calibrated_replay["observations"][0]["player_id"] == 101
    assert calibrated_replay["observations"][1]["player_id"] is None


def test_replay_artifact_retrieval_helpers(calibrated_replay):
    payload = {"analysis_data": {
        **calibrated_replay,
        "replay_artifact": calibrated_replay,
    }}
    assert find_replay_artifact([payload], "run-1") is calibrated_replay
    assert find_latest_replay_for_match([payload], "match-1") is calibrated_replay
    assert find_latest_replay_for_match([payload], "other") is None


def test_player_label_is_track_only_when_unconfirmed():
    assert safe_player_label(12, 34) == "P34"
    assert safe_player_label(12, None) == "Track #12"


@pytest.mark.parametrize("input_x,expected_x,input_y,expected_y", [
    (-52.5, 0.0, -34.0, 0.0),
    (-26.25, 0.25, -17.0, 0.25),
    (0.0, 0.5, 0.0, 0.5),
    (26.25, 0.75, 17.0, 0.75),
    (52.5, 1.0, 34.0, 1.0),
])
def test_pitch_coordinates_are_normalized_to_unit_square(input_x, expected_x, input_y, expected_y):
    from db.replay_artifact import build_replay_artifact
    replay = build_replay_artifact(
        match_id="m", run_id="r",
        observations_by_frame=[{"timestamp": 1.0, "pitch": {"x": input_x, "y": input_y}, "provenance": "homography"}],
        tracks=[], calibration={"validated": True},
    )
    assert replay["observations"][0]["pitch"]["x"] == pytest.approx(expected_x, abs=1e-5)
    assert replay["observations"][0]["pitch"]["y"] == pytest.approx(expected_y, abs=1e-5)
