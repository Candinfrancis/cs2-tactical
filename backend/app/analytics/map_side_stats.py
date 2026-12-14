import sqlite3
from typing import Any


def compute_map_and_side_stats(
    conn: sqlite3.Connection,
    map_slug: str | None = None,
) -> dict[str, Any]:
    """Aggregates per-map match win rates and CT vs TR round win/plant/defuse metrics."""
    if map_slug:
        matches = conn.execute(
            "SELECT * FROM matches WHERE map_slug = ? ORDER BY parsed_at DESC",
            (map_slug.lower(),),
        ).fetchall()
    else:
        matches = conn.execute("SELECT * FROM matches ORDER BY parsed_at DESC").fetchall()

    by_map: dict[str, dict[str, Any]] = {}
    total_ct_wins = 0
    total_tr_wins = 0
    total_rounds_all = 0

    for m in matches:
        ms = m["map_slug"]
        bucket = by_map.setdefault(
            ms,
            {
                "map_slug": ms,
                "matches": 0,
                "wins": 0,
                "losses": 0,
                "draws": 0,
                "rounds_total": 0,
                "ct_rounds_won": 0,
                "tr_rounds_won": 0,
                "bombs_planted": 0,
                "bombs_defused": 0,
            },
        )
        bucket["matches"] += 1
        if m["result"] == "WIN":
            bucket["wins"] += 1
        elif m["result"] == "LOSS":
            bucket["losses"] += 1
        elif m["result"] == "DRAW":
            bucket["draws"] += 1

        rnd_rows = conn.execute(
            "SELECT winner_side, bomb_planted, bomb_defused FROM match_rounds WHERE match_id = ?",
            (m["id"],),
        ).fetchall()
        for r in rnd_rows:
            bucket["rounds_total"] += 1
            total_rounds_all += 1
            if r["winner_side"] == "CT":
                bucket["ct_rounds_won"] += 1
                total_ct_wins += 1
            elif r["winner_side"] == "TR":
                bucket["tr_rounds_won"] += 1
                total_tr_wins += 1
            if r["bomb_planted"]:
                bucket["bombs_planted"] += 1
            if r["bomb_defused"]:
                bucket["bombs_defused"] += 1

    maps_out: list[dict[str, Any]] = []
    for ms, b in sorted(by_map.items()):
        r_tot = max(b["rounds_total"], 1)
        planted = b["bombs_planted"]
        maps_out.append(
            {
                "map_slug": ms,
                "matches": b["matches"],
                "wins": b["wins"],
                "losses": b["losses"],
                "draws": b["draws"],
                "win_rate_pct": round((b["wins"] / max(b["matches"], 1)) * 100.0, 1),
                "rounds_total": b["rounds_total"],
                "ct_rounds_won": b["ct_rounds_won"],
                "tr_rounds_won": b["tr_rounds_won"],
                "ct_win_rate_pct": round((b["ct_rounds_won"] / r_tot) * 100.0, 1) if b["rounds_total"] else 0.0,
                "tr_win_rate_pct": round((b["tr_rounds_won"] / r_tot) * 100.0, 1) if b["rounds_total"] else 0.0,
                "bomb_plant_rate_pct": round((planted / r_tot) * 100.0, 1) if b["rounds_total"] else 0.0,
                "bomb_defuse_rate_pct": round((b["bombs_defused"] / max(planted, 1)) * 100.0, 1) if planted else 0.0,
            }
        )

    denom = max(total_rounds_all, 1)
    return {
        "maps": maps_out,
        "overall_sides": {
            "total_rounds": total_rounds_all,
            "ct_rounds_won": total_ct_wins,
            "tr_rounds_won": total_tr_wins,
            "ct_win_rate_pct": round((total_ct_wins / denom) * 100.0, 1) if total_rounds_all else 0.0,
            "tr_win_rate_pct": round((total_tr_wins / denom) * 100.0, 1) if total_rounds_all else 0.0,
        },
    }
