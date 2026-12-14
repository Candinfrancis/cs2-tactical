from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from app.config import settings
from app.main import create_app
from app.seed import seed_database


def test_phases_2_to_5_integration_and_regression(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "full_integration.db"
    monkeypatch.setattr(settings, "database_path", str(db_path))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(db_path)

    app = create_app()
    with TestClient(app) as client:
        # Phase 1 Dashboard
        assert client.get("/api/analytics/dashboard").status_code == 200

        # Phase 2 Tactical Engine
        assert client.get("/api/tactical/radar/mirage").status_code == 200
        assert client.post("/api/tactical/heatmaps/mirage", json={"points": [{"x": 0, "y": 0}]}).status_code == 200
        assert client.get("/api/tactical/setups").status_code == 200
        assert client.post("/api/tactical/setups", json={"map_slug": "mirage", "side": "TR", "name": "B Split"}).status_code == 200
        assert client.get("/api/tactical/combos/mirage").status_code == 200
        assert client.get("/api/tactical/routes/mirage").status_code == 200
        assert client.post("/api/tactical/economy/team", json={"balances": [4500] * 5, "side": "TR"}).status_code == 200
        assert client.get("/api/tactical/economy/future").status_code == 200
        assert client.get("/api/tactical/economy/buy").status_code == 200
        assert client.get("/api/tactical/match-center").status_code == 200

        # Phase 3 FACEIT Intelligence
        assert client.get("/api/faceit/player/XGundiX").status_code == 200
        assert client.post("/api/faceit/progress", json={"elo_history": [1400, 1450]}).status_code == 200
        assert client.post("/api/faceit/opponent", json={"players": [{"name": "E1", "elo": 1800, "kd": 1.2}]}).status_code == 200
        assert client.post("/api/faceit/veto", json={"our_winrates": {"mirage": 65}, "enemy_winrates": {"mirage": 40}}).status_code == 200
        assert client.get("/api/faceit/benchmarks").status_code == 200

        # Phase 4 AI Coaching
        assert client.get("/api/coaching/context").status_code == 200
        assert client.get("/api/coaching/tactical").status_code == 200
        assert client.get("/api/coaching/aim").status_code == 200
        assert client.get("/api/coaching/economy").status_code == 200
        assert client.get("/api/coaching/team").status_code == 200
        assert client.post("/api/coaching/compare", json={"demo_a": {"kd": 1.0}, "demo_b": {"kd": 1.3}}).status_code == 200
        assert client.get("/api/coaching/training-plan").status_code == 200
        assert client.post("/api/coaching/chat", json={"question": "What is my ADR?"}).status_code == 200

        # Health & Release check
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
