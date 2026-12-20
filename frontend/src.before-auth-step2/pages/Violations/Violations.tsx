import React, { useEffect, useState } from 'react';
import { Navbar } from '../../components/Navbar/Navbar';
import { ViolationTable } from '../../components/ViolationTable/ViolationTable';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { ErrorAlert } from '../../components/Common/ErrorAlert';
import * as api from '../../services/api';
import { Violation } from '../../types';
import { AlertOctagon, Download, Filter } from 'lucide-react';
import { useViolationSocket } from '../../hooks/useViolationSocket';

export const Violations: React.FC = () => {
  const [violations, setViolations] = useState<Violation[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [liveFlashId, setLiveFlashId] = useState<string | null>(null);

  const fetchViolations = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getViolations();
      setViolations(data);
    } catch (err: any) {
      setError(err.message || 'Failed to load safety violations repository.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchViolations();
  }, []);

  // Live updates: whenever the backend detects a new violation, prepend it instantly.
  useViolationSocket((newViolation) => {
    setViolations((prev) => {
      // Avoid duplicates if the same violation somehow arrives twice
      if (prev.some((v) => v.id === newViolation.id)) return prev;
      return [newViolation, ...prev];
    });
    setLiveFlashId(newViolation.id);
    // Clear the "new" highlight after a few seconds
    setTimeout(() => setLiveFlashId(null), 4000);
  });

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <Navbar title="Violation Audit History" subtitle="Autonomous Detection Records & Frame Evidence" />

      <div className="p-8 space-y-6 max-w-7xl mx-auto">
        {/* Page Header */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-black text-slate-100 font-outfit flex items-center gap-2.5">
              <AlertOctagon className="w-7 h-7 text-rose-500" />
              Safety Incident Log
            </h1>
            <p className="text-xs text-slate-400 mt-1">
              Complete historical record of hard-hat, vest, and restricted area infractions
            </p>
          </div>

          <button
            onClick={() => alert('Mock CSV/Excel export triggered for safety violation log.')}
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition-colors"
          >
            <Download className="w-4 h-4 text-cyan-400" />
            Export Audit Log (Mock)
          </button>
        </div>

        {error && <ErrorAlert message={error} onRetry={fetchViolations} />}

        {loading ? (
          <LoadingSpinner message="Querying historical violation database..." size="lg" />
        ) : (
          <ViolationTable violations={violations} showFilters={true} highlightId={liveFlashId} />
        )}
      </div>
    </div>
  );
};
