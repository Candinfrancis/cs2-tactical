import sqlite3
from typing import Any

from app.analytics.normalizer import NormalizedDemo


def analyze_openings_from_demo(demo: NormalizedDemo) -> dict[str, Any]:
    """Extracts opening kill/death per round and computes conversion & player success rates."""
    round_winners = {r.round_num: r.winner_side for r in demo.rounds}
    seen_rounds: set[int] = set()
    duels: list[dict[str, Any]] = []
    per_player: dict[str, dict[str, int]] = {}

    for k in demo.kills:
        if k.round_num in seen_rounds:
            continue
        seen_rounds.add(k.round_num)

        winner_side = round_winners.get(k.round_num, "UNKNOWN")
        converted = winner_side == k.attacker_team and winner_side in ("CT", "TR")

        duels.append(
            {
                "round_num": k.round_num,
                "killer": k.attacker_name,
                "victim": k.victim_name,
                "killer_side": k.attacker_team,
                "weapon": k.weapon,
                "headshot": k.headshot,
                "converted": converted,
            }
        )

        if k.attacker_name:
            pk = per_player.setdefault(k.attacker_name, {"ok": 0, "od": 0, "converted": 0})
            pk["ok"] += 1
            if converted:
                pk["converted"] += 1
        if k.victim_name:
            pv = per_player.setdefault(k.victim_name, {"ok": 0, "od": 0, "converted": 0})
            pv["od"] += 1

    players_summary = []
    for name, s in sorted(per_player.items(), key=lambda item: item[1]["ok"], reverse=True):
        attempts = s["ok"] + s["od"]
        players_summary.append(
            {
                "player_name": name,
                "opening_kills": s["ok"],
                "opening_deaths": s["od"],
                "opening_attempts": attempts,
                "opening_success_pct": round((s["ok"] / max(attempts, 1)) * 100.0, 1),
                "conversion_pct": round((s["converted"] / max(s["ok"], 1)) * 100.0, 1) if s["ok"] else 0.0,
            }
        )

    total_duels = len(duels)
    total_converted = sum(1 for d in duels if d["converted"])
    return {
        "total_opening_duels": total_duels,
        "overall_conversion_pct": round((total_converted / max(total_duels, 1)) * 100.0, 1) if total_duels else 0.0,
        "players": players_summary,
        "duels": duels,
    }


def get_opening_duels_summary(
    conn: sqlite3.Connection,
    map_slug: str | None = None,
) -> dict[str, Any]:
    if map_slug:
        rows = conn.execute(
            """
            SELECT mp.player_name, SUM(mp.opening_kills) AS ok, SUM(mp.opening_deaths) AS od
            FROM match_players mp
            JOIN matches m ON mp.match_id = m.id
            WHERE m.map_slug = ?
            GROUP BY LOWER(mp.player_name)
            HAVING (ok + od) > 0
            ORDER BY ok DESC
            """,
            (map_slug.lower(),),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT player_name, SUM(opening_kills) AS ok, SUM(opening_deaths) AS od
            FROM match_players
            GROUP BY LOWER(player_name)
            HAVING (ok + od) > 0
            ORDER BY ok DESC
            """
        ).fetchall()

    players = []
    for r in rows:
        ok = int(r["ok"] or 0)
        od = int(r["od"] or 0)
        attempts = ok + od
        players.append(
            {
                "player_name": r["player_name"],
                "opening_kills": ok,
                "opening_deaths": od,
                "opening_attempts": attempts,
                "opening_success_pct": round((ok / max(attempts, 1)) * 100.0, 1),
            }
        )
    return {"map_slug": map_slug.lower() if map_slug else "all", "players": players}
