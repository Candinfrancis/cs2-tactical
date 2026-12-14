from app.analytics.normalizer import normalize_raw_events, normalize_side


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
