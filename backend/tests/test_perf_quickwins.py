from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.analytics.normalizer import NormalizedDemo, NormalizedGrenade, NormalizedKill
from app.config import settings
from app.db import get_db
from app.main import create_app
from app.seed import seed_database
from app.services.demo_parser import _parse_decompressed_demo


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    test_db = tmp_path / "test_perf.db"
    monkeypatch.setattr(settings, "database_path", str(test_db))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(test_db)
    app = create_app()
    with TestClient(app) as tc:
        yield tc


def test_composite_indexes_exist(client: TestClient) -> None:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index'"
        ).fetchall()
    names = {str(r["name"]) for r in rows}
    assert "idx_demo_events_xy_match_round_player" in names
    assert "idx_matches_type_played" in names


def test_gzip_middleware_compresses_large_json(client: TestClient) -> None:
    res = client.get(
        "/api/maps/mirage/callouts",
        headers={"Accept-Encoding": "gzip"},
    )
    assert res.status_code == 200
    assert len(res.content) > 1024
    assert res.headers.get("content-encoding") == "gzip"


def test_parse_decompressed_demo_single_pass_no_duplicate_parse_event(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _FakeParser:
        def __init__(self, _path: str) -> None:
            pass

        def parse_event(self, *_args, **_kwargs):
            raise AssertionError("parse_event should NOT be called redundantly!")

    fake_demo = NormalizedDemo(
        match_id="perf_m1",
        map_slug="mirage",
        kills=[
            NormalizedKill(
                tick=100,
                round_num=1,
                attacker_steamid="s1",
                attacker_name="Tester",
                attacker_team="CT",
                victim_steamid="s2",
                victim_name="Enemy",
                victim_team="TR",
                weapon="AK-47",
                headshot=True,
            )
        ],
        grenades=[
            NormalizedGrenade(
                tick=90,
                round_num=1,
                thrower_steamid="s1",
                thrower_name="Tester",
                thrower_team="CT",
                grenade_type="SMOKE",
            )
        ],
    )

    monkeypatch.setattr(
        "app.analytics.normalizer.extract_normalized_demo",
        lambda demo_file, parser=None: fake_demo,
    )
    monkeypatch.setattr(
        "app.analytics.round_replay.extract_round_frames_from_demo",
        lambda *args, **kwargs: [],
    )
    monkeypatch.setattr(
        "app.analytics.aim_mechanics.extract_aim_mechanics_from_demo",
        lambda *args, **kwargs: {},
    )

    with get_db() as conn:
        res = _parse_decompressed_demo(
            conn=conn,
            raw_path=tmp_path / "m.dem",
            demo_path=tmp_path / "m.dem",
            target_player_name="Tester",
            mode="player_profile",
            DemoParser=_FakeParser,
        )
    assert res["status"] == "parsed"
    assert res["smokes_detected"] == 1
    assert res["weapons_extracted"] == 1
