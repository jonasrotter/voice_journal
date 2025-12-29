"""Broadcast bridge for sync-to-async WebSocket communication.

This module provides a thread-safe way to broadcast WebSocket messages
from synchronous background tasks (like AI processing) to async WebSocket
connections.

The key challenge: FastAPI BackgroundTasks run in a thread pool, but
WebSocket operations are async. This bridge uses run_coroutine_threadsafe()
to safely schedule broadcasts on the main event loop.
"""
import asyncio
import logging
from uuid import UUID
from typing import Optional, Any, Dict

logger = logging.getLogger(__name__)

# Reference to the main event loop, set at app startup
_loop: Optional[asyncio.AbstractEventLoop] = None


def set_event_loop(loop: asyncio.AbstractEventLoop) -> None:
    """
    Store reference to the main event loop.
    
    Must be called during FastAPI startup to enable thread-safe broadcasts.
    
    Args:
        loop: The asyncio event loop from the main thread
    """
    global _loop
    _loop = loop
    logger.info("WebSocket broadcast event loop configured")


def broadcast_entry_update(user_id: UUID, entry_data: Dict[str, Any]) -> None:
    """
    Broadcast an entry update to a user's WebSocket connections.
    
    Thread-safe: Can be called from background tasks/threads.
    
    Args:
        user_id: The user to notify
        entry_data: The entry data to send (will be wrapped in message envelope)
    """
    if _loop is None:
        logger.warning("WebSocket broadcast not available - event loop not set")
        return
    
    # Import here to avoid circular imports
    from api.websocket.manager import manager
    
    message = {
        "type": "entry_updated",
        "entry": entry_data
    }
    
    try:
        # Schedule the coroutine on the main event loop from this thread
        future = asyncio.run_coroutine_threadsafe(
            manager.broadcast_to_user(user_id, message),
            _loop
        )
        
        # Wait for completion with timeout (don't block forever)
        future.result(timeout=5.0)
        
        logger.info(f"Broadcast entry update to user {user_id}: status={entry_data.get('status')}")
        
    except asyncio.TimeoutError:
        logger.error(f"Timeout broadcasting to user {user_id}")
    except Exception as e:
        logger.error(f"Failed to broadcast to user {user_id}: {e}")


def broadcast_message(user_id: UUID, message_type: str, data: Dict[str, Any]) -> None:
    """
    Broadcast a generic message to a user's WebSocket connections.
    
    Thread-safe: Can be called from background tasks/threads.
    
    Args:
        user_id: The user to notify
        message_type: The type of message (e.g., "entry_updated", "entry_deleted")
        data: The message payload
    """
    if _loop is None:
        logger.warning("WebSocket broadcast not available - event loop not set")
        return
    
    from api.websocket.manager import manager
    
    message = {
        "type": message_type,
        **data
    }
    
    try:
        future = asyncio.run_coroutine_threadsafe(
            manager.broadcast_to_user(user_id, message),
            _loop
        )
        future.result(timeout=5.0)
        
    except Exception as e:
        logger.error(f"Failed to broadcast {message_type} to user {user_id}: {e}")
