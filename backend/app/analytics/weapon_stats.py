import sqlite3
from typing import Any

from app.analytics.normalizer import NormalizedDemo


WEAPON_CATEGORIES: dict[str, str] = {
    "AK-47": "RIFLE",
    "M4A1-S": "RIFLE",
    "M4A4": "RIFLE",
    "Galil AR": "RIFLE",
    "FAMAS": "RIFLE",
    "AUG": "RIFLE",
    "SG 553": "RIFLE",
    "AWP": "SNIPER",
    "SSG 08": "SNIPER",
    "SCAR-20": "SNIPER",
    "G3SG1": "SNIPER",
    "MP9": "SMG",
    "MAC-10": "SMG",
    "MP7": "SMG",
    "MP5-SD": "SMG",
    "UMP-45": "SMG",
    "P90": "SMG",
    "PP-Bizon": "SMG",
    "Desert Eagle": "PISTOL",
    "USP-S": "PISTOL",
    "Glock-18": "PISTOL",
    "P2000": "PISTOL",
    "P250": "PISTOL",
    "Five-SeveN": "PISTOL",
    "Tec-9": "PISTOL",
    "CZ75-Auto": "PISTOL",
    "Dual Berettas": "PISTOL",
    "XM1014": "SHOTGUN",
    "MAG-7": "SHOTGUN",
    "Nova": "SHOTGUN",
    "Sawed-Off": "SHOTGUN",
    "Negev": "LMG",
    "M249": "LMG",
}


def classify_weapon(weapon_name: str) -> str:
    return WEAPON_CATEGORIES.get(weapon_name, "RIFLE")


def compute_weapon_breakdown_from_demo(
    demo: NormalizedDemo,
    player_name: str | None = None,
) -> list[dict[str, Any]]:
    stats: dict[str, dict[str, int]] = {}
    rounds_denom = max(len(demo.rounds), 1)

    for k in demo.kills:
        if not k.weapon:
            continue
        if player_name is None or k.attacker_name.lower() == player_name.lower():
            b = stats.setdefault(k.weapon, {"kills": 0, "deaths": 0, "hs": 0, "damage": 0})
            b["kills"] += 1
            if k.headshot:
                b["hs"] += 1
        if player_name is not None and k.victim_name.lower() == player_name.lower():
            b = stats.setdefault(k.weapon, {"kills": 0, "deaths": 0, "hs": 0, "damage": 0})
            b["deaths"] += 1

    for d in demo.damages:
        if not d.weapon:
            continue
        if player_name is None or d.attacker_name.lower() == player_name.lower():
            b = stats.setdefault(d.weapon, {"kills": 0, "deaths": 0, "hs": 0, "damage": 0})
            b["damage"] += d.dmg_health

    output = []
    for weapon, v in stats.items():
        kills = v["kills"]
        deaths = v["deaths"]
        output.append(
            {
                "weapon_name": weapon,
                "category": classify_weapon(weapon),
                "kills": kills,
                "deaths": deaths,
                "kd_ratio": round(kills / max(deaths, 1), 2),
                "hs_pct": round((v["hs"] / max(kills, 1)) * 100.0, 1) if kills > 0 else 0.0,
                "damage": v["damage"],
                "adr": round(v["damage"] / rounds_denom, 1),
            }
        )
    output.sort(key=lambda x: (x["kills"], x["damage"]), reverse=True)
    return output


def upsert_demo_weapon_stats(
    conn: sqlite3.Connection,
    demo: NormalizedDemo,
    player_name: str | None = None,
) -> int:
    items = compute_weapon_breakdown_from_demo(demo, player_name=player_name)
    for item in items:
        conn.execute(
            """
            INSERT INTO player_weapon_stats (
                weapon_name, category, matches_played, buys_count,
                kills, deaths, adr, hs_pct, win_rate_pct, updated_at
            )
            VALUES (?, ?, 1, ?, ?, ?, ?, ?, 50.0, datetime('now'))
            ON CONFLICT(weapon_name) DO UPDATE SET
                category = excluded.category,
                matches_played = player_weapon_stats.matches_played + 1,
                buys_count = player_weapon_stats.buys_count + excluded.buys_count,
                kills = player_weapon_stats.kills + excluded.kills,
                deaths = player_weapon_stats.deaths + excluded.deaths,
                adr = ROUND((player_weapon_stats.adr + excluded.adr) / 2.0, 1),
                hs_pct = ROUND((player_weapon_stats.hs_pct + excluded.hs_pct) / 2.0, 1),
                updated_at = datetime('now')
            """,
            (
                item["weapon_name"],
                item["category"],
                max(item["kills"], 1),
                item["kills"],
                item["deaths"],
                item["adr"],
                item["hs_pct"],
            ),
        )
    return len(items)


def get_weapon_analytics(
    conn: sqlite3.Connection, category: str | None = None
) -> dict[str, Any]:
    if category:
        rows = conn.execute(
            """
            SELECT * FROM player_weapon_stats
            WHERE category = ?
            ORDER BY kills DESC, adr DESC
            """,
            (category.upper(),),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM player_weapon_stats ORDER BY kills DESC, adr DESC"
        ).fetchall()

    weapons = [
        {
            "weapon_name": r["weapon_name"],
            "category": r["category"],
            "matches_played": r["matches_played"],
            "buys_count": r["buys_count"],
            "kills": r["kills"],
            "deaths": r["deaths"],
            "kd_ratio": round(r["kills"] / max(r["deaths"], 1), 2),
            "adr": r["adr"],
            "hs_pct": r["hs_pct"],
            "win_rate_pct": r["win_rate_pct"],
        }
        for r in rows
    ]

    by_category: dict[str, dict[str, int]] = {}
    for w in weapons:
        c = by_category.setdefault(w["category"], {"kills": 0, "deaths": 0, "weapons": 0})
        c["kills"] += w["kills"]
        c["deaths"] += w["deaths"]
        c["weapons"] += 1

    categories = [
        {
            "category": cat,
            "weapons_count": v["weapons"],
            "kills": v["kills"],
            "deaths": v["deaths"],
            "kd_ratio": round(v["kills"] / max(v["deaths"], 1), 2),
        }
        for cat, v in sorted(by_category.items())
    ]

    return {"weapons": weapons, "by_category": categories}
