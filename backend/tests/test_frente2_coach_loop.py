from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.analytics.pro_utilities import upsert_pro_real_utility
from app.analytics.trends import build_longitudinal_memory_block
from app.coaching.practice_cfg import generate_single_lineup_cfg
from app.config import settings
from app.db import get_db
from app.main import create_app
from app.seed import seed_database


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    test_db = tmp_path / "test_frente2.db"
    monkeypatch.setattr(settings, "database_path", str(test_db))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(test_db)
    app = create_app()
    with TestClient(app) as tc:
        yield tc


def test_longitudinal_memory_block_detects_ttd_and_counter_strafe(client: TestClient) -> None:
    with get_db() as conn:
        # Insert 6 matches: first 3 (older) good TTD/CS, last 3 (newer) regressed TTD & improved CS
        for i in range(1, 7):
            mid = 600 + i
            is_recent = i >= 4
            ttd = 320.0 if is_recent else 240.0
            cs = 90.0 if is_recent else 80.0
            conn.execute(
                """
                INSERT INTO matches (id, match_id_external, map_slug, result, demo_type, played_at)
                VALUES (?, ?, 'mirage', 'WIN', 'mine', ?)
                """,
                (mid, f"f2_long_{i}", f"2026-12-0{i} 18:00:00"),
            )
            conn.execute(
                """
                INSERT INTO match_players (match_id, steamid, player_name, team, kills, deaths, adr, hs_pct, kd_ratio)
                VALUES (?, 's1', 'Tester', 'CT', 20, 15, 82.0, 48.0, 1.33)
                """,
                (mid,),
            )
            conn.execute(
                """
                INSERT INTO player_aim_mechanics (match_id, player_name, avg_ttd_ms, counter_strafe_pct)
                VALUES (?, 'Tester', ?, ?)
                """,
                (mid, ttd, cs),
            )

        mem = build_longitudinal_memory_block(conn, "Tester", "mirage", window=3)
    assert len(mem["highlights_pt"]) >= 2
    assert "TTD subiu" in mem["prompt_block"]
    assert "Counter-Strafe subiu" in mem["prompt_block"]


def test_single_lineup_cfg_with_and_without_setpos(client: TestClient) -> None:
    with get_db() as conn:
        upsert_pro_real_utility(
            conn,
            map_slug="mirage",
            side="TR",
            utility_type="SMOKE",
            from_x=25.0,
            from_y=75.0,
            to_x=50.0,
            to_y=45.0,
            callout_from="T Spawn",
            callout_to="Stairs",
            world_from_x=1234.5,
            world_from_y=-567.25,
            world_from_z=-160.0,
            pitch=-24.15,
            yaw=112.4,
        )
        upsert_pro_real_utility(
            conn,
            map_slug="mirage",
            side="TR",
            utility_type="FLASH",
            from_x=35.0,
            from_y=65.0,
            to_x=52.0,
            to_y=50.0,
            callout_from="Mid",
            callout_to="Connector",
        )
        rows = conn.execute("SELECT id, utility_type FROM pro_real_utilities ORDER BY id ASC").fetchall()
        smoke_id = next(int(r["id"]) for r in rows if r["utility_type"] == "SMOKE")
        flash_id = next(int(r["id"]) for r in rows if r["utility_type"] == "FLASH")

        cfg_smoke = generate_single_lineup_cfg(conn, smoke_id)
        cfg_flash = generate_single_lineup_cfg(conn, flash_id)

    assert cfg_smoke is not None
    assert cfg_smoke["has_setpos"] is True
    assert "setpos 1234.50 -567.25 -160.00; setang -24.15 112.40 0" in cfg_smoke["cfg_text"]
    assert "sv_rethrow_last_grenade" in cfg_smoke["cfg_text"]

    assert cfg_flash is not None
    assert cfg_flash["has_setpos"] is False
    assert "indisponíveis" in cfg_flash["cfg_text"]

    api_res = client.get(f"/api/coaching/practice-lineup/{smoke_id}")
    assert api_res.status_code == 200
    assert api_res.json()["has_setpos"] is True
