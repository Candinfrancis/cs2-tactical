"""Generates exportable CS2 practice .cfg and console one-liners tailored to a match."""

import sqlite3
from typing import Any

from app.analytics.pro_utilities import list_pro_real_utilities


def generate_practice_cfg(conn: sqlite3.Connection, match_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT id, map_slug FROM matches WHERE id = ?", (match_id,)).fetchone()
    if not row:
        return None
    map_slug = str(row["map_slug"] or "mirage").lower()
    cs2_map = f"de_{map_slug}" if not map_slug.startswith("de_") else map_slug

    pro_utils = list_pro_real_utilities(conn, map_slug, limit=6)

    lines = [
        f"// CS2 Demo Coach AI — Treino Personalizado ({cs2_map})",
        f"// Executa na consola: exec treino_{map_slug}.cfg",
        "sv_cheats 1",
        "bot_kick",
        "mp_limitteams 0",
        "mp_autoteambalance 0",
        "mp_roundtime 60",
        "mp_roundtime_defuse 60",
        "mp_freezetime 0",
        "mp_maxmoney 60000",
        "mp_startmoney 60000",
        "mp_buytime 9999",
        "mp_buy_anywhere 1",
        "sv_infinite_ammo 1",
        "ammo_grenade_limit_total 5",
        "sv_grenade_trajectory_prac_pipreview 1",
        "sv_grenade_trajectory_prac_trailtime 8",
        "sv_showimpacts 1",
        "sv_showimpacts_time 4",
        'bind "v" "noclip"',
        'bind "n" "sv_rethrow_last_grenade"',
        "give weapon_ak47",
        "give weapon_smokegrenade",
        "give weapon_flashbang",
        "give weapon_molotov",
        "give weapon_hegrenade",
    ]

    if pro_utils:
        lines.append("")
        lines.append(f"// Utilitários Pro recomendados para treinar em {map_slug.upper()}:")
        for idx, u in enumerate(pro_utils[:5], start=1):
            c_from = u.get("callout_from") or "Spawn"
            c_to = u.get("callout_to") or "Site"
            utype = u.get("utility_type") or "SMOKE"
            lines.append(f'// {idx}. [{utype}] {c_from} -> {c_to} ({u.get("usage_count", 1)}x Pro)')

    lines.append("mp_restartgame 1")
    cfg_text = "\n".join(lines) + "\n"

    one_liner = (
        "sv_cheats 1; bot_kick; mp_roundtime_defuse 60; mp_buy_anywhere 1; "
        "mp_startmoney 60000; sv_infinite_ammo 1; sv_grenade_trajectory_prac_pipreview 1; "
        'bind v noclip; bind n sv_rethrow_last_grenade; mp_restartgame 1'
    )

    return {
        "match_id": match_id,
        "map_slug": map_slug,
        "filename": f"treino_{map_slug}.cfg",
        "cfg_text": cfg_text,
        "console_one_liner": one_liner,
    }
