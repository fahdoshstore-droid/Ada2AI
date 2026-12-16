#!/usr/bin/env python3
"""Re-apply jersey classification on EXISTING detection/tracking results.

Does NOT re-run YOLO or ByteTrack: it reads analysis_result.json (track_id +
frame_index + image center) and re-reads the ORIGINAL video frames to crop
torso regions, then runs the FIXED JerseyColorTeamClassifier.

Verifies video/frame timing (frame_index == timestamp_sec * fps) before
cropping, and writes per-track torso crops as visual evidence.
"""
import sys, json
from pathlib import Path
from collections import defaultdict

import cv2

BACKEND = Path.home() / "Ada2AI" / "backend"
sys.path.insert(0, str(BACKEND))
from vision_core.team_classifier import JerseyColorTeamClassifier

VIDEO = Path.home() / "OKComputer" / "app" / "match-clips" / "ettifaq_muharraq_clip_5003.mp4"
RESULT = Path.home() / "OKComputer" / "app" / "match-clips" / "analysis_result.json"
OUTDIR = Path.home() / "OKComputer" / "app" / "match-clips" / "team_evidence"
OUTDIR.mkdir(exist_ok=True)

et = json.loads(RESULT.read_text())
obs = et["replay_artifact"]["observations"]
players = et["players"]
persistent = set(int(t) for t in players.keys())

cap = cv2.VideoCapture(str(VIDEO))
fps = cap.get(cv2.CAP_PROP_FPS)
W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))   # 1280
H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))  # 720

# group observations by track_id
by_track = defaultdict(list)
for o in obs:
    by_track[int(o["track_id"])].append(o)

print(f"video {W}x{H} @ {fps}fps; {len(by_track)} unique track ids; {len(persistent)} persistent")

# verify timing: frame_index should == timestamp_sec * fps
timing_ok = True
for o in obs[:2000]:
    expected = round(o["timestamp_sec"] * fps)
    if abs(int(o["frame_index"]) - expected) > 1:
        timing_ok = False
        print(f"  TIMING MISMATCH: frame_index={o['frame_index']} vs ts*fps={expected}")
        break
print(f"timing check (frame_index == ts*fps): {'OK' if timing_ok else 'MISMATCH'}")

classifier = JerseyColorTeamClassifier()
N_SAMPLE = 20
# player bbox estimate around center (broadcast 720p average)
BW, BH = 26, 70

track_meta = {}  # tid -> (representative frame, center)

for tid, items in by_track.items():
    items = sorted(items, key=lambda o: o["frame_index"])
    n = len(items)
    step = max(1, n // N_SAMPLE)
    picked = items[::step][:N_SAMPLE]
    if not picked:
        continue
    mid = picked[len(picked) // 2]
    track_meta[tid] = mid
    for o in picked:
        fidx = int(o["frame_index"])
        cx = o["image"]["x"] * W
        cy = o["image"]["y"] * H
        bbox = [cx - BW / 2, cy - BH / 2, cx + BW / 2, cy + BH / 2]
        cap.set(cv2.CAP_PROP_POS_FRAMES, fidx)
        ret, frame = cap.read()
        if not ret:
            continue
        classifier.add_detection(frame, bbox, tid)

assignments, info = classifier.classify()
cap.release()

print("\n=== AFTER (fixed classifier) ===")
print(f"  red   : {info['red_count']}")
print(f"  white : {info['white_count']}")
print(f"  unknown: {info['unknown_count']}")
print(f"  tracks_considered: {info['tracks_considered']}")

# per-track detail for persistent tracks
print("\n=== persistent tracks (label) ===")
for tid in sorted(persistent):
    lbl = assignments.get(tid, None)
    name = {1: "RED", 2: "WHITE", None: "UNKNOWN"}[lbl]
    fv = players.get(str(tid), {}).get("frames_visible", "?")
    print(f"  track {tid}: {name:8s} (frames_visible={fv})")

# save visual evidence: torso crop per persistent track + a few others
def save_crop(tid, label_name):
    o = track_meta.get(tid)
    if not o:
        return
    fidx = int(o["frame_index"])
    cx = o["image"]["x"] * W
    cy = o["image"]["y"] * H
    cap2 = cv2.VideoCapture(str(VIDEO))
    cap2.set(cv2.CAP_PROP_POS_FRAMES, fidx)
    ret, frame = cap2.read()
    cap2.release()
    if not ret:
        return
    # draw full crop (torso band) upscaled for visibility
    x1 = int(cx - BW / 2); y1 = int(cy - BH / 2)
    x2 = int(cx + BW / 2); y2 = int(cy + BH / 2)
    ty1 = y1 + int((y2 - y1) * 0.15); ty2 = y1 + int((y2 - y1) * 0.62)
    tx1 = x1 + int((x2 - x1) * 0.22); tx2 = x1 + int((x2 - x1) * 0.78)
    torso = frame[ty1:ty2, tx1:tx2]
    torso_up = cv2.resize(torso, (torso.shape[1] * 8, torso.shape[0] * 8), interpolation=cv2.INTER_NEAREST)
    out = OUTDIR / f"track_{tid}_{label_name}.png"
    cv2.imwrite(str(out), torso_up)

for tid in sorted(persistent):
    lbl = assignments.get(tid, None)
    name = {1: "RED", 2: "WHITE", None: "UNKNOWN"}[lbl]
    save_crop(tid, name)

print(f"\nvisual evidence saved to {OUTDIR} ({len(list(OUTDIR.glob('*.png')))} crops)")

# write summary json for the report
summary = {
    "before": {"method": "jersey_torso_colour_clustering", "cluster_sizes": [277, 30]},
    "after": {
        "method": info["method"],
        "red_count": info["red_count"],
        "white_count": info["white_count"],
        "unknown_count": info["unknown_count"],
        "tracks_considered": info["tracks_considered"],
        "persistent_labels": {str(t): assignments.get(t, None) for t in sorted(persistent)},
    },
}
(OUTDIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
print("summary.json written")
