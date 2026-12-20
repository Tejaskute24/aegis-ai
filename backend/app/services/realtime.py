"""WebSocket ConnectionManager with connection caps, JWT expiry, and sensor throttling."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


@dataclass
class _ClientConn:
    websocket: WebSocket
    user_id: str
    exp: int | None


class ConnectionManager:
    """Manages live WebSocket clients with global/per-user caps and throttled broadcasts."""

    def __init__(
        self,
        sensor_min_interval_s: float = 1.0,
        max_total_connections: int = 100,
        max_connections_per_user: int = 5,
    ) -> None:
        self._connections: list[_ClientConn] = []
        self._lock = asyncio.Lock()
        self._sensor_last_sent: dict[str, float] = {}
        self.sensor_min_interval_s = sensor_min_interval_s
        self.max_total_connections = max_total_connections
        self.max_connections_per_user = max_connections_per_user

    async def connect(self, websocket: WebSocket, user_id: str, exp: int | None) -> bool:
        """Accept and register socket if under caps; return False if rejected."""
        async with self._lock:
            if len(self._connections) >= self.max_total_connections:
                return False
            user_count = sum(1 for c in self._connections if c.user_id == user_id)
            if user_count >= self.max_connections_per_user:
                return False
            await websocket.accept()
            self._connections.append(_ClientConn(websocket=websocket, user_id=user_id, exp=exp))
            return True

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections = [c for c in self._connections if c.websocket is not websocket]

    def active_count(self) -> int:
        return len(self._connections)

    async def broadcast(
        self,
        event_type: str,
        data: dict[str, Any],
        throttle_key: str | None = None,
    ) -> int:
        """Broadcast JSON event to live sockets, closing expired and slow clients."""
        now_mono = time.monotonic()
        if event_type == "sensor.reading" and throttle_key is not None:
            last = self._sensor_last_sent.get(throttle_key, 0.0)
            if (now_mono - last) < self.sensor_min_interval_s:
                return 0
            self._sensor_last_sent[throttle_key] = now_mono

        payload = {"type": event_type, "data": data}
        now_epoch = time.time()
        sent = 0
        to_remove: list[WebSocket] = []

        async with self._lock:
            targets = list(self._connections)

        for conn in targets:
            if conn.exp is not None and now_epoch >= conn.exp:
                try:
                    await conn.websocket.close(code=4401, reason="Token expired")
                except Exception:
                    logger.debug("Socket close failed for expired user %s", conn.user_id)
                to_remove.append(conn.websocket)
                continue
            try:
                await asyncio.wait_for(conn.websocket.send_json(payload), timeout=1.5)
                sent += 1
            except Exception:
                to_remove.append(conn.websocket)

        for ws in to_remove:
            await self.disconnect(ws)
        return sent
