import React, { useEffect, useState } from 'react';
import { Navbar } from '../../components/Navbar/Navbar';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { ErrorAlert } from '../../components/Common/ErrorAlert';
import { EmptyState } from '../../components/Common/EmptyState';
import * as api from '../../services/api';
import { Worker, WorkerStatus } from '../../types';
import { Users, Search, ShieldCheck, ShieldAlert, CheckCircle2, XCircle, Clock } from 'lucide-react';

export const Workers: React.FC = () => {
  const [workers, setWorkers] = useState<Worker[]>([]);
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');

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

                    {/* Card Footer */}
                    <div className="pt-3 border-t border-slate-800/80 flex items-center justify-between text-[11px] text-slate-400">
                      <span className="flex items-center gap-1">
                        <Clock className="w-3 h-3 text-slate-500" /> {worker.lastDetectedTime}
                      </span>
                      <span className="font-semibold text-slate-300">
                        {worker.violationCount} Violations Logged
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
