"""Coaching copy for findings (English + Arabic). Values are formatted from measured numbers."""
from __future__ import annotations

from typing import Any

# key -> (title_en, detail_en, title_ar, detail_ar)
_T: dict[str, tuple[str, str, str, str]] = {
    # ── hinge depth ──
    "hinge_shallow": (
        "Hinge a little deeper",
        "Your torso reaches {hinge:.0f}° at the bottom. Send the hips back until you feel the hamstrings load — about 40–80° with a controlled spine.",
        "انزل بالورك للخلف أكثر",
        "يصل جذعك إلى {hinge:.0f}° في أسفل الحركة. ادفع الورك للخلف حتى تشعر بشدّ الفخذ الخلفي — حوالي 40–80° مع ثبات الظهر.",
    ),
    "hinge_good": (
        "Good hinge depth",
        "Torso reaches {hinge:.0f}° at the bottom — a solid hip hinge.",
        "عمق ثني الورك جيد",
        "يصل الجذع إلى {hinge:.0f}° في الأسفل — حركة ورك سليمة.",
    ),
    "hinge_deep": (
        "Very deep hinge",
        "Torso reaches {hinge:.0f}°. Go only as deep as you can keep your back neutral — deeper is not better.",
        "ثني عميق جداً",
        "يصل الجذع إلى {hinge:.0f}°. انزل بقدر ما تستطيع الحفاظ على ظهر محايد — الأعمق ليس الأفضل.",
    ),
    # ── knees ──
    "knee_locked": (
        "Soften your knees",
        "Knees are almost straight ({knee:.0f}° bend). Keep a slight, fixed bend of about 10–30°.",
        "لِن الركبتين قليلاً",
        "الركبتان شبه مستقيمتين (انثناء {knee:.0f}°). حافظ على انثناء خفيف وثابت حوالي 10–30°.",
    ),
    "knee_good": (
        "Knee bend in the right range",
        "{knee:.0f}° of knee bend at the bottom.",
        "انثناء الركبة في النطاق الصحيح",
        "انثناء الركبة {knee:.0f}° في الأسفل.",
    ),
    "knee_too_much": (
        "Too much knee bend",
        "{knee:.0f}° of knee bend at the bottom — it starts to look like a conventional deadlift. Keep about 10–30° and push the hips back instead.",
        "انثناء الركبة زائد",
        "انثناء الركبة {knee:.0f}° في الأسفل — يقترب من الديدلفت التقليدي. حافظ على 10–30° وادفع الورك للخلف بدلاً من ذلك.",
    ),
    "knee_travel": (
        "Knees keep changing angle",
        "Knee angle changes by {travel:.0f}° within a rep. Set the bend at the start and keep it fixed.",
        "زاوية الركبة تتغير أثناء التكرار",
        "تتغير زاوية الركبة بمقدار {travel:.0f}° داخل التكرار. ثبّت الانثناء من البداية.",
    ),
    # ── bar path ──
    "bar_close_good": (
        "Bar stays close to the legs",
        "Bar moves {drift} sideways during a rep and sits {offset} from mid-foot at the bottom.",
        "البار قريب من الساقين",
        "يتحرك البار {drift} جانبياً أثناء التكرار ويبعد {offset} عن منتصف القدم في الأسفل.",
    ),
    "bar_drift": (
        "Keep the bar closer",
        "The bar travels {drift} horizontally during a rep. Drag it close to the thighs and shins.",
        "قرّب البار من الجسم",
        "يتحرك البار {drift} أفقياً أثناء التكرار. اجعله ملاصقاً للفخذين والساقين.",
    ),
    "bar_offset": (
        "Bar drifts away from mid-foot",
        "At the bottom the bar is {offset} in front of mid-foot. Keep it over the middle of your foot.",
        "البار يبتعد عن منتصف القدم",
        "في الأسفل يبعد البار {offset} أمام منتصف القدم. أبقِه فوق منتصف القدم.",
    ),
    "bar_low": (
        "Bar reaches below the knee",
        "Good range: the bar passes the knee line each rep.",
        "البار يصل لما تحت الركبة",
        "مدى جيد: يتجاوز البار مستوى الركبة في كل تكرار.",
    ),
    "bar_high": (
        "Bar stays above the knee",
        "Fine if hamstring length limits you; otherwise hinge a little deeper to extend the range.",
        "البار يبقى فوق الركبة",
        "لا بأس إن كان طول الفخذ الخلفي يحدّك؛ وإلا فاثنِ الورك أكثر لزيادة المدى.",
    ),
    # ── tempo ──
    "tempo_fast": (
        "Slow down the lowering",
        "Lowering takes {down:.1f}s. Aim for 2–3 seconds and feel the stretch.",
        "أبطئ النزول",
        "يستغرق النزول {down:.1f} ث. استهدف 2–3 ثوانٍ وأحسّ بالشدّ.",
    ),
    "tempo_good": (
        "Controlled tempo",
        "About {down:.1f}s down and {up:.1f}s up.",
        "إيقاع متحكَّم به",
        "حوالي {down:.1f} ث للنزول و{up:.1f} ث للصعود.",
    ),
    "tempo_inconsistent": (
        "Tempo changes between reps",
        "Lowering time varies by about {cv:.0f}% across reps. Try to repeat the same speed.",
        "الإيقاع يتغير بين التكرارات",
        "يتفاوت زمن النزول بنحو {cv:.0f}% بين التكرارات. حاول تكرار نفس السرعة.",
    ),
    # ── lockout ──
    "lockout_good": (
        "Full lockout",
        "You finish standing tall ({top:.0f}° lean at the top).",
        "اكتمال الوقوف في الأعلى",
        "تنهي التكرار واقفاً بشكل مستقيم (ميلان {top:.0f}° في الأعلى).",
    ),
    "lockout_incomplete": (
        "Stand fully tall at the top",
        "You finish with {top:.0f}° of forward lean. Squeeze the glutes and stand tall each rep.",
        "قف بشكل مستقيم تماماً في الأعلى",
        "تنهي التكرار بميلان أمامي {top:.0f}°. اعصر الأرداف وقف مستقيماً في كل تكرار.",
    ),
    "lockout_lean_back": (
        "Don't lean back at the top",
        "You lean back {back:.0f}° past vertical at lockout. Stop when the hips are fully extended.",
        "لا تميل للخلف في الأعلى",
        "تميل للخلف {back:.0f}° عن العمودي عند القفل. توقف عند امتداد الورك الكامل.",
    ),
    # ── consistency / head ──
    "depth_inconsistent": (
        "Depth varies between reps",
        "Hinge depth varies by about {std:.0f}° across reps. Pick a target depth and repeat it.",
        "العمق يتفاوت بين التكرارات",
        "يتفاوت عمق الثني بنحو {std:.0f}° بين التكرارات. حدّد عمقاً ثابتاً وكرّره.",
    ),
    "neck_dev": (
        "Check head position",
        "Neck-to-spine angle reaches {neck:.0f}° at the bottom. Keep the neck in line with the spine. (Approximate — one camera angle.)",
        "راجع وضع الرأس",
        "تصل زاوية الرقبة مع العمود الفقري إلى {neck:.0f}° في الأسفل. أبقِ الرقبة على استقامة العمود الفقري. (تقدير تقريبي من زاوية كاميرا واحدة.)",
    ),
    # ── data-quality warnings ──
    "q_not_side_on": (
        "Film from the side",
        "The camera doesn't look side-on, so angles are less reliable. Place the phone at hip height, 2–3 m away, side view.",
        "صوّر من الجانب",
        "الكاميرا ليست جانبية فتقلّ دقة الزوايا. ضع الهاتف بمستوى الورك على بعد 2–3 م من الجانب.",
    ),
    "q_low_visibility": (
        "Body not clearly visible",
        "Your full body was clearly visible in only {pct:.0f}% of the video. Keep head-to-feet in frame with good light.",
        "الجسم غير واضح",
        "ظهر جسمك كاملاً بوضوح في {pct:.0f}% فقط من الفيديو. أبقِ الجسم من الرأس للقدمين داخل الكادر بإضاءة جيدة.",
    ),
    "q_few_reps": (
        "Couldn't find enough reps",
        "Found {reps} rep(s). Record at least 2 full reps with a clear hinge from standing.",
        "لم أجد تكرارات كافية",
        "تم العثور على {reps} تكرار. سجّل تكرارين كاملين على الأقل بثني واضح من الوقوف.",
    ),
}


def make_finding(key: str, severity: str, **values: Any) -> dict[str, Any]:
    title_en, detail_en, title_ar, detail_ar = _T[key]
    return {
        "key": key,
        "severity": severity,  # 'fix' | 'good' | 'info' | 'warn'
        "title": title_en,
        "detail": detail_en.format(**values),
        "title_ar": title_ar,
        "detail_ar": detail_ar.format(**values),
        "values": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in values.items() if isinstance(v, (int, float, str))},
    }
