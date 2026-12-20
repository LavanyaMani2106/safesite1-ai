import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Navbar } from '../../components/Navbar/Navbar';
import { CameraFeed } from '../../components/CameraFeed/CameraFeed';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { ErrorAlert } from '../../components/Common/ErrorAlert';
import * as api from '../../services/api';
import { CameraFeedInfo, DetectionEvent, RiskLevel } from '../../types';
import { Video, ShieldAlert, CheckCircle, XCircle, AlertTriangle, Eye, Radio, RefreshCw } from 'lucide-react';

// The backend also reports how many people the camera currently sees.
type LiveDetectionEvent = DetectionEvent & { personCount?: number };

export const LiveMonitoring: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialCamId = searchParams.get('camera');

  const [cameras, setCameras] = useState<CameraFeedInfo[]>([]);
  const [selectedCamera, setSelectedCamera] = useState<CameraFeedInfo | null>(null);
  const [detectionEvent, setDetectionEvent] = useState<LiveDetectionEvent | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchLiveFeeds = async () => {
    setLoading(true);
    setError(null);
    try {
      const cameraList = await api.getCameras();
      setCameras(cameraList);

      const targetCam = cameraList.find((c) => c.id === initialCamId) || cameraList[0];
      setSelectedCamera(targetCam || null);

      if (targetCam) {
        const detection = await api.getLiveDetections(targetCam.id);
        setDetectionEvent(detection);
      }
    } catch (err: any) {
      setError(err.message || 'Failed to load camera feeds.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLiveFeeds();
  }, [initialCamId]);

  // Refresh the detection panel and the badges on the video every 1.5 seconds while this page is open.
  useEffect(() => {
    if (!selectedCamera) return;
    const camId = selectedCamera.id;
    let cancelled = false;

    const timer = setInterval(async () => {
      try {
        const detection = (await api.getLiveDetections(camId)) as LiveDetectionEvent;
        if (cancelled) return;
        setDetectionEvent(detection);
        setSelectedCamera((prev) =>
          prev && prev.id === camId
            ? {
                ...prev,
                currentRiskLevel: detection.riskLevel ?? prev.currentRiskLevel,
                activeWorkersCount: detection.personCount ?? prev.activeWorkersCount,
              }
            : prev
        );
      } catch (err) {
        // keep the last reading if one request fails
      }
    }, 1500);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [selectedCamera?.id]);

  const handleSelectCamera = async (cam: CameraFeedInfo) => {
    setSelectedCamera(cam);
    setSearchParams({ camera: cam.id });
    try {
      const detection = await api.getLiveDetections(cam.id);
      setDetectionEvent(detection);
    } catch (err) {
      // Keep existing detection if error
    }
  };

  const getRiskColorClass = (risk?: RiskLevel) => {
    switch (risk) {
      case 'CRITICAL': return 'bg-rose-500/20 text-rose-300 border-rose-500/50';
      case 'HIGH': return 'bg-red-500/20 text-red-300 border-red-500/50';
      case 'MEDIUM': return 'bg-amber-500/20 text-amber-300 border-amber-500/50';
      default: return 'bg-emerald-500/20 text-emerald-300 border-emerald-500/50';
    }
  };

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <Navbar title="Live CCTV Safety Auditor" subtitle="Real-time Object & PPE Compliance Stream" />

      <div className="p-8 space-y-6 max-w-7xl mx-auto">
        {error && <ErrorAlert message={error} onRetry={fetchLiveFeeds} />}

        {loading ? (
          <LoadingSpinner message="Initializing CCTV feed streams & YOLOv8 inference channels..." size="lg" />
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-4 gap-8">
            {/* Main Dominant Camera Player (3 Cols) */}
            <div className="lg:col-span-3 space-y-4">
              {/* Camera Selector Tabs */}
              <div className="flex items-center gap-2 overflow-x-auto pb-2 scrollbar-none">
                {cameras.map((cam) => {
                  const isSelected = selectedCamera?.id === cam.id;
                  return (
                    <button
                      key={cam.id}
                      onClick={() => handleSelectCamera(cam)}
                      className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition-all shrink-0 ${
                        isSelected
                          ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/50 shadow-md shadow-cyan-950/40'
                          : 'bg-slate-900 text-slate-400 border border-slate-800 hover:bg-slate-800'
                      }`}
                    >
                      <Radio className={`w-3.5 h-3.5 ${isSelected ? 'text-cyan-400 animate-pulse' : 'text-slate-500'}`} />
                      <span>{cam.name.split(':')[0]}</span>
                    </button>
                  );
                })}
              </div>

              {/* Large Featured Canvas */}
              {selectedCamera && (
                <CameraFeed
                  camera={selectedCamera}
                  boundingBoxes={detectionEvent?.boundingBoxes}
                  showOverlays={true}
                />
              )}
            </div>

            {/* Right Detection Status Indicators Panel (1 Col) */}
            <div className="space-y-6">
              <div className="p-6 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-6">
                <div>
                  <h3 className="text-base font-extrabold text-slate-100 font-outfit flex items-center gap-2">
                    <ShieldAlert className="w-5 h-5 text-cyan-400" />
                    Live Detection Status
                  </h3>
                  <p className="text-xs text-slate-400 mt-0.5">Active YOLO AI Compliance Monitor</p>
                </div>

                {/* Risk Classification Badge */}
                <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 text-center space-y-1">
                  <span className="text-[10px] font-bold text-slate-400 uppercase tracking-widest block">
                    Current Risk Level
                  </span>
                  <span className={`inline-block px-4 py-1 rounded-full text-xs font-black border ${getRiskColorClass(detectionEvent?.riskLevel)}`}>
                    {detectionEvent?.riskLevel || 'LOW'} CLASSIFICATION
                  </span>
                </div>

                {typeof detectionEvent?.personCount === 'number' && (
                  <p className="text-center text-[11px] text-slate-400">
                    {detectionEvent.personCount === 0
                      ? 'No person in frame'
                      : `${detectionEvent.personCount} person(s) in frame`}
                  </p>
                )}

                {/* Live Indicators List */}
                <div className="space-y-3">
                  <div className="text-xs font-bold text-slate-300 uppercase tracking-wider border-b border-slate-800 pb-2">
                    Compliance Indicators
                  </div>

                  {/* Helmet Detection Indicator */}
                  <div className="flex items-center justify-between p-3 rounded-xl bg-slate-800/40 border border-slate-700/40">
                    <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
                      <span>Hard Hat / Helmet</span>
                    </div>
                    {detectionEvent?.hasHelmet ? (
                      <span className="flex items-center gap-1 text-xs font-bold text-emerald-400 bg-emerald-950/60 px-2.5 py-1 rounded-lg border border-emerald-800">
                        <CheckCircle className="w-3.5 h-3.5" /> 🟢 COMPLIANT
                      </span>
                    ) : (
                      <span className="flex items-center gap-1 text-xs font-bold text-rose-400 bg-rose-950/60 px-2.5 py-1 rounded-lg border border-rose-800 animate-pulse">
                        <XCircle className="w-3.5 h-3.5" /> 🔴 MISSING
                      </span>
                    )}
                  </div>

                  {/* Safety Vest Indicator */}
                  <div className="flex items-center justify-between p-3 rounded-xl bg-slate-800/40 border border-slate-700/40">
                    <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
                      <span>High-Vis Safety Vest</span>
                    </div>
                    {detectionEvent?.hasVest ? (
                      <span className="flex items-center gap-1 text-xs font-bold text-emerald-400 bg-emerald-950/60 px-2.5 py-1 rounded-lg border border-emerald-800">
                        <CheckCircle className="w-3.5 h-3.5" /> 🟢 COMPLIANT
                      </span>
                    ) : (
                      <span className="flex items-center gap-1 text-xs font-bold text-rose-400 bg-rose-950/60 px-2.5 py-1 rounded-lg border border-rose-800 animate-pulse">
                        <XCircle className="w-3.5 h-3.5" /> 🔴 MISSING
                      </span>
                    )}
                  </div>

                  {/* Restricted Zone Status */}
                  <div className="flex items-center justify-between p-3 rounded-xl bg-slate-800/40 border border-slate-700/40">
                    <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
                      <span>Restricted Zone Boundary</span>
                    </div>
                    {detectionEvent?.inRestrictedZone ? (
                      <span className="flex items-center gap-1 text-xs font-bold text-amber-300 bg-amber-950/60 px-2.5 py-1 rounded-lg border border-amber-800">
                        <AlertTriangle className="w-3.5 h-3.5" /> ⚠️ BREACHED
                      </span>
                    ) : (
                      <span className="flex items-center gap-1 text-xs font-bold text-emerald-400 bg-emerald-950/60 px-2.5 py-1 rounded-lg border border-emerald-800">
                        <CheckCircle className="w-3.5 h-3.5" /> CLEAR
                      </span>
                    )}
                  </div>
                </div>

                {/* Target Worker Info */}
                {detectionEvent?.workerName && (
                  <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 text-xs space-y-1">
                    <span className="text-[10px] text-slate-400 uppercase font-bold">Target Identified:</span>
                    <p className="font-semibold text-slate-200">{detectionEvent.workerName} ({detectionEvent.workerId})</p>
                    <p className="text-[10px] text-slate-500 font-mono">Last Ingress: {detectionEvent.timestamp}</p>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
