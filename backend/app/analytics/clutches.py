import sqlite3
from typing import Any

from app.analytics.normalizer import NormalizedDemo


def analyze_clutches_from_demo(demo: NormalizedDemo) -> dict[str, Any]:
    """Detects 1vX clutch situations per round and tracks player clutch win rates."""
    round_winners = {r.round_num: r.winner_side for r in demo.rounds}
    kills_by_round: dict[int, list[Any]] = {}
    for k in demo.kills:
        kills_by_round.setdefault(k.round_num, []).append(k)

    team_rosters: dict[str, set[str]] = {"CT": set(), "TR": set()}
    for p in demo.players.values():
        if p.team in team_rosters and p.name:
            team_rosters[p.team].add(p.name)

    clutches: list[dict[str, Any]] = []
    per_player: dict[str, dict[str, int]] = {}

    for round_num, rkills in sorted(kills_by_round.items()):
        alive = {
            "CT": set(team_rosters["CT"]),
            "TR": set(team_rosters["TR"]),
        }
        # Fallback: infer participants from round kills if rosters are incomplete
        for k in rkills:
            if k.attacker_team in alive and k.attacker_name:
                alive[k.attacker_team].add(k.attacker_name)
            if k.victim_team in alive and k.victim_name:
                alive[k.victim_team].add(k.victim_name)

        recorded_sides: set[str] = set()
        winner_side = round_winners.get(round_num, "UNKNOWN")

        for k in rkills:
            if k.victim_team in alive:
                alive[k.victim_team].discard(k.victim_name)

            for side, opp in (("CT", "TR"), ("TR", "CT")):
                if side in recorded_sides:
                    continue
                if len(alive[side]) == 1 and len(alive[opp]) >= 1:
                    clutcher = next(iter(alive[side]))
                    enemies = len(alive[opp])
                    won = winner_side == side
                    recorded_sides.add(side)
                    clutches.append(
                        {
                            "round_num": round_num,
                            "player_name": clutcher,
                            "side": side,
                            "vs_enemies": enemies,
                            "won": won,
                        }
                    )
                    st = per_player.setdefault(clutcher, {"attempts": 0, "won": 0})
                    st["attempts"] += 1
                    if won:
                        st["won"] += 1

    players = []
    for name, s in sorted(per_player.items(), key=lambda item: (item[1]["won"], item[1]["attempts"]), reverse=True):
        players.append(
            {
                "player_name": name,
                "clutch_attempts": s["attempts"],
                "clutches_won": s["won"],
                "clutch_win_pct": round((s["won"] / max(s["attempts"], 1)) * 100.0, 1),
            }
        )

    total = len(clutches)
    won_total = sum(1 for c in clutches if c["won"])
    return {
        "total_clutches": total,
        "clutches_won": won_total,
        "overall_clutch_win_pct": round((won_total / max(total, 1)) * 100.0, 1) if total else 0.0,
        "players": players,
        "clutches": clutches,
    }


def get_clutch_summary(
    conn: sqlite3.Connection,
    map_slug: str | None = None,
) -> dict[str, Any]:
    """Returns persisted clutch attempt/win stats per player from match_players."""
    sql = """
        SELECT mp.player_name,
               SUM(mp.clutches_attempted) AS attempts,
               SUM(mp.clutches_won) AS won,
               COUNT(DISTINCT mp.match_id) AS matches
        FROM match_players mp
        JOIN matches m ON mp.match_id = m.id
    """
    params: tuple[Any, ...] = ()
    if map_slug:
        sql += " WHERE m.map_slug = ?"
        params = (map_slug.lower(),)
    sql += " GROUP BY LOWER(mp.player_name) ORDER BY won DESC, attempts DESC"

    rows = conn.execute(sql, params).fetchall()
    players = []
    for r in rows:
        attempts = int(r["attempts"] or 0)
        won = int(r["won"] or 0)
        players.append(
            {
                "player_name": r["player_name"],
                "matches": int(r["matches"] or 0),
                "clutch_attempts": attempts,
                "clutches_won": won,
                "clutch_win_pct": round((won / max(attempts, 1)) * 100.0, 1) if attempts else 0.0,
            }
        )
    return {"map_slug": map_slug.lower() if map_slug else "all", "players": players}
