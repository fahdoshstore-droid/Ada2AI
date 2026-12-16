"""Phase 1 foundations: pitch coordinates, team clustering, possession.

All inputs are synthetic with known ground truth, so each test checks the
geometry/logic itself rather than detector quality.
"""
import math

import numpy as np
import pytest

from vision_core.config import COCOClasses, VisionConfig
from vision_core.detector import Detection
from vision_core.events import EventExtractor
from vision_core.pitch import (
    CALIBRATED,
    NOT_AVAILABLE,
    MatchOrientation,
    PitchCalibrationSet,
    PitchGeometry,
    extract_pitch_line_segments,
    fit_pitch_homography,
)
from vision_core.possession import CONTROLLED, LOOSE, UNKNOWN, PlayerObs, PossessionTracker
from vision_core.team_classifier import KitColourTeamClassifier
from vision_core.tracker import SportsTracker, TrackState

GEO = PitchGeometry(105.0, 68.0)

# A plausible broadcast-like perspective: canonical metres -> image pixels.
H_TRUE = np.array([
    [14.0, -3.0, 220.0],
    [0.5, 6.0, 120.0],
    [0.0, -0.004, 1.0],
])
H_INV = np.linalg.inv(H_TRUE)


def to_image(X, Y):
    v = H_TRUE @ [X, Y, 1.0]
    return [float(v[0] / v[2]), float(v[1] / v[2])]


def to_pitch(x, y):
    v = H_INV @ [x, y, 1.0]
    return (float(v[0] / v[2]), float(v[1] / v[2]))


def line_obs(name, t1=0.2, t2=0.8):
    (a, b) = GEO.lines()[name]
    p1 = to_image(a[0] + t1 * (b[0] - a[0]), a[1] + t1 * (b[1] - a[1]))
    p2 = to_image(a[0] + t2 * (b[0] - a[0]), a[1] + t2 * (b[1] - a[1]))
    return {"image": [p1, p2], "line": name}


LINES = ["halfway_line", "touchline_y0", "touchline_yW", "penalty_box_xL_front",
         "goal_line_xL", "penalty_box_xL_side_low"]


# ─────────────────────────────── 1. pitch coordinates ───────────────────────
def test_homography_from_labelled_lines_recovers_metres():
    cal = fit_pitch_homography(GEO, lines=[line_obs(n) for n in LINES])
    assert cal.status == CALIBRATED and cal.validated
    assert cal.mean_residual_m < 0.01
    for X, Y in [(10, 5), (52.5, 34), (90, 60), (70, 20)]:
        got = cal.project(*to_image(X, Y))
        assert got == pytest.approx((X, Y), abs=0.05)


def test_homography_mixes_points_and_lines():
    cal = fit_pitch_homography(
        GEO,
        points=[{"image": to_image(52.5, 34), "landmark": "centre_spot"},
                {"image": to_image(105, 0), "landmark": "corner_xL_y0"}],
        lines=[line_obs("halfway_line"), line_obs("touchline_yW"), line_obs("goal_line_xL")],
    )
    assert cal.validated
    assert cal.project(*to_image(80, 40)) == pytest.approx((80, 40), abs=0.05)


def test_too_few_correspondences_is_not_available_not_numbers():
    cal = fit_pitch_homography(GEO, lines=[line_obs(n) for n in LINES[:4]])
    assert cal.status == NOT_AVAILABLE
    assert "need at least" in cal.reason
    assert cal.project(400, 300) is None


def test_mislabelled_line_fails_residual_check():
    bad = [line_obs(n) for n in LINES]
    bad[3]["line"] = "penalty_box_x0_front"  # wrong end of the pitch
    cal = fit_pitch_homography(GEO, lines=bad)
    assert cal.status == NOT_AVAILABLE
    assert cal.project(*to_image(50, 30)) is None


def test_parallel_lines_only_are_degenerate():
    lines = [line_obs(n) for n in ["halfway_line", "goal_line_xL", "penalty_box_xL_front",
                                   "goal_area_xL_front", "goal_line_x0"]]
    cal = fit_pitch_homography(GEO, lines=lines)
    assert not cal.validated


def test_off_pitch_point_and_uncovered_frames_return_none():
    spec = {"segments": [{"frame_start": 0, "frame_end": 99, "lines": [line_obs(n) for n in LINES]}]}
    cset = PitchCalibrationSet.from_config(GEO, spec)
    assert cset.validated and cset.status == CALIBRATED
    assert cset.project(10, *to_image(60, 30)) == pytest.approx((60, 30), abs=0.05)
    assert cset.project(150, *to_image(60, 30)) is None        # camera moved: no calibration
    assert cset.project(10, *to_image(60, 120)) is None        # 50 m outside the touchline


def test_no_calibration_reports_reason():
    cset = PitchCalibrationSet.from_config(GEO, None)
    assert not cset.validated
    assert cset.to_dict()["status"] == NOT_AVAILABLE
    assert cset.reason


def test_pitch_dimensions_come_from_settings(monkeypatch):
    monkeypatch.setenv("PITCH_LENGTH_M", "100")
    monkeypatch.setenv("PITCH_WIDTH_M", "64")
    cfg = VisionConfig()
    assert (cfg.pitch_length_m, cfg.pitch_width_m) == (100.0, 64.0)
    geo = PitchGeometry(cfg.pitch_length_m, cfg.pitch_width_m)
    assert geo.lines()["goal_line_xL"][0] == (100.0, 0.0)
    assert geo.landmarks()["centre_spot"] == (50.0, 32.0)
    with pytest.raises(ValueError):
        VisionConfig(pitch_length_m=60, pitch_width_m=70)


def test_team_frame_convention_and_half_time_flip():
    o = MatchOrientation(GEO, second_half_start_seconds=2700, team1_attacks_positive_x_first_half=True)
    # Team 1, first half, attacks X=L: identity.
    assert o.to_team_frame(1, 1, 10, 5) == (10, 5)
    # Team 2 attacks X=0: own goal (X=L) -> x=0; left touchline facing X=0 is Y=W.
    assert o.to_team_frame(2, 1, 105, 68) == pytest.approx((0, 0))
    assert o.to_team_frame(2, 1, 0, 34) == pytest.approx((105, 34))
    # Second half flips.
    assert o.period_of(2800) == 2
    assert o.to_team_frame(1, 2, 10, 5) == pytest.approx((95, 63))
    assert o.to_team_frame(None, 1, 10, 5) is None


def test_orientation_inferred_from_positions_and_flipped():
    o = MatchOrientation(GEO, second_half_start_seconds=100.0)
    samples = [(1, 1, 30.0)] * 25 + [(2, 1, 70.0)] * 25
    o.infer(samples)
    assert o.attacks_positive_x(1, 1) is True       # team 1 sits near X=0
    assert o.attacks_positive_x(1, 2) is False      # flipped after half-time
    assert o.to_dict()["periods"]["1"]["provenance"] == "inferred_from_positions"


def test_orientation_unknown_when_teams_not_separated():
    o = MatchOrientation(GEO)
    o.infer([(1, 1, 50.0)] * 30 + [(2, 1, 51.0)] * 30)
    assert o.attacks_positive_x(1, 1) is None


def test_line_segment_extraction_finds_white_lines_on_grass():
    frame = np.zeros((360, 640, 3), np.uint8)
    frame[:] = (40, 140, 40)
    frame[100:104, 50:600] = (240, 240, 240)
    segs = extract_pitch_line_segments(frame)
    assert segs and any(abs(s[1] - s[3]) < 5 and abs(s[2] - s[0]) > 300 for s in segs)


# ─────────────────────────────── speed / distance ───────────────────────────
def _det(tid, bbox, cls=COCOClasses.PERSON, conf=0.9):
    return Detection(bbox=list(bbox), confidence=conf, class_id=cls, track_id=tid)


def test_speed_and_distance_only_from_pitch_metres():
    rng = np.random.RandomState(0)
    tracker = SportsTracker(VisionConfig())
    fps, speed = 25.0, 5.0
    for f in range(101):  # 4 s at 5 m/s along X -> 20 m
        t = f / fps
        X = 20.0 + speed * t + rng.normal(0, 0.15)   # foot-point jitter
        Y = 30.0 + rng.normal(0, 0.15)
        tracker.update_from_results([_det(1, [0, 0, 10, 30])], f, t, fps, {1: (X, Y)})
    s = tracker.get_track_summary(1, fps)
    assert s["physical_metrics"]["status"] == "AVAILABLE"
    assert s["physical_metrics"]["distance_m"] == pytest.approx(20.0, rel=0.1)
    assert s["average_speed_mps"] == pytest.approx(speed, rel=0.1)
    assert s["max_speed_mps"] < 7.0  # jitter must not create fake sprints


def test_no_pitch_coordinates_means_not_available():
    tracker = SportsTracker(VisionConfig())
    for f in range(50):
        tracker.update_from_results([_det(1, [f * 10, 0, f * 10 + 10, 30])], f, f / 25, 25.0)
    s = tracker.get_track_summary(1, 25.0)
    assert s["physical_metrics"]["status"] == "NOT_AVAILABLE"
    assert s["physical_metrics"]["distance_m"] is None
    assert s["total_distance_meters"] == 0.0 and s["max_speed_mps"] == 0.0
    assert tracker.tracks[1].velocities == []


def test_teleport_from_id_switch_is_dropped():
    tracker = SportsTracker(VisionConfig())
    for f in range(30):
        X = 10.0 if f < 15 else 60.0   # 50 m jump in one frame
        tracker.update_from_results([_det(1, [0, 0, 10, 30])], f, f / 25, 25.0, {1: (X, 30.0)})
    s = tracker.get_track_summary(1, 25.0)
    assert all(v["speed"] <= 12.5 for v in tracker.tracks[1].velocities)
    assert (s["physical_metrics"]["distance_m"] or 0.0) < 5.0


# ─────────────────────────────── 2. team clustering ─────────────────────────
def _kit_frame(colour, rng):
    f = np.zeros((120, 60, 3), np.uint8)
    f[:] = (40, 140, 40)                                  # grass
    f[10:110, 10:50] = np.clip(np.array(colour) + rng.randint(-15, 15, 3), 0, 255)
    return f


def _feed(clf, kits, rng, t0=0.0, start_tid=0, n_obs=4):
    truth, tid = {}, start_tid
    for kit, (colour, n) in kits.items():
        for _ in range(n):
            tid += 1
            truth[tid] = kit
            for k in range(n_obs):
                clf.add_detection(_kit_frame(colour, rng), [10, 10, 50, 110], tid, t0 + k)
    return truth


def test_clusters_any_two_kits_and_excludes_referee_and_keepers():
    rng = np.random.RandomState(3)
    clf = KitColourTeamClassifier()
    kits = {"blue": ((200, 60, 20), 10), "yellow": ((20, 220, 240), 10),
            "referee": ((15, 15, 15), 1), "gk_a": ((180, 40, 200), 1), "gk_b": ((0, 120, 255), 1)}
    truth = _feed(clf, kits, rng)
    assignments, info = clf.classify()
    assert info["status"] == "CLUSTERED"
    blue = {assignments.get(t) for t, k in truth.items() if k == "blue"}
    yellow = {assignments.get(t) for t, k in truth.items() if k == "yellow"}
    assert len(blue) == 1 and len(yellow) == 1 and blue != yellow and None not in blue | yellow
    for t, k in truth.items():
        if k in ("referee", "gk_a", "gk_b"):
            assert t not in assignments and clf.roles[t] == "other"
    assert info["other_count"] == 3


def test_fit_window_uses_opening_minutes_and_assigns_later_tracks():
    rng = np.random.RandomState(4)
    clf = KitColourTeamClassifier(fit_window_seconds=60)
    early = _feed(clf, {"red": ((30, 30, 210), 8), "white": ((235, 235, 235), 8)}, rng, t0=0)
    late = _feed(clf, {"red": ((30, 30, 210), 2), "white": ((235, 235, 235), 2)}, rng,
                 t0=3000, start_tid=100)
    assignments, info = clf.classify()
    assert info["tracks_fitted"] == 16          # only the opening window
    red_team = assignments[next(t for t, k in early.items() if k == "red")]
    for t, k in late.items():
        assert assignments[t] == (red_team if k == "red" else 3 - red_team)


def test_classifier_is_deterministic():
    def run():
        rng = np.random.RandomState(7)
        clf = KitColourTeamClassifier()
        _feed(clf, {"a": ((120, 30, 30), 9), "b": ((30, 30, 120), 9)}, rng)
        return clf.classify()[0]
    assert run() == run()


def test_single_kit_gives_unknown_teams_not_position_guess():
    rng = np.random.RandomState(5)
    clf = KitColourTeamClassifier()
    _feed(clf, {"same": ((200, 60, 20), 12)}, rng)
    assignments, info = clf.classify()
    assert assignments == {}
    assert info["status"] == "NOT_AVAILABLE" and info["fallback_used"] is False


# ─────────────────────────────── 3. possession ──────────────────────────────
def test_possession_holder_loose_unknown_and_referee_excluded():
    pt = PossessionTracker(space="pitch", confirm_frames=2)
    a, ref = PlayerObs(1, 1, (50, 30)), PlayerObs(9, None, (50.2, 30), role="other")
    s, _ = pt.update(0, 0.00, (50.1, 30), [a, ref])
    assert s.status == LOOSE                       # not yet confirmed
    s, _ = pt.update(1, 0.04, (50.1, 30), [a, ref])
    assert (s.status, s.track_id, s.team) == (CONTROLLED, 1, 1)
    s, _ = pt.update(2, 0.08, None, [a])
    assert s.status == UNKNOWN and s.last_track_id == 1
    s, closed = pt.update(3, 0.12, (60, 30), [a])
    assert s.status == LOOSE and s.last_team == 1 and closed.track_id == 1
    assert pt.holder_at(1).track_id == 1


class _Track:
    def __init__(self, team, role="team"):
        self.team, self.role = team, role


def _play(ext, frames, teams, fps=25.0, projector_on=True):
    """frames: list of (players {tid: (X, Y)}, ball (X, Y) or None)."""
    # Pitch-mode test harness: image pixel == canonical metre * 10.
    proj = (lambda x, y: (x / 10.0, y / 10.0)) if projector_on else None
    for i, (players, ball) in enumerate(frames):
        dets = [_det(tid, [X * 10 - 5, Y * 10 - 20, X * 10 + 5, Y * 10]) for tid, (X, Y) in players.items()]
        if ball is not None:
            dets.append(_det(-1, [ball[0] * 10 - 1, ball[1] * 10 - 2, ball[0] * 10 + 1, ball[1] * 10],
                             cls=COCOClasses.SPORTS_BALL))
        ext.process_frame(i, i / fps, dets, teams, 1050, 680, projector=proj)
    ext.finalize({})


def _pitch_extractor(orientation=None):
    ext = EventExtractor(VisionConfig())
    ext.configure(GEO, orientation)
    return ext


def _pass_frames(receiver):
    frames = []
    for i in range(20):                            # A holds at x=40 (0.8 s)
        frames.append(({1: (40, 30), 2: (60, 30), 3: (60, 33)}, (40.3, 30)))
    for i in range(1, 11):                         # ball travels 20 m
        frames.append(({1: (40, 30), 2: (60, 30), 3: (60, 33)}, (40 + 2 * i, 30)))
    for i in range(20):                            # receiver controls
        frames.append(({1: (40, 30), 2: (60, 30), 3: (60, 33)},
                       (60.3, 30) if receiver == 2 else (60.3, 33)))
    return frames


def test_pass_successful_when_receiver_is_teammate():
    ext = _pitch_extractor()
    _play(ext, _pass_frames(receiver=2), {1: _Track(1), 2: _Track(1), 3: _Track(2)})
    passes = ext.get_events("pass")
    assert len(passes) == 1
    p = passes[0]
    assert p["metadata"]["outcome"] == "successful"
    assert [a["track_id"] for a in p["actors"]] == [1, 2]
    assert p["metadata"]["distance"] == pytest.approx(20.0, abs=0.5)
    assert ext.get_pass_summary()["1"]["successful"] == 1


def test_pass_failed_when_opponent_receives():
    ext = _pitch_extractor()
    _play(ext, _pass_frames(receiver=3), {1: _Track(1), 2: _Track(1), 3: _Track(2)})
    p = ext.get_events("pass")[0]
    assert p["metadata"]["outcome"] == "failed"
    assert p["actors"][1]["role"] == "interceptor" and p["actors"][1]["team"] == 2


def test_pass_outcome_unknown_without_teams():
    ext = _pitch_extractor()
    _play(ext, _pass_frames(receiver=2), {})
    assert ext.get_events("pass")[0]["metadata"]["outcome"] == "unknown"


def test_tackle_without_ball_travel_is_dispossession_not_pass():
    ext = _pitch_extractor()
    frames = [({1: (40, 30), 3: (41.5, 30)}, (40.3, 30))] * 10 + \
             [({1: (40, 30), 3: (40.9, 30)}, (40.8, 30))] * 10
    _play(ext, frames, {1: _Track(1), 3: _Track(2)})
    assert ext.get_events("pass") == []
    d = ext.get_events("dispossession")
    assert len(d) == 1 and d[0]["actors"][1]["team"] == 2


def test_possession_events_carry_player_and_team():
    ext = _pitch_extractor()
    _play(ext, _pass_frames(receiver=2), {1: _Track(1), 2: _Track(1), 3: _Track(2)})
    holders = [(e["actors"][0]["track_id"], e["metadata"]["team"]) for e in ext.get_events("possession")]
    assert holders == [(1, 1), (2, 1)]
    poss = ext.get_possession()
    assert poss["space"] == "pitch" and poss["team_share"]["1"] == 1.0


def test_pressure_only_from_opponents():
    teams = {1: _Track(1), 2: _Track(1), 3: _Track(2), 9: _Track(None, role="other")}
    # Team-mate and referee close to the holder: no pressure.
    ext = _pitch_extractor()
    _play(ext, [({1: (40, 30), 2: (41, 30), 9: (40, 31)}, (40.2, 30))] * 15, teams)
    assert ext.get_events("pressure") == []
    # Opponent closes in: one pressure event, presser is the opponent only.
    ext = _pitch_extractor()
    frames = [({1: (40, 30), 2: (41, 30), 3: (50, 30)}, (40.2, 30))] * 5 + \
             [({1: (40, 30), 2: (41, 30), 3: (43, 30), 9: (40, 32)}, (40.2, 30))] * 10
    _play(ext, frames, teams)
    ev = ext.get_events("pressure")
    assert len(ev) == 1
    pressers = [a for a in ev[0]["actors"] if a["role"] == "presser"]
    assert [a["track_id"] for a in pressers] == [3]
    assert ev[0]["metadata"]["pressing_team"] == 2


def _shot_frames(target_y, speed_per_frame=0.8):
    frames = [({7: (80, 34)}, (80.3, 34))] * 6
    for i in range(1, 15):                          # 20 m/s at 25 fps
        frames.append(({7: (80, 34)}, (80.3 + speed_per_frame * i, 34 + (target_y - 34) * i / 30)))
    return frames


def test_shot_detected_when_ball_heads_into_goal_mouth():
    o = MatchOrientation(GEO, team1_attacks_positive_x_first_half=True)
    ext = _pitch_extractor(o)
    _play(ext, _shot_frames(target_y=35), {7: _Track(1)})
    shots = ext.get_events("shot")
    assert len(shots) == 1
    assert shots[0]["actors"][0]["track_id"] == 7
    assert shots[0]["metadata"]["target_goal"] == "X=L"
    assert shots[0]["metadata"]["team_frame_m"]["x"] > 80


def test_no_shot_when_ball_goes_wide_or_slow():
    ext = _pitch_extractor()
    _play(ext, _shot_frames(target_y=60), {7: _Track(1)})        # far outside the posts
    assert ext.get_events("shot") == []
    ext = _pitch_extractor()
    _play(ext, _shot_frames(target_y=34, speed_per_frame=0.2), {7: _Track(1)})  # 5 m/s
    assert ext.get_events("shot") == []


def test_no_shot_towards_own_goal():
    o = MatchOrientation(GEO, team1_attacks_positive_x_first_half=False)  # team 1 defends X=L
    ext = _pitch_extractor(o)
    _play(ext, _shot_frames(target_y=34), {7: _Track(1)})
    assert ext.get_events("shot") == []


def test_transition_on_halfway_crossing_with_hysteresis():
    o = MatchOrientation(GEO, team1_attacks_positive_x_first_half=True)
    ext = _pitch_extractor(o)
    frames = [({}, (45, 30))] * 3
    frames += [({}, (52.5 + (1 if i % 2 else -1), 30)) for i in range(10)]  # jitter on the line
    frames += [({}, (58, 30))] * 3
    _play(ext, frames, {})
    tr = ext.get_events("transition")
    assert len(tr) == 1 and tr[0]["metadata"]["direction"] == "toward_X=L"


def test_image_mode_withholds_pitch_events():
    ext = EventExtractor(VisionConfig())               # no calibration
    frames = [({7: (80, 34)}, (80.3, 34))] * 6 + [({7: (80, 34)}, (80 + 0.8 * i, 34)) for i in range(15)]
    _play(ext, frames, {7: _Track(1)}, projector_on=False)
    assert ext.get_events("shot") == [] and ext.get_events("transition") == []
    ev = ext.get_ball_evidence()
    assert ev["event_space"] == "image"
    assert set(ev["unavailable_events"]) == {"shot", "transition"}


def test_sprint_segments_from_pitch_velocities():
    tracker = SportsTracker(VisionConfig())
    for f in range(60):                                # 8 m/s for 2.4 s
        tracker.update_from_results([_det(5, [0, 0, 1, 1])], f, f / 25, 25.0, {5: (10 + 8 * f / 25, 30)})
    tracker.tracks[5].role = "team"
    ext = _pitch_extractor()
    ext.finalize(tracker.tracks)
    sprints = ext.get_events("sprint")
    assert len(sprints) == 1 and sprints[0]["metadata"]["speed_mps"] == pytest.approx(8.0, abs=0.3)


# ─────────────────────────────── pipeline wiring ────────────────────────────
class _Box:
    def __init__(self, tid, xyxy, cls):
        import torch
        self.id = torch.tensor([tid])
        self.xyxy = torch.tensor([xyxy], dtype=torch.float32)
        self.conf = torch.tensor([0.9])
        self.cls = torch.tensor([cls])


class _Result:
    def __init__(self, boxes, img):
        self.boxes, self.orig_img = boxes, img


class _FakeModel:
    """Yields synthetic tracked frames: 3 red + 3 white players, a ball."""

    def __init__(self, n_frames=50):
        self.n = n_frames

    def track(self, *args, **kwargs):
        for f in range(self.n):
            img = np.zeros((680, 1050, 3), np.uint8)
            img[:] = (40, 140, 40)
            boxes = []
            for i in range(6):
                X = 30 + 10 * i + 0.1 * f            # 2.5 m/s at 25 fps
                Y = 20 + 5 * i
                x, y = X * 10, Y * 10
                colour = (30, 30, 210) if i < 3 else (235, 235, 235)
                img[int(y) - 40:int(y), int(x) - 8:int(x) + 8] = colour
                boxes.append(_Box(i + 1, [x - 8, y - 40, x + 8, y], COCOClasses.PERSON))
            bx, by = (30 + 0.1 * f) * 10 + 3, 20 * 10
            boxes.append(_Box(99, [bx - 2, by - 4, bx + 2, by], COCOClasses.SPORTS_BALL))
            yield _Result(boxes, img)


@pytest.fixture
def video(tmp_path):
    import cv2
    path = str(tmp_path / "clip.mp4")
    w = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 25.0, (1050, 680))
    for _ in range(50):
        w.write(np.zeros((680, 1050, 3), np.uint8))
    w.release()
    return path


def _scaled_calibration():
    """Image pixel = canonical metre * 10 (top-down camera)."""
    pts = [("corner_x0_y0", (0, 0)), ("corner_xL_y0", (1050, 0)), ("corner_x0_yW", (0, 680)),
           ("corner_xL_yW", (1050, 680)), ("centre_spot", (525, 340))]
    return {"points": [{"image": list(img), "landmark": name} for name, img in pts]}


def _pipeline():
    from vision_core.pipeline import VisionPipeline
    p = VisionPipeline(VisionConfig(device="cpu", team_fit_window_seconds=10))
    p.detector._model = _FakeModel()
    return p


def test_pipeline_with_calibration_produces_metres_teams_possession(video):
    res = _pipeline().analyze_video(video, pitch_calibration=_scaled_calibration())
    assert res["calibration"]["status"] == CALIBRATED and res["calibration"]["frame_coverage"] == 1.0
    assert res["positioning_evidence"]["status"] == "pitch_metres"
    p1 = res["players"]["1"]
    assert p1["calibration_validated"] is True
    assert p1["average_speed_mps"] == pytest.approx(2.5, abs=0.2)
    teams = {res["players"][str(i)]["team"] for i in (1, 2, 3)}, {res["players"][str(i)]["team"] for i in (4, 5, 6)}
    assert len(teams[0]) == 1 and len(teams[1]) == 1 and teams[0] != teams[1]
    assert res["possession"]["space"] == "pitch"
    assert res["possession"]["spells"][0]["track_id"] == 1
    obs = res["replay_artifact"]["observations"]
    assert any(isinstance(o.get("pitch"), dict) for o in obs)


def test_pipeline_without_calibration_reports_not_available(video):
    res = _pipeline().analyze_video(video)
    assert res["calibration"]["status"] == NOT_AVAILABLE
    assert res["positioning_evidence"]["physical_distances_and_speeds"] == "NOT_AVAILABLE"
    p1 = res["players"]["1"]
    assert p1["calibration_validated"] is False
    assert p1["physical_metrics"]["status"] == "NOT_AVAILABLE"
    assert res["possession"]["space"] == "image"
    assert "shot" in res["ball_evidence"]["unavailable_events"]


# ── goalkeepers (phase 1b) ───────────────────────────────────────────────
def test_goalkeeper_in_a_box_joins_the_team_defending_that_goal():
    from vision_core.team_classifier import assign_goalkeepers
    g = PitchGeometry()
    o = MatchOrientation(g, team1_attacks_positive_x_first_half=True)  # team 1 defends X=0
    roles = {1: "team", 7: "other", 8: "other", 9: "other"}
    teams = {1: 1}
    samples = {
        7: [(t, 4.0 + 0.1 * t, 34.0) for t in range(20)],              # left box
        8: [(t, 101.0, 30.0 + 0.2 * t) for t in range(20)],             # right box
        9: [(t, 30.0 + 2 * t, 20.0 + t) for t in range(20)],            # roams: referee
    }
    teams2, roles2, info = assign_goalkeepers(roles, teams, samples, o.attacks_positive_x, o.period_of,
                                              g.length, g.width)
    assert roles2[7] == roles2[8] == "goalkeeper" and roles2[9] == "other"
    assert teams2[7] == 1 and teams2[8] == 2 and 9 not in teams2
    assert info["goalkeepers"]["7"]["goal"] == "X=0"


def test_goalkeeper_stays_other_without_orientation_or_positions():
    from vision_core.team_classifier import assign_goalkeepers
    g = PitchGeometry()
    o = MatchOrientation(g)  # nothing known
    teams, roles, info = assign_goalkeepers({7: "other"}, {}, {7: [(t, 3.0, 34.0) for t in range(20)]},
                                            o.attacks_positive_x, o.period_of, g.length, g.width)
    assert roles[7] == "other" and 7 not in teams and "orientation" in info["not_assigned"]["7"]
    teams, roles, info = assign_goalkeepers({7: "other"}, {}, {7: [(0, 3.0, 34.0)]},
                                            o.attacks_positive_x, o.period_of, g.length, g.width)
    assert roles[7] == "other"


def test_pruned_tracks_keep_their_summary_and_team():
    from vision_core.tracker import SportsTracker
    tr = SportsTracker(VisionConfig(device="cpu"))
    det = Detection([10, 10, 20, 40], 0.9, COCOClasses.PERSON, track_id=5)
    for f in range(10):
        tr.update_from_results([det], f, f / 25.0, 25.0, {5: (10.0 + 0.1 * f, 30.0)})
    for f in range(10, 200):
        tr.update_from_results([], f, f / 25.0, 25.0, {})
    tr.prune_lost(5)
    assert 5 not in tr.tracks and 5 in tr.finished
    tr.assign_teams({5: 2}, {5: "team"})
    s = tr.get_track_summary(5, 25.0)
    assert s is not None and s["team"] == 2 and s["frames_visible"] == 10
    # The same id reappearing continues the track instead of starting over.
    tr.update_from_results([det], 200, 8.0, 25.0, {})
    assert 5 in tr.tracks and 5 not in tr.finished and len(tr.tracks[5].positions) == 11
