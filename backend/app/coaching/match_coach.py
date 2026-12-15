import json
import sqlite3
from typing import Any

from app.coaching.dossier import build_match_ai_dossier
from app.services.ai_provider import _call_llm_json


SYSTEM_PROMPT = """Tu és um Coach Profissional de Counter-Strike 2 (FACEIT Nível 10 / Pro).
Analisa o dossiê JSON de uma partida do utilizador comparado com benchmarks de jogadores profissionais no mesmo mapa, incluindo decisões de economia por ronda (`round_economy`) vs padrões Pro (`pro_economy_patterns`).
Responde EXCLUSIVAMENTE em JSON válido em Português de Portugal (PT-PT) com as seguintes chaves exatas:
{
  "summary_pt": "Resumo direto de 2-3 frases sobre o desempenho geral e o maior foco de melhoria.",
  "what_you_did_well": ["Ponto positivo 1 com números reais", "Ponto positivo 2"],
  "top_critical_mistakes": [
    {"round": 1, "callout": "Mid", "issue_pt": "O que correu mal", "fix_pt": "Como corrigir"}
  ],
  "pro_comparison_insights": ["Diferença concreta vs Pros 1", "Diferença concreta vs Pros 2"],
  "training_plan": [
    {"focus": "Área", "drill": "Exercício prático no CS2/Refrag", "duration_min": 15}
  ]
}"""


def _deterministic_match_analysis(dossier: dict[str, Any]) -> dict[str, Any]:
    match = dossier["match"]
    deltas = dossier["vs_pro_deltas"]
    mistakes = dossier["mistakes_by_round"]
    hotspots = dossier["hotspot_deaths"]
    pillars = dossier["pillars"]

    strengths: list[str] = []
    if deltas["adr"]["delta"] >= 0:
        strengths.append(
            f"ADR acima da referência Pro ({deltas['adr']['you']} vs {deltas['adr']['pro']} Pro)."
        )
    if deltas["kd"]["delta"] >= 0:
        strengths.append(
            f"K/D sólido de {deltas['kd']['you']} (acima dos {deltas['kd']['pro']} Pro)."
        )
    if deltas["hs_pct"]["delta"] >= 0:
        strengths.append(
            f"Precisão de Headshot competitiva ({deltas['hs_pct']['you']}% vs {deltas['hs_pct']['pro']}% Pro)."
        )
    if deltas["opening_success_pct"]["delta"] >= 0:
        strengths.append(
            f"Boa taxa de sucesso nos duelos iniciais ({deltas['opening_success_pct']['you']}%)."
        )
    if not strengths:
        best_pillar = max(pillars, key=lambda x: x["score"])
        strengths.append(
            f"Melhor pilar na partida: {best_pillar['pillar']} ({best_pillar['score']}/100) em {match['map_slug'].title()}."
        )

    top_mistakes: list[dict[str, Any]] = []
    for m in mistakes[:5]:
        fix = "Evitar repetir o mesmo duelo sem apoio de flash ou smoke."
        if m["type"] == "WASTED_UTILITY":
            fix = "Usar utilitário no início do controlo de zona em vez de guardar para late-round."
        elif m["type"] == "TEAM_FLASH":
            fix = "Avisar os colegas antes de lançar pop-flash ou usar tabelas por trás da equipa."
        elif m["type"] == "OPENING_DEATH":
            fix = "Esperar por um colega para garantir o trade ou pedir flash de entrada."
        elif m["type"] == "REPEATED_DEATH":
            fix = "Variar o ângulo defensivo/ofensivo e usar jiggle peek para informação."
        top_mistakes.append(
            {
                "round": m["round"],
                "callout": m["callout"] or "Mapa",
                "issue_pt": m["description_pt"],
                "fix_pt": fix,
            }
        )

    pro_insights: list[str] = []
    if deltas["util_per_round"]["delta"] < -0.3:
        pro_insights.append(
            f"Uso de utilitários abaixo do nível Pro ({deltas['util_per_round']['you']}/ronda vs {deltas['util_per_round']['pro']}/ronda). Pros gastam utilitário cedo para negar espaço."
        )
    if deltas["trade_pct"]["delta"] < -3.0:
        pro_insights.append(
            f"Taxa de trades/impacto inferior aos Pros ({deltas['trade_pct']['you']}% vs {deltas['trade_pct']['pro']}%). Joga mais próximo do entry fragger."
        )
    if deltas["adr"]["delta"] < -5.0:
        pro_insights.append(
            f"ADR abaixo da média Pro ({deltas['adr']['you']} vs {deltas['adr']['pro']}). Procura mais dano em anti-ecos e com HE/Molotov."
        )
    if hotspots:
        top_spot = hotspots[0]
        pro_insights.append(
            f"Morreste {top_spot['deaths']}x em {top_spot['callout']}. Pros alternam off-angles e recuam após o primeiro contacto."
        )
    if not pro_insights:
        pro_insights.append(
            "Ritmo estatístico próximo da referência Pro; foca-te em manter consistência nos rounds de vantagem."
        )

    weakest = min(pillars, key=lambda x: x["score"])
    training_plan = [
        {
            "focus": weakest["pillar"],
            "drill": f"Treino focado em {weakest['pillar']} no mapa {match['map_slug'].title()} (Refrag / Prefire / Retakes).",
            "duration_min": 20,
        },
        {
            "focus": "Crosshair Placement & Spray",
            "drill": "15 min DM Pistolas + AK/M4 focado em headshots à primeira bala.",
            "duration_min": 15,
        },
        {
            "focus": "Utilitários de Mapa",
            "drill": f"Rever 3 smokes e 2 pop-flashes essenciais em {match['map_slug'].title()} no servidor de treino.",
            "duration_min": 10,
        },
    ]

    summary = (
        f"Em {match['map_slug'].title()} ({match['score']}, {match['result']}), o teu Gap Score vs Pros foi "
        f"{match['overall_gap_score']}/100. O teu ponto forte foi {strengths[0].rstrip('.')} "
        f"e o maior potencial de ganho está em {weakest['pillar']} ({weakest['score']}/100)."
    )

    return {
        "match_id": match["match_id"],
        "player_name": match["player_name"],
        "map_slug": match["map_slug"],
        "overall_gap_score": match["overall_gap_score"],
        "source": "deterministic_engine",
        "summary_pt": summary,
        "what_you_did_well": strengths,
        "top_critical_mistakes": top_mistakes,
        "pro_comparison_insights": pro_insights,
        "training_plan": training_plan,
    }


async def analyze_match_with_ai(
    conn: sqlite3.Connection,
    match_id: int,
    player_name: str | None = None,
    force_refresh: bool = False,
) -> dict[str, Any] | None:
    """Generates structured match coaching report via LLM if configured (cached in DB to save tokens)."""
    dossier = build_match_ai_dossier(conn, match_id, player_name=player_name)
    if not dossier:
        return None

    resolved_player = str(dossier["match"]["player_name"] or "")
    if not force_refresh:
        cached_row = conn.execute(
            "SELECT payload_json FROM match_ai_analyses WHERE match_id = ? AND LOWER(player_name) = LOWER(?)",
            (match_id, resolved_player),
        ).fetchone()
        if cached_row:
            try:
                cached = json.loads(cached_row["payload_json"])
                cached["cached"] = True
                return cached
            except Exception:
                pass

    llm_result = await _call_llm_json(
        SYSTEM_PROMPT,
        json.dumps(dossier, ensure_ascii=False),
    )
    if llm_result and isinstance(llm_result, dict) and "summary_pt" in llm_result:
        report: dict[str, Any] = {
            "match_id": dossier["match"]["match_id"],
            "player_name": resolved_player,
            "map_slug": dossier["match"]["map_slug"],
            "overall_gap_score": dossier["match"]["overall_gap_score"],
            "source": "llm",
            "cached": False,
            "summary_pt": str(llm_result.get("summary_pt", "")),
            "what_you_did_well": list(llm_result.get("what_you_did_well", [])),
            "top_critical_mistakes": list(llm_result.get("top_critical_mistakes", []))[:5],
            "pro_comparison_insights": list(llm_result.get("pro_comparison_insights", [])),
            "training_plan": list(llm_result.get("training_plan", [])),
        }
    else:
        report = _deterministic_match_analysis(dossier)
        report["cached"] = False

    conn.execute(
        """
        INSERT INTO match_ai_analyses (match_id, player_name, source, payload_json, updated_at)
        VALUES (?, ?, ?, ?, datetime('now'))
        ON CONFLICT(match_id, player_name) DO UPDATE SET
            source = excluded.source,
            payload_json = excluded.payload_json,
            updated_at = datetime('now')
        """,
        (match_id, resolved_player, report["source"], json.dumps(report, ensure_ascii=False)),
    )
    return report


CHAT_SYSTEM_PROMPT = """Tu és um Coach Profissional de CS2 (FACEIT Nível 10 / Pro) a responder a uma pergunta do jogador sobre uma partida específica.
Usa APENAS os dados reais do dossiê JSON fornecido. Responde EXCLUSIVAMENTE em JSON válido em Português de Portugal (PT-PT):
{
  "answer_pt": "Resposta objetiva e prática baseada nos números e rondas do dossiê.",
  "referenced_rounds": [1, 4],
  "suggested_followups": ["Pergunta seguinte 1", "Pergunta seguinte 2"]
}"""


def _deterministic_chat_answer(dossier: dict[str, Any], question: str) -> dict[str, Any]:
    q = question.lower()
    match = dossier["match"]
    deltas = dossier["vs_pro_deltas"]
    mistakes = dossier["mistakes_by_round"]
    hotspots = dossier["hotspot_deaths"]
    rounds = dossier["rounds"]

    referenced_rounds: list[int] = []
    answer_parts: list[str] = []

    if any(k in q for k in ("erro", "err", "mal", "mistake", "melhor")):
        if mistakes:
            top = mistakes[:3]
            referenced_rounds = [m["round"] for m in top]
            items = "; ".join(f"R{m['round']} ({m['callout'] or 'Mapa'}): {m['description_pt']}" for m in top)
            answer_parts.append(f"Principais erros detetados em {match['map_slug'].title()}: {items}.")
        else:
            answer_parts.append("Não foram detetados erros críticos automáticos nesta partida.")
    elif any(k in q for k in ("util", "flash", "smoke", "molo", "granad")):
        u = deltas["util_per_round"]
        f = deltas["flash_assists"]
        answer_parts.append(
            f"Lançaste {u['you']} utilitários/ronda (Pro: {u['pro']}, delta {u['delta']:+}) e fizeste {f['you']} flash assists (Pro: {f['pro']})."
        )
    elif any(k in q for k in ("morri", "morte", "zona", "posic", "spot", "callout")):
        if hotspots:
            spots = ", ".join(f"{h['callout']} ({h['deaths']}x)" for h in hotspots)
            answer_parts.append(f"As zonas onde mais morreste foram: {spots}. Tenta variar o ângulo ou jogar com suporte.")
        else:
            answer_parts.append("Sem concentração anómala de mortes num único callout nesta demo.")
    elif any(k in q for k in ("aim", "adr", "hs", "kd", "tiro")):
        answer_parts.append(
            f"O teu ADR foi {deltas['adr']['you']} (Pro: {deltas['adr']['pro']}), K/D {deltas['kd']['you']} (Pro: {deltas['kd']['pro']}) e HS% {deltas['hs_pct']['you']}% (Pro: {deltas['hs_pct']['pro']}%)."
        )
    else:
        answer_parts.append(
            f"Em {match['map_slug'].title()} ({match['score']}, {match['result']}), o teu Gap Score vs Pros foi {match['overall_gap_score']}/100 "
            f"(ADR {deltas['adr']['you']} vs {deltas['adr']['pro']} Pro, K/D {deltas['kd']['you']} vs {deltas['kd']['pro']} Pro)."
        )
        if mistakes:
            referenced_rounds = [mistakes[0]["round"]]
            answer_parts.append(f"Destaque para a ronda {mistakes[0]['round']}: {mistakes[0]['description_pt']}")

    if not referenced_rounds and rounds:
        referenced_rounds = [rounds[0]["round"]]

    return {
        "match_id": match["match_id"],
        "question": question,
        "source": "deterministic_engine",
        "answer_pt": " ".join(answer_parts),
        "referenced_rounds": referenced_rounds,
        "suggested_followups": [
            "Quais foram os meus maiores erros nesta partida?",
            "Como esteve o meu uso de utilitários comparado com os Pros?",
            "Em que zona do mapa morri mais vezes?",
        ],
    }


async def answer_match_chat_question(
    conn: sqlite3.Connection,
    match_id: int,
    question: str,
    player_name: str | None = None,
) -> dict[str, Any] | None:
    """Interactive Q&A about a specific parsed match using its compact AI dossier."""
    dossier = build_match_ai_dossier(conn, match_id, player_name=player_name)
    if not dossier:
        return None

    llm_result = await _call_llm_json(
        CHAT_SYSTEM_PROMPT,
        json.dumps({"dossier": dossier, "question": question}, ensure_ascii=False),
    )
    if llm_result and isinstance(llm_result, dict) and "answer_pt" in llm_result:
        return {
            "match_id": dossier["match"]["match_id"],
            "question": question,
            "source": "llm",
            "answer_pt": str(llm_result.get("answer_pt", "")),
            "referenced_rounds": list(llm_result.get("referenced_rounds", [])),
            "suggested_followups": list(llm_result.get("suggested_followups", [])),
        }

    return _deterministic_chat_answer(dossier, question)
