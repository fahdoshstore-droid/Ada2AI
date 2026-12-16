"""Local season corpus — persist completed match reports as JSON under reports/.

Remote Supabase is optional. This module never weakens RLS and never invents
football facts: it stores snapshots of already-built match reports.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, List, Optional


DEFAULT_CORPUS_DIR = Path("/Users/fahadalmuhanna/Ada2AI/reports/season-corpus")


def _minute(value):
    if value is None or value == "":
        return None
    text = str(value).strip().rstrip("'").rstrip("’")
    try:
        if "+" in text:
            base, extra = text.split("+", 1)
            return int(float(base)) + int(float(extra))
        return int(float(text))
    except (TypeError, ValueError):
        return None


def _score_pair(result):
    final = (result or {}).get("final") if isinstance(result, dict) else result
    if isinstance(final, dict):
        home, away = final.get("home"), final.get("away")
        if isinstance(home, int) and isinstance(away, int):
            return home, away
    return None, None


def _halftime_pair(result, match):
    ht = (result or {}).get("halftime") if isinstance(result, dict) else None
    if not isinstance(ht, dict):
        ht = (match or {}).get("halftime_score")
    if isinstance(ht, dict):
        home, away = ht.get("home"), ht.get("away")
        if isinstance(home, int) and isinstance(away, int):
            return home, away
    return None, None


def _goals(report):
    rows = []
    first = ((report.get("first_half") or {}).get("goals")) or []
    second = ((report.get("second_half") or {}).get("goals")) or []
    extra = ((report.get("extra_time") or {}).get("goals")) or []
    graphics = ((report.get("graphics") or {}).get("goals_timeline")) or {}
    if not first and not second and isinstance(graphics, dict):
        first = graphics.get("first_half") or []
        second = graphics.get("second_half") or []
        extra = graphics.get("extra_time") or []
    for period, bucket in (("first_half", first), ("second_half", second), ("extra_time", extra)):
        for goal in bucket if isinstance(bucket, list) else []:
            if not isinstance(goal, dict) or not goal.get("player"):
                continue
            rows.append({
                "player": goal.get("player"),
                "team": goal.get("team"),
                "minute": _minute(goal.get("minute")),
                "minute_label": goal.get("minute"),
                "period": goal.get("period") or period,
                "own_goal": bool(goal.get("own_goal") or "(OG)" in str(goal.get("player") or "")),
            })
    return rows


def _kpi_slice(team_kpi, team):
    row = (team_kpi or {}).get(team) if isinstance(team_kpi, dict) else {}
    if not isinstance(row, dict):
        return {}
    keep = (
        "possession_pct", "shots", "shots_on_target", "shots_off_target",
        "passes", "accurate_passes", "tackles", "interceptions", "clearances",
        "saves", "fouls", "corners", "offsides", "yellow_cards", "red_cards",
        "touches_opposition_box", "duels_won", "aerial_duels_won", "result", "goals",
    )
    return {k: row[k] for k in keep if k in row and row[k] not in (None, "")}


def _substitutions(coach_analysis, team):
    block = (coach_analysis or {}).get(team) if isinstance(coach_analysis, dict) else {}
    rows = (block or {}).get("substitutions") if isinstance(block, dict) else []
    if not isinstance(rows, list):
        return []
    cleaned = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        players = row.get("players") if isinstance(row.get("players"), list) else []
        incoming = [p.get("name") for p in players if isinstance(p, dict) and p.get("direction") == "in" and p.get("name")]
        outgoing = [p.get("name") for p in players if isinstance(p, dict) and p.get("direction") == "out" and p.get("name")]
        if row.get("player_in"):
            incoming.append(row["player_in"])
        if row.get("player_out"):
            outgoing.append(row["player_out"])
        incoming = list(dict.fromkeys(incoming))
        outgoing = list(dict.fromkeys(outgoing))
        cleaned.append({
            "minute": _minute(row.get("minute")),
            "minute_label": row.get("minute"),
            "player_in": incoming[0] if incoming else None,
            "player_out": outgoing[0] if outgoing else None,
            "incoming": incoming,
            "outgoing": outgoing,
        })
    return cleaned


def _top_players(report):
    ranked = report.get("top_players") or {}
    rows = []
    if isinstance(ranked, dict):
        for team, block in ranked.items():
            players = (block or {}).get("players") if isinstance(block, dict) else []
            for player in players if isinstance(players, list) else []:
                if isinstance(player, dict) and player.get("player"):
                    item = dict(player)
                    item.setdefault("team", team)
                    rows.append(item)
    if not rows:
        for player in report.get("player_performance") or []:
            if isinstance(player, dict) and player.get("player"):
                rows.append(player)
    return rows


def compact_match(report: dict, *, source_path: Optional[str] = None) -> dict:
    """Reduce a match-intelligence report to a season-corpus record."""
    match = report.get("match") or {}
    teams = match.get("teams") or {}
    home = teams.get("home")
    away = teams.get("away")
    result = report.get("result") or {}
    home_score, away_score = _score_pair(result)
    ht_home, ht_away = _halftime_pair(result, match)
    coaches = report.get("coach_analysis") or {}
    winner = None
    if isinstance(home_score, int) and isinstance(away_score, int):
        if home_score > away_score:
            winner = home
        elif away_score > home_score:
            winner = away
    return {
        "match_id": match.get("match_id") or report.get("run_id"),
        "run_id": report.get("run_id"),
        "date": match.get("date"),
        "competition": match.get("competition"),
        "stage": match.get("stage"),
        "venue": match.get("venue"),
        "home": home,
        "away": away,
        "score_home": home_score,
        "score_away": away_score,
        "halftime_home": ht_home,
        "halftime_away": ht_away,
        "winner": winner,
        "goals": _goals(report),
        "team_kpi": {
            team: _kpi_slice(report.get("team_kpi"), team)
            for team in (home, away) if team
        },
        "coaches": {
            team: (coaches.get(team) or {}).get("coach")
            for team in (home, away) if team and isinstance(coaches.get(team), dict)
        },
        "formations": {
            team: (coaches.get(team) or {}).get("starting_formation")
            for team in (home, away) if team and isinstance(coaches.get(team), dict)
        },
        "substitutions": {
            team: _substitutions(coaches, team)
            for team in (home, away) if team
        },
        "top_players": _top_players(report),
        "executive_summary": report.get("executive_summary"),
        "executive_summary_ar": ((report.get("localized") or {}).get("ar") or {}).get("executive_summary"),
        "verdict": report.get("final_analyst_verdict"),
        "verdict_ar": ((report.get("localized") or {}).get("ar") or {}).get("final_analyst_verdict"),
        "source_report_path": source_path,
        "schema_version": "1.0",
    }


def persist_reports(
    reports: Iterable[dict],
    corpus_dir: Optional[Path] = None,
    *,
    source_paths: Optional[List[Optional[str]]] = None,
) -> dict:
    """Write compact match snapshots + an index. Local disk only."""
    corpus_dir = Path(corpus_dir or DEFAULT_CORPUS_DIR)
    matches_dir = corpus_dir / "matches"
    matches_dir.mkdir(parents=True, exist_ok=True)
    index_path = corpus_dir / "index.json"
    existing = []
    if index_path.exists():
        try:
            payload = json.loads(index_path.read_text(encoding="utf-8"))
            existing = payload.get("matches") or []
        except (OSError, json.JSONDecodeError):
            existing = []
    by_id = {row.get("match_id"): row for row in existing if isinstance(row, dict)}
    records = []
    for i, report in enumerate(reports):
        path = None
        if source_paths and i < len(source_paths):
            path = source_paths[i]
        record = compact_match(report, source_path=path)
        match_id = record.get("match_id") or f"match-{i}"
        record["match_id"] = match_id
        (matches_dir / f"{match_id}.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        summary = {
            "match_id": match_id,
            "date": record.get("date"),
            "home": record.get("home"),
            "away": record.get("away"),
            "score_home": record.get("score_home"),
            "score_away": record.get("score_away"),
            "competition": record.get("competition"),
            "winner": record.get("winner"),
            "path": str(matches_dir / f"{match_id}.json"),
        }
        by_id[match_id] = summary
        records.append(record)
    index = {
        "schema_version": "1.0",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "match_count": len(by_id),
        "matches": list(by_id.values()),
        "note": "Local season corpus. Not a remote database write.",
    }
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"index_path": str(index_path), "match_count": len(by_id), "records": records}


def load_corpus(corpus_dir: Optional[Path] = None) -> List[dict]:
    """Load compact match records from the local corpus directory."""
    corpus_dir = Path(corpus_dir or DEFAULT_CORPUS_DIR)
    matches_dir = corpus_dir / "matches"
    if not matches_dir.is_dir():
        return []
    records = []
    for path in sorted(matches_dir.glob("*.json")):
        try:
            records.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return records
