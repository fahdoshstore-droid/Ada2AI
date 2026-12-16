"""Technology-neutral TV/presenter handoff built from match intelligence."""
from __future__ import annotations
from copy import deepcopy


def build_tv_package(match_intelligence: dict, *, match_metadata: dict | None = None) -> dict:
    """Expose broadcast-ready data without adding unsupported football facts."""
    intel = match_intelligence or {}
    editorial = intel.get("editorial", {}) or {}
    graphics = intel.get("graphics", {}) or {}
    stories = deepcopy(editorial.get("stories", []))
    script = deepcopy(editorial.get("script", {}))
    return {
        "schema_version": "1.0",
        "match_metadata": deepcopy(match_metadata or {}),
        "graphics": graphics,
        "presenter_handoff": {
            "talking_points": [
                {"text": s.get("headline", ""), "source": "editorial engine",
                 "provenance": s.get("provenance", "UNAVAILABLE"),
                 "confidence": s.get("confidence", 0)} for s in stories
            ],
            "script_sections": script.get("sections", []),
            "voice_audio": "UNAVAILABLE",
            "virtual_presenter": "UNAVAILABLE",
            "final_broadcast_video": "UNAVAILABLE",
        },
        "story_cards": stories,
        "provenance": "DERIVED",
        "note": "Rendering/voice layers consume this package; they do not create facts.",
    }



def build_weekly_tv_package(weekly_package: dict, *, voice_audio=None, video_path=None) -> dict:
    """Presenter handoff for a weekly round. Does not invent football facts."""
    package = weekly_package or {}
    script = package.get("script") or {}
    sections = deepcopy(script.get("sections") or [])
    stories = deepcopy(package.get("stories") or [])
    graphics = deepcopy(package.get("graphics") or {})
    presenter = deepcopy(package.get("presenter") or {})
    voice = voice_audio or presenter.get("voice_audio") or "UNAVAILABLE"
    video = video_path or presenter.get("final_broadcast_video") or "UNAVAILABLE"
    return {
        "schema_version": "1.1",
        "package_type": "weekly_round",
        "graphics": graphics,
        "presenter_handoff": {
            "talking_points": [
                {"text": s.get("headline") or s.get("headline_ar") or "",
                 "source": "weekly harvest"}
                for s in stories
            ],
            "script_sections": sections,
            "voice_audio": voice,
            "virtual_presenter": presenter.get("virtual_presenter") or "not_built",
            "final_broadcast_video": video,
        },
        "story_cards": stories,
        "provenance": "DERIVED",
        "note": "Rendering/voice layers consume this package; they do not create facts.",
    }
