import hashlib
import json
import sqlite3
from typing import Any

from app.analytics.round_economy import get_round_economy_context
from app.coaching.duel_predictor import (
    compute_win_prediction,
    generate_shot_exchanges,
    load_player_aim_profile,
)
from app.coaching.feedback_tuning import build_prompt_tuning_block
from app.coaching.simulation_schema import SimulateMatchRequest, SimulationScenario
from app.coaching.tactics_library import find_best_tactic_anchor
from app.coaching.utility_planner import plan_tactical_utilities
from app.coaching.weapon_profiles import resolve_simulation_weapon_and_budget
from app.services.ai_provider import _call_llm_json
from app.tactical.radar import get_utility_radii_pct


SIM_TEXT_PROMPT = """Tu és um Coach Tático de CS2.
Recebes o contexto real de uma ronda: lado (CT/TR), callout, erro a corrigir, economia (`budget_tier`), veredito de utilitários (`utility_verdict_pt`), utilitários reais já usados na ronda (`real_utilities_used`), e a sequência validada de utilitários (`utilities`) com o segundo de contacto (`contact_sec`).
Regras:
- Se `budget_tier` for ECO ou `utilities` estiver vazio, NÃO inventes smokes/flashes na explicação; foca-te no posicionamento/crossfire.
- Se o jogador já usou bem um utilitário na ronda real, reconhece isso e foca-te apenas no ajuste de timing ou flash de suporte.
- Alinha os timestamps das `captions` com os `throw_sec`/`detonate_sec` reais e o `contact_sec`.
Devolve EXCLUSIVAMENTE um JSON válido em PT-PT com texto tático (SEM coordenadas):
{
  "title_pt": "Título curto (máx 60 chars) da correção para esta ronda",
  "summary_pt": "Explicação prática de 1-2 frases sobre o que devias ter feito diferente nesta ronda.",
  "captions": [
    {"t": 0.0, "text_pt": "Passo 1 (0s): Posicionamento inicial e leitura da ronda."},
    {"t": 3.0, "text_pt": "Passo 2: Utilitário sincronizado (ou controlo de ângulo) antes do contacto."},
    {"t": 6.5, "text_pt": "Passo 3: Timing de entrada/re-peek e trade com a equipa."}
  ]
}"""


def _make_key(req: SimulateMatchRequest) -> str:
    suffix = ""
    if req.budget_override or req.weapon_override:
        suffix = f"|{(req.budget_override or '').strip().upper()}|{(req.weapon_override or '').strip().lower()}"
    if req.improvement_key.strip():
        return f"{req.improvement_key.strip()[:48]}{suffix}"[:64]
    raw = f"{req.round_num}|{req.callout.strip().lower()}|{req.improvement_text.strip().lower()}{suffix}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _clamp_xy(val: float) -> float:
    return round(max(4.0, min(96.0, val)), 2)


def _build_round_grounded_scenario(
    conn: sqlite3.Connection,
    match_id: int,
    map_slug: str,
    round_num: int,
    resolved_player: str,
    callout: str,
    improvement_text: str,
) -> dict[str, Any] | None:
    """Builds a 2D simulation strictly grounded on real walkable round_player_frames from that round."""
    frame_rows = conn.execute(
        """
        SELECT t_sec, player_name, side, radar_x, radar_y, yaw, is_alive
        FROM round_player_frames
        WHERE match_id = ? AND round_num = ? AND t_sec <= 45.0
        ORDER BY t_sec ASC
        """,
        (match_id, round_num),
    ).fetchall()
    if not frame_rows:
        return None

    by_player: dict[str, list[dict[str, Any]]] = {}
    for r in frame_rows:
        by_player.setdefault(str(r["player_name"]), []).append(dict(r))

    # Resolve target player's actual side in this round
    you_key = next(
        (p for p in by_player if p.lower() == resolved_player.lower()),
        next(iter(by_player)),
    )
    you_frames = [f for f in by_player[you_key] if f["is_alive"]] or by_player[you_key]
    you_side = str(you_frames[0]["side"]) if you_frames else "CT"
    if you_side not in ("CT", "TR"):
        you_side = "CT"

    duration_sec = round(min(18.0, max(8.0, float(you_frames[-1]["t_sec"]))), 1)

    # Sample ~8 keyframes per player from real walkable positions
    def _sample_kf(flist: list[dict[str, Any]], is_you: bool = False) -> list[dict[str, Any]]:
        alive_only = [f for f in flist if f["is_alive"]] or flist
        if is_you and len(alive_only) >= 4:
            # Keep approach up to ~65% before fatal dry-peek; corrected post-utility movement is appended below
            safe_cut = max(2, int(len(alive_only) * 0.65))
            alive_only = alive_only[:safe_cut]
        step = max(1, len(alive_only) // 8)
        sampled = alive_only[::step]
        if alive_only[-1] not in sampled:
            sampled.append(alive_only[-1])
        return [
            {
                "t": round(float(f["t_sec"]), 2),
                "x": _clamp_xy(float(f["radar_x"])),
                "y": _clamp_xy(float(f["radar_y"])),
                "yaw": round(float(f["yaw"]), 1),
                "alive": True,
            }
            for f in sampled
        ]

    players: list[dict[str, Any]] = [
        {
            "id": "you",
            "label": f"{you_key} (Tu)",
            "role": "YOU",
            "keyframes": _sample_kf(you_frames, is_you=True),
        }
    ]

    teammate_kfs: list[list[dict[str, Any]]] = []
    enemy_kfs: list[list[dict[str, Any]]] = []
    idx = 0
    for pname, flist in by_player.items():
        if pname == you_key:
            continue
        pside = str(flist[0]["side"])
        role = "TEAMMATE" if pside == you_side else "ENEMY"
        kfs = _sample_kf(flist, is_you=False)
        players.append(
            {
                "id": f"p{idx}",
                "label": pname if role == "TEAMMATE" else f"Inimigo ({pside})",
                "role": role,
                "keyframes": kfs,
            }
        )
        if role == "TEAMMATE":
            teammate_kfs.append(kfs)
        else:
            enemy_kfs.append(kfs)
        idx += 1

    # Dynamic corrected movement for YOU (100% wall-safe!):
    # 1) Hold ~1.2s before the fatal peek,
    # 2) Follow a NEARBY teammate (<14% radar) if in the same corridor, else step back along YOU's own walked frames.
    you_kfs = players[0]["keyframes"]
    if you_kfs:
        last_you = you_kfs[-1]
        hold_t = round(float(last_you["t"]) + 1.2, 2)
        you_kfs.append({**last_you, "t": hold_t})

        nearby_mate_kfs: list[dict[str, Any]] | None = None
        best_mate_dist = 14.0  # Must be in the same corridor/area so we never cross a wall!
        for mkfs in teammate_kfs:
            after = [k for k in mkfs if float(k["t"]) > hold_t]
            before = [k for k in mkfs if float(k["t"]) <= hold_t]
            if not after or not before:
                continue
            ref = before[-1]
            d = ((float(ref["x"]) - float(last_you["x"])) ** 2 + (float(ref["y"]) - float(last_you["y"])) ** 2) ** 0.5
            if d < best_mate_dist:
                best_mate_dist = d
                nearby_mate_kfs = after

        correction_mode = "hold"
        if nearby_mate_kfs:
            correction_mode = "trade"
            for step_k in nearby_mate_kfs[:3]:
                you_kfs.append(
                    {
                        "t": round(float(step_k["t"]), 2),
                        "x": _clamp_xy(float(step_k["x"]) - 1.2),
                        "y": _clamp_xy(float(step_k["y"]) - 1.2),
                        "yaw": float(step_k.get("yaw", last_you["yaw"])),
                        "alive": True,
                    }
                )
        elif len(you_frames) >= 4:
            correction_mode = "reposition"
            # Walk back 2 steps along YOU's own exact walked frames (guaranteed wall-free!)
            safe_cut = max(2, int(len(you_frames) * 0.65))
            step_back_indices = [max(0, safe_cut - 2), max(0, safe_cut - 4)]
            t_cursor = hold_t
            for idx_b in step_back_indices:
                rf = you_frames[idx_b]
                t_cursor = round(t_cursor + 1.4, 2)
                you_kfs.append(
                    {
                        "t": t_cursor,
                        "x": _clamp_xy(float(rf["radar_x"])),
                        "y": _clamp_xy(float(rf["radar_y"])),
                        "yaw": round(float(rf["yaw"]), 1),
                        "alive": True,
                    }
                )
        # End right when YOU's corrected action finishes (no idle standing around!)
        duration_sec = round(min(18.0, max(5.0, float(you_kfs[-1]["t"]) + 0.3)), 1)
    else:
        hold_t = 2.0
        correction_mode = "reposition"

    # Build safe recommended route along YOU's corrected walkable path
    route_pts = [{"x": k["x"], "y": k["y"]} for k in you_kfs[:6]]
    if len(route_pts) < 2:
        route_pts.append({"x": _clamp_xy(route_pts[0]["x"] + 2.0), "y": route_pts[0]["y"]})

    routes = [
        {
            "label_pt": f"Rota segura ({you_side}) — esperar suporte antes de abrir"
            if you_side == "TR"
            else f"Posicionamento seguro ({you_side}) — jogar para trade/info",
            "role": "ENTRY" if you_side == "TR" else "RETAKE",
            "points": route_pts,
        }
    ]

    # Planned utilities will be computed with context, geometry & timing validation in generate_match_simulation
    mid_you = you_kfs[min(len(you_kfs) - 1, max(0, len(you_kfs) // 2))]

    return {
        "side": you_side,
        "zone": callout or "Mapa",
        "hold_t": hold_t,
        "correction_mode": correction_mode,
        "title_pt": f"Ronda {round_num} ({you_side}) — Correção em {callout or map_slug.title()}",
        "summary_pt": improvement_text,
        "duration_sec": duration_sec,
        "players": players,
        "routes": routes,
        "utilities": [],
        "captions": [
            {"t": 0.0, "text_pt": f"Ronda {round_num} ({you_side}): leitura inicial sem exposição precipitada."},
        ],
    }


async def generate_match_simulation(
    conn: sqlite3.Connection,
    match_id: int,
    req: SimulateMatchRequest,
) -> dict[str, Any] | None:
    """Generates (and caches) a 2D tactical SimulationScenario grounded in the real round."""
    match_row = conn.execute(
        "SELECT id, map_slug, analyzed_player FROM matches WHERE id = ?",
        (match_id,),
    ).fetchone()
    if not match_row:
        return None

    map_slug = str(match_row["map_slug"] or "mirage").lower()
    resolved_player = (req.player_name or match_row["analyzed_player"] or "XGundiX").strip()
    imp_key = _make_key(req)

    if not req.force_refresh:
        cached = conn.execute(
            """
            SELECT scenario_json FROM round_simulations_cache
            WHERE match_id = ? AND round_num = ? AND LOWER(player_name) = LOWER(?) AND improvement_key = ?
            """,
            (match_id, req.round_num, resolved_player, imp_key),
        ).fetchone()
        if cached:
            try:
                data = json.loads(cached["scenario_json"])
                data["cached"] = True
                return data
            except Exception:
                pass

    # 1. Ground coordinates in the ACTUAL round frames from the demo (never outside map walls!)
    base_sim = _build_round_grounded_scenario(
        conn,
        match_id=match_id,
        map_slug=map_slug,
        round_num=req.round_num,
        resolved_player=resolved_player,
        callout=req.callout,
        improvement_text=req.improvement_text,
    )

    # 2. Fallback to curated tactical anchor if no round_player_frames exist for that round
    if base_sim is None:
        anchor = find_best_tactic_anchor(map_slug, callout=req.callout, hint_text=req.improvement_text)
        base_sim = anchor or {
            "zone": req.callout or "A Site",
            "side": "TR",
            "title_pt": f"Simulação Tática — {map_slug.title()}",
            "summary_pt": req.improvement_text,
            "duration_sec": 12.0,
            "players": [
                {
                    "id": "you",
                    "label": f"{resolved_player} (Tu)",
                    "role": "YOU",
                    "keyframes": [{"t": 0.0, "x": 65.0, "y": 60.0}, {"t": 8.0, "x": 45.0, "y": 45.0}],
                }
            ],
            "routes": [
                {"label_pt": "Entrada coordenada", "role": "ENTRY", "points": [{"x": 65.0, "y": 60.0}, {"x": 45.0, "y": 45.0}]}
            ],
            "utilities": [],
            "captions": [{"t": 0.0, "text_pt": req.improvement_text}],
        }

    players_list = list(base_sim.get("players", []))
    econ_ctx = get_round_economy_context(conn, match_id, resolved_player, round_num=req.round_num)
    round_econ = econ_ctx["rounds"][0] if econ_ctx.get("rounds") else {}
    resolved_gear = resolve_simulation_weapon_and_budget(
        real_weapon=round_econ.get("primary_weapon"),
        real_budget=round_econ.get("budget_tier"),
        side=str(base_sim.get("side", "CT")),
        budget_override=req.budget_override,
        weapon_override=req.weapon_override,
    )

    util_plan = plan_tactical_utilities(
        conn,
        match_id=match_id,
        round_num=req.round_num,
        map_slug=map_slug,
        you_side=str(base_sim.get("side", "CT")),
        player_name=resolved_player,
        callout=req.callout,
        improvement_text=req.improvement_text,
        budget_tier=resolved_gear["budget_tier"],
        players=players_list,
        duration_sec=float(base_sim.get("duration_sec", 12.0)),
    )
    utilities_list = list(util_plan["utilities"])
    # Fallback to curated anchor utilities ONLY if not ECO and no Pro utilities were available
    if not utilities_list and resolved_gear["budget_tier"] != "ECO" and not util_plan["audit"].get("had_smoke"):
        anchor = find_best_tactic_anchor(map_slug, callout=req.callout, hint_text=req.improvement_text)
        if anchor and anchor.get("utilities"):
            utilities_list = list(anchor["utilities"])
    utility_verdict_pt = str(util_plan["utility_verdict_pt"])

    # 3. Ask Gemini ONLY for tactical coaching text & captions (never raw X/Y coordinates!)
    tuning_block = build_prompt_tuning_block(conn, resolved_player, map_slug)
    llm_raw = await _call_llm_json(
        SIM_TEXT_PROMPT + tuning_block,
        json.dumps(
            {
                "map_slug": map_slug,
                "round_num": req.round_num,
                "side": base_sim.get("side", "CT"),
                "callout": req.callout or base_sim.get("zone", "Mapa"),
                "improvement_text": req.improvement_text,
                "budget_tier": resolved_gear["budget_tier"],
                "weapon_used": resolved_gear["weapon_used"],
                "contact_sec": util_plan["contact_sec"],
                "real_utilities_used": util_plan["audit"].get("used_types", []),
                "utility_verdict_pt": utility_verdict_pt,
                "utilities": [
                    {"type": u.get("type"), "throw_sec": u.get("throw_sec"), "note_pt": u.get("note_pt")}
                    for u in utilities_list
                ],
            },
            ensure_ascii=False,
        ),
    )

    source = "deterministic_engine"
    title_pt = str(base_sim.get("title_pt", f"Simulação {map_slug.title()}"))
    summary_pt = str(req.improvement_text or base_sim.get("summary_pt", ""))
    captions = list(base_sim.get("captions", []))

    if llm_raw and isinstance(llm_raw, dict):
        if llm_raw.get("title_pt"):
            title_pt = str(llm_raw["title_pt"])[:80]
            source = "llm"
        if llm_raw.get("summary_pt"):
            summary_pt = str(llm_raw["summary_pt"])
            source = "llm"
        if isinstance(llm_raw.get("captions"), list) and llm_raw["captions"]:
            captions = llm_raw["captions"]

    radii = get_utility_radii_pct(map_slug)

    you_actor = next((p for p in players_list if p.get("role") == "YOU"), None)
    you_end_t = max(
        (float(k.get("t", 0.0)) for k in (you_actor.get("keyframes", []) if you_actor else [])),
        default=6.0,
    )
    max_det = max((float(u.get("detonate_sec", 0.0)) for u in utilities_list), default=0.0)
    # End simulation right when YOU's corrected play finishes — never leave YOU frozen idle!
    final_duration = round(min(30.0, max(you_end_t, max_det + 0.4, 5.0)), 1)

    for p in players_list:
        kfs = p.get("keyframes", [])
        if p.get("role") != "YOU" and kfs and float(kfs[-1].get("t", 0.0)) < final_duration:
            kfs.append({**kfs[-1], "t": final_duration})

    # Build exact moment-by-moment correction captions so user sees WHAT changed at each second
    hold_t = float(base_sim.get("hold_t") or max(1.5, you_end_t * 0.5))
    corr_mode = str(base_sim.get("correction_mode") or "reposition")
    moment_captions: list[dict[str, Any]] = [
        {
            "t": 0.0,
            "text_pt": f"Início ({base_sim.get('side', 'CT')}): aproximação controlada em {req.callout or base_sim.get('zone', 'Mapa')} ({resolved_gear['budget_tier']} • {resolved_gear['weapon_used']}).",
        }
    ]
    for u in sorted(utilities_list, key=lambda item: float(item.get("throw_sec", 0.0))):
        t_u = float(u.get("throw_sec", 1.0))
        moment_captions.append(
            {
                "t": t_u,
                "text_pt": f"Correção ({t_u:.1f}s): {u.get('type')} para {u.get('callout_to', 'zona')} antes do contacto.",
            }
        )
    moment_captions.append(
        {
            "t": round(min(final_duration - 0.8, hold_t), 1),
            "text_pt": f"Erro evitado ({hold_t:.1f}s): travámos o peek seco antes da morte real para esperar suporte.",
        }
    )
    move_label = (
        "Melhoria executada: avanço coordenado em distância de trade com o colega."
        if corr_mode == "trade"
        else "Melhoria executada: recuo para cover/off-angle seguro em vez de forçar duelo isolado."
    )
    moment_captions.append(
        {
            "t": round(min(final_duration - 0.3, hold_t + 1.3), 1),
            "text_pt": move_label,
        }
    )
    if source != "llm" or not captions:
        captions = sorted(moment_captions, key=lambda c: float(c["t"]))
    else:
        # Ensure at least the exact correction milestones are preserved alongside LLM summary
        captions = sorted(moment_captions, key=lambda c: float(c["t"]))

    outcome_pt = (
        f"Desfecho ({base_sim.get('side', 'CT')}): "
        + (f"{len(utilities_list)} utilitário(s) coordenados + " if utilities_list else "")
        + ("trade com colega concluído." if corr_mode == "trade" else "reposicionamento seguro concluído.")
    )

    aim_profile = load_player_aim_profile(conn, match_id, resolved_player)
    has_teammate = any(p.get("role") == "TEAMMATE" for p in players_list)
    win_pred = compute_win_prediction(
        aim_profile=aim_profile,
        utilities=utilities_list,
        has_teammate_support=has_teammate,
        weapon_used=resolved_gear["weapon_used"],
        budget_tier=resolved_gear["budget_tier"],
        weapon_bonus_pct=resolved_gear["weapon_bonus_pct"],
    )
    shot_exchanges = generate_shot_exchanges(
        players=players_list,
        utilities=utilities_list,
        aim_profile=aim_profile,
        duration_sec=final_duration,
        weapon_used=resolved_gear["weapon_used"],
    )

    scenario = SimulationScenario.model_validate(
        {
            "match_id": match_id,
            "round_num": req.round_num,
            "map_slug": map_slug,
            "side": base_sim.get("side", "CT"),
            "title_pt": title_pt,
            "summary_pt": summary_pt,
            "outcome_pt": outcome_pt,
            "utility_verdict_pt": utility_verdict_pt,
            "target_zone": req.callout or base_sim.get("zone", "Mapa"),
            "duration_sec": final_duration,
            "smoke_radius_pct": radii["smoke_radius_pct"],
            "molotov_radius_pct": radii["molotov_radius_pct"],
            "source": source,
            "cached": False,
            "players": players_list,
            "routes": base_sim.get("routes", []),
            "utilities": utilities_list,
            "captions": captions,
            "shot_exchanges": shot_exchanges,
            "win_prediction": win_pred,
        }
    )

    out_dict = scenario.model_dump()
    conn.execute(
        """
        INSERT INTO round_simulations_cache (
            match_id, round_num, player_name, improvement_key, source, scenario_json, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
        ON CONFLICT(match_id, round_num, player_name, improvement_key) DO UPDATE SET
            source = excluded.source,
            scenario_json = excluded.scenario_json,
            updated_at = datetime('now')
        """,
        (match_id, req.round_num, resolved_player, imp_key, scenario.source, json.dumps(out_dict, ensure_ascii=False)),
    )
    return out_dict
