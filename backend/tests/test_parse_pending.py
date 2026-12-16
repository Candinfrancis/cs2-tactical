from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import get_db
from app.main import create_app
from app.routers import intel as intel_router
from app.seed import seed_database


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    test_db = tmp_path / "test_parse_pending.db"
    monkeypatch.setattr(settings, "database_path", str(test_db))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(test_db)
    app = create_app()
    with TestClient(app) as tc:
        yield tc


def test_list_demos_marks_parsed_and_pending(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_demos = [
        {"filename": "already_done.dem.zst", "demo_type": "mine", "size_mb": 42.0, "path": "data/demos/already_done.dem.zst"},
        {"filename": "pending_mine.dem", "demo_type": "mine", "size_mb": 85.0, "path": "data/demos/pending_mine.dem"},
        {"filename": "pro_pending.dem.gz", "demo_type": "pro", "size_mb": 50.0, "path": "data/demos/pro/pro_pending.dem.gz"},
    ]
    monkeypatch.setattr(intel_router, "list_local_demos", lambda: [dict(d) for d in fake_demos])

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO matches (id, match_id_external, map_slug, demo_type, demo_path, total_rounds)
            VALUES (901, 'ext_901', 'mirage', 'mine', 'C:\\data\\demos\\already_done.dem', 24)
            """
        )

    res = client.get("/api/intel/demos")
    assert res.status_code == 200
    items = {item["filename"]: item for item in res.json()}
    assert items["already_done.dem.zst"]["is_parsed"] is True
    assert items["pending_mine.dem"]["is_parsed"] is False
    assert items["pro_pending.dem.gz"]["is_parsed"] is False


def test_parse_pending_queues_only_unparsed_in_scope_and_dedups_active_jobs(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_demos = [
        {"filename": "already_done.dem", "demo_type": "mine", "size_mb": 80.0, "path": "data/demos/already_done.dem"},
        {"filename": "pending_mine.dem", "demo_type": "mine", "size_mb": 85.0, "path": "data/demos/pending_mine.dem"},
        {"filename": "pro_pending.dem.zst", "demo_type": "pro", "size_mb": 40.0, "path": "data/demos/pro/pro_pending.dem.zst"},
    ]
    monkeypatch.setattr(intel_router, "list_local_demos", lambda: [dict(d) for d in fake_demos])

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO matches (id, match_id_external, map_slug, demo_type, demo_path, total_rounds)
            VALUES (902, 'ext_902', 'inferno', 'mine', 'data/demos/already_done.dem', 22)
            """
        )

    queued_calls: list[dict[str, object]] = []

    def _fake_enqueue(job_type: str, payload: dict[str, object], fn: object) -> dict[str, object]:
        job_id = f"job_{len(queued_calls) + 1}"
        queued_calls.append({"id": job_id, "job_type": job_type, "payload": payload})
        with get_db() as conn:
            conn.execute(
                "INSERT INTO background_jobs (id, job_type, status, payload) VALUES (?, ?, 'PENDING', ?)",
                (job_id, job_type, f'{{"filename": "{payload["filename"]}"}}'),
            )
        return {"id": job_id, "job_type": job_type, "status": "PENDING", "payload": payload}

    monkeypatch.setattr(intel_router, "enqueue_background_job", _fake_enqueue)

    # 1. Queue only scope=mine
    res_mine = client.post("/api/intel/demos/parse-pending?scope=mine&player_name=GFran")
    assert res_mine.status_code == 202
    data_mine = res_mine.json()
    assert data_mine["queued_count"] == 1
    assert data_mine["skipped_count"] == 1
    assert data_mine["queued_files"] == ["pending_mine.dem"]
    assert queued_calls[0]["payload"]["mode"] == "player_profile"
    assert queued_calls[0]["payload"]["player_name"] == "GFran"

    # 2. Calling again while job is PENDING should skip it
    res_dup = client.post("/api/intel/demos/parse-pending?scope=mine")
    assert res_dup.status_code == 202
    assert res_dup.json()["queued_count"] == 0
    assert res_dup.json()["skipped_count"] == 2

    # 3. Queue scope=pro
    res_pro = client.post("/api/intel/demos/parse-pending?scope=pro")
    assert res_pro.status_code == 202
    data_pro = res_pro.json()
    assert data_pro["queued_count"] == 1
    assert data_pro["queued_files"] == ["pro_pending.dem.zst"]
    assert queued_calls[1]["payload"]["mode"] == "pro_benchmark"
