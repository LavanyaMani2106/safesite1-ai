import React, { useEffect, useState } from 'react';
import { Navbar } from '../../components/Navbar/Navbar';
import { StatCard } from '../../components/StatCard/StatCard';
import { CameraFeed } from '../../components/CameraFeed/CameraFeed';
import { ViolationTable } from '../../components/ViolationTable/ViolationTable';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { ErrorAlert } from '../../components/Common/ErrorAlert';
import * as api from '../../services/api';
import { AnalyticsOverview, CameraFeedInfo, Violation, DetectionEvent } from '../../types';
import { Users, ShieldCheck, AlertOctagon, ShieldAlert, Award, Video, ArrowRight } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

export const Dashboard: React.FC = () => {
  const navigate = useNavigate();

  const [stats, setStats] = useState<AnalyticsOverview | null>(null);
  const [cameras, setCameras] = useState<CameraFeedInfo[]>([]);
  const [recentViolations, setRecentViolations] = useState<Violation[]>([]);
  const [liveDetection, setLiveDetection] = useState<DetectionEvent | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [overviewData, cameraList, violationList] = await Promise.all([
        api.getDashboardStats(),
        api.getCameras(),
        api.getViolations(),
      ]);

      setStats(overviewData);
      setCameras(cameraList);
      setRecentViolations(violationList.slice(0, 5));

      if (cameraList.length > 0) {
        const detection = await api.getLiveDetections(cameraList[0].id);
        setLiveDetection(detection);
      }
    } catch (err: any) {
      setError(err.message || 'Failed to load safety dashboard metrics.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <Navbar title="Construction Safety Command" subtitle="Live Autonomous Monitoring & Violation Feed" />

      <div className="p-8 space-y-8 max-w-7xl mx-auto">
        {error && <ErrorAlert message={error} onRetry={fetchData} />}

        {loading ? (
          <LoadingSpinner message="Fetching real-time site audit statistics..." size="lg" />
        ) : (
          <>
            {/* 1. Stat Cards Row (5 Cards) */}
            {stats && (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
                <StatCard
                  title="Total Workers"
                  value={stats.totalWorkers}
                  subtitle="Active on site"
                  icon={<Users className="w-5 h-5" />}
                  colorTheme="cyan"
                />
                <StatCard
                  title="Safe Compliance"
                  value={stats.safeWorkers}
                  subtitle="Compliant with PPE"
                  icon={<ShieldCheck className="w-5 h-5" />}
                  colorTheme="emerald"
                />
                <StatCard
                  title="Violations Today"
                  value={stats.totalViolationsToday}
                  subtitle="Flagged by YOLO"
                  icon={<AlertOctagon className="w-5 h-5" />}
                  trend={{ value: '+2 from yesterday', isPositive: false }}
                  colorTheme="amber"
                />
                <StatCard
                  title="Critical Risks"
                  value={stats.criticalAlertsCount}
                  subtitle="Immediate Action"
                  icon={<ShieldAlert className="w-5 h-5" />}
                  colorTheme="rose"
                />
                <StatCard
                  title="Site Safety Score"
                  value={`${stats.siteSafetyScore}%`}
                  subtitle="OSHA Compliant Grade"
                  icon={<Award className="w-5 h-5" />}
                  trend={{ value: '+1.4%', isPositive: true }}
                  colorTheme="emerald"
                />
              </div>
            )}

            {/* 2. Main Live Feed & Active Cameras Section */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
              {/* Dominant Featured Feed */}
              <div className="lg:col-span-2 space-y-4">
                <div className="flex items-center justify-between">
                  <h3 className="text-lg font-extrabold text-slate-100 font-outfit flex items-center gap-2">
                    <Video className="w-5 h-5 text-cyan-400" />
                    Featured CCTV Monitoring Feed
                  </h3>
                  <button
                    onClick={() => navigate('/live')}
                    className="text-xs text-cyan-400 hover:text-cyan-300 font-semibold flex items-center gap-1"
                  >
                    All Cameras <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                </div>

                {cameras.length > 0 && (
                  <CameraFeed
                    camera={cameras[0]}
                    boundingBoxes={liveDetection?.boundingBoxes}
                    showOverlays={true}
                  />
                )}
              </div>

              {/* Secondary Camera Previews */}
              <div className="space-y-4">
                <h3 className="text-lg font-extrabold text-slate-100 font-outfit">
                  Other Camera Feeds
                </h3>
                <div className="space-y-4">
                  {cameras.slice(1, 3).map((cam) => (
                    <CameraFeed
                      key={cam.id}
                      camera={cam}
                      isCompact={true}
                      onSelect={() => navigate(`/live?camera=${cam.id}`)}
                    />
                  ))}
                </div>
              </div>
            </div>

            {/* 3. Recent Violations Summary Table */}
            <div className="space-y-4 pt-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-lg font-extrabold text-slate-100 font-outfit">
                    Recent Safety Violations
                  </h3>
                  <p className="text-xs text-slate-400">Latest detection events flagged across site sectors</p>
                </div>
                <button
                  onClick={() => navigate('/violations')}
                  className="px-3.5 py-1.5 text-xs font-semibold text-cyan-400 hover:text-cyan-300 bg-cyan-950/40 hover:bg-cyan-900/60 rounded-xl border border-cyan-800/50 transition-colors"
                >
                  View Full History →
                </button>
              </div>

              <ViolationTable violations={recentViolations} showFilters={false} />
            </div>
          </>
        )}
      </div>
    </div>
  );
};
