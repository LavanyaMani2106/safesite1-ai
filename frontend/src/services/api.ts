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
  MOCK_WORKERS,
  MOCK_VIOLATIONS,
  MOCK_ALERTS,
  MOCK_CAMERAS,
  MOCK_ANALYTICS,
  MOCK_REPORTS,
  MOCK_DETECTION_EVENT
} from './mockData';

// Authentication and application data now use the Flask backend.
// Keep mock fixtures available as fallbacks for non-auth network failures during development.
export const USE_MOCK_DATA = false;

// Axios HTTP Client instance configured for future Flask backend API endpoints
export const httpClient = axios.create({
  baseURL: (import.meta as any).env?.VITE_API_BASE_URL || 'http://localhost:5000/api/v1',
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 10000,
});

// Attach the current session token to every protected backend request.
httpClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('safesite_auth_token');
  if (token) {
    config.headers.set('Authorization', `Bearer ${token}`);
  }
  return config;
});

// An expired or invalid token must never silently fall back to mock data.
httpClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      const requestUrl = String(error.config?.url || '');
      if (!requestUrl.endsWith('/auth/login')) {
        localStorage.removeItem('safesite_auth_token');
        localStorage.removeItem('safesite_auth_user');
        if (window.location.pathname !== '/login') {
          window.location.assign('/login');
        }
      }
    }
    return Promise.reject(error);
  }
);

const propagateAuthorizationFailure = (error: unknown): void => {
  if (axios.isAxiosError(error) && (error.response?.status === 401 || error.response?.status === 403)) {
    throw error;
  }
};

// Helper for simulated network delay used only for non-auth fallback fixtures.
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
export interface LoginResponse {
  user: User;
  token: string;
  tokenType: 'Bearer';
  expiresIn: number;
}

export const login = async (credentials: { email: string; password: string }): Promise<LoginResponse> => {
  const res = await httpClient.post<LoginResponse>('/auth/login', credentials);
  return res.data;
};

export const getCurrentUser = async (): Promise<User> => {
  // The backend returns the user object itself; older versions wrapped it as { user }. Accept both.
  const res = await httpClient.get<User & { user?: User }>('/auth/me');
  return res.data.user ?? res.data;
};

export interface RegisterInput {
  name?: string;
  workerId?: string;
  email: string;
  password: string;
  role: 'USER' | 'ADMIN';
  adminCode?: string;
  photo: File;
}

export const register = async (input: RegisterInput): Promise<LoginResponse> => {
  const form = new FormData();
  form.append('name', input.name || '');
  if (input.workerId) form.append('workerId', input.workerId);
  form.append('email', input.email);
  form.append('password', input.password);
  form.append('role', input.role);
  if (input.adminCode) form.append('adminCode', input.adminCode);
  form.append('photo', input.photo);
  const res = await httpClient.post<LoginResponse>('/auth/register', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return res.data;
};

// ==========================================
// 2. DASHBOARD & ANALYTICS SERVICE
// ==========================================
export const getDashboardStats = async (): Promise<AnalyticsOverview> => {
  try {
    const res = await httpClient.get('/analytics/overview');
    return res.data;
  } catch (err) {
    propagateAuthorizationFailure(err);
    console.error('Failed to fetch live dashboard stats, falling back to mock data:', err);
    return simulateLatency(MOCK_ANALYTICS);
  }
};

export const getAnalyticsData = async (): Promise<AnalyticsOverview> => {
  try {
    const res = await httpClient.get('/analytics/overview');
    return res.data;
  } catch (err) {
    propagateAuthorizationFailure(err);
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
    propagateAuthorizationFailure(err);
    console.error('Failed to fetch live cameras, falling back to mock data:', err);
    return simulateLatency(MOCK_CAMERAS);
  }
};

export const getLiveDetections = async (cameraId: string): Promise<DetectionEvent> => {
  try {
    const res = await httpClient.get(`/cameras/${cameraId}/detections`);
    return res.data;
  } catch (err) {
    propagateAuthorizationFailure(err);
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
    propagateAuthorizationFailure(err);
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

export interface NewWorkerInput {
  name: string;
  role?: string;
  assignedZone?: string;
  photo?: File | null;
  /** Days of site access, 1 to 90 (default 7). */
  days?: number;
}

export const addWorker = async (
  input: NewWorkerInput
): Promise<{ id: string; name: string; role: string; assignedZone: string; faceEnrolled: boolean }> => {
  const form = new FormData();
  form.append('name', input.name);
  if (input.role) form.append('role', input.role);
  if (input.assignedZone) form.append('assignedZone', input.assignedZone);
  if (input.photo) form.append('photo', input.photo);
  if (input.days) form.append('days', String(input.days));
  const res = await httpClient.post('/workers', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return res.data;
};

export const enrollWorkerFace = async (
  workerId: string,
  photo: File
): Promise<{ id: string; faceEnrolled: boolean; avatarUrl: string | null }> => {
  const form = new FormData();
  form.append('photo', photo);
  const res = await httpClient.post(`/workers/${workerId}/face`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return res.data;
};

export const deleteWorker = async (workerId: string): Promise<void> => {
  await httpClient.delete(`/workers/${workerId}`);
};

// ==========================================
// SITE ACCESS: unknown-face alerts, visitor passes, audit log (Admin only)
// ==========================================
export interface AccessAlert {
  id: string;
  firstSeen: string;
  lastSeen: string;
  seenCount: number;
  snapshotUrl: string | null;
  status: 'PENDING' | 'APPROVED' | 'DENIED';
  note: string | null;
  decidedBy: string | null;
  decidedAt: string | null;
  passId: string | null;
  /** Only on live pushes: a denied person was seen again. */
  repeat?: boolean;
}

export interface VisitorPass {
  id: string;
  name: string;
  reason: string | null;
  area: string | null;
  photoUrl: string | null;
  validFrom: string;
  validUntil: string;
  createdBy: string | null;
  createdAt: string;
  status: 'ACTIVE' | 'UPCOMING' | 'EXPIRED' | 'REVOKED';
}

export interface AccessLogEntry {
  id: number;
  timestamp: string;
  actor: string;
  action: string;
  detail: string | null;
}

export interface AccessStatus {
  watcher: { running: boolean; message: string; lastCheck: string | null; facesInView: number };
  pending: number;
}

export const getAccessStatus = async (): Promise<AccessStatus> => {
  const res = await httpClient.get('/access/status');
  return res.data;
};

export const getAccessAlerts = async (): Promise<AccessAlert[]> => {
  const res = await httpClient.get('/access/alerts');
  return res.data;
};

export const approveAccessAlert = async (
  alertId: string,
  input: { name: string; reason?: string; area?: string; hours: number }
): Promise<{ passId: string; validUntil: string }> => {
  const res = await httpClient.post(`/access/alerts/${alertId}/approve`, input);
  return res.data;
};

export const denyAccessAlert = async (alertId: string, note?: string): Promise<void> => {
  await httpClient.post(`/access/alerts/${alertId}/deny`, { note: note || '' });
};

export const getAccessPasses = async (): Promise<VisitorPass[]> => {
  const res = await httpClient.get('/access/passes');
  return res.data;
};

export const createVisitorPass = async (input: {
  name: string;
  reason?: string;
  area?: string;
  hours: number;
  photo: File;
}): Promise<{ id: string; validUntil: string }> => {
  const form = new FormData();
  form.append('name', input.name);
  if (input.reason) form.append('reason', input.reason);
  if (input.area) form.append('area', input.area);
  form.append('hours', String(input.hours));
  form.append('photo', input.photo);
  const res = await httpClient.post('/access/passes', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return res.data;
};

export const revokeVisitorPass = async (passId: string): Promise<void> => {
  await httpClient.post(`/access/passes/${passId}/revoke`);
};

export const getAccessLog = async (): Promise<AccessLogEntry[]> => {
  const res = await httpClient.get('/access/log');
  return res.data;
};

// ==========================================
// CAMERA SETUP (Admin only): choose which camera the backend uses
// ==========================================
export interface CameraOption {
  index: number;
  active: boolean;
  available: boolean;
  thumbnail: string | null;
  width: number | null;
  height: number | null;
  /** True when the picture is (nearly) black, e.g. a virtual camera that has not been started. */
  dark: boolean;
}

export interface CameraSettings {
  index: number;
  driver: string;
  label: string;
  /** device: the backend opens a camera by number. browser: a browser camera sends the pictures. */
  source: 'device' | 'browser';
  online: boolean;
}

export const getCameraSettings = async (): Promise<CameraSettings> => {
  const res = await httpClient.get('/camera/settings');
  return res.data;
};

export const scanCameras = async (driver?: string): Promise<CameraOption[]> => {
  const res = await httpClient.post('/camera/scan', { driver }, { timeout: 60000 });
  return res.data;
};

export const selectCamera = async (input: {
  source: 'device' | 'browser';
  index?: number;
  driver?: string;
  label?: string;
}): Promise<{ index: number; driver: string; label: string; source: 'device' | 'browser' }> => {
  const res = await httpClient.post('/camera/select', input, { timeout: 30000 });
  return res.data;
};

export const sendCameraFrame = async (picture: Blob): Promise<void> => {
  await httpClient.post('/camera/frame', picture, { headers: { 'Content-Type': 'image/jpeg' }, timeout: 5000 });
};

export const updateProfile = async (input: {
  name: string;
  email: string;
  currentPassword?: string;
  newPassword?: string;
  photo?: File | null;
}): Promise<User> => {
  const form = new FormData();
  form.append('name', input.name);
  form.append('email', input.email);
  if (input.currentPassword) form.append('currentPassword', input.currentPassword);
  if (input.newPassword) form.append('newPassword', input.newPassword);
  if (input.photo) form.append('photo', input.photo);
  const res = await httpClient.put<User>('/auth/profile', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return res.data;
};

export interface AccountInfo {
  id: string;
  email: string;
  name: string;
  role: string;
  /** ADMIN HEAD, SITE MANAGER or WORKER */
  label: string;
  isHead: boolean;
  active: boolean;
  workerId: string | null;
  workerName: string | null;
  accessUntil: string | null;
  photoUrl: string | null;
  canSignIn: boolean;
  blockedReason: string | null;
}

export const getAccounts = async (): Promise<AccountInfo[]> => {
  const res = await httpClient.get('/admin/accounts');
  return res.data;
};

export const deleteAccount = async (userId: string): Promise<void> => {
  await httpClient.delete(`/users/${userId}`);
};

export const createManager = async (input: { name: string; email: string; password: string }): Promise<{ id: string }> => {
  const res = await httpClient.post('/managers', input);
  return res.data;
};

export const setAccountActive = async (userId: string, active: boolean): Promise<void> => {
  await httpClient.post(`/accounts/${userId}/active`, { active });
};

export const makeHead = async (userId: string, currentPassword: string): Promise<void> => {
  await httpClient.post(`/accounts/${userId}/make-head`, { currentPassword });
};

export const renewWorker = async (
  workerId: string,
  days: number
): Promise<{ id: string; accessUntil: string; accessStatus: 'ACTIVE' | 'EXPIRING' | 'EXPIRED' | 'NONE' }> => {
  const res = await httpClient.post(`/workers/${workerId}/renew`, { days });
  return res.data;
};

export interface MySummary {
  user: User;
  worker: {
    id: string;
    name: string;
    role: string;
    assignedZone: string;
    violationCount: number;
    safetyScore: number;
    accessUntil: string | null;
    accessStatus: 'ACTIVE' | 'EXPIRING' | 'EXPIRED' | 'NONE';
  } | null;
  violations: Violation[];
}

export const getMySummary = async (): Promise<MySummary> => {
  const res = await httpClient.get('/me/summary');
  return res.data;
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
    propagateAuthorizationFailure(err);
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
    propagateAuthorizationFailure(err);
    console.error('Failed to fetch live alerts, falling back to mock data:', err);
    return simulateLatency(MOCK_ALERTS);
  }
};

export const resolveAlert = async (alertId: string): Promise<AlertItem> => {
  try {
    const res = await httpClient.put(`/alerts/${alertId}/resolve`);
    return res.data;
  } catch (err) {
    propagateAuthorizationFailure(err);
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
    propagateAuthorizationFailure(err);
    console.error('Failed to fetch live reports, falling back to mock data:', err);
    return simulateLatency(MOCK_REPORTS);
  }
};

export const generateReport = async (siteName: string): Promise<SafetyReport> => {
  try {
    const res = await httpClient.post('/reports/generate', { siteName });
    return res.data;
  } catch (err) {
    propagateAuthorizationFailure(err);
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
