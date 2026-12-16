#!/usr/bin/env python3
"""Build an analyst-facing report from a completed Ada2AI artifact.

This module is intentionally presentation/data-fusion only: it never runs CV
and never fills missing football facts with estimates.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from db.run_artifact import validate_run_artifact
from football_intelligence.evidence_fusion import build_evidence_fusion
from football_intelligence.external_enrichment import normalized_to_report_data
from match_report_text import (
    arabic_coach, arabic_team, build_scripts, build_stories,
    flatten_goals, format_subs, half_comparison_text, half_copy, half_copy_ar,
    minute_label, passing_text, public_view, result_label, score_from,
    score_ints, tactical_text, winner_loser,
)


def esc(value):
    return html.escape(str(value))


def teams(metadata):
    values = metadata.get("teams") or {}
    return values.get("home") or "Home", values.get("away") or "Away"


def score_line(score, home, away):
    if isinstance(score, dict):
        return score.get("display") or f"{home} {score.get('home', 'N/A')}–{score.get('away', 'N/A')} {away}"
    return score if score is not None else "N/A — provider data unavailable"


def second_half_score(final, halftime):
    if not isinstance(final, dict) or not isinstance(halftime, dict):
        return None
    if not all(isinstance(final.get(k), int) and isinstance(halftime.get(k), int) for k in ("home", "away")):
        return None
    return {"home": final["home"] - halftime["home"], "away": final["away"] - halftime["away"],
            "provenance": "DERIVED — final score minus half-time score"}


def stat(stats, team, field, default="—"):
    value = (stats.get(team) or {}).get(field, default) if isinstance(stats, dict) else default
    return default if value is None else value


def substitution_summary(rows):
    labels = format_subs(rows, ar=False)
    if labels:
        return "; ".join(labels)
    if not isinstance(rows, list) or not rows:
        return ""
    minutes = [str(row.get("minute")) + "'" for row in rows if isinstance(row, dict) and row.get("minute") is not None]
    return ", ".join(minutes)


def validate_report_consistency(report):
    """Reject presentation text that contradicts retained enriched evidence."""
    text = json.dumps(report, ensure_ascii=False).lower()
    if report.get("player_performance") and "player-stat table was not supplied" in text:
        raise ValueError("report contradicts retained player statistics")
    substitutions = report.get("coach_analysis") or {}
    if any(isinstance(v, dict) and isinstance(v.get("substitutions"), list) and v["substitutions"] for v in substitutions.values()):
        if "substitution timing is not present" in text or "substitution timing is unavailable" in text:
            raise ValueError("report contradicts retained substitution sequence")
    return True


def player_rows(external, goals):
    """Expose named external evidence without pretending it is CV identity."""
    stats = external.get("player_stats") or {}
    rows = []
    for team, values in stats.items():
        for value in values if isinstance(values, list) else []:
            row = dict(value); row.setdefault("team", team); rows.append(row)
    known = {(r.get("team"), r.get("player")) for r in rows}
    for period in ("first_half", "second_half", "extra_time"):
        for goal in goals.get(period, []) if isinstance(goals.get(period, []), list) else []:
            if not isinstance(goal, dict):
                continue
            key = (goal.get("team"), goal.get("player"))
            if key in known or not goal.get("player"):
                continue
            row = {"player": goal["player"], "team": goal.get("team"), "goals": 1}
            rows.append(row)
    return rows


def build(artifact):
    external = normalized_to_report_data(artifact["external_enrichment"]) if artifact.get("external_enrichment") else (artifact.get("external_match_data") or {})
    metadata = artifact.get("match_metadata") or {}
    home, away = teams(metadata)
    periods = external.get("period_scores") or {}
    final = external.get("score") or periods.get("final") or metadata.get("final_score") or metadata.get("score")
    if isinstance(final, str) and re.search(r"\d", final):
        nums = [int(x) for x in re.findall(r"\d+", final)[:2]]
        if len(nums) == 2:
            final = {"home": nums[0], "away": nums[1], "display": final, "provenance": metadata.get("identity_provenance", "EXTERNAL VERIFIED")}
    halftime = periods.get("halftime") or external.get("halftime_score") or metadata.get("halftime_score")
    if isinstance(halftime, str) and re.search(r"\d", halftime):
        nums = [int(x) for x in re.findall(r"\d+", halftime)[:2]]
        if len(nums) == 2:
            halftime = {"home": nums[0], "away": nums[1], "display": halftime}
    # after_90 is the 90-minute match state (same as full-time unless extra time exists).
    # Do not store the second-half goal delta under after_90.
    after90 = periods.get("after_90") or (dict(final, provenance=final.get("provenance", "EXTERNAL VERIFIED")) if isinstance(final, dict) else final)
    second_half_delta = periods.get("second_half") if isinstance(periods.get("second_half"), dict) and all(isinstance((periods.get("second_half") or {}).get(k), int) for k in ("home", "away")) else second_half_score(final, halftime)
    goals = external.get("goals") or {}
    stats = external.get("match_stats") or {}
    period_stats = external.get("period_stats") or {}
    coaches = external.get("coaches") or {}
    formations = external.get("formations") or {}
    substitutions = external.get("substitutions")
    provenance = external.get("provenance", "EXTERNAL VERIFIED")
    unavailable = set(artifact.get("unavailable_metrics") or [])
    if artifact.get("external_enrichment"):
        unavailable -= {"lineups", "substitution timestamps", "goals", "assists", "shots_on_target", "interceptions", "tackles", "duels_won", "duels_lost", "pass_accuracy", "complete player rankings"}
    final_display = score_line(final, home, away)
    score_value = f"{final.get('home')}–{final.get('away')}" if isinstance(final, dict) and final.get('home') is not None and final.get('away') is not None else final_display
    halftime_display = score_line(halftime, home, away)
    after_display = score_line(second_half_delta, home, away)
    players = player_rows(external, goals)
    winner, loser = winner_loser(final, home, away)
    home_score, away_score = score_ints(final)
    team_performance = {
        "ATTACK": {team: {"Possession": stat(stats, team, "possession_pct"), "Shots": stat(stats, team, "shots"), "Shots on target": stat(stats, team, "shots_on_target"), "Shots off target": stat(stats, team, "shots_off_target"), "Box touches": stat(stats, team, "touches_opposition_box")} for team in (home, away)},
        "PASSING": {team: {"Passes": stat(stats, team, "passes"), "Accurate passes": stat(stats, team, "accurate_passes")} for team in (home, away)},
        "DEFENSIVE": {team: {"Tackles": stat(stats, team, "tackles"), "Interceptions": stat(stats, team, "interceptions"), "Clearances": stat(stats, team, "clearances"), "Saves": stat(stats, team, "saves")} for team in (home, away)},
        "DISCIPLINE": {team: {"Fouls": stat(stats, team, "fouls"), "Yellow cards": stat(stats, team, "yellow_cards"), "Red cards": stat(stats, team, "red_cards"), "Offsides": stat(stats, team, "offsides")} for team in (home, away)},
        "DUELS": {team: {"Duels won": stat(stats, team, "duels_won"), "Aerial duels won": stat(stats, team, "aerial_duels_won")} for team in (home, away)},
    }
    all_goals = flatten_goals(goals)
    decisive = [
        {"factor": f"{winner or 'The match'} converted the verified scoring moments" if winner else "No sourced winner could be derived from the score structure", "evidence": all_goals, "source": "External goal timeline", "provenance": provenance, "confidence": 1.0 if all_goals else 0.0},
        {"factor": "Team comparison uses provider statistics where present", "evidence": {"ATTACK": team_performance["ATTACK"], "PASSING": team_performance["PASSING"], "DEFENSIVE": team_performance["DEFENSIVE"], "DISCIPLINE": team_performance["DISCIPLINE"], "DUELS": team_performance["DUELS"]}, "source": "Trusted provider team statistics", "provenance": provenance, "confidence": 0.9},
        {"factor": f"Match state: half-time {halftime_display}; full time {final_display}", "evidence": {"halftime": halftime, "final": final}, "source": "External result and period score", "provenance": provenance, "confidence": 1.0},
    ]
    stories = build_stories(home, away, score_value, goals, stats, provenance, players, artifact, halftime_display, winner, match=metadata, formations=formations, final=final, halftime=halftime)
    script, ar_script, exec_en, exec_ar, verdict_en, verdict_ar = build_scripts(
        home, away, score_value, goals, stats, coaches, substitutions, players, provenance, winner, halftime_display, substitution_summary, stat,
        match=metadata, formations=formations, final=final, halftime=halftime,
    )
    script["match_id"] = artifact.get("match_id")
    team_kpi = {}
    for team in (home, away):
        row = dict(stats.get(team) or {}) if isinstance(stats, dict) else {}
        row["result"] = result_label(team, winner, home_score, away_score)
        if home_score is not None:
            row["goals"] = home_score if team == home else away_score
        if row.get("passes") is not None and row.get("accurate_passes") is not None:
            row["passing_metrics"] = f"{row['passes']} passes; {row['accurate_passes']} accurate"
        if provenance and row:
            row.setdefault("provenance", provenance)
        team_kpi[team] = row
    result_payload = {"final": final, "display": final_display, "provenance": provenance}
    if halftime is not None:
        result_payload["halftime"] = halftime
    if after90 is not None:
        result_payload["after_90"] = after90
    if periods.get("extra_time") is not None:
        result_payload["extra_time"] = periods.get("extra_time")
    if isinstance(stats, dict) and stats.get("provenance"):
        team_kpi["provenance"] = stats["provenance"]
    ranked_players = {}
    for team in (home, away):
        team_rows = [p for p in players if p.get("team") == team]
        ranked_players[team] = {"ranking_basis": "Provider rating where present; then verified goals; no CV identity claim", "players": sorted(team_rows, key=lambda p: (p.get("rating_title") is not None, p.get("rating_title") or 0, p.get("goals") or 0), reverse=True)[:3], "provenance": "EXTERNAL VERIFIED" if team_rows else "UNAVAILABLE"}
    ht_h, ht_a = score_ints(halftime) if isinstance(halftime, dict) else (None, None)
    report = {
        "schema_version": "1.1", "report_type": "professional_match_analysis", "run_id": artifact["run_id"], "match": metadata,
        "executive_summary": exec_en,
        "result": result_payload,
        "first_half": {"score": halftime or "N/A", "goals": goals.get("first_half", []), "important_events": goals.get("first_half", []), "team_performance": period_stats.get("FirstHalf") or stats, "key_players": players, "coach_decisions": "See coach section", "analyst_assessment": half_copy(goals, "first_half", home, away), "provenance": provenance},
        "second_half": {"score": second_half_delta or "N/A", "display": after_display, "goals": goals.get("second_half", []), "substitutions": substitutions or "N/A — provider data unavailable", "cards": external.get("cards") or "N/A — provider data unavailable", "team_performance": period_stats.get("SecondHalf") or stats, "key_players": players, "tactical_changes": "See coach section", "analyst_assessment": half_copy(goals, "second_half", home, away), "provenance": "DERIVED / EXTERNAL VERIFIED"},
        "extra_time": {"score": periods.get("extra_time") or "N/A — no extra time evidence supplied", "goals": goals.get("extra_time", []), "provenance": provenance if periods.get("extra_time") else "UNAVAILABLE"},
        "half_comparison": {"first_half": halftime_display, "second_half": after_display, "what_changed": half_comparison_text(home, away, halftime, final, goals, ar=False), "which_team_improved": half_comparison_text(home, away, halftime, final, goals, ar=False), "match_state_changes": [f"Half-time {halftime_display}", f"Full time {final_display}"], "provenance": "DERIVED / UNAVAILABLE"},
        "team_kpi": team_kpi, "team_performance": team_performance, "player_performance": players, "lineups": external.get("lineups") or {}, "top_players": ranked_players,
        "coach_analysis": {team: {"coach": (coaches.get(team) if isinstance(coaches, dict) else None), "starting_formation": (formations.get(team) if isinstance(formations, dict) else None), "substitutions": (substitutions.get(team) if isinstance(substitutions, dict) and isinstance(substitutions.get(team), list) else []), "analyst_interpretation": "No causal substitution claim is made.", "provenance": provenance if isinstance(coaches, dict) and coaches.get(team) else None} for team in (home, away)},
        "tactical_analysis": {home: {"defense": "HEURISTIC — not directly measured", "midfield": "HEURISTIC — not directly measured", "attack": "HEURISTIC — not directly measured"}, away: {"defense": "HEURISTIC — not directly measured", "midfield": "HEURISTIC — not directly measured", "attack": "HEURISTIC — not directly measured"}, "tactical_difference": tactical_text(home, away, winner, stats, formations, ar=False), "match_state_changes": [f"Half-time {halftime_display}", f"Full time {score_value}"], "provenance": "LLM_INTERPRETATION / HEURISTIC"},
        "decisive_factors": decisive, "stories": stories, "script": script,
        "graphics": {"score": {"halftime": halftime, "final": final}, "team_kpi": team_kpi, "team_performance": team_performance, "goals_timeline": goals, "player_cards": players, "half_comparison": {"halftime": halftime, "final": final}, "provenance": "DERIVED from source-labelled data"},
        "data_confidence": {"verified": ["fixture", "final score", "half-time score", "goal timestamps/scorers", "provider team statistics", "provider lineups/formations", "provider player statistics", "provider coaches and substitution rows"], "derived": ["second-half score", "comparison statements"], "interpretation": ["tactical difference", "decisive-factor framing"], "unavailable": ["ball-verified events", "CV track identity", "pitch calibration", "physical metrics", "causal substitution impact", "season corpus"]},
        "final_analyst_verdict": verdict_en,
        "provenance": {"match_facts": provenance, "cv": "DERIVED / HEURISTIC", "named_player_to_cv_mapping": "UNAVAILABLE"},
        "unavailable_metrics": sorted(unavailable | {"ball-verified events", "pitch calibration", "physical distances", "physical speeds", "CV-verified possession", "CV-verified shots", "CV track identity", "causal substitution impact"}), "sources": external.get("sources", []),
    }
    report["localized"] = {"ar": {"executive_summary": exec_ar, "final_analyst_verdict": verdict_ar, "script_sections": ar_script, "first_half": half_copy_ar(goals, "first_half"), "second_half": half_copy_ar(goals, "second_half"), "half_comparison": half_comparison_text(home, away, halftime, final, goals, ar=True), "tactical_difference": tactical_text(home, away, winner, stats, formations, ar=True)}}
    return report


def _value(value):
    names = {"possession_pct": "Possession", "shots_on_target": "Shots on target", "yellow_cards": "Cards", "passing_metrics": "Passing", "defensive_metrics": "Defensive metrics", "provenance": "Evidence"}
    if value is None or value == "": return "N/A"
    if isinstance(value, dict): return "; ".join(f"{names.get(k, k.replace('_', ' ').title())}: {_value(v)}" for k, v in value.items())
    if isinstance(value, list): return "; ".join(_value(v) for v in value)
    return str(value)


def _arabic_team(name):
    return arabic_team(name)


def _arabic_coach(name):
    return arabic_coach(name)


def _arabic_passing(row):
    if not isinstance(row, dict) or row.get("passes") is None or row.get("accurate_passes") is None:
        return "غير متاح"
    accurate = str(row["accurate_passes"])
    match = re.match(r"(\d+)\s*\((\d+)%\)", accurate)
    if match:
        return f"{row['passes']} تمريرة، منها {match.group(1)} بدقة {match.group(2)}%."
    return f"{row['passes']} تمريرة، منها {accurate}."



# Tight LTR islands for scores, formations, percentages, minutes, and Latin names.
# Isolation is by drawing each LTR match as its own ReportLab text object
# (same role as Unicode LRI/PDI U+2066/U+2069). Never reverse those tokens.
# Arabic is reshaped per word for letter joining only — no sentence-level bidi.
LTR_TOKEN_RE = re.compile(
    r"(?:"
    r"\d+(?:\s*[–\-]\s*\d+){1,3}"
    r"|\d+(?:\.\d+)?%"
    r"|\d+\+\d+\s*'"
    r"|\d+\+\d+"
    r"|\d+\s*'"
    r"|\d+(?:\.\d+)?"
    # Latin names including diacritics (Simões, Đorđević, Guéhi, Ekitiké).
    r"|[A-Za-zÀ-ÖØ-öø-ÿĀ-žḀ-ỹ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-žḀ-ỹ'’.\-]+| (?=[A-Za-zÀ-ÖØ-öø-ÿĀ-žḀ-ỹ]))*"
    r")"
)


def has_arabic(text):
    return any("\u0600" <= char <= "\u06ff" for char in str(text))


def split_bidi_runs(text):
    """Split logical text into RTL and LTR runs. LTR tokens are never reversed."""
    text = str(text)
    runs = []
    pos = 0
    for match in LTR_TOKEN_RE.finditer(text):
        if match.start() > pos:
            chunk = text[pos:match.start()]
            if chunk:
                runs.append(("rtl", chunk))
        runs.append(("ltr", match.group(0)))
        pos = match.end()
    if pos < len(text):
        runs.append(("rtl", text[pos:]))
    return runs or [("rtl", text)]


def iter_draw_pieces(text):
    """Word-level pieces: LTR islands stay whole; RTL splits on whitespace."""
    for kind, chunk in split_bidi_runs(text):
        if kind == "ltr":
            yield ("ltr", chunk)
            continue
        for part in re.split(r"(\s+)", chunk):
            if part != "":
                yield ("rtl", part)


def shape_rtl_piece(text):
    """Join Arabic letters in one word. Does not reorder words in a sentence."""
    if not text or not has_arabic(text):
        return text
    import arabic_reshaper
    # Presentation forms stay in logical order, then glyphs are reversed so
    # ReportLab LTR drawString paints the first letter on the right of THIS word.
    return arabic_reshaper.reshape(text)[::-1]


def shape_rtl_run(text):
    """Shape each whitespace-separated RTL word separately. No sentence bidi."""
    return "".join(shape_rtl_piece(part) if not part.isspace() else part
                   for part in re.split(r"(\s+)", text) if part != "")


def prepare_arabic_runs(text):
    """Logical mixed text -> drawable pieces (rtl glyph-shaped per word)."""
    prepared = []
    for kind, chunk in iter_draw_pieces(text):
        if kind == "ltr":
            prepared.append(("ltr", chunk))
        else:
            prepared.append(("rtl", shape_rtl_piece(chunk)))
    return prepared


def arabic_visual_ltr_string(text):
    """LTR-extractor view of an RTL paragraph. LTR tokens stay intact."""
    runs = prepare_arabic_runs(text)
    return "".join(chunk for _, chunk in reversed(runs))


def collect_pdf_text_items(path):
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    items = []

    def visitor(text, cm, tm, fontDict, fontSize):
        cleaned = (text or "").replace("\n", "")
        if cleaned.strip():
            items.append((float(tm[4]), float(tm[5]), cleaned))

    for page in reader.pages:
        page.extract_text(visitor_text=visitor)
    return items


def arabic_pdf_visual_issues(path):
    """Inspect painted PDF tokens. Fail on mirrored formations/minutes/percents."""
    items = collect_pdf_text_items(path)
    blob = "".join(t for _, _, t in items)
    compact = blob.replace(" ", "")
    issues = []
    if "4-4-2" not in compact:
        issues.append("missing formation 4-4-2 in PDF text objects")
    if "4-3-3" not in compact:
        issues.append("missing formation 4-3-3 in PDF text objects")
    if "2-4-4" in compact:
        issues.append("reversed formation 2-4-4 present in PDF text objects")
    if "3-3-4" in compact:
        issues.append("reversed formation 3-3-4 present in PDF text objects")
    if "54%" not in compact:
        issues.append("missing 54% possession")
    if "46%" not in compact:
        issues.append("missing 46% possession")
    if "45%" in compact:
        issues.append("reversed possession 45% present")
    if "64%" in compact:
        issues.append("reversed possession 64% present")
    if "16" not in compact:
        issues.append("missing minute 16")
    if "78" not in compact:
        issues.append("missing minute 78")
    if "0–2" not in compact and "0-2" not in compact:
        issues.append("missing score 0-2")
    # Character-by-character LTR painting leaves adjacent 1-char tokens on the
    # same baseline with decreasing x, e.g. '1' then '6' reading as 61.
    by_line = {}
    for x, y, t in items:
        if len(t) == 1 and t.isdigit():
            by_line.setdefault(round(y, 1), []).append((x, t))
    for y, chars in by_line.items():
        chars.sort()
        run = "".join(ch for _, ch in chars)
        if "61" in run:
            issues.append("digit-reversed 16->61 on a baseline")
            break
        if "87" in run:
            issues.append("digit-reversed 78->87 on a baseline")
            break
    return issues


def na_ar(value):
    if value is None or value == "":
        return "غير متاح"
    text = str(value)
    if text.startswith("N/A") or text.strip() in {"—", "-", "None", "n/a"}:
        return "غير متاح"
    return text


def substitution_minutes(rows):
    if not isinstance(rows, list):
        return []
    minutes = []
    for row in rows:
        if isinstance(row, dict) and row.get("minute") is not None:
            minutes.append(str(row["minute"]) + "'")
    return minutes


def join_minutes_ar(minutes):
    return " و".join(minutes) if minutes else "غير متاح"


def arabic_passing_pdf(row):
    if not isinstance(row, dict) or row.get("passes") is None or row.get("accurate_passes") is None:
        return "غير متاح"
    accurate = str(row["accurate_passes"])
    match = re.match(r"(\d+)\s*\((\d+)%\)", accurate)
    if match:
        return f"{row['passes']} تمريرة، منها {match.group(1)} دقيقة بنسبة دقة {match.group(2)}%."
    return f"{row['passes']} تمريرة، منها {accurate}."


def arabic_coach_script(home, away, coaches, substitutions):
    home_ar, away_ar = _arabic_team(home), _arabic_team(away)
    home_coach = _arabic_coach(coaches.get(home) if isinstance(coaches, dict) else None)
    away_coach = _arabic_coach(coaches.get(away) if isinstance(coaches, dict) else None)
    parts = []
    if home_coach and away_coach:
        parts.append(f"قاد {home_coach} {home_ar}، وقاد {away_coach} {away_ar}.")
    elif home_coach:
        parts.append(f"قاد {home_coach} {home_ar}.")
    elif away_coach:
        parts.append(f"قاد {away_coach} {away_ar}.")
    home_mins = substitution_minutes((substitutions or {}).get(home) if isinstance(substitutions, dict) else [])
    away_mins = substitution_minutes((substitutions or {}).get(away) if isinstance(substitutions, dict) else [])
    clauses = []
    if home_mins:
        clauses.append(f"تبديلات {home_ar} في {join_minutes_ar(home_mins)}")
    if away_mins:
        clauses.append(f"تبديلات {away_ar} في {join_minutes_ar(away_mins)}")
    if clauses:
        parts.append("جاءت " + "، و".join(clauses) + ".")
    return " ".join(parts)


def _table(rows, headers):
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{esc(_value(row.get(h)))}</td>" for h in headers) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"



def html_table(headers, rows):
    if not headers or not rows:
        return ""
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{esc('' if c is None else c)}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def render(report, lang):
    view = public_view(report, lang)
    ar = view["ar"]
    L = view["labels"]
    def section(title, body):
        if not body or not str(body).strip():
            return ""
        return f"<section><h2>{esc(title)}</h2>{body}</section>"
    hero = f"<div class=hero><span>{esc(view['home'])}</span><strong>{esc(view['score'] or view['scoreline'])}</strong><span>{esc(view['away'])}</span></div>"
    if view["meta"]:
        hero += f"<p class=meta>{esc(view['meta'])}</p>"
    if view.get("lead"):
        hero += f"<p>{esc(view['lead'])}</p>"
    result_body = html_table(view.get("result_headers") or [], view.get("result_rows") or [])
    if view.get("halftime") and not (view.get("result_rows") or []):
        result_body += f"<p>{esc(L['ht'])}: {esc(view['halftime'])}</p>"
    team_html = "".join(
        f"<h3>{esc(row['team'])}</h3><p>{esc(row['text'])}</p>"
        for row in view.get("team_paragraphs") or []
    )
    unit_html = []
    for unit in view.get("units") or []:
        bits = [f"<h3>{esc(unit['team'])}" + (f" · {esc(unit['formation'])}" if unit.get("formation") else "") + "</h3>"]
        for block in unit.get("blocks") or []:
            bits.append(f"<p><b>{esc(block['label'])}:</b> {esc(block['text'])}</p>")
        unit_html.append("".join(bits))
    coach_html = ""
    if view.get("coach_text"):
        coach_html += f"<p>{esc(view['coach_text'])}</p>"
    sub_html = html_table(view.get("sub_headers") or [], view.get("sub_rows") or [])
    impact_html = html_table(view.get("impact_headers") or [], view.get("impact_rows") or [])
    if impact_html and view.get("labels", {}).get("impact_note"):
        impact_html += f"<p class=note>{esc(L['impact_note'])}</p>"
    summary_html = "".join(f"<p>{esc(para)}</p>" for para in (view.get("summary") or "").split("\n\n") if para.strip())
    player_html = html_table(view.get("player_headers") or [], view.get("player_rows") or [])
    for group in view.get("player_groups") or []:
        player_html += f"<h3>{esc(group['team'])}</h3>"
        player_html += "".join(f"<p>{esc(s)}</p>" for s in group.get("sentences") or [])
    poss_html = "".join(f"<p>{esc(para)}</p>" for para in (view.get("possession_body") or "").split("\n\n") if para.strip())
    if view.get("impact_paragraph"):
        impact_html += f"<p>{esc(view['impact_paragraph'])}</p>"
    html_sections = [
        hero,
        section(L.get("summary") or "", summary_html),
        section(L["result"], result_body),
        section(L["goals"], html_table(view.get("goal_headers") or [], view.get("goal_rows") or [])),
        section(L["numbers"], html_table(view.get("kpi_headers") or [], view.get("kpi_rows") or [])),
        section(L["players"], player_html),
        section(L["teams"], team_html),
        section(L["units"], "".join(unit_html)),
        section(L["coach"], coach_html),
        section(L["subs"], sub_html),
        section(L["impact"], impact_html),
        section(view.get("possession_title") or L.get("possession") or "", poss_html),
    ]
    return (
        f'<!doctype html><html lang="{lang}" dir="{"rtl" if ar else "ltr"}"><head><meta charset="utf-8">'
        f'<title>{esc(view["title"])}</title><style>body{{background:#071321;color:#eaf2ff;font:15px/1.55 Arial;margin:0}}'
        "main{max-width:1050px;margin:auto;padding:34px}section{background:#101f33;border:1px solid #2b4869;border-radius:14px;padding:24px;margin:20px 0;break-inside:avoid}"
        "h1{font-size:30px;margin:0 0 8px}h2{color:#8fc5ff;border-bottom:1px solid #315271;padding-bottom:8px}h3{color:#dbeaff}"
        ".hero{display:flex;justify-content:space-around;align-items:center;font-size:25px;padding:28px;background:#0c1a2c;border-radius:12px}"
        ".hero strong,.score{font-size:40px;color:#fff}.meta{color:#c5d8ee;text-align:center}"
        "table{border-collapse:collapse;width:100%;margin:12px 0}"
        "th,td{border:1px solid #375575;padding:10px;text-align:start}th{background:#19334e;color:#bfe0ff}"
        ".note{color:#aabdd3;font-size:13px}li{margin:12px 0}</style></head>"
        f'<body><main><h1>{esc(view["title"])}</h1>{"".join(html_sections)}</main></body></html>'
    )



def pdf(report, path, lang):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Flowable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfbase.ttfonts import TTFont

    home, away = teams(report.get("match") or {})
    ar = lang == "ar"
    final = (report.get("result") or {}).get("final") or {}
    score_value = (f"{final.get('home')}–{final.get('away')}"
                   if isinstance(final, dict) and final.get("home") is not None and final.get("away") is not None
                   else (report.get("result") or {}).get("display", "N/A"))
    font = "Helvetica"
    font_bold = "Helvetica-Bold"
    if ar:
        pdfmetrics.registerFont(TTFont("AdaArabic", "/Library/Fonts/Arial Unicode.ttf"))
        font = font_bold = "AdaArabic"
    styles = getSampleStyleSheet()
    align = TA_RIGHT if ar else TA_LEFT
    title_style = ParagraphStyle("title", parent=styles["Title"], fontName=font_bold, fontSize=22, leading=27, textColor=colors.HexColor("#12304c"), alignment=TA_CENTER, spaceAfter=8)
    h_style = ParagraphStyle("heading", parent=styles["Heading1"], fontName=font_bold, fontSize=16, leading=20, textColor=colors.HexColor("#1264a3"), alignment=align, spaceBefore=4, spaceAfter=6)
    body = ParagraphStyle("body", parent=styles["BodyText"], fontName=font, fontSize=10.5, leading=15, alignment=align, spaceAfter=5)
    small = ParagraphStyle("small", parent=body, fontSize=8.5, leading=11, textColor=colors.HexColor("#516273"), spaceAfter=3)
    minute_style = ParagraphStyle("minute", parent=small, spaceAfter=1, leading=11)

    class ArabicLine(Flowable):
        """RTL paragraph: Arabic runs shaped as a whole; LTR islands drawn as-is."""

        def __init__(self, text, style, space_after=None):
            super().__init__()
            self.text = str(text)
            self.style = style
            self.space_after = style.spaceAfter if space_after is None else space_after
            self._lines = []
            self._avail = 0
            self._ascent = abs(pdfmetrics.getAscent(style.fontName) * style.fontSize / 1000.0)
            self._descent = abs(pdfmetrics.getDescent(style.fontName) * style.fontSize / 1000.0)
            self._line_h = max(style.leading, self._ascent + self._descent + 2)

        def _width(self, text):
            return stringWidth(text, self.style.fontName, self.style.fontSize)

        def wrap(self, availWidth, availHeight):
            self.width = self._avail = max(float(availWidth), 1.0)
            lines, current, cur_w = [], [], 0
            for kind, chunk in iter_draw_pieces(self.text):
                visual = chunk if kind == "ltr" else shape_rtl_piece(chunk)
                width = self._width(visual)
                if current and cur_w + width > self._avail and chunk.strip():
                    lines.append(current)
                    current, cur_w = [(kind, visual)], width
                else:
                    if not current and not chunk.strip():
                        continue
                    current.append((kind, visual))
                    cur_w += width
            if current:
                lines.append(current)
            self._lines = lines or [[("rtl", "")]]
            self.height = self._line_h * len(self._lines) + max(self.space_after, 2)
            return self.width, self.height

        def draw(self):
            self.canv.setFillColor(self.style.textColor)
            self.canv.setFont(self.style.fontName, self.style.fontSize)
            y = self.height - self.space_after - self._ascent
            for line in self._lines:
                total = sum(self._width(chunk) for _, chunk in line)
                if self.style.alignment == TA_CENTER:
                    x = (self._avail + total) / 2.0
                elif self.style.alignment == TA_LEFT:
                    x = total
                else:
                    x = self._avail
                for kind, chunk in line:
                    width = self._width(chunk)
                    x -= width
                    # LTR and RTL pieces both use drawString. LTR is never
                    # painted character-by-character right-to-left.
                    self.canv.drawString(x, y, chunk)
                y -= self._line_h

    def strip_markup(text):
        text = str(text).replace("&nbsp;", " ")
        text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
        text = re.sub(r"</?b>", "", text, flags=re.I)
        text = re.sub(r"<[^>]+>", "", text)
        return text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")

    def P(text, style=body):
        raw = strip_markup(text)
        if not ar:
            safe = str(text).replace("&nbsp;", " ")
            return Paragraph(safe.replace("&", "&amp;").replace("&amp;lt;", "&lt;").replace("&amp;gt;", "&gt;"), style)
        if not any("\u0600" <= char <= "\u06ff" for char in raw):
            safe = raw.replace("&", "&amp;")
            return Paragraph(safe, style)
        return ArabicLine(raw.replace("\n", " "), style)

    def add(story, text, style=body):
        raw = strip_markup(text)
        has_ar = any("\u0600" <= char <= "\u06ff" for char in raw)
        if not ar or not has_ar:
            safe = (raw if ar else str(text).replace("&nbsp;", " ")).replace("&", "&amp;").replace("\n", "<br/>")
            story.append(Paragraph(safe.replace("&amp;lt;", "&lt;").replace("&amp;gt;", "&gt;"), style))
            return
        blocks = [block.strip() for block in raw.split("\n") if block.strip()] or [""]
        for block in blocks:
            story.append(ArabicLine(block, style))

    def page(canvas, doc):
        canvas.saveState()
        canvas.setFont(font, 8)
        canvas.setFillColor(colors.HexColor("#68798a"))
        canvas.drawString(18 * mm, 10 * mm, "Ada2AI · تحليل المباراة" if ar else "Ada2AI · Match Analysis")
        canvas.drawRightString(192 * mm, 10 * mm, f"{doc.page}")
        canvas.restoreState()

    view = public_view(report, lang)
    L = view["labels"]
    team_home_label = view["home"]
    team_away_label = view["away"]

    def pdf_table(headers, rows, widths=None):
        if not headers or not rows:
            return None
        data = [[P(h, small) for h in headers]]
        for row in rows:
            data.append([P("" if c is None else c, small) for c in row])
        n = len(headers)
        if not widths:
            total = 170 * mm
            widths = [total / n] * n
        table = Table(data, colWidths=widths)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d9eaf7")),
            ("GRID", (0, 0), (-1, -1), .5, colors.HexColor("#86a9c3")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        return table

    def add_section(story, title, *flowables):
        items = [f for f in flowables if f]
        if not title and not items:
            return
        if title and not items:
            return
        add(story, title, h_style)
        for item in items:
            if isinstance(item, str):
                add(story, item, body)
            else:
                story.append(item)
                story.append(Spacer(1, 4))

    story = []
    add(story, view["title"], title_style)
    add(story, f"{team_home_label}   {view['score']}   {team_away_label}" if view["score"] else f"{team_home_label}   {team_away_label}", title_style)
    story.append(Spacer(1, 8))
    if view.get("meta"):
        add(story, view["meta"], body)
        story.append(Spacer(1, 6))
    if view.get("lead"):
        add(story, view["lead"], body)
        story.append(Spacer(1, 6))
    if view.get("summary"):
        add(story, L.get("summary") or "", h_style)
        for para in (view.get("summary") or "").split("\n\n"):
            if para.strip():
                add(story, para.strip(), body)

    add_section(story, L["result"], pdf_table(view.get("result_headers") or [], view.get("result_rows") or []))
    if view.get("halftime") and not view.get("result_rows"):
        add(story, f"{L['ht']}: {view['halftime']}", body)
    add_section(story, L["goals"], pdf_table(view.get("goal_headers") or [], view.get("goal_rows") or []))
    add_section(story, L["numbers"], pdf_table(view.get("kpi_headers") or [], view.get("kpi_rows") or []))
    player_widths = None
    ph = view.get("player_headers") or []
    if len(ph) >= 5:
        player_widths = [42 * mm, 32 * mm, 22 * mm, 24 * mm, 22 * mm] + [28 * mm] * (len(ph) - 5)
        player_widths = player_widths[:len(ph)]
    add_section(story, L["players"], pdf_table(ph, view.get("player_rows") or [], player_widths))
    for group in view.get("player_groups") or []:
        add(story, group["team"], body)
        for sentence in group.get("sentences") or []:
            add(story, sentence, body)
    if view.get("team_paragraphs"):
        add(story, L["teams"], h_style)
        for row in view["team_paragraphs"]:
            add(story, row["team"], body)
            add(story, row["text"], body)
    if view.get("units"):
        add(story, L["units"], h_style)
        for unit in view["units"]:
            heading = unit["team"] + (f" · {unit['formation']}" if unit.get("formation") else "")
            add(story, heading, body)
            for block in unit.get("blocks") or []:
                add(story, block["text"], body)
    if view.get("coach_text"):
        add(story, L["coach"], h_style)
        add(story, view["coach_text"], body)
    sub_headers = view.get("sub_headers") or []
    sub_rows = view.get("sub_rows") or []
    if sub_rows:
        add(story, L["subs"], h_style)
        sub_widths = [22 * mm, 52 * mm, 52 * mm, 44 * mm]
        if len(sub_headers) != 4:
            sub_widths = None
        sub_t = pdf_table(sub_headers, sub_rows, sub_widths)
        if sub_t:
            story.append(sub_t)
            story.append(Spacer(1, 6))
    if view.get("impact_rows"):
        add(story, L["impact"], h_style)
        impact_t = pdf_table(view.get("impact_headers") or [], view.get("impact_rows") or [])
        if impact_t:
            story.append(impact_t)
            story.append(Spacer(1, 4))
        if L.get("impact_note"):
            add(story, L["impact_note"], small)
        if view.get("impact_paragraph"):
            add(story, view["impact_paragraph"], body)
    if view.get("possession_body"):
        add(story, view.get("possession_title") or L.get("possession") or "", h_style)
        add(story, view["possession_body"], body)

    SimpleDocTemplate(str(path), pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm, title="Ada2AI Match Analyst Report").build(story, onFirstPage=page, onLaterPages=page)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--artifact", required=True); parser.add_argument("--external-data"); parser.add_argument("--output-dir", required=True); args = parser.parse_args()
    artifact_path = Path(args.artifact); artifact = json.loads(artifact_path.read_text(encoding="utf-8")); validate_run_artifact(artifact)
    if args.external_data:
        external = json.loads(Path(args.external_data).read_text(encoding="utf-8")); artifact["external_match_data"] = external; artifact.setdefault("match_intelligence", {})["external_match_data"] = external; artifact["evidence_fusion"] = build_evidence_fusion(artifact.get("analysis_result", {}), external); artifact.setdefault("match_intelligence", {})["evidence_fusion"] = artifact["evidence_fusion"]
    report = build(artifact); validate_report_consistency(report); output = Path(args.output_dir); output.mkdir(parents=True, exist_ok=True); (output / "match-intelligence-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"); artifact["match_report"] = report; validate_run_artifact(artifact); artifact_path.write_text(json.dumps(artifact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for lang, suffix in (("en", "EN"), ("ar", "AR")):
        (output / f"match-intelligence-report-{suffix}.html").write_text(render(report, lang), encoding="utf-8"); pdf(report, output / f"match-intelligence-report-{suffix}.pdf", lang)
    print(json.dumps({"run_id": report["run_id"], "status": "success", "output_dir": str(output)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
