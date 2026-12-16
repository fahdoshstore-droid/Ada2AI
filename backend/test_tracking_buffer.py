#!/usr/bin/env python3
"""Compare ByteTrack fragmentation before/after a single new_track_thresh change.

Runs YOLO11n track() on the SAME clip twice:
  - baseline: default bytetrack.yaml (new_track_thresh=0.25)
  - custom:   bytetrack_newthresh.yaml (new_track_thresh=0.45)

Counts total IDs, substantial IDs (>=20 frames) and fleeting IDs (<20 frames).
Does NOT modify YOLO or the tracker; only one tracker config value differs.
"""
import sys
from collections import defaultdict
from ultralytics import YOLO

VIDEO = "/Users/fahadalmuhanna/OKComputer/app/match-clips/ettifaq_muharraq_clip_5003.mp4"


def run(tracker):
    model = YOLO("yolo11n.pt")
    results = model.track(
        VIDEO,
        device="mps",
        conf=0.30,
        iou=0.45,
        classes=[0, 32],
        tracker=tracker,
        vid_stride=2,
        stream=True,
        verbose=False,
    )
    frames_per_id = defaultdict(int)
    for r in results:
        if r.boxes is not None and r.boxes.id is not None:
            for tid in r.boxes.id:
                frames_per_id[int(tid)] += 1
    total = len(frames_per_id)
    substantial = sum(1 for n in frames_per_id.values() if n >= 20)
    fleeting = sum(1 for n in frames_per_id.values() if n < 20)
    long = sum(1 for n in frames_per_id.values() if n >= 100)
    return total, substantial, fleeting, long


if __name__ == "__main__":
    print("=== baseline (default bytetrack.yaml) ===")
    t, s, f, l = run("bytetrack.yaml")
    print(f"  total IDs={t}  substantial(>=20)={s}  fleeting(<20)={f}  long(>=100)={l}")

    print("=== custom (new_track_thresh=0.45) ===")
    t2, s2, f2, l2 = run("/Users/fahadalmuhanna/Ada2AI/backend/vision_core/bytetrack_newthresh.yaml")
    print(f"  total IDs={t2}  substantial(>=20)={s2}  fleeting(<20)={f2}  long(>=100)={l2}")

    print("\n=== comparison ===")
    print(f"  total IDs: {t} -> {t2}  ({(1 - t2/t)*100:.1f}% reduction)")
    print(f"  fleeting:  {f} -> {f2}  ({(1 - f2/f)*100:.1f}% reduction)")
    print(f"  substantial: {s} -> {s2}")
    print(f"  long: {l} -> {l2}")
