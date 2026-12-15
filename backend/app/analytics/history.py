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
