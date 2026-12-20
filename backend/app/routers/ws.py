"""Live WebSocket endpoint with JWT, role lookup, connection caps, and message limits (C8)."""

from __future__ import annotations

import time
from collections import deque

import jwt
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.deps import verify_jwt_token

router = APIRouter(tags=["ws"])

MAX_INBOUND_BYTES = 1024
MAX_INBOUND_PER_10S = 10


@router.websocket("/ws/live")
async def ws_live(websocket: WebSocket, token: str | None = Query(default=None)) -> None:
    if not token:
        await websocket.close(code=4401, reason="Missing token")
        return

    settings = websocket.app.state.settings
    repo = websocket.app.state.repo
    try:
        claims = verify_jwt_token(token, settings)
    except jwt.PyJWTError:
        await websocket.close(code=4401, reason="Invalid or expired token")
        return

    user_id = str(claims["sub"])
    profile = repo.get_profile(user_id)
    if profile is None or profile.get("role") not in {"viewer", "commander"}:
        await websocket.close(code=4403, reason="Profile not provisioned")
        return

    exp = int(claims["exp"]) if claims.get("exp") is not None else None
    manager = websocket.app.state.realtime
    accepted = await manager.connect(websocket, user_id=user_id, exp=exp)
    if not accepted:
        await websocket.close(code=4429, reason="Connection limit exceeded")
        return

    recent_msgs: deque[float] = deque()
    try:
        while True:
            message = await websocket.receive_text()
            if len(message.encode("utf-8")) > MAX_INBOUND_BYTES:
                await websocket.close(code=1009, reason="Message too large")
                break
            now = time.monotonic()
            cutoff = now - 10.0
            while recent_msgs and recent_msgs[0] <= cutoff:
                recent_msgs.popleft()
            if len(recent_msgs) >= MAX_INBOUND_PER_10S:
                await websocket.close(code=4429, reason="Message rate exceeded")
                break
            recent_msgs.append(now)
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(websocket)
