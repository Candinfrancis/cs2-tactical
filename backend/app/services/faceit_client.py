import json
import sqlite3
from typing import Any

import httpx

from app.config import settings


FACEIT_BASE_URL = "https://open.faceit.com/data/v4"


def _normalize_map(raw: str) -> str:
    m = raw.lower().strip()
    if m.startswith("de_"):
        m = m[3:]
    return m


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.faceit_api_key}",
        "Accept": "application/json",
    }


async def sync_faceit_top_performers(
    conn: sqlite3.Connection,
    region: str = "EU",
    top_players: int = 8,
    matches_per_player: int = 5,
) -> dict[str, Any]:
    """
    Queries the official FACEIT Data API v4 for top-ranked CS2 Challengers/Semi-Pros
    in the selected region, inspects their recent match stats per map, and updates
    `pro_meta_benchmarks` in SQLite.
    """
    if not settings.faceit_api_key:
        return {
            "status": "no_api_key",
            "message_pt": (
                "FACEIT_API_KEY não configurada no .env. "
                "A usar benchmarks FACEIT Challenger locais. "
                "Cria uma chave gratuita em developers.faceit.com e adiciona FACEIT_API_KEY=... no .env para sincronização ao vivo."
            ),
            "players_analyzed": 0,
            "matches_analyzed": 0,
            "maps_updated": [],
        }

    async with httpx.AsyncClient(base_url=FACEIT_BASE_URL, headers=_headers(), timeout=15.0) as client:
        rank_res = await client.get(
            f"/rankings/games/cs2/regions/{region.upper()}",
            params={"limit": top_players, "offset": 0},
        )
        rank_res.raise_for_status()
        rankings = rank_res.json().get("items", [])

        per_map_stats: dict[str, dict[str, list[float]]] = {}
        players_analyzed = 0
        matches_analyzed = 0

        for player in rankings:
            player_id = player.get("player_id")
            if not player_id:
                continue
            players_analyzed += 1

            hist_res = await client.get(
                f"/players/{player_id}/games/cs2/stats",
                params={"limit": matches_per_player},
            )
            if hist_res.status_code != 200:
                continue

            for item in hist_res.json().get("items", []):
                stats = item.get("stats") or {}
                raw_map = stats.get("Map", "")
                map_slug = _normalize_map(raw_map)
                if not map_slug:
                    continue
                matches_analyzed += 1

                bucket = per_map_stats.setdefault(
                    map_slug,
                    {"util_dmg": [], "flash_assists": [], "win": [], "adr": []},
                )
                try:
                    bucket["util_dmg"].append(float(stats.get("Utility Damage", 0) or 0))
                    bucket["flash_assists"].append(float(stats.get("Flash Successes", stats.get("Enemies Flashed", 0)) or 0))
                    bucket["win"].append(100.0 if str(stats.get("Result", "0")) == "1" else 0.0)
                    bucket["adr"].append(float(stats.get("ADR", 0) or 0))
                except ValueError:
                    continue

    maps_updated: list[str] = []
    for map_slug, vals in per_map_stats.items():
        if not vals["win"]:
            continue
        avg_util = round(sum(vals["util_dmg"]) / len(vals["util_dmg"]), 1)
        avg_flash = round(sum(vals["flash_assists"]) / len(vals["flash_assists"]), 1)
        win_rate = round(sum(vals["win"]) / len(vals["win"]), 1)
        avg_adr = round(sum(vals["adr"]) / max(len(vals["adr"]), 1), 1)
        sample = len(vals["win"])

        for side in ("CT", "TR"):
            existing = conn.execute(
                "SELECT id FROM pro_meta_benchmarks WHERE map_slug = ? AND side = ? AND buy_tier = 'FULL_BUY'",
                (map_slug, side),
            ).fetchone()
            note = (
                f"Sincronizado da FACEIT API ({region.upper()} Top {top_players}, {sample} jogos): "
                f"ADR médio {avg_adr}, Utility Damage {avg_util}, Win Rate {win_rate}%."
            )
            if existing:
                conn.execute(
                    """
                    UPDATE pro_meta_benchmarks
                    SET avg_utility_dmg = ?, avg_flash_assists = ?, win_rate_pct = ?,
                        sample_matches = ?, source = 'faceit_api_live', notes_pt = ?,
                        updated_at = datetime('now')
                    WHERE id = ?
                    """,
                    (avg_util, avg_flash, win_rate, sample, note, existing["id"]),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO pro_meta_benchmarks (
                        map_slug, side, buy_tier, top_weapons, priority_smokes, key_positions,
                        avg_utility_dmg, avg_flash_assists, win_rate_pct, sample_matches, source, notes_pt
                    )
                    VALUES (?, ?, 'FULL_BUY', ?, '[]', '[]', ?, ?, ?, ?, 'faceit_api_live', ?)
                    """,
                    (
                        map_slug,
                        side,
                        json.dumps(["M4A1-S", "AWP"] if side == "CT" else ["AK-47", "AWP"]),
                        avg_util,
                        avg_flash,
                        win_rate,
                        sample,
                        note,
                    ),
                )
        maps_updated.append(map_slug)

    return {
        "status": "synced",
        "message_pt": (
            f"Sincronização FACEIT {region.upper()} concluída: "
            f"{players_analyzed} jogadores Top analisados, {matches_analyzed} partidas processadas."
        ),
        "players_analyzed": players_analyzed,
        "matches_analyzed": matches_analyzed,
        "maps_updated": sorted(maps_updated),
    }
