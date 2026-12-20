import { useEffect, useRef } from 'react';
import { io, Socket } from 'socket.io-client';
import { AccessAlert } from '../services/api';

// Same base as the Axios client, minus the /api/v1 suffix (Socket.IO connects at the server root)
const SOCKET_URL = ((import.meta as any).env?.VITE_API_BASE_URL || 'http://localhost:5000/api/v1').replace('/api/v1', '');

export interface AccessSocketHandlers {
  /** A face the site camera does not recognise (or a denied person seen again). */
  onUnknownFace?: (alert: AccessAlert) => void;
  /** An alert was approved or denied, or a pass was created or revoked (possibly by another admin). */
  onUpdate?: () => void;
}

export function useAccessSocket(handlers: AccessSocketHandlers, enabled: boolean = true) {
  const handlersRef = useRef<AccessSocketHandlers>(handlers);
  handlersRef.current = handlers;

  useEffect(() => {
    if (!enabled) return undefined;
    const token = localStorage.getItem('safesite_auth_token');
    if (!token) return undefined;

    const socket: Socket = io(SOCKET_URL, {
      auth: { token },
      transports: ['polling'],
      reconnection: true,
      reconnectionDelay: 2000,
    });
    socket.on('unknown_face', (alert: AccessAlert) => handlersRef.current.onUnknownFace?.(alert));
    socket.on('access_update', () => handlersRef.current.onUpdate?.());

    return () => {
      socket.disconnect();
    };
  }, [enabled]);
}
