import json
from pathlib import Path
import pytest

from app.analytics.round_replay import (
    compact_legacy_round_frames,
    get_round_replay_data,
    load_round_frames,
    persist_round_frames,
)
from app.analytics.team_spacing import compute_and_persist_team_spacing
from app.coaching.dossier import build_match_ai_dossier
from app.coaching.feedback_tuning import (
    build_few_shot_examples_block,
    export_feedback_jsonl,
    save_coaching_feedback,
)
from app.config import settings
from app.db import get_db
from app.seed import seed_database
from app.services.demo_storage import apply_storage_policy, compress_demo_to_zst


@pytest.fixture()
def db_conn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    test_db = tmp_path / "test_storage_ai.db"
    monkeypatch.setattr(settings, "database_path", str(test_db))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(test_db)
    with get_db() as conn:
        yield conn


def test_storage_policy_pro_auto_db_only_and_zstd(tmp_path: Path) -> None:
    pro_dem = tmp_path / "pro_match.dem"
    pro_dem.write_bytes(b"CS2DEMO" * 5000)
    res_pro = apply_storage_policy(pro_dem, is_pro=True)
    assert res_pro["policy"] == "db_only"
    assert not pro_dem.exists()

    mine_dem = tmp_path / "mine_match.dem"
    mine_dem.write_bytes(b"CS2DEMO" * 5000)
    zst_path = compress_demo_to_zst(mine_dem, level=12, delete_source=True)
    assert zst_path.exists()
    assert not mine_dem.exists()
    assert zst_path.stat().st_size < 35000


def test_round_replay_blobs_and_legacy_compaction(db_conn) -> None:
    db_conn.execute(
        "INSERT INTO matches (id, match_id_external, map_slug, demo_type) VALUES (950, 'blob_m', 'mirage', 'mine')"
    )
    frames = [
        (1, 0.5, "Tester", "CT", 40.0, 40.0, 90.0, 1, -100.0),
        (1, 1.5, "Ally", "CT", 42.0, 42.0, 90.0, 1, -100.0),
        (1, 1.5, "Tester", "CT", 41.0, 41.0, 85.0, 1, -100.0),
    ]
    count = persist_round_frames(db_conn, 950, frames)
    assert count == 3

    # Legacy table must stay empty; compressed blob must exist
    legacy_cnt = db_conn.execute(
        "SELECT COUNT(*) FROM round_player_frames WHERE match_id = 950"
    ).fetchone()[0]
    blob_cnt = db_conn.execute(
        "SELECT COUNT(*) FROM round_replay_blobs WHERE match_id = 950"
    ).fetchone()[0]
    assert legacy_cnt == 0
    assert blob_cnt == 1

    loaded = load_round_frames(db_conn, 950, round_num=1)
    assert len(loaded) == 3
    replay = get_round_replay_data(db_conn, 950, 1)
    assert replay is not None
    assert len(replay["frames"]) == 2

    # Team spacing must work seamlessly from blobs
    db_conn.execute(
        """
        INSERT INTO demo_events_xy (match_id, round_num, tick, event_type, player_name, side, weapon, callout, radar_x, radar_y)
        VALUES (950, 1, 1000, 'DEATH', 'Tester', 'CT', 'AK-47', 'Mid', 41.0, 41.0)
        """
    )
    assert compute_and_persist_team_spacing(db_conn, 950) == 1

    # Legacy compaction: insert into round_player_frames for match 951 and compact
    db_conn.execute(
        "INSERT INTO matches (id, match_id_external, map_slug, demo_type) VALUES (951, 'legacy_m', 'mirage', 'mine')"
    )
    db_conn.execute(
        """
        INSERT INTO round_player_frames (match_id, round_num, t_sec, player_name, side, radar_x, radar_y, yaw, is_alive)
        VALUES (951, 1, 2.0, 'Tester', 'CT', 50.0, 50.0, 0.0, 1)
        """
    )
    comp = compact_legacy_round_frames(db_conn)
    assert comp["compacted_rows"] == 1
    assert db_conn.execute("SELECT COUNT(*) FROM round_player_frames WHERE match_id = 951").fetchone()[0] == 0
    assert len(load_round_frames(db_conn, 951, round_num=1)) == 1


def test_dossier_side_split_few_shot_and_sft_jsonl(db_conn) -> None:
    db_conn.execute(
        """
        INSERT INTO matches (id, match_id_external, map_slug, result, score_us, score_them, total_rounds, demo_type, analyzed_player)
        VALUES (960, 'sft_m', 'mirage', 'WIN', 13, 9, 22, 'mine', 'Tester')
        """
    )
    db_conn.execute(
        """
        INSERT INTO match_players (match_id, steamid, player_name, team, kills, deaths, adr, hs_pct, kd_ratio)
        VALUES (960, 's1', 'Tester', 'CT', 22, 14, 92.0, 54.5, 1.57)
        """
    )
    db_conn.execute(
        """
        INSERT INTO round_player_economy (match_id, round_num, player_name, side, primary_weapon, budget_tier)
        VALUES (960, 1, 'Tester', 'CT', 'M4A1-S', 'FULL_BUY')
        """
    )
    db_conn.execute(
        """
        INSERT INTO demo_events_xy (match_id, round_num, tick, event_type, player_name, side, weapon, callout, radar_x, radar_y, is_headshot)
        VALUES
          (960, 1, 1000, 'KILL', 'Tester', 'CT', 'M4A1-S', 'A Site', 50.0, 50.0, 1),
          (960, 1, 1200, 'DEATH', 'Tester', 'CT', 'AK-47', 'A Site', 51.0, 51.0, 0),
          (960, 14, 2000, 'KILL', 'Tester', 'TR', 'AK-47', 'Mid', 45.0, 45.0, 0)
        """
    )
    dossier = build_match_ai_dossier(db_conn, 960, player_name="Tester")
    assert dossier is not None
    assert dossier["side_split"]["CT"]["kills"] == 1
    assert dossier["side_split"]["CT"]["hs_pct"] == 100.0
    assert dossier["side_split"]["TR"]["kills"] == 1
    assert dossier["deaths_by_economy"]["FULL_BUY"] == 1

    approved_payload = json.dumps({"summary_pt": "Bom domínio de CT no A Site."}, ensure_ascii=False)
    db_conn.execute(
        """
        INSERT INTO match_ai_analyses (match_id, player_name, source, payload_json)
        VALUES (960, 'Tester', 'llm', ?)
        """,
        (approved_payload,),
    )
    save_coaching_feedback(
        db_conn,
        match_id=960,
        player_name="Tester",
        map_slug="mirage",
        target_type="match_review",
        rating=1,
        comment_pt="Excelente leitura CT",
        context_snippet="Bom domínio de CT no A Site.",
    )

    few_shot = build_few_shot_examples_block(db_conn, player_name="Tester", map_slug="mirage")
    assert "EXEMPLOS APROVADOS" in few_shot
    assert "Bom domínio de CT no A Site." in few_shot

    jsonl = export_feedback_jsonl(db_conn, player_name="Tester")
    record = json.loads(jsonl.strip().splitlines()[0])
    assert "DOSSIÊ:" in record["contents"][0]["parts"][0]["text"]
    assert '"side_split"' in record["contents"][0]["parts"][0]["text"]
    assert record["contents"][1]["parts"][0]["text"] == approved_payload
