"""Phase 1b: automatic pitch calibration on synthetic broadcast frames.

Frames are rendered by ``tests/synthetic_pitch.py`` with a known camera, so
every calibrated frame is checked against the true homography in metres.
No real footage is used.
"""
import numpy as np
import pytest

from tests.synthetic_pitch import Camera, closeup_frame, crowd_frame, pitch_error_m, render
from vision_core.config import COCOClasses, VisionConfig
from vision_core.pitch import CALIBRATED, NOT_AVAILABLE, PitchGeometry
from vision_core.pitch_auto import (
    FAMILY_X,
    FAMILY_Y,
    PARTIAL,
    AutoPitchCalibrator,
    calibrate_frame,
    extract_pitch_features,
)

VIEWS = {
    "centre_wide": Camera(target=(52.5, 34), focal=750),
    "centre_tight": Camera(target=(52.5, 30), focal=1300),
    "left_box": Camera(target=(14, 34), position=(30, 98, 20), focal=1000),
    "right_box": Camera(target=(91, 34), position=(75, 98, 20), focal=1000),
    "left_third": Camera(target=(25, 34), focal=800),
    "right_third": Camera(target=(80, 30), focal=850),
    "left_box_tight": Camera(target=(10, 36), position=(35, 96, 18), focal=1500),
}


def _accurate(fc, H_true, shape, mean_m=0.5, max_m=1.5):
    assert fc.validated, fc.calibration.reason
    me, mx = pitch_error_m(fc.calibration.homography, H_true, shape)
    assert me < mean_m and mx < max_m, (me, mx, fc.labels)


# ── features ──────────────────────────────────────────────────────────────
def test_features_split_line_families_and_find_centre_circle():
    img, _ = render(VIEWS["centre_wide"], seed=1)
    f = extract_pitch_features(img)
    assert f.grass_fraction > 0.3
    assert f.ellipse is not None
    fams = {l.family for l in f.lines}
    assert fams == {FAMILY_X, FAMILY_Y}
    # Touchlines are long, near-horizontal, along-length lines.
    long_y = [l for l in f.lines if l.family == FAMILY_Y and l.length > 700]
    assert len(long_y) >= 2


def test_steep_goal_line_is_an_across_line():
    img, _ = render(VIEWS["right_box"], seed=1)
    f = extract_pitch_features(img)
    steep = [l for l in f.lines if 25 < l.deviation_from_horizontal < 45 and l.length > 300]
    assert steep and all(l.family == FAMILY_X for l in steep)


# ── single frames ────────────────────────────────────────────────────────
@pytest.mark.parametrize("name", sorted(VIEWS))
def test_views_calibrate_to_metres(name):
    img, H = render(VIEWS[name], seed=1)
    fc = calibrate_frame(img)
    _accurate(fc, H, img.shape)
    assert fc.calibration.status == CALIBRATED
    assert fc.independent_features >= 5
    assert fc.model_on_lines >= 0.8


def test_left_and_right_boxes_are_not_confused():
    img, _ = render(VIEWS["left_box"], seed=2)
    assert any("_x0_" in l or l.endswith("_x0") for l in calibrate_frame(img).labels)
    img, _ = render(VIEWS["right_box"], seed=2)
    labels = calibrate_frame(img).labels
    assert any("_xL_" in l or l.endswith("_xL") for l in labels)
    assert not any("_x0_" in l or l.endswith("_x0") for l in labels)


@pytest.mark.parametrize("frame", [closeup_frame(), crowd_frame()], ids=["closeup", "crowd"])
def test_closeups_and_crowd_are_not_available(frame):
    fc = calibrate_frame(frame)
    assert not fc.validated and fc.calibration.status == NOT_AVAILABLE
    assert fc.calibration.reason
    assert fc.calibration.project(640, 400) is None


def test_bare_grass_without_lines_is_not_available():
    img, _ = render(VIEWS["centre_wide"], seed=1, lines=False)
    fc = calibrate_frame(img)
    assert not fc.validated and "no pitch lines" in fc.calibration.reason


def test_too_few_features_is_not_available_not_a_guess():
    # Halfway line, far touchline and centre circle only: exactly determined,
    # nothing left over to check the labelling with.
    img, _ = render(Camera(target=(52.5, 18), focal=2600), seed=3)
    fc = calibrate_frame(img)
    assert not fc.validated and fc.calibration.status == NOT_AVAILABLE
    assert fc.calibration.reason


def test_random_broadcast_views_success_rate_and_no_wrong_answers():
    rng = np.random.default_rng(7)
    ok = wrong = 0
    n = 24
    for i in range(n):
        cam = Camera(target=(rng.uniform(5, 100), rng.uniform(22, 42)),
                     position=(rng.uniform(40, 65), 68 + rng.uniform(25, 45), rng.uniform(14, 28)),
                     focal=rng.uniform(650, 1700))
        img, H = render(cam, seed=i, players=int(rng.integers(5, 25)))
        fc = calibrate_frame(img)
        if not fc.validated:
            continue
        me, mx = pitch_error_m(fc.calibration.homography, H, img.shape)
        if mx > 3.0:
            wrong += 1
        else:
            ok += 1
    assert wrong == 0
    assert ok / n >= 0.7


# ── video: shots and tracking ────────────────────────────────────────────
def _sequence():
    frames = [render(Camera(target=(20 + k, 34), focal=900 + 5 * k), seed=k, players=10) for k in range(8)]
    frames += [(closeup_frame(seed=k), None) for k in range(3)]
    frames += [render(Camera(target=(85 - k, 32), focal=1100), seed=50 + k, players=10) for k in range(5)]
    return frames


def test_calibrator_detects_shots_tracks_and_reports_closeups():
    g = PitchGeometry()
    cal = AutoPitchCalibrator(g)
    frames = _sequence()
    methods = []
    calibrated = 0
    for i, (img, H) in enumerate(frames):
        fc = cal.update(i, img)
        methods.append(fc.method)
        if H is None:
            assert not fc.validated and cal.calibration_for(i) is None
        elif fc.validated:  # a frame may honestly fail; a calibrated one must be right
            calibrated += 1
            _accurate(fc, H, img.shape, mean_m=0.6, max_m=2.5)
    d = cal.to_dict()
    assert [s["frame_start"] for s in d["shots"]] == [0, 8, 11]
    assert [s["status"] for s in d["shots"]][1] == NOT_AVAILABLE
    assert d["shots"][0]["frames_calibrated"] >= 6 and d["shots"][2]["frames_calibrated"] >= 4
    assert "tracked" in methods and methods[0] == "search" and methods[11] == "search"
    assert d["status"] == PARTIAL and cal.validated
    assert d["frames_calibrated"] == calibrated >= 11
    assert d["calibration_success_rate"] == pytest.approx(calibrated / 16, abs=1e-3)
    assert cal.project(9, 640, 400) is None
    assert cal.project(0, 640, 500) is not None


# ── pipeline ─────────────────────────────────────────────────────────────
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


class _BroadcastModel:
    """Rendered broadcast frames; 6 players run along X at 2.5 m/s (25 fps)."""

    def __init__(self, n=30):
        self.n = n
        self.cam = Camera(target=(30, 34), focal=900)

    def track(self, *a, **k):
        import cv2
        Hp2i = self.cam.pitch_to_image()
        for f in range(self.n):
            img, _ = render(self.cam, seed=f, players=0, noise=2.0)
            boxes = []
            for i in range(6):
                X, Y = 20 + 4 * i + 0.1 * f, 25 + 3 * i
                p = Hp2i @ [X, Y, 1.0]
                x, y = p[0] / p[2], p[1] / p[2]
                colour = (30, 30, 210) if i < 3 else (235, 235, 235)
                cv2.rectangle(img, (int(x) - 5, int(y) - 30), (int(x) + 5, int(y)), colour, -1)
                boxes.append(_Box(i + 1, [x - 5, y - 30, x + 5, y], COCOClasses.PERSON))
            yield _Result(boxes, img)


@pytest.fixture
def broadcast_video(tmp_path):
    import cv2
    path = str(tmp_path / "broadcast.mp4")
    w = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 25.0, (1280, 720))
    for _ in range(30):
        w.write(np.zeros((720, 1280, 3), np.uint8))
    w.release()
    return path


def test_pipeline_uses_automatic_calibration(broadcast_video):
    from vision_core.pipeline import VisionPipeline
    p = VisionPipeline(VisionConfig(device="cpu", team_fit_window_seconds=10))
    p.detector._model = _BroadcastModel()
    res = p.analyze_video(broadcast_video)
    cal = res["calibration"]
    assert cal["method"] == "auto_pitch_lines_homography"
    assert cal["validated"] and cal["frame_coverage"] >= 0.9
    assert res["positioning_evidence"]["status"] == "pitch_metres"
    p1 = res["players"]["1"]
    assert p1["calibration_validated"] is True
    assert p1["physical_metrics"]["status"] == "AVAILABLE"
    assert p1["average_speed_mps"] == pytest.approx(2.5, abs=0.4)


def test_pipeline_auto_calibration_can_be_disabled(broadcast_video):
    from vision_core.pipeline import VisionPipeline
    p = VisionPipeline(VisionConfig(device="cpu", team_fit_window_seconds=10, auto_pitch_calibration=False))
    p.detector._model = _BroadcastModel(n=10)
    res = p.analyze_video(broadcast_video)
    assert res["calibration"]["status"] == NOT_AVAILABLE
    assert res["players"]["1"]["calibration_validated"] is False


def test_a_frame_that_raises_is_not_available_and_the_video_goes_on(monkeypatch):
    import vision_core.pitch_auto as pa
    cal = AutoPitchCalibrator(PitchGeometry())
    img, _ = render(VIEWS["left_box"], seed=1)
    def boom(_frame):
        raise ZeroDivisionError
    monkeypatch.setattr(pa, "extract_pitch_features", boom)
    fc = cal.update(0, img)
    assert not fc.validated and "calibration error" in fc.calibration.reason
    monkeypatch.undo()
    assert cal.update(1, img).validated


def test_degenerate_ellipse_is_rejected():
    from vision_core.pitch_auto import _ellipse_ok
    assert not _ellipse_ok(((10.0, 10.0), (0.0, 5.0), 0.0))
    assert _ellipse_ok(((10.0, 10.0), (40.0, 12.0), 3.0))
