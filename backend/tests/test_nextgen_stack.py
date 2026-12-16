from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import create_app
from app.seed import seed_database


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    test_db = tmp_path / "test_nextgen.db"
    monkeypatch.setattr(settings, "database_path", str(test_db))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(test_db)
    app = create_app()
    with TestClient(app) as tc:
        yield tc


def test_health_fast_vs_deep(client: TestClient) -> None:
    fast = client.get("/api/health")
    assert fast.status_code == 200
    body_fast = fast.json()
    assert body_fast["status"] == "ok"
    assert body_fast["db"]["mode"] == "fast"
    assert body_fast["db"]["schema_version"] >= 20

    deep = client.get("/api/health", params={"deep": "true"})
    assert deep.status_code == 200
    body_deep = deep.json()
    assert body_deep["status"] == "ok"
    assert body_deep["db"]["integrity_check"] == "ok"
