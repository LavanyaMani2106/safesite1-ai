import React, { useEffect, useState } from 'react';
import { Navbar } from '../../components/Navbar/Navbar';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { ErrorAlert } from '../../components/Common/ErrorAlert';
import { EmptyState } from '../../components/Common/EmptyState';
import * as api from '../../services/api';
import { Worker, WorkerStatus } from '../../types';
import { useAuth } from '../../context/AuthContext';
import { Users, Search, ShieldCheck, ShieldAlert, CheckCircle2, XCircle, Clock, Plus, Trash2 } from 'lucide-react';

export const Workers: React.FC = () => {
  const [workers, setWorkers] = useState<Worker[]>([]);
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');

  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';
  const [showAdd, setShowAdd] = useState<boolean>(false);
  const [newName, setNewName] = useState<string>('');
  const [newRole, setNewRole] = useState<string>('');
  const [newZone, setNewZone] = useState<string>('');
  const [newPhoto, setNewPhoto] = useState<File | null>(null);
  const [newDays, setNewDays] = useState<string>('7');
  const [formError, setFormError] = useState<string>('');
  const [saving, setSaving] = useState<boolean>(false);

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchWorkers = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getWorkers();
      setWorkers(data);
    } catch (err: any) {
      setError(err.message || 'Failed to load worker safety roster.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchWorkers();
  }, []);

  const handleAddWorker = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError('');
    if (!newName.trim()) {
      setFormError('Please enter the worker name.');
      return;
    }
    if (!newPhoto) {
      setFormError('Please add a clear, front-facing photo of the worker.');
      return;
    }
    setSaving(true);
    try {
      await api.addWorker({
        name: newName.trim(),
        role: newRole.trim() || undefined,
        assignedZone: newZone.trim() || undefined,
        photo: newPhoto,
        days: Number(newDays),
      });
      setNewName('');
      setNewRole('');
      setNewZone('');
      setNewPhoto(null);
      setNewDays('7');
      setShowAdd(false);
      await fetchWorkers();
    } catch (err: any) {
      setFormError(err.response?.data?.error || err.message || 'Could not register the worker.');
    } finally {
      setSaving(false);
    }
  };

  const handleRenew = async (worker: Worker) => {
    const answer = window.prompt('Extend ' + worker.name + "'s site access by how many days? (1-90)", '7');
    if (answer === null) return;
    const days = Number(answer);
    if (!Number.isInteger(days) || days < 1 || days > 90) {
      window.alert('Enter a whole number of days from 1 to 90.');
      return;
    }
    try {
      const result = await api.renewWorker(worker.id, days);
      setWorkers((prev) =>
        prev.map((w) => (w.id === worker.id ? { ...w, accessUntil: result.accessUntil, accessStatus: result.accessStatus } : w))
      );
    } catch (err: any) {
      window.alert(err.response?.data?.error || err.message || 'Could not renew the access.');
    }
  };

  const handleEnrollFace = async (worker: Worker, e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    try {
      const result = await api.enrollWorkerFace(worker.id, file);
      setWorkers((prev) =>
        prev.map((w) =>
          w.id === worker.id ? { ...w, faceEnrolled: true, avatarUrl: result.avatarUrl || w.avatarUrl } : w
        )
      );
    } catch (err: any) {
      window.alert(err.response?.data?.error || err.message || 'Could not enroll the face photo.');
    }
  };

  const handleDeleteWorker = async (worker: Worker) => {
    if (!window.confirm('Remove ' + worker.name + ' (' + worker.id + ') from the roster?')) return;
    try {
      await api.deleteWorker(worker.id);
      setWorkers((prev) => prev.filter((w) => w.id !== worker.id));
    } catch (err: any) {
      window.alert(err.response?.data?.error || err.message || 'Could not remove the worker.');
    }
  };

  const getStatusBadge = (status: WorkerStatus) => {
    switch (status) {
      case 'SAFE':
        return <span className="px-2.5 py-1 rounded-full text-[10px] font-extrabold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">COMPLIANT</span>;
      case 'VIOLATION':
        return <span className="px-2.5 py-1 rounded-full text-[10px] font-extrabold bg-rose-500/20 text-rose-300 border border-rose-500/40">VIOLATION ACTIVE</span>;
      default:
        return <span className="px-2.5 py-1 rounded-full text-[10px] font-extrabold bg-amber-500/20 text-amber-300 border border-amber-500/40">AT RISK</span>;
    }
  };

  const filteredWorkers = workers.filter((w) => {
    const matchesSearch =
      w.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      w.id.toLowerCase().includes(searchTerm.toLowerCase()) ||
      w.role.toLowerCase().includes(searchTerm.toLowerCase()) ||
      w.assignedZone.toLowerCase().includes(searchTerm.toLowerCase());

    const matchesStatus = statusFilter === 'ALL' || w.status === statusFilter;
    return matchesSearch && matchesStatus;
  });

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <Navbar title="Worker Safety Roster" subtitle="Individual Compliance Scores & PPE Status History" />

      <div className="p-8 space-y-6 max-w-7xl mx-auto">
        {isAdmin && (
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => {
                setShowAdd((open) => !open);
                setFormError('');
              }}
              className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold text-xs uppercase tracking-wider flex items-center gap-2 shadow-lg shadow-cyan-500/25 transition-all"
            >
              <Plus className="w-4 h-4" />
              {showAdd ? 'Close' : 'Register Worker'}
            </button>
          </div>
        )}

        {isAdmin && showAdd && (
          <form onSubmit={handleAddWorker} className="p-5 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-4">
            <h2 className="text-sm font-bold text-slate-100">Register a new worker</h2>
            {formError && (
              <div role="alert" className="p-3 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-300 text-xs">
                {formError}
              </div>
            )}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <input
                type="text"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Full name (required)"
                aria-label="Worker name"
                className="px-3.5 py-2.5 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500"
              />
              <input
                type="text"
                value={newRole}
                onChange={(e) => setNewRole(e.target.value)}
                placeholder="Trade, e.g. Electrician"
                aria-label="Worker trade"
                className="px-3.5 py-2.5 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500"
              />
              <input
                type="text"
                value={newZone}
                onChange={(e) => setNewZone(e.target.value)}
                placeholder="Assigned zone, e.g. Zone A"
                aria-label="Assigned zone"
                className="px-3.5 py-2.5 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500"
              />
            </div>
            <div>
              <label
                htmlFor="worker-access-days"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5"
              >
                Site access for
              </label>
              <select
                id="worker-access-days"
                value={newDays}
                onChange={(e) => setNewDays(e.target.value)}
                className="px-3.5 py-2.5 text-xs bg-slate-800 text-slate-200 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500"
              >
                {[
                  ['1', '1 day'],
                  ['3', '3 days'],
                  ['7', '1 week'],
                  ['14', '2 weeks'],
                  ['30', '30 days'],
                  ['60', '60 days'],
                  ['90', '90 days'],
                ].map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
              <p className="text-[11px] text-slate-500 mt-1.5">
                After this the worker cannot sign in and the site camera flags their face. You can renew it later.
              </p>
            </div>
            <div>
              <label
                htmlFor="worker-face-photo"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5"
              >
                Face photo (required)
              </label>
              <input
                id="worker-face-photo"
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={(e) => setNewPhoto(e.target.files?.[0] ?? null)}
                className="block w-full text-xs text-slate-300 file:mr-3 file:px-3.5 file:py-2 file:rounded-xl file:border-0 file:bg-slate-800 file:text-slate-200 file:font-semibold hover:file:bg-slate-700"
              />
              <p className="text-[11px] text-slate-500 mt-1.5">
                One clear, front-facing photo with only this worker in it. The worker's face is checked against it when
                they create their login.
              </p>
            </div>
            <button
              type="submit"
              disabled={saving}
              className="px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs uppercase tracking-wider disabled:opacity-50 transition-colors"
            >
              {saving ? 'Saving...' : 'Save Worker'}
            </button>
          </form>
        )}

        {error && <ErrorAlert message={error} onRetry={fetchWorkers} />}

        {loading ? (
          <LoadingSpinner message="Auditing active worker compliance profiles..." size="lg" />
        ) : (
          <>
            {/* Search & Filter Header */}
            <div className="flex flex-col sm:flex-row items-center justify-between gap-4 p-4 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl">
              <div className="relative w-full sm:w-80">
                <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  placeholder="Search by worker name, ID, or trade..."
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  className="w-full pl-10 pr-4 py-2 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div className="flex items-center gap-2 w-full sm:w-auto">
                <span className="text-xs text-slate-400 font-medium">Compliance Filter:</span>
                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="px-3.5 py-2 text-xs bg-slate-800 text-slate-200 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500"
                >
                  <option value="ALL">All Workers ({workers.length})</option>
                  <option value="SAFE">Compliant Only</option>
                  <option value="AT_RISK">At Risk</option>
                  <option value="VIOLATION">Violation Active</option>
                </select>
              </div>
            </div>

            {/* Workers Grid */}
            {filteredWorkers.length === 0 ? (
              <EmptyState
                title="No Workers Found"
                description="No personnel match the specified search or compliance status filter criteria."
              />
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                {filteredWorkers.map((worker) => (
                  <div
                    key={worker.id}
                    className="p-6 rounded-2xl bg-slate-900/90 border border-slate-800 hover:border-slate-700 transition-all duration-300 shadow-xl flex flex-col justify-between"
                  >
                    <div>
                      {/* Top Header Card */}
                      <div className="flex items-start justify-between gap-3 mb-4">
                        <div className="flex items-center gap-3">
                          <img
                            src={worker.avatarUrl || 'https://images.unsplash.com/photo-1535713875002-d1d0cf377fde?w=100'}
                            alt={worker.name}
                            className="w-12 h-12 rounded-xl object-cover border border-slate-700"
                          />
                          <div>
                            <h3 className="text-base font-bold text-slate-100 font-outfit">{worker.name}</h3>
                            <p className="text-xs text-slate-400 font-medium">{worker.role}</p>
                            <p className="text-[10px] text-slate-500 font-mono mt-0.5">{worker.id}</p>
                          </div>
                        </div>

                        {getStatusBadge(worker.status)}
                      </div>

                      {/* Safety Score Meter */}
                      <div className="space-y-1.5 mb-4">
                        <div className="flex justify-between text-xs font-semibold">
                          <span className="text-slate-400">Safety Compliance Score</span>
                          <span className={worker.safetyScore >= 80 ? 'text-emerald-400' : worker.safetyScore >= 70 ? 'text-amber-400' : 'text-rose-400'}>
                            {worker.safetyScore}%
                          </span>
                        </div>
                        <div className="w-full h-2 bg-slate-800 rounded-full overflow-hidden">
                          <div
                            style={{ width: `${worker.safetyScore}%` }}
                            className={`h-full rounded-full transition-all duration-500 ${
                              worker.safetyScore >= 80
                                ? 'bg-gradient-to-r from-emerald-500 to-teal-400'
                                : worker.safetyScore >= 70
                                ? 'bg-gradient-to-r from-amber-500 to-yellow-400'
                                : 'bg-gradient-to-r from-rose-600 to-red-500'
                            }`}
                          />
                        </div>
                      </div>

                      {/* PPE Detection Indicators */}
                      <div className="grid grid-cols-2 gap-2 mb-4">
                        <div className="p-2.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center justify-between text-xs">
                          <span className="text-slate-400 text-[11px]">Helmet:</span>
                          {worker.hasHelmet ? (
                            <span className="text-emerald-400 font-bold flex items-center gap-1">
                              <CheckCircle2 className="w-3.5 h-3.5" /> 🟢 YES
                            </span>
                          ) : (
                            <span className="text-rose-400 font-bold flex items-center gap-1">
                              <XCircle className="w-3.5 h-3.5" /> 🔴 NO
                            </span>
                          )}
                        </div>

                        <div className="p-2.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center justify-between text-xs">
                          <span className="text-slate-400 text-[11px]">Vest:</span>
                          {worker.hasVest ? (
                            <span className="text-emerald-400 font-bold flex items-center gap-1">
                              <CheckCircle2 className="w-3.5 h-3.5" /> 🟢 YES
                            </span>
                          ) : (
                            <span className="text-rose-400 font-bold flex items-center gap-1">
                              <XCircle className="w-3.5 h-3.5" /> 🔴 NO
                            </span>
                          )}
                        </div>
                      </div>
                    </div>

                    {worker.accessStatus && worker.accessStatus !== 'NONE' && (
                      <p
                        className={`text-[11px] font-semibold mb-3 ${
                          worker.accessStatus === 'EXPIRED'
                            ? 'text-rose-400'
                            : worker.accessStatus === 'EXPIRING'
                            ? 'text-amber-300'
                            : 'text-slate-400'
                        }`}
                      >
                        {worker.accessStatus === 'EXPIRED' ? 'Access ended ' : 'Access until '}
                        {(worker.accessUntil || '').replace('T', ' ')}
                      </p>
                    )}
                    {/* Card Footer */}
                    <div className="pt-3 border-t border-slate-800/80 flex items-center justify-between text-[11px] text-slate-400">
                      <span className="flex items-center gap-1">
                        <Clock className="w-3 h-3 text-slate-500" /> {worker.lastDetectedTime}
                      </span>
                      <span className="flex items-center gap-3">
                        <span className="font-semibold text-slate-300">
                          {worker.violationCount} Violations Logged
                        </span>
                        {isAdmin && (
                          <button
                            type="button"
                            onClick={() => handleRenew(worker)}
                            title="Extend this worker's site access"
                            className="px-2 py-1 rounded-lg text-[10px] font-bold border text-cyan-300 border-cyan-500/40 bg-cyan-500/10 hover:bg-cyan-500/20 transition-colors"
                          >
                            Renew
                          </button>
                        )}
                        {isAdmin && (
                          <label
                            title={worker.faceEnrolled ? 'Face enrolled. Click to replace the photo.' : 'No face enrolled yet. Click to add a photo.'}
                            className={`cursor-pointer px-2 py-1 rounded-lg text-[10px] font-bold border transition-colors ${
                              worker.faceEnrolled
                                ? 'text-emerald-300 border-emerald-500/40 bg-emerald-500/10 hover:bg-emerald-500/20'
                                : 'text-amber-300 border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20'
                            }`}
                          >
                            {worker.faceEnrolled ? 'Face enrolled' : 'Enroll face'}
                            <input
                              type="file"
                              accept="image/png,image/jpeg,image/webp"
                              className="hidden"
                              onChange={(e) => handleEnrollFace(worker, e)}
                            />
                          </label>
                        )}
                        {isAdmin && (
                          <button
                            type="button"
                            onClick={() => handleDeleteWorker(worker)}
                            title={'Remove ' + worker.name}
                            aria-label={'Remove ' + worker.name}
                            className="p-1.5 rounded-lg text-rose-400 hover:text-rose-300 hover:bg-rose-950/40 border border-rose-900/50 transition-colors"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};
