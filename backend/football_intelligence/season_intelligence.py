"""
Season Intelligence Module — historical analysis across multiple matches.

Design principles:
  - NO fake historical data. System becomes useful as real matches accumulate.
  - If < 2 matches: return "INSUFFICIENT DATA"
  - Every comparison uses actual persisted match-level data.
  - Every trend references actual match IDs and timestamps.

Supported queries:
  - most_improved_player
  - most_declining_player
  - most_impactful_coach
  - best_defensive_improvement
  - possession_vs_chance_creation_mismatch
  - pressure_performance
  - current_vs_previous_match
  - first_5_vs_latest_5
  - team_trajectory
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from .event_provenance import Provenance


@dataclass
class SeasonQueryResult:
    """Result of a season intelligence query."""
    query: str
    status: str  # "ok", "insufficient_data", "error"
    description: str = ""
    data: List[Dict] = field(default_factory=list)
    confidence: float = 0.0
    provenance: Provenance = Provenance.NOT_AVAILABLE
    evidence: str = ""

    def to_dict(self) -> dict:
        return {
            "query": self.query,
            "status": self.status,
            "description": self.description,
            "data": self.data,
            "confidence": round(self.confidence, 3),
            "provenance": self.provenance.value,
            "evidence": self.evidence,
        }


class SeasonIntelligenceEngine:
    """Analyzes historical match data across multiple matches.

    Requires persistent match-level data from the analysis table.
    Does NOT fabricate historical data — returns INSUFFICIENT DATA when
    fewer than 2 matches are available.
    """

    def __init__(self, supabase_client=None, local_matches=None):
        """
        Args:
            supabase_client: Optional Supabase client for querying historical data.
                              If None, queries return INSUFFICIENT_DATA unless
                              local_matches is supplied.
            local_matches: Optional list of compact local corpus records.
                           Local persist is enough; remote is skipped on DNS failure.
        """
        self.supabase = supabase_client
        self.local_matches = list(local_matches or [])

    def _flatten_local_matches(self) -> List[dict]:
        """One analysis-style row per local corpus match. No fabricated player_id."""
        rows = []
        for record in self.local_matches:
            mid = record.get("match_id")
            kpi = record.get("team_kpi") or {}
            home = record.get("home")
            home_kpi = kpi.get(home) if isinstance(kpi.get(home), dict) else {}
            shots = home_kpi.get("shots")
            try:
                shots_n = int(shots) if shots is not None else None
            except (TypeError, ValueError):
                shots_n = None
            rows.append({
                "match_id": mid,
                "track_id": None,
                "player_id": None,
                "total_distance_km": None,
                "top_speed_kmh": None,
                "avg_speed_kmh": None,
                "sprint_count": None,
                "pass_accuracy": None,
                "shot_count": shots_n,
                "shots_on_target": home_kpi.get("shots_on_target"),
                "goals": record.get("score_home"),
                "assists": None,
                "tackles": home_kpi.get("tackles"),
                "interceptions": home_kpi.get("interceptions"),
                "match_rating": None,
                "created_at": record.get("date") or "",
                "home": home,
                "away": record.get("away"),
                "score_home": record.get("score_home"),
                "score_away": record.get("score_away"),
                "winner": record.get("winner"),
            })
        return rows

    def _fetch_match_analyses(self, limit: int = 50) -> List[dict]:
        """Fetch recent match analyses from local corpus, then Supabase.

        Returns empty list if neither source is available.
        """
        if self.local_matches:
            return self._flatten_local_matches()[:limit]
        if self.supabase is None:
            return []
        try:
            resp = self.supabase.table("analysis") \
                .select("match_id, track_id, team, total_distance_km, top_speed_kmh, "
                        "avg_speed_kmh, sprint_count, pass_accuracy, shot_count, "
                        "shots_on_target, goals, assists, tackles, interceptions, "
                        "match_rating, ai_summary, created_at") \
                .order("created_at", desc=False) \
                .limit(limit) \
                .execute()
            if resp.data:
                return resp.data
        except Exception:
            pass

        # Production persistence stores one complete match payload per row.
        try:
            resp = self.supabase.table("video_analyses").select(
                "match_id, analysis_data, created_at"
            ).order("created_at", desc=False).limit(limit).execute()
            flattened = []
            for row in (resp.data or []):
                payload = row.get("analysis_data") or {}
                intelligence = payload.get("match_intelligence", payload)
                for track_id, player in (intelligence.get("players", {}) or {}).items():
                    physical = player.get("physical", {}) or {}
                    def value(key):
                        item = physical.get(key, {})
                        return item.get("value") if isinstance(item, dict) else None
                    flattened.append({
                        "match_id": row.get("match_id"),
                        "track_id": int(track_id) if str(track_id).isdigit() else track_id,
                        "player_id": None,
                        "total_distance_km": (value("distance") or 0) / 1000,
                        "top_speed_kmh": value("top_speed") or 0,
                        "avg_speed_kmh": value("average_speed") or 0,
                        "sprint_count": value("sprint_count") or 0,
                        "pass_accuracy": None,
                        "shot_count": None,
                        "tackles": None,
                        "interceptions": None,
                        "match_rating": None,
                        "created_at": row.get("created_at"),
                    })
            return flattened
        except Exception:
            return []

    def _fetch_matches(self, limit: int = 20) -> List[dict]:
        """Fetch match records from Supabase."""
        if self.supabase is None:
            return []
        try:
            resp = self.supabase.table("matches") \
                .select("*") \
                .order("match_date", desc=False) \
                .limit(limit) \
                .execute()
            return resp.data if resp.data else []
        except Exception:
            return []

    def query(self, query_type: str, **kwargs) -> SeasonQueryResult:
        """Execute a season intelligence query.
        
        Args:
            query_type: One of the supported query types.
            **kwargs: Additional parameters (player_track_id, team_id, etc.)
        
        Returns:
            SeasonQueryResult with data or INSUFFICIENT DATA status.
        """
        dispatch = {
            "most_improved_player": self._most_improved_player,
            "most_declining_player": self._most_declining_player,
            "most_impactful_coach": self._most_impactful_coach,
            "best_defensive_improvement": self._best_defensive_improvement,
            "possession_vs_chance_creation_mismatch": self._possession_mismatch,
            "pressure_performance": self._pressure_performance,
            "current_vs_previous_match": self._current_vs_previous,
            "first_5_vs_latest_5": self._first_vs_latest,
            "team_trajectory": self._team_trajectory,
        }
        
        handler = dispatch.get(query_type)
        if handler is None:
            return SeasonQueryResult(
                query=query_type,
                status="error",
                description=f"Unknown query type: {query_type}",
            )
        return handler(**kwargs)

    def _insufficient(self, query: str, reason: str = "") -> SeasonQueryResult:
        """Return INSUFFICIENT DATA result."""
        return SeasonQueryResult(
            query=query,
            status="insufficient_data",
            description=f"INSUFFICIENT DATA — {reason or 'requires multiple matches with persisted analysis'}",
            confidence=0.0,
            provenance=Provenance.NOT_AVAILABLE,
            evidence="No enough historical data to compute this query.",
        )

    def _group_by_match(self, analyses: List[dict]) -> Dict[int, List[dict]]:
        """Group analysis rows by match_id."""
        groups: Dict[int, List[dict]] = {}
        for row in analyses:
            mid = row.get("match_id")
            if mid is not None:
                groups.setdefault(mid, []).append(row)
        return groups

    def _group_by_track(self, analyses: List[dict]) -> Dict[int, List[dict]]:
        """Group analysis rows by track_id across matches."""
        groups: Dict[int, List[dict]] = {}
        for row in analyses:
            tid = row.get("track_id")
            if tid is not None:
                groups.setdefault(tid, []).append(row)
        return groups

    def _most_improved_player(self, **kwargs) -> SeasonQueryResult:
        """Find player with highest improvement in key metrics across matches."""
        analyses = self._fetch_match_analyses()
        if any(r.get("player_id") is None for r in analyses):
            return self._insufficient("most_improved_player", "verified player identity is required across matches")
        if len(analyses) < 2:
            return self._insufficient("most_improved_player",
                "need at least 2 matches with persisted player analysis")

        by_track = self._group_by_track(analyses)
        improvements = []

        for track_id, rows in by_track.items():
            if len(rows) < 2:
                continue
            rows_sorted = sorted(rows, key=lambda r: r.get("created_at", ""))
            first = rows_sorted[0]
            last = rows_sorted[-1]

            # Compare total_distance_km (physical output proxy)
            first_dist = first.get("total_distance_km") or 0
            last_dist = last.get("total_distance_km") or 0
            dist_delta = last_dist - first_dist

            # Compare match_rating
            first_rating = first.get("match_rating") or 0
            last_rating = last.get("match_rating") or 0
            rating_delta = last_rating - first_rating

            improvements.append({
                "track_id": track_id,
                "matches": len(rows),
                "first_match_distance_km": round(first_dist, 3),
                "latest_match_distance_km": round(last_dist, 3),
                "distance_improvement_km": round(dist_delta, 3),
                "first_match_rating": round(first_rating, 2),
                "latest_match_rating": round(last_rating, 2),
                "rating_improvement": round(rating_delta, 2),
            })

        if not improvements:
            return self._insufficient("most_improved_player",
                "no player has data in 2+ matches")

        improvements.sort(key=lambda x: x["rating_improvement"], reverse=True)
        top = improvements[0]

        return SeasonQueryResult(
            query="most_improved_player",
            status="ok",
            description=f"Track #{top['track_id']} showed the highest rating improvement "
                        f"({top['rating_improvement']:+.2f}) across {top['matches']} matches.",
            data=improvements[:10],
            confidence=min(0.6, top["matches"] * 0.15),
            provenance=Provenance.DERIVED,
            evidence=f"Comparison based on {len(analyses)} analysis rows across "
                     f"{len(self._group_by_match(analyses))} matches. "
                     f"track_id is NOT player_id — identity not confirmed.",
        )

    def _most_declining_player(self, **kwargs) -> SeasonQueryResult:
        """Find player with largest decline in metrics across matches."""
        analyses = self._fetch_match_analyses()
        if any(r.get("player_id") is None for r in analyses):
            return self._insufficient("most_declining_player", "verified player identity is required across matches")
        if len(analyses) < 2:
            return self._insufficient("most_declining_player",
                "need at least 2 matches with persisted player analysis")

        by_track = self._group_by_track(analyses)
        declines = []

        for track_id, rows in by_track.items():
            if len(rows) < 2:
                continue
            rows_sorted = sorted(rows, key=lambda r: r.get("created_at", ""))
            first = rows_sorted[0]
            last = rows_sorted[-1]

            first_rating = first.get("match_rating") or 0
            last_rating = last.get("match_rating") or 0
            rating_delta = last_rating - first_rating

            declines.append({
                "track_id": track_id,
                "matches": len(rows),
                "first_match_rating": round(first_rating, 2),
                "latest_match_rating": round(last_rating, 2),
                "rating_decline": round(rating_delta, 2),
            })

        if not declines:
            return self._insufficient("most_declining_player",
                "no player has data in 2+ matches")

        declines.sort(key=lambda x: x["rating_decline"])
        top = declines[0]

        return SeasonQueryResult(
            query="most_declining_player",
            status="ok",
            description=f"Track #{top['track_id']} showed the largest rating decline "
                        f"({top['rating_decline']:+.2f}) across {top['matches']} matches.",
            data=declines[:10],
            confidence=min(0.6, top["matches"] * 0.15),
            provenance=Provenance.DERIVED,
            evidence=f"Comparison based on {len(analyses)} analysis rows. "
                     f"track_id ≠ player_id — identity not confirmed.",
        )

    def _most_impactful_coach(self, **kwargs) -> SeasonQueryResult:
        """Find coach with most impactful substitutions across matches.
        
        NOTE: Current schema does not store substitution impact per match.
        This requires a schema extension or JSONB field in ai_summary.
        Returns INSUFFICIENT DATA if substitution impact data is not available.
        """
        return self._insufficient("most_impactful_coach",
            "substitution impact is not persisted in the current schema. "
            "Requires adding substitution_impact JSONB to analysis table or a new table.")

    def _best_defensive_improvement(self, **kwargs) -> SeasonQueryResult:
        """Find team with best defensive improvement across matches.
        
        Uses tackle/interception counts as defensive proxy.
        """
        analyses = self._fetch_match_analyses()
        if len(analyses) < 2:
            return self._insufficient("best_defensive_improvement",
                "need at least 2 matches with persisted analysis")

        by_match = self._group_by_match(analyses)
        if len(by_match) < 2:
            return self._insufficient("best_defensive_improvement",
                "need at least 2 different matches")

        match_ids = sorted(by_match.keys())
        match_defensive = []

        for mid in match_ids:
            rows = by_match[mid]
            total_tackles = sum((r.get("tackles") or 0) for r in rows)
            total_interceptions = sum((r.get("interceptions") or 0) for r in rows)
            match_defensive.append({
                "match_id": mid,
                "total_tackles": total_tackles,
                "total_interceptions": total_interceptions,
                "defensive_actions": total_tackles + total_interceptions,
            })

        # Compare first vs last
        first_def = match_defensive[0]["defensive_actions"]
        last_def = match_defensive[-1]["defensive_actions"]
        improvement = last_def - first_def

        return SeasonQueryResult(
            query="best_defensive_improvement",
            status="ok",
            description=f"Defensive actions changed from {first_def} (match {match_defensive[0]['match_id']}) "
                        f"to {last_def} (match {match_defensive[-1]['match_id']}), "
                        f"delta={improvement:+d}.",
            data=match_defensive,
            confidence=min(0.5, len(match_ids) * 0.1),
            provenance=Provenance.DERIVED,
            evidence=f"Based on tackle+interception counts from {len(match_ids)} matches. "
                     f"NOTE: tackle/interception counts may be 0 if not measured (NOT_AVAILABLE).",
        )

    def _possession_mismatch(self, **kwargs) -> SeasonQueryResult:
        """Identify matches where possession was high but chance creation was low.
        
        Requires pass_accuracy and shot_count data.
        """
        analyses = self._fetch_match_analyses()
        if len(analyses) < 1:
            return self._insufficient("possession_vs_chance_creation_mismatch",
                "no match data available")

        # Check if we have meaningful data
        has_pass_data = any(r.get("pass_accuracy") not in (None, 0) for r in analyses)
        has_shot_data = any(r.get("shot_count") not in (None, 0) for r in analyses)

        if not has_pass_data or not has_shot_data:
            return self._insufficient("possession_vs_chance_creation_mismatch",
                "pass_accuracy or shot_count not available in persisted data")

        by_match = self._group_by_match(analyses)
        mismatches = []

        for mid, rows in by_match.items():
            total_pass_acc = sum((r.get("pass_accuracy") or 0) for r in rows)
            total_shots = sum((r.get("shot_count") or 0) for r in rows)
            if total_pass_acc > 50 and total_shots < 3:
                mismatches.append({
                    "match_id": mid,
                    "avg_pass_accuracy": round(total_pass_acc / len(rows), 1),
                    "total_shots": total_shots,
                    "mismatch": "high possession, low chance creation",
                })

        return SeasonQueryResult(
            query="possession_vs_chance_creation_mismatch",
            status="ok" if mismatches else "ok",
            description=f"Found {len(mismatches)} match(es) with possession/chance mismatch." if mismatches
                        else "No possession/chance mismatch detected.",
            data=mismatches,
            confidence=0.4 if mismatches else 0.3,
            provenance=Provenance.DERIVED,
            evidence=f"Based on pass_accuracy and shot_count from {len(by_match)} match(es).",
        )

    def _pressure_performance(self, **kwargs) -> SeasonQueryResult:
        """Analyze team performance under pressure across matches.
        
        NOTE: Current pipeline does not persist pressure event counts.
        """
        return self._insufficient("pressure_performance",
            "pressure event counts are not persisted in the current schema. "
            "Requires adding pressure_count to analysis table or storing in JSONB.")

    def _current_vs_previous(self, **kwargs) -> SeasonQueryResult:
        """Compare the most recent match to the previous one."""
        analyses = self._fetch_match_analyses()
        by_match = self._group_by_match(analyses)
        match_ids = sorted(by_match.keys())

        if len(match_ids) < 2:
            return self._insufficient("current_vs_previous_match",
                "need at least 2 matches")

        prev_mid = match_ids[-2]
        curr_mid = match_ids[-1]
        prev_rows = by_match[prev_mid]
        curr_rows = by_match[curr_mid]

        comparison = {
            "previous_match_id": prev_mid,
            "current_match_id": curr_mid,
            "previous_avg_distance_km": round(
                sum((r.get("total_distance_km") or 0) for r in prev_rows) / max(len(prev_rows), 1), 3),
            "current_avg_distance_km": round(
                sum((r.get("total_distance_km") or 0) for r in curr_rows) / max(len(curr_rows), 1), 3),
            "previous_avg_rating": round(
                sum((r.get("match_rating") or 0) for r in prev_rows) / max(len(prev_rows), 1), 2),
            "current_avg_rating": round(
                sum((r.get("match_rating") or 0) for r in curr_rows) / max(len(curr_rows), 1), 2),
            "previous_player_count": len(prev_rows),
            "current_player_count": len(curr_rows),
        }
        comparison["distance_delta"] = round(
            comparison["current_avg_distance_km"] - comparison["previous_avg_distance_km"], 3)
        comparison["rating_delta"] = round(
            comparison["current_avg_rating"] - comparison["previous_avg_rating"], 2)

        return SeasonQueryResult(
            query="current_vs_previous_match",
            status="ok",
            description=f"Match {curr_mid} vs Match {prev_mid}: "
                        f"avg rating {comparison['rating_delta']:+.2f}, "
                        f"avg distance {comparison['distance_delta']:+.3f} km.",
            data=[comparison],
            confidence=0.5,
            provenance=Provenance.DERIVED,
            evidence=f"Comparing {len(prev_rows)} players (prev) vs {len(curr_rows)} players (current). "
                     f"track_id ≠ player_id — cross-match player matching not confirmed.",
        )

    def _first_vs_latest(self, **kwargs) -> SeasonQueryResult:
        """Compare first 5 matches vs latest 5 matches."""
        analyses = self._fetch_match_analyses(limit=200)
        by_match = self._group_by_match(analyses)
        match_ids = sorted(by_match.keys())

        if len(match_ids) < 2:
            return self._insufficient("first_5_vs_latest_5",
                "need at least 2 matches")

        n = min(5, len(match_ids) // 2)
        if n < 1:
            return self._insufficient("first_5_vs_latest_5",
                "need at least 2 matches")

        early_ids = match_ids[:n]
        late_ids = match_ids[-n:]

        def avg_metrics(match_ids_list):
            rows = []
            for mid in match_ids_list:
                rows.extend(by_match.get(mid, []))
            if not rows:
                return {"avg_distance_km": 0, "avg_rating": 0, "player_count": 0}
            return {
                "avg_distance_km": round(sum((r.get("total_distance_km") or 0) for r in rows) / len(rows), 3),
                "avg_rating": round(sum((r.get("match_rating") or 0) for r in rows) / len(rows), 2),
                "player_count": len(rows),
            }

        early = avg_metrics(early_ids)
        late = avg_metrics(late_ids)

        return SeasonQueryResult(
            query="first_5_vs_latest_5",
            status="ok",
            description=f"First {n} matches vs latest {n} matches: "
                        f"avg rating {early['avg_rating']:.2f} → {late['avg_rating']:.2f} "
                        f"(delta {late['avg_rating'] - early['avg_rating']:+.2f}), "
                        f"avg distance {early['avg_distance_km']:.3f} → {late['avg_distance_km']:.3f} km.",
            data=[{"period": "first_5", **early, "match_ids": early_ids},
                  {"period": "latest_5", **late, "match_ids": late_ids}],
            confidence=min(0.7, n * 0.14),
            provenance=Provenance.DERIVED,
            evidence=f"Comparing {n} early matches vs {n} late matches. "
                     f"track_id ≠ player_id — cross-match player matching not confirmed.",
        )

    def _team_trajectory(self, **kwargs) -> SeasonQueryResult:
        """Show team trajectory across matches."""
        analyses = self._fetch_match_analyses(limit=100)
        by_match = self._group_by_match(analyses)
        match_ids = sorted(by_match.keys())

        if len(match_ids) < 2:
            return self._insufficient("team_trajectory",
                "need at least 2 matches")

        trajectory = []
        for mid in match_ids:
            rows = by_match[mid]
            trajectory.append({
                "match_id": mid,
                "avg_distance_km": round(
                    sum((r.get("total_distance_km") or 0) for r in rows) / max(len(rows), 1), 3),
                "avg_rating": round(
                    sum((r.get("match_rating") or 0) for r in rows) / max(len(rows), 1), 2),
                "player_count": len(rows),
                "total_sprints": sum((r.get("sprint_count") or 0) for r in rows),
            })

        return SeasonQueryResult(
            query="team_trajectory",
            status="ok",
            description=f"Team trajectory across {len(match_ids)} matches: "
                        f"avg rating {trajectory[0]['avg_rating']:.2f} → {trajectory[-1]['avg_rating']:.2f}.",
            data=trajectory,
            confidence=min(0.7, len(match_ids) * 0.1),
            provenance=Provenance.DERIVED,
            evidence=f"Based on {len(analyses)} analysis rows across {len(match_ids)} matches.",
        )

    def get_summary(self) -> dict:
        """Return a summary of available season intelligence."""
        analyses = self._fetch_match_analyses()
        by_match = self._group_by_match(analyses)
        match_count = len(by_match)
        player_count = len(self._group_by_track(analyses))

        local_n = len(self.local_matches)
        if local_n and match_count == 0:
            match_count = local_n
        return {
            "total_matches_analyzed": match_count,
            "total_player_tracks": player_count,
            "total_analysis_rows": len(analyses),
            "local_corpus_matches": local_n,
            "status": "ok" if match_count >= 2 else "insufficient_data",
            "message": (f"{match_count} match(es) with {len(analyses)} analysis rows. "
                       f"Season intelligence {'available' if match_count >= 2 else 'requires 2+ matches'}."),
            "available_queries": [
                "most_improved_player", "most_declining_player",
                "best_defensive_improvement", "current_vs_previous_match",
                "first_5_vs_latest_5", "team_trajectory",
                "possession_vs_chance_creation_mismatch",
            ],
            "unavailable_queries": [
                "most_impactful_coach (substitution impact not persisted)",
                "pressure_performance (pressure events not persisted)",
            ],
            "provenance": Provenance.DERIVED.value if match_count >= 2 else Provenance.NOT_AVAILABLE.value,
        }

    def summarize_local_round(self) -> dict:
        """Match-level season note from the local corpus. No fabricated identity."""
        records = self.local_matches
        if len(records) < 2:
            return self._insufficient(
                "local_round", "need at least 2 persisted local matches"
            ).to_dict()
        rows = []
        for rec in records:
            rows.append({
                "match_id": rec.get("match_id"),
                "home": rec.get("home"),
                "away": rec.get("away"),
                "score_home": rec.get("score_home"),
                "score_away": rec.get("score_away"),
                "winner": rec.get("winner"),
                "date": rec.get("date"),
            })
        return {
            "query": "local_round",
            "status": "ok",
            "description": f"{len(records)} persisted local matches in the season corpus.",
            "data": rows,
            "confidence": min(0.7, 0.2 * len(records)),
            "provenance": Provenance.DERIVED.value,
            "evidence": "Local JSON corpus under reports/. No remote write.",
        }
