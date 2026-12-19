"""Live WebSocket endpoint with JWT verification and expiry enforcement (C8)."""

from __future__ import annotations

import jwt
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.deps import verify_jwt_token

router = APIRouter(tags=["ws"])


@router.websocket("/ws/live")
async def ws_live(websocket: WebSocket, token: str | None = Query(default=None)) -> None:
    if not token:
        await websocket.close(code=4401, reason="Missing token")
        return

    settings = websocket.app.state.settings
    try:
        claims = verify_jwt_token(token, settings)
    except jwt.InvalidTokenError:
        await websocket.close(code=4401, reason="Invalid or expired token")
        return

    user_id = str(claims["sub"])
    exp = int(claims["exp"]) if claims.get("exp") is not None else None
    manager = websocket.app.state.realtime
    await manager.connect(websocket, user_id=user_id, exp=exp)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await manager.disconnect(websocket)
