#!/usr/bin/env python3
"""Build an analyst-facing player report from one completed canonical artifact.

This script is deliberately a renderer/formatter: it never runs CV and never
derives a player identity from a track id.  A non-participant therefore gets a
complete, explicit report with UNAVAILABLE performance fields.
"""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

from db.run_artifact import validate_run_artifact


def esc(value):
    return html.escape(str(value))


def pre(value):
    return "<pre>" + esc(json.dumps(value, ensure_ascii=False, indent=2)) + "</pre>"


def badge(value):
    text = esc(value)
    cls = "na" if any(x in text.upper() for x in ("UNAVAILABLE", "UNCONFIRMED", "DID_NOT_PLAY")) else "ok"
    return f'<span class="badge {cls}">{text}</span>'


def build_report(artifact: dict) -> dict:
    external = artifact.get("external_match_data") or {}
    target = external.get("target_player") or {}
    match = artifact.get("match_metadata") or {}
    identity_status = "UNCONFIRMED — player did not participate; no track mapping is made"
    unavailable = [
        "Salem video track mapping", "Salem video KPIs", "Salem first-half performance",
        "Salem second-half performance", "Salem tactical role", "Salem strengths",
        "Salem weaknesses", "Salem impact timeline", "Salem player comparison",
    ]
    return {
        "schema_version": "1.0",
        "report_type": "player_performance",
        "run_id": artifact.get("run_id"),
        "match": match,
        "player": {
            "name": target.get("name", "Salem Al-Dawsari"),
            "player_id": target.get("player_id", "salem-al-dawsari"),
            "team": target.get("team", "Al Hilal"),
            "status": target.get("status", "UNAVAILABLE"),
            "identity_confidence": 1.0,
            "identity_provenance": target.get("provenance", "EXTERNAL VERIFIED"),
            "identity_evidence": target.get("evidence", ""),
            "track_ids": [],
            "minutes": target.get("minutes", 0),
            "position": target.get("position", "UNAVAILABLE"),
            "shirt_number": target.get("shirt_number", "UNAVAILABLE"),
        },
        "match_result": {"value": (external.get("score") or {}).get("value", "UNAVAILABLE"), "provenance": "EXTERNAL VERIFIED"},
        "kpis": {"status": "UNAVAILABLE — target player did not play", "metrics": {}, "provenance": "UNAVAILABLE"},
        "halves": {
            "first_half": {"status": "UNAVAILABLE — target player did not play", "provenance": "UNAVAILABLE"},
            "second_half": {"status": "UNAVAILABLE — target player did not play", "provenance": "UNAVAILABLE"},
            "comparison": {"status": "UNAVAILABLE — target player did not play", "provenance": "UNAVAILABLE"},
        },
        "tactical_role": {"value": "UNAVAILABLE — no participation evidence", "provenance": "UNAVAILABLE"},
        "impact": {"classification": "UNAVAILABLE", "drivers": ["Player did not participate in this match"], "provenance": "EXTERNAL VERIFIED"},
        "strengths": {"value": [], "provenance": "UNAVAILABLE"},
        "weaknesses": {"value": [], "provenance": "UNAVAILABLE"},
        "timeline": {"value": [], "provenance": "UNAVAILABLE"},
        "coach_substitution_context": {"value": "UNAVAILABLE for Salem — he did not play", "provenance": "EXTERNAL VERIFIED"},
        "comparison": {"status": "UNAVAILABLE — no same-match player comparison is defensible for a non-participant", "provenance": "UNAVAILABLE"},
        "final_verdict": {
            "overall_performance": "UNAVAILABLE",
            "biggest_positive": "UNAVAILABLE",
            "biggest_limitation": "No match participation",
            "confidence": 1.0,
            "provenance": "EXTERNAL VERIFIED",
        },
        "match_cv_summary": {
            "frames_processed": artifact.get("processing_metrics", {}).get("frames_processed"),
            "anonymous_tracks": len(artifact.get("per_track_player_summaries", {})),
            "raw_ball_observations": len(artifact.get("raw_ball_observations", [])),
            "raw_events": len(artifact.get("raw_event_rows", [])),
            "track_identity_rule": "track_id is not player_id",
            "provenance": "DERIVED",
        },
        "unavailable_metrics": unavailable + list(artifact.get("unavailable_metrics") or []),
        "provenance_rules": [
            "EXTERNAL VERIFIED applies only to sourced match/player participation facts.",
            "DERIVED applies to aggregate CV counts.",
            "UNAVAILABLE is retained where the target did not participate or evidence is insufficient.",
        ],
        "sources": external.get("sources", []),
    }


def html_report(report: dict, artifact: dict, lang: str) -> str:
    ar = lang == "ar"
    title = "تقرير أداء اللاعب — سالم الدوسري" if ar else "SALEM AL-DAWSARI — PLAYER PERFORMANCE REPORT"
    status = "لم يشارك في المباراة؛ لا يوجد ربط بمسار فيديو" if ar else "Did not play; no video track mapping is made"
    m = report["match"]
    cv = report["match_cv_summary"]
    rows = "".join(f"<tr><th>{esc(k)}</th><td>{badge(v) if isinstance(v, str) else esc(v)}</td></tr>" for k, v in {
        "Player / اللاعب": report["player"]["name"], "Team / الفريق": report["player"]["team"],
        "Participation / المشاركة": report["player"]["status"], "Minutes / الدقائق": report["player"]["minutes"],
        "Position / المركز": report["player"]["position"], "Shirt number / الرقم": report["player"]["shirt_number"],
        "Identity / الهوية": status, "Match / المباراة": m.get("final_score", "UNAVAILABLE"),
    }.items())
    sections = [
        ("1. Match and identity" if not ar else "1. المباراة والهوية", f"<table>{rows}</table><div class='note'>{esc(report['player']['identity_evidence'])}</div>"),
        ("2. Executive assessment" if not ar else "2. التقييم التنفيذي", f"<p>{esc(status)}.</p><p>{esc(report['final_verdict']['biggest_limitation'])}</p>{pre(report['impact'])}"),
        ("3. KPI table" if not ar else "3. جدول المؤشرات", pre(report["kpis"])),
        ("4. First / second half" if not ar else "4. الشوط الأول والثاني", pre(report["halves"])),
        ("5. Tactical role, strengths and weaknesses" if not ar else "5. الدور التكتيكي ونقاط القوة والضعف", pre({"tactical_role": report["tactical_role"], "strengths": report["strengths"], "weaknesses": report["weaknesses"]})),
        ("6. Timeline, coach context and comparison" if not ar else "6. الخط الزمني وسياق المدرب والمقارنة", pre({"timeline": report["timeline"], "coach": report["coach_substitution_context"], "comparison": report["comparison"]})),
        ("7. Actual match CV output" if not ar else "7. مخرجات CV الفعلية للمباراة", pre(cv) + "<p>Anonymous match-level observations are not Salem-specific.</p>"),
        ("8. Evidence and limitations" if not ar else "8. الأدلة والقيود", pre({"provenance_rules": report["provenance_rules"], "unavailable_metrics": report["unavailable_metrics"], "sources": report["sources"]})),
    ]
    body = "".join(f"<section><h2>{esc(h)}</h2>{b}</section>" for h, b in sections)
    return f'''<!doctype html><html lang="{lang}" dir="{'rtl' if ar else 'ltr'}"><head><meta charset="utf-8"><title>{esc(title)}</title><style>
body{{margin:0;background:#08111f;color:#e8eef8;font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif}}main{{max-width:1000px;margin:auto;padding:28px}}section{{background:#111d30;border:1px solid #2a3b58;border-radius:10px;padding:18px;margin:16px 0}}h1{{font-size:30px;color:#fff}}h2{{color:#9fc4ff}}table{{border-collapse:collapse;width:100%}}th,td{{padding:8px;border-bottom:1px solid #2a3b58;text-align:{'right' if ar else 'left'};vertical-align:top}}th{{color:#9fc4ff;width:30%}}pre{{white-space:pre-wrap;background:#0a1424;padding:12px;border-radius:7px;overflow:auto;color:#c7d9f5}}.badge{{padding:2px 6px;border-radius:4px;background:#113526;color:#8ff0bd}}.na{{background:#3b1722;color:#ffb5bd}}.note{{padding:12px;background:#321a27;color:#ffd8de;border-left:4px solid #ff7b88}}small{{color:#8fa5c1}}</style></head><body><main><h1>{esc(title)}</h1><p>run_id: <code>{esc(report['run_id'])}</code> · {esc(m.get('competition',''))} · {esc(m.get('date',''))}</p><div class="note">{esc(status)}. No track_id is equated with Salem Al-Dawsari.</div>{body}</main></body></html>'''


def make_pdf(report: dict, path: Path, lang: str):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.pagesizes import A4
    arabic_font = "/System/Library/Fonts/SFArabic.ttf"
    if lang == "ar" and Path(arabic_font).exists():
        pdfmetrics.registerFont(TTFont("AdaArabic", arabic_font))
        font_name = "AdaArabic"
    else:
        font_name = "Helvetica"
    pdf = Canvas(str(path), pagesize=A4)
    width, height = A4
    title = "تقرير أداء سالم الدوسري" if lang == "ar" else "SALEM AL-DAWSARI - PLAYER PERFORMANCE REPORT"
    pdf.setFont(font_name, 18)
    pdf.drawString(40, height - 55, title)
    lines = [
        f"run_id: {report['run_id']}",
        f"Match: {report['match'].get('final_score', 'UNAVAILABLE')}",
        "Salem Al-Dawsari: DID_NOT_PLAY / UNAVAILABLE" if lang != "ar" else "سالم الدوسري: لم يشارك / غير متاح",
        "No track_id is mapped to the player." if lang != "ar" else "لم يتم ربط أي track_id باللاعب.",
        "All target-player performance metrics are UNAVAILABLE because he did not participate." if lang != "ar" else "مؤشرات أداء اللاعب غير متاحة لأنه لم يشارك.",
        f"Match CV: {report['match_cv_summary']['frames_processed']} frames, {report['match_cv_summary']['anonymous_tracks']} anonymous tracks, {report['match_cv_summary']['raw_events']} raw events.",
        "Provenance: participation EXTERNAL VERIFIED; aggregate CV counts DERIVED; player metrics UNAVAILABLE.",
    ]
    pdf.setFont(font_name, 10)
    y = height - 85
    for line in lines:
        if lang == "ar":
            import arabic_reshaper
            from bidi.algorithm import get_display
            line = get_display(arabic_reshaper.reshape(line))
        # Keep this compact report robust even with long mixed-script lines.
        for start in range(0, len(line), 105):
            if y < 45:
                pdf.showPage(); pdf.setFont(font_name, 10); y = height - 45
            pdf.drawString(40, y, line[start:start + 105])
            y -= 14
    pdf.save()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--artifact", required=True)
    p.add_argument("--output-dir", required=True)
    args = p.parse_args()
    artifact = json.loads(Path(args.artifact).read_text(encoding="utf-8"))
    report = build_report(artifact)
    out = Path(args.output_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "salem-al-dawsari-player-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Attach the exact rendered player report to this run's canonical envelope.
    # This is artifact enrichment only; it never reruns CV or changes evidence.
    artifact["player_reports"] = dict(artifact.get("player_reports") or {})
    artifact["player_reports"][report["player"]["player_id"]] = report
    validate_run_artifact(artifact)
    Path(args.artifact).write_text(json.dumps(artifact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for lang in ("en", "ar"):
        (out / f"salem-al-dawsari-player-report-{'EN' if lang == 'en' else 'AR'}.html").write_text(html_report(report, artifact, lang), encoding="utf-8")
        make_pdf(report, out / f"salem-al-dawsari-player-report-{'EN' if lang == 'en' else 'AR'}.pdf", lang)
    print(json.dumps({"run_id": report["run_id"], "status": "success", "output_dir": str(out), "player_status": report["player"]["status"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
