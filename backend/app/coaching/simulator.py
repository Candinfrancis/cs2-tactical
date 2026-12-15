import hashlib
import json
import sqlite3
from typing import Any

from app.coaching.simulation_schema import SimulateMatchRequest, SimulationScenario
from app.coaching.tactics_library import find_best_tactic_anchor
from app.services.ai_provider import _call_llm_json


SIM_SYSTEM_PROMPT = """Tu és um Coach Tático de CS2.
Recebes uma melhoria específica de uma partida e uma jogada âncora com coordenadas reais (0..100) do radar.
Devolve EXCLUSIVAMENTE um JSON válido em PT-PT com:
{
  "title_pt": "Título curto da simulação",
  "summary_pt": "Resumo de 1-2 frases sobre como corrigir o erro",
  "target_zone": "Zona alvo",
  "side": "TR" ou "CT",
  "duration_sec": 14.0,
  "players": [{"id":"you","label":"Tu","role":"YOU","keyframes":[{"t":0,"x":70,"y":60,"yaw":180}]}],
  "routes": [{"label_pt":"Rota","role":"ENTRY","points":[{"x":70,"y":60},{"x":57,"y":74}]}],
  "utilities": [{"type":"SMOKE"|"FLASH"|"MOLOTOV","thrower_label":"Suporte","from_x":75,"from_y":60,"to_x":45,"to_y":80,"throw_sec":1.0,"detonate_sec":3.0,"duration_sec":14.0,"note_pt":"..."}],
  "captions": [{"t":0.0,"text_pt":"..."}]
}
Mantém todas as coordenadas x,y entre 5 e 95 perto dos pontos da jogada âncora para não sair das paredes do mapa."""


def _make_key(req: SimulateMatchRequest) -> str:
    if req.improvement_key.strip():
        return req.improvement_key.strip()[:64]
    raw = f"{req.round_num}|{req.callout.strip().lower()}|{req.improvement_text.strip().lower()}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


async def generate_match_simulation(
    conn: sqlite3.Connection,
    match_id: int,
    req: SimulateMatchRequest,
) -> dict[str, Any] | None:
    """Generates (and caches) a 2D tactical SimulationScenario for a specific match improvement."""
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

    anchor = find_best_tactic_anchor(map_slug, callout=req.callout, hint_text=req.improvement_text)
    if not anchor:
        anchor = {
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

    # Try tailoring with Gemini (low-token prompt with anchor)
    llm_payload = {
        "map_slug": map_slug,
        "round_num": req.round_num,
        "callout": req.callout,
        "improvement_text": req.improvement_text,
        "anchor_play": anchor,
    }
    llm_raw = await _call_llm_json(SIM_SYSTEM_PROMPT, json.dumps(llm_payload, ensure_ascii=False))

    scenario: SimulationScenario | None = None
    if llm_raw and isinstance(llm_raw, dict):
        try:
            scenario = SimulationScenario.model_validate(
                {
                    "match_id": match_id,
                    "round_num": req.round_num,
                    "map_slug": map_slug,
                    "side": llm_raw.get("side") or anchor.get("side", "TR"),
                    "title_pt": llm_raw.get("title_pt") or anchor.get("title_pt", "Simulação Tática"),
                    "summary_pt": llm_raw.get("summary_pt") or req.improvement_text,
                    "target_zone": llm_raw.get("target_zone") or req.callout or anchor.get("zone", "Mapa"),
                    "duration_sec": float(llm_raw.get("duration_sec") or anchor.get("duration_sec", 14.0)),
                    "source": "llm",
                    "cached": False,
                    "players": llm_raw.get("players") or anchor.get("players", []),
                    "routes": llm_raw.get("routes") or anchor.get("routes", []),
                    "utilities": llm_raw.get("utilities") or anchor.get("utilities", []),
                    "captions": llm_raw.get("captions") or anchor.get("captions", []),
                }
            )
        except Exception:
            scenario = None

    if scenario is None:
        base_captions = list(anchor.get("captions", []))
        if req.improvement_text:
            base_captions.insert(0, {"t": 0.0, "text_pt": f"Foco: {req.improvement_text}"})
        scenario = SimulationScenario.model_validate(
            {
                "match_id": match_id,
                "round_num": req.round_num,
                "map_slug": map_slug,
                "side": anchor.get("side", "TR"),
                "title_pt": anchor.get("title_pt", f"Simulação {map_slug.title()}"),
                "summary_pt": req.improvement_text or anchor.get("summary_pt", ""),
                "target_zone": req.callout or anchor.get("zone", "Mapa"),
                "duration_sec": float(anchor.get("duration_sec", 14.0)),
                "source": "deterministic_engine",
                "cached": False,
                "players": anchor.get("players", []),
                "routes": anchor.get("routes", []),
                "utilities": anchor.get("utilities", []),
                "captions": base_captions,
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
