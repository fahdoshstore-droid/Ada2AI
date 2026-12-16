"""Weekly round harvest (حصاد الجولة) from persisted match reports.

Sports-analysis voice. No fabricated football data. Reader-facing text never
names engineering sources or computer-vision tooling.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Dict, List, Optional

from .season_corpus import compact_match
from .substitution_impact import (
    analyze_match_substitutions, analyst_copy, pick_clear_cases, running_score,
)

AR_TEAMS = {
    "Bahrain": "البحرين",
    "Saudi Arabia": "السعودية",
    "Manchester City": "مانشستر سيتي",
    "Liverpool": "ليفربول",
    "Al Hilal": "الهلال",
    "Al Muharraq": "المحرق",
    "Al Muharraq SC": "المحرق",
    "Muharraq": "المحرق",
    "Al Riffa": "الرفاع",
    "Al Riffa SC": "الرفاع",
    "Riffa": "الرفاع",
    "Al Ahli": "الأهلي",
    "Al Ahli SC": "الأهلي",
    "Al-Ahli": "الأهلي",
}
AR_COACHES = {
    "Dragan Talajic": "دراغان تالاييتش",
    "Herve Renard": "هيرفي رينارد",
    "Hervé Renard": "هيرفي رينارد",
    "Pep Guardiola": "بيب غوارديولا",
    "Pepijn Lijnders": "بيب لايندرز",
    "Pep Lijnders": "بيب لايندرز",
    "Arne Slot": "أرني سلوت",
    "Fernando Santos": "فرناندو سانتوس",
    "Nandinho": "فرناندو سانتوس",
    "Mohammad Mashaan": "محمد مشعان",
    "Mohamed Mashaan": "محمد مشعان",
    "Mohammed Mashaan": "محمد مشعان",
    "Isa Al Saadoun": "عيسى السعدون",
    "Jorvan Vieira": "جورفان فييرا",
}
AR_PLAYERS = {
    "Erling Haaland": "إيرلينغ هالاند",
    "Antoine Semenyo": "أنطوان سيمينيو",
    "James Trafford": "جيمس ترافورد",
    "Nico O'Reilly": "نيكو أوريلي",
    "Musab Al-Juwayr": "مصعب الجوير",
    "Abdulrahman Al-Obood": "عبدالرحمن العبود",
    "Ali Majrashi": "علي مجرشي",
    "Salem Al-Dawsari": "سالم الدوسري",
    "Nawaf Alaqidi": "نواف العقيدي",
    "Mohamed Hardan": "محمد حردان",
    "Elliot Simões": "إليوت سيمويش",
    "Soufiane Mahrouk (OG)": "سفيان محروق (هدف عكسي)",
    "Soufiane Mahrouk": "سفيان محروق",
    "Hugo Ekitiké": "هوغو إكيتيكي",
    "Mohamed Kanno": "محمد كنو",
    "Mohammed Kanno": "محمد كنو",
    "Faisel Al-Ghamdi": "فيصل الغامدي",
    "Nasser Al Dawsari": "ناصر الدوسري",
    "Hashim Sayed Isa": "هاشم سيد عيسى",
    "Abdulwahab Al Malood": "عبدالوهاب الملود",
    "Juninho Piauiense": "جونيور بياوينسي",
}
AR_COMPETITIONS = {
    "FA Cup": "كأس الاتحاد الإنجليزي",
    "Emirates FA Cup": "كأس الاتحاد الإنجليزي",
    "AFC Asian Qualifiers Road to 26": "تصفيات آسيا",
    "His Majesty the King's Football Cup 2025/2026": "كأس جلالة الملك",
    "King's Cup": "كأس الملك",
    "Nasser bin Hamad Premier League 2026/2027": "دوري ناصر بن حمد الممتاز",
    "Nasser bin Hamad Premier League": "دوري ناصر بن حمد الممتاز",
}
AR_STAGES = {
    "Quarter-Final": "ربع النهائي",
    "Semi-Final": "نصف النهائي",
    "Final": "النهائي",
    "Group C — Matchday 9": "المجموعة C — الجولة 9",
    "Group C - Matchday 9": "المجموعة C — الجولة 9",
    "Round 1": "الجولة الأولى",
    "Matchday 1": "الجولة الأولى",
}
AR_VENUES = {
    "Etihad Stadium": "ملعب الاتحاد",
    "Bahrain National Stadium": "ستاد البحرين الوطني",
}

LEAK_RE = re.compile(
    r"YOLO|ByteTrack|FastAPI|run_id|UNAVAILABLE|EXTERNAL VERIFIED|\bDERIVED\b|HEURISTIC|"
    r"FotMob|Transfermarkt|\bOpta\b|Wyscout|YouTube|youtu\.be|Supabase|heatmap|"
    r"track_id|\bprovider\b|\bJSON\b|\bPython\b|\bMPS\b|\bN/A\b|\bCV\b|provenance|"
    r"calibrat|corpus|http://|https://",
    re.I,
)

SCRIPT_SECTIONS = [
    ("opening", "Opening", "المقدمة", 1.0),
    ("main_story", "Main Story", "القصة الرئيسية", 3.0),
    ("player_spotlight", "Player Spotlight", "تألق اللاعبين", 2.5),
    ("team_analysis", "Team", "تحليل الفريق", 3.0),
    ("coach_decision", "Coach", "قرار المدرب", 2.5),
    ("tactical_case", "Tactical", "الحالة التكتيكية", 3.0),
    ("season_trend", "Season", "قراءة الموسم", 2.0),
    ("ai_reconstruction", "Reconstruction", "إعادة البناء", 2.5),
    ("closing", "Closing", "الخاتمة", 1.0),
]


def loc_team(name, ar=False):
    if not name:
        return ""
    return AR_TEAMS.get(name, name) if ar else name


def loc_coach(name, ar=False):
    """Reader-facing coach name: always Latin."""
    if not name:
        return ""
    raw = str(name)
    if any("\u0600" <= ch <= "\u06ff" for ch in raw):
        inv = {v: k for k, v in AR_COACHES.items()}
        raw = inv.get(raw, raw)
    return raw


def loc_player(name, ar=False):
    """Reader-facing player name: always Latin. Own-goal gloss may be Arabic."""
    if not name:
        return ""
    raw = str(name)
    own = "(OG)" in raw or "own goal" in raw.lower()
    base = raw.replace(" (OG)", "").replace("(OG)", "").strip()
    if any("\u0600" <= ch <= "\u06ff" for ch in base):
        inv = {v: k for k, v in AR_PLAYERS.items()}
        base = inv.get(base, base)
    if own:
        return f"{base} (هدف عكسي)" if ar else f"{base} (own goal)"
    return base


def loc_comp(name, ar=False):
    if not name:
        return ""
    return AR_COMPETITIONS.get(name, name) if ar else name


def loc_stage(name, ar=False):
    if not name:
        return ""
    return AR_STAGES.get(name, name) if ar else name


def public_ok(text):
    if text is None or text == "":
        return False
    return LEAK_RE.search(str(text)) is None


def scrub(text):
    if text is None:
        return ""
    text = str(text)
    if public_ok(text):
        return text
    cleaned = LEAK_RE.sub("", text)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -·,;")
    return cleaned


def score_line(record):
    h, a = record.get("score_home"), record.get("score_away")
    if isinstance(h, int) and isinstance(a, int):
        return f"{h}–{a}"
    return ""


def ht_line(record):
    h, a = record.get("halftime_home"), record.get("halftime_away")
    if isinstance(h, int) and isinstance(a, int):
        return f"{h}–{a}"
    return ""


def setting(record, ar=False):
    bits = []
    for value, table in (
        (record.get("competition"), AR_COMPETITIONS if ar else {}),
        (record.get("stage"), AR_STAGES if ar else {}),
        (record.get("date"), {}),
        (record.get("venue"), AR_VENUES if ar else {}),
    ):
        if not value:
            continue
        text = str(value)
        if any(tok in text.lower() for tok in ("http", "youtube", "fotmob", "opta")):
            continue
        bits.append(table.get(text, text) if table else text)
    return " · ".join(bits)


def goals_sentence(record, ar=False):
    parts = []
    for goal in record.get("goals") or []:
        player = loc_player(goal.get("player"), ar=ar)
        minute = goal.get("minute")
        team = loc_team(goal.get("team"), ar=ar)
        if not player:
            continue
        bit = player
        if minute is not None:
            bit = f"{player} {minute}'"
        if team:
            bit = f"{bit} ({team})"
        parts.append(bit)
    if not parts:
        return ""
    if ar:
        return "الأهداف: " + "؛ ".join(parts) + "."
    return "Goals: " + "; ".join(parts) + "."


def kpi(record, team, field):
    row = ((record.get("team_kpi") or {}).get(team) or {})
    if not isinstance(row, dict):
        return None
    value = row.get(field)
    if value in (None, "", "—"):
        return None
    if isinstance(value, str) and value.upper().startswith("N/A"):
        return None
    return value


def player_rank_key(player):
    rating = player.get("rating_title")
    goals = player.get("goals") if isinstance(player.get("goals"), int) else 0
    assists = player.get("assists") if isinstance(player.get("assists"), int) else 0
    rating_n = rating if isinstance(rating, (int, float)) else -1
    return (rating_n, goals, assists)


def standout_from_records(records: List[dict]) -> Optional[dict]:
    best = None
    best_key = None
    for record in records:
        for player in record.get("top_players") or []:
            if not isinstance(player, dict) or not player.get("player"):
                continue
            if "(OG)" in str(player.get("player")):
                continue
            key = player_rank_key(player)
            if best_key is None or key > best_key:
                best_key = key
                best = dict(player)
                best["match_id"] = record.get("match_id")
                best["home"] = record.get("home")
                best["away"] = record.get("away")
                best["score"] = score_line(record)
    return best


def possession_losers(records: List[dict]) -> List[dict]:
    rows = []
    for record in records:
        home, away = record.get("home"), record.get("away")
        winner = record.get("winner")
        hp = kpi(record, home, "possession_pct")
        ap = kpi(record, away, "possession_pct")
        if winner is None or hp is None or ap is None:
            continue
        possessor = home if hp >= ap else away
        if possessor != winner:
            rows.append({
                "match_id": record.get("match_id"),
                "possessor": possessor,
                "winner": winner,
                "possession": {home: hp, away: ap},
                "score": score_line(record),
            })
    return rows


def reconstruct_from_record(record: dict) -> Optional[dict]:
    """Analyst reconstruction card only when the timeline supports a clear case."""
    home, away = record.get("home"), record.get("away")
    winner = record.get("winner")
    hp = kpi(record, home, "possession_pct")
    ap = kpi(record, away, "possession_pct")
    hs = kpi(record, home, "shots")
    aws = kpi(record, away, "shots")
    hst = kpi(record, home, "shots_on_target")
    ast = kpi(record, away, "shots_on_target")
    impacts = pick_clear_cases(analyze_match_substitutions(record), limit=2)
    incoming = [c for c in impacts if c.get("kind") == "incoming_scored"]
    # Case A: incoming substitute later scores.
    if incoming:
        card = incoming[0]
        g = (card.get("incoming_goals") or [{}])[0]
        return {
            "match_id": record.get("match_id"),
            "kind": "incoming_scorer",
            "visual_3d": False,
            "label_ar": "سيناريو تقديري — ليس حدثاً مسجلاً",
            "label_en": "Analyst reconstruction — not a recorded alternative history",
            "original_ar": (
                f"عند {card.get('minute')}' كانت النتيجة {card.get('score_at_sub', {}).get('home')}–"
                f"{card.get('score_at_sub', {}).get('away')}. دخل {loc_player((card.get('incoming') or ['لاعب'])[0], ar=True)}، "
                f"ثم سجّل في {g.get('minute')}'."
            ),
            "original_en": (
                f"At {card.get('minute')}' the score was {card.get('score_at_sub', {}).get('home')}–"
                f"{card.get('score_at_sub', {}).get('away')}. "
                f"{(card.get('incoming') or ['the substitute'])[0]} came on and later scored at {g.get('minute')}'."
            ),
            "alternative_ar": (
                "السؤال المشروع: لو بقي صاحب المركز على أرضه، هل يبقى الهدف الثاني غائباً؟ "
                "لا نملك جواباً مسجلاً. نملك تسلسل الدخول ثم التسجيل."
            ),
            "alternative_en": (
                "The fair question is whether that second goal still arrives if the original player stays on. "
                "There is no recorded answer. There is only the sequence: the change, then the goal."
            ),
            "evidence": {
                "sub_minute": card.get("minute"),
                "incoming": card.get("incoming"),
                "goal": g,
                "score_at_sub": card.get("score_at_sub"),
            },
        }
    # Case B: possession/volume without the result.
    if winner and hp is not None and ap is not None:
        possessor = home if hp >= ap else away
        if possessor != winner and hs is not None and aws is not None:
            return {
                "match_id": record.get("match_id"),
                "kind": "possession_without_result",
                "visual_3d": False,
                "label_ar": "سيناريو تقديري — ليس حدثاً مسجلاً",
                "label_en": "Analyst reconstruction — not a recorded alternative history",
                "original_ar": (
                    f"فازت {loc_team(winner, True)} بنتيجة {score_line(record)}. "
                    f"الاستحواذ كان لصالح {loc_team(possessor, True)} "
                    f"({hp}%–{ap}%). التسديدات {hs}–{aws}"
                    + (f"، على المرمى {hst}–{ast}" if hst is not None and ast is not None else "")
                    + "."
                ),
                "original_en": (
                    f"{winner} won {score_line(record)}. {possessor} had more of the ball "
                    f"({hp}%–{ap}%). Shots {hs}–{aws}"
                    + (f", on target {hst}–{ast}" if hst is not None and ast is not None else "")
                    + "."
                ),
                "alternative_ar": (
                    f"لو ترجمت {loc_team(possessor, True)} استحواذها إلى نفس حسم {loc_team(winner, True)} أمام المرمى، "
                    "تتغير قراءة المباراة. هذا تقدير لا حدث بديل مسجّل."
                ),
                "alternative_en": (
                    f"If {possessor} had finished the way {winner} finished, the reading of the match changes. "
                    "That is a reconstruction, not a second recorded match."
                ),
                "evidence": {
                    "winner": winner,
                    "possessor": possessor,
                    "possession": {home: hp, away: ap},
                    "shots": {home: hs, away: aws},
                    "on_target": {home: hst, away: ast},
                },
            }
    return None


def _player_line(player, ar=False):
    name = loc_player(player.get("player"), ar=ar)
    team = loc_team(player.get("team"), ar=ar)
    extras = []
    rating = player.get("rating_title")
    if isinstance(rating, (int, float)):
        extras.append(f"تقييم {rating}" if ar else f"rating {rating}")
    goals = player.get("goals")
    if isinstance(goals, int) and goals:
        extras.append(f"{goals} هدف" if ar and goals == 1 else f"{goals} أهداف" if ar else f"{goals} goal" if goals == 1 else f"{goals} goals")
    assists = player.get("assists")
    if isinstance(assists, int) and assists:
        extras.append(f"{assists} تمريرة حاسمة" if ar else f"{assists} assist" if assists == 1 else f"{assists} assists")
    saves = player.get("saves")
    if isinstance(saves, int) and saves:
        extras.append(f"{saves} تصديات" if ar else f"{saves} saves")
    minutes = player.get("minutes_played")
    if isinstance(minutes, (int, float)):
        extras.append(f"{int(minutes)}'")
    label = f"{name} ({team})" if team else name
    return f"{label} — {', '.join(extras)}" if extras else label


def _result_sentence(record, ar=False):
    home, away = record.get("home"), record.get("away")
    winner = record.get("winner")
    hs, aws = record.get("score_home"), record.get("score_away")
    if winner and isinstance(hs, int) and isinstance(aws, int):
        loser = away if winner == home else home
        wscore = hs if winner == home else aws
        lscore = aws if winner == home else hs
        score = f"{wscore}–{lscore}"
        if ar:
            return f"{loc_team(winner, True)} {score} على {loc_team(loser, True)}"
        return f"{winner} {score} {loser}"
    score = score_line(record)
    if ar:
        return f"{loc_team(home, True)} {score} {loc_team(away, True)}"
    return f"{home} {score} {away}"


def build_sections(records: List[dict], harvest: dict) -> List[dict]:
    standout = harvest.get("standout_player") or {}
    coach = harvest.get("coach_decision") or {}
    season = harvest.get("season_note") or {}
    reconstructions = harvest.get("reconstructions") or []
    mismatches = harvest.get("possession_mismatches") or []

    def results_ar():
        return "، ".join(_result_sentence(r, ar=True) for r in records) + "."

    def results_en():
        return "; ".join(_result_sentence(r, ar=False) for r in records) + "."

    n = len(records)
    thread_ar = " الخيط المتكرر: من يملك الكرة أكثر لا يملك النتيجة دائماً." if mismatches else ""
    thread_en = " The thread: the side with more of the ball did not always take the result." if mismatches else ""
    opening_ar = f"حصاد الجولة من {n} مباريات. " + results_ar() + thread_ar
    opening_en = f"Round harvest from {n} matches. " + results_en() + thread_en

    main_bits_ar = ["القصة ليست في حجم الاستحواذ، بل في الحسم."]
    main_bits_en = ["The story is not who held the ball. It is who finished."]
    for row in mismatches:
        main_bits_ar.append(
            f"{loc_team(row['possessor'], True)} امتلك الكرة أكثر وخسر أمام {loc_team(row['winner'], True)} بنتيجة {row['score']}."
        )
        main_bits_en.append(
            f"{row['possessor']} had more of the ball and still lost to {row['winner']} {row['score']}."
        )
    if not mismatches:
        main_bits_ar.append(results_ar())
        main_bits_en.append(results_en())
    main_ar = " ".join(main_bits_ar)
    main_en = " ".join(main_bits_en)

    if standout:
        spotlight_ar = (
            f"نجم الحصاد {loc_player(standout.get('player'), True)} مع {loc_team(standout.get('team'), True)}. "
            + _player_line(standout, ar=True) + "."
        )
        spotlight_en = (
            f"Player of the round: {standout.get('player')} of {standout.get('team')}. "
            + _player_line(standout, ar=False) + "."
        )
        extras = []
        extras_en = []
        for record in records:
            for player in (record.get("top_players") or [])[:1]:
                if player.get("player") == standout.get("player"):
                    continue
                if "(OG)" in str(player.get("player") or ""):
                    continue
                extras.append(_player_line(player, ar=True))
                extras_en.append(_player_line(player, ar=False))
        if extras:
            spotlight_ar += " معه في الحصاد: " + "؛ ".join(extras[:3]) + "."
            spotlight_en += " Also in the round: " + "; ".join(extras_en[:3]) + "."
    else:
        spotlight_ar = "لا يوجد لاعب واحد يتقدم على بقية الأسماء بأرقام مسجّلة كافية."
        spotlight_en = "No single named player stands clear enough on the recorded numbers."

    team_bits_ar, team_bits_en = [], []
    for record in records:
        home, away = record.get("home"), record.get("away")
        line_ar = f"{_result_sentence(record, True)}."
        line_en = f"{_result_sentence(record, False)}."
        hp, ap = kpi(record, home, "possession_pct"), kpi(record, away, "possession_pct")
        hs, aws = kpi(record, home, "shots"), kpi(record, away, "shots")
        hst, ast = kpi(record, home, "shots_on_target"), kpi(record, away, "shots_on_target")
        extra_ar, extra_en = [], []
        if hp is not None and ap is not None:
            extra_ar.append(f"الاستحواذ {hp}%–{ap}%")
            extra_en.append(f"possession {hp}%–{ap}%")
        if hs is not None and aws is not None:
            bit = f"التسديدات {hs}–{aws}"
            ebit = f"shots {hs}–{aws}"
            if hst is not None and ast is not None:
                bit += f"، على المرمى {hst}–{ast}"
                ebit += f", on target {hst}–{ast}"
            extra_ar.append(bit)
            extra_en.append(ebit)
        if extra_ar:
            line_ar += " " + "، ".join(extra_ar) + "."
            line_en += " " + "; ".join(extra_en) + "."
        goals = goals_sentence(record, ar=True)
        goals_e = goals_sentence(record, ar=False)
        if goals:
            line_ar += " " + goals
            line_en += " " + goals_e
        team_bits_ar.append(line_ar)
        team_bits_en.append(line_en)
    team_ar = " ".join(team_bits_ar)
    team_en = " ".join(team_bits_en)

    coach_ar = coach.get("copy_ar") or "لا يوجد قرار مدرب واحد واضح من تسلسل التبديلات والأهداف."
    coach_en = coach.get("copy_en") or "No single coaching change stands clear on the goal timeline."

    tac_ar = "الخيط التكتيكي في الحصاد واحد: الحسم أمام المرمى يغلب السيطرة على الكرة."
    tac_en = "The tactical thread of the round is the same: finishing beat control of the ball."
    for record in records:
        home, away = record.get("home"), record.get("away")
        hf = (record.get("formations") or {}).get(home)
        af = (record.get("formations") or {}).get(away)
        if hf and af and public_ok(str(hf)) and public_ok(str(af)):
            tac_ar += f" {loc_team(home, True)} {hf} مقابل {loc_team(away, True)} {af}."
            tac_en += f" {home} in a {hf} against {away} in a {af}."
    if mismatches:
        tac_ar += " من امتلك الكرة أكثر خسر في أكثر من لقاء."
        tac_en += " The side that held more of the ball lost more than once."

    season_ar = season.get("copy_ar") or f"الأرشيف التحليلي يضم الآن {len(records)} مباريات."
    season_en = season.get("copy_en") or f"The analysis archive now holds {len(records)} matches."

    if reconstructions:
        rec = reconstructions[0]
        recon_ar = f"{rec.get('original_ar', '')} {rec.get('alternative_ar', '')} {rec.get('label_ar', '')}".strip()
        recon_en = f"{rec.get('original_en', '')} {rec.get('alternative_en', '')} {rec.get('label_en', '')}".strip()
    else:
        recon_ar = "لا توجد حالة واحدة في الحصاد تدعم إعادة بناء واضحة من تسلسل الأهداف والتبديلات."
        recon_en = "No incident in this round supports a clear reconstruction from the goal and substitution timeline."

    close_ar = (
        f"نغلق الحصاد على {results_ar()} "
        f"نجم الجولة {loc_player(standout.get('player'), True) if standout else 'بلا اسم واحد حاسم'}. "
        "إلى اللقاء."
    )
    close_en = (
        f"We close the round on {results_en()} "
        f"Standout: {standout.get('player') if standout else 'no single name'}. "
        "That's the harvest."
    )

    texts = {
        "opening": (opening_en, opening_ar),
        "main_story": (main_en, main_ar),
        "player_spotlight": (spotlight_en, spotlight_ar),
        "team_analysis": (team_en, team_ar),
        "coach_decision": (coach_en, coach_ar),
        "tactical_case": (tac_en, tac_ar),
        "season_trend": (season_en, season_ar),
        "ai_reconstruction": (recon_en, recon_ar),
        "closing": (close_en, close_ar),
    }
    sections = []
    for sid, title_en, title_ar, mins in SCRIPT_SECTIONS:
        en, ar = texts[sid]
        sections.append({
            "id": sid,
            "title": title_en,
            "title_ar": title_ar,
            "content": scrub(en),
            "content_ar": scrub(ar),
            "duration_minutes": mins,
        })
    return sections


def _coach_decision(records: List[dict]) -> dict:
    all_cards = []
    by_id = {r.get("match_id"): r for r in records}
    for record in records:
        all_cards.extend(analyze_match_substitutions(record))
    clear = pick_clear_cases(all_cards, limit=3)
    incoming = [c for c in clear if c.get("kind") == "incoming_scored"]
    chosen = incoming[0] if incoming else (clear[0] if clear else None)
    if not chosen:
        return {}
    record = by_id.get(chosen.get("match_id")) or {}
    home, away = record.get("home"), record.get("away")
    coach_name = ((record.get("coaches") or {}).get(chosen.get("team")))
    def _names(names, ar):
        mapped = [loc_player(n, ar=ar) for n in (names or [])]
        return mapped
    card = dict(chosen)
    card["incoming"] = _names(chosen.get("incoming"), True)
    card_en = dict(chosen)
    card_en["incoming"] = _names(chosen.get("incoming"), False)
    card["outgoing"] = _names(chosen.get("outgoing"), True)
    card_en["outgoing"] = _names(chosen.get("outgoing"), False)
    if card.get("incoming_goals"):
        card["incoming_goals"] = [
            dict(g, player=loc_player(g.get("player"), True)) for g in card["incoming_goals"]
        ]
        card_en["incoming_goals"] = [
            dict(g, player=loc_player(g.get("player"), False)) for g in card_en["incoming_goals"]
        ]
    copy_ar = analyst_copy(card, ar=True, home=home, away=away, loc_team=lambda t: loc_team(t, True))
    copy_en = analyst_copy(card_en, ar=False, home=home, away=away, loc_team=lambda t: loc_team(t, False))
    if coach_name:
        copy_ar = f"قرار {loc_coach(coach_name, True)}. " + copy_ar
        copy_en = f"{coach_name}'s change. " + copy_en
    return {
        "match_id": chosen.get("match_id"),
        "team": chosen.get("team"),
        "coach": coach_name,
        "minute": chosen.get("minute"),
        "incoming": chosen.get("incoming"),
        "outgoing": chosen.get("outgoing"),
        "kind": chosen.get("kind"),
        "copy_ar": scrub(copy_ar),
        "copy_en": scrub(copy_en),
        "card": chosen,
    }


def _season_note(records: List[dict], mismatches: List[dict]) -> dict:
    n = len(records)
    if ar_copy := True:
        pass
    copy_ar = f"الأرشيف صار {n} مباريات محللة."
    copy_en = f"The archive now holds {n} analysed matches."
    if mismatches:
        names_ar = "، ".join(loc_team(r["possessor"], True) for r in mismatches)
        names_en = ", ".join(r["possessor"] for r in mismatches)
        copy_ar += f" الخيط المتكرر: {names_ar} امتلكوا الكرة أكثر وخرجوا بلا فوز."
        copy_en += f" Recurring thread: {names_en} had more of the ball and still left without the win."
    winners = [r.get("winner") for r in records if r.get("winner")]
    if winners:
        copy_ar += " النتائج مسجّلة كما انتهت، من غير جدول موحّد لهذه المباريات."
        copy_en += " These are recorded results, not a single shared league table."
    return {"match_count": n, "copy_ar": scrub(copy_ar), "copy_en": scrub(copy_en), "status": "ok" if n >= 2 else "insufficient"}


def build_weekly_package(reports: List[dict], *, source_paths: Optional[List[str]] = None) -> dict:
    records = []
    for i, report in enumerate(reports):
        path = source_paths[i] if source_paths and i < len(source_paths) else None
        records.append(compact_match(report, source_path=path))
    records.sort(key=lambda r: r.get("date") or "")
    standout = standout_from_records(records)
    mismatches = possession_losers(records)
    reconstructions = []
    for record in records:
        card = reconstruct_from_record(record)
        if card:
            reconstructions.append(card)
    coach = _coach_decision(records)
    season = _season_note(records, mismatches)
    harvest = {
        "results": [
            {
                "match_id": r.get("match_id"),
                "home": r.get("home"),
                "away": r.get("away"),
                "home_ar": loc_team(r.get("home"), True),
                "away_ar": loc_team(r.get("away"), True),
                "score": score_line(r),
                "halftime": ht_line(r),
                "winner": r.get("winner"),
                "winner_ar": loc_team(r.get("winner"), True) if r.get("winner") else None,
                "competition": r.get("competition"),
                "competition_ar": loc_comp(r.get("competition"), True),
                "stage": r.get("stage"),
                "stage_ar": loc_stage(r.get("stage"), True),
                "date": r.get("date"),
                "venue": r.get("venue"),
                "setting": setting(r, False),
                "setting_ar": setting(r, True),
                "goals": r.get("goals") or [],
                "goals_sentence": goals_sentence(r, False),
                "goals_sentence_ar": goals_sentence(r, True),
            }
            for r in records
        ],
        "standout_player": standout,
        "coach_decision": coach,
        "season_note": season,
        "possession_mismatches": mismatches,
        "reconstructions": reconstructions,
    }
    sections = build_sections(records, harvest)
    stories = []
    for r in records:
        stories.append({
            "story_type": "round_result",
            "headline": _result_sentence(r, False),
            "headline_ar": _result_sentence(r, True),
            "why_it_matters": "The result is the first fact of the round.",
            "why_it_matters_ar": "النتيجة هي الحقيقة الأولى في حصاد الجولة.",
            "key_stat": score_line(r),
            "visual_recommendation": "Scoreboard card",
        })
    if standout:
        stories.append({
            "story_type": "player_of_the_week",
            "headline": _player_line(standout, False),
            "headline_ar": _player_line(standout, True),
            "why_it_matters": "The named standout carries the round.",
            "why_it_matters_ar": "الاسم الأبرز يحمل الحصاد.",
            "key_stat": standout.get("player"),
            "visual_recommendation": "Player card",
        })
    if coach:
        stories.append({
            "story_type": "best_substitution",
            "headline": coach.get("copy_en"),
            "headline_ar": coach.get("copy_ar"),
            "why_it_matters": "The clearest change on the timeline.",
            "why_it_matters_ar": "أوضح تغيير على خط الزمن.",
            "key_stat": f"{coach.get('minute')}'",
            "visual_recommendation": "Substitution impact card",
        })
    if season.get("status") == "ok":
        stories.append({
            "story_type": "season_trend",
            "headline": season.get("copy_en"),
            "headline_ar": season.get("copy_ar"),
            "why_it_matters": "The archive now has more than one match.",
            "why_it_matters_ar": "الأرشيف لم يعد مباراة واحدة.",
            "key_stat": str(season.get("match_count")),
            "visual_recommendation": "Season strip",
        })
    gist_ar = (
        results := " ".join(_result_sentence(r, True) + "." for r in records)
    )
    gist_ar = (
        f"{results} "
        f"نجم الجولة: {loc_player(standout.get('player'), True) if standout else '—'}. "
        f"قرار المدرب: {coach.get('copy_ar') if coach else '—' } "
        f"قراءة الموسم: {season.get('copy_ar')}"
    )
    gist_en = (
        " ".join(_result_sentence(r, False) + "." for r in records)
        + f" Standout: {standout.get('player') if standout else '—'}. "
        + f"Coach: {coach.get('copy_en') if coach else '—'}. "
        + f"Season: {season.get('copy_en')}"
    )
    exec_ar = opening = next(s["content_ar"] for s in sections if s["id"] == "opening")
    exec_en = next(s["content"] for s in sections if s["id"] == "opening")
    return {
        "schema_version": "1.0",
        "report_type": "weekly_round_harvest",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "round": {
            "id": "analytical-round-" + datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "label_ar": "حصاد الجولة",
            "label_en": "Weekly round harvest",
            "match_count": len(records),
            "note_ar": f"{len(records)} مباريات محفوظة في الأرشيف التحليلي. ليست جدولاً لدوري واحد.",
            "note_en": f"{len(records)} persisted analysed matches. Not a single shared league table.",
        },
        "matches": harvest["results"],
        "harvest": {
            "standout_player": standout,
            "coach_decision": {k: v for k, v in coach.items() if k != "card"} if coach else {},
            "season_note": season,
            "possession_mismatches": mismatches,
            "gist_ar": scrub(gist_ar),
            "gist_en": scrub(gist_en),
        },
        "substitution_impacts": [
            card for r in records for card in analyze_match_substitutions(r)
        ],
        "reconstructions": reconstructions,
        "season": {
            "total_matches_analyzed": len(records),
            "status": "ok" if len(records) >= 2 else "insufficient_data",
            "message": season.get("copy_en"),
            "message_ar": season.get("copy_ar"),
        },
        "stories": stories,
        "script": {
            "sections": sections,
            "total_duration_estimate_minutes": round(sum(s["duration_minutes"] for s in sections), 1),
        },
        "executive_summary": exec_en,
        "executive_summary_ar": exec_ar,
        "final_analyst_verdict": next(s["content"] for s in sections if s["id"] == "tactical_case"),
        "final_analyst_verdict_ar": next(s["content_ar"] for s in sections if s["id"] == "tactical_case"),
        "localized": {
            "ar": {
                "title": "حصاد الجولة",
                "executive_summary": exec_ar,
                "final_analyst_verdict": next(s["content_ar"] for s in sections if s["id"] == "tactical_case"),
                "gist": scrub(gist_ar),
            }
        },
        "presenter": {
            "virtual_presenter": "not_built",
            "virtual_presenter_note": "No virtual presenter character was generated.",
            "voice_audio": "not_built",
            "final_broadcast_video": "not_built",
        },
        "records": records,
    }
