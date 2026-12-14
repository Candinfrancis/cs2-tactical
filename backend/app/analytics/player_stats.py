import sqlite3
from typing import Any


def list_tracked_players(conn: sqlite3.Connection, limit: int = 30) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            player_name,
            steamid,
            COUNT(DISTINCT match_id) AS matches_played,
            SUM(kills) AS total_kills,
            SUM(deaths) AS total_deaths,
            ROUND(AVG(adr), 1) AS avg_adr,
            ROUND(AVG(hs_pct), 1) AS avg_hs_pct
        FROM match_players
        GROUP BY LOWER(player_name)
        ORDER BY matches_played DESC, total_kills DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [
        {
            "player_name": r["player_name"],
            "steamid": r["steamid"],
            "matches_played": r["matches_played"],
            "total_kills": r["total_kills"],
            "total_deaths": r["total_deaths"],
            "kd_ratio": round(r["total_kills"] / max(r["total_deaths"], 1), 2),
            "avg_adr": r["avg_adr"] or 0.0,
            "avg_hs_pct": r["avg_hs_pct"] or 0.0,
        }
        for r in rows
    ]


def compute_player_summary(conn: sqlite3.Connection, player_name: str) -> dict[str, Any] | None:
    rows = conn.execute(
        """
        SELECT
            mp.*,
            m.map_slug,
            m.result,
            m.total_rounds
        FROM match_players mp
        JOIN matches m ON mp.match_id = m.id
        WHERE LOWER(mp.player_name) = LOWER(?)
        ORDER BY m.parsed_at DESC
        """,
        (player_name.strip(),),
    ).fetchall()

    if not rows:
        return None

    matches_played = len(rows)
    total_rounds = sum(max(int(r["total_rounds"] or 0), 1) for r in rows)
    kills = sum(int(r["kills"]) for r in rows)
    deaths = sum(int(r["deaths"]) for r in rows)
    assists = sum(int(r["assists"]) for r in rows)
    headshots = sum(int(r["headshots"]) for r in rows)
    damage = sum(int(r["damage"]) for r in rows)
    opening_kills = sum(int(r["opening_kills"]) for r in rows)
    opening_deaths = sum(int(r["opening_deaths"]) for r in rows)
    trade_kills = sum(int(r["trade_kills"]) for r in rows)
    clutches_won = sum(int(r["clutches_won"]) for r in rows)
    clutches_attempted = sum(int(r["clutches_attempted"]) for r in rows)
    flash_assists = sum(int(r["flash_assists"]) for r in rows)
    utility_thrown = sum(int(r["utility_thrown"]) for r in rows)
    wins = sum(1 for r in rows if r["result"] == "WIN")
    losses = sum(1 for r in rows if r["result"] == "LOSS")

    kpr = round(kills / total_rounds, 2)
    dpr = round(deaths / total_rounds, 2)
    apr = round(assists / total_rounds, 2)
    adr = round(damage / total_rounds, 1)
    hs_pct = round((headshots / max(kills, 1)) * 100.0, 1) if kills > 0 else 0.0
    kd_ratio = round(kills / max(deaths, 1), 2)
    opening_ratio = round(opening_kills / max(opening_deaths, 1), 2)
    utility_per_round = round(utility_thrown / total_rounds, 2)

    # Composite impact rating (centered around ~1.00 for average performance)
    impact_rating = round(
        max(0.1, (0.67 * kpr) + (0.007 * adr) + (0.25 * apr) - (0.35 * dpr) + 0.35),
        2,
    )

    by_map_acc: dict[str, dict[str, float]] = {}
    for r in rows:
        ms = r["map_slug"]
        b = by_map_acc.setdefault(ms, {"matches": 0, "wins": 0, "kills": 0, "deaths": 0, "damage": 0, "rounds": 0})
        b["matches"] += 1
        b["wins"] += 1 if r["result"] == "WIN" else 0
        b["kills"] += int(r["kills"])
        b["deaths"] += int(r["deaths"])
        b["damage"] += int(r["damage"])
        b["rounds"] += max(int(r["total_rounds"] or 0), 1)

    by_map = [
        {
            "map_slug": ms,
            "matches": int(v["matches"]),
            "win_rate_pct": round((v["wins"] / max(v["matches"], 1)) * 100.0, 1),
            "kd_ratio": round(v["kills"] / max(v["deaths"], 1), 2),
            "adr": round(v["damage"] / max(v["rounds"], 1), 1),
        }
        for ms, v in sorted(by_map_acc.items())
    ]

    return {
        "player_name": rows[0]["player_name"],
        "steamid": rows[0]["steamid"],
        "matches_played": matches_played,
        "wins": wins,
        "losses": losses,
        "win_rate_pct": round((wins / matches_played) * 100.0, 1),
        "total_rounds": total_rounds,
        "kills": kills,
        "deaths": deaths,
        "assists": assists,
        "kd_ratio": kd_ratio,
        "kpr": kpr,
        "dpr": dpr,
        "adr": adr,
        "hs_pct": hs_pct,
        "opening_kills": opening_kills,
        "opening_deaths": opening_deaths,
        "opening_ratio": opening_ratio,
        "trade_kills": trade_kills,
        "clutches_won": clutches_won,
        "clutches_attempted": clutches_attempted,
        "flash_assists": flash_assists,
        "utility_per_round": utility_per_round,
        "impact_rating": impact_rating,
        "by_map": by_map,
    }
