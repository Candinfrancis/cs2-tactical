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
        "longitudinal_highlights": longitudinal.get("highlights_pt", []),
    }
