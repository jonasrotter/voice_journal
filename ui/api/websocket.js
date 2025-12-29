/**
 * WebSocket client for real-time entry updates.
 * 
 * Provides automatic reconnection with exponential backoff and jitter.
 */

/** @type {WebSocket|null} */
let ws = null;

/** @type {number} */
let reconnectAttempts = 0;

/** @type {number|null} */
let reconnectTimeout = null;

/** @type {number|null} */
let pingInterval = null;

/** @type {boolean} */
let intentionalClose = false;

/** @type {Function|null} */
let onEntryUpdateCallback = null;

/** @type {Function|null} */
let onConnectionChangeCallback = null;

// Configuration
const MAX_RECONNECT_ATTEMPTS = 10;
const BASE_RECONNECT_DELAY = 1000; // 1 second
const MAX_RECONNECT_DELAY = 30000; // 30 seconds
const PING_INTERVAL = 30000; // 30 seconds

/**
 * Calculate reconnect delay with exponential backoff and jitter.
 * @returns {number} Delay in milliseconds
 */
function getReconnectDelay() {
    const exponentialDelay = Math.min(
        BASE_RECONNECT_DELAY * Math.pow(2, reconnectAttempts),
        MAX_RECONNECT_DELAY
    );
    // Add jitter: random 0-25% of the delay
    const jitter = exponentialDelay * Math.random() * 0.25;
    return exponentialDelay + jitter;
}

// Development ports that indicate we need to connect to localhost:8000 for API
const DEV_PORTS = ['3000', '5173', '5174', '5500', '5501', '8080'];

/**
 * Get WebSocket URL based on current location.
 * In development, connects directly to API server on port 8000.
 * In production, uses same host (nginx proxy handles routing).
 * @param {string} token - JWT access token
 * @returns {string} WebSocket URL
 */
function getWebSocketUrl(token) {
    const isDev = DEV_PORTS.includes(window.location.port);
    
    if (isDev) {
        // Development: connect directly to API server
        return `ws://localhost:8000/api/v1/ws/entries?token=${encodeURIComponent(token)}`;
    }
    
    // Production: use same host (nginx proxies /api/ to backend)
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.host;
    return `${protocol}//${host}/api/v1/ws/entries?token=${encodeURIComponent(token)}`;
}

/**
 * Start ping interval for keep-alive.
 */
function startPing() {
    stopPing();
    pingInterval = setInterval(() => {
        if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send('ping');
        }
    }, PING_INTERVAL);
}

/**
 * Stop ping interval.
 */
function stopPing() {
    if (pingInterval) {
        clearInterval(pingInterval);
        pingInterval = null;
    }
}

/**
 * Clear reconnect timeout.
 */
function clearReconnectTimeout() {
    if (reconnectTimeout) {
        clearTimeout(reconnectTimeout);
        reconnectTimeout = null;
    }
}

/**
 * Schedule reconnection attempt.
 * @param {string} token - JWT access token
 */
function scheduleReconnect(token) {
    if (intentionalClose || reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
        console.log('WebSocket: Not reconnecting (intentional close or max attempts reached)');
        return;
    }

    const delay = getReconnectDelay();
    console.log(`WebSocket: Reconnecting in ${Math.round(delay / 1000)}s (attempt ${reconnectAttempts + 1}/${MAX_RECONNECT_ATTEMPTS})`);
    
    reconnectTimeout = setTimeout(() => {
        reconnectAttempts++;
        connect(token);
    }, delay);
}

/**
 * Connect to WebSocket server.
 * @param {string} token - JWT access token
 */
export function connect(token) {
    if (!token) {
        console.warn('WebSocket: No token provided, skipping connection');
        return;
    }

    // Close existing connection
    if (ws) {
        intentionalClose = true;
        ws.close();
        intentionalClose = false;
    }

    clearReconnectTimeout();
    
    const url = getWebSocketUrl(token);
    console.log('WebSocket: Connecting to URL:', url.substring(0, 100) + '...');
    
    try {
        ws = new WebSocket(url);
    } catch (error) {
        console.error('WebSocket: Failed to create connection:', error);
        scheduleReconnect(token);
        return;
    }

    ws.onopen = () => {
        console.log('WebSocket: Connected');
        reconnectAttempts = 0;
        startPing();
        
        if (onConnectionChangeCallback) {
            onConnectionChangeCallback(true);
        }
    };

    ws.onmessage = (event) => {
        // Handle pong response
        if (event.data === 'pong') {
            return;
        }

        try {
            const message = JSON.parse(event.data);
            
            if (message.type === 'connected') {
                console.log('WebSocket: Server confirmed connection');
            } else if (message.type === 'entry_updated') {
                console.log('WebSocket: Entry updated:', message.entry?.id);
                if (onEntryUpdateCallback && message.entry) {
                    onEntryUpdateCallback(message.entry);
                }
            } else {
                console.log('WebSocket: Unknown message type:', message.type);
            }
        } catch (error) {
            console.error('WebSocket: Failed to parse message:', error);
        }
    };

    ws.onerror = (error) => {
        console.error('WebSocket: Error:', error);
    };

    ws.onclose = (event) => {
        console.log(`WebSocket: Closed (code=${event.code}, reason=${event.reason})`);
        stopPing();
        ws = null;
        
        if (onConnectionChangeCallback) {
            onConnectionChangeCallback(false);
        }

        // Don't reconnect on auth errors (4001)
        if (event.code === 4001) {
            console.log('WebSocket: Auth error, not reconnecting');
            return;
        }

        if (!intentionalClose) {
            scheduleReconnect(token);
        }
    };
}

/**
 * Disconnect from WebSocket server.
 */
export function disconnect() {
    console.log('WebSocket: Disconnecting...');
    intentionalClose = true;
    clearReconnectTimeout();
    stopPing();
    
    if (ws) {
        ws.close(1000, 'Client disconnect');
        ws = null;
    }
    
    reconnectAttempts = 0;
    intentionalClose = false;
}

/**
 * Check if WebSocket is connected.
 * @returns {boolean}
 */
export function isConnected() {
    return ws !== null && ws.readyState === WebSocket.OPEN;
}

/**
 * Set callback for entry updates.
 * @param {Function} callback - Called with entry data when updated
 */
export function onEntryUpdate(callback) {
    onEntryUpdateCallback = callback;
}

/**
 * Set callback for connection state changes.
 * @param {Function} callback - Called with boolean (connected/disconnected)
 */
export function onConnectionChange(callback) {
    onConnectionChangeCallback = callback;
}

/**
 * Get connection state.
 * @returns {{connected: boolean, reconnectAttempts: number}}
 */
export function getState() {
    return {
        connected: isConnected(),
        reconnectAttempts
    };
}
