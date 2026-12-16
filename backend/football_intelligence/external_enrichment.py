"""Reusable, source-labelled external match data enrichment.

The adapter consumes a provider payload (or a fetched FotMob page) and emits
one normalized structure. It never maps an external player to a CV track.
"""
from __future__ import annotations

import json
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


SOURCE_PRIORITY = {"official": 1, "trusted_provider": 2, "secondary": 3}
FIELD_NAMES = {
    "BallPossesion": "possession_pct", "total_shots": "shots", "ShotsOnTarget": "shots_on_target",
    "ShotsOffTarget": "shots_off_target", "blocked_shots": "blocked_shots", "corners": "corners",
    "fouls": "fouls", "Offsides": "offsides", "yellow_cards": "yellow_cards", "red_cards": "red_cards",
    "passes": "passes", "accurate_passes": "accurate_passes", "matchstats.headers.tackles": "tackles",
    "interceptions": "interceptions", "clearances": "clearances", "keeper_saves": "saves",
    "duel_won": "duels_won", "aerials_won": "aerial_duels_won", "touches_opp_box": "touches_opposition_box",
}


def _now():
    return datetime.now(timezone.utc).isoformat()


def _norm(value):
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


TEAM_ALIASES = {
    "mancity": "manchestercity",
    "mcfc": "manchestercity",
    "manchestercityfc": "manchestercity",
    "liverpoolfc": "liverpool",
    "lfc": "liverpool",
}


def _team_key(value):
    return TEAM_ALIASES.get(_norm(value), _norm(value))


def validate_match_identity(metadata, identity):
    expected = metadata.get("teams") or {}
    checks = {
        "home_team": _team_key(expected.get("home")) == _team_key(identity.get("home_team")),
        "away_team": _team_key(expected.get("away")) == _team_key(identity.get("away_team")),
    }
    if metadata.get("date") and identity.get("date"):
        checks["date"] = str(metadata["date"])[:10] == str(identity["date"])[:10]
    if metadata.get("competition") and identity.get("competition"):
        expected_comp, found_comp = _norm(metadata["competition"]), _norm(identity["competition"])
        checks["competition"] = (expected_comp in found_comp or found_comp in expected_comp or
                                  ("afc" in expected_comp and "afc" in found_comp and
                                   ("qual" in expected_comp or "worldcup" in expected_comp) and
                                   ("qual" in found_comp or "worldcup" in found_comp)))
    if metadata.get("venue") and identity.get("venue"):
        checks["venue"] = _norm(metadata["venue"]) in _norm(identity["venue"]) or _norm(identity["venue"]) in _norm(metadata["venue"])
    return {"status": "verified" if checks and all(checks.values()) else "conflict", "checks": checks, "confidence": sum(checks.values()) / len(checks) if checks else 0.0}


def _stat_value(stat):
    value = stat.get("stats")
    if isinstance(value, list): return value
    return value


def _team_statistics(content, home, away, source):
    result = {home: {}, away: {}}
    periods = ((content.get("stats") or {}).get("Periods") or {})
    for period, period_data in periods.items():
        rows = []
        for group in period_data.get("stats", []): rows.extend(group.get("stats", []))
        period_result = {home: {}, away: {}}
        for row in rows:
            key = FIELD_NAMES.get(row.get("key"))
            values = _stat_value(row)
            if not key or not isinstance(values, list) or len(values) < 2 or values[0] is None: continue
            for team, value in ((home, values[0]), (away, values[1])):
                evidence = {"value": value, "source": source["name"], "url": source["url"], "retrieved_at": source["retrieved_at"], "field": key, "provenance": "EXTERNAL VERIFIED", "confidence": 1.0}
                period_result[team][key] = evidence
        if period == "All": result = period_result
        else: result.setdefault("periods", {})[period] = period_result
    return result


def _events(content, home, away, source):
    events = (((content.get("matchFacts") or {}).get("events") or {}).get("events") or [])
    output = []
    for event in events:
        kind = event.get("type")
        if kind not in {"Goal", "Card", "Substitution", "Half"}: continue
        row = {"type": kind.lower(), "minute": event.get("time"), "team": home if event.get("isHome") else away, "provenance": "EXTERNAL VERIFIED", "source": source["name"], "source_url": source["url"]}
        if kind in {"Goal", "Card"}:
            row.update({"player": event.get("fullName") or event.get("nameStr"), "card": event.get("card")})
        if kind == "Goal":
            assist = event.get("assistInput")
            if not assist:
                raw = str(event.get("assistStr") or "")
                if raw.lower().startswith("assist by "):
                    assist = raw[10:].strip()
            if assist:
                row["assist"] = assist
            desc = " ".join(str(event.get(k) or "") for k in ("goalDescriptionKey", "goalDescription", "suffixKey", "suffix")).lower()
            if "penalt" in desc:
                row["penalty"] = True
            extra = event.get("overloadTime")
            if extra:
                row["stoppage"] = extra
                if event.get("time") is not None:
                    row["minute_display"] = f"{event.get('time')}+{extra}"
        if kind == "Substitution":
            swaps = event.get("swap") or []
            row["players"] = [{"name": x.get("name"), "direction": x.get("direction") or ("in" if i == 0 else "out")} for i, x in enumerate(swaps) if isinstance(x, dict)]
        output.append(row)
    return output


def _lineups(content, home, away, source):
    lineup = content.get("lineup") or {}; output = {}
    for team, key in ((home, "homeTeam"), (away, "awayTeam")):
        block = lineup.get(key) or {}; coach = block.get("coach") or {}
        output[team] = {"formation": block.get("formation"), "coach": coach.get("name"), "starters": [], "substitutes": []}
        for bucket, dest in (("starters", "starters"), ("subs", "substitutes")):
            for player in block.get(bucket) or []:
                output[team][dest].append({"player": player.get("name"), "player_id": player.get("id"), "position": player.get("usualPlayingPositionId") or player.get("positionId"), "shirt_number": player.get("shirtNumber"), "provenance": "EXTERNAL VERIFIED", "source": source["name"]})
    return output


def _players(content, source):
    output = []
    for item in (content.get("playerStats") or {}).values():
        stats = {}
        for group in item.get("stats") or []:
            for label, data in (group.get("stats") or {}).items():
                stat = data.get("stat") or {}; key = data.get("key") or label
                stats[FIELD_NAMES.get(key, key)] = stat.get("value")
                if "total" in stat: stats[FIELD_NAMES.get(key, key) + "_total"] = stat["total"]
        if stats:
            output.append({"player": item.get("name"), "team": item.get("teamName"), "player_id": item.get("id"), "position": item.get("usualPosition"), "shirt_number": item.get("shirtNumber"), "statistics": stats, "provenance": "EXTERNAL VERIFIED", "source": source["name"], "source_url": source["url"]})
    return output


def normalize_fotmob_payload(payload, metadata, source):
    page = payload.get("props", {}).get("pageProps", payload)
    general = page.get("general") or {}; content = page.get("content") or {}
    home = (general.get("homeTeam") or {}).get("name") or (content.get("liveticker") or {}).get("teams", ["Home", "Away"])[0]
    away = (general.get("awayTeam") or {}).get("name") or (content.get("liveticker") or {}).get("teams", ["Home", "Away"])[1]
    identity = {"home_team": home, "away_team": away, "date": general.get("matchTimeUTCDate"), "competition": general.get("leagueName"), "venue": (((content.get("matchFacts") or {}).get("infoBox") or {}).get("Stadium") or {}).get("name")}
    identity_check = validate_match_identity(metadata, identity)
    if identity_check["status"] != "verified": raise ValueError(f"External match identity conflict: {identity_check}")
    source = dict(source); source.setdefault("retrieved_at", _now())
    facts = (content.get("matchFacts") or {}).get("events") or {}
    final_event = next((x for x in facts.get("events", []) if x.get("type") == "Half" and x.get("halfStrKey") == "fulltime_short"), {})
    goals = [x for x in facts.get("events", []) if x.get("type") == "Goal"]
    final = {"home": final_event.get("homeScore", 0), "away": final_event.get("awayScore", 0)}
    return {"schema_version": "1.0", "match_identity": {**identity, "validation": identity_check}, "match": {"final_score": final, "status": "finished", "half_time_score": {"home": next((x.get("homeScore") for x in facts.get("events", []) if x.get("halfStrKey") == "halftime_short"), 0), "away": next((x.get("awayScore") for x in facts.get("events", []) if x.get("halfStrKey") == "halftime_short"), 0)}}, "team_statistics": _team_statistics(content, home, away, source), "player_statistics": _players(content, source), "lineups": _lineups(content, home, away, source), "events": _events(content, home, away, source), "coaches": {team: ((content.get("lineup") or {}).get("homeTeam" if team == home else "awayTeam") or {}).get("coach", {}).get("name") for team in (home, away)}, "sources": [source], "conflicts": [], "retrieval_metadata": {"retrieved_at": source["retrieved_at"], "provider": source["name"]}, "provenance": "EXTERNAL VERIFIED"}


def fetch_fotmob_page(url):
    """Fetch a FotMob match payload. Prefer the matchDetails API when a match id is present."""
    match = re.search(r"matchId=(\d+)|/match/(\d+)", url)
    headers = {"User-Agent": "Ada2AI/1.0 football-analysis"}
    if match:
        mid = match.group(1) or match.group(2)
        api = f"https://www.fotmob.com/api/data/matchDetails?matchId={mid}"
        request = urllib.request.Request(api, headers=headers)
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        text = response.read().decode("utf-8")
    found = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', text)
    if not found:
        raise ValueError("FotMob page did not contain __NEXT_DATA__")
    return json.loads(found.group(1))


def enrich_from_fotmob(url, metadata, cache_dir=None):
    cache = Path(cache_dir) if cache_dir else None; cache_file = None
    if cache:
        cache.mkdir(parents=True, exist_ok=True); cache_file = cache / (re.sub(r"[^a-zA-Z0-9]+", "-", url).strip("-") + ".json")
    payload = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file and cache_file.exists() else fetch_fotmob_page(url)
    if cache_file and not cache_file.exists(): cache_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return normalize_fotmob_payload(payload, metadata, {"name": "FotMob", "url": url, "source_class": "trusted_provider", "retrieved_at": _now()}), cache_file


def normalized_to_report_data(data):
    """Create a read-only report view from the canonical normalized payload."""
    identity = data.get("match_identity") or {}; teams = [identity.get("home_team"), identity.get("away_team")]
    stats = {}
    for team in teams:
        stats[team] = {key: value.get("value") for key, value in (data.get("team_statistics", {}).get(team) or {}).items() if isinstance(value, dict) and "value" in value}
        stats[team]["provenance"] = "EXTERNAL VERIFIED"
    period_stats = {}
    for period, blocks in (data.get("team_statistics", {}).get("periods") or {}).items():
        period_stats[period] = {team: {key: value.get("value") for key, value in (blocks.get(team) or {}).items() if isinstance(value, dict) and "value" in value} for team in teams}
    goals = {"first_half": [], "second_half": [], "extra_time": []}
    substitutions = {team: [] for team in teams}
    cards = []
    for event in data.get("events", []):
        if event.get("type") == "goal":
            minute = event.get("minute") or 0
            try:
                minute_n = int(str(minute).split("+")[0])
            except (TypeError, ValueError):
                minute_n = 0
            bucket = "first_half" if minute_n <= 45 else ("second_half" if minute_n <= 90 else "extra_time")
            goal = {"minute": event.get("minute_display") or event.get("minute"), "team": event.get("team"), "player": event.get("player"), "provenance": "EXTERNAL VERIFIED"}
            if event.get("assist"):
                goal["assist"] = event.get("assist")
            if event.get("penalty"):
                goal["penalty"] = True
            goals[bucket].append(goal)
        elif event.get("type") == "card": cards.append(event)
        elif event.get("type") == "substitution": substitutions.setdefault(event.get("team"), []).append({"minute": event.get("minute"), "players": event.get("players", []), "provenance": "EXTERNAL VERIFIED"})
    lineups = data.get("lineups") or {}
    formations = {team: block.get("formation") for team, block in lineups.items() if block.get("formation")}
    players = {}
    for player in data.get("player_statistics", []):
        row = {"player": player.get("player"), **(player.get("statistics") or {}), "provenance": "EXTERNAL VERIFIED"}
        if player.get("position") is not None:
            row["position"] = player.get("position")
        players.setdefault(player.get("team"), []).append(row)
    match = data.get("match") or {}
    return {"provenance": "EXTERNAL VERIFIED", "sources": data.get("sources", []), "score": match.get("final_score"), "period_scores": {"halftime": match.get("half_time_score"), "final": match.get("final_score")}, "period_stats": period_stats, "goals": goals, "match_stats": stats, "coaches": data.get("coaches", {}), "formations": formations, "substitutions": substitutions, "cards": cards, "player_stats": players, "lineups": lineups, "conflicts": data.get("conflicts", []), "unavailable": []}
