#!/usr/bin/env python3
"""Build a human-readable report from the retained Manchester–Liverpool run summary.

This intentionally does not invoke the CV pipeline.  The full run did not retain
its detailed track/story/script/graphics payloads, so those fields stay explicit
UNAVAILABLE instead of being reconstructed from older runs.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "acceptance"

UNAVAILABLE = "UNAVAILABLE"
MATCH_ID = "8f4a40f5-e4c5-4675-a0a6-20131edbee1b"
VIDEO = ROOT / "content-pipeline" / "input" / "match_05ny1bmo-Kk.mp4"

report = {
    "report_version": "1.0",
    "report_type": "real_match_acceptance_report",
    "generated_from": "retained full-run summary; no CV rerun performed",
    "match": {
        "title": "Manchester City vs Liverpool",
        "source_url": "https://www.youtube.com/watch?v=05ny1bmo-Kk",
        "competition": "Emirates FA Cup",
        "match_date": "2026-04-04",
        "venue": "Etihad Stadium",
        "score": "Manchester City 4–0 Liverpool",
        "match_id": MATCH_ID,
        "source_file": str(VIDEO),
        "source_file_bytes": 501988921,
        "source_video": {"duration_seconds": 5628.052608, "resolution": "640x360", "fps": 25, "codec": "h264", "full_decode_verified": True},
        "metadata_provenance": "VERIFIED (official match metadata; source video probe)",
    },
    "processing": {
        "duration_seconds": 5628.0,
        "duration_display": "1:33:48",
        "frames_processed": 5628,
        "effective_sampling": "1 frame/second from 25 fps source (frame stride 25)",
        "processing_time_seconds": 127.87,
        "processing_time_display": "2m 07.87s",
        "player_detector": "YOLO11n",
        "tracker": "ByteTrack",
        "raw_frames_persisted": False,
        "provenance": "VERIFIED for execution counters; DERIVED for sampled-frame rate",
    },
    "player_tracking": {
        "anonymous_track_count": 43,
        "identity_confirmed": False,
        "track_id_equals_player_id": False,
        "detailed_track_summaries": UNAVAILABLE,
        "unavailable_reason": "The completed run retained only the aggregate count, not the 43 per-track summary objects.",
        "available_measurements": ["anonymous track count", "detector/tracker observations used by the run"],
        "provenance": "VERIFIED aggregate / DERIVED tracking output",
    },
    "team_classification": {
        "team_count": 2,
        "method": "jersey_torso_colour_clustering",
        "tracks_considered": 3765,
        "cluster_sizes": [1838, 1927],
        "confidence": 0.629,
        "fallback_used": False,
        "club_identity": UNAVAILABLE,
        "accuracy_validation": UNAVAILABLE,
        "validation_status": "not validated without frame-level ground truth",
        "provenance": "HEURISTIC",
    },
    "positioning": {
        "coordinate_space": "image space / normalized image coordinates",
        "pitch_calibration": UNAVAILABLE,
        "pixel_to_pitch_coordinates": UNAVAILABLE,
        "physical_distances_and_speeds": UNAVAILABLE,
        "detailed_position_arrays": UNAVAILABLE,
        "unavailable_reason": "No independently validated pitch landmarks/homography or retained position arrays were available in the completed run.",
        "provenance": "DERIVED image-space only; calibrated metrics UNAVAILABLE",
    },
    "ball_and_events": {
        "frames_seen": 5628,
        "ball_observed_frames": 78,
        "coverage": 0.0139,
        "max_gap_frames": 503,
        "gap_count": 71,
        "association_count": 110,
        "mean_confidence": 0.7244,
        "raw_ball_observations": "NOT RETAINED FROM RUN",
        "raw_observation_rows": UNAVAILABLE,
        "raw_observation_summary": "The retained summary reports only 78 observed frames, coverage, gaps, associations, and mean confidence; it contains no frame/timestamp/box/confidence rows to display.",
        "pass": UNAVAILABLE,
        "possession": UNAVAILABLE,
        "shot": UNAVAILABLE,
        "transition": UNAVAILABLE,
        "event_count_reported_by_run": 341,
        "event_provenance": "HEURISTIC/DERIVED where emitted; ball-dependent event types remain UNAVAILABLE",
    },
    "coach_and_tactical": {
        "coach_output_keys_emitted": ["starting_formation", "tactical_shape", "playing_style", "formation_changes", "substitutions", "substitution_impacts", "confidence", "provenance", "substitution_evidence"],
        "coach_analysis_payload": UNAVAILABLE,
        "unit_labels_emitted": ["defense", "midfield", "attack"],
        "tactical_conclusions": UNAVAILABLE,
        "substitution_impact": UNAVAILABLE,
        "unavailable_reason": "Only output keys were retained in the run summary; evidence-bearing payloads were not retained.",
        "provenance": "UNAVAILABLE for detailed conclusions; any generated interpretation must not be treated as verified",
    },
    "season": {
        "total_matches_analyzed": 0,
        "total_player_tracks": 0,
        "total_analysis_rows": 0,
        "status": "insufficient_data",
        "message": "0 match(es) with 0 analysis rows. Season intelligence requires 2+ matches.",
        "available_queries": ["most_improved_player", "most_declining_player", "best_defensive_improvement", "current_vs_previous_match", "first_5_vs_latest_5", "team_trajectory", "possession_vs_chance_creation_mismatch"],
        "unavailable_queries": ["most_impactful_coach", "pressure_performance"],
        "provenance": "UNAVAILABLE",
    },
    "editorial": {
        "stories_generated": 7,
        "story_items": [],
        "story_payload": UNAVAILABLE,
        "script_sections_generated": 9,
        "script_sections": [],
        "script_payload": UNAVAILABLE,
        "graphics_keys_emitted": ["comparison_chart", "formation", "heatmap_data", "match_id", "player_cards", "provenance_note", "radar_data", "team_cards", "timeline", "substitution_impact", "trend_graph"],
        "graphics_payload": UNAVAILABLE,
        "visualizations": [],
        "unavailable_reason": "Counts and keys were logged, but the completed run did not persist the generated editorial/graphics objects or heatmap arrays.",
        "provenance": "LLM_INTERPRETATION/DERIVED only when source payload is retained; current payloads UNAVAILABLE",
    },
    "supabase": {
        "match_row_created": True,
        "match_id": MATCH_ID,
        "analysis_write": "FAILED",
        "analysis_rows_written": 0,
        "read_back_before_restart": "NOT AVAILABLE",
        "read_back_after_restart": "NOT AVAILABLE",
        "dashboard_payload_verified": False,
        "reason": "The runtime persistence attempt refused the unknown/missing match analysis write; the app had anon/read-only configuration and no SUPABASE_SERVICE_ROLE_KEY. The match metadata row exists, but the full analysis was not persisted.",
        "rls_weakened": False,
        "provenance": "VERIFIED for match-row state; VERIFIED failure for analysis persistence",
    },
    "unavailable_metrics": ["verified player identity", "pitch calibration", "pitch coordinates", "physical distance", "physical speed", "pass events", "possession", "shots", "transitions", "detailed per-track summaries", "detailed coach conclusions", "substitution impact", "season comparisons", "story text", "script text", "graphics payloads", "heatmap visualization"],
    "evidence_retention": {
        "full_run_summary_retained": True,
        "detailed_analysis_payload_retained": False,
        "older_partial_artifacts_used": False,
        "reason": "Older partial artifacts were deliberately excluded because they are not the completed Manchester–Liverpool run.",
    },
    "artifact_recovery": {
        "current_run_detailed_artifacts_found": False,
        "rejected_artifacts": [
            {"path": "/private/tmp/ada2ai_full_validation.json", "reason": "older/different run: match_id 1, 21 players; not the 43-track 5,628-frame run"},
            {"path": "/private/tmp/ada2ai_match_intelligence_output.json", "reason": "older/different run: match_id 1, 4 players"},
            {"path": "/private/tmp/ada_acceptance_intelligence.json", "reason": "older/different run: match_id null, 5 players"},
            {"path": "/private/tmp/ada_acceptance_cv.json", "reason": "older partial CV run: 10-minute acceptance sample, not the full match"},
        ],
        "policy": "No older or synthetic artifacts were merged into this report.",
    },
}


def esc(value: object) -> str:
    return html.escape(str(value))


def badge(value: object) -> str:
    text = esc(value)
    cls = "unavailable" if "UNAVAILABLE" in text or "FAILED" in text or "NOT AVAILABLE" in text else "status"
    return f'<span class="badge {cls}">{text}</span>'


def rows(mapping: dict) -> str:
    return "".join(f"<tr><th>{esc(k.replace('_', ' ').title())}</th><td>{badge(json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)}</td></tr>" for k, v in mapping.items())


def section(title: str, body: str) -> str:
    return f"<section><h2>{esc(title)}</h2>{body}</section>"


def table(mapping: dict) -> str:
    return f'<div class="table-wrap"><table>{rows(mapping)}</table></div>'


def build_html() -> str:
    p = report["processing"]
    m = report["match"]
    tracking = report["player_tracking"]
    team = report["team_classification"]
    ball = report["ball_and_events"]
    coach = report["coach_and_tactical"]
    editorial = report["editorial"]
    sb = report["supabase"]
    season = report["season"]
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ada2AI Acceptance Report — Manchester City vs Liverpool</title>
<style>
:root{{--bg:#0b1020;--panel:#121a2e;--line:#263454;--text:#e8eefc;--muted:#9eacc8;--good:#45d19a;--warn:#f4bd62;--bad:#ff7f8f;--accent:#78a9ff}}
*{{box-sizing:border-box}} body{{margin:0;background:linear-gradient(135deg,#080d1a,#101a31);color:var(--text);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}} main{{max-width:1180px;margin:auto;padding:38px 22px 70px}} h1{{font-size:34px;margin:0 0 5px}} h2{{font-size:21px;margin:0 0 16px;color:#cfe0ff}} h3{{font-size:16px;color:#cfe0ff}} p{{color:var(--muted)}} section{{background:rgba(18,26,46,.92);border:1px solid var(--line);border-radius:14px;padding:22px;margin:18px 0;box-shadow:0 12px 35px #02050d55}} .hero{{border-color:#4b73b5}} .subtitle{{margin-top:0;color:var(--muted)}} .alert{{border-left:4px solid var(--bad);padding:13px 16px;background:#321a2a;color:#ffd9df;border-radius:8px;margin:18px 0}} .grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:12px}} .card{{background:#0e1628;border:1px solid var(--line);border-radius:10px;padding:15px}} .card .value{{font-size:25px;font-weight:700;color:#fff}} .card .label{{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.08em}} table{{border-collapse:collapse;width:100%}} th,td{{text-align:left;vertical-align:top;padding:10px 12px;border-bottom:1px solid var(--line)}} th{{width:31%;color:#b4c5e6;font-weight:600}} td{{color:#f4f7ff;word-break:break-word}} .badge{{display:inline-block;max-width:100%;white-space:pre-wrap;color:#dce8ff}} .badge.unavailable{{color:#ffbdc6}} .status{{color:#8ff0be}} ul{{color:var(--muted);padding-left:22px}} li{{margin:5px 0}} code{{color:#bcd3ff}} a{{color:var(--accent)}} .mono{{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px}} .empty{{padding:22px;border:1px dashed #5b3f55;border-radius:10px;color:#ffbdc6;background:#1a1322}} footer{{color:var(--muted);font-size:12px;margin-top:26px}}
</style></head><body><main>
<section class="hero"><h1>Ada2AI real-match acceptance report</h1><p class="subtitle">Manchester City vs Liverpool · generated from the existing completed run · no CV rerun performed</p><div class="alert"><strong>Evidence-retention limitation:</strong> the completed run retained aggregate counters and status summaries, but not the detailed 43 track objects, story text, script sections, graphics payloads, or heatmap arrays. This report does not substitute older artifacts and marks those outputs <strong>UNAVAILABLE</strong>.</div><div class="grid"><div class="card"><div class="label">Video duration</div><div class="value">1:33:48</div></div><div class="card"><div class="label">Frames processed</div><div class="value">5,628</div></div><div class="card"><div class="label">Processing time</div><div class="value">127.87s</div></div><div class="card"><div class="label">Anonymous tracks</div><div class="value">43</div></div><div class="card"><div class="label">Raw events reported</div><div class="value">341</div></div><div class="card"><div class="label">Supabase analysis write</div><div class="value" style="color:var(--bad)">FAILED</div></div></div></section>
{section('Match information', table(m))}
{section('Full-match processing summary', table(p))}
{section('Player tracking and anonymous track summaries', table(tracking) + '<div class="empty">Detailed per-track summaries are UNAVAILABLE. The retained evidence supports only the aggregate count of 43 anonymous tracks. No player identity is asserted, and no track_id is equated with player_id.</div>')}
{section('Team classification', table(team))}
{section('Image-space positioning and calibration', table(report['positioning']) + '<div class="empty">No pitch calibration or physical metric visualization is shown. The source/run evidence supports image-space processing only; calibrated pitch coordinates are UNAVAILABLE.</div>')}
{section('Ball evidence and events', table(ball) + '<div class="empty">The summary confirms 78 observed frames, but the raw frame/timestamp/box rows were NOT RETAINED FROM RUN. No raw-observation table or event inference is fabricated here.</div>')}
{section('Coach and tactical/unit analysis', table(coach) + '<div class="empty">The run summary proves that coach/unit output keys were emitted, not that the detailed evidence-bearing values were retained. Detailed coach conclusions, formations, tactical claims, and substitution impact are UNAVAILABLE in this report.</div>')}
{section('Historical / season intelligence', table(season))}
{section('Generated stories, weekly script, and graphics', table({'Stories generated': editorial['stories_generated'], 'Story text': UNAVAILABLE, 'Script sections generated': editorial['script_sections_generated'], 'Script text': UNAVAILABLE, 'Graphics keys emitted': editorial['graphics_keys_emitted'], 'Graphics payload': UNAVAILABLE, 'Heatmap / visualizations': UNAVAILABLE, 'Provenance': editorial['provenance']}) + '<div class="empty"><strong>7 stories</strong> and <strong>9 script sections</strong> were counted by the run, but their content was not retained. No graphics preview is rendered because no real graphics/heatmap data is available in the retained artifacts.</div>')}
{section('Provenance legend', '<div class="grid"><div class="card"><h3>VERIFIED</h3><p>Directly measured or explicitly confirmed by the retained run/source probe.</p></div><div class="card"><h3>DERIVED</h3><p>Computed from retained measured data, such as sampling rate or image-space status.</p></div><div class="card"><h3>HEURISTIC</h3><p>Rule/model grouping without ground-truth accuracy validation.</p></div><div class="card"><h3>LLM_INTERPRETATION</h3><p>Editorial interpretation; requires retained source evidence to be reviewable.</p></div><div class="card"><h3>UNAVAILABLE</h3><p>Evidence or payload was not retained or was not defensible; no value is invented.</p></div></div>')}
{section('Supabase persistence and dashboard verification', table(sb) + '<div class="empty">The match metadata row exists, but the full analysis was not written. Therefore backend-restart read-back and dashboard payload verification did not pass for this run.</div>')}
{section('Artifact recovery audit', table(report['artifact_recovery']) + '<div class="empty">Older artifacts were inspected and rejected because their run identity and counts do not match this full-match execution.</div>')}
{section('Explicit unavailable metrics', '<ul>' + ''.join(f'<li>{esc(x)}</li>' for x in report['unavailable_metrics']) + '</ul>')}
<footer>Source file: <span class="mono">{esc(str(VIDEO))}</span><br>Machine-readable companion: <a href="./manchester-city-liverpool-acceptance.json">manchester-city-liverpool-acceptance.json</a></footer>
</main></body></html>'''


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "manchester-city-liverpool-acceptance.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "manchester-city-liverpool-acceptance.html").write_text(build_html(), encoding="utf-8")
    print(OUT / "manchester-city-liverpool-acceptance.html")
    print(OUT / "manchester-city-liverpool-acceptance.json")


if __name__ == "__main__":
    main()
