import pytest

from db.replay_artifact import build_replay_artifact, validate_replay_artifact


@pytest.mark.parametrize("input_x,expected_x,input_y,expected_y", [
    (-52.5, 0.0, -34.0, 0.0),
    (-26.25, 0.25, -17.0, 0.25),
    (0.0, 0.5, 0.0, 0.5),
    (26.25, 0.75, 17.0, 0.75),
    (52.5, 1.0, 34.0, 1.0),
])
def test_centered_meters_convert_to_pitch_unit_square(input_x, expected_x, input_y, expected_y):
    replay = build_replay_artifact(
        match_id="m", run_id="r",
        observations_by_frame=[{
            "timestamp": 1.0, "frame": 1, "track_id": 1,
            "pitch": {"x": input_x, "y": input_y}, "provenance": "homography",
        }],
        tracks=[], calibration={"validated": True},
    )
    observation = replay["observations"][0]
    assert observation["pitch"]["x"] == pytest.approx(expected_x, abs=1e-5)
    assert observation["pitch"]["y"] == pytest.approx(expected_y, abs=1e-5)
    validate_replay_artifact(replay)
