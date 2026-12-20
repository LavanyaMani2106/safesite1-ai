import React, { useEffect, useState } from 'react';
import { Navbar } from '../../components/Navbar/Navbar';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { ErrorAlert } from '../../components/Common/ErrorAlert';
import * as api from '../../services/api';
import { AnalyticsOverview } from '../../types';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  CartesianGrid
} from 'recharts';
import { BarChart3, TrendingUp, PieChart as PieIcon, ShieldCheck } from 'lucide-react';

export const Analytics: React.FC = () => {
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchAnalytics = async () => {
    setLoading(true);
    setError(null);
    try {
      const overview = await api.getAnalyticsData();
      setData(overview);
    } catch (err: any) {
      setError(err.message || 'Failed to load safety analytics data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAnalytics();
  }, []);

  const PIE_COLORS = ['#10B981', '#F59E0B', '#EF4444', '#F43F5E'];

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <Navbar title="Safety Analytics & Intelligence" subtitle="Historical Infraction Trends & Risk Heatmaps" />

      <div className="p-8 space-y-8 max-w-7xl mx-auto">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-black text-slate-100 font-outfit flex items-center gap-2.5">
              <BarChart3 className="w-7 h-7 text-cyan-400" />
              Site Safety Metrics
            </h1>
            <p className="text-xs text-slate-400 mt-1">
              Data visualizations compiled from autonomous camera audit logs
            </p>
          </div>
        </div>

        {error && <ErrorAlert message={error} onRetry={fetchAnalytics} />}

        {loading ? (
          <LoadingSpinner message="Aggregating multi-sector safety chart metrics..." size="lg" />
        ) : (
          data && (
            <div className="space-y-8">
              {/* Top Row: Violations per Day (LineChart) & Risk Distribution (PieChart) */}
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
                {/* 1. Daily Violations Timeline */}
                <div className="lg:col-span-2 p-6 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="text-base font-bold text-slate-100 font-outfit flex items-center gap-2">
                        <TrendingUp className="w-4 h-4 text-cyan-400" />
                        Daily Safety Violations Trend
                      </h3>
                      <p className="text-xs text-slate-400">Total vs Critical infractions over 7 days</p>
                    </div>
                  </div>

                  <div className="h-72 w-full pt-4">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={data.violationsPerDay}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.5} />
                        <XAxis dataKey="date" stroke="#94A3B8" fontSize={11} />
                        <YAxis stroke="#94A3B8" fontSize={11} />
                        <Tooltip
                          contentStyle={{ backgroundColor: '#0F172A', borderColor: '#334155', borderRadius: '0.75rem', fontSize: '12px' }}
                        />
                        <Legend wrapperStyle={{ fontSize: '12px', color: '#CBD5E1' }} />
                        <Line type="monotone" dataKey="count" name="Total Violations" stroke="#06B6D4" strokeWidth={3} dot={{ r: 4 }} />
                        <Line type="monotone" dataKey="criticalCount" name="Critical Risk Incidents" stroke="#F43F5E" strokeWidth={3} dot={{ r: 4 }} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                {/* 2. Risk Distribution Pie Chart */}
                <div className="p-6 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-4">
                  <div>
                    <h3 className="text-base font-bold text-slate-100 font-outfit flex items-center gap-2">
                      <PieIcon className="w-4 h-4 text-amber-400" />
                      Risk Level Share
                    </h3>
                    <p className="text-xs text-slate-400">Proportional classification breakdown</p>
                  </div>

                  <div className="h-72 w-full flex items-center justify-center">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={data.riskDistribution}
                          cx="50%"
                          cy="50%"
                          innerRadius={55}
                          outerRadius={85}
                          paddingAngle={5}
                          dataKey="count"
                          nameKey="risk"
                        >
                          {data.riskDistribution.map((entry, index) => (
                            <Cell key={`cell-${index}`} fill={PIE_COLORS[index % PIE_COLORS.length]} />
                          ))}
                        </Pie>
                        <Tooltip
                          contentStyle={{ backgroundColor: '#0F172A', borderColor: '#334155', borderRadius: '0.75rem', fontSize: '12px' }}
                        />
                        <Legend wrapperStyle={{ fontSize: '11px' }} />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>

              {/* Bottom Row: Violations by Type (BarChart) & Zone Hazard Heatmap */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
                {/* 3. Violations by Type Bar Chart */}
                <div className="p-6 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-4">
                  <div>
                    <h3 className="text-base font-bold text-slate-100 font-outfit">
                      Infractions by Violation Type
                    </h3>
                    <p className="text-xs text-slate-400">Frequency breakdown of PPE and zone infractions</p>
                  </div>

                  <div className="h-72 w-full pt-4">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={data.violationsByType} layout="vertical">
                        <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.5} />
                        <XAxis type="number" stroke="#94A3B8" fontSize={11} />
                        <YAxis dataKey="type" type="category" stroke="#94A3B8" fontSize={10} width={130} />
                        <Tooltip
                          contentStyle={{ backgroundColor: '#0F172A', borderColor: '#334155', borderRadius: '0.75rem', fontSize: '12px' }}
                        />
                        <Bar dataKey="count" fill="#38BDF8" radius={[0, 6, 6, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                {/* 4. Zone Hazard Overview Cards */}
                <div className="p-6 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-4">
                  <div>
                    <h3 className="text-base font-bold text-slate-100 font-outfit">
                      Sector Zone Hazard Overview
                    </h3>
                    <p className="text-xs text-slate-400">Active personnel and risk levels by sector</p>
                  </div>

                  <div className="space-y-3 pt-2">
                    {data.zoneOverview.map((zone, idx) => (
                      <div key={idx} className="p-4 rounded-xl bg-slate-950 border border-slate-800 flex items-center justify-between">
                        <div>
                          <p className="text-xs font-bold text-slate-200">{zone.zoneName}</p>
                          <p className="text-[11px] text-slate-400 mt-0.5">
                            Active Workers: <span className="text-slate-200 font-semibold">{zone.activeWorkers}</span> | Violations: <span className="text-rose-400 font-semibold">{zone.violationCount}</span>
                          </p>
                        </div>
                        <span className={`text-[10px] font-extrabold px-3 py-1 rounded-full border ${
                          zone.riskLevel === 'CRITICAL' ? 'bg-rose-500/20 text-rose-300 border-rose-500/40' :
                          zone.riskLevel === 'HIGH' ? 'bg-red-500/20 text-red-300 border-red-500/40' :
                          zone.riskLevel === 'MEDIUM' ? 'bg-amber-500/20 text-amber-300 border-amber-500/40' :
                          'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                        }`}>
                          {zone.riskLevel} RISK
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )
        )}
      </div>
    </div>
  );
};
