from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from app.analytics.clutches import analyze_clutches_from_demo
from app.analytics.history import get_historical_performance
from app.analytics.coord_mapper import map_world_point, nearest_callout, world_xy_to_radar_pct
from app.analytics.mistake_detector import persist_demo_mistakes_and_xy
from app.analytics.normalizer import normalize_raw_events, normalize_side
from app.analytics.openings import analyze_openings_from_demo
from app.analytics.persistence import get_match_detail, list_match_history, persist_normalized_demo
from app.analytics.round_analysis import analyze_rounds_from_demo
from app.analytics.trades import analyze_trades_from_demo
from app.analytics.utility import analyze_utility_from_demo
from app.analytics.weapon_stats import classify_weapon, upsert_demo_weapon_stats
from app.config import settings
from app.db import get_db, init_db
from app.main import create_app
from app.seed import seed_database


def test_normalize_side() -> None:
    assert normalize_side("CT") == "CT"
    assert normalize_side("COUNTERTERRORIST") == "CT"
    assert normalize_side("TERRORIST") == "TR"
    assert normalize_side("T") == "TR"
    assert normalize_side("2") == "TR"
    assert normalize_side("3") == "CT"
    assert normalize_side(None) == "UNKNOWN"


def test_normalize_raw_events_sorts_and_cleans_data() -> None:
    demo = normalize_raw_events(
        match_id="match_001",
        map_slug="de_mirage",
        raw_kills=[
            {
                "tick": 5200,
                "total_rounds_played": 0,
                "attacker_steamid": "76561198000000001",
                "attacker_name": "XGundiX",
                "attacker_team_name": "TERRORIST",
                "user_steamid": "76561198000000002",
                "user_name": "EnemyA",
                "user_team_name": "CT",
                "weapon": "weapon_ak47",
                "headshot": True,
                "assistedflash": True,
                "attacker_X": 120.5,
                "attacker_Y": -340.0,
            },
            {
                "tick": 4800,
                "total_rounds_played": 0,
                "attacker_steamid": "76561198000000002",
                "attacker_name": "EnemyA",
                "attacker_team_name": "CT",
                "user_steamid": "76561198000000003",
                "user_name": "TeammateB",
                "user_team_name": "TERRORIST",
                "weapon": "m4a1_silencer",
                "headshot": False,
            },
        ],
        raw_damages=[
            {
                "tick": 5190,
                "total_rounds_played": 0,
                "attacker_steamid": "76561198000000001",
                "attacker_name": "XGundiX",
                "user_steamid": "76561198000000002",
                "weapon": "ak47",
                "dmg_health": 108,
            },
            {
                "tick": 5100,
                "total_rounds_played": 0,
                "attacker_steamid": "76561198000000001",
                "attacker_name": "XGundiX",
                "user_steamid": "76561198000000002",
                "weapon": "ak47",
                "dmg_health": 0,
            },
        ],
        raw_grenades=[
            {
                "tick": 4500,
                "total_rounds_played": 0,
                "user_steamid": "76561198000000001",
                "user_name": "XGundiX",
                "user_team_name": "T",
                "grenade_type": "smoke",
                "X": 10.0,
                "Y": 20.0,
            }
        ],
        raw_rounds=[
            {"winner": "T", "reason": "t_killed", "bomb_planted": True},
        ],
    )

    assert demo.map_slug == "mirage"
    assert len(demo.players) == 3
    assert len(demo.kills) == 2
    # Sorted by tick ascending
    assert demo.kills[0].tick == 4800
    assert demo.kills[0].weapon == "M4A1-S"
    assert demo.kills[1].tick == 5200
    assert demo.kills[1].weapon == "AK-47"
    assert demo.kills[1].attacker_team == "TR"
    assert demo.kills[1].headshot is True
    assert demo.kills[1].assisted_flash is True

    # Zero damage filtered out, damage capped at 100
    assert len(demo.damages) == 1
    assert demo.damages[0].dmg_health == 100
    assert demo.damages[0].weapon == "AK-47"

    assert len(demo.grenades) == 1
    assert demo.grenades[0].grenade_type == "SMOKE"
    assert demo.grenades[0].thrower_team == "TR"

    assert len(demo.rounds) == 1
    assert demo.rounds[0].winner_side == "TR"
    assert demo.rounds[0].t_score == 1
    assert demo.rounds[0].ct_score == 0


def test_normalize_blinds_and_purchases() -> None:
    demo = normalize_raw_events(
        match_id="m_blinds",
        map_slug="de_mirage",
        raw_blinds=[
            {
                "tick": 100,
                "round_num": 1,
                "attacker_steamid": "s1",
                "attacker_name": "XGundiX",
                "attacker_team": "TR",
                "user_steamid": "s2",
                "user_name": "Teammate",
                "victim_team": "TR",
                "blind_duration": 2.4,
            },
            {
                "tick": 120,
                "round_num": 1,
                "attacker_steamid": "s1",
                "attacker_name": "XGundiX",
                "attacker_team": "TR",
                "user_steamid": "s3",
                "user_name": "Enemy",
                "victim_team": "CT",
                "blind_duration": 3.1,
            },
        ],
        raw_purchases=[
            {"tick": 10, "round_num": 1, "user_steamid": "s1", "user_name": "XGundiX", "weapon": "weapon_smokegrenade"},
        ],
    )
    assert len(demo.blinds) == 2
    assert demo.blinds[0].is_team_flash is True
    assert demo.blinds[1].is_team_flash is False
    assert len(demo.purchases) == 1
    assert demo.purchases[0].item_name == "SMOKEGRENADE"


def test_coord_mapper_world_to_radar_and_callout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Mirage Window is roughly at (-1180, -640) in Source 2 world coords -> ~(40, 46) on radar
    rx, ry = world_xy_to_radar_pct("mirage", -1180.0, -640.0)
    assert 35.0 <= rx <= 45.0
    assert 40.0 <= ry <= 52.0

    db_path = tmp_path / "coord_test.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(db_path)

    with get_db(db_path) as conn:
        mx, my, cname = map_world_point(conn, "mirage", -1180.0, -640.0)
        assert cname == "Window"
        assert 0.0 <= mx <= 100.0
        assert 0.0 <= my <= 100.0

    assert nearest_callout(99.0, 99.0, [("Window", 40.0, 46.0)], max_dist=15.0) == "Unknown"


def test_mistake_detector_and_xy_heatmap_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "mistakes_test.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(db_path)

    demo = normalize_raw_events(
        match_id="mistakes_m1",
        map_slug="de_mirage",
        raw_kills=[
            # Round 1: XGundiX dies first untraded with grenades bought
            {
                "tick": 1000,
                "round_num": 1,
                "attacker_name": "Enemy1",
                "attacker_team": "CT",
                "user_name": "XGundiX",
                "user_team_name": "TR",
                "weapon": "m4a1_silencer",
                "user_X": -1180.0,
                "user_Y": -640.0,
            },
            # Round 2: XGundiX gets first kill (5v4) but TR still loses round -> MAN_ADVANTAGE_LOST
            {
                "tick": 2000,
                "round_num": 2,
                "attacker_name": "XGundiX",
                "attacker_team": "TR",
                "user_name": "Enemy1",
                "user_team_name": "CT",
                "weapon": "ak47",
                "attacker_X": -1180.0,
                "attacker_Y": -640.0,
            },
        ],
        raw_purchases=[
            {"tick": 900, "round_num": 1, "user_name": "XGundiX", "weapon": "weapon_smokegrenade"},
        ],
        raw_blinds=[
            {
                "tick": 1950,
                "round_num": 2,
                "attacker_steamid": "s1",
                "attacker_name": "XGundiX",
                "attacker_team": "TR",
                "user_steamid": "s2",
                "user_name": "Mate1",
                "victim_team": "TR",
                "blind_duration": 2.2,
            }
        ],
        raw_rounds=[
            {"round_num": 1, "winner": "CT"},
            {"round_num": 2, "winner": "CT"},
        ],
    )

    with get_db(db_path) as conn:
        mid = persist_normalized_demo(conn, demo, target_player_name="XGundiX")
        summary = persist_demo_mistakes_and_xy(conn, mid, demo, target_player_name="XGundiX")
        assert summary["mistakes_count"] >= 4
        assert summary["xy_events_count"] == 2

    app = create_app()
    with TestClient(app) as client:
        m_res = client.get(f"/api/analytics/matches/{mid}/mistakes")
        assert m_res.status_code == 200
        m_types = {m["mistake_type"] for m in m_res.json()}
        assert {
            "UNTRADED_OPENING_DEATH",
            "UTILITY_WASTED",
            "MAN_ADVANTAGE_LOST",
            "TEAM_FLASH",
        }.issubset(m_types)

        h_res = client.get(f"/api/analytics/matches/{mid}/heatmap")
        assert h_res.status_code == 200
        assert len(h_res.json()) == 2


def test_persist_match_history_and_analytics_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "analytics_test.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(db_path)

    demo = normalize_raw_events(
        match_id="faceit_demo_99",
        map_slug="de_inferno",
        raw_kills=[
            {
                "tick": 1000,
                "round_num": 1,
                "attacker_steamid": "s1",
                "attacker_name": "XGundiX",
                "attacker_team": "TR",
                "victim_steamid": "s2",
                "victim_name": "BotCT",
                "victim_team": "CT",
                "weapon": "ak47",
                "headshot": True,
            },
            {
                "tick": 2000,
                "round_num": 2,
                "attacker_steamid": "s1",
                "attacker_name": "XGundiX",
                "attacker_team": "TR",
                "victim_steamid": "s2",
                "victim_name": "BotCT",
                "victim_team": "CT",
                "weapon": "ak47",
                "headshot": False,
            },
        ],
        raw_damages=[
            {"tick": 990, "round_num": 1, "attacker_steamid": "s1", "victim_steamid": "s2", "weapon": "ak47", "dmg_health": 100},
            {"tick": 1990, "round_num": 2, "attacker_steamid": "s1", "victim_steamid": "s2", "weapon": "ak47", "dmg_health": 100},
        ],
        raw_rounds=[
            {"round_num": 1, "winner": "TR", "bomb_planted": True},
            {"round_num": 2, "winner": "TR", "bomb_planted": False},
        ],
    )

    with get_db(db_path) as conn:
        mid1 = persist_normalized_demo(conn, demo, target_player_name="XGundiX")
        # Idempotent second call should return same match ID
        mid2 = persist_normalized_demo(conn, demo, target_player_name="XGundiX")
        assert mid1 == mid2
        history = list_match_history(conn, map_slug="inferno")
        assert len(history) == 1
        assert history[0]["result"] == "WIN"
        assert history[0]["score_us"] == 2
        assert history[0]["total_rounds"] == 2
        detail = get_match_detail(conn, mid1)
        assert detail is not None
        assert len(detail["rounds"]) == 2
        assert len(detail["players"]) == 2
        xg = next(p for p in detail["players"] if p["player_name"] == "XGundiX")
        assert xg["kills"] == 2
        assert xg["adr"] == 100.0
        assert xg["opening_kills"] == 2

    app = create_app()
    with TestClient(app) as client:
        list_res = client.get("/api/analytics/matches", params={"map_slug": "inferno"})
        assert list_res.status_code == 200
        assert len(list_res.json()) == 1

        det_res = client.get(f"/api/analytics/matches/{mid1}")
        assert det_res.status_code == 200
        assert det_res.json()["match"]["map_slug"] == "inferno"
        assert len(det_res.json()["players"]) == 2

        players_res = client.get("/api/analytics/players")
        assert players_res.status_code == 200
        assert any(p["player_name"] == "XGundiX" for p in players_res.json())

        p_res = client.get("/api/analytics/players/XGundiX")
        assert p_res.status_code == 200
        p_body = p_res.json()
        assert p_body["matches_played"] == 1
        assert p_body["kills"] == 2
        assert p_body["adr"] == 100.0
        assert p_body["impact_rating"] > 1.0
        assert len(p_body["by_map"]) == 1
        assert p_body["by_map"][0]["map_slug"] == "inferno"


def test_weapon_statistics_extraction_and_endpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert classify_weapon("AK-47") == "RIFLE"
    assert classify_weapon("AWP") == "SNIPER"
    assert classify_weapon("MP9") == "SMG"
    assert classify_weapon("Desert Eagle") == "PISTOL"

    db_path = tmp_path / "weapon_stats_test.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(db_path)

    demo = normalize_raw_events(
        match_id="weapon_match_1",
        map_slug="mirage",
        raw_kills=[
            {"tick": 100, "round_num": 1, "attacker_name": "XGundiX", "victim_name": "E1", "weapon": "ak47", "headshot": True},
            {"tick": 200, "round_num": 1, "attacker_name": "XGundiX", "victim_name": "E2", "weapon": "deagle", "headshot": True},
        ],
        raw_damages=[
            {"tick": 90, "round_num": 1, "attacker_name": "XGundiX", "victim_steamid": "e1", "weapon": "ak47", "dmg_health": 100},
            {"tick": 190, "round_num": 1, "attacker_name": "XGundiX", "victim_steamid": "e2", "weapon": "deagle", "dmg_health": 100},
        ],
        raw_rounds=[{"round_num": 1, "winner": "TR"}],
    )

    with get_db(db_path) as conn:
        count = upsert_demo_weapon_stats(conn, demo, player_name="XGundiX")
        assert count == 2

    app = create_app()
    with TestClient(app) as client:
        res = client.get("/api/analytics/weapons")
        assert res.status_code == 200
        body = res.json()
        names = {w["weapon_name"] for w in body["weapons"]}
        assert {"AK-47", "Desert Eagle"}.issubset(names)
        cats = {c["category"] for c in body["by_category"]}
        assert {"RIFLE", "PISTOL"}.issubset(cats)

        rifle_only = client.get("/api/analytics/weapons", params={"category": "RIFLE"})
        assert rifle_only.status_code == 200
        assert all(w["category"] == "RIFLE" for w in rifle_only.json()["weapons"])


def test_map_and_side_statistics_endpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "map_side_test.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(db_path)

    demo = normalize_raw_events(
        match_id="map_side_m1",
        map_slug="de_mirage",
        raw_rounds=[
            {"round_num": 1, "winner": "CT", "bomb_planted": True, "bomb_defused": True},
            {"round_num": 2, "winner": "TR", "bomb_planted": True, "bomb_defused": False},
            {"round_num": 3, "winner": "CT", "bomb_planted": False, "bomb_defused": False},
        ],
    )
    with get_db(db_path) as conn:
        persist_normalized_demo(conn, demo)

    app = create_app()
    with TestClient(app) as client:
        res = client.get("/api/analytics/maps", params={"map_slug": "mirage"})
        assert res.status_code == 200
        body = res.json()
        assert len(body["maps"]) == 1
        m = body["maps"][0]
        assert m["rounds_total"] == 3
        assert m["ct_rounds_won"] == 2
        assert m["tr_rounds_won"] == 1
        assert m["bomb_defuse_rate_pct"] == 50.0
        assert body["overall_sides"]["ct_rounds_won"] == 2


def test_round_by_round_analysis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "rounds_test.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(db_path)

    demo = normalize_raw_events(
        match_id="rounds_m1",
        map_slug="de_mirage",
        raw_kills=[
            {"tick": 100, "round_num": 1, "attacker_name": "XGundiX", "attacker_team": "TR", "victim_name": "CT1", "victim_team": "CT", "weapon": "glock"},
            {"tick": 200, "round_num": 1, "attacker_name": "XGundiX", "attacker_team": "TR", "victim_name": "CT2", "victim_team": "CT", "weapon": "glock"},
        ],
        raw_grenades=[
            {"tick": 50, "round_num": 1, "user_name": "XGundiX", "grenade_type": "SMOKE"},
        ],
        raw_rounds=[
            {"round_num": 1, "winner": "TR", "bomb_planted": True},
            {"round_num": 2, "winner": "TR", "bomb_planted": False},
            {"round_num": 3, "winner": "CT", "bomb_planted": False},
        ],
    )
    demo_rounds = analyze_rounds_from_demo(demo)
    assert demo_rounds[0]["is_pistol"] is True
    assert demo_rounds[0]["multikills"] == [{"player": "XGundiX", "kills": 2}]
    assert demo_rounds[0]["utility"]["SMOKE"] == 1
    assert demo_rounds[0]["opening_duel"]["killer"] == "XGundiX"

    with get_db(db_path) as conn:
        mid = persist_normalized_demo(conn, demo)

    app = create_app()
    with TestClient(app) as client:
        res = client.get(f"/api/analytics/matches/{mid}/rounds")
        assert res.status_code == 200
        body = res.json()
        assert body["max_tr_streak"] == 2
        assert body["max_ct_streak"] == 1
        assert body["pistol_rounds"] == [{"round_num": 1, "winner_side": "TR"}]
        assert body["half_summary"]["first_half"] == {"ct": 1, "tr": 2}


def test_opening_kills_and_deaths_analysis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "openings_test.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(db_path)

    demo = normalize_raw_events(
        match_id="openings_m1",
        map_slug="de_mirage",
        raw_kills=[
            {"tick": 100, "round_num": 1, "attacker_name": "XGundiX", "attacker_team": "TR", "victim_name": "CT1", "victim_team": "CT", "weapon": "ak47", "headshot": True},
            {"tick": 250, "round_num": 1, "attacker_name": "CT2", "attacker_team": "CT", "victim_name": "XGundiX", "victim_team": "TR", "weapon": "m4a1_silencer"},
            {"tick": 400, "round_num": 2, "attacker_name": "CT1", "attacker_team": "CT", "victim_name": "XGundiX", "victim_team": "TR", "weapon": "awp"},
        ],
        raw_rounds=[
            {"round_num": 1, "winner": "TR"},
            {"round_num": 2, "winner": "CT"},
        ],
    )
    res = analyze_openings_from_demo(demo)
    assert res["total_opening_duels"] == 2
    assert res["overall_conversion_pct"] == 100.0
    xg = next(p for p in res["players"] if p["player_name"] == "XGundiX")
    assert xg["opening_kills"] == 1
    assert xg["opening_deaths"] == 1
    assert xg["opening_success_pct"] == 50.0
    assert xg["conversion_pct"] == 100.0

    with get_db(db_path) as conn:
        persist_normalized_demo(conn, demo)

    app = create_app()
    with TestClient(app) as client:
        api_res = client.get("/api/analytics/openings", params={"map_slug": "mirage"})
        assert api_res.status_code == 200
        assert any(p["player_name"] == "XGundiX" and p["opening_kills"] == 1 for p in api_res.json()["players"])


def test_trades_clutches_utility_and_history_analytics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "phase1_rest_test.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(db_path)

    demo = normalize_raw_events(
        match_id="phase1_rest_m1",
        map_slug="de_mirage",
        raw_kills=[
            {"tick": 100, "round_num": 1, "attacker_name": "CT1", "attacker_team": "CT", "victim_name": "TR1", "victim_team": "TR", "weapon": "m4a1_silencer"},
            {"tick": 220, "round_num": 1, "attacker_name": "XGundiX", "attacker_team": "TR", "victim_name": "CT1", "victim_team": "CT", "weapon": "ak47", "assistedflash": True},
            {"tick": 350, "round_num": 1, "attacker_name": "XGundiX", "attacker_team": "TR", "victim_name": "CT2", "victim_team": "CT", "weapon": "ak47"},
        ],
        raw_damages=[
            {"tick": 180, "round_num": 1, "attacker_name": "XGundiX", "victim_steamid": "ct1", "weapon": "hegrenade", "dmg_health": 42},
        ],
        raw_grenades=[
            {"tick": 90, "round_num": 1, "user_name": "XGundiX", "grenade_type": "FLASH"},
            {"tick": 150, "round_num": 1, "user_name": "XGundiX", "grenade_type": "HE"},
        ],
        raw_rounds=[{"round_num": 1, "winner": "TR"}],
    )

    trades = analyze_trades_from_demo(demo)
    assert trades["total_trades"] == 1
    assert trades["trades"][0]["trader"] == "XGundiX"

    clutches = analyze_clutches_from_demo(demo)
    assert clutches["total_clutches"] >= 1
    assert any(c["player_name"] == "XGundiX" and c["won"] for c in clutches["clutches"])

    util = analyze_utility_from_demo(demo)
    assert util["total_utility_thrown"] == 2
    xg_util = next(p for p in util["players"] if p["player_name"] == "XGundiX")
    assert xg_util["flash_assists"] == 1
    assert xg_util["utility_damage"] == 42

    with get_db(db_path) as conn:
        persist_normalized_demo(conn, demo, target_player_name="XGundiX")
        hist = get_historical_performance(conn, player_name="XGundiX")
        assert hist["matches_count"] == 1
        assert hist["win_rate_pct"] == 100.0

    app = create_app()
    with TestClient(app) as client:
        assert client.get("/api/analytics/trades").status_code == 200
        assert client.get("/api/analytics/clutches").status_code == 200
        assert client.get("/api/analytics/utility").status_code == 200
        h_res = client.get("/api/analytics/history", params={"player_name": "XGundiX"})
        assert h_res.status_code == 200
        assert h_res.json()["matches_count"] == 1


def test_aim_mechanics_crosshair_ttd_and_counter_strafe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.analytics.aim_mechanics import (
        compute_counter_strafe_stats,
        compute_crosshair_error_deg,
        estimate_ttd_ms,
        get_player_aim_mechanics,
        persist_aim_mechanics,
    )
    from app.analytics.normalizer import NormalizedDemo, NormalizedPlayer, NormalizedRound
    from app.analytics.persistence import persist_normalized_demo
    from app.config import settings
    from app.db import get_db, init_db
    from app.seed import seed_database

    db_path = tmp_path / "aim_mech.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))
    init_db(db_path)
    seed_database(db_path)

    # Perfect horizontal alignment along +X axis (yaw=0, pitch=0)
    assert compute_crosshair_error_deg(0.0, 0.0, 0.0, 0.0, 0.0, 500.0, 0.0, 0.0) == 0.0
    # 45 deg off in yaw
    err_45 = compute_crosshair_error_deg(0.0, 0.0, 0.0, 0.0, 0.0, 500.0, 500.0, 0.0)
    assert 44.0 <= err_45 <= 46.0

    cs_pct, moving_pct = compute_counter_strafe_stats([10.0, 20.0, 30.0, 180.0])
    assert cs_pct == 75.0
    assert moving_pct == 25.0

    assert estimate_ttd_ms(100, 116, tickrate=64) == 250.0

    demo = NormalizedDemo(
        match_id="aim-mech-test",
        map_slug="mirage",
        demo_path="aim_mech.dem",
        players=[NormalizedPlayer(steamid="s1", name="XGundiX", team="TR")],
        rounds=[NormalizedRound(round_num=1, winner_side="TR")],
    )
    with get_db(db_path) as conn:
        mid = persist_normalized_demo(conn, demo, target_player_name="XGundiX")
        persist_aim_mechanics(
            conn,
            mid,
            {
                "XGundiX": {
                    "avg_ttd_ms": 245.5,
                    "avg_crosshair_error_deg": 4.2,
                    "counter_strafe_pct": 88.0,
                    "moving_shots_pct": 12.0,
                    "sample_duels": 18,
                }
            },
        )
        loaded = get_player_aim_mechanics(conn, mid, "XGundiX")
        assert loaded["avg_ttd_ms"] == 245.5
        assert loaded["avg_crosshair_error_deg"] == 4.2
        assert loaded["counter_strafe_pct"] == 88.0


def test_team_spacing_classification_and_persistence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.analytics.aim_mechanics import get_player_aim_mechanics
    from app.analytics.normalizer import NormalizedDemo, NormalizedPlayer, NormalizedRound
    from app.analytics.persistence import persist_normalized_demo
    from app.analytics.round_replay import persist_round_frames
    from app.analytics.team_spacing import (
        classify_spacing,
        compute_and_persist_team_spacing,
        compute_spacing_stats,
    )
    from app.config import settings
    from app.db import get_db, init_db
    from app.seed import seed_database

    assert classify_spacing(400.0) == "TRADABLE"
    assert classify_spacing(750.0) == "MEDIUM"
    assert classify_spacing(1100.0) == "ISOLATED"

    stats = compute_spacing_stats([400.0, 500.0, 1200.0])
    assert stats["tradable_deaths_count"] == 2
    assert stats["isolated_peeks_count"] == 1
    assert stats["avg_teammate_spacing_units"] == 700.0

    db_path = tmp_path / "spacing.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))
    init_db(db_path)
    seed_database(db_path)

    demo = NormalizedDemo(
        match_id="spacing-test",
        map_slug="mirage",
        demo_path="spacing.dem",
        players=[
            NormalizedPlayer(steamid="s1", name="XGundiX", team="TR"),
            NormalizedPlayer(steamid="s2", name="Mate", team="TR"),
        ],
        rounds=[NormalizedRound(round_num=1, winner_side="CT")],
    )
    with get_db(db_path) as conn:
        mid = persist_normalized_demo(conn, demo, target_player_name="XGundiX")
        conn.execute(
            """
            INSERT INTO demo_events_xy (match_id, round_num, tick, event_type, player_name, side, radar_x, radar_y)
            VALUES (?, 1, 500, 'DEATH', 'XGundiX', 'TR', 20.0, 20.0)
            """,
            (mid,),
        )
        persist_round_frames(
            conn,
            mid,
            [
                (1, 10.0, "XGundiX", "TR", 20.0, 20.0, 0.0, 1),
                (1, 10.0, "Mate", "TR", 60.0, 20.0, 0.0, 1),  # 40% * 42 = 1680 units -> ISOLATED
            ],
        )
        updated = compute_and_persist_team_spacing(conn, mid)
        assert updated == 1
        mech = get_player_aim_mechanics(conn, mid, "XGundiX")
        assert mech["isolated_peeks_count"] == 1
        assert mech["avg_teammate_spacing_units"] >= 1600.0
