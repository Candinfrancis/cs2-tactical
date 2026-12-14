from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from app.config import settings
from app.db import get_db
from app.models import (
    CommandRequest,
    CommandResponse,
    EconomyRequest,
    GsiPayload,
    GsiStateOut,
    SideType,
    WsEvent,
)
from app.services.command_resolver import resolve_local_command
from app.services.economy import build_economy_recommendation
from app.ws import ws_manager


router = APIRouter(tags=["Live Copilot, GSI & WebSockets"])

_latest_gsi_state = GsiStateOut(active=False)


def _normalize_cs2_map_name(raw_name: str | None) -> str | None:
    if not raw_name:
        return None
    name = raw_name.lower().strip()
    if name.startswith("de_"):
        name = name[3:]
    return name


def _normalize_team(raw_team: str | None) -> SideType | None:
    if not raw_team:
        return None
    t = raw_team.upper().strip()
    if t == "CT":
        return "CT"
    if t in ("T", "TR"):
        return "TR"
    return None


@router.get("/api/gsi/state", response_model=GsiStateOut)
def get_latest_gsi_state() -> GsiStateOut:
    return _latest_gsi_state


@router.post("/api/gsi", response_model=GsiStateOut)
async def receive_gsi_webhook(payload: GsiPayload) -> GsiStateOut:
    """
    Official Valve CS2 Game State Integration (GSI) receiver.
    100% anti-cheat safe: receives JSON pushed by CS2 over localhost HTTP.
    """
    global _latest_gsi_state

    token = (payload.auth or {}).get("token")
    if settings.cs2_gsi_auth_token and token != settings.cs2_gsi_auth_token:
        raise HTTPException(status_code=401, detail="Invalid GSI auth token")

    map_info = payload.map or {}
    round_info = payload.round or {}
    player_info = payload.player or {}
    player_state = player_info.get("state") or {}

    map_slug = _normalize_cs2_map_name(map_info.get("name"))
    side = _normalize_team(player_info.get("team"))
    round_phase = round_info.get("phase")
    money = player_state.get("money")
    armor = player_state.get("armor")
    helmet = bool(player_state.get("helmet", False))
    defusekit = bool(player_state.get("defusekit", False))

    team_ct = map_info.get("team_ct") or {}
    team_t = map_info.get("team_t") or {}
    score_ct = int(team_ct.get("score", 0))
    score_t = int(team_t.get("score", 0))
    round_number = int(map_info.get("round", score_ct + score_t)) + 1

    score_us = score_ct if side == "CT" else score_t
    score_them = score_t if side == "CT" else score_ct
    my_team_obj = team_ct if side == "CT" else team_t
    loss_bonus_level = min(max(int(my_team_obj.get("consecutive_round_losses", 0)), 0), 4)

    recommendation = None
    if map_slug and side and isinstance(money, int) and round_phase == "freezetime":
        with get_db() as conn:
            recommendation = build_economy_recommendation(
                conn,
                EconomyRequest(
                    map_slug=map_slug,
                    side=side,
                    money=money,
                    round_number=round_number,
                    score_us=score_us,
                    score_them=score_them,
                    loss_bonus_level=loss_bonus_level,
                    has_armor=bool(armor and armor > 0),
                    has_helmet=helmet,
                    has_defuse_kit=defusekit,
                ),
            )

    _latest_gsi_state = GsiStateOut(
        active=True,
        map_slug=map_slug,
        phase=map_info.get("phase"),
        round_phase=round_phase,
        side=side,
        money=money if isinstance(money, int) else None,
        health=player_state.get("health"),
        armor=armor if isinstance(armor, int) else None,
        helmet=helmet,
        defusekit=defusekit,
        score_ct=score_ct,
        score_t=score_t,
        recommendation=recommendation,
    )

    await ws_manager.broadcast(
        WsEvent(type="GSI_UPDATE", payload=_latest_gsi_state.model_dump())
    )
    return _latest_gsi_state


@router.post("/api/command", response_model=CommandResponse)
async def execute_quick_command(payload: CommandRequest) -> CommandResponse:
    """Resolves a natural PT/EN command and optionally broadcasts the update to the 2nd monitor."""
    with get_db() as conn:
        result = resolve_local_command(conn, payload)

    if payload.broadcast and result.intent != "UNKNOWN":
        await ws_manager.broadcast(
            WsEvent(type="COMMAND_RESULT", payload=result.model_dump())
        )
        result.broadcasted = True

    return result


@router.websocket("/ws/copilot")
async def copilot_websocket(websocket: WebSocket) -> None:
    await ws_manager.connect(websocket)
    try:
        while True:
            try:
                data = await websocket.receive_json()
            except ValueError:
                await websocket.send_json({"type": "ERROR", "payload": {"message": "Invalid JSON"}})
                continue

            if not isinstance(data, dict):
                continue

            msg_type = data.get("type")
            if msg_type == "PING":
                await websocket.send_json({"type": "PONG"})
            elif msg_type == "SYNC_STATE":
                await websocket.send_json(
                    WsEvent(type="CONNECTED", payload=ws_manager.get_snapshot()).model_dump()
                )
            elif msg_type == "SWITCH_MAP" and data.get("map_slug"):
                await ws_manager.broadcast(
                    WsEvent(
                        type="MAP_SWITCHED",
                        payload={"map_slug": str(data["map_slug"]).lower()},
                    )
                )
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
