"""IntelligenceBridge reads physical_metrics and keeps NOT_AVAILABLE as such."""
import pytest

from intelligence.bridge import IntelligenceBridge
from intelligence.memory import IntelligenceMemory
from intelligence.ontology import FootballOntology


class _Memory(IntelligenceMemory):
    def __init__(self):
        self.snapshots = []

    def add_player_snapshot(self, player_id, snapshot):
        self.snapshots.append((player_id, snapshot))


def _player(available: bool):
    pm = ({"status": "AVAILABLE", "distance_m": 812.4, "average_speed_mps": 3.1, "max_speed_mps": 7.9,
           "reason": None} if available else
          {"status": "NOT_AVAILABLE", "distance_m": None, "average_speed_mps": None, "max_speed_mps": None,
           "reason": "no validated pitch coordinates for this track"})
    return {"team": 1, "frames_visible": 50,
            # legacy flat keys are 0.0 placeholders when not available
            "total_distance_meters": 812.4 if available else 0.0,
            "average_speed_mps": 3.1 if available else 0.0,
            "max_speed_mps": 7.9 if available else 0.0,
            "physical_metrics": pm}


def _bridge():
    return IntelligenceBridge(FootballOntology(), memory=_Memory())


def test_available_metrics_flow_into_signature_and_memory():
    b = _bridge()
    out = b.enrich({"players": {"1": _player(True)}, "events": [], "calibration": {"status": "CALIBRATED"}})
    sig = b.get_signature(1)
    assert sig.physical_metrics_status == "AVAILABLE"
    assert sig.total_distance_meters == pytest.approx(812.4)
    assert b.memory.snapshots[0][1]["total_distance"] == pytest.approx(812.4)
    assert out["physical_metrics_available"] == 1 and out["calibration_status"] == "CALIBRATED"


def test_not_available_is_none_not_zero():
    b = _bridge()
    out = b.enrich({"players": {"1": _player(False)}, "events": []})
    snap = b.memory.snapshots[0][1]
    assert snap["physical_metrics_status"] == "NOT_AVAILABLE"
    assert snap["total_distance"] is None and snap["avg_speed"] is None and snap["max_speed"] is None
    assert b.get_signature(1).physical_metrics_status == "NOT_AVAILABLE"
    pm = b.get_physical_metrics(1)
    assert pm["status"] == "NOT_AVAILABLE" and pm["reason"]
    assert out["physical_metrics_not_available"] == 1 and out["calibration_status"] == "NOT_AVAILABLE"
    # Temporal trends must not record 0 m/s for an unmeasured player.
    prof = b.temporal_engine._profiles[1]
    assert "avg_speed" not in prof.trajectories and "distance_covered" not in prof.trajectories


def test_legacy_payload_without_physical_metrics_is_not_available():
    b = _bridge()
    b.enrich({"players": {"2": {"team": 2, "total_distance_meters": 1500.0, "average_speed_mps": 4.0}}, "events": []})
    assert b.get_physical_metrics(2)["status"] == "NOT_AVAILABLE"
    assert b.memory.snapshots[0][1]["total_distance"] is None
