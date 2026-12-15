import sqlite3
from typing import Any

from app.analytics.normalizer import NormalizedDemo


DEFAULT_BENCHMARKS: dict[str, dict[str, dict[str, float]]] = {
    "mirage": {
        "CT": {
            "avg_adr": 82.0,
            "avg_kd": 1.12,
            "avg_hs_pct": 52.0,
            "avg_opening_success_pct": 54.0,
            "avg_trade_pct": 28.0,
            "avg_util_per_round": 2.1,
            "avg_flash_assists": 3.4,
        },
        "TR": {
            "avg_adr": 80.5,
            "avg_kd": 1.06,
            "avg_hs_pct": 53.0,
            "avg_opening_success_pct": 49.0,
            "avg_trade_pct": 34.0,
            "avg_util_per_round": 2.0,
            "avg_flash_assists": 3.1,
        },
    },
    "inferno": {
        "CT": {
            "avg_adr": 81.0,
            "avg_kd": 1.10,
            "avg_hs_pct": 50.0,
            "avg_opening_success_pct": 53.0,
            "avg_trade_pct": 30.0,
            "avg_util_per_round": 2.4,
            "avg_flash_assists": 3.8,
        },
        "TR": {
            "avg_adr": 79.0,
            "avg_kd": 1.05,
            "avg_hs_pct": 51.0,
            "avg_opening_success_pct": 48.0,
            "avg_trade_pct": 35.0,
            "avg_util_per_round": 2.3,
            "avg_flash_assists": 3.5,
        },
    },
    "dust2": {
        "CT": {
            "avg_adr": 83.0,
            "avg_kd": 1.11,
            "avg_hs_pct": 55.0,
            "avg_opening_success_pct": 52.0,
            "avg_trade_pct": 26.0,
            "avg_util_per_round": 1.8,
            "avg_flash_assists": 3.0,
        },
        "TR": {
            "avg_adr": 82.0,
            "avg_kd": 1.09,
            "avg_hs_pct": 54.5,
            "avg_opening_success_pct": 51.0,
            "avg_trade_pct": 32.0,
            "avg_util_per_round": 1.9,
            "avg_flash_assists": 2.9,
        },
    },
    "nuke": {
        "CT": {
            "avg_adr": 83.5,
            "avg_kd": 1.15,
            "avg_hs_pct": 51.0,
            "avg_opening_success_pct": 56.0,
            "avg_trade_pct": 29.0,
            "avg_util_per_round": 2.2,
            "avg_flash_assists": 3.2,
        },
        "TR": {
            "avg_adr": 77.5,
            "avg_kd": 1.01,
            "avg_hs_pct": 52.0,
            "avg_opening_success_pct": 46.0,
            "avg_trade_pct": 33.0,
            "avg_util_per_round": 2.1,
            "avg_flash_assists": 2.8,
        },
    },
    "ancient": {
        "CT": {
            "avg_adr": 81.5,
            "avg_kd": 1.11,
            "avg_hs_pct": 52.0,
            "avg_opening_success_pct": 53.0,
            "avg_trade_pct": 30.0,
            "avg_util_per_round": 2.2,
            "avg_flash_assists": 3.5,
        },
        "TR": {
            "avg_adr": 80.0,
            "avg_kd": 1.06,
            "avg_hs_pct": 52.5,
            "avg_opening_success_pct": 49.0,
            "avg_trade_pct": 34.0,
            "avg_util_per_round": 2.1,
            "avg_flash_assists": 3.2,
        },
    },
    "anubis": {
        "CT": {
            "avg_adr": 80.0,
            "avg_kd": 1.06,
            "avg_hs_pct": 51.5,
            "avg_opening_success_pct": 50.0,
            "avg_trade_pct": 28.0,
            "avg_util_per_round": 2.0,
            "avg_flash_assists": 3.0,
        },
        "TR": {
            "avg_adr": 83.0,
            "avg_kd": 1.12,
            "avg_hs_pct": 53.0,
            "avg_opening_success_pct": 52.0,
            "avg_trade_pct": 35.0,
            "avg_util_per_round": 2.2,
            "avg_flash_assists": 3.4,
        },
    },
    "train": {
        "CT": {
            "avg_adr": 82.5,
            "avg_kd": 1.13,
            "avg_hs_pct": 51.0,
            "avg_opening_success_pct": 55.0,
            "avg_trade_pct": 29.0,
            "avg_util_per_round": 2.1,
            "avg_flash_assists": 3.3,
        },
        "TR": {
            "avg_adr": 78.5,
            "avg_kd": 1.03,
            "avg_hs_pct": 52.0,
            "avg_opening_success_pct": 47.0,
            "avg_trade_pct": 33.0,
            "avg_util_per_round": 2.0,
            "avg_flash_assists": 3.0,
        },
    },
    "overpass": {
        "CT": {
            "avg_adr": 81.5,
            "avg_kd": 1.12,
            "avg_hs_pct": 51.5,
            "avg_opening_success_pct": 54.0,
            "avg_trade_pct": 29.0,
            "avg_util_per_round": 2.2,
            "avg_flash_assists": 3.4,
        },
        "TR": {
            "avg_adr": 79.5,
            "avg_kd": 1.05,
            "avg_hs_pct": 52.0,
            "avg_opening_success_pct": 48.0,
            "avg_trade_pct": 34.0,
            "avg_util_per_round": 2.1,
            "avg_flash_assists": 3.1,
        },
    },
    "cache": {
        "CT": {
            "avg_adr": 82.0,
            "avg_kd": 1.11,
            "avg_hs_pct": 52.5,
            "avg_opening_success_pct": 53.0,
            "avg_trade_pct": 28.0,
            "avg_util_per_round": 2.0,
            "avg_flash_assists": 3.2,
        },
        "TR": {
            "avg_adr": 81.0,
            "avg_kd": 1.08,
            "avg_hs_pct": 53.0,
            "avg_opening_success_pct": 50.0,
            "avg_trade_pct": 34.0,
            "avg_util_per_round": 2.0,
            "avg_flash_assists": 3.1,
        },
    },
}


def seed_default_pro_benchmarks(conn: sqlite3.Connection) -> None:
    """Seeds default pro reference benchmarks into pro_benchmarks_v2 without overwriting parsed demos."""
    for map_slug, sides in DEFAULT_BENCHMARKS.items():
        for side, metrics in sides.items():
            conn.execute(
                """
                INSERT OR IGNORE INTO pro_benchmarks_v2 (
                    map_slug, side, avg_adr, avg_kd, avg_hs_pct,
                    avg_opening_success_pct, avg_trade_pct,
                    avg_util_per_round, avg_flash_assists, sample_demos
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    map_slug,
                    side,
                    metrics["avg_adr"],
                    metrics["avg_kd"],
                    metrics["avg_hs_pct"],
                    metrics["avg_opening_success_pct"],
                    metrics["avg_trade_pct"],
                    metrics["avg_util_per_round"],
                    metrics["avg_flash_assists"],
                ),
            )


def _compute_side_metrics(demo: NormalizedDemo, side: str) -> dict[str, float] | None:
    """Extracts per-player average performance metrics for a given side ('CT' or 'TR') in a demo."""
    total_rounds = max(len(demo.rounds), max((k.round_num for k in demo.kills), default=1))
    side_kills = [k for k in demo.kills if k.attacker_team == side]
    side_deaths = [k for k in demo.kills if k.victim_team == side]
    if not side_kills and not side_deaths:
        return None

    # Count distinct active players observed on this side
    players_on_side = {
        k.attacker_name for k in side_kills if k.attacker_name
    } | {
        k.victim_name for k in side_deaths if k.victim_name
    }
    player_count = max(len(players_on_side), 5)

    # Damage dealt by this side's attackers
    total_dmg = sum(
        d.dmg_health for d in demo.damages
        if d.attacker_name in players_on_side and d.attacker_steamid != d.victim_steamid
    )
    if total_dmg == 0 and side_kills:
        total_dmg = len(side_kills) * 85  # fallback when damage table is absent

    avg_adr = round(total_dmg / max(total_rounds * player_count, 1), 2)
    avg_kd = round(len(side_kills) / max(len(side_deaths), 1), 2)
    hs_kills = sum(1 for k in side_kills if k.headshot)
    avg_hs_pct = round((hs_kills / max(len(side_kills), 1)) * 100.0, 2)

    # Opening duels per round
    first_kills_by_round: dict[int, Any] = {}
    for k in sorted(demo.kills, key=lambda x: (x.round_num, x.tick)):
        if k.round_num not in first_kills_by_round:
            first_kills_by_round[k.round_num] = k
    opening_wins = sum(1 for k in first_kills_by_round.values() if k.attacker_team == side)
    avg_opening_success_pct = round(
        (opening_wins / max(len(first_kills_by_round), 1)) * 100.0, 2
    )

    # Trade kills: kill by same side within 5 seconds (<= 320 ticks at 64 tick) of a teammate death
    trades = 0
    for d in side_deaths:
        for k in side_kills:
            if k.round_num == d.round_num and 0 < (k.tick - d.tick) <= 320:
                trades += 1
                break
    avg_trade_pct = round((trades / max(len(side_deaths), 1)) * 100.0, 2)

    # Utility per player per round
    side_nades = [
        g for g in demo.grenades
        if g.thrower_team == side or g.thrower_name in players_on_side
    ]
    avg_util_per_round = round(len(side_nades) / max(total_rounds * player_count, 1), 2)

    flash_assists = sum(1 for k in side_kills if k.assisted_flash)
    avg_flash_assists = round(flash_assists / max(player_count, 1), 2)

    return {
        "avg_adr": avg_adr,
        "avg_kd": avg_kd,
        "avg_hs_pct": avg_hs_pct,
        "avg_opening_success_pct": avg_opening_success_pct,
        "avg_trade_pct": avg_trade_pct,
        "avg_util_per_round": avg_util_per_round,
        "avg_flash_assists": avg_flash_assists,
    }


def aggregate_pro_demo_to_benchmarks(
    conn: sqlite3.Connection,
    demo: NormalizedDemo,
) -> dict[str, Any]:
    """Updates pro_benchmarks_v2 for both CT and TR from a parsed pro NormalizedDemo."""
    seed_default_pro_benchmarks(conn)
    updated_sides: dict[str, dict[str, float]] = {}

    for side in ("CT", "TR"):
        metrics = _compute_side_metrics(demo, side)
        if not metrics:
            continue

        row = conn.execute(
            "SELECT * FROM pro_benchmarks_v2 WHERE map_slug = ? AND side = ?",
            (demo.map_slug, side),
        ).fetchone()

        if row is None:
            conn.execute(
                """
                INSERT INTO pro_benchmarks_v2 (
                    map_slug, side, avg_adr, avg_kd, avg_hs_pct,
                    avg_opening_success_pct, avg_trade_pct,
                    avg_util_per_round, avg_flash_assists, sample_demos, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, datetime('now'))
                """,
                (
                    demo.map_slug,
                    side,
                    metrics["avg_adr"],
                    metrics["avg_kd"],
                    metrics["avg_hs_pct"],
                    metrics["avg_opening_success_pct"],
                    metrics["avg_trade_pct"],
                    metrics["avg_util_per_round"],
                    metrics["avg_flash_assists"],
                ),
            )
            updated_sides[side] = metrics
        else:
            old_n = int(row["sample_demos"] or 0)
            new_n = old_n + 1
            blended: dict[str, float] = {}
            for key, val in metrics.items():
                if old_n == 0:
                    blended[key] = round(val, 2)
                else:
                    blended[key] = round(((float(row[key]) * old_n) + val) / new_n, 2)

            conn.execute(
                """
                UPDATE pro_benchmarks_v2
                SET avg_adr = ?, avg_kd = ?, avg_hs_pct = ?,
                    avg_opening_success_pct = ?, avg_trade_pct = ?,
                    avg_util_per_round = ?, avg_flash_assists = ?,
                    sample_demos = ?, updated_at = datetime('now')
                WHERE map_slug = ? AND side = ?
                """,
                (
                    blended["avg_adr"],
                    blended["avg_kd"],
                    blended["avg_hs_pct"],
                    blended["avg_opening_success_pct"],
                    blended["avg_trade_pct"],
                    blended["avg_util_per_round"],
                    blended["avg_flash_assists"],
                    new_n,
                    demo.map_slug,
                    side,
                ),
            )
            updated_sides[side] = blended

    return {"map_slug": demo.map_slug, "updated_sides": updated_sides}


def list_pro_benchmarks(
    conn: sqlite3.Connection,
    map_slug: str | None = None,
    side: str | None = None,
) -> list[dict[str, Any]]:
    """Lists pro reference benchmarks, seeding defaults if the table is empty."""
    count_row = conn.execute("SELECT COUNT(*) AS cnt FROM pro_benchmarks_v2").fetchone()
    if count_row and int(count_row["cnt"]) == 0:
        seed_default_pro_benchmarks(conn)

    clauses: list[str] = []
    params: list[Any] = []
    if map_slug:
        clauses.append("map_slug = ?")
        params.append(map_slug.lower())
    if side:
        clauses.append("side = ?")
        params.append(side.upper())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT * FROM pro_benchmarks_v2
        {where_sql}
        ORDER BY map_slug ASC, side ASC
        """,
        params,
    ).fetchall()
    return [dict(r) for r in rows]
