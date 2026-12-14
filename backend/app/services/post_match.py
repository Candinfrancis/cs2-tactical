import json
import sqlite3
from typing import Any

import httpx

from app.config import settings
from app.services.ai_provider import _call_llm_json, ai_status
from app.services.faceit_client import FACEIT_BASE_URL, _headers, _normalize_map


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


async def sync_player_faceit_matches(
    conn: sqlite3.Connection,
    nickname: str | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """
    Fetches the user's latest CS2 matches from FACEIT Data API v4, stores match summaries
    and utility/weapon stats in SQLite, and returns demo download URLs when available.
    """
    nick = (nickname or settings.faceit_nickname or "").strip()
    if not settings.faceit_api_key:
        return {
            "status": "no_api_key",
            "message_pt": (
                "FACEIT_API_KEY não configurada no .env. "
                "Adiciona FACEIT_API_KEY e FACEIT_NICKNAME no .env para ir buscar automaticamente os teus jogos e demos da FACEIT, "
                "ou coloca ficheiros .dem diretamente em data/demos/."
            ),
            "matches_synced": 0,
            "matches": [],
        }

    if not nick:
        return {
            "status": "missing_nickname",
            "message_pt": "Indica o teu nickname da FACEIT (na interface ou em FACEIT_NICKNAME no .env).",
            "matches_synced": 0,
            "matches": [],
        }

    async with httpx.AsyncClient(base_url=FACEIT_BASE_URL, headers=_headers(), timeout=15.0) as client:
        player_res = await client.get("/players", params={"nickname": nick})
        if player_res.status_code == 404:
            return {
                "status": "player_not_found",
                "message_pt": f"Jogador FACEIT '{nick}' não encontrado.",
                "matches_synced": 0,
                "matches": [],
            }
        player_res.raise_for_status()
        player_id = player_res.json()["player_id"]

        stats_res = await client.get(
            f"/players/{player_id}/games/cs2/stats",
            params={"limit": limit},
        )
        stats_res.raise_for_status()
        items = stats_res.json().get("items", [])

        synced_matches: list[dict[str, Any]] = []
        for item in items:
            s = item.get("stats") or {}
            match_id = str(s.get("Match Id", "") or "")
            if not match_id:
                continue

            map_slug = _normalize_map(str(s.get("Map", "unknown")))
            won = str(s.get("Result", "0")) == "1"
            result = "WIN" if won else "LOSS"

            score_str = str(s.get("Score", "0 / 0"))
            parts = [p.strip() for p in score_str.replace("-", "/").split("/")]
            s1 = int(parts[0]) if len(parts) >= 2 and parts[0].isdigit() else 0
            s2 = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 0
            score_us, score_them = (max(s1, s2), min(s1, s2)) if won else (min(s1, s2), max(s1, s2))

            # Fetch match details to get official FACEIT demo download URL
            demo_url = ""
            try:
                m_res = await client.get(f"/matches/{match_id}")
                if m_res.status_code == 200:
                    demo_urls = m_res.json().get("demo_url") or []
                    if demo_urls:
                        demo_url = str(demo_urls[0])
            except Exception:
                pass

            conn.execute(
                """
                INSERT INTO matches (
                    match_id_external, map_slug, demo_path, result, score_us, score_them, parsed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
                ON CONFLICT(match_id_external) DO UPDATE SET
                    demo_path = CASE WHEN excluded.demo_path != '' THEN excluded.demo_path ELSE matches.demo_path END,
                    result = excluded.result,
                    score_us = excluded.score_us,
                    score_them = excluded.score_them,
                    parsed_at = datetime('now')
                """,
                (match_id, map_slug, demo_url, result, score_us, score_them),
            )

            # Update utility efficiency table for this map
            flashes = int(_safe_float(s.get("Flash Successes", s.get("Enemies Flashed", 0))))
            util_dmg = int(_safe_float(s.get("Utility Damage", 0)))
            conn.execute(
                """
                INSERT INTO utility_efficiency (
                    map_slug, bought_count, thrown_count, wasted_on_death_count, flash_assists
                )
                VALUES (?, 12, ?, 0, ?)
                ON CONFLICT(map_slug) DO UPDATE SET
                    bought_count = utility_efficiency.bought_count + 12,
                    thrown_count = utility_efficiency.thrown_count + excluded.thrown_count,
                    flash_assists = utility_efficiency.flash_assists + excluded.flash_assists,
                    updated_at = datetime('now')
                """,
                (map_slug, max(1, min(12, util_dmg // 15)), flashes),
            )

            synced_matches.append(
                {
                    "match_id": match_id,
                    "map_slug": map_slug,
                    "result": result,
                    "score": f"{score_us}-{score_them}",
                    "kills": int(_safe_float(s.get("Kills", 0))),
                    "deaths": int(_safe_float(s.get("Deaths", 0))),
                    "kd": round(_safe_float(s.get("K/D Ratio", 0)), 2),
                    "adr": round(_safe_float(s.get("ADR", 0)), 1),
                    "hs_pct": round(_safe_float(s.get("Headshots %", 0)), 1),
                    "utility_damage": util_dmg,
                    "flash_assists": flashes,
                    "demo_url": demo_url,
                }
            )

    return {
        "status": "synced",
        "nickname": nick,
        "matches_synced": len(synced_matches),
        "matches": synced_matches,
        "message_pt": f"Sincronizados {len(synced_matches)} jogos recentes de '{nick}' na FACEIT.",
    }


async def build_coaching_report(
    conn: sqlite3.Connection,
    map_slug: str | None = None,
    use_ai: bool = False,
) -> dict[str, Any]:
    """
    Compares the player's local stats (from parsed `.dem` files and/or synced FACEIT matches)
    against `pro_meta_benchmarks` to report:
      - O que está BEM (strengths)
      - O que está MAL (weaknesses)
      - Onde melhorar / Plano de treino (action_plan)
    """
    matches_rows = conn.execute(
        """
        SELECT * FROM matches
        ORDER BY parsed_at DESC LIMIT 10
        """
    ).fetchall()

    weapon_rows = conn.execute(
        """
        SELECT * FROM player_weapon_stats
        ORDER BY buys_count DESC, kills DESC LIMIT 10
        """
    ).fetchall()

    zone_rows = conn.execute(
        """
        SELECT * FROM player_zone_stats
        ORDER BY engagements DESC LIMIT 10
        """
    ).fetchall()

    util_rows = conn.execute("SELECT * FROM utility_efficiency ORDER BY map_slug ASC").fetchall()

    target_map = (map_slug or (matches_rows[0]["map_slug"] if matches_rows else "mirage")).lower()
    pro_rows = conn.execute(
        "SELECT * FROM pro_meta_benchmarks WHERE map_slug = ?",
        (target_map,),
    ).fetchall()

    strengths: list[str] = []
    weaknesses: list[str] = []
    action_plan: list[str] = []

    # 1. Analyze weapons
    if weapon_rows:
        best_w = max(weapon_rows, key=lambda w: w["kills"] / max(w["deaths"], 1))
        best_kd = best_w["kills"] / max(best_w["deaths"], 1)
        strengths.append(
            f"Forte desempenho com {best_w['weapon_name']} ({best_kd:.2f} K/D, {best_w['hs_pct']:.0f}% HS)."
        )

        weak_weapons = [
            w for w in weapon_rows if w["buys_count"] >= 3 and (w["kills"] / max(w["deaths"], 1)) < 0.85
        ]
        if weak_weapons:
            ww = weak_weapons[0]
            wkd = ww["kills"] / max(ww["deaths"], 1)
            weaknesses.append(
                f"Baixo rendimento com {ww['weapon_name']} ({wkd:.2f} K/D em {ww['buys_count']} compras) — considera trocar ou evitar duelos longos com esta arma."
            )
    else:
        action_plan.append(
            "Coloca uma demo .dem da FACEIT em data/demos/ ou sincroniza o teu nickname FACEIT para extrair o teu perfil real de armas."
        )

    # 2. Analyze zones
    if zone_rows:
        best_z = max(zone_rows, key=lambda z: z["kills"] / max(z["engagements"], 1))
        worst_z = min(zone_rows, key=lambda z: z["kills"] / max(z["engagements"], 1))
        best_rate = (best_z["kills"] / max(best_z["engagements"], 1)) * 100.0
        worst_rate = (worst_z["kills"] / max(worst_z["engagements"], 1)) * 100.0

        strengths.append(
            f"Alta eficácia em {best_z['callout_name']} ({best_z['map_slug'].upper()} {best_z['side']}): {best_rate:.0f}% de duelos ganhos."
        )
        if worst_rate < 45.0:
            weaknesses.append(
                f"Muitas mortes em {worst_z['callout_name']} ({worst_z['map_slug'].upper()} {worst_z['side']}): apenas {worst_rate:.0f}% de sucesso ({worst_z['opening_deaths']} opening deaths)."
            )
            action_plan.append(
                f"Evita dry-peeks em {worst_z['callout_name']}; usa smoke ou flash de suporte antes de disputar essa zona."
            )

    # 3. Analyze utility efficiency vs FACEIT Top Performers
    if util_rows:
        for u in util_rows:
            usage = (u["thrown_count"] / max(u["bought_count"], 1)) * 100.0
            if usage >= 75.0:
                strengths.append(
                    f"Boa utilização de granadas em {u['map_slug'].upper()} ({usage:.0f}% das granadas compradas foram lançadas)."
                )
            elif usage < 60.0:
                weaknesses.append(
                    f"Desperdício de utilitário em {u['map_slug'].upper()}: apenas {usage:.0f}% das granadas compradas foram usadas antes de morrer."
                )
                action_plan.append(
                    f"Em {u['map_slug'].upper()}, lança a tua smoke/molotov prioritária nos primeiros 25s da ronda em vez de morrer com granadas na mão."
                )

    # 4. Compare against FACEIT Top Meta for target_map
    if pro_rows:
        tr_meta = next((r for r in pro_rows if r["side"] == "TR"), pro_rows[0])
        top_smokes = json.loads(tr_meta["priority_smokes"])
        if top_smokes:
            action_plan.append(
                f"Pratica as Top Smokes FACEIT em {target_map.upper()}: {', '.join(top_smokes[:4])} (benchmark Challenger: {tr_meta['avg_utility_dmg']} UtilDmg/jogo)."
            )

    if not strengths:
        strengths.append(
            "Base de dados pronta: assim que sincronizares o teu último jogo FACEIT ou analisares uma demo .dem, os teus pontos fortes aparecem aqui."
        )
    if not weaknesses:
        weaknesses.append(
            "Sem erros críticos registados ainda — analisa 1 a 3 demos recentes para detetar padrões de morte e desperdício de utilitários."
        )

    source = "rules+faceit_meta"

    # Optional LLM deep coaching synthesis
    if use_ai and ai_status()["ai_configured"]:
        try:
            llm_data = await _call_llm_json(
                (
                    "És um coach profissional de CS2 (FACEIT Level 10 / Challenger). "
                    "Analisa as estatísticas do jogador vs o benchmark dos Top Performers e devolve JSON com: "
                    "strengths (array de 2-3 strings PT), weaknesses (array de 2-3 strings PT), action_plan (array de 2-3 strings PT)."
                ),
                json.dumps(
                    {
                        "map_focus": target_map,
                        "recent_matches": [dict(m) for m in matches_rows[:5]],
                        "weapons": [dict(w) for w in weapon_rows[:6]],
                        "zones": [dict(z) for z in zone_rows[:6]],
                        "utility": [dict(u) for u in util_rows],
                        "baseline_strengths": strengths,
                        "baseline_weaknesses": weaknesses,
                    },
                    ensure_ascii=False,
                ),
            )
            if llm_data:
                strengths = list(llm_data.get("strengths") or strengths)
                weaknesses = list(llm_data.get("weaknesses") or weaknesses)
                action_plan = list(llm_data.get("action_plan") or action_plan)
                source = "llm+faceit_meta"
        except Exception:
            pass

    return {
        "map_focus": target_map,
        "source": source,
        "recent_matches": [dict(m) for m in matches_rows],
        "top_weapons": [
            {
                "weapon_name": w["weapon_name"],
                "buys_count": w["buys_count"],
                "kills": w["kills"],
                "deaths": w["deaths"],
                "kd": round(w["kills"] / max(w["deaths"], 1), 2),
                "adr": w["adr"],
                "hs_pct": w["hs_pct"],
            }
            for w in weapon_rows
        ],
        "strengths_pt": strengths,
        "weaknesses_pt": weaknesses,
        "action_plan_pt": action_plan,
    }
