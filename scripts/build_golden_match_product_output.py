#!/usr/bin/env python3
"""Render the retained Golden Match artifact as the product output.

No analysis is run here. The JSON is copied from the completed run and the
presenter handoff is a deterministic view of the retained nine script sections.
"""
from __future__ import annotations
import html
import json
from pathlib import Path

SOURCE = Path('/private/tmp/ada2ai_golden_match_run_artifact.json')
OUT = Path(__file__).resolve().parents[1] / 'reports' / 'acceptance'
JSON_OUT = OUT / 'golden-match-product-output.json'
HTML_OUT = OUT / 'golden-match-product-output.html'

def esc(v): return html.escape(str(v))
def pretty(v): return json.dumps(v, ensure_ascii=False, indent=2)
def pre(v): return '<pre>' + esc(pretty(v)) + '</pre>'
def badge(v):
    s = esc(v)
    cls = 'na' if any(x in s.upper() for x in ('UNAVAILABLE', 'NOT_AVAILABLE', 'NOT VALIDATED')) else 'ok'
    return f'<span class="badge {cls}">{s}</span>'
def table(items):
    return '<table>' + ''.join(f'<tr><th>{esc(k)}</th><td>{badge(v) if not isinstance(v,(dict,list)) else pre(v)}</td></tr>' for k,v in items.items()) + '</table>'
def section(title, body): return f'<section><h2>{esc(title)}</h2>{body}</section>'

def main():
    if not SOURCE.exists(): raise SystemExit(f'missing completed artifact: {SOURCE}')
    artifact = json.loads(SOURCE.read_text(encoding='utf-8'))
    script = artifact['weekly_script']
    presenter = {
        'status': 'SCRIPT_READY; VOICE_AVATAR_AND_FINAL_VIDEO_UNAVAILABLE',
        'provenance': 'DERIVED from retained weekly_script; no new narrative facts added',
        'sections': [
            {'id': s.get('id'), 'title': s.get('title'), 'content': s.get('content'), 'duration_minutes': s.get('duration_minutes'), 'provenance': script.get('provenance')}
            for s in script.get('sections', [])
        ],
        'voice_audio': 'UNAVAILABLE',
        'virtual_presenter': 'UNAVAILABLE',
        'final_broadcast_video': 'UNAVAILABLE',
    }
    report = dict(artifact)
    report['presenter_output'] = presenter
    report['pdf_product_status'] = {
        'completed_paths': ['player evaluation', 'team evaluation', 'defense/midfield/attack output path', 'coach output path', 'technical decision reconstruction path', 'weekly script path', 'graphics data path'],
        'partially_completed_paths': ['player ratings are evidence-limited', 'substitution analysis has no detected substitutions', 'historical analysis framework has zero prior persisted matches', 'presenter package is script-ready only'],
        'data_limited_paths': ['verified identity', 'calibrated physical metrics', 'ball-dependent events', 'final voice/avatar/video delivery'],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    JSON_OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    m=artifact['match_metadata']; p=artifact['processing_metrics']; b=artifact['ball_evidence']; tq=artifact['tracking_quality']; tc=artifact['team_classification']
    tracks=artifact['per_track_player_summaries']
    track_rows=''.join('<tr>' + ''.join(f'<td>{esc(t.get(k, ""))}</td>' for k in ('track_id','team','frames_visible','mean_detection_confidence','max_observation_gap_seconds','first_seen_timestamp','last_seen_timestamp')) + f'<td>{pre(t.get("image_position",{}))}</td></tr>' for t in tracks.values())
    story_html=''.join(f'<article><h3>{i+1}. {esc(s.get("headline"))}</h3><p>Type: {esc(s.get("story_type"))} · Provenance: {badge(s.get("provenance"))} · Confidence: {esc(s.get("confidence"))}</p><ul>'+''.join(f'<li>{esc(e)}</li>' for e in s.get('evidence',[]))+'</ul><p>Actual story card:</p>{pre(s)}</article>' for i,s in enumerate(artifact['stories']))
    script_html=''.join(f'<article><h3>{i+1}. {esc(s.get("title"))} <small>({esc(s.get("id"))})</small></h3><p>Duration: {esc(s.get("duration_minutes"))} minutes · Provenance: {badge(script.get("provenance"))}</p><div class="copy">{esc(s.get("content",""))}</div></article>' for i,s in enumerate(script.get('sections',[])))
    event_html=''.join(f'<tr><td>{esc(e.get("frame"))}</td><td>{esc(e.get("timestamp"))}</td><td>{esc(e.get("event_type"))}</td><td>{badge((e.get("provenance") or {}).get("level", "HEURISTIC") if isinstance(e.get("provenance"),dict) else e.get("provenance", "HEURISTIC"))}</td><td>{esc(e.get("confidence"))}</td><td>{esc(e.get("actors"))}</td></tr>' for e in artifact['raw_event_rows'])
    ball_html=''.join(f'<tr><td>{esc(o.get("frame"))}</td><td>{esc(o.get("timestamp"))}</td><td>{esc(o.get("confidence"))}</td><td>{esc(o.get("bbox"))}</td><td>{badge(o.get("provenance"))}</td></tr>' for o in artifact['raw_ball_observations'])
    html_doc=f'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Ada2AI Golden Match Product Output</title><style>
body{{margin:0;background:#08111f;color:#e8eef8;font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}main{{max-width:1400px;margin:auto;padding:28px}}section,article{{background:#111d30;border:1px solid #2a3b58;border-radius:10px;padding:18px;margin:16px 0}}h1{{font-size:32px;margin:0}}h2{{color:#9fc4ff;margin-top:0}}h3{{color:#d7e6ff}}p,li{{color:#b7c6da}}table{{border-collapse:collapse;width:100%;display:block;overflow:auto}}th,td{{text-align:left;vertical-align:top;padding:8px;border-bottom:1px solid #2a3b58;white-space:nowrap}}th{{color:#9fc4ff}}pre{{white-space:pre-wrap;overflow:auto;background:#0a1424;border-radius:7px;padding:12px;color:#c7d9f5;font-size:12px;max-height:480px}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px}}.card{{background:#0c1728;border:1px solid #2a3b58;padding:14px;border-radius:8px}}.big{{font-size:26px;font-weight:700;color:white}}.muted{{color:#8fa5c1}}.badge{{padding:2px 6px;border-radius:4px;font-size:11px;display:inline-block}}.ok{{color:#8ff0bd;background:#113526}}.na{{color:#ffb5bd;background:#3b1722}}.copy{{white-space:pre-wrap;background:#0a1424;padding:14px;border-radius:7px;color:#eff5ff}}.warning{{border-left:4px solid #ff7b88;background:#321a27;padding:12px;color:#ffd8de}}small{{color:#90a6c3}}
</style></head><body><main><section><h1>Ada2AI Golden Match product output</h1><p>Manchester City vs Liverpool · run_id <code>{esc(artifact['run_id'])}</code> · source: retained completed artifact · no CV rerun</p><div class="warning"><strong>Evidence rule:</strong> this page displays retained outputs exactly as produced. Heuristic outputs are not verified facts; unavailable metrics are not filled.</div><div class="grid"><div class="card"><div class="muted">Match</div><div class="big">{esc(m.get('score'))}</div></div><div class="card"><div class="muted">Frames</div><div class="big">{esc(p.get('frames_processed'))}</div></div><div class="card"><div class="muted">CV time</div><div class="big">{esc(p.get('processing_time_seconds'))}s</div></div><div class="card"><div class="muted">Tracks</div><div class="big">{len(tracks)}</div></div><div class="card"><div class="muted">Stories / script</div><div class="big">{len(artifact['stories'])} / {len(script.get('sections',[]))}</div></div></div></section>
{section('1. Match summary',table(m))}{section('2. Processing metrics',table({**p,'source_video_metadata':artifact['source_video_metadata'],'processing_config':artifact['processing_config']}))}
{section('3. Per-track player table',f'<p>Anonymous track summaries: {len(tracks)}. Track IDs are not player IDs. Fields shown are retained values; image positions remain image-space only.</p><table><tr><th>track_id</th><th>team</th><th>frames</th><th>mean confidence</th><th>max gap seconds</th><th>first seen</th><th>last seen</th><th>image position</th></tr>{track_rows}</table>')}
{section('4. Team classification',table(tc))}{section('5. Player intelligence and ratings',pre(artifact['player_intelligence'])+'<p class="warning">Player intelligence is retained, but ratings/technical/physical values carrying UNAVAILABLE or heuristic provenance must not be presented as verified player performance. Identity is not confirmed.</p>')}
{section('6. Team, unit, tactical and coach intelligence', '<h3>Team intelligence</h3>'+pre(artifact['team_intelligence'])+'<h3>Defense / midfield / attack</h3>'+pre(artifact['unit_tactical_intelligence'])+'<h3>Coach</h3>'+pre(artifact['coach_intelligence']))}
{section('7. Image-space positioning and heatmaps',table(artifact['image_space_positions'])+'<h3>Retained heatmap data</h3>'+pre(artifact['heatmap_data'])+'<p class="warning">Heatmap values are explicitly UNAVAILABLE in the generated payload where per-frame positions were not retained. No synthetic visualization is drawn.</p>')}
{section('8. Raw ball observations',table(b)+'<table><tr><th>frame</th><th>timestamp</th><th>confidence</th><th>bbox</th><th>provenance</th></tr>'+ball_html+'</table><p class="warning">These are raw detector observations only. Ball-dependent events remain UNAVAILABLE.</p>')}
{section('9. Raw event evidence',f'<p>Rows retained: {len(artifact["raw_event_rows"])}. Overall event provenance: {pre(artifact["event_provenance"])}</p><table><tr><th>frame</th><th>timestamp</th><th>type</th><th>provenance</th><th>confidence</th><th>actors</th></tr>{event_html}</table>')}
{section('10. Historical / season intelligence',pre(artifact['historical_season_intelligence']))}{section('11. AI reconstruction / technical decisions',pre(artifact['match_intelligence'].get('reconstructions',[])))}
{section('12. All 7 actual story outputs',story_html)}{section('13. Complete 9-section script',script_html)}{section('14. Graphics data',pre(artifact['graphics_payload']))}
{section('15. Presenter / program output',pre(presenter)+'<p class="warning">The retained product supplies a script-ready presenter handoff. Voice audio, virtual-presenter rendering, and final broadcast video are UNAVAILABLE.</p>')}
{section('16. Provenance and unavailable metrics',pre({'provenance':artifact['provenance'],'data_quality':artifact['data_quality'],'unavailable_metrics':artifact['unavailable_metrics'],'errors':artifact['errors'],'warnings':artifact['warnings']}))}
{section('17. Supabase deferred status', '<p class="warning">Supabase persistence is deferred. This report is sourced from the local artifact only; no database write/read-back is claimed.</p>'+pre({'run_id':artifact['run_id'],'status':'DEFERRED','local_artifact':'VERIFIED','supabase_write':'UNAVAILABLE','restart_readback':'UNAVAILABLE','dashboard_database_retrieval':'UNAVAILABLE'}))}
<p class="muted">Machine-readable companion: golden-match-product-output.json</p></main></body></html>'''
    HTML_OUT.write_text(html_doc, encoding='utf-8')
    print(HTML_OUT); print(JSON_OUT)

if __name__ == '__main__': main()
