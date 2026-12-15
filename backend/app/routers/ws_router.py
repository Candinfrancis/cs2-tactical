from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.models import WsEvent
from app.ws import ws_manager


router = APIRouter(tags=["WebSocket Events"])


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
