import sqlite3
from typing import Any

from app.analytics.normalizer import NormalizedDemo


ITEM_COSTS: dict[str, int] = {
    "AWP": 4750,
    "AK-47": 2700,
    "M4A1-S": 2900,
    "M4A4": 3100,
    "Galil AR": 1800,
    "FAMAS": 2050,
    "MP9": 1250,
    "MAC-10": 1050,
    "Desert Eagle": 700,
    "Five-SeveN": 500,
    "Tec-9": 500,
    "P250": 300,
    "USP-S": 200,
    "Glock-18": 200,
    "KEVLAR": 650,
    "ASSAULTSUIT": 1000,
    "SMOKEGRENADE": 300,
    "FLASHBANG": 200,
    "MOLOTOV": 400,
    "INCGRENADE": 500,
    "HEGRENADE": 300,
    "DEFUSER": 400,
}

PRIMARY_PRIORITY = [
    "AWP",
    "M4A4",
    "M4A1-S",
    "AK-47",
    "FAMAS",
    "Galil AR",
    "MP9",
    "MAC-10",
    "Desert Eagle",
    "Five-SeveN",
    "Tec-9",
    "P250",
]

UTILITY_ITEMS = {"SMOKEGRENADE", "FLASHBANG", "MOLOTOV", "INCGRENADE", "HEGRENADE"}


def classify_budget_tier(spend: int, primary_weapon: str) -> str:
    if primary_weapon in ("AWP", "AK-47", "M4A1-S", "M4A4") or spend >= 3600:
        return "FULL_BUY"
    if primary_weapon in ("Galil AR", "FAMAS") or spend >= 2400:
        return "HALF_BUY"
    if primary_weapon in ("MP9", "MAC-10", "Desert Eagle") or spend >= 1100:
        return "FORCE_BUY"
    return "ECO"


def _compute_round_rows(demo: NormalizedDemo) -> list[dict[str, Any]]:
    player_team = {p.name: p.team for p in demo.players}
    round_winner = {r.round_num: r.winner_side for r in demo.rounds}

    grouped: dict[tuple[int, str], list[str]] = {}
    for p in demo.purchases:
        if p.player_name:
            grouped.setdefault((p.round_num, p.player_name), []).append(p.item_name)

    rows: list[dict[str, Any]] = []
    for (rnum, pname), items in grouped.items():
        spend = sum(ITEM_COSTS.get(it, ITEM_COSTS.get(it.upper(), 300)) for it in items)
        util_cnt = sum(1 for it in items if it.upper() in UTILITY_ITEMS)
        primary = "Pistol"
        for cand in PRIMARY_PRIORITY:
            if cand in items:
                primary = cand
                break
        side = player_team.get(pname, "UNKNOWN")
        if side not in ("CT", "TR"):
            side = "TR" if primary in ("AK-47", "Galil AR", "MAC-10", "Tec-9") else "CT"
        tier = classify_budget_tier(spend, primary)
        won = 1 if round_winner.get(rnum) == side else 0
        rows.append(
            {
                "round_num": rnum,
                "player_name": pname,
                "side": side,
                "primary_weapon": primary,
                "budget_tier": tier,
                "estimated_spend": spend,
                "utility_bought": util_cnt,
                "won_round": won,
            }
        )
    return rows


def persist_round_economy(
    conn: sqlite3.Connection,
    match_id: int,
    demo: NormalizedDemo,
) -> int:
    """Persists per-round player purchases, primary weapon, and budget tier."""
    rows = _compute_round_rows(demo)
    conn.execute("DELETE FROM round_player_economy WHERE match_id = ?", (match_id,))
    if not rows:
        return 0
    conn.executemany(
        """
        INSERT INTO round_player_economy (
            match_id, round_num, player_name, side, primary_weapon,
            budget_tier, estimated_spend, utility_bought, won_round
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                match_id,
                r["round_num"],
                r["player_name"],
                r["side"],
                r["primary_weapon"],
                r["budget_tier"],
                r["estimated_spend"],
                r["utility_bought"],
                r["won_round"],
            )
            for r in rows
        ],
    )
    return len(rows)


def aggregate_pro_economy_patterns(
    conn: sqlite3.Connection,
    demo: NormalizedDemo,
) -> int:
    """Updates pro_economy_patterns from a parsed Pro demo's round-by-round purchases."""
    rows = _compute_round_rows(demo)
    if not rows:
        return 0

    buckets: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in rows:
        if r["side"] in ("CT", "TR"):
            buckets.setdefault((r["side"], r["budget_tier"]), []).append(r)

    updated = 0
    for (side, tier), items in buckets.items():
        n_new = len(items)
        avg_spend = sum(i["estimated_spend"] for i in items) / n_new
        avg_util = sum(i["utility_bought"] for i in items) / n_new
        wr = (sum(i["won_round"] for i in items) / n_new) * 100.0
        weapon_counts: dict[str, int] = {}
        for i in items:
            w = i["primary_weapon"]
            weapon_counts[w] = weapon_counts.get(w, 0) + 1
        top_weapon = max(weapon_counts.items(), key=lambda x: x[1])[0]

        existing = conn.execute(
            """
            SELECT avg_spend, avg_utility, win_rate_pct, sample_rounds
            FROM pro_economy_patterns
            WHERE map_slug = ? AND side = ? AND budget_tier = ?
            """,
            (demo.map_slug, side, tier),
        ).fetchone()

        if existing:
            n_old = int(existing["sample_rounds"] or 0)
            n_tot = n_old + n_new
            blended_spend = round((float(existing["avg_spend"]) * n_old + avg_spend * n_new) / n_tot, 1)
            blended_util = round((float(existing["avg_utility"]) * n_old + avg_util * n_new) / n_tot, 2)
            blended_wr = round((float(existing["win_rate_pct"]) * n_old + wr * n_new) / n_tot, 1)
            conn.execute(
                """
                UPDATE pro_economy_patterns
                SET top_weapon = ?, avg_spend = ?, avg_utility = ?, win_rate_pct = ?,
                    sample_rounds = ?, updated_at = datetime('now')
                WHERE map_slug = ? AND side = ? AND budget_tier = ?
                """,
                (top_weapon, blended_spend, blended_util, blended_wr, n_tot, demo.map_slug, side, tier),
            )
        else:
            conn.execute(
                """
                INSERT INTO pro_economy_patterns (
                    map_slug, side, budget_tier, top_weapon, avg_spend, avg_utility, win_rate_pct, sample_rounds
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (demo.map_slug, side, tier, top_weapon, round(avg_spend, 1), round(avg_util, 2), round(wr, 1), n_new),
            )
        updated += 1
    return updated


def get_round_economy_context(
    conn: sqlite3.Connection,
    match_id: int,
    player_name: str,
    round_num: int | None = None,
) -> dict[str, Any]:
    """Returns player's per-round economy rows (or specific round) and Pro pattern comparison."""
    match_row = conn.execute("SELECT map_slug FROM matches WHERE id = ?", (match_id,)).fetchone()
    map_slug = str(match_row["map_slug"]) if match_row else ""

    if round_num is not None:
        rows = conn.execute(
            """
            SELECT round_num, side, primary_weapon, budget_tier, estimated_spend, utility_bought, won_round
            FROM round_player_economy
            WHERE match_id = ? AND round_num = ? AND LOWER(player_name) = LOWER(?)
            LIMIT 1
            """,
            (match_id, round_num, player_name),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT round_num, side, primary_weapon, budget_tier, estimated_spend, utility_bought, won_round
            FROM round_player_economy
            WHERE match_id = ? AND LOWER(player_name) = LOWER(?)
            ORDER BY round_num ASC
            LIMIT 30
            """,
            (match_id, player_name),
        ).fetchall()

    pro_rows = []
    if map_slug:
        pro_rows = conn.execute(
            """
            SELECT side, budget_tier, top_weapon, avg_spend, avg_utility, win_rate_pct, sample_rounds
            FROM pro_economy_patterns
            WHERE map_slug = ?
            ORDER BY sample_rounds DESC
            LIMIT 12
            """,
            (map_slug,),
        ).fetchall()

    return {
        "rounds": [dict(r) for r in rows],
        "pro_patterns": [dict(r) for r in pro_rows],
    }
