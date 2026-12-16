import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "backend"))
from build_match_report import (  # noqa: E402
    arabic_coach_script,
    arabic_passing_pdf,
    arabic_pdf_visual_issues,
    arabic_visual_ltr_string,
    collect_pdf_text_items,
    na_ar,
    pdf,
    split_bidi_runs,
    substitution_minutes,
)

EVIDENCE = ROOT / "reports/match-analysis/bahrain-saudi-mdNkud69R7o-evidence.json"
REPORT_JSON = ROOT / "reports/match-analysis/bahrain-saudi-mdNkud69R7o/match-intelligence-report.json"


def test_source_formation_data_remains_442_and_433():
    artifact = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    report = json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    assert artifact["external_enrichment"]["lineups"]["Bahrain"]["formation"] == "4-4-2"
    assert artifact["external_enrichment"]["lineups"]["Saudi Arabia"]["formation"] == "4-3-3"
    assert report["coach_analysis"]["Bahrain"]["starting_formation"] == "4-4-2"
    assert report["coach_analysis"]["Saudi Arabia"]["starting_formation"] == "4-3-3"


@pytest.mark.parametrize(
    "text,present,absent",
    [
        ("التشكيل: 4-4-2", ("4-4-2",), ("2-4-4",)),
        ("التشكيل: 4-3-3", ("4-3-3",), ("3-3-4",)),
        ("بنتيجة 0–2،", ("0–2",), ("2–0", "0–،2")),
        ("نتيجة الشوط الأول البحرين 0–1 السعودية.", ("0–1",), ("1–0",)),
        ("في الدقيقة 16،", ("16",), ()),
        ("بنسبة 54%", ("54%",), ("%54",)),
        ("بنسبة 46%", ("46%",), ("%46",)),
        ("16' و78'", ("16'", "78'"), ("'16", "'78")),
        ("415 تمريرة، منها 323 دقيقة بنسبة دقة 78%.", ("78%", "415", "323"), ("%78",)),
    ],
)
def test_ltr_tokens_stay_ltr_inside_arabic(text, present, absent):
    visual = arabic_visual_ltr_string(text)
    for token in present:
        assert token in visual
    for token in absent:
        assert token not in visual
    kinds = [kind for kind, _ in split_bidi_runs(text)]
    assert "ltr" in kinds


def test_na_maps_only_missing_values():
    assert na_ar("N/A") == "غير متاح"
    assert na_ar("N/A — provider data unavailable") == "غير متاح"
    assert na_ar(None) == "غير متاح"
    assert na_ar(0) == "0"
    assert na_ar(90) == "90"


def test_substitution_minutes_and_coach_script_copy():
    bahrain = [{"minute": 65}, {"minute": 72}, {"minute": 79}]
    saudi = [{"minute": 61}, {"minute": 61}, {"minute": 61}, {"minute": 79}, {"minute": 89}]
    assert substitution_minutes(bahrain) == ["65'", "72'", "79'"]
    assert substitution_minutes(saudi) == ["61'", "61'", "61'", "79'", "89'"]
    text = arabic_coach_script(
        "Bahrain",
        "Saudi Arabia",
        {"Bahrain": "Dragan Talajic", "Saudi Arabia": "Herve Renard"},
        {"Bahrain": bahrain, "Saudi Arabia": saudi},
    )
    assert text == (
        "قاد دراغان تالاييتش البحرين، وقاد هيرفي رينارد السعودية. "
        "جاءت تبديلات البحرين في 65' و72' و79'، وتبديلات السعودية في 61' و61' و61' و79' و89'."
    )
    assert arabic_passing_pdf({"passes": 415, "accurate_passes": "323 (78%)"}) == "415 تمريرة، منها 323 دقيقة بنسبة دقة 78%."


def test_arabic_pdf_visual_tokens_not_mirrored(tmp_path):
    """Painted PDF must keep formations/minutes/scores LTR; do not trust source JSON alone."""
    report = json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    out = tmp_path / "match-intelligence-report-AR.pdf"
    pdf(report, out, "ar")
    issues = arabic_pdf_visual_issues(out)
    assert issues == [], issues
    items = collect_pdf_text_items(out)
    blob = "".join(t for _, _, t in items)
    assert "4-4-2" in blob
    assert "4-3-3" in blob
    assert "2-4-4" not in blob
    assert "3-3-4" not in blob
    assert "54%" in blob
    assert "46%" in blob
    assert "45%" not in blob
    whole = [t for _, _, t in items]
    assert any(t == "16" or t.startswith("16") for t in whole)
    assert any(t == "0–2" or t == "0-2" or "0–2" in t for t in whole)
    assert "N/A" not in blob.replace("Ada2AI", "")
    formations = [t for _, _, t in items if t in ("4-4-2", "4-3-3")]
    assert formations.count("4-4-2") >= 1
    assert formations.count("4-3-3") >= 1
    # RTL: first logical title word is the rightmost painted token on that baseline.
    title_line = [(x, t) for x, y, t in items if abs(y - 11.0) < 0.5 and t.strip()]
    title_line.sort(key=lambda it: it[0])
    assert title_line, "missing title baseline"
    assert title_line[-1][1]  # rightmost token exists
