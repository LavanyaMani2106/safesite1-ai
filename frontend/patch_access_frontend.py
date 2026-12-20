"""
Site-access patch for the SafeSite.AI frontend (Admin only).

Adds:
  - pages/SiteAccess/SiteAccess.tsx: unknown-face alerts with Approve / Deny, visitor passes, audit log
  - components/AccessAlertBanner/AccessAlertBanner.tsx: live pop-up and beep when an unknown face is seen
  - hooks/useAccessSocket.ts: live updates from the backend
  - a "Site Access" item in the sidebar (Admins only) and the /access route
  - the matching calls in services/api.ts

Run from the frontend folder (next to package.json), AFTER patch_face_frontend.py:
    py patch_access_frontend.py

Backups go into the step_access_backup folder. If anything does not match, nothing is changed.
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
BACKUP_DIR = os.path.join(HERE, "step_access_backup")
API = os.path.join("services", "api.ts")
APP = "App.tsx"
PROTECTED = os.path.join("components", "ProtectedRoute", "ProtectedRoute.tsx")
SIDEBAR = os.path.join("components", "Sidebar", "Sidebar.tsx")
EDITS = {API: [], APP: [], PROTECTED: [], SIDEBAR: []}


def edit(rel, name, old, new):
    EDITS[rel].append((name, old, new))


edit(API, "api: site access calls",
     "// ==========================================\n// 5. VIOLATIONS SERVICE",
     """// ==========================================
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
// 5. VIOLATIONS SERVICE""")

edit(APP, "app: import SiteAccess",
     "import { Reports } from './pages/Reports/Reports';",
     "import { Reports } from './pages/Reports/Reports';\nimport { SiteAccess } from './pages/SiteAccess/SiteAccess';")

edit(APP, "app: /access route",
     '<Route path="/reports" element={<Reports />} />',
     '<Route path="/reports" element={<Reports />} />\n            <Route path="/access" element={<SiteAccess />} />')

edit(PROTECTED, "protected route: import banner",
     "import { LoadingSpinner } from '../Common/LoadingSpinner';",
     "import { LoadingSpinner } from '../Common/LoadingSpinner';\nimport { AccessAlertBanner } from '../AccessAlertBanner/AccessAlertBanner';")

edit(PROTECTED, "protected route: show banner",
     "      <Sidebar />\n",
     "      <Sidebar />\n      <AccessAlertBanner />\n")

edit(SIDEBAR, "sidebar: icon import",
     "  ShieldCheck,\n  LogOut,",
     "  ShieldCheck,\n  ShieldAlert,\n  LogOut,")

edit(SIDEBAR, "sidebar: Site Access item",
     "    { label: 'Reports', path: '/reports', icon: FileText },\n  ];",
     "    { label: 'Reports', path: '/reports', icon: FileText },\n    { label: 'Site Access', path: '/access', icon: ShieldAlert, adminOnly: true },\n  ];")

edit(SIDEBAR, "sidebar: hide Site Access from non-admins",
     "        {navItems.map((item) => {",
     "        {navItems.filter((item) => !item.adminOnly || user?.role === 'ADMIN').map((item) => {")

NEW_FILES = {
    os.path.join("hooks", "useAccessSocket.ts"): r"""import { useEffect, useRef } from 'react';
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
""",
    os.path.join("components", "AccessAlertBanner", "AccessAlertBanner.tsx"): r"""import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ShieldAlert, X } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useAccessSocket } from '../../hooks/useAccessSocket';
import { AccessAlert } from '../../services/api';

const SHOW_FOR_MS = 45000;

/** Admin-only pop-up with a beep when the site camera sees a face nobody has approved. */
export const AccessAlertBanner: React.FC = () => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isAdmin = user?.role === 'ADMIN';
  const [current, setCurrent] = useState<AccessAlert | null>(null);
  const hideTimer = useRef<number | undefined>(undefined);

  const beep = () => {
    try {
      const Ctx = (window as any).AudioContext || (window as any).webkitAudioContext;
      if (!Ctx) return;
      const ctx = new Ctx();
      const oscillator = ctx.createOscillator();
      const gain = ctx.createGain();
      oscillator.type = 'square';
      oscillator.frequency.value = 880;
      gain.gain.value = 0.08;
      oscillator.connect(gain);
      gain.connect(ctx.destination);
      oscillator.start();
      oscillator.stop(ctx.currentTime + 0.35);
      window.setTimeout(() => ctx.close(), 600);
    } catch {
      // The sound is optional; browsers may block it until the page has been clicked once.
    }
  };

  useAccessSocket(
    {
      onUnknownFace: (alert) => {
        setCurrent(alert);
        beep();
        window.clearTimeout(hideTimer.current);
        hideTimer.current = window.setTimeout(() => setCurrent(null), SHOW_FOR_MS);
      },
    },
    isAdmin
  );

  useEffect(() => {
    return () => window.clearTimeout(hideTimer.current);
  }, []);

  if (!isAdmin || !current) return null;

  return (
    <div
      role="alert"
      className="fixed top-4 right-4 z-50 w-96 max-w-[calc(100vw-2rem)] p-4 rounded-2xl bg-rose-950/95 border border-rose-700 shadow-2xl shadow-rose-950/60 flex items-start gap-3"
    >
      {current.snapshotUrl ? (
        <img src={current.snapshotUrl} alt="Unknown person" className="w-16 h-16 rounded-xl object-cover border border-rose-800 shrink-0" />
      ) : (
        <ShieldAlert className="w-10 h-10 text-rose-300 shrink-0" />
      )}
      <div className="flex-1 min-w-0">
        <p className="text-sm font-bold text-rose-100">
          {current.repeat ? 'Denied person seen again' : 'Unknown person at the site camera'}
        </p>
        {current.note && <p className="text-[11px] text-rose-300 mt-0.5">{current.note}</p>}
        <p className="text-[11px] text-rose-300/80 mt-0.5">Alert {current.id}. Approve or deny access.</p>
        <button
          type="button"
          onClick={() => {
            setCurrent(null);
            navigate('/access');
          }}
          className="mt-2 px-3 py-1.5 rounded-lg bg-rose-500/30 hover:bg-rose-500/40 text-rose-100 text-xs font-bold border border-rose-500/50 transition-colors"
        >
          Review now
        </button>
      </div>
      <button
        type="button"
        onClick={() => setCurrent(null)}
        aria-label="Dismiss"
        className="p-1 rounded-lg text-rose-300 hover:text-rose-100 hover:bg-rose-900/60 transition-colors"
      >
        <X className="w-4 h-4" />
      </button>
    </div>
  );
};
""",
    os.path.join("pages", "SiteAccess", "SiteAccess.tsx"): r"""import React, { useCallback, useEffect, useState } from 'react';
import { Navbar } from '../../components/Navbar/Navbar';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { ErrorAlert } from '../../components/Common/ErrorAlert';
import { EmptyState } from '../../components/Common/EmptyState';
import { useAccessSocket } from '../../hooks/useAccessSocket';
import { useAuth } from '../../context/AuthContext';
import * as api from '../../services/api';
import { AccessAlert, AccessLogEntry, AccessStatus, VisitorPass } from '../../services/api';
import { ShieldAlert, ShieldCheck, UserPlus } from 'lucide-react';

type Tab = 'alerts' | 'passes' | 'log';

const HOUR_CHOICES = [
  { value: '1', label: '1 hour' },
  { value: '2', label: '2 hours' },
  { value: '4', label: '4 hours' },
  { value: '8', label: '8 hours (one shift)' },
  { value: '24', label: '1 day' },
  { value: '72', label: '3 days' },
  { value: '168', label: '1 week' },
];

const fmt = (iso: string | null | undefined) => (iso ? iso.replace('T', ' ') : '-');
const errorText = (err: any, fallback: string) => err.response?.data?.error || err.message || fallback;

const chipClass = (status: string) => {
  switch (status) {
    case 'PENDING':
      return 'bg-amber-500/20 text-amber-300 border-amber-500/40';
    case 'APPROVED':
    case 'ACTIVE':
      return 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40';
    case 'DENIED':
    case 'REVOKED':
      return 'bg-rose-500/20 text-rose-300 border-rose-500/40';
    default:
      return 'bg-slate-700/40 text-slate-300 border-slate-600';
  }
};

const fieldClass =
  'px-3.5 py-2.5 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500';

export const SiteAccess: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';

  const [tab, setTab] = useState<Tab>('alerts');
  const [showResolved, setShowResolved] = useState<boolean>(false);
  const [alerts, setAlerts] = useState<AccessAlert[]>([]);
  const [passes, setPasses] = useState<VisitorPass[]>([]);
  const [log, setLog] = useState<AccessLogEntry[]>([]);
  const [status, setStatus] = useState<AccessStatus | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string>('');

  // Approve form (one alert at a time)
  const [approvingId, setApprovingId] = useState<string | null>(null);
  const [apName, setApName] = useState<string>('');
  const [apReason, setApReason] = useState<string>('');
  const [apArea, setApArea] = useState<string>('');
  const [apHours, setApHours] = useState<string>('8');
  const [busy, setBusy] = useState<boolean>(false);

  // New visitor pass form
  const [showPassForm, setShowPassForm] = useState<boolean>(false);
  const [vpName, setVpName] = useState<string>('');
  const [vpReason, setVpReason] = useState<string>('');
  const [vpArea, setVpArea] = useState<string>('');
  const [vpHours, setVpHours] = useState<string>('8');
  const [vpPhoto, setVpPhoto] = useState<File | null>(null);

  const loadAll = useCallback(async (showSpinner: boolean) => {
    if (showSpinner) setLoading(true);
    try {
      const [a, p, l, s] = await Promise.all([
        api.getAccessAlerts(),
        api.getAccessPasses(),
        api.getAccessLog(),
        api.getAccessStatus(),
      ]);
      setAlerts(a);
      setPasses(p);
      setLog(l);
      setStatus(s);
      setError(null);
    } catch (err: any) {
      setError(errorText(err, 'Failed to load site access data.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isAdmin) {
      setLoading(false);
      return undefined;
    }
    void loadAll(true);
    const timer = window.setInterval(() => void loadAll(false), 10000);
    return () => window.clearInterval(timer);
  }, [isAdmin, loadAll]);

  useAccessSocket(
    { onUnknownFace: () => void loadAll(false), onUpdate: () => void loadAll(false) },
    isAdmin
  );

  const openApprove = (alert: AccessAlert) => {
    setApprovingId(alert.id);
    setApName('');
    setApReason('');
    setApArea('');
    setApHours('8');
    setActionError('');
  };

  const handleApprove = async (alertId: string) => {
    if (!apName.trim()) {
      setActionError("Enter the visitor's name before approving.");
      return;
    }
    setBusy(true);
    setActionError('');
    try {
      await api.approveAccessAlert(alertId, {
        name: apName.trim(),
        reason: apReason.trim(),
        area: apArea.trim(),
        hours: Number(apHours),
      });
      setApprovingId(null);
      await loadAll(false);
    } catch (err: any) {
      setActionError(errorText(err, 'Could not approve this person.'));
    } finally {
      setBusy(false);
    }
  };

  const handleDeny = async (alertId: string) => {
    const note = window.prompt('Reason for denying (optional):', '');
    if (note === null) return;
    setActionError('');
    try {
      await api.denyAccessAlert(alertId, note.trim());
      await loadAll(false);
    } catch (err: any) {
      setActionError(errorText(err, 'Could not deny this person.'));
    }
  };

  const handleCreatePass = async (e: React.FormEvent) => {
    e.preventDefault();
    setActionError('');
    if (!vpName.trim()) {
      setActionError("Enter the visitor's name.");
      return;
    }
    if (!vpPhoto) {
      setActionError('Add a clear, front-facing photo of the visitor.');
      return;
    }
    setBusy(true);
    try {
      await api.createVisitorPass({
        name: vpName.trim(),
        reason: vpReason.trim(),
        area: vpArea.trim(),
        hours: Number(vpHours),
        photo: vpPhoto,
      });
      setVpName('');
      setVpReason('');
      setVpArea('');
      setVpHours('8');
      setVpPhoto(null);
      setShowPassForm(false);
      await loadAll(false);
    } catch (err: any) {
      setActionError(errorText(err, 'Could not create the visitor pass.'));
    } finally {
      setBusy(false);
    }
  };

  const handleRevoke = async (pass: VisitorPass) => {
    if (!window.confirm('Revoke the pass for ' + pass.name + '? They will be flagged as unknown from now on.')) return;
    setActionError('');
    try {
      await api.revokeVisitorPass(pass.id);
      await loadAll(false);
    } catch (err: any) {
      setActionError(errorText(err, 'Could not revoke the pass.'));
    }
  };

  if (!isAdmin) {
    return (
      <div className="min-h-screen bg-[#0F172A] pb-12">
        <Navbar title="Site Access" subtitle="Unknown-face alerts and visitor passes" />
        <div className="p-8 max-w-7xl mx-auto">
          <EmptyState title="Admins only" description="Only an Admin can review site access alerts and visitor passes." />
        </div>
      </div>
    );
  }

  const visibleAlerts = alerts.filter((a) => showResolved || a.status === 'PENDING');
  const tabButton = (id: Tab, label: string, count?: number) => (
    <button
      key={id}
      type="button"
      onClick={() => setTab(id)}
      className={`px-4 py-2 rounded-xl text-xs font-extrabold tracking-wider uppercase transition-all shrink-0 ${
        tab === id
          ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/50'
          : 'bg-slate-900 text-slate-400 border border-slate-800 hover:bg-slate-800'
      }`}
    >
      {label}
      {count ? <span className="ml-2 px-1.5 py-0.5 rounded-full bg-rose-500 text-white text-[10px]">{count}</span> : null}
    </button>
  );

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <Navbar title="Site Access" subtitle="Unknown-face alerts, visitor passes and the access audit log" />

      <div className="p-8 space-y-6 max-w-7xl mx-auto">
        {/* Watcher status */}
        <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 text-xs">
            <span className={`w-2.5 h-2.5 rounded-full ${status?.watcher.running ? 'bg-emerald-400' : 'bg-amber-400'}`} />
            <span className="font-semibold text-slate-200">Face watcher:</span>
            <span className="text-slate-400">{status ? status.watcher.message : 'Checking...'}</span>
            {status?.watcher.running && (
              <span className="text-slate-500">({status.watcher.facesInView} face(s) in view)</span>
            )}
          </div>
          <p className="text-[11px] text-slate-500">
            Enroll your own face as a worker or visitor first, or the camera will flag you too.
          </p>
        </div>

        <div className="flex items-center gap-2 overflow-x-auto pb-2 border-b border-slate-800">
          {tabButton('alerts', 'Alerts', status?.pending)}
          {tabButton('passes', 'Visitor passes')}
          {tabButton('log', 'Audit log')}
        </div>

        {error && <ErrorAlert message={error} onRetry={() => void loadAll(true)} />}
        {actionError && (
          <div role="alert" className="p-3.5 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-300 text-xs">
            {actionError}
          </div>
        )}

        {loading ? (
          <LoadingSpinner message="Loading site access..." size="lg" />
        ) : (
          <>
            {tab === 'alerts' && (
              <div className="space-y-4">
                <label className="flex items-center gap-2 text-xs text-slate-400 w-fit cursor-pointer">
                  <input type="checkbox" checked={showResolved} onChange={(e) => setShowResolved(e.target.checked)} />
                  Show approved and denied alerts too
                </label>

                {visibleAlerts.length === 0 ? (
                  <EmptyState
                    title="No pending alerts"
                    description="Everyone the site camera has seen is an enrolled worker or has an active visitor pass."
                    icon={<ShieldCheck className="w-12 h-12 text-emerald-400/80 mb-3" />}
                  />
                ) : (
                  visibleAlerts.map((alert) => (
                    <div key={alert.id} className="p-5 rounded-2xl bg-slate-900/90 border border-slate-800 shadow-xl">
                      <div className="flex flex-col sm:flex-row gap-4">
                        {alert.snapshotUrl ? (
                          <img
                            src={alert.snapshotUrl}
                            alt="Unknown person"
                            className="w-32 h-32 rounded-xl object-cover border border-slate-700 shrink-0"
                          />
                        ) : (
                          <div className="w-32 h-32 rounded-xl bg-slate-800 border border-slate-700 flex items-center justify-center shrink-0">
                            <ShieldAlert className="w-10 h-10 text-slate-500" />
                          </div>
                        )}
                        <div className="flex-1 min-w-0 space-y-2">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="text-sm font-bold text-slate-100">Unknown person</span>
                            <span className="text-[10px] font-mono text-slate-500">{alert.id}</span>
                            <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-extrabold border ${chipClass(alert.status)}`}>
                              {alert.status}
                            </span>
                          </div>
                          {alert.note && <p className="text-xs text-amber-300">{alert.note}</p>}
                          <p className="text-[11px] text-slate-400">
                            First seen {fmt(alert.firstSeen)}. Last seen {fmt(alert.lastSeen)}. Seen {alert.seenCount} time(s).
                          </p>
                          {alert.status !== 'PENDING' && (
                            <p className="text-[11px] text-slate-500">
                              {alert.status === 'APPROVED' ? 'Approved' : 'Denied'} by {alert.decidedBy || '-'} at{' '}
                              {fmt(alert.decidedAt)}
                              {alert.passId ? ' (pass ' + alert.passId + ')' : ''}
                            </p>
                          )}

                          {alert.status !== 'APPROVED' && approvingId !== alert.id && (
                            <div className="flex items-center gap-2 pt-1">
                              <button
                                type="button"
                                onClick={() => openApprove(alert)}
                                className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs uppercase tracking-wider transition-colors"
                              >
                                Approve
                              </button>
                              {alert.status === 'PENDING' && (
                                <button
                                  type="button"
                                  onClick={() => void handleDeny(alert.id)}
                                  className="px-4 py-2 rounded-xl bg-rose-950/40 hover:bg-rose-900/50 text-rose-300 font-bold text-xs uppercase tracking-wider border border-rose-900/60 transition-colors"
                                >
                                  Deny
                                </button>
                              )}
                            </div>
                          )}

                          {approvingId === alert.id && (
                            <div className="p-4 rounded-xl bg-slate-800/50 border border-slate-700 space-y-3">
                              <p className="text-xs font-semibold text-slate-200">
                                Approving creates a visitor pass. They are recognised only until it ends.
                              </p>
                              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                                <input
                                  type="text"
                                  value={apName}
                                  onChange={(e) => setApName(e.target.value)}
                                  placeholder="Visitor name (required)"
                                  aria-label="Visitor name"
                                  className={fieldClass}
                                />
                                <select
                                  value={apHours}
                                  onChange={(e) => setApHours(e.target.value)}
                                  aria-label="Access time"
                                  className={fieldClass}
                                >
                                  {HOUR_CHOICES.map((h) => (
                                    <option key={h.value} value={h.value}>
                                      {h.label}
                                    </option>
                                  ))}
                                </select>
                                <input
                                  type="text"
                                  value={apReason}
                                  onChange={(e) => setApReason(e.target.value)}
                                  placeholder="Reason, e.g. Delivery"
                                  aria-label="Reason"
                                  className={fieldClass}
                                />
                                <input
                                  type="text"
                                  value={apArea}
                                  onChange={(e) => setApArea(e.target.value)}
                                  placeholder="Allowed area, e.g. Block A (note only)"
                                  aria-label="Allowed area"
                                  className={fieldClass}
                                />
                              </div>
                              <div className="flex items-center gap-2">
                                <button
                                  type="button"
                                  disabled={busy}
                                  onClick={() => void handleApprove(alert.id)}
                                  className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs uppercase tracking-wider disabled:opacity-50 transition-colors"
                                >
                                  {busy ? 'Saving...' : 'Confirm approval'}
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setApprovingId(null)}
                                  className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold text-xs border border-slate-700 transition-colors"
                                >
                                  Cancel
                                </button>
                              </div>
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  ))
                )}
              </div>
            )}

            {tab === 'passes' && (
              <div className="space-y-4">
                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={() => {
                      setShowPassForm((open) => !open);
                      setActionError('');
                    }}
                    className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold text-xs uppercase tracking-wider flex items-center gap-2 shadow-lg shadow-cyan-500/25 transition-all"
                  >
                    <UserPlus className="w-4 h-4" />
                    {showPassForm ? 'Close' : 'New visitor pass'}
                  </button>
                </div>

                {showPassForm && (
                  <form onSubmit={handleCreatePass} className="p-5 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-4">
                    <h2 className="text-sm font-bold text-slate-100">Register a visitor ahead of time</h2>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      <input
                        type="text"
                        value={vpName}
                        onChange={(e) => setVpName(e.target.value)}
                        placeholder="Visitor name (required)"
                        aria-label="Visitor name"
                        className={fieldClass}
                      />
                      <select value={vpHours} onChange={(e) => setVpHours(e.target.value)} aria-label="Access time" className={fieldClass}>
                        {HOUR_CHOICES.map((h) => (
                          <option key={h.value} value={h.value}>
                            {h.label}
                          </option>
                        ))}
                      </select>
                      <input
                        type="text"
                        value={vpReason}
                        onChange={(e) => setVpReason(e.target.value)}
                        placeholder="Reason, e.g. Safety inspection"
                        aria-label="Reason"
                        className={fieldClass}
                      />
                      <input
                        type="text"
                        value={vpArea}
                        onChange={(e) => setVpArea(e.target.value)}
                        placeholder="Allowed area, e.g. Block A (note only)"
                        aria-label="Allowed area"
                        className={fieldClass}
                      />
                    </div>
                    <div>
                      <label
                        htmlFor="visitor-face-photo"
                        className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5"
                      >
                        Face photo (required)
                      </label>
                      <input
                        id="visitor-face-photo"
                        type="file"
                        accept="image/png,image/jpeg,image/webp"
                        onChange={(e) => setVpPhoto(e.target.files?.[0] ?? null)}
                        className="block w-full text-xs text-slate-300 file:mr-3 file:px-3.5 file:py-2 file:rounded-xl file:border-0 file:bg-slate-800 file:text-slate-200 file:font-semibold hover:file:bg-slate-700"
                      />
                      <p className="text-[11px] text-slate-500 mt-1.5">
                        One clear, front-facing photo with only the visitor in it. The pass starts now.
                      </p>
                    </div>
                    <button
                      type="submit"
                      disabled={busy}
                      className="px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs uppercase tracking-wider disabled:opacity-50 transition-colors"
                    >
                      {busy ? 'Saving...' : 'Create pass'}
                    </button>
                  </form>
                )}

                {passes.length === 0 ? (
                  <EmptyState title="No visitor passes" description="Approve an unknown person or register a visitor ahead of time." />
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                    {passes.map((pass) => (
                      <div key={pass.id} className="p-5 rounded-2xl bg-slate-900/90 border border-slate-800 shadow-xl space-y-3">
                        <div className="flex items-start gap-3">
                          {pass.photoUrl ? (
                            <img src={pass.photoUrl} alt={pass.name} className="w-14 h-14 rounded-xl object-cover border border-slate-700" />
                          ) : (
                            <div className="w-14 h-14 rounded-xl bg-slate-800 border border-slate-700" />
                          )}
                          <div className="flex-1 min-w-0">
                            <p className="text-sm font-bold text-slate-100 truncate">{pass.name}</p>
                            <p className="text-[10px] font-mono text-slate-500">{pass.id}</p>
                            <p className="text-[11px] text-slate-400 truncate">{pass.reason || 'No reason given'}</p>
                          </div>
                          <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-extrabold border ${chipClass(pass.status)}`}>
                            {pass.status}
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-400 space-y-0.5">
                          <p>From {fmt(pass.validFrom)}</p>
                          <p>Until {fmt(pass.validUntil)}</p>
                          {pass.area && <p>Area: {pass.area}</p>}
                          <p className="text-slate-500">By {pass.createdBy || '-'}</p>
                        </div>
                        {pass.status !== 'REVOKED' && pass.status !== 'EXPIRED' && (
                          <button
                            type="button"
                            onClick={() => void handleRevoke(pass)}
                            className="px-3 py-1.5 rounded-lg bg-rose-950/40 hover:bg-rose-900/50 text-rose-300 font-bold text-[11px] border border-rose-900/60 transition-colors"
                          >
                            Revoke pass
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {tab === 'log' && (
              <div className="rounded-2xl bg-slate-900 border border-slate-800 shadow-xl overflow-x-auto">
                {log.length === 0 ? (
                  <EmptyState title="Nothing logged yet" description="Alerts, approvals, denials and passes will be listed here." />
                ) : (
                  <table className="w-full text-xs text-left">
                    <thead>
                      <tr className="text-slate-400 uppercase tracking-wider border-b border-slate-800">
                        <th className="px-4 py-3 font-semibold">Time</th>
                        <th className="px-4 py-3 font-semibold">By</th>
                        <th className="px-4 py-3 font-semibold">Action</th>
                        <th className="px-4 py-3 font-semibold">Details</th>
                      </tr>
                    </thead>
                    <tbody>
                      {log.map((entry) => (
                        <tr key={entry.id} className="border-b border-slate-800/60 text-slate-300">
                          <td className="px-4 py-2.5 whitespace-nowrap text-slate-400">{fmt(entry.timestamp)}</td>
                          <td className="px-4 py-2.5 whitespace-nowrap">{entry.actor}</td>
                          <td className="px-4 py-2.5 whitespace-nowrap font-semibold">{entry.action.replace(/_/g, ' ')}</td>
                          <td className="px-4 py-2.5">{entry.detail}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};
""",
}


def read_file(rel):
    path = os.path.join(SRC, rel)
    if not os.path.exists(path):
        sys.exit("Could not find src\\%s. Save this script in the frontend folder (next to package.json)." % rel)
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        text = raw.decode("utf-8-sig" if bom else "utf-8")
    except UnicodeDecodeError:
        sys.exit("src\\%s is not saved as UTF-8. No changes were made." % rel)
    return path, text.replace("\r\n", "\n"), ("utf-8-sig" if bom else "utf-8"), "\r\n" in text


def main():
    files = {rel: read_file(rel) for rel in EDITS}
    if os.path.exists(os.path.join(SRC, "pages", "SiteAccess", "SiteAccess.tsx")) or "getAccessAlerts" in files[API][1]:
        print("The frontend already has this patch. Nothing to do.")
        return
    if "enrollWorkerFace" not in files[API][1]:
        sys.exit("The face registration patch is missing. Run patch_face_frontend.py first.")

    texts = {rel: info[1] for rel, info in files.items()}
    problems = []
    for rel, edits in EDITS.items():
        for name, old, new in edits:
            found = texts[rel].count(old)
            if found != 1:
                problems.append("  - %s: expected 1 match, found %d" % (name, found))
    if problems:
        print("No changes were made. These edits did not match your files:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    notes = []
    for rel, edits in EDITS.items():
        for name, old, new in edits:
            texts[rel] = texts[rel].replace(old, new)
            notes.append(name)

    os.makedirs(BACKUP_DIR, exist_ok=True)
    for rel, (path, original, encoding, crlf) in files.items():
        shutil.copy2(path, os.path.join(BACKUP_DIR, os.path.basename(path)))
        out = texts[rel].replace("\n", "\r\n") if crlf else texts[rel]
        with open(path, "wb") as f:
            f.write(out.encode(encoding))

    for rel, content in NEW_FILES.items():
        target = os.path.join(SRC, rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as f:
            f.write(content.lstrip("\n").encode("utf-8"))
        notes.append("NEW " + rel.replace("\\", "/"))

    for line in notes:
        print("  applied: " + line)
    print("")
    print("Done. Backups are in the step_access_backup folder.")
    print("The running frontend reloads by itself; refresh the browser page.")


if __name__ == "__main__":
    main()
