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
    assert inferno["callouts_count"] >= 20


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


def test_pro_meta_and_intel_endpoints(client: TestClient) -> None:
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
    assert body["db"]["schema_version"] >= 7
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


def test_demo_upload_queues_background_job(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.routers.intel as intel_router
    import app.services.demo_parser as demo_parser_svc

    monkeypatch.setattr(demo_parser_svc, "DEMOS_DIR", tmp_path)
    monkeypatch.setattr(intel_router, "DEMOS_DIR", tmp_path)

    res = client.post(
        "/api/intel/demos/upload",
        data={"mode": "pro_benchmark", "player_name": "pro1"},
        files={"file": ("pro_match.dem", b"HL2DEMO_FAKE_BYTES", "application/octet-stream")},
    )
    assert res.status_code == 202
    body = res.json()
    assert body["job_type"] == "demo_upload_parse"
    assert body["filename"] == "pro_match.dem"
    assert (tmp_path / "pro" / "pro_match.dem").exists()

    demos_res = client.get("/api/intel/demos")
    assert demos_res.status_code == 200
    assert any(d["filename"] == "pro_match.dem" and d["demo_type"] == "pro" for d in demos_res.json())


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


def test_pro_benchmarks_endpoint_and_aggregation(client: TestClient) -> None:
    from app.analytics.normalizer import (
        NormalizedDamage,
        NormalizedDemo,
        NormalizedGrenade,
        NormalizedKill,
        NormalizedRound,
    )
    from app.analytics.pro_benchmarks import aggregate_pro_demo_to_benchmarks
    from app.db import get_db

    # Endpoint should auto-seed default benchmarks and filter by map/side
    resp = client.get("/api/analytics/pro-benchmarks?map_slug=mirage&side=CT")
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["map_slug"] == "mirage"
    assert rows[0]["side"] == "CT"
    assert rows[0]["avg_adr"] > 0

    # Aggregating a parsed pro demo should update sample_demos and metrics
    demo = NormalizedDemo(
        match_id="pro-mirage-unit-test",
        map_slug="mirage",
        demo_path="data/demos/pro/test_pro.dem",
        rounds=[
            NormalizedRound(round_num=1, winner_side="CT", ct_score=1, t_score=0),
            NormalizedRound(round_num=2, winner_side="TR", ct_score=1, t_score=1),
        ],
        kills=[
            NormalizedKill(
                round_num=1,
                tick=100,
                attacker_steamid="76561198000000001",
                attacker_name="s1mple",
                attacker_team="CT",
                victim_steamid="76561198000000002",
                victim_name="t1",
                victim_team="TR",
                weapon="awp",
                headshot=True,
                assisted_flash=True,
            ),
            NormalizedKill(
                round_num=2,
                tick=500,
                attacker_steamid="76561198000000002",
                attacker_name="t1",
                attacker_team="TR",
                victim_steamid="76561198000000001",
                victim_name="s1mple",
                victim_team="CT",
                weapon="ak47",
                headshot=False,
            ),
        ],
        damages=[
            NormalizedDamage(
                round_num=1,
                tick=100,
                attacker_steamid="76561198000000001",
                attacker_name="s1mple",
                victim_steamid="76561198000000002",
                weapon="awp",
                dmg_health=100,
            ),
        ],
        grenades=[
            NormalizedGrenade(
                round_num=1,
                tick=50,
                thrower_steamid="76561198000000001",
                thrower_name="s1mple",
                thrower_team="CT",
                grenade_type="FLASH",
            ),
        ],
    )
    with get_db() as conn:
        result = aggregate_pro_demo_to_benchmarks(conn, demo)
        assert "CT" in result["updated_sides"]
        assert "TR" in result["updated_sides"]

    resp_after = client.get("/api/analytics/pro-benchmarks?map_slug=mirage&side=CT")
    assert resp_after.status_code == 200
    updated = resp_after.json()[0]
    assert updated["sample_demos"] >= 1


def test_match_pro_comparison_endpoint(client: TestClient) -> None:
    from app.analytics.normalizer import (
        NormalizedDamage,
        NormalizedDemo,
        NormalizedKill,
        NormalizedPlayer,
        NormalizedRound,
    )
    from app.analytics.persistence import persist_normalized_demo
    from app.db import get_db

    demo = NormalizedDemo(
        match_id="compare-match-unit-test",
        map_slug="mirage",
        demo_path="data/demos/my_match.dem",
        players=[
            NormalizedPlayer(steamid="76561198000000099", name="Gundi", team="CT"),
            NormalizedPlayer(steamid="76561198000000088", name="Enemy1", team="TR"),
        ],
        rounds=[
            NormalizedRound(round_num=1, winner_side="CT", ct_score=1, t_score=0),
            NormalizedRound(round_num=2, winner_side="CT", ct_score=2, t_score=0),
        ],
        kills=[
            NormalizedKill(
                round_num=1,
                tick=100,
                attacker_steamid="76561198000000099",
                attacker_name="Gundi",
                attacker_team="CT",
                victim_steamid="76561198000000088",
                victim_name="Enemy1",
                victim_team="TR",
                weapon="ak47",
                headshot=True,
            ),
        ],
        damages=[
            NormalizedDamage(
                round_num=1,
                tick=100,
                attacker_steamid="76561198000000099",
                attacker_name="Gundi",
                victim_steamid="76561198000000088",
                weapon="ak47",
                dmg_health=100,
            ),
        ],
    )
    with get_db() as conn:
        match_id = persist_normalized_demo(
            conn, demo, target_player_name="Gundi", demo_type="mine", analyzed_player="Gundi"
        )

    resp = client.get(f"/api/analytics/matches/{match_id}/compare?player_name=Gundi")
    assert resp.status_code == 200
    data = resp.json()
    assert data["match_id"] == match_id
    assert data["player_name"] == "Gundi"
    assert 0 <= data["overall_gap_score"] <= 100
    assert len(data["pillars"]) == 5
    assert "adr" in data["deltas"]
    assert "avg_adr" in data["pro_metrics"]

    resp_404 = client.get("/api/analytics/matches/999999/compare")
    assert resp_404.status_code == 404

    dossier_resp = client.get(f"/api/coaching/matches/{match_id}/dossier?player_name=Gundi")
    assert dossier_resp.status_code == 200
    dossier = dossier_resp.json()
    assert dossier["match"]["match_id"] == match_id
    assert "vs_pro_deltas" in dossier
    assert "mistakes_by_round" in dossier
    assert "hotspot_deaths" in dossier

    analyze_resp = client.post(f"/api/coaching/matches/{match_id}/analyze?player_name=Gundi")
    assert analyze_resp.status_code == 200
    analysis = analyze_resp.json()
    assert analysis["match_id"] == match_id
    assert "summary_pt" in analysis
    assert isinstance(analysis["what_you_did_well"], list)
    assert isinstance(analysis["pro_comparison_insights"], list)
    assert isinstance(analysis["training_plan"], list)

    chat_resp = client.post(
        f"/api/coaching/matches/{match_id}/chat",
        json={"question": "Como esteve o meu aim e ADR comparado aos Pros?", "player_name": "Gundi"},
    )
    assert chat_resp.status_code == 200
    chat = chat_resp.json()
    assert chat["match_id"] == match_id
    assert "answer_pt" in chat
    assert isinstance(chat["suggested_followups"], list)


def test_gemini_ai_provider_status_detection(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import settings
    from app.services.ai_provider import ai_status

    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "ai_model", "gemini-flash-lite-latest")
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    st = ai_status()
    assert st["ai_provider"] == "gemini"
    assert st["ai_configured"] is True
    assert st["offline_mode"] is False


def test_utility_grenades_persisted_to_heatmap(client: TestClient) -> None:
    from app.analytics.mistake_detector import persist_demo_mistakes_and_xy
    from app.analytics.normalizer import NormalizedDemo, NormalizedGrenade, NormalizedRound
    from app.analytics.persistence import persist_normalized_demo
    from app.db import get_db

    demo = NormalizedDemo(
        match_id="util-heatmap-unit-test",
        map_slug="mirage",
        demo_path="data/demos/util_test.dem",
        rounds=[NormalizedRound(round_num=1, winner_side="TR", ct_score=0, t_score=1)],
        grenades=[
            NormalizedGrenade(
                round_num=1,
                tick=200,
                thrower_steamid="76561198000000099",
                thrower_name="Gundi",
                thrower_team="TR",
                grenade_type="SMOKE",
                x=-1000.0,
                y=-500.0,
            ),
            NormalizedGrenade(
                round_num=1,
                tick=220,
                thrower_steamid="76561198000000099",
                thrower_name="Gundi",
                thrower_team="TR",
                grenade_type="FLASH",
                x=-900.0,
                y=-400.0,
            ),
        ],
    )
    with get_db() as conn:
        match_id = persist_normalized_demo(conn, demo, target_player_name="Gundi", demo_type="mine")
        persist_demo_mistakes_and_xy(conn, match_id, demo, target_player_name="Gundi")

    resp = client.get(f"/api/analytics/matches/{match_id}/heatmap")
    assert resp.status_code == 200
    types = {p["event_type"] for p in resp.json()}
    assert "SMOKE" in types
    assert "FLASH" in types


def test_aim_shots_missed_and_spray_extraction(client: TestClient) -> None:
    from app.analytics.normalizer import (
        NormalizedDamage,
        NormalizedDemo,
        NormalizedPlayer,
        NormalizedRound,
        NormalizedShot,
    )
    from app.analytics.persistence import persist_normalized_demo
    from app.db import get_db

    demo = NormalizedDemo(
        match_id="aim-spray-unit-test",
        map_slug="cache",
        demo_path="data/demos/aim_test.dem",
        players=[NormalizedPlayer(steamid="76561198000000099", name="Gundi", team="CT")],
        rounds=[NormalizedRound(round_num=1, winner_side="CT", ct_score=1, t_score=0)],
        shots=[
            NormalizedShot(tick=100, round_num=1, player_steamid="76561198000000099", player_name="Gundi", weapon="ak47"),
            NormalizedShot(tick=108, round_num=1, player_steamid="76561198000000099", player_name="Gundi", weapon="ak47"),
            NormalizedShot(tick=116, round_num=1, player_steamid="76561198000000099", player_name="Gundi", weapon="ak47"),
            NormalizedShot(tick=200, round_num=1, player_steamid="76561198000000099", player_name="Gundi", weapon="ak47"),
        ],
        damages=[
            NormalizedDamage(tick=100, round_num=1, attacker_steamid="76561198000000099", attacker_name="Gundi", victim_steamid="enemy1", weapon="ak47", dmg_health=27),
            NormalizedDamage(tick=108, round_num=1, attacker_steamid="76561198000000099", attacker_name="Gundi", victim_steamid="enemy1", weapon="ak47", dmg_health=27),
        ],
    )
    with get_db() as conn:
        match_id = persist_normalized_demo(conn, demo, target_player_name="Gundi", demo_type="mine")

    resp = client.get(f"/api/analytics/matches/{match_id}/compare?player_name=Gundi")
    assert resp.status_code == 200
    pm = resp.json()["player_metrics"]
    assert pm["shots_fired"] == 4
    assert pm["shots_hit"] == 2
    assert pm["missed_shots"] == 2
    assert pm["accuracy_pct"] == 50.0
    assert pm["spray_shots"] == 2
    assert pm["spray_accuracy_pct"] == 50.0
    assert len(resp.json()["scoreboard"]) == 1

    # Verify AI analysis caching avoids redundant calls
    first_ai = client.post(f"/api/coaching/matches/{match_id}/analyze?player_name=Gundi")
    assert first_ai.status_code == 200
    assert first_ai.json().get("cached") is False
    second_ai = client.post(f"/api/coaching/matches/{match_id}/analyze?player_name=Gundi")
    assert second_ai.status_code == 200
    assert second_ai.json().get("cached") is True


def test_zst_demo_auto_decompression(tmp_path: Path) -> None:
    from compression import zstd
    from app.services.demo_parser import _ensure_decompressed

    raw_bytes = b"PBDEMS2\x00dummy-cs2-demo-payload"
    zst_file = tmp_path / "faceit_match.dem.zst"
    with zstd.open(zst_file, "wb") as f:
        f.write(raw_bytes)

    out_path = _ensure_decompressed(zst_file)
    assert out_path.name == "faceit_match.dem"
    assert out_path.read_bytes() == raw_bytes


def test_migration_v10_round_frames_and_simulations(client: TestClient) -> None:
    from app.db import get_db, init_db
    from app.migrations import get_schema_version

    init_db()
    with get_db() as conn:
        assert get_schema_version(conn) >= 10
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        assert "round_player_frames" in tables
        assert "round_simulations_cache" in tables


def test_persist_round_frames_for_replay(client: TestClient) -> None:
    from app.analytics.normalizer import NormalizedDemo, NormalizedRound
    from app.analytics.persistence import persist_normalized_demo
    from app.analytics.round_replay import get_round_replay_data, persist_round_frames
    from app.db import get_db

    demo = NormalizedDemo(
        match_id="round-frames-unit-test",
        map_slug="mirage",
        demo_path="data/demos/replay_test.dem",
        rounds=[NormalizedRound(round_num=1, winner_side="TR", ct_score=0, t_score=1)],
    )
    with get_db() as conn:
        match_id = persist_normalized_demo(conn, demo, target_player_name="XGundiX", demo_type="mine")
        inserted = persist_round_frames(
            conn,
            match_id,
            [
                (1, 0.0, "XGundiX", "TR", 88.0, 36.0, -140.0, 1),
                (1, 0.5, "XGundiX", "TR", 82.0, 40.0, -135.0, 1),
                (1, 0.0, "Enemy1", "CT", 40.0, 46.0, 10.0, 1),
            ],
        )
        assert inserted == 3
        replay = get_round_replay_data(conn, match_id, 1)
        assert replay is not None
        assert len(replay["frames"]) == 2
        assert replay["duration_sec"] == 0.5

    resp = client.get(f"/api/analytics/matches/{match_id}/rounds/1/replay")
    assert resp.status_code == 200
    assert len(resp.json()["frames"]) == 2


def test_simulation_scenario_schema_validation() -> None:
    from app.coaching.simulation_schema import SimulationScenario

    scenario = SimulationScenario(
        match_id=1,
        round_num=4,
        map_slug="mirage",
        side="TR",
        title_pt="Execução A com Smoke Window + CT",
        summary_pt="Lançar smoke CT e flash de suporte antes da entrada por Ramp.",
        target_zone="A Site",
        duration_sec=14.0,
        players=[
            {
                "id": "p1",
                "label": "Tu (Entry)",
                "role": "YOU",
                "keyframes": [{"t": 0.0, "x": 70.0, "y": 64.0}, {"t": 6.0, "x": 57.0, "y": 74.0}],
            }
        ],
        utilities=[
            {
                "type": "SMOKE",
                "from_x": 78.0,
                "from_y": 58.0,
                "to_x": 45.0,
                "to_y": 81.0,
                "throw_sec": 1.0,
                "detonate_sec": 3.0,
                "duration_sec": 15.0,
                "note_pt": "Smoke Ticket / CT",
            }
        ],
    )
    assert scenario.map_slug == "mirage"
    assert scenario.utilities[0].type == "SMOKE"


def test_tactics_library_anchors_for_active_duty() -> None:
    from app.coaching.tactics_library import find_best_tactic_anchor, load_map_tactics

    for m in ("mirage", "cache", "dust2", "inferno", "anubis", "ancient", "nuke"):
        plays = load_map_tactics(m)
        assert len(plays) >= 1
    anchor = find_best_tactic_anchor("mirage", callout="Window", hint_text="Mid")
    assert anchor is not None
    assert anchor["id"] == "mirage_mid_control"


def test_simulate_match_endpoint_and_cache(client: TestClient) -> None:
    from app.analytics.normalizer import NormalizedDemo, NormalizedRound
    from app.analytics.persistence import persist_normalized_demo
    from app.db import get_db

    demo = NormalizedDemo(
        match_id="sim-endpoint-unit-test",
        map_slug="mirage",
        demo_path="data/demos/sim_test.dem",
        rounds=[NormalizedRound(round_num=1, winner_side="TR", ct_score=0, t_score=1)],
    )
    with get_db() as conn:
        match_id = persist_normalized_demo(conn, demo, target_player_name="XGundiX", demo_type="mine")

    payload = {
        "round_num": 1,
        "callout": "A Ramp",
        "improvement_text": "Lançar smoke CT e flash antes de entrar na Ramp.",
        "player_name": "XGundiX",
    }
    r1 = client.post(f"/api/coaching/matches/{match_id}/simulate", json=payload)
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["cached"] is False
    assert len(d1["players"]) >= 1
    assert len(d1["utilities"]) >= 1

    r2 = client.post(f"/api/coaching/matches/{match_id}/simulate", json=payload)
    assert r2.status_code == 200
    assert r2.json()["cached"] is True


def test_ai_models_list_endpoint(client: TestClient) -> None:
    resp = client.get("/api/intel/ai/models")
    assert resp.status_code == 200
    data = resp.json()
    assert "models" in data
    assert len(data["models"]) >= 1


def test_cs2_real_utility_radii_scale() -> None:
    from app.tactical.radar import get_utility_radii_pct

    mirage_r = get_utility_radii_pct("mirage")
    nuke_r = get_utility_radii_pct("nuke")
    dust2_r = get_utility_radii_pct("dust2")
    # Smaller map scale (dust2=4.4) yields larger radar% smoke than larger scale (nuke=7.0)
    assert dust2_r["smoke_radius_pct"] > mirage_r["smoke_radius_pct"] > nuke_r["smoke_radius_pct"]
    assert 2.0 <= nuke_r["smoke_radius_pct"] <= 3.0
    assert 3.0 <= dust2_r["smoke_radius_pct"] <= 4.2


def test_pro_real_utilities_clustering_and_listing() -> None:
    from app.analytics.pro_utilities import list_pro_real_utilities, upsert_pro_real_utility
    from app.db import get_db, init_db

    init_db()
    with get_db() as conn:
        upsert_pro_real_utility(
            conn,
            map_slug="mirage",
            side="TR",
            utility_type="SMOKE",
            from_x=88.0,
            from_y=36.0,
            to_x=40.0,
            to_y=46.0,
            callout_from="T Spawn",
            callout_to="Window",
            source_demo="pro_1.dem",
        )
        upsert_pro_real_utility(
            conn,
            map_slug="mirage",
            side="TR",
            utility_type="SMOKE",
            from_x=87.5,
            from_y=36.5,
            to_x=40.5,
            to_y=46.2,
            callout_from="T Spawn",
            callout_to="Window",
            source_demo="pro_2.dem",
        )
        rows = list_pro_real_utilities(conn, "mirage", side="TR", utility_type="SMOKE")
        assert len(rows) >= 1
        assert rows[0]["usage_count"] >= 2


def test_simulation_timing_sync_and_outcome(client: TestClient) -> None:
    from app.analytics.normalizer import NormalizedDemo, NormalizedRound
    from app.analytics.persistence import persist_normalized_demo
    from app.analytics.pro_utilities import upsert_pro_real_utility
    from app.analytics.round_replay import persist_round_frames
    from app.db import get_db

    demo = NormalizedDemo(
        match_id="sim-sync-unit-test",
        map_slug="mirage",
        demo_path="data/demos/sim_sync.dem",
        rounds=[NormalizedRound(round_num=1, winner_side="TR", ct_score=0, t_score=1)],
    )
    with get_db() as conn:
        match_id = persist_normalized_demo(conn, demo, target_player_name="XGundiX", demo_type="mine")
        persist_round_frames(
            conn,
            match_id,
            [
                (1, 0.0, "XGundiX", "TR", 86.0, 38.0, 180.0, 1),
                (1, 3.0, "XGundiX", "TR", 75.0, 45.0, 180.0, 1),
                (1, 6.0, "XGundiX", "TR", 65.0, 46.0, 180.0, 1),
                (1, 9.0, "XGundiX", "TR", 55.0, 46.0, 180.0, 1),
            ],
        )
        upsert_pro_real_utility(
            conn,
            map_slug="mirage",
            side="TR",
            utility_type="SMOKE",
            from_x=75.0,
            from_y=45.0,
            to_x=40.0,
            to_y=46.0,
            callout_from="Top Mid",
            callout_to="Window",
            source_demo="pro_sync.dem",
        )

    resp = client.post(
        f"/api/coaching/matches/{match_id}/simulate",
        json={
            "round_num": 1,
            "callout": "Window",
            "improvement_text": "Smokar Window antes de avançar no Meio.",
            "player_name": "XGundiX",
            "force_refresh": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["outcome_pt"]
    max_det = max(u["detonate_sec"] for u in data["utilities"])
    assert data["duration_sec"] >= max_det + 2.0
    # Verify every actor's keyframes reach the end of the simulation
    for actor in data["players"]:
        assert actor["keyframes"][-1]["t"] >= data["duration_sec"] - 0.5


def test_decompressed_demo_context_cleans_temp_file(tmp_path: Path) -> None:
    from compression import zstd
    from app.services.demo_parser import decompressed_demo_context

    zst_file = tmp_path / "temp_test.dem.zst"
    with zstd.open(zst_file, "wb") as f:
        f.write(b"PBDEMS2\x00test")

    with decompressed_demo_context(zst_file) as tmp_dem:
        assert tmp_dem.exists()
        assert tmp_dem.parent != tmp_path
        captured_path = tmp_dem

    assert not captured_path.exists()
    assert not (tmp_path / "temp_test.dem").exists()


def test_compress_demo_to_zst_and_policy(tmp_path: Path) -> None:
    from app.services.demo_storage import apply_storage_policy, compress_demo_to_zst

    raw = tmp_path / "sample.dem"
    raw.write_bytes(b"CS2DEMO_REPEAT_PAYLOAD_" * 5000)
    zst_path = compress_demo_to_zst(raw, delete_source=True)
    assert zst_path.exists()
    assert zst_path.name == "sample.dem.zst"
    assert not raw.exists()
    assert zst_path.stat().st_size < 10000

    res = apply_storage_policy(zst_path, mode="db_only")
    assert res["policy"] == "db_only"
    assert not zst_path.exists()


def test_demos_storage_endpoint(client: TestClient) -> None:
    resp = client.get("/api/intel/demos/storage")
    assert resp.status_code == 200
    data = resp.json()
    assert "total_mb" in data
    assert "raw_dem_count" in data
    assert "compressed_count" in data


def test_round_economy_classification_and_pro_patterns(client: TestClient) -> None:
    from app.analytics.normalizer import (
        NormalizedDemo,
        NormalizedKill,
        NormalizedPlayer,
        NormalizedPurchase,
        NormalizedRound,
    )
    from app.analytics.round_economy import (
        aggregate_pro_economy_patterns,
        classify_budget_tier,
        get_round_economy_context,
        persist_round_economy,
    )
    from app.db import get_db

    assert classify_budget_tier(300, "") == "ECO"
    assert classify_budget_tier(2100, "MP9") == "FORCE_BUY"
    assert classify_budget_tier(3200, "FAMAS") == "HALF_BUY"
    assert classify_budget_tier(4500, "AK-47") == "FULL_BUY"

    demo = NormalizedDemo(
        match_id="econ_test",
        map_slug="mirage",
        demo_path="econ_test.dem",
        players=[NormalizedPlayer(steamid="76561198000000001", name="donk", team="TR")],
        rounds=[
            NormalizedRound(round_num=1, winner_side="TR"),
            NormalizedRound(round_num=2, winner_side="TR"),
        ],
        purchases=[
            NormalizedPurchase(tick=100, round_num=1, player_steamid="76561198000000001", player_name="donk", item_name="Glock-18"),
            NormalizedPurchase(tick=200, round_num=2, player_steamid="76561198000000001", player_name="donk", item_name="AK-47"),
            NormalizedPurchase(tick=210, round_num=2, player_steamid="76561198000000001", player_name="donk", item_name="ASSAULTSUIT"),
            NormalizedPurchase(tick=220, round_num=2, player_steamid="76561198000000001", player_name="donk", item_name="SMOKEGRENADE"),
        ],
        kills=[
            NormalizedKill(
                tick=500,
                round_num=2,
                attacker_steamid="76561198000000001",
                attacker_name="donk",
                attacker_team="TR",
                victim_steamid="76561198000000002",
                victim_name="opp",
                victim_team="CT",
                weapon="ak47",
                headshot=True,
            )
        ],
    )

    from app.analytics.persistence import persist_normalized_demo

    with get_db() as conn:
        match_id = persist_normalized_demo(
            conn,
            demo,
            source="pro_demo",
            analyzed_player="donk",
        )
        inserted = persist_round_economy(conn, match_id, demo)
        assert inserted >= 2
        pro_rows = aggregate_pro_economy_patterns(conn, demo)
        assert pro_rows >= 1
        ctx = get_round_economy_context(conn, match_id, "donk")
        assert len(ctx["rounds"]) >= 2
        assert any(r["budget_tier"] == "FULL_BUY" for r in ctx["rounds"])
        assert len(ctx["pro_patterns"]) >= 1


def test_simulation_weapon_and_budget_override(client: TestClient) -> None:
    from app.analytics.normalizer import NormalizedDemo, NormalizedPlayer, NormalizedRound
    from app.analytics.persistence import persist_normalized_demo
    from app.db import get_db

    demo = NormalizedDemo(
        match_id="sim-econ-override-test",
        map_slug="mirage",
        demo_path="sim_econ.dem",
        players=[NormalizedPlayer(steamid="76561198000000011", name="XGundiX", team="CT")],
        rounds=[NormalizedRound(round_num=3, winner_side="CT")],
    )
    with get_db() as conn:
        match_id = persist_normalized_demo(
            conn,
            demo,
            source="demo_upload",
            analyzed_player="XGundiX",
        )

    eco_resp = client.post(
        f"/api/coaching/matches/{match_id}/simulate",
        json={
            "round_num": 3,
            "callout": "Mid",
            "improvement_text": "Evitar duelo longo de pistola",
            "player_name": "XGundiX",
            "budget_override": "ECO",
            "force_refresh": True,
        },
    )
    assert eco_resp.status_code == 200
    eco_data = eco_resp.json()
    assert eco_data["win_prediction"]["budget_tier"] == "ECO"

    full_resp = client.post(
        f"/api/coaching/matches/{match_id}/simulate",
        json={
            "round_num": 3,
            "callout": "Mid",
            "improvement_text": "Evitar duelo longo de pistola",
            "player_name": "XGundiX",
            "budget_override": "FULL_BUY",
            "weapon_override": "AWP",
            "force_refresh": True,
        },
    )
    assert full_resp.status_code == 200
    full_data = full_resp.json()
    assert full_data["win_prediction"]["budget_tier"] == "FULL_BUY"
    assert full_data["win_prediction"]["weapon_used"] == "AWP"
    assert full_data["win_prediction"]["simulated_win_pct"] > eco_data["win_prediction"]["simulated_win_pct"]


def test_auto_coach_categories_in_match_analysis(client: TestClient) -> None:
    import asyncio
    from app.analytics.normalizer import NormalizedDemo, NormalizedPlayer, NormalizedRound
    from app.analytics.persistence import persist_normalized_demo
    from app.coaching.match_coach import analyze_match_with_ai
    from app.db import get_db

    demo = NormalizedDemo(
        match_id="auto-coach-cat-test",
        map_slug="mirage",
        demo_path="auto_coach.dem",
        players=[NormalizedPlayer(steamid="76561198000000021", name="XGundiX", team="TR")],
        rounds=[NormalizedRound(round_num=1, winner_side="TR")],
    )
    with get_db() as conn:
        match_id = persist_normalized_demo(conn, demo, source="demo_upload", analyzed_player="XGundiX")
        report = asyncio.run(analyze_match_with_ai(conn, match_id, player_name="XGundiX"))

    assert report is not None
    cats = report.get("categories", [])
    assert len(cats) == 5
    names = {c["name"] for c in cats}
    assert "Mira & Spray" in names
    assert "Economia & Compras" in names


def test_practice_cfg_endpoint(client: TestClient) -> None:
    from app.analytics.normalizer import NormalizedDemo, NormalizedPlayer, NormalizedRound
    from app.analytics.persistence import persist_normalized_demo
    from app.db import get_db

    demo = NormalizedDemo(
        match_id="cfg-export-test",
        map_slug="mirage",
        demo_path="cfg_test.dem",
        players=[NormalizedPlayer(steamid="76561198000000031", name="XGundiX", team="TR")],
        rounds=[NormalizedRound(round_num=1, winner_side="TR")],
    )
    with get_db() as conn:
        mid = persist_normalized_demo(conn, demo, source="demo_upload", analyzed_player="XGundiX")

    res = client.get(f"/api/coaching/matches/{mid}/practice-cfg")
    assert res.status_code == 200
    data = res.json()
    assert data["filename"] == "treino_mirage.cfg"
    assert "sv_cheats 1" in data["cfg_text"]
    assert "sv_rethrow_last_grenade" in data["console_one_liner"]


def test_analytics_trends_endpoint(client: TestClient) -> None:
    from app.analytics.normalizer import NormalizedDemo, NormalizedKill, NormalizedPlayer, NormalizedRound
    from app.analytics.persistence import persist_normalized_demo
    from app.db import get_db

    with get_db() as conn:
        for idx in range(1, 5):
            demo = NormalizedDemo(
                match_id=f"trend-match-{idx}",
                map_slug="mirage",
                demo_path=f"trend_{idx}.dem",
                players=[NormalizedPlayer(steamid="s1", name="XGundiX", team="TR")],
                rounds=[NormalizedRound(round_num=1, winner_side="TR")],
                kills=[
                    NormalizedKill(
                        tick=200 * k,
                        round_num=1,
                        attacker_steamid="s1",
                        attacker_name="XGundiX",
                        attacker_team="TR",
                        victim_steamid=f"opp{k}",
                        victim_name=f"Opp{k}",
                        victim_team="CT",
                        weapon="ak47",
                        headshot=(k <= idx),
                    )
                    for k in range(1, idx + 1)
                ],
            )
            persist_normalized_demo(conn, demo, source="demo_upload", analyzed_player="XGundiX")

    res = client.get("/api/analytics/trends", params={"player_name": "XGundiX", "limit": 10})
    assert res.status_code == 200
    data = res.json()
    assert data["matches_count"] == 4
    assert len(data["categories"]) == 5
    mira = next(c for c in data["categories"] if c["key"] == "mira")
    assert len(mira["points"]) == 4


def test_demo_watcher_status_and_dedup(client: TestClient) -> None:
    from app.analytics.normalizer import NormalizedDemo, NormalizedPlayer, NormalizedRound
    from app.analytics.persistence import persist_normalized_demo
    from app.db import get_db
    from app.services.demo_watcher import SUPPORTED_DEMO_PATTERNS, _is_already_in_db

    assert "*.dem.zst" in SUPPORTED_DEMO_PATTERNS
    res = client.get("/api/intel/watcher/status")
    assert res.status_code == 200
    data = res.json()
    assert data["active"] is True
    assert ".dem.zst" in data["supported_extensions"]

    demo = NormalizedDemo(
        match_id="watcher-dedup-test",
        map_slug="mirage",
        demo_path="faceit_match_999.dem",
        players=[NormalizedPlayer(steamid="s1", name="XGundiX", team="TR")],
        rounds=[NormalizedRound(round_num=1, winner_side="TR")],
    )
    with get_db() as conn:
        persist_normalized_demo(conn, demo, source="demo_upload", analyzed_player="XGundiX")
        assert _is_already_in_db(conn, "faceit_match_999.dem.zst") is True
        assert _is_already_in_db(conn, "unseen_match_111.dem.zst") is False


def test_utility_planner_eco_team_flash_and_timing(client: TestClient) -> None:
    from app.analytics.normalizer import NormalizedDemo, NormalizedPlayer, NormalizedRound
    from app.analytics.persistence import persist_normalized_demo
    from app.analytics.round_replay import persist_round_frames
    from app.coaching.utility_planner import (
        is_flash_safe_for_team,
        is_smoke_blocking_enemy,
        plan_tactical_utilities,
    )
    from app.db import get_db

    # 1. Anti-team-flash & smoke-on-self geometry checks
    assert is_flash_safe_for_team(50.0, 50.0, [(52.0, 51.0)], [(70.0, 50.0)]) is False
    assert is_flash_safe_for_team(68.0, 50.0, [(40.0, 50.0)], [(72.0, 50.0)]) is True
    assert is_smoke_blocking_enemy(50.0, 50.0, (51.0, 50.0), [(80.0, 50.0)]) is False
    assert is_smoke_blocking_enemy(65.0, 50.0, (45.0, 50.0), [(80.0, 50.0)]) is True

    demo = NormalizedDemo(
        match_id="util-planner-test",
        map_slug="mirage",
        demo_path="util_plan.dem",
        players=[
            NormalizedPlayer(steamid="s1", name="XGundiX", team="TR"),
            NormalizedPlayer(steamid="s2", name="EnemyCT", team="CT"),
        ],
        rounds=[NormalizedRound(round_num=1, winner_side="CT")],
    )
    with get_db() as conn:
        mid = persist_normalized_demo(conn, demo, source="demo_upload", analyzed_player="XGundiX")
        persist_round_frames(
            conn,
            mid,
            [
                (1, 0.0, "XGundiX", "TR", 80.0, 75.0, 0.0, 1),
                (1, 6.0, "XGundiX", "TR", 52.0, 50.0, 0.0, 1),
                (1, 6.0, "EnemyCT", "CT", 40.0, 40.0, 0.0, 1),
            ],
        )
        players = [
            {
                "id": "you",
                "label": "XGundiX (Tu)",
                "role": "YOU",
                "keyframes": [{"t": 0.0, "x": 80.0, "y": 75.0}, {"t": 6.0, "x": 52.0, "y": 50.0}],
            },
            {
                "id": "en",
                "label": "Inimigo (CT)",
                "role": "ENEMY",
                "keyframes": [{"t": 0.0, "x": 40.0, "y": 40.0}, {"t": 6.0, "x": 40.0, "y": 40.0}],
            },
        ]

        # 2. ECO round -> 0 utilities planned
        eco_plan = plan_tactical_utilities(
            conn, mid, 1, "mirage", "TR", "XGundiX", "Mid", "Morreste em Mid", "ECO", players, 12.0
        )
        assert eco_plan["utilities"] == []
        assert "ECO" in eco_plan["utility_verdict_pt"]

        # 3. FULL_BUY with Pro utilities -> Smoke before Flash chronologically
        conn.execute(
            """
            INSERT INTO pro_real_utilities (map_slug, side, utility_type, callout_from, callout_to, from_x, from_y, to_x, to_y, usage_count)
            VALUES
              ('mirage', 'TR', 'SMOKE', 'T Spawn', 'Window', 78.0, 74.0, 43.0, 43.0, 5),
              ('mirage', 'TR', 'FLASH', 'Mid', 'Mid', 51.0, 50.0, 44.0, 42.0, 4)
            """
        )
        full_plan = plan_tactical_utilities(
            conn, mid, 1, "mirage", "TR", "XGundiX", "Mid", "Abrir Mid sem utilitário", "FULL_BUY", players, 12.0
        )
        utils = full_plan["utilities"]
        assert len(utils) == 2
        smoke = next(u for u in utils if u["type"] == "SMOKE")
        flash = next(u for u in utils if u["type"] == "FLASH")
        assert smoke["throw_sec"] < flash["throw_sec"]
        assert smoke["throw_sec"] >= 1.0

        # 4. Negative feedback suppressing flash actually removes FLASH from 2D simulation
        conn.execute(
            """
            INSERT INTO ai_coaching_feedback (match_id, player_name, map_slug, target_type, target_ref, rating, comment_pt)
            VALUES (?, 'XGundiX', 'mirage', 'simulation', 'R1', -1, 'parar de mandar a flash pela parede')
            """,
            (mid,),
        )
        suppressed_plan = plan_tactical_utilities(
            conn, mid, 1, "mirage", "TR", "XGundiX", "Mid", "Abrir Mid sem utilitário", "FULL_BUY", players, 12.0
        )
        assert all(u["type"] != "FLASH" for u in suppressed_plan["utilities"])


def test_coaching_feedback_tuning_and_export(client: TestClient) -> None:
    from app.coaching.feedback_tuning import build_prompt_tuning_block
    from app.db import get_db

    # 1. Empty comment should NOT inject fluff into prompt
    r0 = client.post(
        "/api/coaching/feedback",
        json={
            "match_id": 1,
            "player_name": "XGundiX",
            "map_slug": "mirage",
            "target_type": "match_review",
            "rating": 1,
            "comment_pt": "",
            "context_snippet": "Bom controlo de Mid",
        },
    )
    assert r0.status_code == 200
    with get_db() as conn:
        assert build_prompt_tuning_block(conn, "XGundiX", "mirage") == ""

    # 2. Explicit essential rule is injected and exported
    r1 = client.post(
        "/api/coaching/feedback",
        json={
            "match_id": 1,
            "player_name": "XGundiX",
            "map_slug": "mirage",
            "target_type": "simulation",
            "rating": -1,
            "comment_pt": "Não sugerir smoke em ECO",
            "context_snippet": "Smoke Window em ECO",
        },
    )
    assert r1.status_code == 200
    fid = r1.json()["id"]

    with get_db() as conn:
        block = build_prompt_tuning_block(conn, "XGundiX", "mirage")
        assert "[EVITAR] Não sugerir smoke em ECO" in block

    listed = client.get("/api/coaching/feedback", params={"player_name": "XGundiX"})
    assert listed.status_code == 200
    assert len(listed.json()) == 2

    exp = client.get("/api/coaching/feedback/export", params={"player_name": "XGundiX"})
    assert exp.status_code == 200
    assert "Bom controlo de Mid" in exp.text

    d = client.delete(f"/api/coaching/feedback/{fid}")
    assert d.status_code == 200
    assert d.json()["deleted"] is True


def test_radar_collision_blocks_flash_through_solids() -> None:
    from app.tactical.radar_collision import is_line_clear_of_solids

    # Open Mid corridor on Mirage -> allowed
    assert is_line_clear_of_solids("mirage", 50.0, 50.0, 44.0, 42.0) is True
    # Across solid buildings/walls from A Main to B Apps -> blocked
    assert is_line_clear_of_solids("mirage", 60.0, 75.0, 30.0, 20.0) is False


def test_pro_position_anchors_strict_map_and_side(client: TestClient) -> None:
    from app.analytics.pro_positions import find_best_pro_position
    from app.db import get_db

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO pro_position_anchors (map_slug, side, time_bucket, callout, radar_x, radar_y, yaw, survival_rate_pct, sample_count)
            VALUES
              ('mirage', 'TR', 12, 'Mid Boxes', 48.0, 46.0, 120.0, 82.0, 15),
              ('mirage', 'CT', 12, 'Window', 40.0, 44.0, 0.0, 78.0, 12),
              ('inferno', 'TR', 12, 'Banana', 49.0, 47.0, 90.0, 80.0, 20)
            """
        )
        # Must match mirage + TR only (not inferno, not CT)
        hit = find_best_pro_position(conn, "mirage", "TR", 13.0, (51.0, 50.0), callout="Mid")
        assert hit is not None
        assert hit["callout"] == "Mid Boxes"

        miss_wrong_side = find_best_pro_position(conn, "mirage", "CT", 13.0, (51.0, 50.0), callout="Mid")
        # Window (40,44) vs (51,50) is ~12.5% dist; verify it does NOT return Mid Boxes (TR)
        assert miss_wrong_side is None or miss_wrong_side["callout"] != "Mid Boxes"

        miss_wrong_map = find_best_pro_position(conn, "dust2", "TR", 13.0, (51.0, 50.0))
        assert miss_wrong_map is None


def test_duel_focus_endpoint_with_multiple_enemies_and_trade_tip(client: TestClient) -> None:
    from app.analytics.normalizer import NormalizedDemo, NormalizedPlayer, NormalizedRound
    from app.analytics.persistence import persist_normalized_demo
    from app.analytics.round_replay import persist_round_frames
    from app.db import get_db

    demo = NormalizedDemo(
        match_id="duel-focus-test",
        map_slug="mirage",
        demo_path="duel_focus.dem",
        players=[
            NormalizedPlayer(steamid="s1", name="XGundiX", team="TR"),
            NormalizedPlayer(steamid="s2", name="Enemy1", team="CT"),
            NormalizedPlayer(steamid="s3", name="Enemy2", team="CT"),
        ],
        rounds=[NormalizedRound(round_num=1, winner_side="CT")],
    )
    with get_db() as conn:
        mid = persist_normalized_demo(conn, demo, source="demo_upload", analyzed_player="XGundiX")
        persist_round_frames(
            conn,
            mid,
            [
                (1, 4.0, "XGundiX", "TR", 60.0, 55.0, 0.0, 1),
                (1, 8.0, "XGundiX", "TR", 52.0, 50.0, 0.0, 1),
                (1, 4.0, "Enemy1", "CT", 44.0, 44.0, 0.0, 1),
                (1, 8.0, "Enemy1", "CT", 48.0, 48.0, 0.0, 1),
                (1, 6.0, "Enemy2", "CT", 42.0, 52.0, 0.0, 1),
                (1, 9.0, "Enemy2", "CT", 46.0, 51.0, 0.0, 1),
            ],
        )
        cur = conn.execute(
            """
            INSERT INTO demo_events_xy (match_id, round_num, tick, event_type, player_name, side, weapon, callout, radar_x, radar_y)
            VALUES (?, 1, 512, 'DEATH', 'XGundiX', 'TR', 'ak47', 'Mid', 52.0, 50.0)
            """,
            (mid,),
        )
        ev_id = int(cur.lastrowid)

    res = client.get(f"/api/analytics/matches/{mid}/duel-focus", params={"event_id": ev_id, "window_sec": 8})
    assert res.status_code == 200
    data = res.json()
    assert data["verdict_status"] == "ARRISCADO"
    assert "2 inimigos" in data["verdict_pt"]
    assert data["trade_tip_pt"]
    roles = [t["role"] for t in data["tracks"]]
    assert "YOU" in roles
    assert roles.count("ENEMY") == 2
