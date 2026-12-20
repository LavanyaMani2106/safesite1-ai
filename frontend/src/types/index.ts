export type RiskLevel = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';

export type ViolationType = 
  | 'NO_HELMET' 
  | 'NO_VEST' 
  | 'RESTRICTED_ZONE' 
  | 'HAZARD_PROXIMITY' 
  | 'UNAUTHORIZED_ACCESS';

export type ViolationStatus = 'OPEN' | 'UNDER_REVIEW' | 'RESOLVED';

export type WorkerStatus = 'SAFE' | 'AT_RISK' | 'VIOLATION';

export interface Worker {
  id: string;
  name: string;
  role: string;
  avatarUrl?: string;
  /** True when an Admin has enrolled this worker's face photo (needed to create a login). */
  faceEnrolled?: boolean;
  /** When the worker's site access ends (null for workers added before end dates existed). */
  accessUntil?: string | null;
  accessStatus?: 'ACTIVE' | 'EXPIRING' | 'EXPIRED' | 'NONE';
  status: WorkerStatus;
  safetyScore: number; // 0 - 100
  violationCount: number;
  lastDetectedTime: string;
  hasHelmet: boolean;
  hasVest: boolean;
  assignedZone: string;
}

export interface BoundingBox {
  x: number; // percentage (0-100)
  y: number; // percentage (0-100)
  width: number;
  height: number;
  label: string;
  confidence: number;
  color: 'green' | 'red' | 'amber' | 'cyan';
}

export interface DetectionEvent {
  id: string;
  cameraId: string;
  cameraName: string;
  timestamp: string;
  workerId?: string;
  workerName?: string;
  hasHelmet: boolean;
  hasVest: boolean;
  inRestrictedZone: boolean;
  riskLevel: RiskLevel;
  boundingBoxes: BoundingBox[];
}

export interface Violation {
  id: string;
  timestamp: string;
  workerId: string;
  workerName: string;
  violationType: ViolationType;
  riskLevel: RiskLevel;
  status: ViolationStatus;
  location: string;
  cameraId: string;
  evidenceImageUrl: string;
  notes?: string;
  /** Model confidence that a person was detected in the frame (0 to 1). Missing on older entries. */
  confidence?: number | null;
}

export interface AlertItem {
  id: string;
  timestamp: string;
  workerId: string;
  workerName: string;
  title: string;
  description: string;
  riskLevel: RiskLevel;
  cameraId: string;
  location: string;
  isResolved: boolean;
}

export interface CameraFeedInfo {
  id: string;
  name: string;
  location: string;
  status: 'ONLINE' | 'OFFLINE' | 'MAINTENANCE';
  streamPlaceholderUrl: string;
  activeWorkersCount: number;
  currentRiskLevel: RiskLevel;
}

export interface AnalyticsOverview {
  totalWorkers: number;
  safeWorkers: number;
  totalViolationsToday: number;
  criticalAlertsCount: number;
  siteSafetyScore: number; // 0-100
  violationsPerDay: { date: string; count: number; criticalCount: number }[];
  violationsByType: { type: string; count: number }[];
  riskDistribution: { risk: RiskLevel; count: number; percentage: number }[];
  zoneOverview: { zoneName: string; activeWorkers: number; violationCount: number; riskLevel: RiskLevel }[];
}

export interface SafetyReport {
  id: string;
  generatedAt: string;
  siteName: string;
  dateRange: string;
  totalWorkersAudited: number;
  totalViolations: number;
  resolvedViolations: number;
  siteSafetyScore: number;
  criticalIncidents: number;
  topViolations: { type: string; count: number }[];
}

export type UserRole = 'ADMIN' | 'USER' | 'SITE_SUPERVISOR' | 'WORKER';

export interface User {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  siteIds?: string[];
  active?: boolean;
  createdAt?: string;
  lastLoginAt?: string | null;
  /** Profile photo address. Missing or null for accounts created without a photo. */
  photoUrl?: string | null;
  /** The roster worker this account belongs to, if any. */
  workerId?: string | null;
  /** True for the one Admin Head (the ADMIN role is shared with Site Managers). */
  isHead?: boolean;
}
