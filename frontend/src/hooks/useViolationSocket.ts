import { useEffect, useRef } from 'react';
import { io, Socket } from 'socket.io-client';
import { Violation } from '../types';

// Same base as your Axios client, minus the /api/v1 suffix (Socket.IO connects at the server root)
const SOCKET_URL = ((import.meta as any).env?.VITE_API_BASE_URL || 'http://localhost:5000/api/v1').replace('/api/v1', '');

/**
 * Connects to the Flask backend's Socket.IO server and calls `onNewViolation`
 * every time the AI pipeline detects and saves a new violation — no polling needed.
 *
 * Safe no-op if the backend is offline: it will just silently retry in the background
 * (same fallback spirit as the rest of api.ts).
 */
export function useViolationSocket(onNewViolation: (violation: Violation) => void) {
  const socketRef = useRef<Socket | null>(null);

  useEffect(() => {
    const token = localStorage.getItem('safesite_auth_token');
    if (!token) {
      socketRef.current = null;
      return;
    }

    const socket = io(SOCKET_URL, {
      auth: { token },
      // Server runs Flask's dev WSGI server via async_mode="threading", which doesn't
      // reliably support the raw WebSocket upgrade handshake. Going straight to
      // HTTP long-polling avoids the failed upgrade attempt and its console noise,
      // with no difference in how quickly violations arrive for this app's needs.
      transports: ['polling'],
      reconnection: true,
      reconnectionDelay: 2000,
    });
    socketRef.current = socket;

    socket.on('connect', () => {
      console.log('[WebSocket] Connected — live violation feed active');
    });

    socket.on('disconnect', () => {
      console.log('[WebSocket] Disconnected from backend');
    });

    socket.on('new_violation', (violation: Violation) => {
      console.log('[WebSocket] New violation:', violation);
      onNewViolation(violation);
    });

    return () => {
      socket.disconnect();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
}
