from typing import Any
from fastapi import WebSocket

from app.models import WsEvent


class ConnectionManager:
    """Manages active WebSocket connections for 2nd-monitor clients with state snapshot recovery."""

    def __init__(self) -> None:
        self.active_connections: list[WebSocket] = []
        self.last_map_slug: str | None = None
        self.last_gsi_payload: dict[str, Any] | None = None

    def get_snapshot(self) -> dict[str, Any]:
        return {
            "clients": len(self.active_connections),
            "last_map_slug": self.last_map_slug,
            "last_gsi": self.last_gsi_payload,
        }

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.append(websocket)
        await websocket.send_json(
            WsEvent(
                type="CONNECTED",
                payload=self.get_snapshot(),
            ).model_dump()
        )

    def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, event: WsEvent) -> int:
        """Broadcasts an event to all connected clients, updating state snapshot and pruning dead sockets."""
        if event.type == "MAP_SWITCHED" and isinstance(event.payload.get("map_slug"), str):
            self.last_map_slug = event.payload["map_slug"]
        elif event.type == "GSI_UPDATE":
            self.last_gsi_payload = event.payload
            if isinstance(event.payload.get("map_slug"), str):
                self.last_map_slug = event.payload["map_slug"]

        message = event.model_dump()
        dead: list[WebSocket] = []
        sent = 0
        for connection in list(self.active_connections):
            try:
                await connection.send_json(message)
                sent += 1
            except Exception:
                dead.append(connection)

        for conn in dead:
            self.disconnect(conn)
        return sent


ws_manager = ConnectionManager()
