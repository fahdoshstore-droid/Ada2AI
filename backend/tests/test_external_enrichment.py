from football_intelligence.external_enrichment import normalize_fotmob_payload, normalized_to_report_data, validate_match_identity


META = {"teams": {"home": "Bahrain", "away": "Saudi Arabia"}, "date": "2025-06-05", "competition": "AFC Asian Qualifiers Road to 26", "venue": "Bahrain National Stadium"}
SOURCE = {"name": "FotMob", "url": "https://www.fotmob.com/matches/bahrain-vs-saudi-arabia/1jukab", "source_class": "trusted_provider", "retrieved_at": "2026-08-26T00:00:00+00:00"}


def payload():
    return {"props": {"pageProps": {"general": {"homeTeam": {"name": "Bahrain"}, "awayTeam": {"name": "Saudi Arabia"}, "matchTimeUTCDate": "2025-06-05T16:00:00Z", "leagueName": "World Cup Qualification AFC 3rd Round Grp. C"}, "content": {"matchFacts": {"events": {"events": [{"type": "Goal", "time": 16, "isHome": False, "fullName": "Musab Al-Juwayr", "homeScore": 0, "awayScore": 1}, {"type": "Half", "time": 90, "halfStrKey": "fulltime_short", "homeScore": 0, "awayScore": 2}, {"type": "Substitution", "time": 61, "isHome": False, "swap": [{"name": "In Player"}, {"name": "Out Player"}] }]}, "infoBox": {"Stadium": {"name": "Bahrain National Stadium"}}}, "stats": {"Periods": {"All": {"stats": [{"stats": [{"key": "total_shots", "stats": [17, 10]}]}]}}}, "lineup": {"homeTeam": {"formation": "4-4-2", "coach": {"name": "Dragan Talajić"}, "starters": [], "subs": []}, "awayTeam": {"formation": "4-3-3", "coach": {"name": "Hervé Renard"}, "starters": [], "subs": []}}, "playerStats": {}}}}}


def test_identity_requires_multiple_matching_signals():
    assert validate_match_identity(META, {"home_team": "Bahrain", "away_team": "Saudi Arabia", "date": "2025-06-05", "competition": "World Cup Qualification AFC 3rd Round Grp. C", "venue": "Bahrain National Stadium"})["status"] == "verified"
    assert validate_match_identity(META, {"home_team": "Bahrain", "away_team": "Saudi Arabia", "date": "2024-06-05", "competition": "World Cup Qualification", "venue": "Bahrain National Stadium"})["status"] == "conflict"


def test_normalization_preserves_source_and_report_view():
    normalized = normalize_fotmob_payload(payload(), META, SOURCE)
    assert normalized["match_identity"]["validation"]["status"] == "verified"
    assert normalized["team_statistics"]["Bahrain"]["shots"]["value"] == 17
    assert normalized["events"][0]["provenance"] == "EXTERNAL VERIFIED"
    assert normalized["events"][2]["players"][0]["direction"] == "in"
    view = normalized_to_report_data(normalized)
    assert view["match_stats"]["Bahrain"]["shots"] == 17
    assert view["formations"]["Saudi Arabia"] == "4-3-3"
