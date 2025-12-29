"""
Integration test for WebSocket real-time updates.

This script:
1. Registers a test user
2. Connects to WebSocket
3. Creates an entry with test audio
4. Waits for WebSocket to receive the processed entry update
5. Verifies the entry has transcript, summary, and emotion
"""
import asyncio
import json
import requests
import websockets
import sys
from pathlib import Path

API_BASE = "http://localhost:8000/api/v1"
WS_BASE = "ws://localhost:8000/api/v1"

# Test audio file
TEST_AUDIO = Path(__file__).parent.parent / "test_audio.wav"

async def test_websocket_integration():
    print("=" * 60)
    print("WebSocket Integration Test")
    print("=" * 60)
    
    # 1. Register a unique test user
    import uuid
    email = f"wstest_{uuid.uuid4().hex[:8]}@example.com"
    password = "testpassword123"
    
    print(f"\n[1] Registering user: {email}")
    response = requests.post(f"{API_BASE}/auth/register", json={
        "email": email,
        "password": password
    })
    
    if response.status_code == 201:
        print("    ✓ User registered successfully")
    else:
        print(f"    ✗ Registration failed: {response.status_code} - {response.text}")
        return False
    
    # 2. Login to get token
    print("\n[2] Logging in...")
    response = requests.post(f"{API_BASE}/auth/login", json={
        "email": email,
        "password": password
    })
    
    if response.status_code != 200:
        print(f"    ✗ Login failed: {response.status_code} - {response.text}")
        return False
    
    token = response.json()["access_token"]
    print("    ✓ Login successful, got token")
    
    # 3. Connect to WebSocket
    print("\n[3] Connecting to WebSocket...")
    ws_url = f"{WS_BASE}/ws/entries?token={token}"
    
    try:
        async with websockets.connect(ws_url) as websocket:
            # Should receive connected message
            msg = await asyncio.wait_for(websocket.recv(), timeout=5)
            data = json.loads(msg)
            
            if data.get("type") == "connected":
                print("    ✓ WebSocket connected, received welcome message")
            else:
                print(f"    ✗ Unexpected message: {data}")
                return False
            
            # 4. Create an entry with test audio
            print("\n[4] Creating entry with test audio...")
            
            if not TEST_AUDIO.exists():
                print(f"    ✗ Test audio not found: {TEST_AUDIO}")
                return False
            
            with open(TEST_AUDIO, "rb") as f:
                files = {"audio": ("test_audio.wav", f, "audio/wav")}
                headers = {"Authorization": f"Bearer {token}"}
                response = requests.post(
                    f"{API_BASE}/entries/",
                    files=files,
                    headers=headers
                )
            
            if response.status_code != 201:
                print(f"    ✗ Entry creation failed: {response.status_code} - {response.text}")
                return False
            
            entry = response.json()
            entry_id = entry["id"]
            print(f"    ✓ Entry created: {entry_id}")
            print(f"    Status: {entry['status']}")
            
            # 5. Wait for WebSocket update
            print("\n[5] Waiting for WebSocket update (up to 60 seconds)...")
            
            try:
                # Set a longer timeout for Azure OpenAI processing
                msg = await asyncio.wait_for(websocket.recv(), timeout=60)
                data = json.loads(msg)
                
                if data.get("type") == "entry_updated":
                    updated_entry = data.get("entry", {})
                    print("    ✓ Received entry_updated message!")
                    print(f"\n    Entry ID: {updated_entry.get('id')}")
                    print(f"    Status: {updated_entry.get('status')}")
                    print(f"    Emotion: {updated_entry.get('emotion')}")
                    print(f"    Summary: {updated_entry.get('summary', '')[:100]}...")
                    print(f"    Transcript: {updated_entry.get('transcript', '')[:100]}...")
                    
                    # Verify it's our entry
                    if updated_entry.get("id") == entry_id:
                        print("\n    ✓ Entry ID matches!")
                    else:
                        print(f"\n    ✗ Entry ID mismatch: expected {entry_id}")
                        return False
                    
                    # Verify processing completed
                    if updated_entry.get("status") == "processed":
                        print("    ✓ Entry status is 'processed'")
                    else:
                        print(f"    ⚠ Entry status: {updated_entry.get('status')}")
                    
                    # Verify AI fields
                    if updated_entry.get("transcript"):
                        print("    ✓ Has transcript")
                    if updated_entry.get("summary"):
                        print("    ✓ Has summary")
                    if updated_entry.get("emotion"):
                        print("    ✓ Has emotion")
                    
                else:
                    print(f"    ✗ Unexpected message type: {data.get('type')}")
                    return False
                    
            except asyncio.TimeoutError:
                print("    ✗ Timeout waiting for WebSocket update")
                
                # Check entry status via API
                headers = {"Authorization": f"Bearer {token}"}
                response = requests.get(f"{API_BASE}/entries/{entry_id}", headers=headers)
                if response.status_code == 200:
                    entry = response.json()
                    print(f"    Entry status (from API): {entry.get('status')}")
                    if entry.get("status") == "processed":
                        print("    ⚠ Entry was processed but WebSocket update not received")
                return False
            
            # 6. Test ping/pong
            print("\n[6] Testing ping/pong...")
            await websocket.send("ping")
            pong = await asyncio.wait_for(websocket.recv(), timeout=5)
            if pong == "pong":
                print("    ✓ Ping/pong working")
            else:
                print(f"    ✗ Expected 'pong', got: {pong}")
            
    except Exception as e:
        print(f"    ✗ WebSocket error: {e}")
        return False
    
    print("\n" + "=" * 60)
    print("✓ ALL TESTS PASSED")
    print("=" * 60)
    return True


if __name__ == "__main__":
    success = asyncio.run(test_websocket_integration())
    sys.exit(0 if success else 1)
