import React, { useEffect, useRef } from 'react';
import { io } from 'socket.io-client';
import { useAuth } from '../../context/AuthContext';
import { useBuzzer } from '../../context/BuzzerContext';
import { Violation } from '../../types';

// Same base as the Axios client, minus the /api/v1 suffix (Socket.IO connects at the server root)
const SOCKET_URL = ((import.meta as any).env?.VITE_API_BASE_URL || 'http://localhost:5000/api/v1').replace('/api/v1', '');
const VIOLATION_COOLDOWN_MS = 30000; // the camera can log many violations a minute; buzz at most this often
const VIOLATION_BUZZ_SECONDS = 4;

/** Admin only: sounds the buzzer when a new HIGH or CRITICAL violation is detected. */
export const BuzzerAlerts: React.FC = () => {
  const { user } = useAuth();
  const { buzz } = useBuzzer();
  const isAdmin = user?.role === 'ADMIN';
  const lastBuzzRef = useRef<number>(0);

  useEffect(() => {
    if (!isAdmin) return undefined;
    const token = localStorage.getItem('safesite_auth_token');
    if (!token) return undefined;

    const socket = io(SOCKET_URL, {
      auth: { token },
      transports: ['polling'],
      reconnection: true,
      reconnectionDelay: 2000,
    });
    socket.on('new_violation', (violation: Violation) => {
      if (violation.riskLevel !== 'HIGH' && violation.riskLevel !== 'CRITICAL') return;
      const now = Date.now();
      if (now - lastBuzzRef.current < VIOLATION_COOLDOWN_MS) return;
      lastBuzzRef.current = now;
      buzz(VIOLATION_BUZZ_SECONDS);
    });

    return () => {
      socket.disconnect();
    };
  }, [isAdmin, buzz]);

  return null;
};
