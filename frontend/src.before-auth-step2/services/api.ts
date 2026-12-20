import axios from 'axios';
import {
  User,
  Worker,
  Violation,
  AlertItem,
  CameraFeedInfo,
  AnalyticsOverview,
  SafetyReport,
  DetectionEvent,
  RiskLevel,
  ViolationStatus
} from '../types';

import {
  MOCK_USER,
  MOCK_WORKERS,
  MOCK_VIOLATIONS,
  MOCK_ALERTS,
  MOCK_CAMERAS,
  MOCK_ANALYTICS,
  MOCK_REPORTS,
  MOCK_DETECTION_EVENT
} from './mockData';

// SWAP BOUNDARY SEAM:
// Set USE_MOCK_DATA to false when Flask backend is ready in Phase 2.
// Call sites across all React components will remain 100% unchanged!
export const USE_MOCK_DATA = true;

// Axios HTTP Client instance configured for future Flask backend API endpoints
export const httpClient = axios.create({
  baseURL: (import.meta as any).env?.VITE_API_BASE_URL || 'http://localhost:5000/api/v1',
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 10000,
});

// Helper for simulated network delay in Phase 1 mock mode
const simulateLatency = <T>(data: T, delayMs: number = 300): Promise<T> => {
  return new Promise((resolve) => {
    setTimeout(() => {
      resolve(JSON.parse(JSON.stringify(data)));
    }, delayMs);
  });
};

// ==========================================
// 1. AUTHENTICATION SERVICE
// ==========================================
export const login = async (credentials: { email: string; password: string }): Promise<{ user: User; token: string }> => {
  if (!USE_MOCK_DATA) {
    const res = await httpClient.post('/auth/login', credentials);
    return res.data;
  }
  
  if (credentials.email && credentials.password.length >= 6) {
    return simulateLatency({
      user: { ...MOCK_USER, email: credentials.email },
      token: MOCK_USER.token || 'mock-jwt-token-xyz-123456789',
    }, 500);
  }
  throw new Error('Invalid email or password credentials provided.');
};

// ==========================================
// 2. DASHBOARD & ANALYTICS SERVICE
// ==========================================
export const getDashboardStats = async (): Promise<AnalyticsOverview> => {
  try {
    const res = await httpClient.get('/analytics/overview');
    return res.data;
  } catch (err) {
    console.error('Failed to fetch live dashboard stats, falling back to mock data:', err);
    return simulateLatency(MOCK_ANALYTICS);
  }
};

export const getAnalyticsData = async (): Promise<AnalyticsOverview> => {
  try {
    const res = await httpClient.get('/analytics/overview');
    return res.data;
  } catch (err) {
    console.error('Failed to fetch live analytics data, falling back to mock data:', err);
    return simulateLatency(MOCK_ANALYTICS);
  }
};
// ==========================================
// 3. CAMERAS & LIVE MONITORING SERVICE
// ==========================================
export const getCameras = async (): Promise<CameraFeedInfo[]> => {
  // Live backend first (the real webcam); sample cameras only if the backend is not reachable.
  try {
    const res = await httpClient.get('/cameras');
    return res.data;
  } catch (err) {
    console.error('Failed to fetch live cameras, falling back to mock data:', err);
    return simulateLatency(MOCK_CAMERAS);
  }
};

export const getLiveDetections = async (cameraId: string): Promise<DetectionEvent> => {
  try {
    const res = await httpClient.get(`/cameras/${cameraId}/detections`);
    return res.data;
  } catch (err) {
    console.error('Failed to fetch live detections, falling back to mock data:', err);
    const event = { ...MOCK_DETECTION_EVENT, cameraId };
    return simulateLatency(event, 150);
  }
};

// ==========================================
// 4. WORKERS SERVICE
// ==========================================
export const getWorkers = async (): Promise<Worker[]> => {
  // Live backend call — bypasses USE_MOCK_DATA, same pattern as getViolations()
  try {
    const res = await httpClient.get('/workers');
    return res.data;
  } catch (err) {
    console.error('Failed to fetch live workers, falling back to mock data:', err);
    return simulateLatency(MOCK_WORKERS);
  }
};
export const getWorkerById = async (workerId: string): Promise<Worker | undefined> => {
  if (!USE_MOCK_DATA) {
    const res = await httpClient.get(`/workers/${workerId}`);
    return res.data;
  }
  const worker = MOCK_WORKERS.find(w => w.id === workerId);
  return simulateLatency(worker);
};

// ==========================================
// 5. VIOLATIONS SERVICE
// ==========================================
export const getViolations = async (filters?: { riskLevel?: RiskLevel; status?: ViolationStatus }): Promise<Violation[]> => {
  // Live backend call — bypasses USE_MOCK_DATA so violations are real
  // while the rest of the app (login, dashboard, etc.) stays on mock data.
  try {
    const res = await httpClient.get('/violations', { params: filters });
    return res.data;
  } catch (err) {
    console.error('Failed to fetch live violations, falling back to mock data:', err);
    let results = [...MOCK_VIOLATIONS];
    if (filters?.riskLevel) {
      results = results.filter(v => v.riskLevel === filters.riskLevel);
    }
    if (filters?.status) {
      results = results.filter(v => v.status === filters.status);
    }
    return simulateLatency(results);
  }
};
// ==========================================
// 6. ALERTS SERVICE
// (live backend first: alerts = HIGH/CRITICAL violations; mock fallback if backend is down)
// ==========================================
export const getAlerts = async (): Promise<AlertItem[]> => {
  try {
    const res = await httpClient.get('/alerts');
    return res.data;
  } catch (err) {
    console.error('Failed to fetch live alerts, falling back to mock data:', err);
    return simulateLatency(MOCK_ALERTS);
  }
};

export const resolveAlert = async (alertId: string): Promise<AlertItem> => {
  try {
    const res = await httpClient.put(`/alerts/${alertId}/resolve`);
    return res.data;
  } catch (err) {
    console.error('Failed to resolve alert on live backend, falling back to mock behaviour:', err);
    const alert = MOCK_ALERTS.find(a => a.id === alertId);
    if (alert) {
      alert.isResolved = true;
      return simulateLatency({ ...alert, isResolved: true });
    }
    throw new Error(`Alert with ID ${alertId} not found.`);
  }
};

// ==========================================
// 7. REPORTS SERVICE
// (live backend first; mock fallback if backend is down)
// ==========================================
export const getReports = async (): Promise<SafetyReport[]> => {
  try {
    const res = await httpClient.get('/reports');
    return res.data;
  } catch (err) {
    console.error('Failed to fetch live reports, falling back to mock data:', err);
    return simulateLatency(MOCK_REPORTS);
  }
};

export const generateReport = async (siteName: string): Promise<SafetyReport> => {
  try {
    const res = await httpClient.post('/reports/generate', { siteName });
    return res.data;
  } catch (err) {
    console.error('Failed to generate report on live backend, falling back to mock report:', err);
    const newReport: SafetyReport = {
      id: `RPT-${Date.now().toString().slice(-6)}`,
      generatedAt: new Date().toISOString().replace('T', ' ').slice(0, 19),
      siteName: siteName || 'Metropolis North Tower Site',
      dateRange: 'Current Month to Date',
      totalWorkersAudited: 38,
      totalViolations: 14,
      resolvedViolations: 10,
      siteSafetyScore: 84.5,
      criticalIncidents: 2,
      topViolations: [
        { type: 'No Helmet Detected', count: 6 },
        { type: 'No Safety Vest', count: 4 },
        { type: 'Restricted Zone Ingress', count: 3 },
        { type: 'Hazard Proximity', count: 1 }
      ]
    };
    return simulateLatency(newReport, 800);
  }
};
