from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import create_app
from app.seed import seed_database


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    test_db = tmp_path / "test_copilot.db"
    monkeypatch.setattr(settings, "database_path", str(test_db))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(test_db)
    app = create_app()
    with TestClient(app) as tc:
        yield tc


def test_health_and_maps(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    maps_res = client.get("/api/maps")
    assert maps_res.status_code == 200
    maps = maps_res.json()
    slugs = {m["slug"] for m in maps}
    assert {"mirage", "inferno", "dust2", "ancient", "anubis", "nuke", "train"}.issubset(slugs)

    mirage = next(m for m in maps if m["slug"] == "mirage")
    inferno = next(m for m in maps if m["slug"] == "inferno")
    assert mirage["callouts_count"] >= 20
    assert mirage["lineups_count"] >= 8
    assert inferno["callouts_count"] >= 20
    assert inferno["lineups_count"] >= 8


def test_callouts_search_and_create(client: TestClient) -> None:
    res = client.get("/api/maps/mirage/callouts", params={"q": "firebox"})
    assert res.status_code == 200
    items = res.json()
    assert len(items) == 1
    assert items[0]["name_en"] == "Firebox"

    create_res = client.post(
        "/api/maps/mirage/callouts",
        json={
            "name_en": "Chair",
            "aliases_en": ["Mid Chair"],
            "name_pt": "Cadeira",
            "description_pt": "Canto com cadeira no Meio abaixo do Connector.",
            "radar_x": 57.0,
            "radar_y": 48.0,
            "side_relevance": "TR",
            "tip_pt": "Bom para esperar a smoke da Janela abrir.",
        },
    )
    assert create_res.status_code == 201
    assert create_res.json()["name_en"] == "Chair"


def test_lineups_crud_and_filters(client: TestClient) -> None:
    res = client.get("/api/lineups", params={"map_slug": "mirage", "side": "TR", "utility_type": "SMOKE"})
    assert res.status_code == 200
    smokes = res.json()
    assert len(smokes) >= 4
    assert all(s["side"] == "TR" and s["utility_type"] == "SMOKE" for s in smokes)

    created = client.post(
        "/api/lineups",
        json={
            "map_slug": "mirage",
            "title": "Flash Pop-Flash Rampa A",
            "side": "TR",
            "utility_type": "FLASH",
            "from_callout": "A Ramp",
            "to_callout": "Tetris",
            "throw_type": "LEFT_CLICK",
            "difficulty": "EASY",
            "instructions_pt": "Tabela na parede superior da Rampa para cegar Stairs e Ticket.",
            "tags": ["a-execute"],
        },
    )
    assert created.status_code == 201
    lineup_id = created.json()["id"]

    patched = client.patch(f"/api/lineups/{lineup_id}", json={"difficulty": "MEDIUM"})
    assert patched.status_code == 200
    assert patched.json()["difficulty"] == "MEDIUM"

    # Test screenshot upload for 'aim' slot and clean up created file
    fake_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    upload_res = client.post(
        f"/api/lineups/{lineup_id}/images/aim",
        files={"file": ("aim_test.png", fake_png, "image/png")},
    )
    assert upload_res.status_code == 200
    assert upload_res.json()["aim_image_url"].endswith(f"lineup_{lineup_id}_aim.png")
    created_img = Path(__file__).resolve().parents[2] / "data" / "lineups" / "mirage" / f"lineup_{lineup_id}_aim.png"
    created_img.unlink(missing_ok=True)

    deleted = client.delete(f"/api/lineups/{lineup_id}")
    assert deleted.status_code == 204


def test_economy_recommendation_and_player_stats_personalization(client: TestClient) -> None:
    # Seed personalized stats favoring M4A4 over M4A1-S and Short zone
    w_res = client.put(
        "/api/stats/weapons",
        json={
            "weapon_name": "M4A4",
            "category": "RIFLE",
            "matches_played": 15,
            "buys_count": 40,
            "kills": 65,
            "deaths": 35,
            "adr": 92.5,
            "hs_pct": 48.0,
            "win_rate_pct": 60.0,
        },
    )
    assert w_res.status_code == 200
    assert w_res.json()["kd_ratio"] == 1.86

    z_res = client.put(
        "/api/stats/zones",
        json={
            "map_slug": "mirage",
            "callout_name": "Short",
            "side": "CT",
            "engagements": 30,
            "kills": 22,
            "deaths": 8,
            "opening_kills": 6,
            "opening_deaths": 2,
        },
    )
    assert z_res.status_code == 200
    assert z_res.json()["success_rate_pct"] == 73.3

    rec_res = client.post(
        "/api/economy/recommend",
        json={"map_slug": "mirage", "side": "CT", "money": 4800},
    )
    assert rec_res.status_code == 200
    rec = rec_res.json()
    assert rec["buy_tier"] == "FULL_BUY"
    assert rec["primary_weapon"] == "M4A4"
    assert "Short" in rec["recommended_position"]
    assert "Defuse Kit" in rec["utility_loadout"]


def test_quick_command_resolution(client: TestClient) -> None:
    cmd1 = client.post("/api/command", json={"text": "smoke janela mirage da base tr"})
    assert cmd1.status_code == 200
    d1 = cmd1.json()
    assert d1["intent"] == "SHOW_LINEUP"
    assert d1["resolved_map_slug"] == "mirage"
    assert any("Janela" in lu["title"] for lu in d1["lineups"])

    cmd2 = client.post("/api/command", json={"text": "onde é firebox"})
    assert cmd2.status_code == 200
    d2 = cmd2.json()
    assert d2["intent"] == "HIGHLIGHT_CALLOUT"
    assert d2["callout"]["name_en"] == "Firebox"


def test_gsi_webhook_and_websocket_broadcast(client: TestClient) -> None:
    # Unauthorized token should fail
    bad_res = client.post("/api/gsi", json={"auth": {"token": "wrong"}})
    assert bad_res.status_code == 401

    with client.websocket_connect("/ws/copilot") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "CONNECTED"

        ws.send_json({"type": "PING"})
        assert ws.receive_json() == {"type": "PONG"}

        gsi_res = client.post(
            "/api/gsi",
            json={
                "auth": {"token": settings.cs2_gsi_auth_token},
                "map": {
                    "name": "de_inferno",
                    "phase": "live",
                    "team_ct": {"score": 5},
                    "team_t": {"score": 4},
                },
                "round": {"phase": "freezetime"},
                "player": {
                    "team": "T",
                    "state": {"money": 4300, "health": 100, "armor": 0, "helmet": False},
                },
            },
        )
        assert gsi_res.status_code == 200
        state = gsi_res.json()
        assert state["map_slug"] == "inferno"
        assert state["side"] == "TR"
        assert state["recommendation"]["buy_tier"] == "FULL_BUY"
        assert state["recommendation"]["primary_weapon"] == "AK-47"

        ws_event = ws.receive_json()
        assert ws_event["type"] == "GSI_UPDATE"
        assert ws_event["payload"]["map_slug"] == "inferno"


def test_faceit_pro_meta_and_intel_endpoints(client: TestClient) -> None:
    meta_res = client.get("/api/intel/pro-meta/mirage", params={"side": "TR"})
    assert meta_res.status_code == 200
    items = meta_res.json()
    assert len(items) >= 1
    assert "Window" in items[0]["priority_smokes"]

    status_res = client.get("/api/intel/ai/status")
    assert status_res.status_code == 200
    assert "ai_provider" in status_res.json()

    # Round 12 last-round of half with $2200 should force buy (never eco)
    r12 = client.post(
        "/api/economy/recommend",
        params={"use_ai": "true"},
        json={
            "map_slug": "mirage",
            "side": "TR",
            "money": 2200,
            "round_number": 12,
            "score_us": 6,
            "score_them": 5,
            "loss_bonus_level": 0,
        },
    )
    assert r12.status_code == 200
    assert r12.json()["buy_tier"] == "FORCE_BUY"

    coach_res = client.get("/api/intel/coaching/report", params={"map_slug": "mirage"})
    assert coach_res.status_code == 200
    coach = coach_res.json()
    assert len(coach["strengths_pt"]) >= 1
    assert len(coach["weaknesses_pt"]) >= 1
    assert len(coach["action_plan_pt"]) >= 1


def test_database_migrations_and_integrity(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["db"]["ok"] is True
    assert body["db"]["foreign_key_violations"] == 0
    assert body["db"]["schema_version"] >= 3
    assert body["db"]["journal_mode"] == "wal"


def test_structured_error_handling_and_request_id(client: TestClient) -> None:
    ok_res = client.get("/api/health")
    assert "x-request-id" in ok_res.headers

    not_found = client.get("/api/maps/nonexistent_map")
    assert not_found.status_code == 404
    nf_body = not_found.json()
    assert nf_body["error"]["code"] == 404
    assert nf_body["error"]["request_id"] == not_found.headers["x-request-id"]

    invalid = client.post("/api/economy/recommend", json={"money": -500})
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == 422


def test_background_job_processing(client: TestClient) -> None:
    res = client.post("/api/intel/demos/parse-async", params={"filename": "missing_test.dem"})
    assert res.status_code == 202
    job = res.json()
    job_id = job["id"]
    assert job["job_type"] == "demo_parse"

    # Fetch job by ID & verify listing
    detail = client.get(f"/api/intel/jobs/{job_id}")
    assert detail.status_code == 200
    assert detail.json()["id"] == job_id
    assert detail.json()["status"] in ("PENDING", "RUNNING", "COMPLETED")

    jobs_list = client.get("/api/intel/jobs")
    assert jobs_list.status_code == 200
    assert any(j["id"] == job_id for j in jobs_list.json())

    missing_job = client.get("/api/intel/jobs/does_not_exist")
    assert missing_job.status_code == 404


def test_websocket_reliability_and_state_sync(client: TestClient) -> None:
    with client.websocket_connect("/ws/copilot") as ws1:
        hello1 = ws1.receive_json()
        assert hello1["type"] == "CONNECTED"

        ws1.send_json({"type": "SWITCH_MAP", "map_slug": "anubis"})
        switched = ws1.receive_json()
        assert switched["type"] == "MAP_SWITCHED"
        assert switched["payload"]["map_slug"] == "anubis"

        # Invalid JSON text should not crash the socket
        ws1.send_text("not-valid-json")
        err_evt = ws1.receive_json()
        assert err_evt["type"] == "ERROR"

        # SYNC_STATE should return latest snapshot
        ws1.send_json({"type": "SYNC_STATE"})
        snap = ws1.receive_json()
        assert snap["type"] == "CONNECTED"
        assert snap["payload"]["last_map_slug"] == "anubis"

    # New reconnecting client should immediately receive last_map_slug in CONNECTED snapshot
    with client.websocket_connect("/ws/copilot") as ws2:
        hello2 = ws2.receive_json()
        assert hello2["type"] == "CONNECTED"
        assert hello2["payload"]["last_map_slug"] == "anubis"


def test_demoparser2_availability_and_capabilities() -> None:
    from demoparser2 import DemoParser

    required_methods = {
        "parse_header",
        "parse_event",
        "parse_events",
        "parse_ticks",
        "parse_grenades",
        "parse_player_info",
        "list_game_events",
    }
    available = set(dir(DemoParser))
    assert required_methods.issubset(available)
