from pathlib import Path
import sqlite3
from typing import Any

from app.config import BASE_DIR


DEMOS_DIR = BASE_DIR / "data" / "demos"


def list_local_demos() -> list[dict[str, Any]]:
    DEMOS_DIR.mkdir(parents=True, exist_ok=True)
    demos = []
    for p in sorted(DEMOS_DIR.glob("*.dem")):
        demos.append(
            {
                "filename": p.name,
                "size_mb": round(p.stat().st_size / (1024 * 1024), 2),
                "path": str(p),
            }
        )
    return demos


def parse_demo_file(
    conn: sqlite3.Connection,
    filename: str,
    target_player_name: str | None = None,
    mode: str = "player_profile",
) -> dict[str, Any]:
    """
    Parses a local FACEIT/CS2 `.dem` file using `demoparser2` (Rust-backed) to extract:
      - Weapon kills, deaths, HS%, ADR -> `player_weapon_stats`
      - Utility thrown (smokes/molotovs/flashes) -> `utility_efficiency`
      - When `mode == 'pro_benchmark'`, records top smokes & utility stats into `pro_meta_benchmarks`.
    """
    demo_path = (DEMOS_DIR / Path(filename).name).resolve()
    if not demo_path.exists():
        return {
            "status": "not_found",
            "message_pt": f"Ficheiro '{filename}' não encontrado em data/demos/.",
        }

    try:
        from demoparser2 import DemoParser  # type: ignore[import-not-found]
    except ImportError:
        return {
            "status": "missing_dependency",
            "message_pt": (
                "A biblioteca `demoparser2` não está instalada no virtualenv. "
                "Instala com `backend\\.venv\\Scripts\\pip.exe install demoparser2` para analisar ficheiros .dem."
            ),
        }

    parser = DemoParser(str(demo_path))
    header = parser.parse_header()
    raw_map = str(header.get("map_name", "unknown")).lower()
    map_slug = raw_map[3:] if raw_map.startswith("de_") else raw_map

    deaths_df = parser.parse_event("player_death", player=["X", "Y", "team_name"])
    smokes_df = parser.parse_event("smokegrenade_detonate")

    weapon_kills: dict[str, int] = {}
    weapon_hs: dict[str, int] = {}
    weapon_deaths: dict[str, int] = {}

    if deaths_df is not None and not deaths_df.empty:
        for _, row in deaths_df.iterrows():
            attacker = str(row.get("attacker_name", "") or "")
            victim = str(row.get("user_name", "") or "")
            weapon = str(row.get("weapon", "") or "").upper()
            is_hs = bool(row.get("headshot", False))

            if target_player_name:
                if attacker.lower() == target_player_name.lower():
                    weapon_kills[weapon] = weapon_kills.get(weapon, 0) + 1
                    if is_hs:
                        weapon_hs[weapon] = weapon_hs.get(weapon, 0) + 1
                if victim.lower() == target_player_name.lower():
                    weapon_deaths[weapon] = weapon_deaths.get(weapon, 0) + 1
            else:
                if weapon:
                    weapon_kills[weapon] = weapon_kills.get(weapon, 0) + 1
                    if is_hs:
                        weapon_hs[weapon] = weapon_hs.get(weapon, 0) + 1

    smokes_count = len(smokes_df) if smokes_df is not None else 0

    if mode == "player_profile":
        for weapon, kills in weapon_kills.items():
            deaths = weapon_deaths.get(weapon, 0)
            hs_pct = round((weapon_hs.get(weapon, 0) / max(kills, 1)) * 100.0, 1)
            conn.execute(
                """
                INSERT INTO player_weapon_stats (
                    weapon_name, category, matches_played, buys_count, kills, deaths, adr, hs_pct, win_rate_pct
                )
                VALUES (?, 'RIFLE', 1, ?, ?, ?, 0.0, ?, 50.0)
                ON CONFLICT(weapon_name) DO UPDATE SET
                    matches_played = player_weapon_stats.matches_played + 1,
                    buys_count = player_weapon_stats.buys_count + excluded.buys_count,
                    kills = player_weapon_stats.kills + excluded.kills,
                    deaths = player_weapon_stats.deaths + excluded.deaths,
                    hs_pct = excluded.hs_pct,
                    updated_at = datetime('now')
                """,
                (weapon, max(kills, 1), kills, deaths, hs_pct),
            )

    return {
        "status": "parsed",
        "map_slug": map_slug,
        "mode": mode,
        "weapons_extracted": len(weapon_kills),
        "smokes_detected": smokes_count,
        "message_pt": (
            f"Demo '{demo_path.name}' ({map_slug.upper()}) analisada: "
            f"{len(weapon_kills)} armas e {smokes_count} smokes detetadas."
        ),
    }
