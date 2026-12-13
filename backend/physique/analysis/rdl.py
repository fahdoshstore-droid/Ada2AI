"""Romanian-deadlift (hip hinge) analysis from side-view pose landmarks.

Everything here is pure numpy. All thresholds live in ``THRESH`` and are
*heuristic starting points* to be calibrated against coach-labelled videos —
they are not clinical limits. Measurements come only from what a single
side-view camera and 33 pose points can support: hinge angle, knee bend, tempo,
bar (wrist) path and lockout. Spine rounding is deliberately NOT judged.
"""
from __future__ import annotations

import math
from typing import Any, Optional

import numpy as np

from . import signals as sg
from .messages import make_finding
from .models import (
    ANKLE, EAR, FOOT, HEEL, HIP, KNEE, NOSE, SHOULDER, WRIST,
    AnalysisResult, PoseSeries,
)

VERSION = "rdl-0.1"

THRESH = {
    # visibility / geometry gates
    "min_visibility": 0.5,
    "min_valid_frac": 0.60,
    "side_on_max_ratio": 0.55,  # shoulder separation / torso length
    # rep detection (torso lean, degrees)
    "rep_min_prominence": 20.0,
    "rep_min_bottom": 25.0,
    "rep_min_gap_s": 0.8,
    "rep_edge_frac": 0.06,
    # hinge depth at the bottom
    "hinge_shallow": 35.0,
    "hinge_deep": 85.0,
    # knee flexion at the bottom
    "knee_locked": 8.0,
    "knee_ok_max": 35.0,
    "knee_too_much": 42.0,
    "knee_travel_max": 30.0,
    # bar path (fractions of shoulder→ankle length)
    "bar_drift_max": 0.08,
    "bar_offset_max": 0.12,
    # tempo (seconds)
    "down_fast": 1.0,
    "tempo_cv_max": 0.30,
    # lockout (torso lean at the top, degrees; negative = leaning back)
    "top_lean_max": 10.0,
    "top_lean_back": -6.0,
    # consistency / head
    "depth_std_max": 8.0,
    "neck_dev_max": 45.0,
}

# shoulder(acromion)-to-ankle vertical span ≈ 0.78 × stature (anthropometric average)
SHOULDER_ANKLE_FRAC_OF_HEIGHT = 0.779

DISCLAIMER = (
    "AI-assisted estimate from a single-camera video. Angles are approximate and depend on camera position. "
    "Spine rounding cannot be judged reliably from pose points — ask your coach to review. Not medical advice."
)
DISCLAIMER_AR = (
    "تقدير مدعوم بالذكاء الاصطناعي من فيديو بكاميرا واحدة. الزوايا تقريبية وتتأثر بموضع الكاميرا. "
    "لا يمكن الحكم على تقوّس العمود الفقري بدقة من نقاط الوضعية — اطلب من مدربك المراجعة. ليس نصيحة طبية."
)


# ───────────────────────── helpers ─────────────────────────
def _px(series: PoseSeries, idx: int) -> np.ndarray:
    return series.lm[:, idx, :2] * np.array([series.width, series.height], dtype=float)


def _vis(series: PoseSeries, idx: int) -> np.ndarray:
    return series.lm[:, idx, 3]


def pick_side(series: PoseSeries) -> str:
    keys = (EAR, SHOULDER, HIP, KNEE, ANKLE, WRIST)
    scores = {s: float(np.mean([np.nanmean(_vis(series, k[s])) for k in keys])) for s in ("left", "right")}
    return "left" if scores["left"] >= scores["right"] else "right"


def _prominence(x: np.ndarray, p: int) -> tuple[float, int, int, float, float]:
    left_min = right_min = x[p]
    i = p
    while i > 0 and x[i - 1] <= x[p]:
        i -= 1
        left_min = min(left_min, x[i])
    j = p
    while j < len(x) - 1 and x[j + 1] <= x[p]:
        j += 1
        right_min = min(right_min, x[j])
    return float(x[p] - max(left_min, right_min)), i, j, float(left_min), float(right_min)


def detect_reps(lean: np.ndarray, fps: float) -> list[dict[str, int]]:
    """Find full hinge reps (stand → bottom → stand) in a smoothed torso-lean signal."""
    cands = []
    for p in sg.local_maxima(lean):
        prom, i, j, lmin, rmin = _prominence(lean, int(p))
        if prom >= THRESH["rep_min_prominence"] and lean[p] >= THRESH["rep_min_bottom"]:
            cands.append((prom, int(p), i, j, lmin, rmin))
    cands.sort(reverse=True)  # strongest first
    gap = max(1, int(THRESH["rep_min_gap_s"] * fps))
    kept: list[tuple[int, int, int, float, float]] = []
    for prom, p, i, j, lmin, rmin in cands:
        if all(abs(p - q[0]) >= gap for q in kept):
            kept.append((p, i, j, lmin, rmin))
    kept.sort()
    reps = []
    edge = THRESH["rep_edge_frac"]
    for p, i, j, _lmin, _rmin in kept:
        s0 = i + int(np.argmin(lean[i:p + 1]))
        e0 = p + int(np.argmin(lean[p:j + 1]))
        rng_s = lean[p] - lean[s0]
        rng_e = lean[p] - lean[e0]
        s = p
        while s > s0 and lean[s] > lean[s0] + edge * rng_s:
            s -= 1
        e = p
        while e < e0 and lean[e] > lean[e0] + edge * rng_e:
            e += 1
        reps.append({"start": s, "bottom": p, "end": e, "lock": e0})
    return reps


def _fmt_len(frac: float, cm_per_frac: Optional[float]) -> str:
    """Format a length given as a fraction of shoulder→ankle span."""
    if cm_per_frac:
        return f"{frac * cm_per_frac:.0f} cm"
    return f"{frac * SHOULDER_ANKLE_FRAC_OF_HEIGHT * 100:.0f}% of your height"


def _no_pose_result(series: PoseSeries, side: str, load_kg: Optional[float], valid_frac: float) -> AnalysisResult:
    T = len(series.t)
    nan = np.full(T, np.nan)
    report: dict[str, Any] = {
        "movement": "romanian_deadlift", "version": VERSION, "status": "insufficient", "load_kg": load_kg,
        "duration_s": round(float(series.t[-1] - series.t[0]), 2) if T > 1 else 0.0, "fps": round(float(series.fps), 1),
        "side": side, "facing": "right",
        "quality": {"valid_frame_pct": round(valid_frac * 100, 1), "side_on": False, "side_on_ratio": None,
                    "scale": "relative", "cm_per_span": None, "confidence": "low"},
        "reps": [], "summary": {"reps": 0},
        "quality_notes": [make_finding("q_low_visibility", "warn", pct=valid_frac * 100), make_finding("q_few_reps", "warn", reps=0)],
        "findings": [], "chart": {"unit": "%", "t": [], "bar_height": [], "rep_bottoms": [], "rep_spans": []},
        "disclaimer": DISCLAIMER, "disclaimer_ar": DISCLAIMER_AR, "thresholds": dict(THRESH),
    }
    signals = {"lean": nan, "knee": nan, "rep_of_frame": np.full(T, -1), "phase_of_frame": np.zeros(T, dtype=int),
               "foot_mid_x": nan, "bar_h": nan}
    return AnalysisResult(report=report, signals=signals)


# ───────────────────────── main entry ─────────────────────────
def analyze_rdl(
    series: PoseSeries,
    *,
    height_cm: Optional[float] = None,
    load_kg: Optional[float] = None,
) -> AnalysisResult:
    fps = float(series.fps)
    T = len(series.t)
    side = pick_side(series)
    other = "right" if side == "left" else "left"

    ear, sh, hip = _px(series, EAR[side]), _px(series, SHOULDER[side]), _px(series, HIP[side])
    knee, ank, wr = _px(series, KNEE[side]), _px(series, ANKLE[side]), _px(series, WRIST[side])
    heel, foot = _px(series, HEEL[side]), _px(series, FOOT[side])
    nose = _px(series, NOSE)

    # ── quality gates ──
    keyvis = np.min(np.stack([_vis(series, k[side]) for k in (SHOULDER, HIP, KNEE, ANKLE, WRIST)]), axis=0)
    valid = keyvis >= THRESH["min_visibility"]
    valid_frac = float(valid.mean()) if T else 0.0

    sh_other = _px(series, SHOULDER[other])
    sep = np.abs(sh[:, 0] - sh_other[:, 0])
    torso_len = np.linalg.norm(((sh + sh_other) / 2) - ((hip + _px(series, HIP[other])) / 2), axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio_series = np.where(torso_len > 1, sep / torso_len, np.nan)
    side_on_ratio = float(np.nanmedian(ratio_series[valid])) if valid.any() else float("nan")
    side_on = bool(np.isfinite(side_on_ratio) and side_on_ratio < THRESH["side_on_max_ratio"])

    if not valid.any():  # nobody (reliably) in frame — report it instead of computing on NaNs
        return _no_pose_result(series, side, load_kg, valid_frac)

    def masked(a: np.ndarray) -> np.ndarray:
        out = a.astype(float).copy()
        out[~valid] = np.nan
        return out

    win = max(3, int(round(0.25 * fps)) | 1)

    # facing direction (toes point where the athlete faces)
    fdx = np.nanmedian((foot[:, 0] - heel[:, 0])[valid]) if valid.any() else 0.0
    if not np.isfinite(fdx) or abs(fdx) < 2.0:
        fdx = np.nanmedian((nose[:, 0] - hip[:, 0])[valid]) if valid.any() else 1.0
    facing = 1 if (np.isfinite(fdx) and fdx >= 0) else -1

    # ── per-frame signals ──
    v = sh - hip
    lean_raw = np.degrees(np.arctan2(v[:, 0] * facing, -v[:, 1]))
    knee_flex_raw = 180.0 - sg.angle_at(hip, knee, ank)
    lean = sg.smooth(masked(lean_raw), win)
    knee_flex = sg.smooth(masked(knee_flex_raw), win)
    wr_x = sg.smooth(masked(wr[:, 0]), win)
    wr_y = sg.smooth(masked(wr[:, 1]), win)
    ank_y = np.nanmedian(ank[valid, 1]) if valid.any() else float(np.nanmedian(ank[:, 1]))

    # scale: shoulder→ankle span while most upright
    L_px = float("nan")
    if valid.any():
        thr = np.nanpercentile(lean[valid], 25)
        upright = valid & (lean <= thr)
        L_px = float(np.nanmedian(np.linalg.norm(sh[upright] - ank[upright], axis=1)))
    if not np.isfinite(L_px) or L_px < 10:
        L_px = float(np.nanmedian(np.linalg.norm(sh - ank, axis=1))) or 1.0
    cm_per_frac: Optional[float] = None
    if height_cm and 120.0 <= float(height_cm) <= 230.0:
        cm_per_frac = SHOULDER_ANKLE_FRAC_OF_HEIGHT * float(height_cm)  # cm per 1.0 of L
    shin_px = float(np.nanmedian(np.linalg.norm(knee[valid] - ank[valid], axis=1))) if valid.any() else 1.0

    foot_mid_x = float(np.nanmedian(((heel[:, 0] + foot[:, 0]) / 2)[valid])) if valid.any() else float(np.nanmedian(ank[:, 0]))
    bar_off = (wr_x - foot_mid_x) * facing / L_px  # + = in front of mid-foot
    bar_h = (ank_y - wr_y) / L_px  # fraction of L above ankle line

    # neck: angle between spine direction (hip→shoulder) and neck direction (shoulder→ear)
    spine_dir = np.degrees(np.arctan2(v[:, 0] * facing, -v[:, 1]))
    neck_v = ear - sh
    neck_dir = np.degrees(np.arctan2(neck_v[:, 0] * facing, -neck_v[:, 1]))
    neck_dev = sg.smooth(masked(np.abs(neck_dir - spine_dir)), win)

    # ── reps ──
    reps_idx = detect_reps(lean, fps) if valid_frac >= 0.3 and T > 5 else []
    reps: list[dict[str, Any]] = []
    for n, r in enumerate(reps_idx, start=1):
        s, b, e, lock = r["start"], r["bottom"], r["end"], r["lock"]
        lo, hi = max(0, b - 2), min(T, b + 3)
        near_bottom = np.where(lean[s:e + 1] >= lean[b] - 3.0)[0]
        # contiguous run around the bottom frame
        k0 = b - s
        left = k0
        while left - 1 >= 0 and lean[s + left - 1] >= lean[b] - 3.0:
            left -= 1
        right = k0
        while s + right + 1 <= e and lean[s + right + 1] >= lean[b] - 3.0:
            right += 1
        pause_s = (right - left + 1) / fps if near_bottom.size else 0.0
        drift = float(np.nanmax(bar_off[s:e + 1]) - np.nanmin(bar_off[s:e + 1]))
        reps.append({
            "index": n,
            "start_s": round(float(series.t[s]), 2),
            "bottom_s": round(float(series.t[b]), 2),
            "end_s": round(float(series.t[e]), 2),
            "hinge_deg": round(float(lean[b]), 1),
            "knee_bottom_deg": round(float(np.nanmean(knee_flex[lo:hi])), 1),
            "knee_travel_deg": round(float(np.nanmax(knee_flex[s:e + 1]) - np.nanmin(knee_flex[s:e + 1])), 1),
            "down_s": round((b - s) / fps, 2),
            "up_s": round((e - b) / fps, 2),
            "pause_s": round(pause_s, 2),
            "bar_depth_shin": round(float((wr_y[b] - knee[b, 1]) / shin_px), 2),  # 0 = knee line, 1 = ankle line
            "bar_drift": round(drift, 3),
            "bar_offset_bottom": round(float(bar_off[b]), 3),
            "top_lean_deg": round(float(lean[lock]), 1),  # standing posture after the rep (lockout)
            "neck_deg": round(float(neck_dev[b]), 1),
        })

    # ── per-frame labels for the renderer ──
    rep_of_frame = np.full(T, -1, dtype=int)
    phase_of_frame = np.zeros(T, dtype=int)  # +1 lowering, -1 raising
    for n, r in enumerate(reps_idx):
        rep_of_frame[r["start"]:r["end"] + 1] = n
        phase_of_frame[r["start"]:r["bottom"]] = 1
        phase_of_frame[r["bottom"]:r["end"] + 1] = -1

    # ── findings ──
    findings: list[dict[str, Any]] = []
    quality_notes: list[dict[str, Any]] = []
    if valid_frac < THRESH["min_valid_frac"]:
        quality_notes.append(make_finding("q_low_visibility", "warn", pct=valid_frac * 100))
    if not side_on:
        quality_notes.append(make_finding("q_not_side_on", "warn"))
    if len(reps) < 2:
        quality_notes.append(make_finding("q_few_reps", "warn", reps=len(reps)))

    summary: dict[str, Any] = {"reps": len(reps)}
    if reps:
        def mean(key: str) -> float:
            return float(np.mean([r[key] for r in reps]))

        hinge, knee_b = mean("hinge_deg"), mean("knee_bottom_deg")
        travel, down, up = mean("knee_travel_deg"), mean("down_s"), mean("up_s")
        drift, offset = mean("bar_drift"), mean("bar_offset_bottom")
        top = mean("top_lean_deg")
        depth_shin = mean("bar_depth_shin")
        neck = mean("neck_deg")
        hinge_std = float(np.std([r["hinge_deg"] for r in reps])) if len(reps) > 1 else 0.0
        downs = np.array([r["down_s"] for r in reps])
        tempo_cv = float(np.std(downs) / np.mean(downs) * 100) if len(reps) > 1 and np.mean(downs) > 0 else 0.0
        summary.update({
            "hinge_deg_mean": round(hinge, 1), "knee_bottom_deg_mean": round(knee_b, 1),
            "knee_travel_deg_mean": round(travel, 1), "down_s_mean": round(down, 2), "up_s_mean": round(up, 2),
            "bar_drift_mean": round(drift, 3), "bar_offset_bottom_mean": round(offset, 3),
            "top_lean_deg_mean": round(top, 1), "hinge_deg_std": round(hinge_std, 1), "tempo_cv_pct": round(tempo_cv, 1),
        })

        # hinge depth
        if hinge < THRESH["hinge_shallow"]:
            findings.append(make_finding("hinge_shallow", "fix", hinge=hinge))
        elif hinge > THRESH["hinge_deep"]:
            findings.append(make_finding("hinge_deep", "info", hinge=hinge))
        else:
            findings.append(make_finding("hinge_good", "good", hinge=hinge))
        # knees
        if knee_b > THRESH["knee_too_much"]:
            findings.append(make_finding("knee_too_much", "fix", knee=knee_b))
        elif knee_b < THRESH["knee_locked"]:
            findings.append(make_finding("knee_locked", "fix", knee=knee_b))
        else:
            findings.append(make_finding("knee_good", "good", knee=knee_b))
        if travel > THRESH["knee_travel_max"]:
            findings.append(make_finding("knee_travel", "fix", travel=travel))
        # bar path
        drift_txt, off_txt = _fmt_len(drift, cm_per_frac), _fmt_len(max(offset, 0.0), cm_per_frac)
        bar_ok = True
        if drift > THRESH["bar_drift_max"]:
            findings.append(make_finding("bar_drift", "fix", drift=drift_txt))
            bar_ok = False
        if offset > THRESH["bar_offset_max"]:
            findings.append(make_finding("bar_offset", "fix", offset=_fmt_len(offset, cm_per_frac)))
            bar_ok = False
        if bar_ok:
            findings.append(make_finding("bar_close_good", "good", drift=drift_txt, offset=off_txt if offset > 0 else "0 cm" if cm_per_frac else "0%"))
        if depth_shin >= 0.0:
            findings.append(make_finding("bar_low", "good"))
        else:
            findings.append(make_finding("bar_high", "info"))
        # tempo
        if down < THRESH["down_fast"]:
            findings.append(make_finding("tempo_fast", "fix", down=down))
        else:
            findings.append(make_finding("tempo_good", "good", down=down, up=up))
        if len(reps) > 1 and tempo_cv > THRESH["tempo_cv_max"] * 100:
            findings.append(make_finding("tempo_inconsistent", "info", cv=tempo_cv))
        # lockout
        if top < THRESH["top_lean_back"]:
            findings.append(make_finding("lockout_lean_back", "fix", back=abs(top)))
        elif top > THRESH["top_lean_max"]:
            findings.append(make_finding("lockout_incomplete", "fix", top=top))
        else:
            findings.append(make_finding("lockout_good", "good", top=max(top, 0.0)))
        # consistency & head
        if len(reps) > 1 and hinge_std > THRESH["depth_std_max"]:
            findings.append(make_finding("depth_inconsistent", "info", std=hinge_std))
        if neck > THRESH["neck_dev_max"]:
            findings.append(make_finding("neck_dev", "info", neck=neck))

    # ── confidence ──
    if valid_frac >= 0.9 and side_on and len(reps) >= 2:
        confidence = "high"
    elif valid_frac >= 0.75 and side_on and len(reps) >= 1:
        confidence = "medium"
    else:
        confidence = "low"
    status = "ok" if (reps and valid_frac >= THRESH["min_valid_frac"]) else "insufficient"

    # chart series (≤ ~12 Hz), bar height in cm if height known else % of shoulder→ankle span
    step = max(1, int(round(fps / 12)))
    unit = "cm" if cm_per_frac else "%"
    scale = cm_per_frac if cm_per_frac else 100.0
    chart = {
        "unit": unit,
        "t": [round(float(x), 2) for x in series.t[::step]],
        "bar_height": [round(float(x * scale), 1) for x in bar_h[::step]],
        "rep_bottoms": [r["bottom_s"] for r in reps],
        "rep_spans": [[r["start_s"], r["end_s"]] for r in reps],
    }

    report: dict[str, Any] = {
        "movement": "romanian_deadlift",
        "version": VERSION,
        "status": status,
        "load_kg": load_kg,
        "duration_s": round(float(series.t[-1] - series.t[0]), 2) if T > 1 else 0.0,
        "fps": round(fps, 1),
        "side": side,
        "facing": "right" if facing > 0 else "left",
        "quality": {
            "valid_frame_pct": round(valid_frac * 100, 1),
            "side_on": side_on,
            "side_on_ratio": None if not np.isfinite(side_on_ratio) else round(side_on_ratio, 2),
            "scale": "cm" if cm_per_frac else "relative",
            "cm_per_span": round(cm_per_frac, 1) if cm_per_frac else None,
            "confidence": confidence,
        },
        "reps": reps,
        "summary": summary,
        "quality_notes": quality_notes,
        "findings": findings,
        "chart": chart,
        "disclaimer": DISCLAIMER,
        "disclaimer_ar": DISCLAIMER_AR,
        "thresholds": {k: v for k, v in THRESH.items()},
    }
    signals = {
        "lean": lean, "knee": knee_flex, "rep_of_frame": rep_of_frame, "phase_of_frame": phase_of_frame,
        "foot_mid_x": np.full(T, foot_mid_x), "bar_h": bar_h,
    }
    return AnalysisResult(report=report, signals=signals)
