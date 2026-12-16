import sqlite3
from typing import Any

from app.analytics.comparison import compare_match_to_pro
from app.analytics.pro_positions import get_pro_positions_summary
from app.analytics.round_economy import get_round_economy_context
from app.analytics.trends import build_longitudinal_memory_block


def build_match_ai_dossier(
    conn: sqlite3.Connection,
    match_id: int,
    player_name: str | None = None,
) -> dict[str, Any] | None:
    """Builds a compact, token-efficient JSON dossier combining Tu vs Pro deltas and round-by-round mistakes."""
    comp = compare_match_to_pro(conn, match_id, player_name=player_name)
    if not comp:
        return None

    p = comp["player_metrics"]
    pro = comp["pro_metrics"]
    d = comp["deltas"]

    vs_pro_deltas = {
        "adr": {"you": p["adr"], "pro": pro["avg_adr"], "delta": d["adr"]},
        "kd": {"you": p["kd"], "pro": pro["avg_kd"], "delta": d["kd"]},
        "hs_pct": {"you": p["hs_pct"], "pro": pro["avg_hs_pct"], "delta": d["hs_pct"]},
        "opening_success_pct": {
            "you": p["opening_success_pct"],
            "pro": pro["avg_opening_success_pct"],
            "delta": d["opening_success_pct"],
        },
        "trade_pct": {"you": p["trade_pct"], "pro": pro["avg_trade_pct"], "delta": d["trade_pct"]},
        "util_per_round": {
            "you": p["util_per_round"],
            "pro": pro["avg_util_per_round"],
            "delta": d["util_per_round"],
        },
        "flash_assists": {
            "you": p["flash_assists"],
            "pro": pro["avg_flash_assists"],
            "delta": d["flash_assists"],
        },
    }

    mistake_rows = conn.execute(
        """
        SELECT round_num, side, mistake_type, severity, callout, description_pt
        FROM demo_mistakes
        WHERE match_id = ?
        ORDER BY
            CASE severity WHEN 'HIGH' THEN 1 WHEN 'MEDIUM' THEN 2 ELSE 3 END,
            round_num ASC
        LIMIT 15
        """,
        (match_id,),
    ).fetchall()
    mistakes_by_round = [
        {
            "round": int(r["round_num"]),
            "side": r["side"],
            "type": r["mistake_type"],
            "severity": r["severity"],
            "callout": r["callout"],
            "description_pt": r["description_pt"],
        }
        for r in mistake_rows
    ]

    hotspot_rows = conn.execute(
        """
        SELECT callout, COUNT(*) AS deaths
        FROM demo_events_xy
        WHERE match_id = ? AND event_type = 'DEATH' AND callout != ''
        GROUP BY callout
        ORDER BY deaths DESC
        LIMIT 3
        """,
        (match_id,),
    ).fetchall()
    hotspot_deaths = [
        {"callout": r["callout"], "deaths": int(r["deaths"])} for r in hotspot_rows
    ]

    round_rows = conn.execute(
        """
        SELECT round_num, winner_side, reason, bomb_planted, bomb_defused, opening_killer, opening_victim
        FROM match_rounds
        WHERE match_id = ?
        ORDER BY round_num ASC
        LIMIT 30
        """,
        (match_id,),
    ).fetchall()
    round_summary = [
        {
            "round": int(r["round_num"]),
            "winner": r["winner_side"],
            "bomb_planted": bool(r["bomb_planted"]),
            "opening": f"{r['opening_killer']}->{r['opening_victim']}"
            if r["opening_killer"] or r["opening_victim"]
            else "",
        }
        for r in round_rows
    ]

    economy_ctx = get_round_economy_context(conn, match_id, comp["player_name"])
    longitudinal = build_longitudinal_memory_block(conn, comp["player_name"], comp["map_slug"])

    # Split player's Kills / Deaths / HS% by side (CT vs TR)
    side_rows = conn.execute(
        """
        SELECT side, event_type, COUNT(*) AS cnt, SUM(COALESCE(is_headshot, 0)) AS hs_cnt
        FROM demo_events_xy
        WHERE match_id = ? AND LOWER(player_name) = LOWER(?) AND event_type IN ('KILL', 'DEATH')
        GROUP BY side, event_type
        """,
        (match_id, comp["player_name"]),
    ).fetchall()
    side_split: dict[str, dict[str, Any]] = {}
    for s in ("CT", "TR"):
        k_row = next((r for r in side_rows if str(r["side"]).upper() == s and r["event_type"] == "KILL"), None)
        d_row = next((r for r in side_rows if str(r["side"]).upper() == s and r["event_type"] == "DEATH"), None)
        sk = int(k_row["cnt"]) if k_row else 0
        sd = int(d_row["cnt"]) if d_row else 0
        shs = int(k_row["hs_cnt"] or 0) if k_row else 0
        if sk > 0 or sd > 0:
            side_split[s] = {
                "kills": sk,
                "deaths": sd,
                "kd": round(sk / max(1, sd), 2),
                "hs_pct": round((shs / max(1, sk)) * 100.0, 1) if sk > 0 else 0.0,
            }

    # Deaths grouped by economy tier
    econ_death_rows = conn.execute(
        """
        SELECT COALESCE(rpe.budget_tier, 'UNKNOWN') AS tier, COUNT(*) AS deaths
        FROM demo_events_xy e
        LEFT JOIN round_player_economy rpe
            ON rpe.match_id = e.match_id
           AND rpe.round_num = e.round_num
           AND LOWER(rpe.player_name) = LOWER(e.player_name)
        WHERE e.match_id = ? AND LOWER(e.player_name) = LOWER(?) AND e.event_type = 'DEATH'
        GROUP BY tier
        """,
        (match_id, comp["player_name"]),
    ).fetchall()
    deaths_by_economy = {str(r["tier"]): int(r["deaths"]) for r in econ_death_rows if str(r["tier"]) != "UNKNOWN"}

    return {
        "match": {
            "match_id": match_id,
            "map_slug": comp["map_slug"],
            "result": comp["result"],
            "score": comp["score"],
            "total_rounds": comp["total_rounds"],
            "player_name": comp["player_name"],
            "overall_gap_score": comp["overall_gap_score"],
            "pro_sample_demos": pro["sample_demos"],
        },
        "vs_pro_deltas": vs_pro_deltas,
        "aim_and_spray": {
            "shots_fired": p.get("shots_fired", 0),
            "shots_hit": p.get("shots_hit", 0),
            "missed_shots": p.get("missed_shots", 0),
            "accuracy_pct": p.get("accuracy_pct", 0.0),
            "spray_shots": p.get("spray_shots", 0),
            "spray_accuracy_pct": p.get("spray_accuracy_pct", 0.0),
            "avg_ttd_ms": p.get("avg_ttd_ms", 0.0),
            "avg_crosshair_error_deg": p.get("avg_crosshair_error_deg", 0.0),
            "counter_strafe_pct": p.get("counter_strafe_pct", 0.0),
            "moving_shots_pct": p.get("moving_shots_pct", 0.0),
            "avg_teammate_spacing_units": p.get("avg_teammate_spacing_units", 0.0),
            "isolated_peeks_count": p.get("isolated_peeks_count", 0),
        },
        "pillars": comp["pillars"],
        "mistake_counts": comp["mistake_counts"],
        "mistakes_by_round": mistakes_by_round,
        "hotspot_deaths": hotspot_deaths,
        "rounds": round_summary,
        "round_economy": economy_ctx.get("rounds", [])[:24],
        "pro_economy_patterns": economy_ctx.get("pro_patterns", [])[:8],
        "pro_positions_summary": get_pro_positions_summary(conn, comp["map_slug"]),
        "side_split": side_split,
        "deaths_by_economy": deaths_by_economy,
        "longitudinal_highlights": longitudinal.get("highlights_pt", []),
    }
