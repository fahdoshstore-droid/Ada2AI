"""Football-analyst match-report copy. No fixture-specific defaults."""
from __future__ import annotations

import re

AR_TEAM_NAMES = {
    "Bahrain": "البحرين",
    "Saudi Arabia": "السعودية",
    "Manchester City": "مانشستر سيتي",
    "Man City": "مانشستر سيتي",
    "Liverpool": "ليفربول",
    "Al Hilal": "الهلال",
    "Al Muharraq": "المحرق",
    "Al Muharraq SC": "المحرق",
    "Muharraq": "المحرق",
    "Muharraq SC": "المحرق",
    "Al-Muharraq": "المحرق",
    "Al Riffa": "الرفاع",
    "Al Riffa SC": "الرفاع",
    "Riffa": "الرفاع",
    "Riffa Club": "الرفاع",
    "Al-Riffa": "الرفاع",
    "Al Ahli": "الأهلي",
    "Al Ahli SC": "الأهلي",
    "Al-Ahli": "الأهلي",
    "Al Ahli Manama": "الأهلي",
    "Al-Ahli Manama": "الأهلي",
    "Al Ahli Club": "الأهلي",
}
AR_COACH_NAMES = {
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
    "Isa Al-Saadoun": "عيسى السعدون",
    "Essa Al Saadoun": "عيسى السعدون",
    "Essa Saadoun": "عيسى السعدون",
    "Jorvan Vieira": "جورفان فييرا",
    "Dragan Talajić": "دراغان تالاييتش",
}
AR_PLAYER_NAMES = {
    "Hashim Sayed Isa": "هاشم سيد عيسى",
    "Vitinho": "فيتينهو",
    "Abdulwahab Al Malood": "عبدالوهاب الملود",
    "Juninho Piauiense": "جونيور بياوينسي",
    "Soufiane Mahrouk": "سفيان محروق",
    "Mohamed Hardan": "محمد حردان",
    "Elliot Simões": "إليوت سيمويش",
    "Elliot Simoes": "إليوت سيمويش",
    "Samy Frioui": "سامي فريوي",
    "Hasan Al Karrani": "حسن الكراني",
    "Lazar Đorđević": "لازار جورجيفيتش",
    "Abdoul Karim Diarra": "عبدول كريم ديارا",
    "Abdulla Al Khalasi": "عبدالله الخلاصي",
    "Ali Haram": "علي حرام",
    "Dejan Georgijević": "ديان جورجييفيتش",
    "Ali Hasan": "علي حسن",
    "Gabryel": "غابرييل",
    "Husain Al Eker": "حسين العكر",
    "Jasim Al Shaikh": "جاسم الشيخ",
    "Erling Haaland": "إيرلينغ هالاند",
    "Antoine Semenyo": "أنطوان سيمينيو",
    "James Trafford": "جيمس ترافورد",
    "Nico O'Reilly": "نيكو أوريلي",
    "Phil Foden": "فيل فودين",
    "Omar Marmoush": "عمر مرموش",
    "Rodri": "رودري",
    "Bernardo Silva": "برناردو سيلفا",
    "Jérémy Doku": "جيريمي دوكو",
    "Savinho": "سافينهو",
    "Rayan Cherki": "ريان شيركي",
    "Tijjani Reijnders": "تيجاني رايندرز",
    "Nico González": "نيكو غونزاليس",
    "Matheus Nunes": "ماتيو نونيس",
    "Marc Guéhi": "مارك غيهي",
    "Abdukodir Khusanov": "عبدالقادر خوسانوف",
    "Mohamed Salah": "محمد صلاح",
    "Virgil van Dijk": "فيرجيل فان دايك",
    "Hugo Ekitiké": "هوغو إكيتيكي",
    "Dominik Szoboszlai": "دومينيك سوبوسلاي",
    "Florian Wirtz": "فلوريان فيرتز",
    "Alexis Mac Allister": "أليكس ماك أليستر",
    "Ryan Gravenberch": "رايان غرافنبرش",
    "Cody Gakpo": "كودي غاكبو",
    "Ibrahima Konaté": "إبراهيم كوناتي",
    "Joseph Gomez": "جوزيف غوميز",
    "Jeremie Frimpong": "جيريمي فريمبونغ",
    "Curtis Jones": "كيرتس جونز",
    "Milos Kerkez": "ميلوش كيركيز",
    "Federico Chiesa": "فيديريكو كييسا",
    "Giorgi Mamardashvili": "غيورغي مامارداشفيلي",
    "Rio Ngumoha": "ريو نغوموها",
    "Musab Al-Juwayr": "مصعب الجوير",
    "Abdulrahman Al-Obood": "عبدالرحمن العبود",
    "Ali Majrashi": "علي مجرشي",
    "Salem Al-Dawsari": "سالم الدوسري",
    "Nawaf Alaqidi": "نواف العقيدي",
    "Mohamed Kanno": "محمد كنو",
    "Faisel Al-Ghamdi": "فيصل الغامدي",
    "Nasser Al Dawsari": "ناصر الدوسري",
    "Firas Al-Buraikan": "فراس البريكان",
    "Hassan Al Tambakti": "حسن تمبكتي",
    "Hasan Kadesh": "حسن كادش",
    "Ayman Ahmed": "أيمن أحمد",
    "Ziyad Aljohani": "زياد الجهني",
    "Marwan Al-Sahafi": "مروان الصحفي",
    "Nawaf Al-Boushail": "نواف البوشل",
    "Saud Abdulhamid": "سعود عبدالحميد",
    "Waleed Al Hayam": "وليد الحيام",
    "Mohamed Marhoon": "محمد مرهون",
    "Kamil Al-Aswad": "كاميل الأسود",
    "Sayed Saeed": "سيد سعيد",
    "Ebrahim Lutfalla": "إبراهيم لطف الله",
    "Hamad Al-Shamsan": "حمد الشمسان",
    "Mahdi Abduljabbar Hasan": "مهدي عبدالجبار",
    "Mahdi Al Humaidan": "مهدي الحميدان",
    "Ahmed Al Sherooqi": "أحمد الشروقي",
    "Ibrahim Al-Khatal": "إبراهيم الخاتل",
    "Amine Benaddi": "أمين بنعدي",
    "Abdulla El Khalassy": "عبدالله الخلاصي",
    "Husain Abdulaziz": "حسين عبدالعزيز",
    "Vincent Emmanuel": "فنسنت إيمانويل",
}
AR_COMPETITIONS = {
    "FA Cup": "كأس الاتحاد الإنجليزي",
    "Emirates FA Cup": "كأس الاتحاد الإنجليزي",
    "AFC Asian Qualifiers Road to 26": "تصفيات آسيا",
    "His Majesty the King's Football Cup 2025/2026": "كأس جلالة الملك",
    "King's Cup": "كأس الملك",
    "Bahrain King's Cup": "كأس ملك البحرين",
    "Nasser bin Hamad Premier League 2026/2027": "دوري ناصر بن حمد الممتاز",
    "Nasser bin Hamad Premier League": "دوري ناصر بن حمد الممتاز",
    "Bahrain Premier League": "الدوري البحريني الممتاز",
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

HIDDEN_META = (
    "youtube", "fotmob", "transfermarkt", "opta", "wyscout", "supabase",
    "http://", "https://", "youtu.be",
)


def arabic_team(name):
    if not name:
        return ""
    return AR_TEAM_NAMES.get(name, name)


def _latin_from_ar(name, table):
    """If a source stored an Arabic-script person name, map it back to Latin."""
    if not name:
        return ""
    raw = str(name)
    if not any("\u0600" <= ch <= "\u06ff" for ch in raw):
        return raw
    inv = {v: k for k, v in table.items()}
    return inv.get(raw, raw)


def arabic_coach(name):
    """Reader-facing coach name: Arabic for Arabic reports, Latin otherwise."""
    if not name:
        return ""
    raw = str(name)
    if not any("\u0600" <= ch <= "\u06ff" for ch in raw):
        return AR_COACH_NAMES.get(raw, raw)
    return _latin_from_ar(raw, AR_COACH_NAMES)


def arabic_player(name, ar=False):
    """Reader-facing player name: always Latin (never Arabic-script).

    Arabic PDFs isolate these as LTR tokens so names and minutes (27', 61')
    stay intact instead of RTL-garbling (Simões, Haaland stuck to minutes).
    """
    if not name:
        return ""
    raw = str(name)
    own = "(OG)" in raw or "own goal" in raw.lower()
    base = raw.replace(" (OG)", "").replace("(OG)", "").strip()
    base = _latin_from_ar(base, AR_PLAYER_NAMES)
    if own:
        return f"{base} (هدف عكسي)" if ar else f"{base} (own goal)"
    return base


def is_missing(value):
    if value is None or value == "":
        return True
    if isinstance(value, (dict, list)):
        return not value
    text = str(value).strip()
    if text in {"—", "-", "None", "n/a", "N/A", "غير متاح"}:
        return True
    upper = text.upper()
    if text.startswith("N/A") or "UNAVAILABLE" in upper:
        return True
    lower = text.lower()
    if "provider data unavailable" in lower:
        return True
    if "not available from validated" in lower:
        return True
    if "lineup unavailable" in lower:
        return True
    return False


def flatten_goals(goals):
    rows = []
    for period in ("first_half", "second_half", "extra_time"):
        for goal in goals.get(period, []) if isinstance(goals.get(period), list) else []:
            if isinstance(goal, dict):
                row = dict(goal)
                row.setdefault("period", period)
                rows.append(row)
    return rows


def minute_label(value):
    if value is None or value == "":
        return None
    text = str(value)
    return text if text.endswith("'") else text + "'"


def score_token(home_n, away_n):
    if isinstance(home_n, int) and isinstance(away_n, int):
        return f"{home_n}–{away_n}"
    return None


def score_from(obj):
    if isinstance(obj, dict):
        return score_token(obj.get("home"), obj.get("away"))
    if obj is None:
        return None
    text = str(obj)
    nums = [int(x) for x in re.findall(r"\d+", text)[:2]]
    if len(nums) == 2:
        return f"{nums[0]}–{nums[1]}"
    return None


def score_ints(final):
    if not isinstance(final, dict):
        return None, None
    home, away = final.get("home"), final.get("away")
    if isinstance(home, int) and isinstance(away, int):
        return home, away
    return None, None


def winner_loser(final, home, away):
    h, a = score_ints(final)
    if h is None:
        return None, None
    if h > a:
        return home, away
    if a > h:
        return away, home
    return None, None


def result_label(team, winner, home_score, away_score):
    if isinstance(home_score, int) and isinstance(away_score, int) and home_score == away_score:
        return "DRAW"
    if winner == team:
        return "WIN"
    if winner is not None:
        return "LOSS"
    return "N/A — score structure unavailable"


def num(value, default=None):
    return default if value is None or value == "" else value


def team_stat(stats, team, field):
    if not isinstance(stats, dict):
        return None
    row = stats.get(team)
    if not isinstance(row, dict):
        return None
    value = row.get(field)
    return None if is_missing(value) else value


def localize_meta(value, table):
    if not value or is_missing(value):
        return None
    text = str(value)
    lower = text.lower()
    if any(token in lower for token in HIDDEN_META):
        return None
    return table.get(text, text)


def setting_bits(match, ar=False):
    if not isinstance(match, dict):
        return []
    bits = []
    mapping = (
        ("competition", AR_COMPETITIONS if ar else {}),
        ("stage", AR_STAGES if ar else {}),
        ("date", {}),
        ("venue", AR_VENUES if ar else {}),
    )
    for key, table in mapping:
        value = localize_meta(match.get(key), table)
        if value:
            bits.append(value)
    return bits


def setting_line(match, ar=False):
    bits = setting_bits(match, ar=ar)
    return " · ".join(bits) if bits else ""


def format_sub(row, ar=False):
    if not isinstance(row, dict):
        return None
    minute = minute_label(row.get("minute"))
    players = row.get("players") if isinstance(row.get("players"), list) else []
    incoming, outgoing = [], []
    for player in players:
        if not isinstance(player, dict) or not player.get("name"):
            continue
        if player.get("direction") == "in":
            incoming.append(player["name"])
        elif player.get("direction") == "out":
            outgoing.append(player["name"])
    if row.get("player_in"):
        incoming.append(row["player_in"])
    if row.get("player_out"):
        outgoing.append(row["player_out"])
    incoming = [arabic_player(n, ar=ar) for n in list(dict.fromkeys(incoming))]
    outgoing = [arabic_player(n, ar=ar) for n in list(dict.fromkeys(outgoing))]
    if incoming and outgoing:
        on = " و".join(incoming) if ar else " & ".join(incoming)
        off = " و".join(outgoing) if ar else " & ".join(outgoing)
        action = f"دخول {on} بدلاً من {off}" if ar else f"{on} on for {off}"
        return f"{minute} {action}" if minute else action
    if incoming:
        names = " و".join(incoming) if ar else " & ".join(incoming)
        action = f"دخول {names}" if ar else f"{names} on"
        return f"{minute} {action}" if minute else action
    if outgoing:
        names = " و".join(outgoing) if ar else " & ".join(outgoing)
        action = f"خروج {names}" if ar else f"{names} off"
        return f"{minute} {action}" if minute else action
    return minute


def format_subs(rows, ar=False):
    if not isinstance(rows, list):
        return []
    return [text for text in (format_sub(row, ar=ar) for row in rows) if text]


def goal_bits(goals, ar=False):
    parts = []
    for goal in flatten_goals(goals):
        player = arabic_player(goal.get("player"), ar=ar)
        minute = minute_label(goal.get("minute"))
        team = arabic_team(goal.get("team")) if ar else goal.get("team")
        if not player:
            continue
        bit = player
        if minute:
            bit = f"{player} {minute}"
        if team:
            bit = f"{bit} ({team})"
        parts.append(bit)
    return parts


def goals_sentence(goals, ar=False):
    parts = goal_bits(goals, ar=ar)
    if not parts:
        return ""
    if ar:
        return "الأهداف: " + "؛ ".join(parts) + "."
    return "Goals: " + "; ".join(parts) + "."


def period_goals_sentence(goals, period, ar=False):
    rows = goals.get(period, []) if isinstance(goals.get(period), list) else []
    parts = []
    for goal in rows:
        if not isinstance(goal, dict) or not goal.get("player"):
            continue
        player = arabic_player(goal.get("player"), ar=ar)
        minute = minute_label(goal.get("minute"))
        team = arabic_team(goal.get("team")) if ar else goal.get("team")
        bit = player
        if minute:
            bit = f"{player} {minute}"
        if team:
            bit = f"{bit} ({team})"
        parts.append(bit)
    return parts


def half_copy(goals, period, home, away):
    parts = period_goals_sentence(goals, period, ar=False)
    if period == "first_half":
        if not parts:
            return "The first half finished goalless."
        return "First-half goals: " + "; ".join(parts) + "."
    if period == "second_half":
        if not parts:
            return "No further goals after the interval."
        return "Second-half goals: " + "; ".join(parts) + "."
    if not parts:
        return ""
    return "Extra-time goals: " + "; ".join(parts) + "."


def half_copy_ar(goals, period):
    parts = period_goals_sentence(goals, period, ar=True)
    if period == "first_half":
        if not parts:
            return "انتهى الشوط الأول دون أهداف."
        return "أهداف الشوط الأول: " + "؛ ".join(parts) + "."
    if period == "second_half":
        if not parts:
            return "لم تُسجل أهداف بعد الاستراحة."
        return "أهداف الشوط الثاني: " + "؛ ".join(parts) + "."
    if not parts:
        return ""
    return "أهداف الوقت الإضافي: " + "؛ ".join(parts) + "."


def half_comparison_text(home, away, halftime, final, goals, ar=False):
    ht = score_from(halftime)
    ft = score_from(final)
    home_l = arabic_team(home) if ar else home
    away_l = arabic_team(away) if ar else away
    first = period_goals_sentence(goals, "first_half", ar=ar)
    second = period_goals_sentence(goals, "second_half", ar=ar)
    bits = []
    if ar:
        if ht:
            bits.append(f"عند الاستراحة كانت النتيجة {home_l} {ht} {away_l}.")
        if first:
            bits.append("قبل الاستراحة: " + "؛ ".join(first) + ".")
        if second:
            bits.append("بعد العودة: " + "؛ ".join(second) + ".")
        elif ht and ft and ht == ft:
            bits.append("ثبتت النتيجة بعد الاستراحة.")
        if ft and ht and ft != ht:
            bits.append(f"انتهت المباراة {home_l} {ft} {away_l}.")
        elif ft and not ht:
            bits.append(f"انتهت المباراة {home_l} {ft} {away_l}.")
    else:
        if ht:
            bits.append(f"At half-time it was {home} {ht} {away}.")
        if first:
            bits.append("Before the break: " + "; ".join(first) + ".")
        if second:
            bits.append("After the restart: " + "; ".join(second) + ".")
        elif ht and ft and ht == ft:
            bits.append("The score did not change after the interval.")
        if ft and ht and ft != ht:
            bits.append(f"Full time: {home} {ft} {away}.")
        elif ft and not ht:
            bits.append(f"Full time: {home} {ft} {away}.")
    return " ".join(bits)


def passing_text(row, ar=False):
    if not isinstance(row, dict) or is_missing(row.get("passes")) or is_missing(row.get("accurate_passes")):
        return None
    accurate = str(row["accurate_passes"])
    match = re.match(r"(\d+)\s*\((\d+)%\)", accurate)
    if ar:
        if match:
            return f"{row['passes']} تمريرة، منها {match.group(1)} دقيقة بنسبة دقة {match.group(2)}%."
        return f"{row['passes']} تمريرة، منها {accurate}."
    if match:
        return f"{row['passes']} passes, {match.group(1)} accurate ({match.group(2)}%)"
    return f"{row['passes']} passes, {accurate} accurate"


def spotlight_lines(players, ar=False, limit=6):
    rows = [p for p in players if isinstance(p, dict) and p.get("player")]
    rows = sorted(
        rows,
        key=lambda p: (p.get("rating_title") is not None, p.get("rating_title") or 0, p.get("goals") or 0),
        reverse=True,
    )
    lines = []
    for player in rows[:limit]:
        name = arabic_player(player.get("player"), ar=ar)
        team = arabic_team(player.get("team")) if ar else player.get("team")
        extras = []
        rating = player.get("rating_title")
        if not is_missing(rating):
            extras.append(str(rating) if not ar else f"تقييم {rating}")
            if not ar:
                extras[-1] = f"rating {rating}"
        goals = player.get("goals")
        if isinstance(goals, int) and goals:
            extras.append(f"{goals} {'أهداف' if ar and goals != 1 else 'هدف' if ar else 'goal' if goals == 1 else 'goals'}")
        assists = player.get("assists")
        if isinstance(assists, int) and assists:
            extras.append(f"{assists} {'تمريرة حاسمة' if ar else 'assist' if assists == 1 else 'assists'}")
        saves = player.get("saves")
        if isinstance(saves, int) and saves:
            extras.append(f"{saves} {'تصديات' if ar else 'saves'}")
        minutes = player.get("minutes_played")
        if not is_missing(minutes):
            extras.append(f"{minutes}'")
        label = f"{name} ({team})" if team else name
        lines.append(f"{label} — {', '.join(extras)}" if extras else label)
    return lines


def decided_text(home, away, winner, stats, score_value, ar=False):
    home_l = arabic_team(home) if ar else home
    away_l = arabic_team(away) if ar else away
    win_l = arabic_team(winner) if ar and winner else winner
    home_shots = team_stat(stats, home, "shots")
    away_shots = team_stat(stats, away, "shots")
    home_sot = team_stat(stats, home, "shots_on_target")
    away_sot = team_stat(stats, away, "shots_on_target")
    home_pos = team_stat(stats, home, "possession_pct")
    away_pos = team_stat(stats, away, "possession_pct")
    home_box = team_stat(stats, home, "touches_opposition_box")
    away_box = team_stat(stats, away, "touches_opposition_box")
    bits = []
    if ar:
        if win_l:
            bits.append(f"حسمت {win_l} المباراة بنتيجة {score_value}.")
        if home_shots is not None and away_shots is not None:
            bits.append(f"التسديدات {home_l} {home_shots} مقابل {away_shots} لـ{away_l}.")
        if home_sot is not None and away_sot is not None:
            bits.append(f"على المرمى {home_sot}–{away_sot}.")
        if home_pos is not None and away_pos is not None:
            bits.append(f"الاستحواذ {home_pos}% مقابل {away_pos}%.")
        if home_box is not None and away_box is not None:
            bits.append(f"لمسات صندوق الخصم {home_box}–{away_box}.")
        if win_l and home_sot is not None and away_sot is not None:
            bits.append("الفارق جاء من الحسم أمام المرمى أكثر مما جاء من كثرة الفرص.")
    else:
        if win_l:
            bits.append(f"{win_l} took the match {score_value}.")
        if home_shots is not None and away_shots is not None:
            bits.append(f"Shots: {home} {home_shots}–{away_shots} {away}.")
        if home_sot is not None and away_sot is not None:
            bits.append(f"On target: {home_sot}–{away_sot}.")
        if home_pos is not None and away_pos is not None:
            bits.append(f"Possession: {home_pos}%–{away_pos}%.")
        if home_box is not None and away_box is not None:
            bits.append(f"Touches in the opposition box: {home_box}–{away_box}.")
        if win_l and home_sot is not None and away_sot is not None:
            bits.append("The tie was decided by finishing, not by the volume of chances.")
    return " ".join(bits)


def tactical_text(home, away, winner, stats, formations, ar=False):
    home_l = arabic_team(home) if ar else home
    away_l = arabic_team(away) if ar else away
    home_form = None if not isinstance(formations, dict) or is_missing(formations.get(home)) else formations.get(home)
    away_form = None if not isinstance(formations, dict) or is_missing(formations.get(away)) else formations.get(away)
    bits = []
    if ar:
        if home_form:
            bits.append(f"لعب {home_l} بتشكيل {home_form}.")
        if away_form:
            bits.append(f"لعب {away_l} بتشكيل {away_form}.")
    else:
        if home_form:
            bits.append(f"{home} lined up in a {home_form}.")
        if away_form:
            bits.append(f"{away} lined up in a {away_form}.")
    more = []
    home_sot = team_stat(stats, home, "shots_on_target")
    away_sot = team_stat(stats, away, "shots_on_target")
    home_pos = team_stat(stats, home, "possession_pct")
    away_pos = team_stat(stats, away, "possession_pct")
    if winner and home_sot is not None and away_sot is not None:
        win_l = arabic_team(winner) if ar else winner
        if ar:
            more.append(f"كانت {win_l} أكثر حسمًا أمام المرمى.")
        else:
            more.append(f"{win_l} were more clinical in front of goal.")
    if home_pos is not None and away_pos is not None and winner:
        possessor = home if home_pos >= away_pos else away
        if possessor != winner:
            if ar:
                more.append(f"الاستحواذ كان لصالح {arabic_team(possessor)} دون أن يترجم إلى نتيجة.")
            else:
                more.append(f"{possessor} had more of the ball without turning it into the result.")
    return " ".join(bits + more)


def unit_lines(team, stats, ar=False):
    row = stats.get(team) if isinstance(stats, dict) else None
    if not isinstance(row, dict):
        return []
    shots = None if is_missing(row.get("shots")) else row.get("shots")
    sot = None if is_missing(row.get("shots_on_target")) else row.get("shots_on_target")
    box = None if is_missing(row.get("touches_opposition_box")) else row.get("touches_opposition_box")
    tackles = None if is_missing(row.get("tackles")) else row.get("tackles")
    intercepts = None if is_missing(row.get("interceptions")) else row.get("interceptions")
    clearances = None if is_missing(row.get("clearances")) else row.get("clearances")
    saves = None if is_missing(row.get("saves")) else row.get("saves")
    poss = None if is_missing(row.get("possession_pct")) else row.get("possession_pct")
    passes = passing_text(row, ar=ar)
    lines = []
    attack = []
    if shots is not None:
        attack.append(f"{shots} {'تسديدات' if ar else 'shots'}")
    if sot is not None:
        attack.append(f"{sot} {'على المرمى' if ar else 'on target'}")
    if box is not None:
        attack.append(f"{box} {'لمسة في صندوق الخصم' if ar else 'touches in the opposition box'}")
    if attack:
        lines.append(("الهجوم" if ar else "Attack") + ": " + "، ".join(attack) if ar else "Attack: " + ", ".join(attack))
    mid = []
    if poss is not None:
        mid.append(f"{poss}% {'استحواذ' if ar else 'possession'}")
    if passes:
        mid.append(passes.rstrip("."))
    if mid:
        lines.append(("الوسط" if ar else "Midfield") + ": " + "، ".join(mid) if ar else "Midfield: " + ", ".join(mid))
    defense = []
    if tackles is not None:
        defense.append(f"{tackles} {'تدخلات' if ar else 'tackles'}")
    if intercepts is not None:
        defense.append(f"{intercepts} {'قطوعات' if ar else 'interceptions'}")
    if clearances is not None:
        defense.append(f"{clearances} {'تشتيت' if ar else 'clearances'}")
    if saves is not None:
        defense.append(f"{saves} {'تصديات' if ar else 'saves'}")
    if defense:
        lines.append(("الدفاع" if ar else "Defense") + ": " + "، ".join(defense) if ar else "Defense: " + ", ".join(defense))
    return lines


def sub_summary_text(substitutions, home, away, ar=False):
    if not isinstance(substitutions, dict):
        return ""
    bits = []
    for team in (home, away):
        labels = format_subs(substitutions.get(team), ar=ar)
        if not labels:
            minutes = []
            for row in substitutions.get(team) or []:
                if isinstance(row, dict) and row.get("minute") is not None:
                    minutes.append(minute_label(row.get("minute")))
            labels = [m for m in minutes if m]
        if not labels:
            continue
        name = arabic_team(team) if ar else team
        bits.append(f"{name}: " + ("؛ " if ar else "; ").join(labels))
    return (" ".join(bits) if ar else " ".join(bits))


def build_stories(home, away, score_value, goals, stats, provenance, players, artifact, halftime_display, winner, match=None, formations=None, final=None, halftime=None):
    all_goals = flatten_goals(goals)
    ht = score_from(halftime) or score_from(halftime_display)
    home_pos = team_stat(stats, home, "possession_pct")
    away_pos = team_stat(stats, away, "possession_pct")
    home_shots = team_stat(stats, home, "shots")
    away_shots = team_stat(stats, away, "shots")
    home_sot = team_stat(stats, home, "shots_on_target")
    away_sot = team_stat(stats, away, "shots_on_target")
    stories = []
    if winner:
        stories.append({
            "headline": f"{winner} {score_value} {home if winner == away else away}",
            "headline_ar": f"{arabic_team(winner)} {score_value} على {arabic_team(home if winner == away else away)}",
            "why_it_matters": "The result is the first fact of the match.",
            "why_it_matters_ar": "النتيجة هي الحقيقة الأولى في قراءة المباراة.",
            "evidence": {"score": score_value, "goals": all_goals},
            "key_stat": score_value,
            "visual_recommendation": "Score graphic",
            "provenance": provenance,
        })
    else:
        stories.append({
            "headline": f"{home} vs {away} finished {score_value}",
            "headline_ar": f"انتهت مباراة {arabic_team(home)} ضد {arabic_team(away)} بنتيجة {score_value}",
            "why_it_matters": "The result is the first fact of the match.",
            "why_it_matters_ar": "النتيجة هي الحقيقة الأولى في قراءة المباراة.",
            "evidence": {"score": score_value, "goals": all_goals},
            "key_stat": score_value,
            "visual_recommendation": "Score graphic",
            "provenance": provenance,
        })
    goal_list = goal_bits(goals, ar=False)
    if goal_list:
        stories.append({
            "headline": "Goals: " + "; ".join(goal_list),
            "headline_ar": "الأهداف: " + "؛ ".join(goal_bits(goals, ar=True)),
            "why_it_matters": "The timing of the goals tells you when the match was won.",
            "why_it_matters_ar": "توقيت الأهداف يوضح متى حُسمت المباراة.",
            "evidence": goals,
            "key_stat": ", ".join(minute_label(g.get("minute")) for g in all_goals if minute_label(g.get("minute"))),
            "visual_recommendation": "Goal timeline",
            "provenance": provenance,
        })
    if ht:
        stories.append({
            "headline": f"Half-time {ht}",
            "headline_ar": f"نتيجة الشوط الأول {ht}",
            "why_it_matters": "The interval score is the baseline for the second half.",
            "why_it_matters_ar": "نتيجة الاستراحة هي قاعدة قراءة الشوط الثاني.",
            "evidence": {"halftime": ht, "first_half_goals": goals.get("first_half", [])},
            "key_stat": ht,
            "visual_recommendation": "Half-time score card",
            "provenance": provenance,
        })
    if home_shots is not None and away_shots is not None:
        key = f"Shots {home_shots}–{away_shots}"
        if home_sot is not None and away_sot is not None:
            key += f"; on target {home_sot}–{away_sot}"
        if home_pos is not None and away_pos is not None:
            key += f"; possession {home_pos}%–{away_pos}%"
        stories.append({
            "headline": key,
            "headline_ar": key.replace("Shots", "التسديدات").replace("on target", "على المرمى").replace("possession", "الاستحواذ"),
            "why_it_matters": "Shot quality and possession show how each side played, not only who scored.",
            "why_it_matters_ar": "التسديدات والاستحواذ يوضحان أسلوب أداء كل فريق، لا النتيجة فقط.",
            "evidence": {team: {"shots": team_stat(stats, team, "shots"), "shots_on_target": team_stat(stats, team, "shots_on_target"), "possession": team_stat(stats, team, "possession_pct")} for team in (home, away)},
            "key_stat": key,
            "visual_recommendation": "Possession and shot comparison",
            "provenance": provenance,
        })
    names = spotlight_lines(players, ar=False, limit=3)
    names_ar = spotlight_lines(players, ar=True, limit=3)
    if names:
        stories.append({
            "headline": "Key players: " + "; ".join(names),
            "headline_ar": "أبرز اللاعبين: " + "؛ ".join(names_ar),
            "why_it_matters": "The standout names explain who carried the match.",
            "why_it_matters_ar": "الأسماء البارزة تشرح من حمل المباراة.",
            "evidence": {"players": names},
            "key_stat": names[0],
            "visual_recommendation": "Player cards",
            "provenance": provenance,
        })
    return stories


def build_scripts(home, away, score_value, goals, stats, coaches, substitutions, players, provenance, winner, halftime_display, substitution_summary, stat_fn, match=None, formations=None, final=None, halftime=None):
    all_goals = flatten_goals(goals)
    ht = score_from(halftime) or score_from(halftime_display)
    home_l, away_l = home, away
    ar_home, ar_away = arabic_team(home), arabic_team(away)
    win_l = winner or ""
    ar_winner = arabic_team(winner) if winner else ""
    setting = setting_line(match, ar=False)
    setting_ar = setting_line(match, ar=True)
    home_pos = stat_fn(stats, home, "possession_pct", default=None)
    away_pos = stat_fn(stats, away, "possession_pct", default=None)
    home_shots = stat_fn(stats, home, "shots", default=None)
    away_shots = stat_fn(stats, away, "shots", default=None)
    home_sot = stat_fn(stats, home, "shots_on_target", default=None)
    away_sot = stat_fn(stats, away, "shots_on_target", default=None)
    if is_missing(home_pos):
        home_pos = None
    if is_missing(away_pos):
        away_pos = None
    if is_missing(home_shots):
        home_shots = None
    if is_missing(away_shots):
        away_shots = None
    if is_missing(home_sot):
        home_sot = None
    if is_missing(away_sot):
        away_sot = None
    home_form = formations.get(home) if isinstance(formations, dict) and not is_missing(formations.get(home)) else None
    away_form = formations.get(away) if isinstance(formations, dict) and not is_missing(formations.get(away)) else None
    home_coach = coaches.get(home) if isinstance(coaches, dict) and not is_missing(coaches.get(home)) else None
    away_coach = coaches.get(away) if isinstance(coaches, dict) and not is_missing(coaches.get(away)) else None
    subs_en = []
    subs_ar = []
    if isinstance(substitutions, dict):
        for team, ar_name in ((home, ar_home), (away, ar_away)):
            labels = format_subs(substitutions.get(team), ar=False)
            labels_ar = format_subs(substitutions.get(team), ar=True)
            if labels:
                subs_en.append(f"{team}: " + "; ".join(labels))
            if labels_ar:
                subs_ar.append(f"{ar_name}: " + "؛ ".join(labels_ar))
    spots = spotlight_lines(players, ar=False, limit=4)
    spots_ar = spotlight_lines(players, ar=True, limit=4)
    goals_en = goals_sentence(goals, ar=False)
    goals_ar = goals_sentence(goals, ar=True)

    open_en = f"{home} vs {away}, {score_value}."
    if setting:
        open_en = f"{home} vs {away} — {setting}. Final score {score_value}."
    open_ar = f"مباراة {ar_home} ضد {ar_away}، النتيجة {score_value}."
    if setting_ar:
        open_ar = f"مباراة {ar_home} ضد {ar_away} — {setting_ar}. النتيجة النهائية {score_value}."

    story_en = goals_en or f"Final score {score_value}."
    if ht:
        story_en = (goals_en + " " if goals_en else "") + f"Half-time {ht}."
    story_ar = goals_ar or f"النتيجة النهائية {score_value}."
    if ht:
        story_ar = (goals_ar + " " if goals_ar else "") + f"نتيجة الشوط الأول {ht}."

    players_en = "Standout players: " + "; ".join(spots) + "." if spots else ""
    players_ar = "أبرز اللاعبين: " + "؛ ".join(spots_ar) + "." if spots_ar else ""

    team_en_bits = []
    team_ar_bits = []
    if home_pos is not None and away_pos is not None:
        team_en_bits.append(f"{home} {home_pos}% possession, {away} {away_pos}%")
        team_ar_bits.append(f"الاستحواذ {ar_home} {home_pos}% مقابل {away_pos}% لـ{ar_away}")
    if home_shots is not None and away_shots is not None:
        bit = f"shots {home_shots}–{away_shots}"
        if home_sot is not None and away_sot is not None:
            bit += f", on target {home_sot}–{away_sot}"
        team_en_bits.append(bit)
        ar_bit = f"التسديدات {home_shots}–{away_shots}"
        if home_sot is not None and away_sot is not None:
            ar_bit += f"، على المرمى {home_sot}–{away_sot}"
        team_ar_bits.append(ar_bit)
    team_en = ("How the teams played: " + ". ".join(team_en_bits) + ".") if team_en_bits else ""
    team_ar = ("أداء الفريقين: " + ". ".join(team_ar_bits) + ".") if team_ar_bits else ""

    coach_en_bits, coach_ar_bits = [], []
    if home_coach:
        line = f"{home_coach} set up {home}" + (f" in a {home_form}" if home_form else "")
        coach_en_bits.append(line)
        ar_line = f"قاد {arabic_coach(home_coach)} {ar_home}" + (f" بتشكيل {home_form}" if home_form else "")
        coach_ar_bits.append(ar_line)
    if away_coach:
        line = f"{away_coach} set up {away}" + (f" in a {away_form}" if away_form else "")
        coach_en_bits.append(line)
        ar_line = f"قاد {arabic_coach(away_coach)} {ar_away}" + (f" بتشكيل {away_form}" if away_form else "")
        coach_ar_bits.append(ar_line)
    if subs_en:
        coach_en_bits.append("Changes: " + " ".join(subs_en))
    if subs_ar:
        coach_ar_bits.append("التبديلات: " + " ".join(subs_ar))
    coach_en = ". ".join(coach_en_bits) + ("." if coach_en_bits else "")
    coach_ar = ". ".join(coach_ar_bits) + ("." if coach_ar_bits else "")

    decided_en = decided_text(home, away, winner, stats, score_value, ar=False)
    decided_ar = decided_text(home, away, winner, stats, score_value, ar=True)
    setting_en = f"This was {setting}." if setting else ""
    setting_ar_text = f"أُقيمت المباراة ضمن {setting_ar}." if setting_ar else ""

    recap_en = " ".join(x for x in (story_en, f"Full time {score_value}.") if x)
    recap_ar = " ".join(x for x in (story_ar, f"النتيجة النهائية {score_value}.") if x)

    close_en = f"{win_l} won {score_value}." if win_l else f"The match finished {score_value}."
    if goals_en:
        close_en += " " + goals_en
    close_ar = f"فازت {ar_winner} بنتيجة {score_value}." if ar_winner else f"انتهت المباراة بنتيجة {score_value}."
    if goals_ar:
        close_ar += " " + goals_ar

    en = [open_en, story_en, players_en, team_en, coach_en, decided_en, setting_en, recap_en, close_en]
    ar_copy = [open_ar, story_ar, players_ar, team_ar, coach_ar, decided_ar, setting_ar_text, recap_ar, close_ar]
    titles = ["Opening", "What happened", "Key players", "How the teams played", "Coaches", "What decided the match", "Match setting", "Match recap", "Closing"]
    paired = [(title, en_text, ar_text) for title, en_text, ar_text in zip(titles, en, ar_copy) if en_text or ar_text]
    script = {
        "match_id": None,
        "sections": [
            {"id": str(i + 1), "title": title, "content": en_text, "provenance": provenance}
            for i, (title, en_text, ar_text) in enumerate(paired)
        ],
        "provenance": provenance,
    }
    ar_filtered = [ar_text for title, en_text, ar_text in paired]

    exec_en = f"{winner} beat {home if winner == away else away} {score_value}." if winner else f"{home} vs {away} finished {score_value}."
    if setting:
        exec_en = f"{winner} beat {home if winner == away else away} {score_value} ({setting})." if winner else f"{home} vs {away} finished {score_value} ({setting})."
    if goals_en:
        exec_en += " " + goals_en
    exec_ar = f"انتهت مباراة {ar_home} ضد {ar_away} بنتيجة {score_value}."
    if winner:
        exec_ar = f"فازت {ar_winner} على {arabic_team(home if winner == away else away)} بنتيجة {score_value}."
    if setting_ar:
        exec_ar = exec_ar[:-1] + f" ({setting_ar})."
    if goals_ar:
        exec_ar += " " + goals_ar

    verdict_en = decided_en or close_en
    verdict_ar = decided_ar or close_ar
    return script, ar_filtered, exec_en, exec_ar, verdict_en, verdict_ar



AR_SCRIPT_TITLES = {
    "Opening": "المقدمة",
    "What happened": "القصة الرئيسية",
    "Key players": "تألق اللاعبين",
    "How the teams played": "تحليل الفريقين",
    "Coaches": "قرار المدرب",
    "What decided the match": "الحالة التكتيكية",
    "Match setting": "إطار المباراة",
    "Match recap": "تسلسل المباراة",
    "Closing": "الخاتمة",
}

LEAK_RE = re.compile(
    r"YOLO|ByteTrack|FastAPI|run_id|UNAVAILABLE|EXTERNAL VERIFIED|\bDERIVED\b|HEURISTIC|MODEL_ESTIMATE|"
    r"FotMob|Transfermarkt|\bOpta\b|Wyscout|YouTube|Supabase|heatmap_data|track_id|\bprovider\b|"
    r"\bJSON\b|\bPython\b|\bMPS\b|\bN/A\b|غير متاح|\bCV\b|provenance|\bverified\b|موثقة|"
    r"\bsourced\b|calibrat|corpus|track mapping",
    re.I,
)


def public_ok(text):
    if text is None or text == "":
        return False
    return LEAK_RE.search(str(text)) is None


KPI_FIELDS = [
    ("goals", "Goals", "الأهداف"),
    ("possession_pct", "Possession", "الاستحواذ"),
    ("shots", "Shots", "التسديدات"),
    ("shots_on_target", "Shots on target", "على المرمى"),
    ("corners", "Corners", "الركنيات"),
    ("fouls", "Fouls", "الأخطاء"),
    ("offsides", "Offsides", "التسلل"),
    ("yellow_cards", "Yellow cards", "البطاقات الصفراء"),
    ("passing_metrics", "Passing", "التمرير"),
]


def _cell(value, percent=False):
    if is_missing(value):
        return None
    if percent and isinstance(value, (int, float)):
        return f"{value}%"
    return value

def minute_int(value):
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


def sub_players(row):
    incoming, outgoing = [], []
    if not isinstance(row, dict):
        return incoming, outgoing
    players = row.get("players") if isinstance(row.get("players"), list) else []
    for player in players:
        if not isinstance(player, dict) or not player.get("name"):
            continue
        if player.get("direction") == "in":
            incoming.append(player["name"])
        elif player.get("direction") == "out":
            outgoing.append(player["name"])
    if row.get("player_in"):
        incoming.append(row["player_in"])
    if row.get("player_out"):
        outgoing.append(row["player_out"])
    return list(dict.fromkeys(incoming)), list(dict.fromkeys(outgoing))


def join_names(names, ar=False):
    names = [n for n in names if n]
    if not names:
        return ""
    return " و ".join(names) if ar else " & ".join(names)


def pass_accuracy_pct(row):
    if not isinstance(row, dict):
        return None
    acc = row.get("accurate_passes")
    if isinstance(acc, str):
        match = re.search(r"(\d+)\s*%", acc)
        if match:
            return int(match.group(1))
    passes = row.get("passes")
    if isinstance(passes, (int, float)) and isinstance(acc, (int, float)) and passes:
        return int(round(100.0 * acc / passes))
    return None


def share_pct(left, right):
    if not isinstance(left, (int, float)) or not isinstance(right, (int, float)):
        return None, None
    total = left + right
    if total <= 0:
        return None, None
    left_p = int(round(100.0 * left / total))
    return left_p, 100 - left_p


def shot_accuracy_pct(shots, sot):
    if not isinstance(shots, (int, float)) or not isinstance(sot, (int, float)) or shots <= 0:
        return None
    return int(round(100.0 * sot / shots))


def pct_cell(value):
    if value is None or is_missing(value):
        return None
    if isinstance(value, str) and value.endswith("%"):
        return value
    return f"{value}%"


def _same_player(a, b):
    if not a or not b:
        return False
    left = str(a).lower().replace("(og)", "").strip()
    right = str(b).lower().replace("(og)", "").strip()
    return left == right or left in right or right in left


def running_score(goals, home, away, before_minute=None):
    home_n = away_n = 0
    rows = flatten_goals(goals) if isinstance(goals, dict) else (goals or [])
    for goal in rows:
        if not isinstance(goal, dict):
            continue
        gmin = minute_int(goal.get("minute"))
        if gmin is None:
            continue
        if before_minute is not None and gmin >= before_minute:
            continue
        team = goal.get("team") or ""
        if team == home:
            home_n += 1
        elif team == away:
            away_n += 1
    return home_n, away_n


def drop_empty_columns(headers, rows):
    if not rows:
        return headers, rows
    keep = []
    for idx, header in enumerate(headers):
        if idx == 0 or any(str(row[idx]).strip() for row in rows if idx < len(row)):
            keep.append(idx)
    return [headers[i] for i in keep], [[row[i] if i < len(row) else "" for i in keep] for row in rows]


def team_eval_copy(team, opp, stats, goals_for, goals_against, winner, ar=False):
    name = arabic_team(team) if ar else team
    opp_n = arabic_team(opp) if ar else opp
    row = stats.get(team) if isinstance(stats, dict) else {}
    if not isinstance(row, dict):
        row = {}
    pos = None if is_missing(row.get("possession_pct")) else row.get("possession_pct")
    shots = None if is_missing(row.get("shots")) else row.get("shots")
    sot = None if is_missing(row.get("shots_on_target")) else row.get("shots_on_target")
    bits = []
    if ar:
        if winner == team:
            bits.append(f"{name} خرج بالفوز.")
        elif winner == opp:
            bits.append(f"{name} خرج بلا فوز أمام {opp_n}.")
        elif isinstance(goals_for, int) and isinstance(goals_against, int) and goals_for == goals_against:
            bits.append(f"{name} انتهى إلى تعادل.")
        if isinstance(goals_for, int) and isinstance(goals_against, int):
            bits.append(f"سجل {goals_for} مقابل {goals_against}.")
        extra = []
        if shots is not None:
            extra.append(f"{shots} تسديدة")
        if sot is not None:
            extra.append(f"{sot} على المرمى")
        acc = shot_accuracy_pct(shots, sot)
        if acc is not None:
            extra.append(f"دقة تسديد {acc}%")
        if pos is not None:
            extra.append(f"استحواذ {pos}%")
        box = None if is_missing(row.get("touches_opposition_box")) else row.get("touches_opposition_box")
        if box is not None:
            extra.append(f"{box} لمسة في صندوق الخصم")
        passes = None if is_missing(row.get("passes")) else row.get("passes")
        acc_p = pass_accuracy_pct(row)
        if passes is not None:
            extra.append(f"{passes} تمريرة")
        if acc_p is not None:
            extra.append(f"دقة تمرير {acc_p}%")
        if extra:
            bits.append("الأرقام: " + "، ".join(extra) + ".")
        if pos is not None and winner and winner != team and pos >= 50:
            bits.append("الاستحواذ لم يتحول إلى نتيجة.")
        if winner == team and pos is not None and pos < 50:
            bits.append("الفوز جاء من غير أفضلية استحواذ.")
    else:
        if winner == team:
            bits.append(f"{name} took the win.")
        elif winner == opp:
            bits.append(f"{name} left without the result against {opp_n}.")
        elif isinstance(goals_for, int) and isinstance(goals_against, int) and goals_for == goals_against:
            bits.append(f"{name} finished level.")
        if isinstance(goals_for, int) and isinstance(goals_against, int):
            bits.append(f"Scored {goals_for} and conceded {goals_against}.")
        extra = []
        if shots is not None:
            extra.append(f"{shots} shots")
        if sot is not None:
            extra.append(f"{sot} on target")
        acc = shot_accuracy_pct(shots, sot)
        if acc is not None:
            extra.append(f"{acc}% shot accuracy")
        if pos is not None:
            extra.append(f"{pos}% possession")
        box = None if is_missing(row.get("touches_opposition_box")) else row.get("touches_opposition_box")
        if box is not None:
            extra.append(f"{box} touches in the opposition box")
        passes = None if is_missing(row.get("passes")) else row.get("passes")
        acc_p = pass_accuracy_pct(row)
        if passes is not None:
            extra.append(f"{passes} passes")
        if acc_p is not None:
            extra.append(f"{acc_p}% pass accuracy")
        if extra:
            bits.append("The numbers: " + ", ".join(extra) + ".")
        if pos is not None and winner and winner != team and pos >= 50:
            bits.append("The share of the ball did not become the result.")
        if winner == team and pos is not None and pos < 50:
            bits.append("The win came without a possession edge.")
    return " ".join(bits)


def unit_copy(team, opp, stats, ar=False):
    name = arabic_team(team) if ar else team
    own = stats.get(team) if isinstance(stats, dict) else {}
    other = stats.get(opp) if isinstance(stats, dict) else {}
    if not isinstance(own, dict):
        own = {}
    if not isinstance(other, dict):
        other = {}

    def g(row, field):
        return None if is_missing(row.get(field)) else row.get(field)

    units = []
    shots, sot, box = g(own, "shots"), g(own, "shots_on_target"), g(own, "touches_opposition_box")
    acc = shot_accuracy_pct(shots, sot)
    attack_bits = []
    if ar:
        if shots is not None:
            attack_bits.append(f"{shots} تسديدة")
        if sot is not None:
            attack_bits.append(f"{sot} على المرمى")
        if acc is not None:
            attack_bits.append(f"دقة تسديد {acc}%")
        if box is not None:
            attack_bits.append(f"{box} لمسة داخل صندوق الخصم")
        if attack_bits:
            units.append(("الهجوم", f"هجوم {name}: " + "، ".join(attack_bits) + "."))
    else:
        if shots is not None:
            attack_bits.append(f"{shots} shots")
        if sot is not None:
            attack_bits.append(f"{sot} on target")
        if acc is not None:
            attack_bits.append(f"{acc}% shot accuracy")
        if box is not None:
            attack_bits.append(f"{box} touches in the opposition box")
        if attack_bits:
            units.append(("Attack", f"{name} attack: " + ", ".join(attack_bits) + "."))
    poss = g(own, "possession_pct")
    acc_p = pass_accuracy_pct(own)
    mid_bits = []
    if ar:
        if poss is not None:
            mid_bits.append(f"استحواذ {poss}%")
        if acc_p is not None:
            mid_bits.append(f"دقة تمرير {acc_p}%")
        if g(own, "passes") is not None:
            mid_bits.append(f"{g(own, 'passes')} تمريرة")
        if mid_bits:
            units.append(("الوسط", f"وسط {name}: " + "، ".join(mid_bits) + "."))
    else:
        if poss is not None:
            mid_bits.append(f"{poss}% possession")
        if acc_p is not None:
            mid_bits.append(f"{acc_p}% pass accuracy")
        if g(own, "passes") is not None:
            mid_bits.append(f"{g(own, 'passes')} passes")
        if mid_bits:
            units.append(("Midfield", f"{name} midfield: " + ", ".join(mid_bits) + "."))
    opp_shots, opp_sot = g(other, "shots"), g(other, "shots_on_target")
    tackles, intercepts = g(own, "tackles"), g(own, "interceptions")
    clearances, saves = g(own, "clearances"), g(own, "saves")
    def_bits = []
    if ar:
        if opp_shots is not None:
            def_bits.append(f"استقبل {opp_shots} تسديدة")
        if opp_sot is not None:
            def_bits.append(f"منها {opp_sot} على المرمى")
        if tackles is not None:
            def_bits.append(f"{tackles} تدخل")
        if intercepts is not None:
            def_bits.append(f"{intercepts} قطع")
        if clearances is not None:
            def_bits.append(f"{clearances} تشتيت")
        if saves is not None:
            def_bits.append(f"{saves} تصدي")
        if def_bits:
            units.append(("الدفاع", f"دفاع {name}: " + "، ".join(def_bits) + "."))
    else:
        if opp_shots is not None:
            def_bits.append(f"faced {opp_shots} shots")
        if opp_sot is not None:
            def_bits.append(f"{opp_sot} on target")
        if tackles is not None:
            def_bits.append(f"{tackles} tackles")
        if intercepts is not None:
            def_bits.append(f"{intercepts} interceptions")
        if clearances is not None:
            def_bits.append(f"{clearances} clearances")
        if saves is not None:
            def_bits.append(f"{saves} saves")
        if def_bits:
            units.append(("Defense", f"{name} defence: " + ", ".join(def_bits) + "."))
    return units


def coach_intro(home, away, coaches, formations, ar=False):
    bits = []
    for team in (home, away):
        coach = coaches.get(team) if isinstance(coaches, dict) else None
        if is_missing(coach):
            coach = None
        else:
            coach = arabic_coach(coach) if ar else coach
        form = formations.get(team) if isinstance(formations, dict) else None
        if is_missing(form):
            form = None
        name = arabic_team(team) if ar else team
        if coach and form:
            bits.append(f"بدأ {coach} {name} بتشكيل {form}." if ar else f"{coach} started {name} in a {form}.")
        elif coach:
            bits.append(f"قاد {coach} {name}." if ar else f"{coach} took {name}.")
        elif form:
            bits.append(f"بدأ {name} بتشكيل {form}." if ar else f"{name} lined up in a {form}.")
    return " ".join(bits)


def impact_table(home, away, goals, substitutions, ar=False):
    if not isinstance(substitutions, dict):
        return [], []
    headers = ["الدقيقة", "الفريق", "داخل", "خارج", "النتيجة عند الدخول", "بعدها"] if ar else ["Minute", "Team", "On", "Off", "Score at change", "Afterwards"]
    rows = []
    all_goals = flatten_goals(goals)
    for team in (home, away):
        for row in substitutions.get(team) or []:
            if not isinstance(row, dict):
                continue
            minute = minute_int(row.get("minute"))
            if minute is None:
                continue
            incoming, outgoing = sub_players(row)
            if not incoming and not outgoing:
                continue
            before = running_score(all_goals, home, away, before_minute=minute)
            later, incoming_goals = [], []
            for goal in all_goals:
                gmin = minute_int(goal.get("minute"))
                if gmin is None or gmin <= minute:
                    continue
                later.append(goal)
                if any(_same_player(goal.get("player"), name) for name in incoming):
                    incoming_goals.append(goal)
            later_home, later_away = before
            for goal in later:
                if goal.get("team") == home:
                    later_home += 1
                elif goal.get("team") == away:
                    later_away += 1
            after_score = f"{later_home}–{later_away}"
            before_score = f"{before[0]}–{before[1]}"
            if incoming_goals:
                g = incoming_goals[0]
                gname = arabic_player(g.get("player"), ar=ar)
                gmin = minute_label(g.get("minute"))
                after = f"سجّل {gname} في {gmin} — صارت {after_score}" if ar else f"{gname} scored at {gmin} — {after_score}"
            elif (later_home, later_away) != before:
                after = f"تغيرت النتيجة إلى {after_score}" if ar else f"Score moved to {after_score}"
            else:
                after = f"ثبتت {before_score}" if ar else f"Stayed {before_score}"
            rows.append([
                minute_label(minute) or "",
                arabic_team(team) if ar else team,
                join_names([arabic_player(n, ar=ar) for n in incoming], ar=ar),
                join_names([arabic_player(n, ar=ar) for n in outgoing], ar=ar),
                before_score,
                after,
            ])
    rows.sort(key=lambda r: minute_int(r[0]) or 0)
    return headers, rows


def technical_copy(home, away, winner, goals, stats, substitutions, score, ht, ar=False):
    all_goals = flatten_goals(goals)
    home_l = arabic_team(home) if ar else home
    away_l = arabic_team(away) if ar else away
    if isinstance(substitutions, dict):
        for team in (home, away):
            for row in substitutions.get(team) or []:
                if not isinstance(row, dict):
                    continue
                minute = minute_int(row.get("minute"))
                incoming, _outgoing = sub_players(row)
                if minute is None or not incoming:
                    continue
                for goal in all_goals:
                    gmin = minute_int(goal.get("minute"))
                    if gmin is None or gmin <= minute:
                        continue
                    if any(_same_player(goal.get("player"), name) for name in incoming):
                        before = running_score(all_goals, home, away, before_minute=minute)
                        name = arabic_player(incoming[0], ar=ar)
                        gname = arabic_player(goal.get("player"), ar=ar)
                        team_n = arabic_team(team) if ar else team
                        if ar:
                            return ("قرار فني", f"في {minute_label(minute)} أدخل {team_n} {name} والنتيجة {before[0]}–{before[1]}. بعدها سجّل {gname} في {minute_label(gmin)}. هذا تسلسل على خط الأهداف، لا إثبات أن التبديل صنع الهدف.")
                        return ("Technical case", f"At {minute_label(minute)} {team_n} brought on {name} with the score {before[0]}–{before[1]}. {gname} then scored at {minute_label(gmin)}. That is the timeline. It is not proof that the change caused the goal.")
    first = [g for g in all_goals if g.get("period") == "first_half" or (minute_int(g.get("minute")) or 99) <= 45]
    second = [g for g in all_goals if g.get("period") == "second_half" or (minute_int(g.get("minute")) or 0) > 45]
    if first and not second and ht and score and ht == score:
        if ar:
            return ("قرار فني", f"كل الأهداف جاءت قبل الاستراحة ({ht}) ثم ثبتت النتيجة حتى النهاية ({score}). المباراة تغيّرت من تبادل أهداف إلى إدارة تعادل.")
        return ("Technical case", f"Every goal arrived before the break ({ht}), then the score held to full time ({score}). The match moved from an open exchange to a game that was managed.")
    if ht and score and ht != score:
        if ar:
            return ("قرار فني", f"الاستراحة كانت {ht}، والنهاية {score}. الشوط الثاني هو الذي حرّك النتيجة.")
        return ("Technical case", f"Half-time was {ht}; full time {score}. The second half is where the score moved.")
    home_pos = team_stat(stats, home, "possession_pct")
    away_pos = team_stat(stats, away, "possession_pct")
    if winner and home_pos is not None and away_pos is not None:
        possessor = home if home_pos >= away_pos else away
        if possessor != winner:
            if ar:
                return ("قرار فني", f"الاستحواذ كان لصالح {arabic_team(possessor)} ({home_pos}%–{away_pos}%)، والنتيجة ذهبت إلى {arabic_team(winner)}. الحسم أمام المرمى غلب السيطرة على الكرة.")
            return ("Technical case", f"{possessor} had more of the ball ({home_pos}%–{away_pos}%), and {winner} took the result. Finishing beat control of the ball.")
    if score:
        if ar:
            return ("قرار فني", f"الحالة الأوضح في هذه المباراة هي النتيجة نفسها: {home_l} {score} {away_l}.")
        return ("Technical case", f"The clearest fact in this match is the result itself: {home} {score} {away}.")
    return None, None


def kpi_table(home, away, home_kpi, away_kpi, ar=False):
    headers = ["المؤشر" if ar else " ", arabic_team(home) if ar else home, arabic_team(away) if ar else away]
    rows = []

    def add(label, hv, av):
        if hv is None and av is None:
            return
        rows.append([label, "" if hv is None else hv, "" if av is None else av])

    hg, ag = home_kpi.get("goals"), away_kpi.get("goals")
    if not is_missing(hg) or not is_missing(ag):
        add("الأهداف" if ar else "Goals", None if is_missing(hg) else hg, None if is_missing(ag) else ag)
    hp, ap = home_kpi.get("possession_pct"), away_kpi.get("possession_pct")
    add("الاستحواذ" if ar else "Possession", pct_cell(hp), pct_cell(ap))
    hs, aws = home_kpi.get("shots"), away_kpi.get("shots")
    add("التسديدات" if ar else "Shots", None if is_missing(hs) else hs, None if is_missing(aws) else aws)
    share_h, share_a = share_pct(None if is_missing(hs) else hs, None if is_missing(aws) else aws)
    add("حصة التسديد" if ar else "Shot share", pct_cell(share_h), pct_cell(share_a))
    hst, ast = home_kpi.get("shots_on_target"), away_kpi.get("shots_on_target")
    add("على المرمى" if ar else "On target", None if is_missing(hst) else hst, None if is_missing(ast) else ast)
    sot_h, sot_a = share_pct(None if is_missing(hst) else hst, None if is_missing(ast) else ast)
    add("حصة التسديد على المرمى" if ar else "On-target share", pct_cell(sot_h), pct_cell(sot_a))
    add("دقة التسديد" if ar else "Shot accuracy", pct_cell(shot_accuracy_pct(hs, hst)), pct_cell(shot_accuracy_pct(aws, ast)))
    add("دقة التمرير" if ar else "Pass accuracy", pct_cell(pass_accuracy_pct(home_kpi)), pct_cell(pass_accuracy_pct(away_kpi)))
    hpss, apss = home_kpi.get("passes"), away_kpi.get("passes")
    add("التمريرات" if ar else "Passes", None if is_missing(hpss) else hpss, None if is_missing(apss) else apss)
    for field, en_name, ar_name in [
        ("corners", "Corners", "الركنيات"),
        ("fouls", "Fouls", "الأخطاء"),
        ("offsides", "Offsides", "التسلل"),
        ("yellow_cards", "Yellow cards", "البطاقات الصفراء"),
        ("red_cards", "Red cards", "البطاقات الحمراء"),
        ("tackles", "Tackles", "التدخلات"),
        ("interceptions", "Interceptions", "القطوعات"),
        ("clearances", "Clearances", "التشتيت"),
        ("saves", "Saves", "التصديات"),
        ("touches_opposition_box", "Box touches", "لمسات الصندوق"),
    ]:
        hv, av = home_kpi.get(field), away_kpi.get(field)
        add(ar_name if ar else en_name, None if is_missing(hv) else hv, None if is_missing(av) else av)
    return headers, rows


def player_table(players, home, away, ar=False):
    headers = [
        "اللاعب" if ar else "Player",
        "الفريق" if ar else "Team",
        "الدقائق" if ar else "Minutes",
        "التقييم" if ar else "Rating",
        "الأهداف" if ar else "Goals",
        "صناعة" if ar else "Assists",
    ]
    rows = []
    ordered = [p for p in players if isinstance(p, dict) and p.get("player")]
    ordered.sort(key=lambda p: (0 if p.get("team") == home else 1, p.get("rating_title") is None, -(p.get("rating_title") or 0), -(p.get("goals") or 0)))
    for player in ordered:
        minutes = player.get("minutes_played", player.get("minutes"))
        rating = player.get("rating_title")
        goals = player.get("goals")
        assists = player.get("assists")
        if is_missing(minutes) and is_missing(rating) and is_missing(goals) and is_missing(assists):
            continue
        goals_cell = "" if is_missing(goals) or goals == 0 else goals
        assists_cell = "" if is_missing(assists) or assists == 0 else assists
        rows.append([
            arabic_player(player.get("player"), ar=ar),
            arabic_team(player.get("team")) if ar else (player.get("team") or ""),
            "" if is_missing(minutes) else (minute_label(minutes) or minutes),
            "" if is_missing(rating) else rating,
            goals_cell,
            assists_cell,
        ])
    return drop_empty_columns(headers, rows)


def sub_table(home, away, substitutions, ar=False):
    if not isinstance(substitutions, dict):
        return [], []
    headers = ["الدقيقة", "الخارج", "الداخل", "الفريق"] if ar else ["Time", "Player out", "Player in", "Team"]
    rows = []
    for team in (home, away):
        for row in substitutions.get(team) or []:
            if not isinstance(row, dict):
                continue
            minute = minute_label(row.get("minute"))
            incoming, outgoing = sub_players(row)
            if not incoming and not outgoing:
                continue
            rows.append([
                minute or "",
                join_names([arabic_player(n, ar=ar) for n in outgoing], ar=ar),
                join_names([arabic_player(n, ar=ar) for n in incoming], ar=ar),
                arabic_team(team) if ar else team,
            ])
    rows.sort(key=lambda r: minute_int(r[0]) or 0)
    return headers, rows


def coach_map(coaches):
    mapping = {}
    if not isinstance(coaches, dict):
        return mapping
    for team, value in coaches.items():
        mapping[team] = value.get("coach") if isinstance(value, dict) else value
    return mapping


def formation_map(coaches, formations=None):
    mapping = dict(formations or {})
    if isinstance(coaches, dict):
        for team, value in coaches.items():
            if isinstance(value, dict) and not is_missing(value.get("starting_formation")):
                mapping[team] = value.get("starting_formation")
    return {k: v for k, v in mapping.items() if not is_missing(v)}


def substitution_map(coaches, substitutions=None):
    mapping = {}
    if isinstance(substitutions, dict):
        for team, rows in substitutions.items():
            if isinstance(rows, list):
                mapping[team] = rows
    if isinstance(coaches, dict):
        for team, value in coaches.items():
            if isinstance(value, dict) and isinstance(value.get("substitutions"), list):
                mapping[team] = value.get("substitutions")
    return mapping


POS_ROLE = {
    0: ("goalkeeper", "حارس مرمى"),
    11: ("goalkeeper", "حارس مرمى"),
    1: ("defender", "مدافع"),
    2: ("midfielder", "وسط"),
    3: ("forward", "مهاجم"),
}


def role_label(position, ar=False):
    if position is None or is_missing(position):
        return None
    try:
        pos = int(position)
    except (TypeError, ValueError):
        return None
    pair = POS_ROLE.get(pos)
    if not pair:
        return None
    return pair[1] if ar else pair[0]


def lineup_lookup(lineups):
    index = {}
    if not isinstance(lineups, dict):
        return index
    for team, block in lineups.items():
        if not isinstance(block, dict):
            continue
        for bucket, starter in (("starters", True), ("substitutes", False)):
            for row in block.get(bucket) or []:
                if not isinstance(row, dict) or not row.get("player"):
                    continue
                index[(team, row["player"])] = {
                    "team": team,
                    "player": row["player"],
                    "starter": starter,
                    "position": row.get("position"),
                }
    return index


def player_sentence(player, meta=None, ar=False):
    meta = meta or {}
    name = arabic_player(player.get("player") or meta.get("player"), ar=ar)
    if not name:
        return ""
    team_key = player.get("team") or meta.get("team") or ""
    team = arabic_team(team_key) if ar else team_key
    role = role_label(player.get("position") if player.get("position") is not None else meta.get("position"), ar=ar)
    starter = player.get("starter")
    if starter is None:
        starter = meta.get("starter")
    minutes = player.get("minutes_played", player.get("minutes"))
    played = not is_missing(minutes)
    rating = player.get("rating_title")
    goals = player.get("goals")
    assists = player.get("assists")
    saves = player.get("saves")
    saved_pen = player.get("saved_penalties")
    missed_pen = player.get("missed_penalty")
    won_pen = player.get("penalties_won")

    if ar:
        if starter is True and role:
            lead = f"{name} بدأ {role} مع {team}."
        elif starter is True:
            lead = f"{name} بدأ أساسيًا مع {team}."
        elif starter is False and played:
            lead = f"{name} دخل بديلاً مع {team}."
        elif starter is False and not played:
            return f"{name} كان ضمن بدلاء {team} ولم يشارك."
        elif role:
            lead = f"{name} لعب {role} مع {team}."
        else:
            lead = f"{name} لعب مع {team}."
        extras = []
        if played:
            extras.append(f"شارك {minute_label(minutes)}")
        if not is_missing(rating):
            extras.append(f"تقييم {rating}")
        if isinstance(goals, int) and goals:
            extras.append(f"{goals} {'هدف' if goals == 1 else 'أهداف'}")
        if isinstance(assists, int) and assists:
            extras.append(f"{assists} {'تمريرة حاسمة' if assists == 1 else 'تمريرات حاسمة'}")
        if isinstance(saves, int) and saves:
            extras.append(f"{saves} {'تصدي' if saves == 1 else 'تصديات'}")
        if isinstance(saved_pen, int) and saved_pen:
            extras.append("صدّ ركلة جزاء")
        if isinstance(missed_pen, int) and missed_pen:
            extras.append("أهدر ركلة جزاء")
        if isinstance(won_pen, int) and won_pen:
            extras.append("احتسب له جزاء")
        if extras:
            return lead + " " + "، ".join(extras) + "."
        return lead

    if starter is True and role:
        lead = f"{name} started as {role} for {team}."
    elif starter is True:
        lead = f"{name} started for {team}."
    elif starter is False and played:
        lead = f"{name} came on for {team}."
    elif starter is False and not played:
        return f"{name} was named among the {team} substitutes and did not play."
    elif role:
        lead = f"{name} played as {role} for {team}."
    else:
        lead = f"{name} played for {team}."
    extras = []
    if played:
        extras.append(f"{minute_label(minutes)}")
    if not is_missing(rating):
        extras.append(f"rating {rating}")
    if isinstance(goals, int) and goals:
        extras.append(f"{goals} {'goal' if goals == 1 else 'goals'}")
    if isinstance(assists, int) and assists:
        extras.append(f"{assists} {'assist' if assists == 1 else 'assists'}")
    if isinstance(saves, int) and saves:
        extras.append(f"{saves} {'save' if saves == 1 else 'saves'}")
    if isinstance(saved_pen, int) and saved_pen:
        extras.append("saved a penalty")
    if isinstance(missed_pen, int) and missed_pen:
        extras.append("missed a penalty")
    if isinstance(won_pen, int) and won_pen:
        extras.append("won a penalty")
    if extras:
        return lead + " " + ", ".join(extras) + "."
    return lead


def player_groups(players, lineups, home, away, ar=False):
    lookup = lineup_lookup(lineups)
    by_name = {}
    for player in players if isinstance(players, list) else []:
        if not isinstance(player, dict) or not player.get("player"):
            continue
        by_name[(player.get("team"), player.get("player"))] = player
    groups = []
    for team in (home, away):
        sentences = []
        seen = set()
        block = lineups.get(team) if isinstance(lineups, dict) else {}
        ordered = []
        if isinstance(block, dict):
            for row in (block.get("starters") or []) + (block.get("substitutes") or []):
                if isinstance(row, dict) and row.get("player"):
                    ordered.append(row["player"])
        for player in players if isinstance(players, list) else []:
            if isinstance(player, dict) and player.get("team") == team and player.get("player"):
                if player["player"] not in ordered:
                    ordered.append(player["player"])
        for name in ordered:
            key = (team, name)
            if key in seen:
                continue
            seen.add(key)
            stats = by_name.get(key) or {"player": name, "team": team}
            meta = lookup.get(key) or {"player": name, "team": team}
            text = player_sentence(stats, meta=meta, ar=ar)
            if text and public_ok(text):
                sentences.append(text)
        if sentences:
            groups.append({"team": arabic_team(team) if ar else team, "sentences": sentences, "count": len(sentences)})
    return groups


def scorer_cell(goal, ar=False):
    name = arabic_player(goal.get("player"), ar=ar)
    if goal.get("penalty"):
        return f"{name} (pen.)" if name else "pen."
    return name


def match_summary_copy(home, away, winner, score, ht, goals, stats, players, match, ar=False):
    home_l = arabic_team(home) if ar else home
    away_l = arabic_team(away) if ar else away
    win_l = arabic_team(winner) if ar and winner else winner
    setting = setting_line(match, ar=ar)
    rows = flatten_goals(goals)
    home_pos = team_stat(stats, home, "possession_pct")
    away_pos = team_stat(stats, away, "possession_pct")
    home_shots = team_stat(stats, home, "shots")
    away_shots = team_stat(stats, away, "shots")
    home_sot = team_stat(stats, home, "shots_on_target")
    away_sot = team_stat(stats, away, "shots_on_target")
    saved_pen_name = None
    missed_pen_name = None
    for player in players if isinstance(players, list) else []:
        if not isinstance(player, dict):
            continue
        if isinstance(player.get("saved_penalties"), int) and player.get("saved_penalties") and not saved_pen_name:
            saved_pen_name = arabic_player(player.get("player"), ar=ar)
        if isinstance(player.get("missed_penalty"), int) and player.get("missed_penalty") and not missed_pen_name:
            missed_pen_name = arabic_player(player.get("player"), ar=ar)

    paras = []
    if ar:
        if winner and score:
            opener = f"فازت {win_l} على {arabic_team(home if winner == away else away)} بنتيجة {score}."
        elif score:
            opener = f"انتهت مباراة {home_l} ضد {away_l} بنتيجة {score}."
        else:
            opener = f"مباراة {home_l} ضد {away_l}."
        if setting:
            opener = opener[:-1] + f" — {setting}."
        if ht:
            opener += f" عند الاستراحة كانت {ht}."
        paras.append(opener)

        bits = []
        for goal in rows:
            player = scorer_cell(goal, ar=True)
            minute = minute_label(goal.get("minute"))
            team = arabic_team(goal.get("team"))
            assist = arabic_player(goal.get("assist"), ar=True) if not is_missing(goal.get("assist")) else None
            if not player:
                continue
            piece = player
            if minute:
                piece = f"{player} في {minute}"
            if team:
                piece += f" لـ{team}"
            if assist:
                piece += f"، صناعة {assist}"
            bits.append(piece)
        if bits:
            paras.append("الأهداف: " + "؛ ".join(bits) + ".")
        last = rows[-1] if rows else None
        last_min = minute_label(last.get("minute")) if last else None
        decided = []
        if winner and last_min and score:
            decided.append(f"حُسمت المباراة عمليًا عند {last_min} عندما صارت النتيجة {score}.")
        if home_shots is not None and away_shots is not None:
            decided.append(f"التسديدات {home_shots} مقابل {away_shots}.")
        if home_sot is not None and away_sot is not None:
            decided.append(f"على المرمى {home_sot} مقابل {away_sot}.")
        if saved_pen_name and missed_pen_name:
            decided.append(f"صدّ {saved_pen_name} ركلة جزاء لـ{missed_pen_name}.")
        elif saved_pen_name:
            decided.append(f"صدّ {saved_pen_name} ركلة جزاء.")
        if home_pos is not None and away_pos is not None and winner:
            possessor = home if home_pos >= away_pos else away
            if possessor != winner:
                pp, op = (home_pos, away_pos) if possessor == home else (away_pos, home_pos)
                decided.append(f"الاستحواذ كان لصالح {arabic_team(possessor)} ({pp}% مقابل {op}%) من غير أن يصنع النتيجة.")
        if decided:
            paras.append(" ".join(decided))
    else:
        if winner and score:
            opener = f"{winner} beat {home if winner == away else away} {score}."
        elif score:
            opener = f"{home} vs {away} finished {score}."
        else:
            opener = f"{home} vs {away}."
        if setting:
            opener = opener[:-1] + f" — {setting}."
        if ht:
            opener += f" Half-time {ht}."
        paras.append(opener)

        bits = []
        for goal in rows:
            player = scorer_cell(goal, ar=False)
            minute = minute_label(goal.get("minute"))
            team = goal.get("team")
            assist = goal.get("assist") if not is_missing(goal.get("assist")) else None
            if not player:
                continue
            piece = player
            if minute:
                piece = f"{player} {minute}"
            if team:
                piece += f" ({team})"
            if assist:
                piece += f", assist {arabic_player(assist, ar=False)}"
            bits.append(piece)
        if bits:
            paras.append("Goals: " + "; ".join(bits) + ".")
        last = rows[-1] if rows else None
        last_min = minute_label(last.get("minute")) if last else None
        decided = []
        if winner and last_min and score:
            decided.append(f"The match was effectively decided at {last_min}, when the score became {score}.")
        if home_shots is not None and away_shots is not None:
            decided.append(f"Shots finished {home_shots}–{away_shots}.")
        if home_sot is not None and away_sot is not None:
            decided.append(f"On target {home_sot}–{away_sot}.")
        if saved_pen_name and missed_pen_name:
            decided.append(f"{saved_pen_name} saved a penalty from {missed_pen_name}.")
        elif saved_pen_name:
            decided.append(f"{saved_pen_name} saved a penalty.")
        if home_pos is not None and away_pos is not None and winner:
            possessor = home if home_pos >= away_pos else away
            if possessor != winner:
                pp, op = (home_pos, away_pos) if possessor == home else (away_pos, home_pos)
                decided.append(f"{possessor} had more of the ball ({pp}% to {op}%) without taking the result.")
        if decided:
            paras.append(" ".join(decided))
    text = "\n\n".join(p for p in paras if p and public_ok(p))
    return text


def possession_copy(home, away, winner, stats, ar=False):
    home_pos = team_stat(stats, home, "possession_pct")
    away_pos = team_stat(stats, away, "possession_pct")
    if home_pos is None or away_pos is None or not winner:
        return None, None
    possessor = home if home_pos >= away_pos else away
    if possessor == winner:
        return None, None
    home_l = arabic_team(home) if ar else home
    away_l = arabic_team(away) if ar else away
    win_l = arabic_team(winner) if ar else winner
    poss_l = arabic_team(possessor) if ar else possessor
    home_shots = team_stat(stats, home, "shots")
    away_shots = team_stat(stats, away, "shots")
    home_sot = team_stat(stats, home, "shots_on_target")
    away_sot = team_stat(stats, away, "shots_on_target")
    home_acc = shot_accuracy_pct(home_shots, home_sot)
    away_acc = shot_accuracy_pct(away_shots, away_sot)
    home_box = team_stat(stats, home, "touches_opposition_box")
    away_box = team_stat(stats, away, "touches_opposition_box")
    title = "الاستحواذ لا يصنع النتيجة" if ar else "Possession did not decide the match"
    if ar:
        poss_pct = home_pos if possessor == home else away_pos
        other_pct = away_pos if possessor == home else home_pos
        other_l = away_l if possessor == home else home_l
        bits = [
            f"أنهى {poss_l} المباراة باستحواذ {poss_pct}% مقابل {other_pct}% لـ{other_l}، والنتيجة ذهبت إلى {win_l}.",
            "الاستحواذ يقيس من أمسك الكرة أطول، لا جودة الفرصة ولا القدرة على التسجيل.",
        ]
        if home_shots is not None and away_shots is not None:
            bits.append(f"التسديدات {home_shots}–{away_shots}.")
        if home_sot is not None and away_sot is not None:
            bits.append(f"على المرمى {home_sot}–{away_sot}.")
        if home_acc is not None and away_acc is not None:
            bits.append(f"دقة التسديد {home_acc}% مقابل {away_acc}%.")
        if home_box is not None and away_box is not None:
            bits.append(f"لمسات صندوق الخصم {home_box}–{away_box}.")
        bits.append(f"كانت {win_l} أكثر حسمًا أمام المرمى. السيطرة على الكرة لم تكن هي التي صنعت الفرق.")
        body = " ".join(bits)
    else:
        poss_pct = home_pos if possessor == home else away_pos
        other_pct = away_pos if possessor == home else home_pos
        other_n = away if possessor == home else home
        bits = [
            f"{poss_l} had {poss_pct}% of the ball to {other_pct}% for {other_n}, and {win_l} took the result.",
            "Possession measures who held the ball longer. It does not measure chance quality, and it does not measure finishing.",
        ]
        if home_shots is not None and away_shots is not None:
            bits.append(f"Shots finished {home_shots}–{away_shots}.")
        if home_sot is not None and away_sot is not None:
            bits.append(f"On target {home_sot}–{away_sot}.")
        if home_acc is not None and away_acc is not None:
            bits.append(f"Shot accuracy {home_acc}% to {away_acc}%.")
        if home_box is not None and away_box is not None:
            bits.append(f"Touches in the opposition box {home_box}–{away_box}.")
        bits.append(f"{win_l} were more clinical. Control of the ball did not decide the night.")
        body = " ".join(bits)
    if not public_ok(body):
        return None, None
    return title, body


def sub_impact_paragraph(home, away, goals, substitutions, ar=False):
    if not isinstance(substitutions, dict):
        return ""
    all_goals = flatten_goals(goals)
    changes = []
    for team in (home, away):
        for row in substitutions.get(team) or []:
            if not isinstance(row, dict):
                continue
            minute = minute_int(row.get("minute"))
            incoming, outgoing = sub_players(row)
            if minute is None or (not incoming and not outgoing):
                continue
            before = running_score(all_goals, home, away, before_minute=minute)
            changes.append((minute, team, before))
    if not changes:
        return ""
    changes.sort(key=lambda x: x[0])
    first_min, _team, first_score = changes[0]
    later_goals = []
    last_min = changes[-1][0]
    for goal in all_goals:
        gmin = minute_int(goal.get("minute"))
        if gmin is not None and gmin > first_min:
            later_goals.append(goal)
    score_txt = f"{first_score[0]}–{first_score[1]}"
    if ar:
        text = f"كل التبديلات جاءت من {minute_label(first_min)} فصاعدًا، والنتيجة عند أول تغيير كانت {score_txt}."
        if not later_goals:
            text += f" بعد دخول البدلاء لم تُسجل أهداف جديدة، وبقيت {score_txt} حتى النهاية."
        else:
            text += " بعد التبديلات تحركت النتيجة على خط الأهداف المسجّلة لاحقًا."
        text += " هذا تسلسل زمني على النتيجة، لا ادعاء أن التبديل هو الذي صنع ما بعدها."
    else:
        text = f"Every change came from {minute_label(first_min)} onwards, with the score already {score_txt} at the first substitution."
        if not later_goals:
            text += f" No further goals followed the substitutions; it stayed {score_txt}."
        else:
            text += " After the changes, later goals moved the score along the recorded timeline."
        text += " That is the order of events, not a claim that the substitutions caused what followed."
    return text if public_ok(text) else ""


def public_view(report, lang):
    """Reader-facing football analysis. Omits unknown items and engineer fields."""
    ar = lang == "ar"
    match = report.get("match") or {}
    teams = match.get("teams") or {}
    home = teams.get("home") or "Home"
    away = teams.get("away") or "Away"
    home_l = arabic_team(home) if ar else home
    away_l = arabic_team(away) if ar else away
    result = report.get("result") or {}
    final = result.get("final") if isinstance(result.get("final"), dict) else {}
    ht = score_from(result.get("halftime")) or score_from((report.get("first_half") or {}).get("score"))
    kpi = report.get("team_kpi") or {}
    home_kpi = kpi.get(home) if isinstance(kpi.get(home), dict) else {}
    away_kpi = kpi.get(away) if isinstance(kpi.get(away), dict) else {}
    coaches_block = report.get("coach_analysis") or {}
    stats = {home: home_kpi, away: away_kpi}
    winner, loser = winner_loser(final, home, away)
    goals = {
        "first_half": (report.get("first_half") or {}).get("goals") or [],
        "second_half": (report.get("second_half") or {}).get("goals") or [],
        "extra_time": (report.get("extra_time") or {}).get("goals") or [],
    }
    score = score_from(final) or score_from(result.get("display"))
    home_score, away_score = score_ints(final)
    coaches = coach_map(coaches_block)
    formations = formation_map(coaches_block)
    substitutions = substitution_map(coaches_block)
    players = [p for p in (report.get("player_performance") or []) if isinstance(p, dict)]
    if not players:
        for team, team_data in (report.get("top_players") or {}).items():
            if not isinstance(team_data, dict):
                continue
            for player in team_data.get("players") or []:
                if isinstance(player, dict):
                    row = dict(player)
                    row.setdefault("team", team)
                    players.append(row)
    kpi_headers, kpi_rows = kpi_table(home, away, home_kpi, away_kpi, ar=ar)
    player_headers, player_rows = player_table(players, home, away, ar=ar)
    goal_headers = ["الدقيقة", "المسجل", "الفريق", "صناعة"] if ar else ["Minute", "Scorer", "Team", "Assist"]
    goal_rows = []
    for goal in flatten_goals(goals):
        if not goal.get("player"):
            continue
        assist = goal.get("assist")
        goal_rows.append([
            minute_label(goal.get("minute")) or "",
            scorer_cell(goal, ar=ar),
            arabic_team(goal.get("team")) if ar else (goal.get("team") or ""),
            arabic_player(assist, ar=ar) if not is_missing(assist) else "",
        ])
    # Keep Assist when any goal has one; otherwise drop the empty column.
    if not any(row[3] for row in goal_rows):
        goal_headers, goal_rows = drop_empty_columns(goal_headers, goal_rows)
    result_headers = ["المؤشر" if ar else " ", home_l, away_l]
    result_rows = []
    if home_score is not None:
        result_rows.append(["النهائي" if ar else "Full time", home_score, away_score])
    ht_ints = score_ints(result.get("halftime") if isinstance(result.get("halftime"), dict) else {})
    if ht_ints[0] is not None:
        result_rows.append(["الاستراحة" if ar else "Half-time", ht_ints[0], ht_ints[1]])
    team_paragraphs = []
    home_text = team_eval_copy(home, away, stats, home_score, away_score, winner, ar=ar)
    away_text = team_eval_copy(away, home, stats, away_score, home_score, winner, ar=ar)
    if home_text:
        team_paragraphs.append({"team": home_l, "text": home_text})
    if away_text:
        team_paragraphs.append({"team": away_l, "text": away_text})
    units = []
    for team, opp in ((home, away), (away, home)):
        blocks = unit_copy(team, opp, stats, ar=ar)
        form = formations.get(team)
        if not blocks and is_missing(form):
            continue
        units.append({
            "team": arabic_team(team) if ar else team,
            "formation": "" if is_missing(form) else form,
            "blocks": [{"label": label, "text": text} for label, text in blocks],
        })
    coach_text = coach_intro(home, away, coaches, formations, ar=ar)
    sub_headers, sub_rows = sub_table(home, away, substitutions, ar=ar)
    impact_headers, impact_rows = impact_table(home, away, goals, substitutions, ar=ar)
    tech_title, tech_body = None, None
    summary = match_summary_copy(home, away, winner, score, ht, goals, stats, players, match, ar=ar)
    poss_title, poss_body = possession_copy(home, away, winner, stats, ar=ar)
    groups = player_groups(players, report.get("lineups") or {}, home, away, ar=ar)
    impact_paragraph = sub_impact_paragraph(home, away, goals, substitutions, ar=ar)
    labels = {
        "result": "النتيجة" if ar else "Result",
        "goals": "الأهداف" if ar else "Goals",
        "numbers": "أرقام المباراة" if ar else "Match numbers",
        "players": "تقييم اللاعبين" if ar else "Player evaluation",
        "teams": "تقييم الفريقين" if ar else "Team evaluation",
        "units": "خطوط الفريق" if ar else "Team units",
        "coach": "قرار المدرب" if ar else "Coach and decisions",
        "coach_long": "المدرب والقرارات" if ar else "Coach and decisions",
        "subs": "التبديلات" if ar else "Substitutions",
        "impact": "تأثير التبديلات" if ar else "Substitution impact",
        "technical": "",
        "summary": "ملخص المباراة" if ar else "Match summary",
        "possession": poss_title or ("الاستحواذ لا يصنع النتيجة" if ar else "Possession did not decide the match"),
        "ht": "عند الاستراحة" if ar else "Half-time",
        "formation": "التشكيل" if ar else "Formation",
        "impact_note": "تسلسل النتيجة بعد التبديل، من غير ادعاء سببي." if ar else "Score timeline after the change, not a causal claim.",
    }
    if ar:
        if winner:
            lead = f"انتهت مباراة {home_l} ضد {away_l} بفوز {arabic_team(winner)} بنتيجة {score}."
        elif score:
            lead = f"انتهت مباراة {home_l} ضد {away_l} بالتعادل {score}."
        else:
            lead = f"مباراة {home_l} ضد {away_l}."
        if ht:
            lead += f" عند الاستراحة {ht}."
    else:
        if winner:
            lead = f"{winner} beat {home if winner == away else away} {score}."
        elif score:
            lead = f"{home} and {away} drew {score}."
        else:
            lead = f"{home} vs {away}."
        if ht:
            lead += f" Half-time {ht}."
    return {
        "lang": lang,
        "ar": ar,
        "title": "تحليل المباراة" if ar else f"Match analysis — {home} vs {away}",
        "home": home_l,
        "away": away_l,
        "home_key": home,
        "away_key": away,
        "score": score or "",
        "scoreline": f"{home_l} {score} {away_l}".strip() if score else f"{home_l} {away_l}".strip(),
        "lead": lead,
        "meta": setting_line(match, ar=ar),
        "halftime": ht or "",
        "result_headers": result_headers,
        "result_rows": result_rows,
        "goal_headers": goal_headers,
        "goal_rows": goal_rows,
        "kpi_headers": kpi_headers,
        "kpi_rows": kpi_rows,
        "player_headers": player_headers,
        "player_rows": player_rows,
        "team_paragraphs": team_paragraphs,
        "units": units,
        "coach_text": coach_text,
        "sub_headers": sub_headers,
        "sub_rows": sub_rows,
        "impact_headers": impact_headers,
        "impact_rows": impact_rows,
        "technical_title": "",
        "technical_body": "",
        "summary": summary or "",
        "possession_title": poss_title or "",
        "possession_body": poss_body or "",
        "player_groups": groups,
        "impact_paragraph": impact_paragraph or "",
        "labels": labels,
        "exec": "",
        "first_half": "",
        "second_half": "",
        "half_comparison": "",
        "verdict": "",
        "extra_time": "",
        "tactics": "",
        "factors": [],
        "stories": [],
        "script": [],
        "coach_rows": [],
    }
