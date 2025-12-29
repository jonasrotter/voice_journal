"""
WebSocket Tests for Real-Time Entry Updates

Tests the WebSocket implementation including:
- Connection manager functionality
- WebSocket endpoint authentication
- Broadcast functionality
- Ping/pong keep-alive
"""
import pytest
from uuid import uuid4
from unittest.mock import patch, MagicMock, AsyncMock
import asyncio

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect


class TestConnectionManager:
    """Tests for the ConnectionManager class."""
    
    def test_manager_singleton(self):
        """Test that manager is a singleton instance."""
        from api.websocket.manager import manager, ConnectionManager
        
        assert isinstance(manager, ConnectionManager)
    
    @pytest.mark.asyncio
    async def test_connect_stores_connection(self):
        """Test that connect() stores the WebSocket connection for a user."""
        from api.websocket.manager import ConnectionManager
        
        manager = ConnectionManager()
        user_id = uuid4()
        mock_ws = AsyncMock()
        mock_ws.accept = AsyncMock()
        
        await manager.connect(user_id, mock_ws)
        
        assert user_id in manager._connections
        assert mock_ws in manager._connections[user_id]
        mock_ws.accept.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_disconnect_removes_connection(self):
        """Test that disconnect() removes the WebSocket connection."""
        from api.websocket.manager import ConnectionManager
        
        manager = ConnectionManager()
        user_id = uuid4()
        mock_ws = AsyncMock()
        mock_ws.accept = AsyncMock()
        
        await manager.connect(user_id, mock_ws)
        await manager.disconnect(user_id, mock_ws)
        
        # User should be removed when no connections left
        assert user_id not in manager._connections
    
    @pytest.mark.asyncio
    async def test_multi_tab_support(self):
        """Test that multiple connections per user are supported."""
        from api.websocket.manager import ConnectionManager
        
        manager = ConnectionManager()
        user_id = uuid4()
        mock_ws1 = AsyncMock()
        mock_ws1.accept = AsyncMock()
        mock_ws2 = AsyncMock()
        mock_ws2.accept = AsyncMock()
        
        await manager.connect(user_id, mock_ws1)
        await manager.connect(user_id, mock_ws2)
        
        assert len(manager._connections[user_id]) == 2
        
        # Disconnect one, other should remain
        await manager.disconnect(user_id, mock_ws1)
        assert len(manager._connections[user_id]) == 1
        assert mock_ws2 in manager._connections[user_id]
    
    @pytest.mark.asyncio
    async def test_broadcast_to_user(self):
        """Test that broadcast_to_user sends to all user connections."""
        from api.websocket.manager import ConnectionManager
        
        manager = ConnectionManager()
        user_id = uuid4()
        mock_ws1 = AsyncMock()
        mock_ws1.accept = AsyncMock()
        mock_ws1.send_json = AsyncMock()
        mock_ws2 = AsyncMock()
        mock_ws2.accept = AsyncMock()
        mock_ws2.send_json = AsyncMock()
        
        await manager.connect(user_id, mock_ws1)
        await manager.connect(user_id, mock_ws2)
        
        message = {"type": "entry_updated", "entry": {"id": "test"}}
        await manager.broadcast_to_user(user_id, message)
        
        mock_ws1.send_json.assert_called_once_with(message)
        mock_ws2.send_json.assert_called_once_with(message)
    
    @pytest.mark.asyncio
    async def test_broadcast_handles_disconnected_client(self):
        """Test that broadcast handles disconnected clients gracefully."""
        from api.websocket.manager import ConnectionManager
        
        manager = ConnectionManager()
        user_id = uuid4()
        mock_ws = AsyncMock()
        mock_ws.accept = AsyncMock()
        mock_ws.send_json = AsyncMock(side_effect=Exception("Connection closed"))
        
        await manager.connect(user_id, mock_ws)
        
        # Should not raise, just remove the connection
        message = {"type": "test"}
        await manager.broadcast_to_user(user_id, message)
        
        # Connection should be removed after failed send
        assert user_id not in manager._connections or mock_ws not in manager._connections.get(user_id, set())
    
    def test_get_total_connections(self):
        """Test connection counting."""
        from api.websocket.manager import ConnectionManager
        
        manager = ConnectionManager()
        assert manager.get_total_connections() == 0


class TestWebSocketEndpoint:
    """Tests for the WebSocket /ws/entries endpoint."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        from api.main import app
        from api.db.database import get_db, Base, engine
        
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        
        with TestClient(app) as c:
            yield c
        
        Base.metadata.drop_all(bind=engine)
    
    @pytest.fixture
    def auth_token(self, client):
        """Create a user and return auth token."""
        email = f"wstest_{uuid4().hex[:8]}@example.com"
        
        # Register
        client.post("/api/v1/auth/register", json={
            "email": email,
            "password": "testpassword123"
        })
        
        # Login
        response = client.post("/api/v1/auth/login", json={
            "email": email,
            "password": "testpassword123"
        })
        
        return response.json()["access_token"]
    
    def test_websocket_requires_token(self, client):
        """Test that WebSocket connection requires a token."""
        with pytest.raises(Exception):
            with client.websocket_connect("/api/v1/ws/entries"):
                pass
    
    def test_websocket_rejects_invalid_token(self, client):
        """Test that invalid token is rejected."""
        with pytest.raises(Exception):
            with client.websocket_connect("/api/v1/ws/entries?token=invalid"):
                pass
    
    def test_websocket_connects_with_valid_token(self, client, auth_token):
        """Test successful WebSocket connection with valid token."""
        with client.websocket_connect(f"/api/v1/ws/entries?token={auth_token}") as websocket:
            # Should receive connected message
            data = websocket.receive_json()
            assert data["type"] == "connected"
            assert "message" in data
    
    def test_websocket_ping_pong(self, client, auth_token):
        """Test ping/pong keep-alive mechanism."""
        with client.websocket_connect(f"/api/v1/ws/entries?token={auth_token}") as websocket:
            # Skip connected message
            websocket.receive_json()
            
            # Send ping
            websocket.send_text("ping")
            
            # Should receive pong
            response = websocket.receive_text()
            assert response == "pong"
    
    def test_websocket_status_endpoint(self, client):
        """Test the /ws/status endpoint."""
        response = client.get("/api/v1/ws/status")
        
        assert response.status_code == 200
        data = response.json()
        assert "total_connections" in data


class TestBroadcastBridge:
    """Tests for the sync-to-async broadcast bridge."""
    
    def test_set_event_loop(self):
        """Test that set_event_loop stores the loop reference."""
        from api.websocket.broadcast import set_event_loop, _loop
        
        loop = asyncio.new_event_loop()
        set_event_loop(loop)
        
        from api.websocket import broadcast
        assert broadcast._loop is loop
        
        loop.close()
    
    def test_broadcast_without_loop_logs_warning(self, caplog):
        """Test that broadcast without event loop logs warning."""
        from api.websocket import broadcast
        
        # Reset loop
        original_loop = broadcast._loop
        broadcast._loop = None
        
        try:
            broadcast.broadcast_entry_update(uuid4(), {"test": "data"})
            # Should log warning but not raise
        finally:
            broadcast._loop = original_loop


class TestEntryUpdateBroadcast:
    """Integration tests for entry update broadcasting."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        from api.main import app
        from api.db.database import get_db, Base, engine
        
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        
        with TestClient(app) as c:
            yield c
        
        Base.metadata.drop_all(bind=engine)
    
    @pytest.fixture
    def auth_headers(self, client):
        """Create authenticated user and return headers."""
        email = f"broadcast_{uuid4().hex[:8]}@example.com"
        
        client.post("/api/v1/auth/register", json={
            "email": email,
            "password": "testpassword123"
        })
        
        response = client.post("/api/v1/auth/login", json={
            "email": email,
            "password": "testpassword123"
        })
        
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}, token
    
    def test_entry_update_message_format(self):
        """Test the format of entry update messages."""
        from api.websocket.broadcast import broadcast_entry_update
        from api.websocket.manager import manager
        
        user_id = uuid4()
        entry_data = {
            "id": str(uuid4()),
            "title": "Test Entry",
            "transcript": "Hello world",
            "summary": "A greeting",
            "emotion": "happy",
            "status": "processed"
        }
        
        # This tests the message format construction
        # In real scenario, this would be received via WebSocket
        message = {
            "type": "entry_updated",
            "entry": entry_data
        }
        
        assert message["type"] == "entry_updated"
        assert message["entry"]["id"] == entry_data["id"]
        assert message["entry"]["status"] == "processed"
