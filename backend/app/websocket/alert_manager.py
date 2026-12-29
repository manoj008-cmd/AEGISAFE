"""WebSocket connection manager for real-time alert notifications."""

import asyncio
import threading
from typing import Optional

from fastapi import WebSocket


class AlertWebSocketManager:
    """Tracks connected dashboard WebSocket clients and broadcasts alerts safely."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._clients: set[WebSocket] = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def set_event_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        with self._lock:
            self._loop = loop

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        loop = asyncio.get_running_loop()
        with self._lock:
            self._loop = loop
            self._clients.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        with self._lock:
            self._clients.discard(websocket)

    async def broadcast(self, payload: dict) -> None:
        with self._lock:
            clients = list(self._clients)
        if not clients:
            return

        stale: list[WebSocket] = []
        for ws in clients:
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)

        if stale:
            with self._lock:
                for ws in stale:
                    self._clients.discard(ws)

    def broadcast_sync(self, payload: dict) -> None:
        """Schedule a WebSocket broadcast from a synchronous worker thread."""
        with self._lock:
            loop = self._loop
            has_clients = bool(self._clients)

        if loop is None or not has_clients or loop.is_closed():
            return

        try:
            asyncio.run_coroutine_threadsafe(self.broadcast(payload), loop)
        except Exception:
            pass


alert_ws_manager = AlertWebSocketManager()
