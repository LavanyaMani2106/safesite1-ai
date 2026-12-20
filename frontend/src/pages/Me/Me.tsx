import React, { useCallback, useEffect, useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import * as api from '../../services/api';
import { MySummary } from '../../services/api';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { ErrorAlert } from '../../components/Common/ErrorAlert';
import { CheckCircle2, Clock, HardHat, ShieldAlert } from 'lucide-react';

const VIOLATION_LABELS: Record<string, string> = {
  NO_HELMET: 'No helmet',
  NO_VEST: 'No safety vest',
  RESTRICTED_ZONE: 'Restricted zone',
  HAZARD_PROXIMITY: 'Too close to a hazard',
  UNAUTHORIZED_ACCESS: 'Unauthorized access',
};

const riskClass = (risk: string) => {
  switch (risk) {
    case 'CRITICAL':
    case 'HIGH':
      return 'bg-rose-500/20 text-rose-300 border-rose-500/40';
    case 'MEDIUM':
      return 'bg-amber-500/20 text-amber-300 border-amber-500/40';
    default:
      return 'bg-slate-700/40 text-slate-300 border-slate-600';
  }
};

const remainingText = (until: string | null): string => {
  if (!until) return 'No end date';
  const ms = new Date(until).getTime() - Date.now();
  if (Number.isNaN(ms)) return until.replace('T', ' ');
  if (ms <= 0) return 'Ended';
  const hours = Math.floor(ms / 3600000);
  if (hours < 48) return hours + ' hour(s) left';
  return Math.floor(hours / 24) + ' day(s) left';
};

/** The page a Worker sees: their own safety status, access time and violations. */
export const Me: React.FC = () => {
  const { user } = useAuth();
  const [summary, setSummary] = useState<MySummary | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setSummary(await api.getMySummary());
    } catch (err: any) {
      setError(err.response?.data?.error || err.message || 'Could not load your page.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const worker = summary?.worker || null;
  const score = worker?.safetyScore ?? 0;
  const scoreColor = score >= 80 ? 'text-emerald-400' : score >= 70 ? 'text-amber-400' : 'text-rose-400';
  const barColor = score >= 80 ? 'bg-emerald-500' : score >= 70 ? 'bg-amber-500' : 'bg-rose-500';

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <header className="h-16 flex items-center gap-3 px-8 border-b border-slate-800 bg-slate-900/60">
        <HardHat className="w-6 h-6 text-cyan-400" />
        <div>
          <h1 className="text-lg font-extrabold text-slate-100 leading-none font-outfit">My Safety Page</h1>
          <p className="text-[11px] text-slate-500 mt-0.5">Your status, site access time and violations</p>
        </div>
      </header>

      <div className="p-8 max-w-4xl mx-auto space-y-6">
        {error && <ErrorAlert message={error} onRetry={() => void load()} />}

        {loading ? (
          <LoadingSpinner message="Loading your page..." size="lg" />
        ) : !worker ? (
          <div className="p-6 rounded-2xl bg-slate-900 border border-slate-800 text-sm text-slate-300">
            Your account is not linked to a worker on the site roster. Ask a Site Manager to register you.
          </div>
        ) : (
          <>
            <div className="p-6 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl flex flex-col sm:flex-row gap-5">
              <div className="w-24 h-24 rounded-2xl bg-slate-800 border border-slate-700 overflow-hidden flex items-center justify-center shrink-0">
                {user?.photoUrl ? (
                  <img src={user.photoUrl} alt={worker.name} className="w-full h-full object-cover" />
                ) : (
                  <span className="text-2xl font-bold text-cyan-400">{worker.name.slice(0, 2).toUpperCase()}</span>
                )}
              </div>
              <div className="flex-1 min-w-0 space-y-3">
                <div>
                  <h2 className="text-xl font-bold text-slate-100">{worker.name}</h2>
                  <p className="text-xs text-slate-400">
                    {worker.role} - {worker.assignedZone} - <span className="font-mono">{worker.id}</span>
                  </p>
                </div>
                <div>
                  <div className="flex justify-between text-xs font-semibold mb-1.5">
                    <span className="text-slate-400">Safety score (last 24 hours)</span>
                    <span className={scoreColor}>{score}%</span>
                  </div>
                  <div className="w-full h-2 bg-slate-800 rounded-full overflow-hidden">
                    <div style={{ width: score + '%' }} className={'h-full rounded-full ' + barColor} />
                  </div>
                  <p className="text-[11px] text-slate-500 mt-1.5">{worker.violationCount} violation(s) in the last 24 hours</p>
                </div>
                <div
                  className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-xl border text-xs font-semibold ${
                    worker.accessStatus === 'EXPIRING'
                      ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                      : 'bg-slate-800 text-slate-200 border-slate-700'
                  }`}
                >
                  <Clock className="w-3.5 h-3.5" />
                  Site access: {remainingText(worker.accessUntil)}
                  {worker.accessUntil ? ' (until ' + worker.accessUntil.replace('T', ' ') + ')' : ''}
                </div>
                {worker.accessStatus === 'EXPIRING' && (
                  <p className="text-[11px] text-amber-300">Your access ends soon. Ask a Site Manager to renew it if you still need to work on site.</p>
                )}
              </div>
            </div>

            <div className="rounded-2xl bg-slate-900 border border-slate-800 shadow-xl overflow-hidden">
              <div className="px-5 py-4 border-b border-slate-800 flex items-center gap-2">
                <ShieldAlert className="w-4 h-4 text-amber-400" />
                <h2 className="text-sm font-bold text-slate-100">My violations ({summary?.violations.length ?? 0})</h2>
              </div>
              {(summary?.violations.length ?? 0) === 0 ? (
                <div className="p-8 text-center text-sm text-emerald-300 flex items-center justify-center gap-2">
                  <CheckCircle2 className="w-5 h-5" />
                  No violations recorded. Keep it up.
                </div>
              ) : (
                <div className="divide-y divide-slate-800">
                  {summary?.violations.map((violation) => (
                    <div key={violation.id} className="px-5 py-3 flex items-center gap-4 flex-wrap">
                      <div className="flex-1 min-w-[10rem]">
                        <p className="text-sm font-semibold text-slate-100">
                          {VIOLATION_LABELS[violation.violationType] || violation.violationType}
                        </p>
                        <p className="text-[11px] text-slate-500">
                          {violation.timestamp.replace('T', ' ').slice(0, 19)} - {violation.location}
                        </p>
                      </div>
                      <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-extrabold border ${riskClass(violation.riskLevel)}`}>
                        {violation.riskLevel}
                      </span>
                      <span className="text-[11px] text-slate-400">{violation.status.replace('_', ' ')}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
};
