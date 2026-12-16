import asyncio
import json
import sqlite3
from typing import Any, AsyncIterator

from app.analytics.trends import build_longitudinal_memory_block
from app.coaching.dossier import build_match_ai_dossier
from app.coaching.feedback_tuning import build_few_shot_examples_block, build_prompt_tuning_block
from app.config import settings
from app.services.ai_provider import _call_llm_json, stream_llm_text


MATCH_COACH_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "summary_pt": {"type": "STRING"},
        "what_you_did_well": {"type": "ARRAY", "items": {"type": "STRING"}},
        "top_critical_mistakes": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "round": {"type": "INTEGER"},
                    "callout": {"type": "STRING"},
                    "issue_pt": {"type": "STRING"},
                    "fix_pt": {"type": "STRING"},
                },
                "required": ["round", "callout", "issue_pt", "fix_pt"],
            },
        },
        "pro_comparison_insights": {"type": "ARRAY", "items": {"type": "STRING"}},
        "categories": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING"},
                    "status": {"type": "STRING", "enum": ["BOM", "MELHORAR", "CRÍTICO"]},
                    "summary_pt": {"type": "STRING"},
                    "tip_pt": {"type": "STRING"},
                },
                "required": ["name", "status", "summary_pt", "tip_pt"],
            },
        },
        "training_plan": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "focus": {"type": "STRING"},
                    "drill": {"type": "STRING"},
                    "duration_min": {"type": "INTEGER"},
                },
                "required": ["focus", "drill", "duration_min"],
            },
        },
    },
    "required": [
        "summary_pt",
        "what_you_did_well",
        "top_critical_mistakes",
        "pro_comparison_insights",
        "categories",
        "training_plan",
    ],
}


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
  "categories": [
    {"name": "Mira & Spray", "status": "BOM|MELHORAR|CRÍTICO", "summary_pt": "Resumo com números reais", "tip_pt": "Conselho prático"},
    {"name": "Economia & Compras", "status": "BOM|MELHORAR|CRÍTICO", "summary_pt": "Resumo de compras vs Pro", "tip_pt": "Conselho prático"},
    {"name": "Posicionamento & Openings", "status": "BOM|MELHORAR|CRÍTICO", "summary_pt": "Resumo de duelos iniciais", "tip_pt": "Conselho prático"},
    {"name": "Utilitários", "status": "BOM|MELHORAR|CRÍTICO", "summary_pt": "Resumo de smokes/flashes", "tip_pt": "Conselho prático"},
    {"name": "Trades & Clutches", "status": "BOM|MELHORAR|CRÍTICO", "summary_pt": "Resumo de jogo em equipa", "tip_pt": "Conselho prático"}
  ],
  "training_plan": [
    {"focus": "Área", "drill": "Exercício prático no CS2/Refrag", "duration_min": 15}
  ]
}"""


def _build_categories(dossier: dict[str, Any]) -> list[dict[str, str]]:
    deltas = dossier["vs_pro_deltas"]
    aim = dossier.get("aim_and_spray", {})
    econ_rounds = dossier.get("round_economy", [])

    hs_delta = float(deltas["hs_pct"]["delta"])
    acc = float(aim.get("accuracy_pct", 0.0))
    spray = float(aim.get("spray_accuracy_pct", 0.0))
    moving_pct = float(aim.get("moving_shots_pct", 0.0))
    ch_err = float(aim.get("avg_crosshair_error_deg", 0.0))
    ttd_ms = float(aim.get("avg_ttd_ms", 0.0))
    if moving_pct >= 28.0:
        mira_status = "CRÍTICO" if hs_delta < -5.0 else "MELHORAR"
    else:
        mira_status = "BOM" if (hs_delta >= -3.0 and acc >= 18.0) else ("MELHORAR" if hs_delta >= -12.0 else "CRÍTICO")
    mira_extra = f" | Counter-strafe falhado em {moving_pct}% dos tiros." if moving_pct >= 20.0 else ""
    if ch_err > 0:
        mira_extra += f" Crosshair Error: {ch_err}° | TTD: {ttd_ms}ms."
    mira_tip = (
        "Para antes de disparar (counter-strafe A/D) antes do 1º tiro de rifle."
        if moving_pct >= 25.0
        else "Treina counter-strafe e controlo dos primeiros 8 tiros de AK/M4 em DM."
    )

    eco_rounds = [r for r in econ_rounds if r.get("budget_tier") == "ECO"]
    force_rounds = [r for r in econ_rounds if r.get("budget_tier") == "FORCE_BUY"]
    econ_status = "BOM" if len(force_rounds) <= 5 else ("MELHORAR" if len(force_rounds) <= 8 else "CRÍTICO")

    open_delta = float(deltas["opening_success_pct"]["delta"])
    pos_status = "BOM" if open_delta >= -2.0 else ("MELHORAR" if open_delta >= -12.0 else "CRÍTICO")

    util_delta = float(deltas["util_per_round"]["delta"])
    util_status = "BOM" if util_delta >= -0.2 else ("MELHORAR" if util_delta >= -0.8 else "CRÍTICO")

    trade_delta = float(deltas["trade_pct"]["delta"])
    isolated_peeks = int(aim.get("isolated_peeks_count", 0))
    avg_spacing = float(aim.get("avg_teammate_spacing_units", 0.0))
    if isolated_peeks >= 5:
        team_status = "CRÍTICO" if trade_delta < -3.0 else "MELHORAR"
    else:
        team_status = "BOM" if trade_delta >= -2.0 else ("MELHORAR" if trade_delta >= -8.0 else "CRÍTICO")
    spacing_extra = f" | Spacing médio: {int(avg_spacing)}u ({isolated_peeks} peeks isolados)." if avg_spacing > 0 else ""

    return [
        {
            "name": "Mira & Spray",
            "status": mira_status,
            "summary_pt": f"HS {deltas['hs_pct']['you']}% (Pro {deltas['hs_pct']['pro']}%), Precisão {acc}% e Spray {spray}%.{mira_extra}",
            "tip_pt": mira_tip,
        },
        {
            "name": "Economia & Compras",
            "status": econ_status,
            "summary_pt": f"{len(econ_rounds)} rondas analisadas ({len(force_rounds)} Force Buys, {len(eco_rounds)} Ecos).",
            "tip_pt": "Alinha os force buys com o loss bonus da equipa para garantir Full Buy com utilitário.",
        },
        {
            "name": "Posicionamento & Openings",
            "status": pos_status,
            "summary_pt": f"Sucesso em Openings: {deltas['opening_success_pct']['you']}% vs {deltas['opening_success_pct']['pro']}% Pro.",
            "tip_pt": "Evita dry-peeks no início da ronda; pede flash ou joga em off-angle.",
        },
        {
            "name": "Utilitários",
            "status": util_status,
            "summary_pt": f"Média de {deltas['util_per_round']['you']} utilitários/ronda (Pro: {deltas['util_per_round']['pro']}).",
            "tip_pt": "Gasta smokes e molotovs cedo para negar espaço em vez de morrer com granadas.",
        },
        {
            "name": "Trades & Clutches",
            "status": team_status,
            "summary_pt": f"Taxa de trades/impacto {deltas['trade_pct']['you']}% vs {deltas['trade_pct']['pro']}% Pro.{spacing_extra}",
            "tip_pt": "Mantém distância de refrag (~1-2s, <650u) do entry fragger para garantir trocas.",
        },
    ]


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
    for lh in dossier.get("longitudinal_highlights", [])[:2]:
        pro_insights.append(lh)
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
        "categories": _build_categories(dossier),
        "training_plan": training_plan,
    }


async def analyze_match_with_ai(
    conn: sqlite3.Connection,
    match_id: int,
    player_name: str | None = None,
    force_refresh: bool = False,
) -> dict[str, Any] | None:
    """Generates structured match coaching report via LLM if configured (cached in DB to save tokens)."""
    dossier = await asyncio.to_thread(build_match_ai_dossier, conn, match_id, player_name)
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

    map_slug = str(dossier["match"]["map_slug"])
    tuning_block = build_prompt_tuning_block(conn, resolved_player, map_slug)
    few_shot_block = build_few_shot_examples_block(conn, resolved_player, map_slug)
    longitudinal = build_longitudinal_memory_block(
        conn, resolved_player, map_slug
    )
    llm_result = await _call_llm_json(
        SYSTEM_PROMPT + tuning_block + few_shot_block + longitudinal.get("prompt_block", ""),
        json.dumps(dossier, ensure_ascii=False),
        max_tokens=3200,
        response_schema=MATCH_COACH_RESPONSE_SCHEMA,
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
            "categories": list(llm_result.get("categories") or _build_categories(dossier)),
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
    dossier = await asyncio.to_thread(build_match_ai_dossier, conn, match_id, player_name)
    if not dossier:
        return None

    tuning_block = build_prompt_tuning_block(
        conn,
        str(dossier["match"]["player_name"] or ""),
        str(dossier["match"]["map_slug"]),
    )
    llm_result = await _call_llm_json(
        CHAT_SYSTEM_PROMPT + tuning_block,
        json.dumps({"dossier": dossier, "question": question}, ensure_ascii=False),
        model_override=settings.ai_fast_model.strip() or None,
        max_tokens=1024,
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


async def stream_match_chat_question(
    conn: sqlite3.Connection,
    match_id: int,
    question: str,
    player_name: str | None = None,
) -> AsyncIterator[str]:
    """Yields SSE-formatted JSON chunks for interactive match chat (with deterministic fallback)."""
    dossier = await asyncio.to_thread(build_match_ai_dossier, conn, match_id, player_name)
    if not dossier:
        yield f"data: {json.dumps({'error': 'Match not found'})}\n\n"
        return

    tuning_block = build_prompt_tuning_block(
        conn,
        str(dossier["match"]["player_name"] or ""),
        str(dossier["match"]["map_slug"]),
    )
    stream_prompt = (
        "Tu és um Coach Profissional de Counter-Strike 2. Responde diretamente em Português de Portugal (PT-PT) "
        "usando APENAS os números reais do dossiê JSON. Sê objetivo, prático e conciso."
        + tuning_block
    )

    emitted = False
    async for delta in stream_llm_text(
        stream_prompt,
        json.dumps({"dossier": dossier, "question": question}, ensure_ascii=False),
        model_override=settings.ai_fast_model.strip() or None,
        max_tokens=1024,
    ):
        emitted = True
        yield f"data: {json.dumps({'delta': delta}, ensure_ascii=False)}\n\n"

    if not emitted:
        det = _deterministic_chat_answer(dossier, question)
        yield f"data: {json.dumps({'delta': det['answer_pt']}, ensure_ascii=False)}\n\n"
        yield f"data: {json.dumps({'done': True, 'source': 'deterministic_engine', 'referenced_rounds': det['referenced_rounds']}, ensure_ascii=False)}\n\n"
        return

    yield f"data: {json.dumps({'done': True, 'source': 'llm'}, ensure_ascii=False)}\n\n"
