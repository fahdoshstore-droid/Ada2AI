"""Ball: tiled detection geometry, tracklet selection and gap filling."""
import numpy as np

from vision_core.ball import (
    SOURCE_INTERP,
    SOURCE_TILED,
    BallCandidate,
    BallTrack,
    TiledBallDetector,
    grass_around,
)


def _c(f, x, y, conf=0.3, src=SOURCE_TILED):
    return BallCandidate(f, f / 25.0, (x - 2, y - 2, x + 2, y + 2), conf, src)


def test_tiles_cover_the_frame_with_overlap():
    det = TiledBallDetector(model=None)
    tiles = det.tiles(640, 360)
    assert len(tiles) == 6
    cover = np.zeros((360, 640), bool)
    for x, y, w, h in tiles:
        cover[y:y + h, x:x + w] = True
    assert cover.all()
    assert tiles[1][0] < tiles[0][0] + tiles[0][2]  # neighbours overlap


class _FakeResult:
    def __init__(self, boxes):
        import torch

        class B:
            def __init__(self, xyxy, conf):
                self.xyxy = torch.tensor([xyxy], dtype=torch.float32)
                self.conf = torch.tensor([conf])
        self.boxes = [B(b, c) for b, c in boxes]


class _TileModel:
    """Reports a ball at a fixed full-frame point in every tile containing it."""

    def __init__(self, x, y):
        self.x, self.y = x, y
        self.offsets = []

    def predict(self, crops, **kw):
        out = []
        for (ox, oy, w, h) in self.offsets:
            if ox <= self.x < ox + w and oy <= self.y < oy + h:
                lx, ly = self.x - ox, self.y - oy
                out.append(_FakeResult([([lx - 2, ly - 2, lx + 2, ly + 2], 0.4)]))
            else:
                out.append(_FakeResult([]))
        return out


def test_tiled_detection_maps_back_to_frame_and_merges_duplicates():
    model = _TileModel(300, 170)  # in several overlapping tiles
    det = TiledBallDetector(model)
    model.offsets = det.tiles(640, 360)
    found = det.detect(np.zeros((360, 640, 3), np.uint8))
    assert len(found) == 1
    (x1, y1, x2, y2), conf = found[0]
    assert abs((x1 + x2) / 2 - 300) < 1e-3 and abs((y1 + y2) / 2 - 170) < 1e-3


def test_track_keeps_consistent_ball_rejects_isolated_false_positives_and_fills_gaps():
    t = BallTrack(640, max_gap_frames=6)
    for f in range(20):
        cands = []
        if f not in (7, 8, 9):            # occluded for three frames
            cands.append(_c(f, 100 + 5 * f, 200))
        if f == 5:
            cands.append(_c(f, 600, 30, conf=0.2))   # a head in the crowd, once
        t.add_frame(f, cands)
    chosen = t.resolve()
    assert sorted(chosen) == list(range(20))
    assert all(abs(chosen[f].center[0] - (100 + 5 * f)) < 1e-6 for f in range(20))
    assert {chosen[f].source for f in (7, 8, 9)} == {SOURCE_INTERP}
    assert chosen[8].confidence == 0.0
    s = t.stats(chosen, 20)
    assert s["by_source"][SOURCE_INTERP] == 3 and s["frames_with_ball"] == 20


def test_long_gaps_are_not_filled():
    t = BallTrack(640, max_gap_frames=4)
    for f in list(range(5)) + list(range(15, 20)):
        t.add_frame(f, [_c(f, 100 + 2 * f, 200)])
    chosen = t.resolve()
    assert not any(f in chosen for f in range(5, 15))


def test_ball_off_grass_is_rejected():
    img = np.zeros((100, 100, 3), np.uint8)
    img[:] = (40, 140, 40)
    assert grass_around(img, (48, 48, 52, 52))
    img[:] = (120, 90, 200)
    assert not grass_around(img, (48, 48, 52, 52))
