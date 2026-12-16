import json
from pathlib import Path
import pytest

from app.analytics.duel_focus import classify_duel_angle, get_duel_focus
from app.analytics.normalizer import normalize_raw_events
from app.analytics.pro_utilities import upsert_pro_real_utility
from app.coaching.utility_planner import plan_tactical_utilities
from app.config import settings
from app.db import get_db
from app.seed import seed_database
from app.tactical.radar import resolve_radar_layer
from app.tactical.radar_collision import is_line_clear_of_solids


@pytest.fixture()
def db_conn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    test_db = tmp_path / "test_frente1.db"
    monkeypatch.setattr(settings, "database_path", str(test_db))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(test_db)
    with get_db() as conn:
        yield conn


def test_multilevel_radar_layer_and_z_collision() -> None:
    assert resolve_radar_layer("nuke", -100.0) == "nuke"
    assert resolve_radar_layer("nuke", -620.0) == "nuke_lower"
    assert resolve_radar_layer("vertigo", 11600.0) == "vertigo_lower"
    assert resolve_radar_layer("mirage", -620.0) == "mirage"

    # Cross-level throw in Nuke (Upper -> Lower) should not be falsely blocked by 2D solid wall mask
    assert is_line_clear_of_solids(
        "nuke", 40.0, 40.0, 60.0, 60.0, from_z=-100.0, to_z=-650.0
    ) is True


def test_pro_utility_preserves_canonical_exemplar_and_trajectory(db_conn) -> None:
    traj_json = json.dumps([
        {"t": 0.0, "x": 30.0, "y": 70.0, "z": -100.0},
        {"t": 0.5, "x": 40.0, "y": 55.0, "z": 120.0},
        {"t": 1.0, "x": 50.0, "y": 40.0, "z": -80.0},
    ])
    upsert_pro_real_utility(
        db_conn,
        map_slug="mirage",
        side="TR",
        utility_type="SMOKE",
        from_x=30.0,
        from_y=70.0,
        to_x=50.0,
        to_y=40.0,
        callout_from="T Spawn",
        callout_to="Window",
        trajectory_json=traj_json,
        world_from_x=-1000.0,
        world_from_y=-2000.0,
        world_from_z=-120.0,
        pitch=-22.5,
        yaw=45.0,
    )
    # Second throw nearby must increment usage_count WITHOUT averaging pitch/yaw/trajectory
    upsert_pro_real_utility(
        db_conn,
        map_slug="mirage",
        side="TR",
        utility_type="SMOKE",
        from_x=31.0,
        from_y=71.0,
        to_x=50.5,
        to_y=40.5,
        callout_from="T Spawn",
        callout_to="Window",
        trajectory_json="[]",
        world_from_x=-900.0,
        world_from_y=-1900.0,
        world_from_z=-110.0,
        pitch=-35.0,
        yaw=90.0,
    )
    row = db_conn.execute(
        "SELECT * FROM pro_real_utilities WHERE map_slug = 'mirage' AND callout_to = 'Window'"
    ).fetchone()
    assert row is not None
    assert int(row["usage_count"]) == 2
    assert float(row["pitch"]) == -22.5
    assert float(row["yaw"]) == 45.0
    assert json.loads(row["trajectory_json"])[1]["z"] == 120.0

    # Utility planner should emit the trajectory into the simulation plan
    db_conn.execute(
        "INSERT INTO matches (id, match_id_external, map_slug, demo_type) VALUES (801, 'f1_m', 'mirage', 'mine')"
    )
    players = [
        {"id": "you", "role": "YOU", "label": "Tester", "keyframes": [{"t": 1.0, "x": 30.5, "y": 70.5, "z": -120.0}]},
        {"id": "e1", "role": "ENEMY", "label": "Enemy", "keyframes": [{"t": 2.6, "x": 52.0, "y": 42.0, "z": -80.0}]},
    ]
    res = plan_tactical_utilities(
        db_conn,
        match_id=801,
        round_num=1,
        map_slug="mirage",
        you_side="TR",
        player_name="Tester",
        callout="Window",
        improvement_text="Usa smoke para Window",
        budget_tier="FULL_BUY",
        players=players,
        duration_sec=10.0,
    )
    assert len(res["utilities"]) >= 1
    smoke = res["utilities"][0]
    assert len(smoke["trajectory"]) == 3
    assert smoke["utility_id"] == int(row["id"])


def test_duel_focus_angle_classification_and_fov(db_conn) -> None:
    # Looking East (yaw=0), opponent is West -> BACKSTAB
    diff_b, cls_b, _ = classify_duel_angle(50.0, 50.0, 0.0, 30.0, 50.0)
    assert cls_b == "BACKSTAB"
    assert abs(diff_b) > 110.0

    # Looking East (yaw=0), opponent is East -> FRONTAL
    diff_f, cls_f, _ = classify_duel_angle(50.0, 50.0, 0.0, 70.0, 50.0)
    assert cls_f == "FRONTAL"
    assert abs(diff_f) <= 45.0

    # Looking East (yaw=0), opponent is North (lower radar Y) -> OFF_ANGLE
    _, cls_o, _ = classify_duel_angle(50.0, 50.0, 0.0, 50.0, 30.0)
    assert cls_o == "OFF_ANGLE"

    # End-to-end get_duel_focus
    db_conn.execute(
        "INSERT INTO matches (id, match_id_external, map_slug, demo_type) VALUES (802, 'f1_duel', 'mirage', 'mine')"
    )
    db_conn.execute(
        """
        INSERT INTO demo_events_xy (id, match_id, round_num, tick, event_type, player_name, side, weapon, callout, radar_x, radar_y, world_z, yaw)
        VALUES
          (8001, 802, 3, 5000, 'DEATH', 'Tester', 'CT', 'AK-47', 'Mid', 50.0, 50.0, -100.0, 0.0),
          (8002, 802, 3, 5000, 'KILL', 'Enemy1', 'TR', 'AK-47', 'Top Mid', 30.0, 50.0, -100.0, 0.0)
        """
    )
    focus = get_duel_focus(db_conn, 802, 8001)
    assert focus is not None
    assert focus["duel_angle_classification"] == "BACKSTAB"
    assert focus["you_point"]["yaw"] == 0.0
    assert focus["opponent_point"]["yaw"] == 0.0


def test_normalizer_nan_yaw_and_z_stay_none() -> None:
    nan = float("nan")
    demo = normalize_raw_events(
        match_id="m_nan",
        map_slug="de_mirage",
        raw_kills=[
            {
                "tick": 1200,
                "round_num": 1,
                "attacker_name": "P1",
                "user_name": "P2",
                "attacker_team_name": "CT",
                "user_team_name": "TR",
                "weapon": "ak47",
                "attacker_Z": nan,
                "user_Z": nan,
                "attacker_yaw": nan,
                "user_yaw": nan,
            }
        ],
    )
    assert len(demo.kills) == 1
    k = demo.kills[0]
    assert k.attacker_z is None
    assert k.victim_z is None
    assert k.attacker_yaw is None
    assert k.victim_yaw is None
