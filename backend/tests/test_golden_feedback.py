import json
from pathlib import Path
import pytest

from app.coaching.feedback_tuning import (
    build_prompt_tuning_block,
    export_negative_golden_cases,
    save_coaching_feedback,
)
from app.coaching.utility_planner import _load_feedback_suppressions, plan_tactical_utilities
from app.config import settings
from app.db import get_db
from app.seed import seed_database

GOLDEN_PATH = Path(__file__).resolve().parent / "golden_feedback_cases.json"


@pytest.fixture()
def db_conn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    test_db = tmp_path / "test_golden.db"
    monkeypatch.setattr(settings, "database_path", str(test_db))
    monkeypatch.setattr(settings, "app_env", "test")
    seed_database(test_db)
    with get_db() as conn:
        yield conn


def test_golden_negative_feedback_rules_never_regress(db_conn) -> None:
    cases = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    db_conn.execute(
        "INSERT INTO matches (id, match_id_external, map_slug, demo_type) VALUES (701, 'g_m', 'mirage', 'mine')"
    )
    db_conn.execute(
        """
        INSERT INTO pro_real_utilities (map_slug, side, utility_type, from_x, from_y, to_x, to_y, callout_from, callout_to, usage_count)
        VALUES ('mirage', 'TR', 'FLASH', 30.0, 70.0, 40.0, 62.0, 'T Spawn', 'Mid', 5)
        """
    )

    for case in cases:
        save_coaching_feedback(
            db_conn,
            match_id=701,
            player_name=case["player_name"],
            map_slug=case["map_slug"],
            target_type=case["target_type"],
            target_ref=case["target_ref"],
            rating=-1,
            comment_pt=case["comment_pt"],
            context_snippet="context",
        )

        if case["target_type"] == "simulation":
            round_num = int(case["target_ref"].lstrip("R") or 1)
            suppressed = _load_feedback_suppressions(
                db_conn,
                match_id=701,
                round_num=round_num,
                player_name=case["player_name"],
                map_slug=case["map_slug"],
            )
            for utype in case["expected_suppressed"]:
                assert utype in suppressed

            if case["map_slug"] == "mirage":
                res = plan_tactical_utilities(
                    db_conn,
                    match_id=701,
                    round_num=round_num,
                    map_slug="mirage",
                    you_side="TR",
                    player_name=case["player_name"],
                    callout="Mid",
                    improvement_text="Usa flash no Mid",
                    budget_tier="FULL_BUY",
                    players=[
                        {"id": "you", "role": "YOU", "label": "Tester", "keyframes": [{"t": 1.0, "x": 30.0, "y": 70.0}]},
                        {"id": "e1", "role": "ENEMY", "label": "Enemy", "keyframes": [{"t": 2.5, "x": 45.0, "y": 58.0}]},
                    ],
                    duration_sec=10.0,
                )
                assert all(u["type"] not in case["expected_suppressed"] for u in res["utilities"])

        elif case["target_type"] == "match_review":
            block = build_prompt_tuning_block(
                db_conn, player_name=case["player_name"], map_slug=case["map_slug"]
            )
            assert case["expected_prompt_substring"] in block

    exported = export_negative_golden_cases(db_conn, player_name="Tester")
    assert len(exported) == len(cases)
