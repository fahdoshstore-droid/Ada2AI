"""Weekly round harvest + local season corpus + substitution timeline impact."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

ROOT = Path(__file__).resolve().parents[2]
MATCHES = [
    ROOT / "reports/match-analysis/city-liverpool-05ny1bmo-Kk/match-intelligence-report.json",
    ROOT / "reports/match-analysis/bahrain-saudi-mdNkud69R7o/match-intelligence-report.json",
    ROOT / "reports/match-analysis/muharraq-riffa-lhJX-605nkY/match-intelligence-report.json",
]


def _reports():
    return [json.loads(p.read_text(encoding="utf-8")) for p in MATCHES if p.exists()]


def test_local_corpus_makes_season_nonzero(tmp_path):
    from football_intelligence.season_corpus import persist_reports, load_corpus
    from football_intelligence.season_intelligence import SeasonIntelligenceEngine

    reports = _reports()
    assert len(reports) == 3
    persist_reports(reports, tmp_path)
    loaded = load_corpus(tmp_path)
    assert len(loaded) == 3
    engine = SeasonIntelligenceEngine(local_matches=loaded)
    summary = engine.get_summary()
    assert summary["total_matches_analyzed"] >= 2
    assert summary["status"] == "ok"
    empty = SeasonIntelligenceEngine(supabase_client=None)
    assert empty.get_summary()["total_matches_analyzed"] == 0


def test_al_obood_incoming_scored():
    from football_intelligence.season_corpus import compact_match
    from football_intelligence.substitution_impact import analyze_match_substitutions, pick_clear_cases

    reports = _reports()
    saudi = compact_match(reports[1])
    cards = analyze_match_substitutions(saudi)
    clear = pick_clear_cases(cards)
    names = " ".join(" ".join(c.get("incoming") or []) for c in clear)
    assert "Al-Obood" in names or "Obood" in names
    scored = [c for c in cards if c.get("kind") == "incoming_scored"]
    assert scored, "Al-Obood coming on at 61 and scoring at 78 must be a timeline case"
    assert scored[0]["causal_claim"] is False


def test_weekly_script_has_nine_named_sections():
    from football_intelligence.weekly_round import build_weekly_package, SCRIPT_SECTIONS
    from football_intelligence.editorial_engine import EditorialEngine
    from football_intelligence.tv_package import build_weekly_tv_package, build_tv_package

    package = build_weekly_package(_reports())
    ids = [s["id"] for s in package["script"]["sections"]]
    expected = [row[0] for row in SCRIPT_SECTIONS]
    assert ids == expected
    assert package["season"]["total_matches_analyzed"] == 3
    assert package["presenter"]["virtual_presenter"] == "not_built"
    gist = package["harvest"]["gist_ar"]
    assert "هالاند" in gist or "سيتي" in gist
    assert "YouTube" not in gist and "FotMob" not in gist and "YOLO" not in gist
    wrapped = EditorialEngine().generate_weekly_round_script(package)
    assert [s["id"] for s in wrapped.to_dict()["sections"]] == expected
    weekly_tv = build_weekly_tv_package(package)
    assert weekly_tv["presenter_handoff"]["virtual_presenter"] == "not_built"
    # existing contract still holds for single-match packages
    basic = build_tv_package({"editorial": {"stories": [{"headline": "x", "provenance": "HEURISTIC"}],
                                           "script": {"sections": [{"content": "y"}]}},
                              "graphics": {}})
    assert basic["presenter_handoff"]["voice_audio"] == "UNAVAILABLE"


def test_reconstruction_only_when_timeline_supports():
    from football_intelligence.weekly_round import build_weekly_package
    package = build_weekly_package(_reports())
    recs = package["reconstructions"]
    assert recs, "the round has at least one clear reconstruction case"
    for rec in recs:
        assert rec.get("visual_3d") is False
        assert rec.get("original_ar")
