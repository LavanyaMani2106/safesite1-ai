"""
Step 5B patch for the SafeSite.AI frontend: real sign-in with Admin and User roles.

What it changes:
  1. Login screen signs in against the backend (admin@safesite.com / admin123 and
     supervisor@safesite.com / user123) and sends each person to the right home page.
  2. A signed-in session is kept in the browser and sent with every request.
  3. Admin only pages: Workers (add, edit, remove), Analytics, Reports and a new Accounts page.
     Users see: My Safety (their own score and violations), Dashboard, Live Monitoring,
     Violations and Alerts. The sidebar hides what a person cannot open, and typing an admin
     address as a User sends them back to their home page.
  4. New files: context/AuthContext.tsx (replaced), services/accountsApi.ts,
     components/ProtectedRoute/RoleRoute.tsx, pages/MySafety/MySafety.tsx, pages/Users/Users.tsx.
     App.tsx is replaced with the new routes.

How to run (script saved in the frontend folder, next to package.json):
    python patch_step5b.py

Backups of every file it changes go into the step5_backup folder. Before changing anything it
checks that the rest of your code only uses parts of the sign-in that the new version provides.
If anything does not match, nothing is changed.
"""
import codecs
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
BACKUP_DIR = os.path.join(HERE, "step5_backup")

PROVIDED_AUTH_KEYS = {"user", "token", "isAuthenticated", "isAdmin", "loading", "isLoading", "login", "logout"}
PROVIDED_AUTH_EXPORTS = {"AuthProvider", "useAuth"}

NEW_FILES = {
    "App.tsx": '''import React from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { ProtectedRoute } from './components/ProtectedRoute/ProtectedRoute';
import { RoleRoute, HomeRedirect } from './components/ProtectedRoute/RoleRoute';

import { Login } from './pages/Login/Login';
import { Dashboard } from './pages/Dashboard/Dashboard';
import { LiveMonitoring } from './pages/LiveMonitoring/LiveMonitoring';
import { Violations } from './pages/Violations/Violations';
import { Workers } from './pages/Workers/Workers';
import { Alerts } from './pages/Alerts/Alerts';
import { Analytics } from './pages/Analytics/Analytics';
import { Reports } from './pages/Reports/Reports';
import { MySafety } from './pages/MySafety/MySafety';
import { Users } from './pages/Users/Users';

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          {/* Public Route */}
          <Route path="/login" element={<Login />} />

          {/* Any signed-in person (Admin or User) */}
          <Route element={<ProtectedRoute />}>
            <Route path="/my" element={<MySafety />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/live" element={<LiveMonitoring />} />
            <Route path="/violations" element={<Violations />} />
            <Route path="/alerts" element={<Alerts />} />

            {/* Administrators only */}
            <Route element={<RoleRoute allow={['ADMIN']} />}>
              <Route path="/workers" element={<Workers />} />
              <Route path="/analytics" element={<Analytics />} />
              <Route path="/reports" element={<Reports />} />
              <Route path="/users" element={<Users />} />
            </Route>
          </Route>

          {/* Fallback Redirects */}
          <Route path="/" element={<HomeRedirect />} />
          <Route path="*" element={<HomeRedirect />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
};

export default App;
''',
    "components/ProtectedRoute/RoleRoute.tsx": '''import React from 'react';
import { Navigate, Outlet } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';

export const homePathFor = (role?: string): string => (role === 'ADMIN' ? '/dashboard' : '/my');

// Only lets the listed roles through; everyone else is sent to their own home page.
export const RoleRoute: React.FC<{ allow: string[] }> = ({ allow }) => {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (!allow.includes(user.role)) return <Navigate to={homePathFor(user.role)} replace />;
  return <Outlet />;
};

// "/" and unknown addresses go to the right home page for the signed-in role.
export const HomeRedirect: React.FC = () => {
  const { user } = useAuth();
  return <Navigate to={user ? homePathFor(user.role) : '/login'} replace />;
};
''',
    "context/AuthContext.tsx": '''import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { User } from '../types';
import * as api from '../services/api';
import * as accountsApi from '../services/accountsApi';

const USER_KEY = 'safesite_user';

export interface AuthContextValue {
  user: User | null;
  token: string | null;
  isAuthenticated: boolean;
  isAdmin: boolean;
  loading: boolean;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<User>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

// A sign-in is kept in the browser so a page refresh does not log the person out.
const readSaved = (): { user: User | null; token: string | null } => {
  try {
    const token = localStorage.getItem(api.TOKEN_STORAGE_KEY);
    const raw = localStorage.getItem(USER_KEY);
    if (token && raw) {
      return { user: JSON.parse(raw) as User, token };
    }
  } catch (e) {
    // storage unavailable or unreadable: treat as signed out
  }
  return { user: null, token: null };
};

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(() => readSaved().user);
  const [token, setToken] = useState<string | null>(() => readSaved().token);

  const logout = useCallback(() => {
    try {
      localStorage.removeItem(api.TOKEN_STORAGE_KEY);
      localStorage.removeItem(USER_KEY);
    } catch (e) {
      // ignore
    }
    setUser(null);
    setToken(null);
  }, []);

  // Check that a saved sign-in is still valid (the token expires after 12 hours).
  useEffect(() => {
    if (!token) return;
    accountsApi
      .getCurrentUser()
      .then((fresh) => {
        setUser(fresh);
        try {
          localStorage.setItem(USER_KEY, JSON.stringify(fresh));
        } catch (e) {
          // ignore
        }
      })
      .catch((err: any) => {
        if (err && err.status === 401) logout();
      });
  }, []);

  const login = useCallback(async (email: string, password: string): Promise<User> => {
    const result = await api.login({ email, password });
    try {
      localStorage.setItem(api.TOKEN_STORAGE_KEY, result.token);
      localStorage.setItem(USER_KEY, JSON.stringify(result.user));
    } catch (e) {
      // ignore
    }
    setUser(result.user);
    setToken(result.token);
    return result.user;
  }, []);

  const value: AuthContextValue = {
    user,
    token,
    isAuthenticated: !!user && !!token,
    isAdmin: user?.role === 'ADMIN',
    loading: false,
    isLoading: false,
    login,
    logout,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = (): AuthContextValue => {
  const ctx = useContext<AuthContextValue | undefined>(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside an AuthProvider.');
  }
  return ctx;
};
''',
    "pages/MySafety/MySafety.tsx": '''import React, { useEffect, useState } from 'react';
import { Navbar } from '../../components/Navbar/Navbar';
import { ViolationTable } from '../../components/ViolationTable/ViolationTable';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { ErrorAlert } from '../../components/Common/ErrorAlert';
import * as accountsApi from '../../services/accountsApi';
import { MySummary } from '../../services/accountsApi';
import { ShieldCheck, MapPin, HardHat } from 'lucide-react';

export const MySafety: React.FC = () => {
  const [summary, setSummary] = useState<MySummary | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      setSummary(await accountsApi.getMySummary());
    } catch (err: any) {
      setError(err.message || 'Could not load your safety record.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const worker = summary?.worker || null;
  const scoreColor = (score: number) =>
    score >= 80 ? 'text-emerald-400' : score >= 70 ? 'text-amber-400' : 'text-rose-400';
  const barColor = (score: number) =>
    score >= 80
      ? 'bg-gradient-to-r from-emerald-500 to-teal-400'
      : score >= 70
      ? 'bg-gradient-to-r from-amber-500 to-yellow-400'
      : 'bg-gradient-to-r from-rose-600 to-red-500';

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <Navbar title="My Safety" subtitle="Your personal compliance record and logged violations" />

      <div className="p-8 space-y-6 max-w-7xl mx-auto">
        {error && <ErrorAlert message={error} onRetry={load} />}

        {loading ? (
          <LoadingSpinner message="Loading your safety record..." size="lg" />
        ) : summary && !worker ? (
          <div className="p-6 rounded-2xl bg-slate-900 border border-slate-800 text-sm text-slate-300">
            <p className="font-bold text-slate-100 mb-1">Hello, {summary.user.name}</p>
            <p>
              Your account is not linked to a worker record yet. Ask an administrator to link it, and your
              personal score and violations will appear here.
            </p>
          </div>
        ) : summary && worker ? (
          <>
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="p-6 rounded-2xl bg-slate-900/90 border border-slate-800 shadow-xl lg:col-span-2">
                <div className="flex items-center gap-3 mb-5">
                  <div className="p-2.5 rounded-xl bg-cyan-500/15 border border-cyan-500/30 text-cyan-400">
                    <ShieldCheck className="w-6 h-6" />
                  </div>
                  <div>
                    <h2 className="text-xl font-black text-slate-100 font-outfit">{worker.name}</h2>
                    <p className="text-xs text-slate-400 font-mono">{worker.id}</p>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-5 text-xs">
                  <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-2 text-slate-300">
                    <HardHat className="w-4 h-4 text-slate-500" /> {worker.role}
                  </div>
                  <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-2 text-slate-300">
                    <MapPin className="w-4 h-4 text-slate-500" /> {worker.assignedZone}
                  </div>
                </div>

                <div className="space-y-1.5">
                  <div className="flex justify-between text-xs font-semibold">
                    <span className="text-slate-400">Safety Compliance Score</span>
                    <span className={scoreColor(worker.safetyScore)}>{worker.safetyScore}%</span>
                  </div>
                  <div className="w-full h-2.5 bg-slate-800 rounded-full overflow-hidden">
                    <div
                      style={{ width: worker.safetyScore + '%' }}
                      className={'h-full rounded-full transition-all duration-500 ' + barColor(worker.safetyScore)}
                    />
                  </div>
                </div>
              </div>

              <div className="p-6 rounded-2xl bg-slate-900/90 border border-slate-800 shadow-xl flex flex-col justify-center text-center">
                <p className="text-xs uppercase tracking-wider font-bold text-slate-500">Violations logged</p>
                <p className={'text-5xl font-black mt-2 ' + (worker.violationCount === 0 ? 'text-emerald-400' : 'text-rose-400')}>
                  {worker.violationCount}
                </p>
                <p className="text-[11px] text-slate-500 mt-2">Each violation lowers the score by 15 points.</p>
              </div>
            </div>

            <h3 className="text-lg font-bold text-slate-100 font-outfit">My violation history</h3>
            <ViolationTable violations={summary.violations} showFilters={false} />
          </>
        ) : null}
      </div>
    </div>
  );
};
''',
    "pages/Users/Users.tsx": '''import React, { useEffect, useState } from 'react';
import { Navbar } from '../../components/Navbar/Navbar';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { ErrorAlert } from '../../components/Common/ErrorAlert';
import * as api from '../../services/api';
import * as accountsApi from '../../services/accountsApi';
import { useAuth } from '../../context/AuthContext';
import { User, Worker } from '../../types';
import { UserCog, Plus, Trash2 } from 'lucide-react';

const EMPTY_FORM = { name: '', email: '', password: '', role: 'USER' as 'ADMIN' | 'USER', workerId: '' };
const INPUT_CLASS =
  'w-full px-3 py-2 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500';

export const Users: React.FC = () => {
  const { user: me } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [workers, setWorkers] = useState<Worker[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState<boolean>(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState<string>('');
  const [saving, setSaving] = useState<boolean>(false);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [userList, workerList] = await Promise.all([accountsApi.getUsers(), api.getWorkers()]);
      setUsers(userList);
      setWorkers(workerList);
    } catch (err: any) {
      setError(err.message || 'Could not load the accounts.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const workerName = (id?: string | null) => {
    if (!id) return '-';
    const found = workers.find((w) => w.id === id);
    return found ? found.name + ' (' + id + ')' : id;
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError('');
    setSaving(true);
    try {
      await accountsApi.createUser({
        name: form.name,
        email: form.email,
        password: form.password,
        role: form.role,
        workerId: form.workerId || undefined,
      });
      setForm(EMPTY_FORM);
      setShowForm(false);
      await load();
    } catch (err: any) {
      setFormError(err.message || 'Could not create the account.');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (target: User) => {
    if (!window.confirm('Delete the account for ' + target.name + ' (' + target.email + ')?')) return;
    try {
      await accountsApi.deleteUser(target.id);
      await load();
    } catch (err: any) {
      setError(err.message || 'Could not delete the account.');
    }
  };

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <Navbar title="Accounts" subtitle="Administrator and supervisor sign-in accounts" />

      <div className="p-8 space-y-6 max-w-7xl mx-auto">
        <div className="flex items-center justify-between gap-4">
          <h1 className="text-2xl font-black text-slate-100 font-outfit flex items-center gap-2.5">
            <UserCog className="w-7 h-7 text-cyan-400" />
            Account Management
          </h1>
          <button
            type="button"
            onClick={() => {
              setShowForm(!showForm);
              setFormError('');
            }}
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-xs font-bold"
          >
            <Plus className="w-4 h-4" /> Add Account
          </button>
        </div>

        {error && <ErrorAlert message={error} onRetry={load} />}

        {showForm && (
          <form onSubmit={handleCreate} className="p-5 rounded-2xl bg-slate-900 border border-slate-800 space-y-4">
            {formError && (
              <div className="p-3 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-300 text-xs">{formError}</div>
            )}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1">Full name</label>
                <input className={INPUT_CLASS} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
              </div>
              <div>
                <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1">Email</label>
                <input type="email" className={INPUT_CLASS} value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
              </div>
              <div>
                <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1">Password (min 6)</label>
                <input type="password" className={INPUT_CLASS} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
              </div>
              <div>
                <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1">Role</label>
                <select
                  className={INPUT_CLASS}
                  value={form.role}
                  onChange={(e) => setForm({ ...form, role: e.target.value as 'ADMIN' | 'USER' })}
                >
                  <option value="USER">User (supervisor)</option>
                  <option value="ADMIN">Administrator</option>
                </select>
              </div>
              <div className="md:col-span-2">
                <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1">Linked worker (optional)</label>
                <select className={INPUT_CLASS} value={form.workerId} onChange={(e) => setForm({ ...form, workerId: e.target.value })}>
                  <option value="">Not linked</option>
                  {workers.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name} ({w.id})
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowForm(false)} className="px-4 py-2 rounded-xl bg-slate-800 text-slate-300 text-xs font-semibold">
                Cancel
              </button>
              <button type="submit" disabled={saving} className="px-4 py-2 rounded-xl bg-cyan-500 text-slate-950 text-xs font-bold disabled:opacity-50">
                {saving ? 'Saving...' : 'Create account'}
              </button>
            </div>
          </form>
        )}

        {loading ? (
          <LoadingSpinner message="Loading accounts..." size="lg" />
        ) : (
          <div className="rounded-2xl bg-slate-900 border border-slate-800 overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 uppercase tracking-wider text-[10px] border-b border-slate-800">
                <tr>
                  <th className="px-4 py-3">Name</th>
                  <th className="px-4 py-3">Email</th>
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Linked worker</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id} className="border-b border-slate-800/60 text-slate-200">
                    <td className="px-4 py-3 font-semibold">{u.name}</td>
                    <td className="px-4 py-3 text-slate-400">{u.email}</td>
                    <td className="px-4 py-3">
                      <span
                        className={
                          'px-2.5 py-1 rounded-full text-[10px] font-extrabold border ' +
                          (u.role === 'ADMIN'
                            ? 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40'
                            : 'bg-slate-700/40 text-slate-300 border-slate-600/60')
                        }
                      >
                        {u.role === 'ADMIN' ? 'ADMINISTRATOR' : 'USER'}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-400">{workerName(u.workerId)}</td>
                    <td className="px-4 py-3 text-right">
                      {me && me.id === u.id ? (
                        <span className="text-[10px] text-slate-500">You</span>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleDelete(u)}
                          title="Delete account"
                          className="p-1.5 rounded-lg bg-slate-800 hover:bg-rose-900/60 text-rose-400 border border-slate-700"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
''',
    "services/accountsApi.ts": '''import { httpClient, toApiError } from './api';
import { User, Violation } from '../types';

export interface WorkerInput {
  name: string;
  role: string;
  assignedZone: string;
}

export interface WorkerRecord {
  id: string;
  name: string;
  role: string;
  assignedZone: string;
}

export interface MyWorker {
  id: string;
  name: string;
  role: string;
  assignedZone: string;
  violationCount: number;
  safetyScore: number;
}

export interface MySummary {
  user: User;
  worker: MyWorker | null;
  violations: Violation[];
}

export interface NewUserInput {
  name: string;
  email: string;
  password: string;
  role: 'ADMIN' | 'USER';
  workerId?: string;
}

async function call<T>(request: () => Promise<{ data: T }>, fallback: string): Promise<T> {
  try {
    const res = await request();
    return res.data;
  } catch (err) {
    throw toApiError(err, fallback);
  }
}

export const getCurrentUser = (): Promise<User> =>
  call<User>(() => httpClient.get('/auth/me'), 'Could not check the sign-in.');

export const getMySummary = (): Promise<MySummary> =>
  call<MySummary>(() => httpClient.get('/me/summary'), 'Could not load your safety record.');

export const addWorker = (data: WorkerInput): Promise<WorkerRecord> =>
  call<WorkerRecord>(() => httpClient.post('/workers', data), 'Could not add the worker.');

export const updateWorker = (id: string, data: WorkerInput): Promise<WorkerRecord> =>
  call<WorkerRecord>(() => httpClient.put('/workers/' + id, data), 'Could not update the worker.');

export const deleteWorker = (id: string): Promise<{ deleted: string }> =>
  call<{ deleted: string }>(() => httpClient.delete('/workers/' + id), 'Could not remove the worker.');

export const getUsers = (): Promise<User[]> =>
  call<User[]>(() => httpClient.get('/users'), 'Could not load the accounts.');

export const createUser = (data: NewUserInput): Promise<User> =>
  call<User>(() => httpClient.post('/users', data), 'Could not create the account.');

export const deleteUser = (id: string): Promise<{ deleted: string }> =>
  call<{ deleted: string }>(() => httpClient.delete('/users/' + id), 'Could not delete the account.');
''',
}

# ---------------------------------------------------------------------------------------
# Edits to existing files. Each one is a single exact piece of text that must occur once.
# ---------------------------------------------------------------------------------------
EDITS = {}


def edit(rel, name, old, new):
    EDITS.setdefault(os.path.join(*rel.split("/")), []).append((name, old, new))


# ---- types ------------------------------------------------------------------------------
edit("types/index.ts", "types: User role and workerId",
     """role: 'SAFETY_OFFICER' | 'SITE_MANAGER' | 'ADMIN';""",
     """role: 'SAFETY_OFFICER' | 'SITE_MANAGER' | 'ADMIN' | 'USER';
  workerId?: string | null;""")

# ---- services/api.ts ---------------------------------------------------------------------
edit("services/api.ts", "api.ts: token header and error helper",
     """// Helper for simulated network delay in Phase 1 mock mode""",
     '''export const TOKEN_STORAGE_KEY = 'safesite_token';

// Send the signed-in person's token with every request to the backend.
httpClient.interceptors.request.use((config: any) => {
  try {
    const token = localStorage.getItem(TOKEN_STORAGE_KEY);
    if (token) {
      config.headers = config.headers || {};
      config.headers.Authorization = 'Bearer ' + token;
    }
  } catch (e) {
    // storage unavailable: send the request without a token
  }
  return config;
});

// Turns a failed request into an Error with a readable message (and the HTTP status, if there was one).
export const toApiError = (err: any, fallback: string): Error => {
  const status = err && err.response ? err.response.status : undefined;
  let message: string = fallback;
  if (err && err.response && err.response.data && err.response.data.error) {
    message = err.response.data.error;
  } else if (err && err.request && !err.response) {
    message = 'Cannot reach the server. Is the backend running?';
  } else if (err && err.message) {
    message = err.message;
  }
  const error: any = new Error(message);
  error.status = status;
  return error as Error;
};

// Helper for simulated network delay in Phase 1 mock mode''')

edit("services/api.ts", "api.ts: real login",
     """export const login = async (credentials: { email: string; password: string }): Promise<{ user: User; token: string }> => {""",
     """export const login = async (credentials: { email: string; password: string }): Promise<{ user: User; token: string }> => {
  try {
    const res = await httpClient.post('/auth/login', credentials);
    return res.data;
  } catch (err) {
    throw toApiError(err, 'Failed to sign in.');
  }
};

// The old sample login, kept for reference only. It is no longer used.
export const legacyMockLogin = async (credentials: { email: string; password: string }): Promise<{ user: User; token: string }> => {""")

# ---- pages/Login/Login.tsx ---------------------------------------------------------------
edit("pages/Login/Login.tsx", "Login: default email", """useState<string>('admin@safety.ai')""", """useState<string>('admin@safesite.com')""")
edit("pages/Login/Login.tsx", "Login: default password", """useState<string>('password123')""", """useState<string>('admin123')""")
edit("pages/Login/Login.tsx", "Login: keep the signed-in person", """await login(email, password);""", """const signedIn = await login(email, password);""")
edit("pages/Login/Login.tsx", "Login: go to the role's home page", """navigate('/dashboard');""", """navigate(signedIn.role === 'ADMIN' ? '/dashboard' : '/my');""")
edit("pages/Login/Login.tsx", "Login: heading", """Officer Sign In""", """Sign In""")
edit("pages/Login/Login.tsx", "Login: description", """Enter your officer credentials to access site monitoring.""", """Sign in with your administrator or supervisor account.""")
edit("pages/Login/Login.tsx", "Login: placeholder", """placeholder="admin@safety.ai\"""", """placeholder="you@company.com\"""")
edit("pages/Login/Login.tsx", "Login: demo box shape",
     """<div className="inline-flex items-center gap-1.5 text-[11px] text-slate-400 bg-slate-800/40 px-3 py-1 rounded-full border border-slate-700/40">""",
     """<div className="inline-flex items-center gap-2 text-[11px] text-slate-400 bg-slate-800/40 px-3 py-2 rounded-xl border border-slate-700/40 text-left">""")
edit("pages/Login/Login.tsx", "Login: demo accounts",
     """<span>Mock Auth: admin@safety.ai / password123</span>""",
     """<span>Admin: admin@safesite.com / admin123<br />User: supervisor@safesite.com / user123</span>""")

# ---- components/Sidebar/Sidebar.tsx --------------------------------------------------------
edit("components/Sidebar/Sidebar.tsx", "Sidebar: account icon",
     """import { useAuth } from '../../context/AuthContext';""",
     """import { useAuth } from '../../context/AuthContext';
import { UserCog } from 'lucide-react';""")
edit("components/Sidebar/Sidebar.tsx", "Sidebar: menu with roles",
     """const navItems = [""",
     """const navItems: { label: string; path: string; icon: React.ElementType; roles?: string[] }[] = [
    { label: 'My Safety', path: '/my', icon: ShieldCheck, roles: ['USER'] },""")
edit("components/Sidebar/Sidebar.tsx", "Sidebar: Workers is admin only",
     """{ label: 'Workers', path: '/workers', icon: Users },""",
     """{ label: 'Workers', path: '/workers', icon: Users, roles: ['ADMIN'] },""")
edit("components/Sidebar/Sidebar.tsx", "Sidebar: Analytics is admin only",
     """{ label: 'Analytics', path: '/analytics', icon: BarChart3 },""",
     """{ label: 'Analytics', path: '/analytics', icon: BarChart3, roles: ['ADMIN'] },""")
edit("components/Sidebar/Sidebar.tsx", "Sidebar: Reports and Accounts are admin only",
     """{ label: 'Reports', path: '/reports', icon: FileText },""",
     """{ label: 'Reports', path: '/reports', icon: FileText, roles: ['ADMIN'] },
    { label: 'Accounts', path: '/users', icon: UserCog, roles: ['ADMIN'] },""")
edit("components/Sidebar/Sidebar.tsx", "Sidebar: show only allowed items",
     """{navItems.map((item) => {""",
     """{navItems.filter((item) => !item.roles || (!!user && item.roles.includes(user.role))).map((item) => {""")
edit("components/Sidebar/Sidebar.tsx", "Sidebar: role under the name",
     """<p className="text-[10px] text-slate-400 truncate">{user?.email || 'admin@safety.ai'}</p>""",
     """<p className="text-[10px] text-slate-400 truncate">{user?.email || ''}</p>
              <p className="text-[10px] font-bold uppercase tracking-wider text-cyan-400 truncate">
                {user?.role === 'ADMIN' ? 'Administrator' : 'User'}
              </p>""")
edit("components/Sidebar/Sidebar.tsx", "Sidebar: Sign Out label", """Sign Out (Mock)""", """Sign Out""")

# ---- pages/Workers/Workers.tsx --------------------------------------------------------------
edit("pages/Workers/Workers.tsx", "Workers: icons",
     """import { Users, Search, ShieldCheck, ShieldAlert, CheckCircle2, XCircle, Clock } from 'lucide-react';""",
     """import { Users, Search, ShieldCheck, ShieldAlert, CheckCircle2, XCircle, Clock, Plus, Pencil, Trash2, X } from 'lucide-react';""")
edit("pages/Workers/Workers.tsx", "Workers: management api",
     """import * as api from '../../services/api';""",
     """import * as api from '../../services/api';
import * as accountsApi from '../../services/accountsApi';""")
edit("pages/Workers/Workers.tsx", "Workers: form state",
     """const [statusFilter, setStatusFilter] = useState<string>('ALL');""",
     """const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [showForm, setShowForm] = useState<boolean>(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState({ name: '', role: '', assignedZone: '' });
  const [formError, setFormError] = useState<string>('');
  const [saving, setSaving] = useState<boolean>(false);""")
edit("pages/Workers/Workers.tsx", "Workers: add, edit and remove actions",
     """const getStatusBadge = (status: WorkerStatus) => {""",
     '''const openAddForm = () => {
    setEditingId(null);
    setForm({ name: '', role: '', assignedZone: '' });
    setFormError('');
    setShowForm(true);
  };

  const openEditForm = (worker: Worker) => {
    setEditingId(worker.id);
    setForm({ name: worker.name, role: worker.role, assignedZone: worker.assignedZone });
    setFormError('');
    setShowForm(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) {
      setFormError('Worker name is required.');
      return;
    }
    setSaving(true);
    setFormError('');
    try {
      if (editingId) {
        await accountsApi.updateWorker(editingId, form);
      } else {
        await accountsApi.addWorker(form);
      }
      setShowForm(false);
      await fetchWorkers();
    } catch (err: any) {
      setFormError(err.message || 'Could not save the worker.');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (worker: Worker) => {
    if (!window.confirm('Remove ' + worker.name + ' (' + worker.id + ') from the roster? Their past violations stay in the log.')) return;
    try {
      await accountsApi.deleteWorker(worker.id);
      await fetchWorkers();
    } catch (err: any) {
      setError(err.message || 'Could not remove the worker.');
    }
  };

  const getStatusBadge = (status: WorkerStatus) => {''')
edit("pages/Workers/Workers.tsx", "Workers: Add Worker button",
     """<span className="text-xs text-slate-400 font-medium">Compliance Filter:</span>""",
     """<button
                  type="button"
                  onClick={openAddForm}
                  className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-xs font-bold"
                >
                  <Plus className="w-4 h-4" /> Add Worker
                </button>
                <span className="text-xs text-slate-400 font-medium">Compliance Filter:</span>""")
edit("pages/Workers/Workers.tsx", "Workers: edit and delete buttons on each card",
     """{getStatusBadge(worker.status)}""",
     """<div className="flex flex-col items-end gap-2">
                          {getStatusBadge(worker.status)}
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => openEditForm(worker)}
                              title="Edit worker"
                              className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-cyan-400 border border-slate-700"
                            >
                              <Pencil className="w-3.5 h-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDelete(worker)}
                              title="Remove worker"
                              className="p-1.5 rounded-lg bg-slate-800 hover:bg-rose-900/60 text-rose-400 border border-slate-700"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        </div>""")
edit("pages/Workers/Workers.tsx", "Workers: add and edit form",
     """</>""",
     """{showForm && (
              <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
                <form onSubmit={handleSave} className="w-full max-w-md bg-slate-900 border border-slate-700 rounded-2xl p-6 shadow-2xl space-y-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-lg font-bold text-slate-100 font-outfit">
                      {editingId ? 'Edit Worker ' + editingId : 'Add Worker'}
                    </h3>
                    <button type="button" onClick={() => setShowForm(false)} className="text-slate-400 hover:text-slate-200">
                      <X className="w-5 h-5" />
                    </button>
                  </div>
                  {formError && (
                    <div className="p-3 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-300 text-xs">{formError}</div>
                  )}
                  <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1">Full name</label>
                    <input
                      value={form.name}
                      onChange={(e) => setForm({ ...form, name: e.target.value })}
                      className="w-full px-3 py-2 text-xs bg-slate-800/80 text-slate-100 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1">Trade / role</label>
                    <input
                      value={form.role}
                      onChange={(e) => setForm({ ...form, role: e.target.value })}
                      placeholder="e.g. Electrician"
                      className="w-full px-3 py-2 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1">Assigned zone</label>
                    <input
                      value={form.assignedZone}
                      onChange={(e) => setForm({ ...form, assignedZone: e.target.value })}
                      placeholder="e.g. Zone A - Foundation"
                      className="w-full px-3 py-2 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500"
                    />
                  </div>
                  <div className="flex justify-end gap-2 pt-1">
                    <button type="button" onClick={() => setShowForm(false)} className="px-4 py-2 rounded-xl bg-slate-800 text-slate-300 text-xs font-semibold">
                      Cancel
                    </button>
                    <button type="submit" disabled={saving} className="px-4 py-2 rounded-xl bg-cyan-500 text-slate-950 text-xs font-bold disabled:opacity-50">
                      {saving ? 'Saving...' : editingId ? 'Save changes' : 'Add worker'}
                    </button>
                  </div>
                </form>
              </div>
            )}
          </>""")


def read_text(path):
    raw = open(path, "rb").read()
    encoding = "utf-8-sig" if raw.startswith(codecs.BOM_UTF8) else "utf-8"
    try:
        text = raw.decode(encoding)
    except UnicodeDecodeError:
        sys.exit("%s is not saved as UTF-8. No changes were made." % os.path.relpath(path, HERE))
    return text.replace("\r\n", "\n"), encoding, "\r\n" in text


def main():
    if not os.path.isdir(SRC):
        sys.exit("Could not find the src folder. Save this script in the frontend folder "
                 "(next to package.json) and run it again.")

    api_path = os.path.join(SRC, "services", "api.ts")
    if os.path.exists(api_path) and "TOKEN_STORAGE_KEY" in read_text(api_path)[0]:
        print("The frontend already has this patch. Nothing to do.")
        return

    problems = []
    needed = list(EDITS) + ["App.tsx", os.path.join("context", "AuthContext.tsx")]
    for rel in needed:
        if not os.path.exists(os.path.join(SRC, rel)):
            problems.append("  - src\\%s was not found" % rel)

    # The new AuthContext replaces the old one, so make sure nothing else needs more than it offers.
    own = {os.path.normpath(p) for p in NEW_FILES}
    for folder, _dirs, names in os.walk(SRC):
        for name in names:
            if not name.endswith((".ts", ".tsx")):
                continue
            full = os.path.join(folder, name)
            rel = os.path.normpath(os.path.relpath(full, SRC))
            if rel in own:
                continue
            text = read_text(full)[0]
            for match in re.finditer(r"import\s*\{([^}]*)\}\s*from\s*['\"][./]*context/AuthContext['\"]", text):
                for item in match.group(1).split(","):
                    item = item.strip().split(" as ")[0].strip()
                    if item and item not in PROVIDED_AUTH_EXPORTS:
                        problems.append("  - src\\%s imports '%s' from AuthContext" % (rel, item))
            destructured = 0
            for match in re.finditer(r"const\s*\{([^}]*)\}\s*=\s*useAuth\(\)", text):
                destructured += 1
                for item in match.group(1).split(","):
                    key = item.strip().split(":")[0].strip()
                    if key and key not in PROVIDED_AUTH_KEYS:
                        problems.append("  - src\\%s uses '%s' from useAuth()" % (rel, key))
            if text.count("useAuth()") > destructured:
                problems.append("  - src\\%s uses useAuth() in a way this patch cannot check" % rel)

    texts = {}
    for rel, edits in EDITS.items():
        full = os.path.join(SRC, rel)
        if not os.path.exists(full):
            continue
        text, encoding, crlf = read_text(full)
        texts[rel] = [text, encoding, crlf]
        for name, old, new in edits:
            found = text.count(old)
            if found != 1:
                problems.append("  - %s: expected 1 match, found %d" % (name, found))

    app_path = os.path.join(SRC, "App.tsx")
    if os.path.exists(app_path) and "<Route element={<ProtectedRoute />}>" not in read_text(app_path)[0]:
        problems.append("  - App.tsx does not look like the expected file")

    if problems:
        print("No changes were made. These checks failed:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    # Apply the edits in memory first, then write everything.
    notes = []
    for rel, edits in EDITS.items():
        for name, old, new in edits:
            texts[rel][0] = texts[rel][0].replace(old, new)
            notes.append(name)

    os.makedirs(BACKUP_DIR, exist_ok=True)
    touched = list(EDITS) + ["App.tsx", os.path.join("context", "AuthContext.tsx")]
    for rel in touched:
        shutil.copy2(os.path.join(SRC, rel), os.path.join(BACKUP_DIR, rel.replace(os.sep, "_")))

    for rel, (text, encoding, crlf) in texts.items():
        out = text.replace("\n", "\r\n") if crlf else text
        with open(os.path.join(SRC, rel), "wb") as f:
            f.write(out.encode(encoding))

    for rel, content in NEW_FILES.items():
        path = os.path.join(SRC, os.path.normpath(rel))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content.encode("utf-8"))
        notes.append("wrote src/" + rel)

    for line in notes:
        print("  applied: " + line)
    print("")
    print("Done. Backups of the changed files are in the step5_backup folder.")
    print("The running frontend reloads by itself; refresh the browser page.")


if __name__ == "__main__":
    main()
