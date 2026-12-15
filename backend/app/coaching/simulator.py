import hashlib
import json
import sqlite3
from typing import Any

from app.analytics.pro_utilities import list_pro_real_utilities
from app.analytics.round_economy import get_round_economy_context
from app.coaching.duel_predictor import (
    compute_win_prediction,
    generate_shot_exchanges,
    load_player_aim_profile,
)
from app.coaching.simulation_schema import SimulateMatchRequest, SimulationScenario
from app.coaching.tactics_library import find_best_tactic_anchor
from app.coaching.weapon_profiles import resolve_simulation_weapon_and_budget
from app.services.ai_provider import _call_llm_json
from app.tactical.radar import get_utility_radii_pct


SIM_TEXT_PROMPT = """Tu és um Coach Tático de CS2.
Recebes o contexto real de uma ronda (lado CT ou TR, callout, erro a corrigir, e utilitários recomendados).
Devolve EXCLUSIVAMENTE um JSON válido em PT-PT com texto tático (SEM coordenadas):
{
  "title_pt": "Título curto (máx 60 chars) da correção para esta ronda",
  "summary_pt": "Explicação prática de 1-2 frases sobre o que devias ter feito diferente nesta ronda.",
  "captions": [
    {"t": 0.0, "text_pt": "Passo 1 (0s): Posicionamento inicial e preparação."},
    {"t": 3.0, "text_pt": "Passo 2 (3s): Utilitário a lançar antes do contacto."},
    {"t": 6.5, "text_pt": "Passo 3 (6.5s): Timing de entrada/re-peek e trade com a equipa."}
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
    def _sample_kf(flist: list[dict[str, Any]], stop_early_for_safety: bool = False) -> list[dict[str, Any]]:
        alive_only = [f for f in flist if f["is_alive"]] or flist
        # For YOU, stop before the final fatal over-peek (keep first ~75% of movement, then hold/reposition)
        if stop_early_for_safety and len(alive_only) >= 4:
            safe_cut = max(2, int(len(alive_only) * 0.72))
            alive_only = alive_only[:safe_cut]
        step = max(1, len(alive_only) // 8)
        sampled = alive_only[::step]
        if alive_only[-1] not in sampled:
            sampled.append(alive_only[-1])
        kfs = [
            {
                "t": round(float(f["t_sec"]), 2),
                "x": _clamp_xy(float(f["radar_x"])),
                "y": _clamp_xy(float(f["radar_y"])),
                "yaw": round(float(f["yaw"]), 1),
                "alive": True,
            }
            for f in sampled
        ]
        if stop_early_for_safety and kfs and kfs[-1]["t"] < duration_sec:
            kfs.append({**kfs[-1], "t": duration_sec})
        return kfs

    players: list[dict[str, Any]] = [
        {
            "id": "you",
            "label": f"{you_key} (Tu)",
            "role": "YOU",
            "keyframes": _sample_kf(you_frames, stop_early_for_safety=True),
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
        kfs = _sample_kf(flist, stop_early_for_safety=False)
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

    # Build safe recommended route along YOU's real walkable path
    you_kfs = players[0]["keyframes"]
    route_pts = [{"x": k["x"], "y": k["y"]} for k in you_kfs[:5]]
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

    # Select REAL Pro utilities from pro_real_utilities and sync throw_sec/from_xy to actual actor positions
    mid_you = you_kfs[min(len(you_kfs) - 1, max(0, len(you_kfs) // 2))]
    callout_lower = callout.lower().strip()
    utilities: list[dict[str, Any]] = []
    friendly_actors = [p for p in players if p["role"] in ("YOU", "TEAMMATE")]

    for utype, dur_t in (("SMOKE", 13.0), ("FLASH", 2.0), ("MOLOTOV", 7.0)):
        candidates = list_pro_real_utilities(conn, map_slug, side=you_side, utility_type=utype, limit=25)
        if not candidates:
            continue
        def _score_util(u: dict[str, Any]) -> float:
            d_from = ((float(u["from_x"]) - mid_you["x"]) ** 2 + (float(u["from_y"]) - mid_you["y"]) ** 2) ** 0.5
            callout_bonus = -25.0 if (callout_lower and callout_lower in str(u.get("callout_to", "")).lower()) else 0.0
            usage_bonus = -min(12.0, float(u.get("usage_count", 1)) * 2.0)
            return d_from + callout_bonus + usage_bonus

        best = min(candidates, key=_score_util)
        bx, by = float(best["from_x"]), float(best["from_y"])

        # Find the friendly actor & keyframe closest to the Pro throw position so the grenade leaves the dot's hand
        best_actor = friendly_actors[0]
        best_kf = best_actor["keyframes"][0]
        best_d = 999999.0
        for actor in friendly_actors:
            for kf in actor["keyframes"]:
                d = ((float(kf["x"]) - bx) ** 2 + (float(kf["y"]) - by) ** 2) ** 0.5
                if d < best_d:
                    best_d = d
                    best_actor = actor
                    best_kf = kf

        sync_throw_sec = round(float(best_kf["t"]), 1)
        sync_from_x = _clamp_xy(float(best_kf["x"]))
        sync_from_y = _clamp_xy(float(best_kf["y"]))
        c_from = best.get("callout_from") or "Posição Pro"
        c_to = best.get("callout_to") or callout or "Choke Point"
        uses = int(best.get("usage_count") or 1)
        utilities.append(
            {
                "type": utype,
                "thrower_label": best_actor["label"],
                "throw_type": best.get("throw_type") or "Pro Demo",
                "callout_from": c_from,
                "callout_to": c_to,
                "from_x": sync_from_x,
                "from_y": sync_from_y,
                "to_x": _clamp_xy(float(best["to_x"])),
                "to_y": _clamp_xy(float(best["to_y"])),
                "throw_sec": sync_throw_sec,
                "detonate_sec": round(sync_throw_sec + 1.5, 1),
                "duration_sec": dur_t,
                "note_pt": f"{utype.title()} Pro: {c_from} → {c_to} ({uses}x em demos Pro)",
            }
        )

    # Fallback to curated real tactical anchor utilities if no Pro utilities extracted yet for this map/side
    if not utilities:
        anchor = find_best_tactic_anchor(map_slug, callout=callout, hint_text=improvement_text)
        if anchor and anchor.get("utilities"):
            utilities = list(anchor["utilities"])

    return {
        "side": you_side,
        "zone": callout or "Mapa",
        "title_pt": f"Ronda {round_num} ({you_side}) — Correção em {callout or map_slug.title()}",
        "summary_pt": improvement_text,
        "duration_sec": duration_sec,
        "players": players,
        "routes": routes,
        "utilities": utilities,
        "captions": [
            {"t": 0.0, "text_pt": f"Ronda {round_num} ({you_side}): mantém posição segura sem peek seco."},
            {"t": 1.2, "text_pt": "Lança smoke para negar visão antes de disputar a zona."},
            {"t": max(2.7, round(mid_you["t"] * 0.7 + 1.2, 1)), "text_pt": "Abre apenas após a flash de suporte ou joga para trade."},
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

    # 3. Ask Gemini ONLY for tactical coaching text & captions (never raw X/Y coordinates!)
    llm_raw = await _call_llm_json(
        SIM_TEXT_PROMPT,
        json.dumps(
            {
                "map_slug": map_slug,
                "round_num": req.round_num,
                "side": base_sim.get("side", "CT"),
                "callout": req.callout or base_sim.get("zone", "Mapa"),
                "improvement_text": req.improvement_text,
                "utilities": [u.get("note_pt") for u in base_sim.get("utilities", [])],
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
    players_list = list(base_sim.get("players", []))
    utilities_list = list(base_sim.get("utilities", []))

    max_det = max((float(u.get("detonate_sec", 0.0)) for u in utilities_list), default=4.0)
    max_kf = max(
        (float(k.get("t", 0.0)) for p in players_list for k in p.get("keyframes", [])),
        default=8.0,
    )
    final_duration = round(min(45.0, max(float(base_sim.get("duration_sec", 12.0)), max_kf, max_det + 4.0, 10.0)), 1)

    for p in players_list:
        kfs = p.get("keyframes", [])
        if kfs and float(kfs[-1].get("t", 0.0)) < final_duration:
            kfs.append({**kfs[-1], "t": final_duration})

    outcome_pt = (
        f"Desfecho ({base_sim.get('side', 'CT')}): "
        + (f"{len(utilities_list)} utilitário(s) coordenados + " if utilities_list else "")
        + "posicionamento seguro garantido sem over-peek."
    )

    aim_profile = load_player_aim_profile(conn, match_id, resolved_player)
    has_teammate = any(p.get("role") == "TEAMMATE" for p in players_list)
    econ_ctx = get_round_economy_context(conn, match_id, resolved_player, round_num=req.round_num)
    round_econ = econ_ctx["rounds"][0] if econ_ctx.get("rounds") else {}
    resolved_gear = resolve_simulation_weapon_and_budget(
        real_weapon=round_econ.get("primary_weapon"),
        real_budget=round_econ.get("budget_tier"),
        side=str(base_sim.get("side", "CT")),
        budget_override=req.budget_override,
        weapon_override=req.weapon_override,
    )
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
