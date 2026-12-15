import json
import sqlite3
from typing import Any

from app.services.ai_provider import _call_llm_json, ai_status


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
