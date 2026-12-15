import sqlite3
from typing import Any

from app.analytics.pro_benchmarks import list_pro_benchmarks


def _clamp_score(val: float) -> int:
    return int(max(0, min(100, round(val))))


def _ratio_score(player_val: float, pro_val: float, baseline: float = 75.0) -> float:
    if pro_val <= 0:
        return baseline
    return min(100.0, max(10.0, (player_val / pro_val) * baseline))


def compare_match_to_pro(
    conn: sqlite3.Connection,
    match_id: int,
    player_name: str | None = None,
) -> dict[str, Any] | None:
    """Compares a player's match performance against pro_benchmarks_v2 on the same map."""
    match_row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
    if not match_row:
        return None

    map_slug = str(match_row["map_slug"] or "mirage").lower()
    total_rounds = max(int(match_row["total_rounds"] or 0), 1)
    target_name = (player_name or match_row["analyzed_player"] or "").strip()

    player_row = None
    if target_name:
        player_row = conn.execute(
            """
            SELECT * FROM match_players
            WHERE match_id = ? AND LOWER(player_name) = LOWER(?)
            LIMIT 1
            """,
            (match_id, target_name),
        ).fetchone()
    if not player_row:
        player_row = conn.execute(
            """
            SELECT * FROM match_players
            WHERE match_id = ?
            ORDER BY kills DESC, adr DESC
            LIMIT 1
            """,
            (match_id,),
        ).fetchone()

    if player_row:
        row_dict = dict(player_row)
        resolved_player = str(row_dict["player_name"])
        kills = int(row_dict.get("kills") or 0)
        deaths = int(row_dict.get("deaths") or 0)
        assists = int(row_dict.get("assists") or 0)
        headshots = int(row_dict.get("headshots") or 0)
        adr = float(row_dict.get("adr") or 0.0)
        kd = float(row_dict.get("kd_ratio") or round(kills / max(deaths, 1), 2))
        hs_pct = float(row_dict.get("hs_pct") or 0.0)
        op_k = int(row_dict.get("opening_kills") or 0)
        op_d = int(row_dict.get("opening_deaths") or 0)
        opening_success_pct = round((op_k / max(op_k + op_d, 1)) * 100.0, 1) if (op_k + op_d) > 0 else 50.0
        flash_assists = int(row_dict.get("flash_assists") or 0)
        util_thrown = int(row_dict.get("utility_thrown") or 0)
        util_per_round = round(util_thrown / total_rounds, 2)
        trade_pct = round(min(100.0, ((assists + op_k) / max(deaths + kills, 1)) * 100.0), 1)
        shots_fired = int(row_dict.get("shots_fired") or 0)
        shots_hit = int(row_dict.get("shots_hit") or 0)
        missed_shots = int(row_dict.get("missed_shots") or 0)
        accuracy_pct = float(row_dict.get("accuracy_pct") or 0.0)
        spray_shots = int(row_dict.get("spray_shots") or 0)
        spray_accuracy_pct = float(row_dict.get("spray_accuracy_pct") or 0.0)
    else:
        resolved_player = target_name or "Player"
        kills = deaths = assists = headshots = op_k = op_d = flash_assists = util_thrown = 0
        shots_fired = shots_hit = missed_shots = spray_shots = 0
        adr = kd = hs_pct = util_per_round = accuracy_pct = spray_accuracy_pct = 0.0
        opening_success_pct = trade_pct = 0.0

    scoreboard_rows = conn.execute(
        """
        SELECT player_name, team, kills, deaths, assists, headshots, adr, hs_pct, kd_ratio,
               opening_kills, opening_deaths, flash_assists, utility_thrown,
               shots_fired, shots_hit, missed_shots, accuracy_pct, spray_shots, spray_accuracy_pct
        FROM match_players
        WHERE match_id = ?
        ORDER BY kills DESC, adr DESC
        """,
        (match_id,),
    ).fetchall()
    scoreboard = [dict(r) for r in scoreboard_rows]

    # Mistake penalties from demo_mistakes for the resolved player
    mistakes = conn.execute(
        """
        SELECT mistake_type, severity
        FROM demo_mistakes
        WHERE match_id = ?
          AND (LOWER(player_name) = LOWER(?) OR player_name = '')
        """,
        (match_id, resolved_player),
    ).fetchall()
    mistake_counts: dict[str, int] = {}
    for m in mistakes:
        mtype = str(m["mistake_type"] or "")
        mistake_counts[mtype] = mistake_counts.get(mtype, 0) + 1

    # Load pro benchmarks for this map (average CT & TR for overall map benchmark)
    benchmarks = list_pro_benchmarks(conn, map_slug=map_slug)
    if not benchmarks:
        benchmarks = list_pro_benchmarks(conn, map_slug="mirage")

    n_b = max(len(benchmarks), 1)
    pro_metrics = {
        "avg_adr": round(sum(float(b["avg_adr"]) for b in benchmarks) / n_b, 2),
        "avg_kd": round(sum(float(b["avg_kd"]) for b in benchmarks) / n_b, 2),
        "avg_hs_pct": round(sum(float(b["avg_hs_pct"]) for b in benchmarks) / n_b, 2),
        "avg_opening_success_pct": round(
            sum(float(b["avg_opening_success_pct"]) for b in benchmarks) / n_b, 2
        ),
        "avg_trade_pct": round(sum(float(b["avg_trade_pct"]) for b in benchmarks) / n_b, 2),
        "avg_util_per_round": round(
            sum(float(b["avg_util_per_round"]) for b in benchmarks) / n_b, 2
        ),
        "avg_flash_assists": round(
            sum(float(b["avg_flash_assists"]) for b in benchmarks) / n_b, 2
        ),
        "avg_ttd_ms": round(
            sum(float(b.get("avg_ttd_ms") or 265.0) for b in benchmarks) / n_b, 1
        ),
        "avg_crosshair_error_deg": round(
            sum(float(b.get("avg_crosshair_error_deg") or 6.5) for b in benchmarks) / n_b, 1
        ),
        "avg_counter_strafe_pct": round(
            sum(float(b.get("avg_counter_strafe_pct") or 86.0) for b in benchmarks) / n_b, 1
        ),
        "sample_demos": sum(int(b.get("sample_demos") or 0) for b in benchmarks),
    }

    from app.analytics.aim_mechanics import get_player_aim_mechanics

    aim_mech = get_player_aim_mechanics(conn, match_id, target_name)

    player_metrics = {
        "adr": round(adr, 2),
        "kd": round(kd, 2),
        "hs_pct": round(hs_pct, 2),
        "opening_success_pct": round(opening_success_pct, 2),
        "trade_pct": round(trade_pct, 2),
        "util_per_round": round(util_per_round, 2),
        "flash_assists": flash_assists,
        "kills": kills,
        "deaths": deaths,
        "assists": assists,
        "headshots": headshots,
        "opening_kills": op_k,
        "opening_deaths": op_d,
        "utility_thrown": util_thrown,
        "shots_fired": shots_fired,
        "shots_hit": shots_hit,
        "missed_shots": missed_shots,
        "accuracy_pct": round(accuracy_pct, 1),
        "spray_shots": spray_shots,
        "spray_accuracy_pct": round(spray_accuracy_pct, 1),
        "avg_ttd_ms": aim_mech["avg_ttd_ms"],
        "avg_crosshair_error_deg": aim_mech["avg_crosshair_error_deg"],
        "counter_strafe_pct": aim_mech["counter_strafe_pct"],
        "moving_shots_pct": aim_mech["moving_shots_pct"],
        "avg_teammate_spacing_units": aim_mech["avg_teammate_spacing_units"],
        "isolated_peeks_count": aim_mech["isolated_peeks_count"],
        "tradable_deaths_count": aim_mech["tradable_deaths_count"],
    }

    deltas = {
        "adr": round(adr - pro_metrics["avg_adr"], 2),
        "kd": round(kd - pro_metrics["avg_kd"], 2),
        "hs_pct": round(hs_pct - pro_metrics["avg_hs_pct"], 2),
        "opening_success_pct": round(
            opening_success_pct - pro_metrics["avg_opening_success_pct"], 2
        ),
        "trade_pct": round(trade_pct - pro_metrics["avg_trade_pct"], 2),
        "util_per_round": round(util_per_round - pro_metrics["avg_util_per_round"], 2),
        "flash_assists": round(flash_assists - pro_metrics["avg_flash_assists"], 2),
    }

    # 5 Pillar Scores (0-100)
    aim_score = _clamp_score(
        0.45 * _ratio_score(adr, pro_metrics["avg_adr"])
        + 0.35 * _ratio_score(kd, pro_metrics["avg_kd"])
        + 0.20 * _ratio_score(hs_pct, pro_metrics["avg_hs_pct"])
    )
    pos_penalty = min(
        25,
        mistake_counts.get("REPEATED_DEATH_ZONE", 0) * 4
        + mistake_counts.get("UNTRADED_OPENING_DEATH", 0) * 4,
    )
    positioning_score = _clamp_score(
        _ratio_score(opening_success_pct, pro_metrics["avg_opening_success_pct"]) - pos_penalty
    )
    util_penalty = min(
        25,
        mistake_counts.get("WASTED_UTILITY", 0) * 5
        + mistake_counts.get("TEAM_FLASH", 0) * 5,
    )
    utility_score = _clamp_score(
        0.65 * _ratio_score(util_per_round, pro_metrics["avg_util_per_round"])
        + 0.35 * _ratio_score(float(flash_assists), pro_metrics["avg_flash_assists"])
        - util_penalty
    )
    trades_score = _clamp_score(
        0.65 * _ratio_score(trade_pct, pro_metrics["avg_trade_pct"])
        + 0.35 * _ratio_score(adr, pro_metrics["avg_adr"])
    )
    clutch_penalty = min(25, mistake_counts.get("MAN_ADVANTAGE_LOST", 0) * 5)
    clutches_score = _clamp_score(
        0.5 * _ratio_score(kd, pro_metrics["avg_kd"], baseline=80.0)
        + 40.0
        - clutch_penalty
    )

    pillars = [
        {"pillar": "Aim", "score": aim_score, "pro_target": 75},
        {"pillar": "Posicionamento", "score": positioning_score, "pro_target": 75},
        {"pillar": "Utilitários", "score": utility_score, "pro_target": 75},
        {"pillar": "Trades & Impacto", "score": trades_score, "pro_target": 75},
        {"pillar": "Clutches", "score": clutches_score, "pro_target": 75},
    ]
    overall_gap_score = _clamp_score(sum(p["score"] for p in pillars) / len(pillars))

    return {
        "match_id": match_id,
        "map_slug": map_slug,
        "result": match_row["result"],
        "score": f"{match_row['score_us']}-{match_row['score_them']}",
        "total_rounds": total_rounds,
        "player_name": resolved_player,
        "overall_gap_score": overall_gap_score,
        "player_metrics": player_metrics,
        "pro_metrics": pro_metrics,
        "deltas": deltas,
        "pillars": pillars,
        "mistake_counts": mistake_counts,
        "benchmarks_by_side": benchmarks,
        "scoreboard": scoreboard,
    }
