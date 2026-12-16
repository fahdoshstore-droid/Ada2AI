"""Replay coordinates use the analysed pitch's size, not a fixed 105x68."""
import pytest

from db.replay_artifact import build_replay_artifact, validate_replay_artifact


def _obs(x, y):
    return [{"timestamp": 0.0, "frame": 0, "track_id": 1, "pitch": {"x": x, "y": y},
             "image": {"x": 0.5, "y": 0.5, "width": 640, "height": 360}}]


def _build(obs, **size):
    return build_replay_artifact(match_id="m", run_id="r", observations_by_frame=obs, tracks=[],
                                 calibration={"validated": True, "is_calibrated": True}, **size)


def test_default_pitch_is_105_by_68():
    a = _build(_obs(52.5, -34.0))
    assert a["observations"][0]["pitch"] == {"x": 1.0, "y": 0.0}
    assert a["pitch_length_m"] == 105.0 and a["pitch_width_m"] == 68.0


def test_smaller_pitch_is_normalised_with_its_own_size():
    # 100 x 64 pitch: the goal line is at +50 m, the touchline at +32 m.
    a = _build(_obs(50.0, 32.0), pitch_length_m=100.0, pitch_width_m=64.0)
    validate_replay_artifact(a)
    assert a["observations"][0]["pitch"] == {"x": 1.0, "y": 1.0}
    assert a["pitch_length_m"] == 100.0 and a["pitch_width_m"] == 64.0
    # Halfway on the right touchline-side quarter.
    b = _build(_obs(0.0, 16.0), pitch_length_m=100.0, pitch_width_m=64.0)
    assert b["observations"][0]["pitch"] == {"x": 0.5, "y": pytest.approx(0.75)}


def test_off_pitch_point_has_no_pitch_coordinate():
    a = _build(_obs(51.0, 0.0), pitch_length_m=100.0, pitch_width_m=64.0)
    assert a["observations"][0]["pitch"] is None
