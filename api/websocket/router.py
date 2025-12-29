"""WebSocket router for real-time entry updates.

Provides WebSocket endpoint for clients to receive push notifications
when their journal entries are processed.
"""
import logging
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query

from api.auth.utils import decode_access_token
from api.websocket.manager import manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ws", tags=["websocket"])


@router.websocket("/entries")
async def websocket_entries(
    websocket: WebSocket,
    token: str = Query(..., description="JWT access token")
):
    """
    WebSocket endpoint for real-time entry updates.
    
    Connect with: ws://host/api/v1/ws/entries?token=<jwt>
    
    Messages sent to client:
    - {"type": "connected", "message": "..."} - On successful connection
    - {"type": "entry_updated", "entry": {...}} - When an entry is processed
    
    Client can send:
    - "ping" - Server responds with "pong"
    """
    # Validate JWT token
    payload = decode_access_token(token)
    
    if payload is None:
        logger.warning("WebSocket connection rejected: invalid token")
        await websocket.close(code=4001, reason="Invalid or expired token")
        return
    
    user_id_str = payload.get("sub")
    if not user_id_str:
        await websocket.close(code=4001, reason="Invalid token payload")
        return
    
    try:
        user_id = UUID(user_id_str)
    except ValueError:
        await websocket.close(code=4001, reason="Invalid user ID in token")
        return
    
    # Register connection
    await manager.connect(user_id, websocket)
    
    try:
        # Send welcome message
        await websocket.send_json({
            "type": "connected",
            "message": "WebSocket connection established"
        })
        
        # Keep connection alive, handle client messages
        while True:
            try:
                data = await websocket.receive_text()
                
                # Handle ping/pong for keep-alive
                if data == "ping":
                    await websocket.send_text("pong")
                else:
                    logger.debug(f"Received from client: {data}")
                    
            except WebSocketDisconnect:
                logger.info(f"WebSocket disconnected for user {user_id}")
                break
                
    except Exception as e:
        logger.error(f"WebSocket error for user {user_id}: {e}")
        
    finally:
        await manager.disconnect(user_id, websocket)


@router.get("/status")
async def websocket_status():
    """Get WebSocket connection statistics (for debugging)."""
    return {
        "total_connections": manager.get_total_connections()
    }
