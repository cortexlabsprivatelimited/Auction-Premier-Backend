import jwt
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.realtime import subscriber
from app.realtime.manager import manager
from app.security import decode_token

router = APIRouter(tags=["realtime"])


@router.websocket("/ws/live")
async def live(websocket: WebSocket, token: str | None = None) -> None:
    if token is None:
        await websocket.close(code=4401)
        return

    try:
        user = decode_token(token)
    except jwt.PyJWTError:
        await websocket.close(code=4401)
        return

    await websocket.accept()
    await manager.connect(user.id, websocket)
    await subscriber.start_for_user(user.id)

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        is_last = await manager.disconnect(user.id, websocket)
        if is_last:
            await subscriber.stop_for_user(user.id)
