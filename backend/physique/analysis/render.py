"""Rendering: annotated H.264 video and a one-image report. cv2 / Pillow imported lazily."""
from __future__ import annotations

import math
import os
import subprocess
from typing import Any, Optional

import numpy as np

from . import signals as sg
from .models import (
    ANKLE, EAR, FOOT, HEEL, HIP, KNEE, SHOULDER, WRIST, AnalysisResult, PoseSeries,
)
from .rdl import THRESH

# palette (BGR for OpenCV, RGB for Pillow)
TEAL_BGR, AMBER_BGR, RED_BGR, WHITE_BGR = (200, 220, 0), (71, 181, 255), (82, 90, 255), (245, 245, 242)
TEAL, AMBER, GREEN, RED = (0, 220, 200), (255, 181, 71), (47, 216, 146), (255, 90, 82)
BG, CARD, EDGE, TEXT, MUTED = (7, 11, 14), (14, 20, 24), (30, 42, 49), (242, 245, 246), (122, 136, 145)


# ───────────────────────── annotated video ─────────────────────────
def _side_points(series: PoseSeries, side: str) -> dict[str, np.ndarray]:
    win = max(3, int(round(0.12 * series.fps)) | 1)
    out = {}
    for name, table in (("ear", EAR), ("sh", SHOULDER), ("hip", HIP), ("knee", KNEE), ("ank", ANKLE),
                        ("wr", WRIST), ("heel", HEEL), ("foot", FOOT)):
        p = series.lm[:, table[side], :2] * np.array([series.width, series.height], dtype=float)
        out[name] = np.stack([sg.smooth(p[:, 0], win, 1), sg.smooth(p[:, 1], win, 1)], axis=1)
    return out


def _alpha_rect(img, x0, y0, x1, y1, color, alpha):
    import cv2

    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(img.shape[1], x1), min(img.shape[0], y1)
    if x1 <= x0 or y1 <= y0:
        return
    roi = img[y0:y1, x0:x1]
    cv2.addWeighted(np.full_like(roi, color), alpha, roi, 1 - alpha, 0, dst=roi)


def _draw_frame(img, k: int, series: PoseSeries, result: AnalysisResult, P: dict[str, np.ndarray], facing: int):
    import cv2

    H, W = img.shape[:2]
    sc = H / 720.0
    sig, rep = result.signals, result.report
    lean, knee_f = float(sig["lean"][k]), float(sig["knee"][k])
    rk = int(sig["rep_of_frame"][k])
    phase = int(sig["phase_of_frame"][k])
    n_reps = rep["summary"]["reps"]
    th = max(2, int(round(4 * sc)))
    ok = bool(np.isfinite(P["sh"][k]).all() and np.isfinite(P["hip"][k]).all())
    fmt = lambda v: "--" if not np.isfinite(v) else f"{v:4.0f}"  # noqa: E731

    # plumb line at mid-foot
    if np.isfinite(sig["foot_mid_x"][k]):
        fx = int(round(float(sig["foot_mid_x"][k])))
        for y in range(0, H, int(24 * sc)):
            cv2.line(img, (fx, y), (fx, min(H, y + int(12 * sc))), (170, 170, 170), 1, cv2.LINE_AA)

    if ok:
        # bar (wrist) trail
        trail = max(8, int(1.4 * series.fps))
        pts = P["wr"][max(0, k - trail):k + 1]
        for i in range(1, len(pts)):
            a = i / len(pts)
            col = tuple(int(c * a) for c in TEAL_BGR)
            if np.isfinite(pts[i]).all() and np.isfinite(pts[i - 1]).all():
                cv2.line(img, tuple(pts[i - 1].astype(int)), tuple(pts[i].astype(int)), col, max(2, int(3 * sc)), cv2.LINE_AA)

        chain = [P["ear"][k], P["sh"][k], P["hip"][k], P["knee"][k], P["ank"][k], P["foot"][k]]
        knee_bad = bool(np.isfinite(knee_f) and knee_f > THRESH["knee_too_much"])
        for a, b in zip(chain[:-1], chain[1:]):
            if np.isfinite(a).all() and np.isfinite(b).all():
                cv2.line(img, tuple(a.astype(int)), tuple(b.astype(int)), TEAL_BGR, th, cv2.LINE_AA)
        for j, p in enumerate(chain):
            if np.isfinite(p).all():
                col = AMBER_BGR if (j == 3 and knee_bad) else WHITE_BGR
                cv2.circle(img, tuple(p.astype(int)), int(6 * sc), col, -1, cv2.LINE_AA)
                cv2.circle(img, tuple(p.astype(int)), int(6 * sc), (20, 20, 20), 1, cv2.LINE_AA)
        wp = P["wr"][k]
        if np.isfinite(wp).all():
            cv2.circle(img, tuple(wp.astype(int)), int(9 * sc), TEAL_BGR, 2, cv2.LINE_AA)

        # hinge arc at the hip: vertical-up → torso direction
        hp = P["hip"][k]
        if np.isfinite(lean):
            r = int(round(70 * sc))
            start = -90.0  # up (screen angles: 0=right, -90=up)
            end = start + facing * lean
            a0, a1 = sorted((start, end))
            cv2.ellipse(img, tuple(hp.astype(int)), (r, r), 0, a0, a1, TEAL_BGR, max(2, int(3 * sc)), cv2.LINE_AA)
            cv2.line(img, tuple(hp.astype(int)), (int(hp[0]), int(hp[1] - r * 1.15)), (200, 200, 200), 1, cv2.LINE_AA)
            mid = math.radians(start + facing * lean / 2)
            tx, ty = int(hp[0] + (r + 12 * sc) * math.cos(mid)), int(hp[1] + (r + 12 * sc) * math.sin(mid))
            cv2.putText(img, f"{lean:.0f}", (tx, ty), cv2.FONT_HERSHEY_DUPLEX, 0.7 * sc, WHITE_BGR, max(1, int(2 * sc)), cv2.LINE_AA)
        kp = P["knee"][k]
        if np.isfinite(kp).all() and np.isfinite(knee_f):
            cv2.putText(img, f"{knee_f:.0f}", (int(kp[0] + facing * 14 * sc), int(kp[1])), cv2.FONT_HERSHEY_DUPLEX,
                        0.6 * sc, AMBER_BGR if knee_bad else TEAL_BGR, max(1, int(2 * sc)), cv2.LINE_AA)

    # HUD
    pad = int(14 * sc)
    box_w, box_h = int(250 * sc), int(124 * sc)
    _alpha_rect(img, pad, pad, pad + box_w, pad + box_h, (10, 14, 16), 0.62)
    cv2.putText(img, "RDL FORM CHECK", (pad + int(12 * sc), pad + int(26 * sc)), cv2.FONT_HERSHEY_DUPLEX, 0.55 * sc, TEAL_BGR, max(1, int(1.5 * sc)), cv2.LINE_AA)
    label = f"REP {rk + 1}/{n_reps}" if rk >= 0 else f"{n_reps} REPS FOUND"
    cv2.putText(img, label, (pad + int(12 * sc), pad + int(56 * sc)), cv2.FONT_HERSHEY_DUPLEX, 0.8 * sc, WHITE_BGR, max(1, int(2 * sc)), cv2.LINE_AA)
    ph = {1: "LOWER", -1: "RAISE", 0: ""}[phase]
    if ph:
        cv2.putText(img, ph, (pad + int(150 * sc), pad + int(56 * sc)), cv2.FONT_HERSHEY_DUPLEX, 0.6 * sc, AMBER_BGR if phase == 1 else TEAL_BGR, max(1, int(2 * sc)), cv2.LINE_AA)
    cv2.putText(img, f"HINGE {fmt(lean)} deg", (pad + int(12 * sc), pad + int(88 * sc)), cv2.FONT_HERSHEY_DUPLEX, 0.55 * sc, WHITE_BGR, max(1, int(1.5 * sc)), cv2.LINE_AA)
    cv2.putText(img, f"KNEE  {fmt(knee_f)} deg", (pad + int(12 * sc), pad + int(112 * sc)), cv2.FONT_HERSHEY_DUPLEX, 0.55 * sc, AMBER_BGR if (np.isfinite(knee_f) and knee_f > THRESH["knee_too_much"]) else WHITE_BGR, max(1, int(1.5 * sc)), cv2.LINE_AA)

    # rep summary banner near each bottom
    for r in rep["reps"]:
        bk = int(np.argmin(np.abs(series.t - r["bottom_s"])))
        if abs(k - bk) <= int(0.7 * series.fps):
            txt = f"REP {r['index']}   hinge {r['hinge_deg']:.0f} deg   knee {r['knee_bottom_deg']:.0f} deg   down {r['down_s']:.1f}s"
            bh = int(40 * sc)
            scale_txt = 0.62 * sc
            while scale_txt > 0.25 and cv2.getTextSize(txt, cv2.FONT_HERSHEY_DUPLEX, scale_txt, max(1, int(1.5 * sc)))[0][0] > W - 2 * pad:
                scale_txt -= 0.03  # keep the banner inside narrow frames
            _alpha_rect(img, 0, H - bh - pad, W, H - pad, (10, 14, 16), 0.65)
            cv2.putText(img, txt, (pad, H - pad - int(13 * sc)), cv2.FONT_HERSHEY_DUPLEX, scale_txt, WHITE_BGR, max(1, int(1.5 * sc)), cv2.LINE_AA)


def _ffmpeg_exe() -> Optional[str]:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        import shutil

        return shutil.which("ffmpeg")


def render_annotated_video(
    video_path: str, series: PoseSeries, result: AnalysisResult, out_path: str, *, frames=None,
) -> str:
    """Write an H.264 MP4 with skeleton, hinge arc, bar path and live metrics.

    ``frames`` may be an iterable of (source_index, BGR frame) for tests; otherwise ``video_path`` is decoded.
    """
    import cv2

    side = result.report["side"]
    facing = 1 if result.report["facing"] == "right" else -1
    P = _side_points(series, side)
    W, H = series.width, series.height

    def source():
        if frames is not None:
            yield from frames
            return
        cap = cv2.VideoCapture(video_path)
        try:
            i = -1
            while True:
                ok, fr = cap.read()
                if not ok:
                    break
                i += 1
                yield i, fr
        finally:
            cap.release()

    ffmpeg = _ffmpeg_exe()
    proc = None
    writer = None
    if ffmpeg:
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
               "-r", f"{series.fps:.3f}", "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    else:  # last resort: not browser-playable, but still downloadable
        writer = cv2.VideoWriter(out_path, cv2.VideoWriter_fourcc(*"mp4v"), series.fps, (W, H))

    k = 0
    T = len(series.t)
    try:
        for idx, frame in source():
            if k >= T:
                break
            if idx != int(series.frame_idx[k]):
                continue
            if (frame.shape[1], frame.shape[0]) != (W, H):
                frame = cv2.resize(frame, (W, H), interpolation=cv2.INTER_AREA)
            img = np.ascontiguousarray(frame.copy())
            _draw_frame(img, k, series, result, P, facing)
            if proc:
                proc.stdin.write(img.tobytes())
            else:
                writer.write(img)
            k += 1
    finally:
        if proc:
            try:
                proc.stdin.close()
            except Exception:
                pass
            err = proc.stderr.read().decode("utf-8", "ignore")
            if proc.wait() != 0:
                raise RuntimeError(f"ffmpeg failed: {err[:300]}")
        if writer:
            writer.release()
    if k == 0:
        raise RuntimeError("No frames were rendered.")
    return out_path


# ───────────────────────── one-image report ─────────────────────────
def _font(size: int, bold: bool = False):
    from PIL import ImageFont

    for path in (
        f"/usr/share/fonts/truetype/dejavu/DejaVuSans{'-Bold' if bold else ''}.ttf",
        f"/usr/share/fonts/dejavu/DejaVuSans{'-Bold' if bold else ''}.ttf",
        f"/Library/Fonts/Arial{' Bold' if bold else ''}.ttf",
    ):
        if os.path.isfile(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def _wrap(draw, text: str, font, max_w: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = f"{cur} {w}".strip()
        if draw.textlength(t, font=font) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render_report_png(report: dict[str, Any], out_path: str, *, title: str = "Romanian Deadlift", date_text: str = "") -> str:
    from PIL import Image, ImageDraw

    W, M = 1080, 44
    img = Image.new("RGB", (W, 4200), BG)
    d = ImageDraw.Draw(img)
    inner_w = W - 2 * M
    y = M

    d.text((M, y), "ADA2PHYSIQUE  ·  FORM CHECK", font=_font(20, True), fill=TEAL)
    conf = report["quality"]["confidence"]
    conf_col = {"high": GREEN, "medium": AMBER, "low": RED}[conf]
    chip = f"Confidence: {conf.title()}"
    cw = int(d.textlength(chip, font=_font(20, True))) + 36
    d.rounded_rectangle((W - M - cw, y - 8, W - M, y + 32), 20, outline=conf_col, width=2)
    d.text((W - M - cw + 18, y), chip, font=_font(20, True), fill=conf_col)
    y += 52
    d.text((M, y), title, font=_font(56, True), fill=TEXT)
    y += 76
    bits = []
    if report.get("load_kg"):
        bits.append(f"{report['load_kg']:g} kg")
    bits.append(f"{report['summary']['reps']} reps")
    if date_text:
        bits.append(date_text)
    d.text((M, y), "  ·  ".join(bits), font=_font(26), fill=MUTED)
    y += 56

    s = report["summary"]
    fixes = [f for f in report["findings"] if f["severity"] == "fix"]
    goods = [f for f in report["findings"] if f["severity"] == "good"]
    notes = [f for f in report["findings"] if f["severity"] == "info"] + report.get("quality_notes", [])

    # metric tiles
    if s["reps"]:
        unit = "cm" if report["quality"]["scale"] == "cm" else "%"
        drift = s["bar_drift_mean"] * (0.779 * 100 if unit == "%" else 0)  # % of height when relative
        tiles = [
            ("HINGE", f"{s['hinge_deg_mean']:.0f}°", "torso at bottom"),
            ("KNEE BEND", f"{s['knee_bottom_deg_mean']:.0f}°", "at bottom"),
            ("TEMPO", f"{s['down_s_mean']:.1f} / {s['up_s_mean']:.1f}s", "down / up"),
            ("BAR DRIFT", f"{drift:.0f}%" if unit == "%" else f"{_cm(report, s['bar_drift_mean']):.0f} cm", "sideways per rep"),
        ]
        gap, tw = 16, (inner_w - 3 * 16) // 4
        for i, (lab, val, cap) in enumerate(tiles):
            x0 = M + i * (tw + gap)
            d.rounded_rectangle((x0, y, x0 + tw, y + 150), 22, fill=CARD, outline=EDGE)
            d.text((x0 + 20, y + 18), lab, font=_font(17, True), fill=MUTED)
            d.text((x0 + 20, y + 50), val, font=_font(38, True), fill=TEXT)
            d.text((x0 + 20, y + 108), cap, font=_font(18), fill=MUTED)
        y += 174

    def section(label: str, color, items: list[dict[str, Any]], icon: str, empty: str = ""):
        nonlocal y
        d.text((M, y), label, font=_font(30, True), fill=color)
        y += 46
        if not items and empty:
            d.text((M + 8, y), empty, font=_font(24), fill=MUTED)
            y += 44
        for f in items:
            top = y
            cx, cy = M + 20, y + 22
            d.ellipse((cx - 17, cy - 17, cx + 17, cy + 17), fill=color if icon != "check" else None, outline=color, width=3)
            if icon == "check":
                d.line([(cx - 8, cy), (cx - 2, cy + 7), (cx + 9, cy - 7)], fill=color, width=4)
            elif icon == "bang":
                d.text((cx - 3, cy - 14), "!", font=_font(26, True), fill=BG)
            else:
                d.text((cx - 3, cy - 14), "i", font=_font(26, True), fill=BG)
            d.text((M + 56, top), f["title"], font=_font(26, True), fill=TEXT)
            yy = top + 36
            for line in _wrap(d, f["detail"], _font(22), inner_w - 60):
                d.text((M + 56, yy), line, font=_font(22), fill=MUTED)
                yy += 30
            y = yy + 16
        y += 8

    if report["status"] != "ok":
        section("Couldn't analyse this set", AMBER, report.get("quality_notes", []), "bang")
    else:
        section("Fix", AMBER, fixes, "bang", "Nothing to fix in this set.")
        section("Good", GREEN, goods, "check")
        if notes:
            section("Notes", (120, 190, 255), notes, "info")

    # bar height chart
    ch = report["chart"]
    if report["status"] == "ok" and len(ch["t"]) > 3:
        d.text((M, y), f"Bar height ({ch['unit']})", font=_font(28, True), fill=TEXT)
        y += 48
        cx0, cx1, cy0, cy1 = M + 70, W - M, y, y + 260
        d.rounded_rectangle((M, cy0 - 10, W - M, cy1 + 44), 22, fill=CARD, outline=EDGE)
        t, v = np.array(ch["t"]), np.array(ch["bar_height"], dtype=float)
        lo, hi = float(np.nanmin(v)), float(np.nanmax(v))
        pad = (hi - lo) * 0.12 or 1.0
        lo, hi = lo - pad, hi + pad

        def X(tt):
            return cx0 + (tt - t[0]) / max(1e-6, (t[-1] - t[0])) * (cx1 - 20 - cx0)

        def Y(vv):
            return cy1 - (vv - lo) / (hi - lo) * (cy1 - cy0 - 20)

        for a, b in ch["rep_spans"]:
            d.rectangle((X(a), cy0, X(b), cy1), fill=(18, 40, 44))
        for g in range(4):
            gy = cy0 + g * (cy1 - cy0) / 3
            d.line([(cx0, gy), (cx1 - 20, gy)], fill=EDGE, width=1)
        d.text((M + 16, Y(hi) - 12), f"{hi:.0f}", font=_font(18), fill=MUTED)
        d.text((M + 16, Y(lo) - 18), f"{lo:.0f}", font=_font(18), fill=MUTED)
        pts = [(X(a), Y(b)) for a, b in zip(t, v)]
        d.line(pts, fill=TEAL, width=4, joint="curve")
        for bt, n in zip(ch["rep_bottoms"], range(1, 99)):
            bi = int(np.argmin(np.abs(t - bt)))
            d.ellipse((pts[bi][0] - 7, pts[bi][1] - 7, pts[bi][0] + 7, pts[bi][1] + 7), fill=AMBER)
            d.text((pts[bi][0] - 6, pts[bi][1] - 34), f"{n}", font=_font(18, True), fill=AMBER)
        d.text((cx0, cy1 + 10), "seconds  →   (amber = bottom of each rep)", font=_font(18), fill=MUTED)
        y = cy1 + 70

    for line in _wrap(d, report["disclaimer"], _font(18), inner_w):
        d.text((M, y), line, font=_font(18), fill=MUTED)
        y += 26
    y += M - 6
    img = img.crop((0, 0, W, y))
    img.save(out_path, "PNG", optimize=True)
    return out_path


def _cm(report: dict[str, Any], frac: float) -> float:
    """Fraction of the shoulder→ankle span → cm (valid only when quality.scale == 'cm')."""
    return frac * float(report["quality"].get("cm_per_span") or 0.0)
