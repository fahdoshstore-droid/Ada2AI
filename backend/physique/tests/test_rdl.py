import numpy as np
import pytest

from physique.analysis import signals as sg
from physique.analysis.rdl import THRESH, analyze_rdl, detect_reps
from physique.tests.synthetic import make_rdl_series


def keys(res, severity=None):
    return {f["key"] for f in res.report["findings"] if severity is None or f["severity"] == severity}


def test_signals_basics():
    x = np.array([0, 1, np.nan, np.nan, 4.0, 5])
    assert list(sg.interp_nan(x)) == [0, 1, 2, 3, 4, 5]
    assert sg.local_maxima(np.array([0, 1, 3, 3, 2, 5, 1])).tolist() == [2, 5]
    a, b, c = np.array([[0.0, 1.0]]), np.array([[0.0, 0.0]]), np.array([[1.0, 0.0]])
    assert sg.angle_at(a, b, c)[0] == pytest.approx(90.0)


def test_basic_set_recovers_ground_truth():
    res = analyze_rdl(make_rdl_series(reps=3, hinge_deg=60, knee_flex_deg=20, down_s=2.5, up_s=1.5), height_cm=180, load_kg=100)
    r = res.report
    assert r["status"] == "ok" and r["summary"]["reps"] == 3
    assert r["quality"]["side_on"] and r["quality"]["confidence"] == "high"
    for rep in r["reps"]:
        assert rep["hinge_deg"] == pytest.approx(60, abs=3)
        assert rep["knee_bottom_deg"] == pytest.approx(20, abs=3)
        assert rep["down_s"] == pytest.approx(2.5 * 0.87, abs=0.35)  # edge threshold trims the slow start
        assert rep["up_s"] == pytest.approx(1.5 * 0.87, abs=0.35)
        assert rep["pause_s"] > 0.2
    assert {"hinge_good", "knee_good", "tempo_good", "lockout_good"} <= keys(res, "good")
    assert not keys(res, "fix")
    assert r["load_kg"] == 100 and r["quality"]["scale"] == "cm"


@pytest.mark.parametrize("facing", [1, -1])
@pytest.mark.parametrize("side", ["left", "right"])
def test_orientation_invariance(facing, side):
    res = analyze_rdl(make_rdl_series(facing=facing, side=side))
    assert res.report["summary"]["reps"] == 3
    assert res.report["side"] == side
    assert res.report["facing"] == ("right" if facing > 0 else "left")
    assert res.report["summary"]["hinge_deg_mean"] == pytest.approx(60, abs=3)


@pytest.mark.parametrize(
    "kwargs, expected_fix",
    [
        ({"knee_flex_deg": 50}, "knee_too_much"),
        ({"knee_flex_deg": 2}, "knee_locked"),
        ({"hinge_deg": 30, "knee_flex_deg": 15}, "hinge_shallow"),
        ({"down_s": 0.7}, "tempo_fast"),
        ({"top_lean": 16}, "lockout_incomplete"),
        ({"top_lean": -12}, "lockout_lean_back"),
        ({"bar_drift_extra": 0.15}, "bar_drift"),
        ({"bar_off_bottom": 0.30}, "bar_offset"),
    ],
)
def test_each_planted_error_is_flagged(kwargs, expected_fix):
    res = analyze_rdl(make_rdl_series(**kwargs))
    assert expected_fix in keys(res, "fix"), (expected_fix, res.report["findings"])


def test_deep_hinge_is_info_not_fix():
    res = analyze_rdl(make_rdl_series(hinge_deg=95, knee_flex_deg=25))
    assert "hinge_deep" in keys(res, "info")


def test_depth_and_tempo_inconsistency():
    a = make_rdl_series(reps=1, hinge_deg=50)
    # build a 3-rep set with different depths by concatenating three single reps
    parts = [make_rdl_series(reps=1, hinge_deg=h, lead_s=0.6, tail_s=0.6) for h in (45, 62, 78)]
    lm = np.concatenate([p.lm for p in parts])
    t = np.arange(len(lm)) / a.fps
    s = type(a)(t=t, lm=lm, fps=a.fps, width=a.width, height=a.height, frame_idx=np.arange(len(lm)))
    res = analyze_rdl(s)
    assert res.report["summary"]["reps"] == 3
    assert "depth_inconsistent" in keys(res, "info")


def test_not_side_on_is_reported_and_lowers_confidence():
    res = analyze_rdl(make_rdl_series(side_on=False))
    assert any(f["key"] == "q_not_side_on" for f in res.report["quality_notes"])
    assert res.report["quality"]["confidence"] != "high"
    assert res.report["quality"]["side_on"] is False


def test_low_visibility_is_insufficient():
    res = analyze_rdl(make_rdl_series(low_vis_frac=0.6, seed=3))
    assert res.report["status"] == "insufficient"
    assert any(f["key"] == "q_low_visibility" for f in res.report["quality_notes"])


def test_standing_still_finds_no_reps():
    res = analyze_rdl(make_rdl_series(reps=1, hinge_deg=8, top_lean=3, knee_flex_deg=8))
    assert res.report["status"] == "insufficient"
    assert res.report["summary"]["reps"] == 0
    assert any(f["key"] == "q_few_reps" for f in res.report["quality_notes"])


def test_short_dropout_inside_a_rep_is_bridged():
    s = make_rdl_series(reps=2)
    mid = len(s.t) // 3
    s.lm[mid:mid + 4, :, 3] = 0.05  # ~0.13 s of lost tracking
    res = analyze_rdl(s)
    assert res.report["summary"]["reps"] == 2


def test_cm_vs_relative_units_and_bilingual_text():
    cm = analyze_rdl(make_rdl_series(bar_drift_extra=0.15), height_cm=178).report
    rel = analyze_rdl(make_rdl_series(bar_drift_extra=0.15)).report
    d_cm = next(f for f in cm["findings"] if f["key"] == "bar_drift")
    d_rel = next(f for f in rel["findings"] if f["key"] == "bar_drift")
    assert " cm" in d_cm["detail"] and "% of your height" in d_rel["detail"]
    assert d_cm["title_ar"] and d_cm["detail_ar"] and "{" not in d_cm["detail_ar"]
    assert cm["chart"]["unit"] == "cm" and rel["chart"]["unit"] == "%"
    assert len(cm["chart"]["t"]) == len(cm["chart"]["bar_height"]) > 10


def test_rep_detector_ignores_small_wobble():
    t = np.arange(0, 10, 1 / 30)
    x = 5 + 3 * np.sin(2 * np.pi * 0.8 * t)  # wobble amplitude 3° < prominence threshold
    assert detect_reps(x, 30.0) == []
    assert THRESH["rep_min_prominence"] > 10


def test_no_person_at_all_returns_clean_insufficient_report():
    s = make_rdl_series()
    s.lm[:, :, :2] = np.nan
    s.lm[:, :, 3] = 0.0
    res = analyze_rdl(s)
    assert res.report["status"] == "insufficient" and res.report["summary"]["reps"] == 0
    assert [n["key"] for n in res.report["quality_notes"]] == ["q_low_visibility", "q_few_reps"]
    assert len(res.signals["lean"]) == len(s.t)
