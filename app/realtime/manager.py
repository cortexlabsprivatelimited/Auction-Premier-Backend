import asyncio

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, user_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.setdefault(user_id, set()).add(websocket)

    async def disconnect(self, user_id: str, websocket: WebSocket) -> bool:
        """Remove the socket; returns True if that was the user's last connection."""
        async with self._lock:
            sockets = self._connections.get(user_id)
            if sockets is None:
                return True
            sockets.discard(websocket)
            if not sockets:
                del self._connections[user_id]
                return True
            return False

    async def broadcast(self, user_id: str, message: dict) -> None:
        async with self._lock:
            sockets = list(self._connections.get(user_id, ()))
        for ws in sockets:
            try:
                await ws.send_json(message)
            except Exception:
                pass


manager = ConnectionManager()
