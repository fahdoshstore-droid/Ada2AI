#!/usr/bin/env python3
"""Re-run kit-colour team classification on EXISTING tracking results.

Manual evidence script, not a unit test (pytest collects nothing here: all
work happens under ``main()``). It does NOT re-run YOLO or ByteTrack: it reads
an analysis_result.json (track_id + frame_index + image centre), re-reads the
ORIGINAL video frames to crop torsos, runs ``KitColourTeamClassifier`` (the
replacement for the old red/white ``JerseyColorTeamClassifier``) and writes
per-track torso crops as visual evidence.

usage: python test_jersey_classifier.py [--video PATH] [--result PATH] [--out DIR]
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
CLIPS = Path.home() / "OKComputer" / "app" / "match-clips"
N_SAMPLE = 20
BW, BH = 26, 70  # player box estimate around the centre (720p broadcast)


def _bbox(o, W, H):
    cx, cy = o["image"]["x"] * W, o["image"]["y"] * H
    return [cx - BW / 2, cy - BH / 2, cx + BW / 2, cy + BH / 2]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--video", type=Path, default=CLIPS / "ettifaq_muharraq_clip_5003.mp4")
    ap.add_argument("--result", type=Path, default=CLIPS / "analysis_result.json")
    ap.add_argument("--out", type=Path, default=CLIPS / "team_evidence")
    args = ap.parse_args(argv)

    import cv2
    sys.path.insert(0, str(BACKEND))
    from vision_core.team_classifier import KitColourTeamClassifier

    for p in (args.video, args.result):
        if not p.exists():
            print(f"missing input: {p}")
            return 2
    args.out.mkdir(parents=True, exist_ok=True)

    et = json.loads(args.result.read_text())
    obs = et["replay_artifact"]["observations"]
    players = et.get("players", {})
    persistent = {int(t) for t in players}

    cap = cv2.VideoCapture(str(args.video))
    fps = cap.get(cv2.CAP_PROP_FPS)
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    by_track = defaultdict(list)
    for o in obs:
        if o.get("track_id") is not None and o.get("image"):
            by_track[int(o["track_id"])].append(o)
    print(f"video {W}x{H} @ {fps}fps; {len(by_track)} track ids; {len(persistent)} persistent")

    mismatch = next((o for o in obs[:2000]
                     if abs(int(o["frame_index"]) - round(o["timestamp_sec"] * fps)) > 1), None)
    print(f"timing check (frame_index == ts*fps): {'OK' if mismatch is None else 'MISMATCH'}")

    classifier = KitColourTeamClassifier()
    track_meta = {}
    for tid, items in by_track.items():
        items = sorted(items, key=lambda o: o["frame_index"])
        picked = items[::max(1, len(items) // N_SAMPLE)][:N_SAMPLE]
        if not picked:
            continue
        track_meta[tid] = picked[len(picked) // 2]
        for o in picked:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(o["frame_index"]))
            ok, frame = cap.read()
            if ok:
                classifier.add_detection(frame, _bbox(o, W, H), tid, o.get("timestamp_sec"))
    assignments, info = classifier.classify()

    print("\n=== kit-colour clustering ===")
    print(f"  status : {info['status']}" + (f" ({info.get('reason')})" if info.get("reason") else ""))
    for team in ("1", "2"):
        kit = (info.get("team_kits") or {}).get(team, {})
        print(f"  team {team}: {info[f'team_{team}_count']} tracks, kit {kit.get('hex', '?')}")
    print(f"  other  : {info['other_count']} (referee / goalkeepers)")
    print(f"  unknown: {info['unknown_count']}")
    print(f"  tracks_considered: {info['tracks_considered']}")

    names = {1: "TEAM1", 2: "TEAM2", None: "OTHER"}
    for tid in sorted(persistent):
        o = track_meta.get(tid)
        label = names[assignments.get(tid)]
        print(f"  track {tid}: {label:6s} (frames_visible={players.get(str(tid), {}).get('frames_visible', '?')})")
        if not o:
            continue
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(o["frame_index"]))
        ok, frame = cap.read()
        if not ok:
            continue
        x1, y1, x2, y2 = (int(v) for v in _bbox(o, W, H))
        torso = frame[max(0, y1 + int((y2 - y1) * 0.15)):max(0, y1 + int((y2 - y1) * 0.55)),
                      max(0, x1 + int((x2 - x1) * 0.25)):max(0, x1 + int((x2 - x1) * 0.75))]
        if torso.size:
            up = cv2.resize(torso, (torso.shape[1] * 8, torso.shape[0] * 8), interpolation=cv2.INTER_NEAREST)
            cv2.imwrite(str(args.out / f"track_{tid}_{label}.png"), up)
    cap.release()

    summary = {"method": info["method"], "status": info["status"],
               "team_1_count": info["team_1_count"], "team_2_count": info["team_2_count"],
               "other_count": info["other_count"], "unknown_count": info["unknown_count"],
               "team_kits": info.get("team_kits"),
               "persistent_labels": {str(t): assignments.get(t) for t in sorted(persistent)}}
    (args.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nevidence + summary.json written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
