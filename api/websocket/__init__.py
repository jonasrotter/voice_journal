"""WebSocket module for real-time updates."""

from api.websocket.manager import manager
from api.websocket.broadcast import broadcast_entry_update, set_event_loop
from api.websocket.router import router

__all__ = ["manager", "broadcast_entry_update", "set_event_loop", "router"]
