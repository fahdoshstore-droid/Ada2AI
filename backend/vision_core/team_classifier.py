"""Team assignment by clustering kit colours — no hard-coded team colours.

Replaces the 2026-11-05 red/white rule (``JerseyColorTeamClassifier``), which
only worked when one team wore red and the other white.

Method
------
1. For every person detection, sample the torso (upper-middle of the box),
   drop grass-coloured pixels, and take the median colour in CIE Lab
   (perceptually uniform, so distances are comparable across hues).
2. Each track gets one colour: the median of its samples.
3. Fit: weighted k-means (deterministic, seeded) on the tracks seen during the
   first ``fit_window_seconds`` of the match. Clusters whose centres are
   closer than ``merge_delta_e`` are merged (same kit under different light).
   The two heaviest clusters are the teams; the remaining small clusters are
   the referee(s) and goalkeepers, which wear kits distinct from both teams.
4. Every track (also ones first seen later) is assigned to the nearest team
   centre if it lies within that team's acceptance radius and is not closer
   to a referee/goalkeeper centre; otherwise it is "other" (no team).

Limitations: goalkeepers are not attached to their team (that needs position
near a goal) and the referee is not told apart from goalkeepers; both are
just excluded. Team labels 1/2 are anonymous, never club identity.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

ROLE_TEAM = "team"
ROLE_OTHER = "other"          # referee or goalkeeper (excluded)
ROLE_UNKNOWN = "unknown"      # not enough colour evidence
ROLE_GOALKEEPER = "goalkeeper"  # an "other" track that stays in one penalty area


def _kmeans_weighted(X: np.ndarray, w: np.ndarray, k: int, seed: int = 0,
                     n_init: int = 8, iters: int = 50) -> Tuple[np.ndarray, np.ndarray]:
    """Deterministic weighted k-means with k-means++ seeding."""
    rng = np.random.RandomState(seed)
    best = None
    n = len(X)
    for _ in range(n_init):
        centers = [X[rng.choice(n, p=w / w.sum())]]
        for _ in range(1, k):
            d2 = np.min(((X[:, None, :] - np.array(centers)[None]) ** 2).sum(-1), axis=1)
            p = d2 * w
            if p.sum() <= 0:
                centers.append(X[rng.randint(n)])
            else:
                centers.append(X[rng.choice(n, p=p / p.sum())])
        C = np.array(centers, dtype=np.float64)
        for _ in range(iters):
            labels = np.argmin(((X[:, None, :] - C[None]) ** 2).sum(-1), axis=1)
            newC = C.copy()
            for j in range(k):
                m = labels == j
                if m.any():
                    newC[j] = np.average(X[m], axis=0, weights=w[m])
            if np.allclose(newC, C):
                break
            C = newC
        labels = np.argmin(((X[:, None, :] - C[None]) ** 2).sum(-1), axis=1)
        inertia = float((w * ((X - C[labels]) ** 2).sum(-1)).sum())
        if best is None or inertia < best[0] - 1e-9:
            best = (inertia, C, labels)
    return best[1], best[2]


def _lab_to_hex(lab: np.ndarray) -> str:
    pixel = np.array([[[
        np.clip(lab[0] * 255.0 / 100.0, 0, 255),
        np.clip(lab[1] + 128.0, 0, 255),
        np.clip(lab[2] + 128.0, 0, 255),
    ]]], dtype=np.uint8)
    b, g, r = cv2.cvtColor(pixel, cv2.COLOR_LAB2BGR)[0, 0]
    return f"#{int(r):02x}{int(g):02x}{int(b):02x}"


class KitColourTeamClassifier:
    """Unsupervised two-team split from kit colours."""

    def __init__(
        self,
        min_samples: int = 4,             # min tracks needed to attempt a split
        fit_window_seconds: float = 90.0,
        min_track_samples: int = 3,       # preferred samples per fitted track
        max_clusters: int = 5,
        merge_delta_e: float = 12.0,
        min_team_separation: float = 15.0,
        min_team_share: float = 0.15,
        accept_floor: float = 14.0,
        accept_factor: float = 3.0,
    ):
        self.min_samples = min_samples
        self.fit_window_seconds = fit_window_seconds
        self.min_track_samples = min_track_samples
        self.max_clusters = max_clusters
        self.merge_delta_e = merge_delta_e
        self.min_team_separation = min_team_separation
        self.min_team_share = min_team_share
        self.accept_floor = accept_floor
        self.accept_factor = accept_factor
        self._samples: Dict[int, List[Tuple[Optional[float], np.ndarray]]] = defaultdict(list)
        self._first_ts: Optional[float] = None
        self.roles: Dict[int, str] = {}

    # ── sampling ───────────────────────────────────────────────
    @staticmethod
    def _torso_crop(frame: np.ndarray, bbox) -> np.ndarray:
        height, width = frame.shape[:2]
        x1, y1, x2, y2 = [int(max(0, v)) for v in bbox]
        x1, x2 = min(x1, width - 1), min(x2, width)
        y1, y2 = min(y1, height - 1), min(y2, height)
        if x2 <= x1 or y2 <= y1:
            return np.empty((0, 0, 3), dtype=np.uint8)
        return frame[
            y1 + int((y2 - y1) * 0.15): y1 + int((y2 - y1) * 0.55),
            x1 + int((x2 - x1) * 0.25): x1 + int((x2 - x1) * 0.75),
        ]

    @staticmethod
    def torso_colour(frame: np.ndarray, bbox) -> Optional[np.ndarray]:
        """Median Lab colour (L 0-100, a/b centred) of the non-grass torso."""
        crop = KitColourTeamClassifier._torso_crop(frame, bbox)
        if crop.size == 0 or crop.shape[0] * crop.shape[1] < 12:
            return None
        pix = crop.reshape(-1, 3)
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV).reshape(-1, 3)
        grass = (hsv[:, 0] >= 35) & (hsv[:, 0] <= 85) & (hsv[:, 1] >= 60) & (hsv[:, 2] >= 40)
        keep = pix[~grass]
        # A green kit is mostly "grass": then keep every pixel instead.
        if len(keep) < 0.3 * len(pix):
            keep = pix
        lab = cv2.cvtColor(keep.reshape(-1, 1, 3), cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float64)
        med = np.median(lab, axis=0)
        return np.array([med[0] * 100.0 / 255.0, med[1] - 128.0, med[2] - 128.0])

    def add_detection(self, frame: np.ndarray, bbox, track_id: int,
                      timestamp: Optional[float] = None) -> None:
        if track_id is None or track_id < 0 or frame is None:
            return
        colour = self.torso_colour(frame, bbox)
        if colour is None:
            return
        if timestamp is not None and (self._first_ts is None or timestamp < self._first_ts):
            self._first_ts = timestamp
        self._samples[track_id].append((timestamp, colour))

    # ── classification ─────────────────────────────────────────
    def _track_colours(self, window_only: bool) -> Dict[int, Tuple[np.ndarray, int]]:
        out = {}
        limit = None
        if window_only and self._first_ts is not None:
            limit = self._first_ts + self.fit_window_seconds
        for tid, samples in self._samples.items():
            cols = [c for ts, c in samples if limit is None or ts is None or ts <= limit]
            if cols:
                out[tid] = (np.median(np.array(cols), axis=0), len(cols))
        return out

    def _failure(self, reason: str, considered: int) -> Tuple[Dict[int, int], dict]:
        self.roles = {tid: ROLE_UNKNOWN for tid in self._samples}
        return {}, {
            "method": "kit_colour_kmeans_lab",
            "provenance": "heuristic",
            "status": "NOT_AVAILABLE",
            "reason": reason,
            "tracks_considered": considered,
            "team_1_count": 0, "team_2_count": 0, "other_count": 0,
            "unknown_count": len(self._samples),
            "roles": {str(t): r for t, r in self.roles.items()},
            "fallback_used": False,
            "note": "No position-based fallback: teams stay unknown instead of guessed.",
            "validation_status": "not_validated_without_ground_truth",
        }

    def classify(self) -> Tuple[Dict[int, int], dict]:
        fit = self._track_colours(window_only=True)
        rich = {t: v for t, v in fit.items() if v[1] >= self.min_track_samples}
        window_note = "fit on tracks seen in the opening window"
        if len(rich) >= self.min_samples:
            fit = rich
        elif len(fit) < self.min_samples:
            fit = self._track_colours(window_only=False)
            window_note = "opening window too sparse; fit on all tracks"
        if len(fit) < self.min_samples:
            return self._failure(f"only {len(fit)} tracks with kit colour (need {self.min_samples})", len(fit))

        tids = sorted(fit)
        X = np.array([fit[t][0] for t in tids])
        w = np.array([min(fit[t][1], 50) for t in tids], dtype=np.float64)
        k = int(min(self.max_clusters, max(2, len(tids) // 3), len(tids)))
        C, labels = _kmeans_weighted(X, w, k)

        # Merge clusters that are the same kit (lighting/shadow splits),
        # heaviest first absorbing lighter neighbours.
        weights = np.array([w[labels == j].sum() for j in range(k)])
        order = list(np.argsort(-weights))
        groups: List[List[int]] = []
        for j in order:
            if weights[j] <= 0:
                continue
            for g in groups:
                if np.linalg.norm(C[j] - C[g[0]]) < self.merge_delta_e:
                    g.append(j)
                    break
            else:
                groups.append([j])
        group_of = {j: gi for gi, g in enumerate(groups) for j in g}
        g_labels = np.array([group_of.get(l, -1) for l in labels])
        g_weight = np.array([w[g_labels == gi].sum() for gi in range(len(groups))])
        g_centre = np.array([np.average(X[g_labels == gi], axis=0, weights=w[g_labels == gi])
                             for gi in range(len(groups))])

        if len(groups) < 2:
            return self._failure("all kits fall in one colour cluster", len(tids))
        top = list(np.argsort(-g_weight)[:2])
        share = g_weight[top[1]] / g_weight.sum()
        separation = float(np.linalg.norm(g_centre[top[0]] - g_centre[top[1]]))
        if share < self.min_team_share:
            return self._failure(f"second kit cluster too small ({share:.0%} of tracks)", len(tids))
        if separation < self.min_team_separation:
            return self._failure(f"team kits not separable (delta E {separation:.1f})", len(tids))

        # Deterministic anonymous ids: team 1 = darker kit centre.
        top.sort(key=lambda gi: tuple(g_centre[gi]))
        team_centre = {1: g_centre[top[0]], 2: g_centre[top[1]]}
        other_centres = [g_centre[gi] for gi in range(len(groups)) if gi not in top]
        radius = {}
        for team, gi in ((1, top[0]), (2, top[1])):
            d = np.linalg.norm(X[g_labels == gi] - g_centre[gi], axis=1)
            spread = float(np.median(d)) if len(d) else 0.0
            radius[team] = max(self.accept_floor, self.accept_factor * spread)

        assignments: Dict[int, int] = {}
        self.roles = {}
        for tid, (colour, _) in self._track_colours(window_only=False).items():
            d1 = float(np.linalg.norm(colour - team_centre[1]))
            d2 = float(np.linalg.norm(colour - team_centre[2]))
            team, d = (1, d1) if d1 <= d2 else (2, d2)
            d_other = min((float(np.linalg.norm(colour - c)) for c in other_centres), default=np.inf)
            if d <= radius[team] and d < d_other:
                assignments[tid] = team
                self.roles[tid] = ROLE_TEAM
            else:
                self.roles[tid] = ROLE_OTHER

        counts = {r: sum(1 for v in self.roles.values() if v == r) for r in (ROLE_TEAM, ROLE_OTHER)}
        info = {
            "method": "kit_colour_kmeans_lab",
            "provenance": "heuristic",
            "status": "CLUSTERED",
            "fit": window_note,
            "fit_window_seconds": self.fit_window_seconds,
            "tracks_considered": len(self._samples),
            "tracks_fitted": len(tids),
            "clusters": int(k),
            "team_1_count": sum(1 for v in assignments.values() if v == 1),
            "team_2_count": sum(1 for v in assignments.values() if v == 2),
            "other_count": counts[ROLE_OTHER],
            "unknown_count": 0,
            "team_kits": {
                "1": {"lab": [round(float(v), 1) for v in team_centre[1]], "hex": _lab_to_hex(team_centre[1])},
                "2": {"lab": [round(float(v), 1) for v in team_centre[2]], "hex": _lab_to_hex(team_centre[2])},
            },
            "other_kits": [_lab_to_hex(c) for c in other_centres],
            "team_separation_delta_e": round(separation, 1),
            "roles": {str(t): r for t, r in self.roles.items()},
            "fallback_used": False,
            "note": ("Anonymous kit-colour clusters; 'other' = referee or goalkeeper "
                     "(excluded from teams); not club identity."),
            "validation_status": "not_validated_without_ground_truth",
        }
        return assignments, info


def assign_goalkeepers(
    roles: Dict[int, str],
    assignments: Dict[int, int],
    pitch_samples: Dict[int, List[Tuple[float, float, float]]],
    attacks_positive_x,
    period_of,
    pitch_length: float,
    pitch_width: float,
    *,
    min_samples: int = 10,
    min_in_box: float = 0.8,
) -> Tuple[Dict[int, int], Dict[int, str], dict]:
    """Attach goalkeepers to the team that defends their goal.

    A track the kit clustering put in "other" (referee or goalkeeper) is a
    goalkeeper when at least ``min_in_box`` of its pitch positions
    ``(timestamp, X, Y)`` lie inside one penalty area. Its team is the one
    defending that goal in that period (``attacks_positive_x(team, period)``
    from the match orientation). Needs pitch coordinates and a known
    orientation; otherwise the track stays "other". The referee rarely stays
    inside one penalty area, so it stays "other".
    """
    from .pitch import PENALTY_AREA_DEPTH, PENALTY_AREA_HALF_WIDTH

    cy = pitch_width / 2.0
    margin = 2.0
    roles, assignments = dict(roles), dict(assignments)
    found, skipped = {}, {}
    for tid, role in list(roles.items()):
        if role != ROLE_OTHER:
            continue
        pts = pitch_samples.get(tid) or []
        if len(pts) < min_samples:
            skipped[str(tid)] = f"{len(pts)} pitch positions (need {min_samples})"
            continue
        in_y = [abs(Y - cy) <= PENALTY_AREA_HALF_WIDTH + margin for _, _, Y in pts]
        near0 = np.mean([iy and X <= PENALTY_AREA_DEPTH + margin for (_, X, _), iy in zip(pts, in_y)])
        nearL = np.mean([iy and X >= pitch_length - PENALTY_AREA_DEPTH - margin
                         for (_, X, _), iy in zip(pts, in_y)])
        if max(near0, nearL) < min_in_box:
            continue
        goal_at_x0 = near0 >= nearL
        period = period_of(float(np.median([t for t, _, _ in pts])))
        team = None
        for candidate in (1, 2):
            pos = attacks_positive_x(candidate, period)
            # The team attacking +X defends the X=0 goal.
            if pos is not None and pos == goal_at_x0:
                team = candidate
        if team is None:
            skipped[str(tid)] = "orientation unknown: cannot tell whose goal this is"
            continue
        roles[tid] = ROLE_GOALKEEPER
        assignments[tid] = team
        found[str(tid)] = {"team": team, "goal": "X=0" if goal_at_x0 else "X=L",
                           "share_in_box": round(float(max(near0, nearL)), 3), "period": period}
    info = {
        "method": "other-kit track staying inside one penalty area; team from match orientation",
        "goalkeepers": found,
        "not_assigned": skipped,
        "provenance": "derived_from_homography",
    }
    return assignments, roles, info


# Backward-compatible name (scripts and tests import this).
JerseyColorTeamClassifier = KitColourTeamClassifier
