"""Substitution IMPACT from a verified event timeline + score state.

This is not computer-vision causal proof. It only reports what the score
was at the substitution minute, and which verified goals arrived after it.
If an incoming player later scores, that is a timeline fact — not a claim
that the change "caused" the goal.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple


def parse_minute(value) -> Optional[int]:
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value).strip().rstrip("'").rstrip("’")
    try:
        if "+" in text:
            base, extra = text.split("+", 1)
            return int(float(base)) + int(float(extra))
        return int(float(text))
    except (TypeError, ValueError):
        return None


def running_score(goals: List[dict], home: str, away: str, *, before_minute: Optional[int] = None) -> Tuple[int, int]:
    """Score immediately before `before_minute`. Goals at that exact minute are excluded."""
    home_n = away_n = 0
    for goal in goals:
        minute = parse_minute(goal.get("minute") if isinstance(goal, dict) else None)
        if minute is None:
            continue
        if before_minute is not None and minute >= before_minute:
            continue
        team = (goal.get("team") if isinstance(goal, dict) else None) or ""
        if team == home:
            home_n += 1
        elif team == away:
            away_n += 1
    return home_n, away_n


def _incoming(row: dict) -> List[str]:
    names = []
    for key in ("incoming",):
        values = row.get(key) if isinstance(row.get(key), list) else []
        names.extend(n for n in values if n)
    if row.get("player_in"):
        names.append(row["player_in"])
    players = row.get("players") if isinstance(row.get("players"), list) else []
    for player in players:
        if isinstance(player, dict) and player.get("direction") == "in" and player.get("name"):
            names.append(player["name"])
    return list(dict.fromkeys(names))


def _outgoing(row: dict) -> List[str]:
    names = []
    values = row.get("outgoing") if isinstance(row.get("outgoing"), list) else []
    names.extend(n for n in values if n)
    if row.get("player_out"):
        names.append(row["player_out"])
    players = row.get("players") if isinstance(row.get("players"), list) else []
    for player in players:
        if isinstance(player, dict) and player.get("direction") == "out" and player.get("name"):
            names.append(player["name"])
    return list(dict.fromkeys(names))


def _same_player(a: str, b: str) -> bool:
    if not a or not b:
        return False
    left = a.lower().replace("(og)", "").strip()
    right = b.lower().replace("(og)", "").strip()
    return left == right or left in right or right in left


def analyze_match_substitutions(record: dict) -> List[dict]:
    """One impact card per substitution that has a minute and named players."""
    home = record.get("home")
    away = record.get("away")
    goals = record.get("goals") or []
    substitutions = record.get("substitutions") or {}
    if not isinstance(substitutions, dict):
        return []
    cards = []
    for team in (home, away):
        rows = substitutions.get(team) or []
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            minute = parse_minute(row.get("minute") or row.get("minute_label"))
            if minute is None:
                continue
            incoming = _incoming(row)
            outgoing = _outgoing(row)
            before = running_score(goals, home, away, before_minute=minute)
            after_goals = []
            incoming_goals = []
            for goal in goals:
                if not isinstance(goal, dict):
                    continue
                gmin = parse_minute(goal.get("minute"))
                if gmin is None or gmin <= minute:
                    continue
                after_goals.append(goal)
                scorer = str(goal.get("player") or "")
                if any(_same_player(scorer, name) for name in incoming):
                    incoming_goals.append(goal)
            after = running_score(goals, home, away, before_minute=200)
            # score immediately after the last post-sub goal, i.e. final if we include all later goals
            later_home, later_away = before
            for goal in after_goals:
                if goal.get("team") == home:
                    later_home += 1
                elif goal.get("team") == away:
                    later_away += 1
            score_changed = (later_home, later_away) != before
            kind = "no_score_change"
            if incoming_goals:
                kind = "incoming_scored"
            elif score_changed:
                kind = "score_changed_after"
            cards.append({
                "match_id": record.get("match_id"),
                "team": team,
                "minute": minute,
                "incoming": incoming,
                "outgoing": outgoing,
                "score_at_sub": {"home": before[0], "away": before[1]},
                "score_after_later_goals": {"home": later_home, "away": later_away},
                "final_score": {"home": after[0], "away": after[1]},
                "goals_after": [
                    {"minute": g.get("minute"), "player": g.get("player"), "team": g.get("team")}
                    for g in after_goals
                ],
                "incoming_goals": [
                    {"minute": g.get("minute"), "player": g.get("player"), "team": g.get("team")}
                    for g in incoming_goals
                ],
                "kind": kind,
                "clear_case": kind == "incoming_scored",
                "causal_claim": False,
                "note": (
                    "Timeline + score state only. Not a causal proof that the substitution produced the later events."
                ),
            })
    cards.sort(key=lambda c: (0 if c.get("clear_case") else 1, c.get("minute") or 99))
    return cards


def pick_clear_cases(cards: List[dict], *, limit: int = 4) -> List[dict]:
    """Prefer incoming-scored, then score-changed-after, skip empty no-change waves unless needed."""
    ranked = [c for c in cards if c.get("kind") == "incoming_scored"]
    ranked += [c for c in cards if c.get("kind") == "score_changed_after" and c not in ranked]
    if not ranked:
        ranked = [c for c in cards if c.get("kind") == "no_score_change"][:2]
    return ranked[:limit]


def analyst_copy(card: dict, *, ar: bool, home: str, away: str, loc_team) -> str:
    """Sports-analyst sentence. No causal CV claim."""
    team = loc_team(card.get("team"))
    minute = card.get("minute")
    incoming = " و".join(card.get("incoming") or []) if ar else " & ".join(card.get("incoming") or [])
    outgoing = " و".join(card.get("outgoing") or []) if ar else " & ".join(card.get("outgoing") or [])
    before = card.get("score_at_sub") or {}
    later = card.get("score_after_later_goals") or {}
    score_then = f"{before.get('home')}–{before.get('away')}"
    score_later = f"{later.get('home')}–{later.get('away')}"
    incoming_goals = card.get("incoming_goals") or []
    if ar:
        bits = [f"في الدقيقة {minute}' دفع {team} بـ{incoming}" + (f" بدل {outgoing}" if outgoing else "") + f"، والنتيجة {score_then}."]
        if incoming_goals:
            g = incoming_goals[0]
            bits.append(f"بعدها سجّل {g.get('player')} في {g.get('minute')}'.")
        elif card.get("kind") == "score_changed_after":
            bits.append(f"بعد هذا التغيير تحركت النتيجة إلى {score_later}.")
        else:
            bits.append("بعد هذا التغيير لم تتحرك النتيجة.")
        bits.append("هذا تسلسل زمني لحالة النتيجة، لا إثبات أن التبديل صنع الهدف.")
        return " ".join(bits)
    bits = [f"At {minute}' {team} brought on {incoming}" + (f" for {outgoing}" if outgoing else "") + f" with the score {score_then}."]
    if incoming_goals:
        g = incoming_goals[0]
        bits.append(f"Then {g.get('player')} scored at {g.get('minute')}'.")
    elif card.get("kind") == "score_changed_after":
        bits.append(f"After that change the score moved to {score_later}.")
    else:
        bits.append("The score did not move after that change.")
    bits.append("That is the timeline of the score, not proof the substitution caused what followed.")
    return " ".join(bits)
