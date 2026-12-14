from fastapi import WebSocket

from app.models import WsEvent


class ConnectionManager:
    """Manages active WebSocket connections for 2nd-monitor clients."""

    def __init__(self) -> None:
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.append(websocket)
        await websocket.send_json(
            WsEvent(
                type="CONNECTED",
                payload={"clients": len(self.active_connections)},
            ).model_dump()
        )

    def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, event: WsEvent) -> int:
        """Broadcasts an event to all connected clients, pruning dead sockets."""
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
