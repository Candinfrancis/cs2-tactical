import io
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import get_db
from app.main import create_app
from app.seed import seed_database
from app.services.jobs import cleanup_stale_jobs


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    test_db = tmp_path / "test_reliability.db"
    monkeypatch.setattr(settings, "database_path", str(test_db))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(test_db)
    app = create_app()
    with TestClient(app) as tc:
        yield tc


def test_upload_rejects_invalid_extension_and_empty_file(client: TestClient) -> None:
    bad_ext = client.post(
        "/api/intel/demos/upload",
        files={"file": ("evil.exe", io.BytesIO(b"MZ"), "application/octet-stream")},
        data={"mode": "player_profile"},
    )
    assert bad_ext.status_code == 400

    empty_dem = client.post(
        "/api/intel/demos/upload",
        files={"file": ("empty.dem", io.BytesIO(b""), "application/octet-stream")},
        data={"mode": "player_profile"},
    )
    assert empty_dem.status_code == 400


def test_cleanup_stale_jobs_marks_running_as_failed(client: TestClient) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO background_jobs (id, job_type, status, payload) VALUES ('stale_1', 'demo_parse', 'RUNNING', '{}')"
        )
    cleaned = cleanup_stale_jobs()
    assert cleaned >= 1
    with get_db() as conn:
        row = conn.execute("SELECT status, error FROM background_jobs WHERE id = 'stale_1'").fetchone()
    assert row["status"] == "FAILED"
    assert "reiniciado" in row["error"]


def test_chat_stream_endpoint_returns_sse_chunks(client: TestClient) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO matches (id, match_id_external, map_slug, demo_type, total_rounds) VALUES (980, 'sse_m', 'mirage', 'mine', 20)"
        )
        conn.execute(
            "INSERT INTO match_players (match_id, steamid, player_name, team, kills, deaths, adr, hs_pct, kd_ratio) VALUES (980, 's1', 'Tester', 'CT', 18, 14, 82.0, 50.0, 1.29)"
        )

    res = client.post(
        "/api/coaching/matches/980/chat/stream",
        json={"question": "Quais foram os meus maiores erros?", "player_name": "Tester"},
    )
    assert res.status_code == 200
    assert "text/event-stream" in res.headers.get("content-type", "")
    assert '"delta":' in res.text
    assert '"done": true' in res.text
