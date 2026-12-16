"""
Video Ingestion Module — downloads and prepares match video for analysis.

Supports:
  - YouTube (via yt-dlp)
  - Local file copy
  - Metadata recording (resolution, FPS, duration, source URL)

Usage:
  python ingest_video.py --url "https://www.youtube.com/live/VIDEO_ID" --output ../content-pipeline/input/
  python ingest_video.py --file /path/to/video.mp4 --output ../content-pipeline/input/

Requirements:
  - yt-dlp installed:  pip install yt-dlp  (or brew install yt-dlp)
  - ffmpeg installed:  brew install ffmpeg
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from fractions import Fraction
from datetime import datetime
from pathlib import Path
from typing import Optional


def get_video_metadata(video_path: str) -> dict:
    """Extract video metadata using ffprobe."""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", video_path],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode != 0:
            return {"error": result.stderr}
        data = json.loads(result.stdout)
        streams = data.get("streams", [])
        video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
        fmt = data.get("format", {})
        return {
            "resolution": f"{video_stream.get('width', '?')}x{video_stream.get('height', '?')}",
            "width": int(video_stream.get("width", 0)),
            "height": int(video_stream.get("height", 0)),
            "fps": float(Fraction(video_stream.get("r_frame_rate", "0/1"))) if "/" in video_stream.get("r_frame_rate", "0") else float(video_stream.get("r_frame_rate", 0)),
            "duration": float(fmt.get("duration", 0)),
            "codec": video_stream.get("codec_name", "unknown"),
            "bitrate": int(fmt.get("bit_rate", 0)),
            "file_size": int(fmt.get("size", 0)),
        }
    except Exception as e:
        return {"error": str(e)}


def validate_video_source(video_path: str, source_url: Optional[str] = None,
                          sample_seconds: Optional[list] = None) -> dict:
    """Create a source-validation record without assuming match identity.

    Validation is intentionally limited to media facts and decode evidence.
    A playable video is not automatically declared a football match; callers
    must supply or separately verify match identity and half boundaries.
    """
    path = Path(video_path)
    metadata = get_video_metadata(str(path))
    record = {
        "source_type": "youtube" if source_url else "local_file",
        "source_url": source_url or "",
        "video_path": str(path),
        "exists": path.is_file(),
        "metadata": metadata,
        "decode_validation": {"status": "not_run", "samples": []},
        "match_identity": {
            "status": "unverified",
            "teams": None,
            "competition": None,
            "date": None,
            "venue": None,
            "first_half_boundary": None,
            "second_half_boundary": None,
        },
        "provenance": "VERIFIED" if "error" not in metadata else "UNAVAILABLE",
        "warnings": [],
    }
    if not path.is_file() or "error" in metadata:
        record["decode_validation"] = {"status": "failed", "samples": []}
        return record

    import cv2
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        record["decode_validation"] = {"status": "failed", "samples": []}
        return record
    duration = float(metadata.get("duration") or 0)
    points = sample_seconds if sample_seconds is not None else [0.0, max(0.0, duration / 2), max(0.0, duration - 1.0)]
    samples = []
    for seconds in points:
        cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, float(seconds)) * 1000)
        ok, frame = cap.read()
        samples.append({"timestamp": round(float(seconds), 3), "decoded": bool(ok),
                        "shape": list(frame.shape) if ok else None})
    cap.release()
    decoded = [s for s in samples if s["decoded"]]
    record["decode_validation"] = {
        "status": "passed" if decoded else "failed",
        "samples": samples,
        "decoded_sample_count": len(decoded),
    }
    if not decoded:
        record["provenance"] = "UNAVAILABLE"
    record["football_content_validation"] = {
        "status": "human_or_external_review_required",
        "provenance": "UNAVAILABLE",
        "note": "Media decode does not prove that the source contains one football match.",
    }
    return record


def download_youtube(url: str, output_dir: str, max_height: int = 720) -> str:
    """Download video from YouTube using yt-dlp.
    
    Args:
        url: YouTube URL (video or live)
        output_dir: Directory to save the video
        max_height: Maximum video height (720p default for faster processing)
    
    Returns:
        Path to the downloaded video file
    """
    output_template = os.path.join(output_dir, "match_%(id)s.%(ext)s")
    
    cmd = [
        "yt-dlp",
        "-f", f"bestvideo[height<={max_height}]+bestaudio/best[height<={max_height}]/best",
        "--merge-output-format", "mp4",
        "-o", output_template,
        "--no-warnings",
        url,
    ]
    
    print(f"[ingest] Downloading from YouTube: {url}")
    print(f"[ingest] Command: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"[ingest] ERROR: {result.stderr}")
        sys.exit(1)
    
    # Find the downloaded file
    for f in os.listdir(output_dir):
        if f.startswith("match_") and f.endswith(".mp4"):
            return os.path.join(output_dir, f)
    
    print("[ingest] ERROR: Downloaded file not found")
    sys.exit(1)


def copy_local_file(src: str, output_dir: str) -> str:
    """Copy a local video file to the input directory."""
    dest = os.path.join(output_dir, f"match_{Path(src).stem}.mp4")
    shutil.copy2(src, dest)
    print(f"[ingest] Copied {src} → {dest}")
    return dest


def record_metadata(video_path: str, source_url: str = None, extraction_method: str = "unknown") -> dict:
    """Record video metadata as a JSON sidecar file."""
    metadata = get_video_metadata(video_path)
    metadata.update({
        "source_url": source_url or "",
        "extraction_method": extraction_method,
        "ingested_at": datetime.utcnow().isoformat() + "Z",
        "video_path": video_path,
    })
    metadata["source_validation"] = validate_video_source(video_path, source_url).get("decode_validation", {})
    
    sidecar = video_path.replace(".mp4", "_metadata.json")
    with open(sidecar, "w") as f:
        json.dump(metadata, f, indent=2)
    
    print(f"[ingest] Metadata recorded: {sidecar}")
    print(f"[ingest] Resolution: {metadata.get('resolution', '?')}")
    print(f"[ingest] FPS: {metadata.get('fps', '?')}")
    print(f"[ingest] Duration: {metadata.get('duration', '?')}s")
    
    return metadata


def main():
    parser = argparse.ArgumentParser(description="Ingest match video for Ada2AI analysis")
    parser.add_argument("--url", help="YouTube URL to download")
    parser.add_argument("--file", help="Local video file to copy")
    parser.add_argument("--output", default="../content-pipeline/input/", help="Output directory")
    parser.add_argument("--max-height", type=int, default=720, help="Max video height (default 720p)")
    
    args = parser.parse_args()
    
    os.makedirs(args.output, exist_ok=True)
    
    if args.url:
        video_path = download_youtube(args.url, args.output, args.max_height)
        record_metadata(video_path, source_url=args.url, extraction_method="yt-dlp")
    elif args.file:
        video_path = copy_local_file(args.file, args.output)
        record_metadata(video_path, source_url=args.file, extraction_method="local_copy")
    else:
        print("ERROR: Provide --url or --file")
        parser.print_help()
        sys.exit(1)
    
    print(f"\n[ingest] Video ready at: {video_path}")
    print(f"[ingest] Next step: POST /analyze/full with this video file")


if __name__ == "__main__":
    main()
