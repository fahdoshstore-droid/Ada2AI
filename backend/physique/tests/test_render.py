"""Smoke tests for the renderers and (optionally) the real pose model."""
import os

import numpy as np
import pytest

from physique.analysis.rdl import analyze_rdl
from physique.tests.synthetic import make_rdl_series

cv2 = pytest.importorskip("cv2")
pytest.importorskip("PIL")


def _series():
    return make_rdl_series(reps=2, hinge_deg=60, knee_flex_deg=20, down_s=1.2, up_s=1.0, fps=15.0, noise_px=1.0)


def test_report_png(tmp_path):
    from PIL import Image
    from physique.analysis.render import render_report_png

    res = analyze_rdl(_series(), height_cm=178, load_kg=100)
    out = render_report_png(res.report, str(tmp_path / "r.png"), title="Romanian Deadlift", date_text="14 Dec 2026")
    w, h = Image.open(out).size
    assert w == 1080 and 700 < h < 4000


def test_report_png_for_insufficient_data(tmp_path):
    from physique.analysis.render import render_report_png

    res = analyze_rdl(make_rdl_series(reps=1, hinge_deg=8, knee_flex_deg=8))
    assert res.report["status"] == "insufficient"
    assert os.path.getsize(render_report_png(res.report, str(tmp_path / "r.png"))) > 5_000


def test_annotated_video_is_playable_h264(tmp_path):
    pytest.importorskip("imageio_ffmpeg")
    from physique.analysis.render import render_annotated_video

    s = _series()
    res = analyze_rdl(s)
    frames = ((int(s.frame_idx[k]), np.full((s.height, s.width, 3), 24, np.uint8)) for k in range(len(s.t)))
    out = render_annotated_video("", s, res, str(tmp_path / "a.mp4"), frames=frames)
    cap = cv2.VideoCapture(out)
    assert int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) == len(s.t)
    assert (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))) == (s.width, s.height)
    with open(out, "rb") as fh:
        head = fh.read(4096)
    assert b"avc1" in head or b"avc" in head  # H.264, not mpeg4-part2


MODEL = os.getenv("POSE_MODEL_PATH", "")


@pytest.mark.skipif(not os.path.isfile(MODEL), reason="POSE_MODEL_PATH not set to a pose_landmarker model")
def test_real_model_on_person_free_video_is_reported_not_crashed(tmp_path):
    """Plumbing check with the real model: no person in frame → a clear 'insufficient' report."""
    from physique.analysis.pipeline import run_analysis

    p = str(tmp_path / "empty.mp4")
    vw = cv2.VideoWriter(p, cv2.VideoWriter_fourcc(*"mp4v"), 15, (320, 240))
    for _ in range(45):
        vw.write(np.zeros((240, 320, 3), np.uint8))
    vw.release()
    out = run_analysis(p, str(tmp_path / "o"), movement="romanian_deadlift", model_path=MODEL)
    assert out.report["status"] == "insufficient"
    assert any(n["key"] == "q_low_visibility" for n in out.report["quality_notes"])
    assert os.path.getsize(out.video_path) > 0 and os.path.getsize(out.image_path) > 0
