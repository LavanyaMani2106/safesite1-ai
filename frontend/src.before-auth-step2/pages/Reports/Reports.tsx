import React, { useEffect, useState } from 'react';
import { Navbar } from '../../components/Navbar/Navbar';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { ErrorAlert } from '../../components/Common/ErrorAlert';
import * as api from '../../services/api';
import { SafetyReport } from '../../types';
import { FileText, FileSpreadsheet, Download, CheckCircle2, ShieldCheck, Printer, Calendar, Award } from 'lucide-react';

export const Reports: React.FC = () => {
  const [reports, setReports] = useState<SafetyReport[]>([]);
  const [generating, setGenerating] = useState<boolean>(false);
  const [activeToast, setActiveToast] = useState<string | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchReports = async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await api.getReports();
      setReports(list);
    } catch (err: any) {
      setError(err.message || 'Failed to load safety audit reports.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchReports();
  }, []);

  const handleGeneratePdfMock = async () => {
    setGenerating(true);
    try {
      const newReport = await api.generateReport('Metropolis North Tower Construction Site #4');
      setReports([newReport, ...reports]);
      setActiveToast(`Successfully compiled OSHA compliance report: ${newReport.id}`);
      setTimeout(() => setActiveToast(null), 4000);
    } catch (err: any) {
      alert('Failed to generate PDF report.');
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <Navbar title="Safety Audit Reports & Export" subtitle="OSHA Compliance Summaries & Formal Audit Documentation" />

      {/* Toast Notification */}
      {activeToast && (
        <div className="fixed top-20 right-8 z-50 p-4 rounded-xl bg-emerald-950 border border-emerald-700 text-emerald-200 text-xs font-semibold shadow-2xl flex items-center gap-2 animate-bounce">
          <CheckCircle2 className="w-5 h-5 text-emerald-400" />
          <span>{activeToast}</span>
        </div>
      )}

      <div className="p-8 space-y-8 max-w-7xl mx-auto">
        {/* Header Title & PDF Mock Action */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-black text-slate-100 font-outfit flex items-center gap-2.5">
              <FileText className="w-7 h-7 text-cyan-400" />
              Safety Audit Reports
            </h1>
            <p className="text-xs text-slate-400 mt-1">
              Automated OSHA compliance and site safety score summaries
            </p>
          </div>

          <button
            onClick={handleGeneratePdfMock}
            disabled={generating}
            className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white text-xs font-bold uppercase tracking-wider shadow-lg shadow-cyan-500/25 transition-all disabled:opacity-50"
          >
            <Printer className="w-4 h-4" />
            {generating ? 'Compiling PDF Data...' : 'Generate PDF Report (Mock)'}
          </button>
        </div>

        {error && <ErrorAlert message={error} onRetry={fetchReports} />}

        {loading ? (
          <LoadingSpinner message="Retrieving safety audit report archives..." size="lg" />
        ) : (
          <div className="space-y-8">
            {reports.map((report) => (
              <div
                key={report.id}
                className="p-8 rounded-3xl bg-slate-900 border border-slate-800 shadow-2xl space-y-6"
              >
                {/* Report Header Box */}
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-6 border-b border-slate-800">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="px-2.5 py-0.5 rounded text-[10px] font-extrabold uppercase bg-cyan-950/80 text-cyan-300 border border-cyan-800">
                        OFFICIAL AUDIT REPORT
                      </span>
                      <span className="text-xs font-mono text-slate-400">ID: {report.id}</span>
                    </div>
                    <h2 className="text-xl font-bold text-slate-100 font-outfit">{report.siteName}</h2>
                    <p className="text-xs text-slate-400 flex items-center gap-1.5">
                      <Calendar className="w-3.5 h-3.5 text-slate-500" /> Audit Period: {report.dateRange}
                    </p>
                  </div>

                  {/* Site Safety Score Badge */}
                  <div className="p-4 rounded-2xl bg-slate-950 border border-slate-800 text-right shrink-0">
                    <span className="text-[10px] uppercase font-bold text-slate-400 block mb-1">
                      Site Safety Compliance Score
                    </span>
                    <span className="text-3xl font-black text-emerald-400 font-outfit">
                      {report.siteSafetyScore}%
                    </span>
                  </div>
                </div>

                {/* 4 Summary Stat Boxes */}
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                  <div className="p-4 rounded-2xl bg-slate-950 border border-slate-800">
                    <span className="text-xs text-slate-400 block">Workers Audited</span>
                    <span className="text-xl font-bold text-slate-100 mt-1 block font-outfit">
                      {report.totalWorkersAudited}
                    </span>
                  </div>
                  <div className="p-4 rounded-2xl bg-slate-950 border border-slate-800">
                    <span className="text-xs text-slate-400 block">Total Violations Flagged</span>
                    <span className="text-xl font-bold text-amber-400 mt-1 block font-outfit">
                      {report.totalViolations}
                    </span>
                  </div>
                  <div className="p-4 rounded-2xl bg-slate-950 border border-slate-800">
                    <span className="text-xs text-slate-400 block">Resolved Infractions</span>
                    <span className="text-xl font-bold text-emerald-400 mt-1 block font-outfit">
                      {report.resolvedViolations}
                    </span>
                  </div>
                  <div className="p-4 rounded-2xl bg-slate-950 border border-slate-800">
                    <span className="text-xs text-slate-400 block">Critical Incidents</span>
                    <span className="text-xl font-bold text-rose-400 mt-1 block font-outfit">
                      {report.criticalIncidents}
                    </span>
                  </div>
                </div>

                {/* Top Infractions Breakdown Table */}
                <div className="space-y-3">
                  <h4 className="text-xs font-bold text-slate-300 uppercase tracking-wider">
                    Top Safety Infractions Summary
                  </h4>
                  <div className="rounded-xl border border-slate-800 overflow-hidden">
                    <table className="w-full text-left text-xs text-slate-300">
                      <thead className="bg-slate-950 text-slate-400 uppercase font-semibold">
                        <tr>
                          <th className="px-4 py-3">Infraction Category</th>
                          <th className="px-4 py-3 text-right">Occurrences</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60 font-medium">
                        {report.topViolations.map((v, i) => (
                          <tr key={i} className="hover:bg-slate-800/40">
                            <td className="px-4 py-2.5 text-slate-200">{v.type}</td>
                            <td className="px-4 py-2.5 text-right font-bold text-slate-100">{v.count}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Report Footer */}
                <div className="flex items-center justify-between pt-4 border-t border-slate-800 text-xs text-slate-400">
                  <span>Generated At: {report.generatedAt}</span>
                  <button
                    onClick={() => {
                      setActiveToast(`Triggered mock PDF download for report ${report.id}`);
                      setTimeout(() => setActiveToast(null), 3000);
                    }}
                    className="flex items-center gap-1.5 text-cyan-400 hover:text-cyan-300 font-semibold"
                  >
                    <Download className="w-3.5 h-3.5" /> Download Mock PDF
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
