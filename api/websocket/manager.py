"""WebSocket connection manager for real-time updates.

This module manages WebSocket connections per user, enabling real-time
notifications when journal entries are processed.
"""
import asyncio
import logging
from typing import Dict, Set
from uuid import UUID

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Manages WebSocket connections per user.
    
    Thread-safe via asyncio.Lock for concurrent access.
    Supports multiple connections per user (multi-tab).
    """
    
    def __init__(self):
        # user_id -> set of WebSocket connections
        self._connections: Dict[UUID, Set[WebSocket]] = {}
        self._lock = asyncio.Lock()
    
    async def connect(self, user_id: UUID, websocket: WebSocket) -> None:
        """
        Accept and register a WebSocket connection for a user.
        
        Args:
            user_id: The authenticated user's ID
            websocket: The WebSocket connection to register
        """
        await websocket.accept()
        
        async with self._lock:
            if user_id not in self._connections:
                self._connections[user_id] = set()
            self._connections[user_id].add(websocket)
        
        logger.info(f"WebSocket connected for user {user_id}. "
                   f"Total connections: {len(self._connections.get(user_id, set()))}")
    
    async def disconnect(self, user_id: UUID, websocket: WebSocket) -> None:
        """
        Remove a WebSocket connection for a user.
        
        Args:
            user_id: The user's ID
            websocket: The WebSocket connection to remove
        """
        async with self._lock:
            if user_id in self._connections:
                self._connections[user_id].discard(websocket)
                
                # Clean up empty sets
                if not self._connections[user_id]:
                    del self._connections[user_id]
        
        logger.info(f"WebSocket disconnected for user {user_id}")
    
    async def broadcast_to_user(self, user_id: UUID, message: dict) -> None:
        """
        Send a message to all connections for a specific user.
        
        Args:
            user_id: The user to send the message to
            message: The message dict to send (will be JSON-encoded)
        """
        async with self._lock:
            connections = self._connections.get(user_id, set()).copy()
        
        if not connections:
            logger.debug(f"No active connections for user {user_id}")
            return
        
        # Send to all user's connections (multi-tab support)
        disconnected = []
        for ws in connections:
            try:
                await ws.send_json(message)
            except Exception as e:
                logger.warning(f"Failed to send to WebSocket: {e}")
                disconnected.append(ws)
        
        # Clean up dead connections
        if disconnected:
            async with self._lock:
                if user_id in self._connections:
                    for ws in disconnected:
                        self._connections[user_id].discard(ws)
    
    def get_connection_count(self, user_id: UUID) -> int:
        """Get the number of active connections for a user."""
        return len(self._connections.get(user_id, set()))
    
    def get_total_connections(self) -> int:
        """Get the total number of active connections across all users."""
        return sum(len(conns) for conns in self._connections.values())


# Singleton instance
manager = ConnectionManager()
