import React, { useState } from 'react';
import { Violation, RiskLevel, ViolationStatus } from '../../types';
import { Eye, ShieldAlert, ArrowUpDown, Filter, Search } from 'lucide-react';
import { EvidenceModal } from '../Common/EvidenceModal';

interface ViolationTableProps {
  violations: Violation[];
  showFilters?: boolean;
  highlightId?: string | null;
}

export const ViolationTable: React.FC<ViolationTableProps> = ({
  violations,
  showFilters = true,
  highlightId = null,
}) => {
  const [selectedViolation, setSelectedViolation] = useState<Violation | null>(null);
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [riskFilter, setRiskFilter] = useState<string>('ALL');
  const [sortAsc, setSortAsc] = useState<boolean>(false);

  const getRiskBadge = (risk: RiskLevel) => {
    switch (risk) {
      case 'CRITICAL':
        return (
          <span className="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold bg-rose-500/20 text-rose-300 border border-rose-500/40">
            CRITICAL
          </span>
        );
      case 'HIGH':
        return (
          <span className="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold bg-red-500/20 text-red-300 border border-red-500/40">
            HIGH
          </span>
        );
      case 'MEDIUM':
        return (
          <span className="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold bg-amber-500/20 text-amber-300 border border-amber-500/40">
            MEDIUM
          </span>
        );
      default:
        return (
          <span className="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
            LOW
          </span>
        );
    }
  };

  const getStatusBadge = (status: ViolationStatus) => {
    switch (status) {
      case 'RESOLVED':
        return (
          <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-950/60 text-emerald-400 border border-emerald-800">
            Resolved
          </span>
        );
      case 'UNDER_REVIEW':
        return (
          <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-amber-950/60 text-amber-300 border border-amber-800">
            Under Review
          </span>
        );
      default:
        return (
          <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-rose-950/60 text-rose-300 border border-rose-800">
            Open
          </span>
        );
    }
  };

  const filteredViolations = violations
    .filter((v) => {
      const matchesSearch =
        v.workerName.toLowerCase().includes(searchTerm.toLowerCase()) ||
        v.workerId.toLowerCase().includes(searchTerm.toLowerCase()) ||
        v.violationType.toLowerCase().includes(searchTerm.toLowerCase()) ||
        v.location.toLowerCase().includes(searchTerm.toLowerCase());

      const matchesRisk = riskFilter === 'ALL' || v.riskLevel === riskFilter;
      return matchesSearch && matchesRisk;
    })
    .sort((a, b) => {
      const dateA = new Date(a.timestamp).getTime();
      const dateB = new Date(b.timestamp).getTime();
      return sortAsc ? dateA - dateB : dateB - dateA;
    });

  return (
    <div className="space-y-4">
      {showFilters && (
        <div className="flex flex-col sm:flex-row items-center justify-between gap-4 p-4 rounded-2xl bg-slate-900 border border-slate-800">
          {/* Search */}
          <div className="relative w-full sm:w-72">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Filter by worker, type, location..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-9 pr-4 py-2 text-xs bg-slate-800/80 text-slate-200 placeholder-slate-500 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500"
            />
          </div>

          {/* Risk Level Filter Dropdown */}
          <div className="flex items-center gap-3 w-full sm:w-auto">
            <span className="text-xs text-slate-400 font-medium flex items-center gap-1">
              <Filter className="w-3.5 h-3.5 text-slate-400" /> Severity:
            </span>
            <select
              value={riskFilter}
              onChange={(e) => setRiskFilter(e.target.value)}
              className="px-3 py-1.5 text-xs bg-slate-800 text-slate-200 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500"
            >
              <option value="ALL">All Risk Levels</option>
              <option value="CRITICAL">Critical</option>
              <option value="HIGH">High</option>
              <option value="MEDIUM">Medium</option>
              <option value="LOW">Low</option>
            </select>
          </div>
        </div>
      )}

      {/* Table Container */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/90 overflow-hidden shadow-xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs text-slate-300">
            <thead className="bg-slate-900/80 text-slate-400 uppercase tracking-wider font-semibold border-b border-slate-800">
              <tr>
                <th
                  onClick={() => setSortAsc(!sortAsc)}
                  className="px-6 py-4 cursor-pointer hover:text-slate-200 transition-colors"
                >
                  <div className="flex items-center gap-1">
                    Timestamp <ArrowUpDown className="w-3 h-3" />
                  </div>
                </th>
                <th className="px-6 py-4">Worker ID &amp; Name</th>
                <th className="px-6 py-4">Violation Type</th>
                <th className="px-6 py-4">Location</th>
                <th className="px-6 py-4">Risk Level</th>
                <th className="px-6 py-4">Status</th>
                <th className="px-6 py-4 text-right">Evidence Frame</th>
              </tr>
            </thead>

            <tbody className="divide-y divide-slate-800/60 font-medium">
              {filteredViolations.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-6 py-8 text-center text-slate-500">
                    No safety violations matching current criteria.
                  </td>
                </tr>
              ) : (
                filteredViolations.map((v) => (
                  <tr
                    key={v.id}
                    className={`transition-colors ${
                      highlightId === v.id
                        ? 'bg-cyan-500/10 ring-1 ring-inset ring-cyan-500/40'
                        : 'hover:bg-slate-800/40'
                    }`}
                  >
                    <td className="px-6 py-4 font-mono text-slate-400 whitespace-nowrap">
                      {v.timestamp}
                    </td>
                    <td className="px-6 py-4">
                      <div className="font-semibold text-slate-100">{v.workerName}</div>
                      <div className="text-[10px] text-slate-500 font-mono">{v.workerId}</div>
                    </td>
                    <td className="px-6 py-4">
                      <span className="font-semibold text-slate-200">
                        {v.violationType.replace('_', ' ')}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-slate-400">{v.location}</td>
                    <td className="px-6 py-4">{getRiskBadge(v.riskLevel)}</td>
                    <td className="px-6 py-4">{getStatusBadge(v.status)}</td>
                    <td className="px-6 py-4 text-right">
                      <button
                        onClick={() => setSelectedViolation(v)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 text-[11px] font-semibold text-cyan-400 hover:text-cyan-300 bg-cyan-950/40 hover:bg-cyan-900/60 rounded-lg border border-cyan-800/50 transition-colors"
                      >
                        <Eye className="w-3.5 h-3.5" /> View
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Evidence Frame Modal */}
      <EvidenceModal
        violation={selectedViolation}
        onClose={() => setSelectedViolation(null)}
      />
    </div>
  );
};