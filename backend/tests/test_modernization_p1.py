import asyncio
import json
from pathlib import Path
import pytest

from app.analytics.pro_positions import aggregate_pro_positions_from_demo
from app.config import settings
from app.db import connect, get_db
from app.seed import seed_database
from app.services import ai_provider


def test_sqlite_connection_pragmas(tmp_path: Path) -> None:
    db_file = tmp_path / "pragma_test.db"
    conn = connect(db_file)
    try:
        busy = conn.execute("PRAGMA busy_timeout;").fetchone()[0]
        sync_mode = conn.execute("PRAGMA synchronous;").fetchone()[0]
        journal = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert int(busy) >= 5000
        assert int(sync_mode) == 1  # NORMAL
        assert str(journal).lower() == "wal"
    finally:
        conn.close()


def test_pro_positions_unpacks_9_tuple_frames(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    test_db = tmp_path / "test_pro_pos.db"
    monkeypatch.setattr(settings, "database_path", str(test_db))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(test_db)

    fake_frames = [
        (1, 3.0, "Pro1", "CT", 45.0, 55.0, 90.0, 1, -100.0),
        (1, 3.0, "Pro2", "TR", 50.0, 45.0, -90.0, 1, -120.0),
    ]
    monkeypatch.setattr(
        "app.analytics.pro_positions.extract_round_frames_from_demo",
        lambda demo_file, map_slug, parser=None: fake_frames,
    )

    with get_db() as conn:
        updated = aggregate_pro_positions_from_demo(conn, tmp_path / "fake.dem", "mirage")
        assert updated >= 2


def test_gemini_structured_output_and_vision_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[dict] = []

    class _FakeResp:
        def __init__(self, payload: dict) -> None:
            self._payload = payload

        def json(self) -> dict:
            return self._payload

    async def fake_post(url: str, *, headers: dict, json_payload: dict):
        captured.append({"url": url, "json": json_payload})
        return _FakeResp(
            {"candidates": [{"content": {"parts": [{"text": json.dumps({"ok": True})}]}}]}
        )

    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "fake-key")
    monkeypatch.setattr(ai_provider, "_post_with_retry", fake_post)

    schema = {"type": "OBJECT", "properties": {"ok": {"type": "BOOLEAN"}}}
    res = asyncio.run(
        ai_provider._call_llm_json(
            "sys", "user", max_tokens=3200, response_schema=schema
        )
    )
    assert res == {"ok": True}
    gen_cfg = captured[0]["json"]["generationConfig"]
    assert gen_cfg["maxOutputTokens"] == 3200
    assert gen_cfg["responseSchema"] == schema

    vis_res = asyncio.run(
        ai_provider.catalog_screenshot_with_vision(b"\x89PNG\r\n\x1a\n", mime_type="image/png")
    )
    assert vis_res["status"] == "ok"
    parts = captured[1]["json"]["contents"][0]["parts"]
    assert parts[1]["inlineData"]["mimeType"] == "image/png"
    assert isinstance(parts[1]["inlineData"]["data"], str)
