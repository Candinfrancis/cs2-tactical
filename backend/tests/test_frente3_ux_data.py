from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.analytics.normalizer import normalize_raw_events
from app.config import settings
from app.db import get_db
from app.main import create_app
from app.seed import seed_database
from app.tactical.radar_validator import validate_raw_world_points


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    test_db = tmp_path / "test_frente3.db"
    monkeypatch.setattr(settings, "database_path", str(test_db))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(test_db)
    app = create_app()
    with TestClient(app) as tc:
        yield tc


def test_radar_validator_raw_points_and_endpoint(client: TestClient) -> None:
    # Valid Mirage world coordinates near Mid / A Site
    ok_res = validate_raw_world_points("mirage", [(-1000.0, -500.0), (-500.0, -1200.0)])
    assert ok_res["status"] == "OK"
    assert ok_res["in_bounds_pct"] == 100.0

    # Shifted / out-of-bounds coordinates simulating outdated overview scale
    bad_res = validate_raw_world_points("mirage", [(9000.0, 9000.0), (-9000.0, -9000.0)])
    assert bad_res["status"] == "MISALIGNED"
    assert bad_res["in_bounds_pct"] == 0.0

    # Endpoint should return report and flag missing vertigo.png
    api_res = client.get("/api/analytics/validate-radars")
    assert api_res.status_code == 200
    data = api_res.json()
    assert data["maps_checked"] >= 10
    vertigo = next(m for m in data["maps"] if m["map_slug"] == "vertigo")
    assert vertigo["png_exists"] is False
    assert vertigo["status"] == "WARN"


def test_heatmap_cross_filters_economy_and_time(client: TestClient) -> None:
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO matches (id, match_id_external, map_slug, demo_type, total_rounds)
            VALUES (901, 'f3_heatmap_test', 'mirage', 'mine', 2)
            """
        )
        conn.execute(
            """
            INSERT INTO round_player_economy (match_id, round_num, player_name, side, primary_weapon, budget_tier)
            VALUES
              (901, 1, 'Tester', 'CT', 'USP-S', 'ECO'),
              (901, 2, 'Tester', 'CT', 'M4A1-S', 'FULL_BUY')
            """
        )
        conn.execute(
            """
            INSERT INTO demo_events_xy (match_id, round_num, tick, event_type, player_name, side, weapon, callout, radar_x, radar_y, round_t_sec)
            VALUES
              (901, 1, 1000, 'DEATH', 'Tester', 'CT', 'AK-47', 'Mid', 50.0, 50.0, 12.5),
              (901, 2, 4000, 'DEATH', 'Tester', 'CT', 'AK-47', 'A Site', 60.0, 40.0, 45.0)
            """
        )

    r_eco = client.get("/api/analytics/matches/901/heatmap", params={"budget_tier": "ECO"})
    assert r_eco.status_code == 200
    assert len(r_eco.json()) == 1
    assert r_eco.json()[0]["budget_tier"] == "ECO"

    r_early = client.get("/api/analytics/matches/901/heatmap", params={"time_window": "EARLY_20S"})
    assert r_early.status_code == 200
    assert len(r_early.json()) == 1
    assert r_early.json()[0]["round_t_sec"] == 12.5

    r_mid_full = client.get(
        "/api/analytics/matches/901/heatmap",
        params={"budget_tier": "FULL_BUY", "time_window": "MID_ROUND"},
    )
    assert r_mid_full.status_code == 200
    assert len(r_mid_full.json()) == 1
    assert r_mid_full.json()[0]["callout"] == "A Site"


def test_normalizer_computes_round_t_sec() -> None:
    demo = normalize_raw_events(
        match_id="m_tsec",
        map_slug="de_mirage",
        raw_freeze_ends=[{"tick": 640, "round_num": 1}],
        raw_kills=[
            {
                "tick": 1280,
                "round_num": 1,
                "attacker_name": "P1",
                "user_name": "P2",
                "attacker_team_name": "CT",
                "user_team_name": "TR",
                "weapon": "ak47",
            }
        ],
        tickrate=64,
    )
    assert len(demo.kills) == 1
    assert demo.kills[0].round_t_sec == 10.0


def test_session_fatigue_detection(client: TestClient) -> None:
    with get_db() as conn:
        for idx, (cs_pct, ttd_ms) in enumerate([(88.0, 240.0), (86.0, 250.0), (76.0, 310.0)], start=1):
            mid = 910 + idx
            conn.execute(
                """
                INSERT INTO matches (id, match_id_external, map_slug, result, demo_type, played_at)
                VALUES (?, ?, 'mirage', 'WIN', 'mine', ?)
                """,
                (mid, f"f3_sess_{idx}", f"2026-12-10 1{idx}:00:00"),
            )
            conn.execute(
                """
                INSERT INTO match_players (match_id, steamid, player_name, team, kills, deaths, adr, hs_pct, kd_ratio)
                VALUES (?, 's1', 'Tester', 'CT', 20, 14, 85.0, 50.0, 1.43)
                """,
                (mid,),
            )
            conn.execute(
                """
                INSERT INTO player_aim_mechanics (match_id, player_name, avg_ttd_ms, counter_strafe_pct)
                VALUES (?, 'Tester', ?, ?)
                """,
                (mid, ttd_ms, cs_pct),
            )

    res = client.get("/api/analytics/sessions", params={"player_name": "Tester"})
    assert res.status_code == 200
    body = res.json()
    assert body["sessions_count"] == 1
    assert body["fatigue_detected"] is True
    assert "Fadiga detetada" in body["alert_pt"]
    assert body["comparison"]["early_games_count"] == 2
    assert body["comparison"]["late_games_count"] == 1
