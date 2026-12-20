import { useState, useEffect, useCallback } from 'react';
import { DetectionEvent } from '../types';
import { MOCK_DETECTION_EVENT } from '../services/mockData';

export interface UseWebSocketReturn {
  isConnected: boolean;
  lastEvent: DetectionEvent | null;
  subscribe: (cameraId: string) => void;
  unsubscribe: () => void;
}

/**
 * TYPED STUB FOR FUTURE FLASK WEBSOCKET / SOCKET.IO STREAMING
 * 
 * In Phase 1 (Frontend Scaffold), this hook operates in simulated offline mode.
 * In Phase 2, this file will connect to `ws://<backend>/ws/stream` or `socket.io`.
 * React components using `useWebSocket()` will require ZERO changes!
 */
export const useWebSocket = (initialCameraId?: string): UseWebSocketReturn => {
  const [isConnected, setIsConnected] = useState<boolean>(true);
  const [lastEvent, setLastEvent] = useState<DetectionEvent | null>(MOCK_DETECTION_EVENT);
  const [activeCameraId, setActiveCameraId] = useState<string | undefined>(initialCameraId);

  useEffect(() => {
    if (!activeCameraId) return;

    // Simulate periodic live detection event updates (mock stream ping every 4 seconds)
    const interval = setInterval(() => {
      setLastEvent((prev) => {
        if (!prev) return MOCK_DETECTION_EVENT;
        return {
          ...prev,
          id: `det-evt-${Date.now()}`,
          cameraId: activeCameraId,
          timestamp: new Date().toISOString().replace('T', ' ').slice(0, 19),
        };
      });
    }, 4000);

    return () => clearInterval(interval);
  }, [activeCameraId]);

  const subscribe = useCallback((cameraId: string) => {
    setActiveCameraId(cameraId);
    setIsConnected(true);
  }, []);

  const unsubscribe = useCallback(() => {
    setActiveCameraId(undefined);
    setIsConnected(false);
  }, []);

  return {
    isConnected,
    lastEvent,
    subscribe,
    unsubscribe,
  };
};
