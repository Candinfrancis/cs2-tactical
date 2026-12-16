from pathlib import Path
import pandas as pd

from app.analytics.round_replay import extract_round_frames_from_demo
from app.db import connect
from app.tactical.radar_collision import _WALKABLE_CACHE, _load_radar_mask, is_line_clear_of_solids


def test_sqlite_memory_pragmas(tmp_path: Path) -> None:
    conn = connect(tmp_path / "mem_pragma.db")
    try:
        cache_sz = int(conn.execute("PRAGMA cache_size;").fetchone()[0])
        temp_st = int(conn.execute("PRAGMA temp_store;").fetchone()[0])
        mmap_sz = int(conn.execute("PRAGMA mmap_size;").fetchone()[0])
        assert cache_sz == -32000
        assert temp_st == 2  # MEMORY
        assert mmap_sz >= 0
    finally:
        conn.close()


def test_numpy_radar_mask_loads_cleanly() -> None:
    _WALKABLE_CACHE.pop("mirage", None)
    loaded = _load_radar_mask("mirage")
    assert loaded is not None
    w, h, mask = loaded
    assert w > 0 and h > 0
    assert len(mask) == w * h
    assert any(b == 1 for b in mask)
    assert any(b == 0 for b in mask)
    assert isinstance(is_line_clear_of_solids("mirage", 45.0, 45.0, 50.0, 50.0), bool)


def test_extract_round_frames_columnar_dataframe(tmp_path: Path) -> None:
    class _FakeDFParser:
        def parse_events(self, *_args, **_kwargs):
            return {
                "round_freeze_end": pd.DataFrame([{"tick": 100}]),
                "round_end": pd.DataFrame([{"tick": 500}]),
            }

        def parse_ticks(self, _cols, ticks):
            t0 = ticks[0]
            return pd.DataFrame(
                [
                    {
                        "tick": t0,
                        "X": -1000.0,
                        "Y": -500.0,
                        "Z": -100.0,
                        "yaw": 45.0,
                        "is_alive": True,
                        "team_num": 3,
                        "total_rounds_played": 0,
                        "name": "Tester",
                    }
                ]
            )

    rows = extract_round_frames_from_demo(
        tmp_path / "fake.dem", "mirage", parser=_FakeDFParser()
    )
    assert len(rows) == 1
    assert rows[0][0] == 1
    assert rows[0][2] == "Tester"
    assert rows[0][8] == -100.0
