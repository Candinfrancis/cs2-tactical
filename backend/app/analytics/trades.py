import sqlite3
from typing import Any

from app.analytics.normalizer import NormalizedDemo


def analyze_trades_from_demo(
    demo: NormalizedDemo,
    window_ticks: int = 320,
) -> dict[str, Any]:
    """Detects trade kills within `window_ticks` (~5s at 64 tick) per round."""
    kills_by_round: dict[int, list[Any]] = {}
    for k in demo.kills:
        kills_by_round.setdefault(k.round_num, []).append(k)

    trades: list[dict[str, Any]] = []
    per_player: dict[str, dict[str, int]] = {}

    for round_num, rkills in sorted(kills_by_round.items()):
        for idx, k in enumerate(rkills):
            if k.attacker_name:
                per_player.setdefault(k.attacker_name, {"kills": 0, "deaths": 0, "trade_kills": 0, "traded_deaths": 0})["kills"] += 1
            if k.victim_name:
                per_player.setdefault(k.victim_name, {"kills": 0, "deaths": 0, "trade_kills": 0, "traded_deaths": 0})["deaths"] += 1

            # Check if k.victim recently killed a teammate of k.attacker
            for prev in reversed(rkills[:idx]):
                if k.tick - prev.tick > window_ticks:
                    break
                if (
                    prev.attacker_name
                    and prev.attacker_name == k.victim_name
                    and prev.victim_team == k.attacker_team
                    and prev.victim_name != k.attacker_name
                ):
                    trades.append(
                        {
                            "round_num": round_num,
                            "trader": k.attacker_name,
                            "traded_teammate": prev.victim_name,
                            "enemy": k.victim_name,
                            "delta_ticks": k.tick - prev.tick,
                        }
                    )
                    if k.attacker_name:
                        per_player[k.attacker_name]["trade_kills"] += 1
                    if prev.victim_name:
                        per_player.setdefault(prev.victim_name, {"kills": 0, "deaths": 0, "trade_kills": 0, "traded_deaths": 0})["traded_deaths"] += 1
                    break

    players = []
    for name, s in sorted(per_player.items(), key=lambda item: item[1]["trade_kills"], reverse=True):
        players.append(
            {
                "player_name": name,
                "trade_kills": s["trade_kills"],
                "traded_deaths": s["traded_deaths"],
                "trade_kill_pct": round((s["trade_kills"] / max(s["kills"], 1)) * 100.0, 1),
                "traded_death_pct": round((s["traded_deaths"] / max(s["deaths"], 1)) * 100.0, 1),
            }
        )

    return {
        "window_ticks": window_ticks,
        "total_trades": len(trades),
        "players": players,
        "trades": trades,
    }


def get_trade_summary(
    conn: sqlite3.Connection,
    map_slug: str | None = None,
) -> dict[str, Any]:
    """Returns persisted trade kill stats per player from match_players."""
    sql = """
        SELECT mp.player_name, SUM(mp.kills) AS kills, SUM(mp.deaths) AS deaths,
               SUM(mp.trade_kills) AS trade_kills, COUNT(DISTINCT mp.match_id) AS matches
        FROM match_players mp
        JOIN matches m ON mp.match_id = m.id
    """
    params: tuple[Any, ...] = ()
    if map_slug:
        sql += " WHERE m.map_slug = ?"
        params = (map_slug.lower(),)
    sql += " GROUP BY LOWER(mp.player_name) ORDER BY trade_kills DESC, kills DESC"

    rows = conn.execute(sql, params).fetchall()
    players = []
    for r in rows:
        kills = int(r["kills"] or 0)
        deaths = int(r["deaths"] or 0)
        trade_kills = int(r["trade_kills"] or 0)
        players.append(
            {
                "player_name": r["player_name"],
                "matches": int(r["matches"] or 0),
                "kills": kills,
                "deaths": deaths,
                "trade_kills": trade_kills,
                "trade_kill_pct": round((trade_kills / max(kills, 1)) * 100.0, 1),
            }
        )
    return {"map_slug": map_slug.lower() if map_slug else "all", "players": players}
