import sqlite3
from typing import Any


def get_historical_performance(
    conn: sqlite3.Connection,
    player_name: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Returns chronological match-by-match performance trend and rolling averages."""
    if player_name:
        rows = conn.execute(
            """
            SELECT m.id AS match_id, m.map_slug, m.result, m.score_us, m.score_them,
                   m.played_at, mp.kills, mp.deaths, mp.assists, mp.adr, mp.hs_pct
            FROM match_players mp
            JOIN matches m ON mp.match_id = m.id
            WHERE LOWER(mp.player_name) = LOWER(?) AND m.demo_type = 'mine'
            ORDER BY m.id ASC
            LIMIT ?
            """,
            (player_name, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT m.id AS match_id, m.map_slug, m.result, m.score_us, m.score_them,
                   m.played_at,
                   ROUND(AVG(mp.kills), 1) AS kills,
                   ROUND(AVG(mp.deaths), 1) AS deaths,
                   ROUND(AVG(mp.assists), 1) AS assists,
                   ROUND(AVG(mp.adr), 1) AS adr,
                   ROUND(AVG(mp.hs_pct), 1) AS hs_pct
            FROM matches m
            LEFT JOIN match_players mp ON mp.match_id = m.id
            WHERE m.demo_type = 'mine'
            GROUP BY m.id
            ORDER BY m.id ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    timeline = []
    kd_values: list[float] = []
    adr_values: list[float] = []
    wins = 0

    for r in rows:
        kills = float(r["kills"] or 0.0)
        deaths = float(r["deaths"] or 0.0)
        kd = round(kills / max(deaths, 1.0), 2)
        adr = round(float(r["adr"] or 0.0), 1)
        hs_pct = round(float(r["hs_pct"] or 0.0), 1)
        result = r["result"] or "UNKNOWN"
        if result == "WIN":
            wins += 1
        kd_values.append(kd)
        adr_values.append(adr)
        timeline.append(
            {
                "match_id": r["match_id"],
                "map_slug": r["map_slug"],
                "result": result,
                "score": f"{r['score_us']}-{r['score_them']}",
                "played_at": r["played_at"],
                "kills": kills,
                "deaths": deaths,
                "kd": kd,
                "adr": adr,
                "hs_pct": hs_pct,
            }
        )

    total = len(timeline)
    return {
        "player_name": player_name or "all",
        "matches_count": total,
        "win_rate_pct": round((wins / max(total, 1)) * 100.0, 1) if total else 0.0,
        "avg_kd": round(sum(kd_values) / max(total, 1), 2) if total else 0.0,
        "avg_adr": round(sum(adr_values) / max(total, 1), 1) if total else 0.0,
        "timeline": timeline,
    }


def compute_session_fatigue_stats(
    conn: sqlite3.Connection,
    player_name: str | None = None,
    days_limit: int = 14,
) -> dict[str, Any]:
    """Groups personal matches by day/session and detects aim/TTD fatigue on game 3+."""
    params: list[Any] = []
    player_filter = ""
    if player_name and player_name.strip():
        player_filter = "AND LOWER(mp.player_name) = LOWER(?)"
        params.append(player_name.strip())

    rows = conn.execute(
        f"""
        SELECT
            m.id AS match_id,
            m.map_slug,
            m.result,
            DATE(COALESCE(m.played_at, m.parsed_at)) AS session_day,
            COALESCE(m.played_at, m.parsed_at) AS match_ts,
            mp.player_name,
            mp.adr,
            mp.kd_ratio,
            mp.hs_pct,
            COALESCE(aim.counter_strafe_pct, 0.0) AS counter_strafe_pct,
            COALESCE(aim.avg_ttd_ms, 0.0) AS avg_ttd_ms
        FROM matches m
        JOIN match_players mp ON mp.match_id = m.id
        LEFT JOIN player_aim_mechanics aim
            ON aim.match_id = m.id AND LOWER(aim.player_name) = LOWER(mp.player_name)
        WHERE COALESCE(m.demo_type, 'mine') = 'mine'
          {player_filter}
        ORDER BY session_day DESC, match_ts ASC, m.id ASC
        """,
        tuple(params),
    ).fetchall()

    by_day: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        day = str(r["session_day"] or "unknown")
        by_day.setdefault(day, []).append(dict(r))

    sessions: list[dict[str, Any]] = []
    early_games: list[dict[str, Any]] = []
    late_games: list[dict[str, Any]] = []

    for day in sorted(by_day.keys(), reverse=True)[:days_limit]:
        day_rows = by_day[day]
        games_out: list[dict[str, Any]] = []
        for idx, g in enumerate(day_rows, start=1):
            item = {
                "game_index": idx,
                "match_id": int(g["match_id"]),
                "map_slug": str(g["map_slug"]),
                "result": str(g["result"]),
                "adr": round(float(g["adr"] or 0.0), 1),
                "kd": round(float(g["kd_ratio"] or 0.0), 2),
                "hs_pct": round(float(g["hs_pct"] or 0.0), 1),
                "counter_strafe_pct": round(float(g["counter_strafe_pct"] or 0.0), 1),
                "avg_ttd_ms": round(float(g["avg_ttd_ms"] or 0.0), 1),
            }
            games_out.append(item)
            if idx <= 2:
                early_games.append(item)
            else:
                late_games.append(item)

        wins = sum(1 for g in games_out if g["result"] == "WIN")
        sessions.append(
            {
                "session_day": day,
                "games_count": len(games_out),
                "wins": wins,
                "avg_adr": round(sum(g["adr"] for g in games_out) / len(games_out), 1),
                "avg_counter_strafe_pct": round(
                    sum(g["counter_strafe_pct"] for g in games_out) / len(games_out), 1
                ),
                "avg_ttd_ms": round(
                    sum(g["avg_ttd_ms"] for g in games_out) / len(games_out), 1
                ),
                "games": games_out,
            }
        )

    def _avg_nonzero(items: list[dict[str, Any]], key: str) -> float:
        vals = [float(x[key]) for x in items if float(x[key]) > 0.0]
        return round(sum(vals) / len(vals), 1) if vals else 0.0

    early_cs = _avg_nonzero(early_games, "counter_strafe_pct")
    late_cs = _avg_nonzero(late_games, "counter_strafe_pct")
    early_ttd = _avg_nonzero(early_games, "avg_ttd_ms")
    late_ttd = _avg_nonzero(late_games, "avg_ttd_ms")

    cs_drop = round(early_cs - late_cs, 1) if (early_cs > 0 and late_cs > 0) else 0.0
    ttd_rise = round(late_ttd - early_ttd, 1) if (early_ttd > 0 and late_ttd > 0) else 0.0
    fatigue_detected = (len(late_games) > 0) and (cs_drop >= 5.0 or ttd_rise >= 30.0)

    alert_pt = ""
    if fatigue_detected:
        parts: list[str] = []
        if cs_drop >= 5.0:
            parts.append(f"Counter-Strafe caiu {cs_drop}%")
        if ttd_rise >= 30.0:
            parts.append(f"TTD subiu {ttd_rise}ms")
        alert_pt = f"Fadiga detetada a partir do 3.º jogo seguido: {' e '.join(parts)}."

    return {
        "player_name": player_name or "all",
        "sessions_count": len(sessions),
        "fatigue_detected": fatigue_detected,
        "alert_pt": alert_pt,
        "comparison": {
            "early_games_count": len(early_games),
            "late_games_count": len(late_games),
            "early_counter_strafe_pct": early_cs,
            "late_counter_strafe_pct": late_cs,
            "early_ttd_ms": early_ttd,
            "late_ttd_ms": late_ttd,
        },
        "sessions": sessions,
    }
