import React from 'react';
import { X, ShieldAlert, Camera, MapPin, Clock, UserCheck } from 'lucide-react';
import { Violation } from '../../types';

interface EvidenceModalProps {
  violation: Violation | null;
  onClose: () => void;
}

export const EvidenceModal: React.FC<EvidenceModalProps> = ({ violation, onClose }) => {
  if (!violation) return null;

  const getRiskBadgeColor = (risk: string) => {
    switch (risk) {
      case 'CRITICAL': return 'bg-rose-500/20 text-rose-300 border-rose-500/40';
      case 'HIGH': return 'bg-red-500/20 text-red-300 border-red-500/40';
      case 'MEDIUM': return 'bg-amber-500/20 text-amber-300 border-amber-500/40';
      default: return 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40';
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-md animate-fadeIn">
      <div className="relative w-full max-w-3xl bg-slate-900 border border-slate-700/80 rounded-2xl shadow-2xl overflow-hidden flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-800 bg-slate-800/40">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-rose-500/10 text-rose-400 border border-rose-500/20">
              <ShieldAlert className="w-5 h-5" />
            </div>
            <div>
              <h3 className="font-bold text-slate-100 text-lg">Safety Violation Evidence Frame</h3>
              <p className="text-xs text-slate-400">ID: {violation.id}</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="p-6 overflow-y-auto space-y-6 max-h-[80vh]">
          {/* Evidence Image Container */}
          <div className="relative rounded-xl overflow-hidden border border-slate-700 bg-slate-950 group">
            <img
              src={violation.evidenceImageUrl}
              alt="Violation frame capture"
              className="w-full h-80 object-contain bg-black"
            />
            {/* Labels. The saved frame is the raw camera image, so these describe the violation and do not mark a position. */}
            <span className="absolute top-3 left-3 bg-rose-600 text-white text-[10px] font-bold px-2 py-1 rounded shadow">
              VIOLATION: {violation.violationType.replace('_', ' ')}
            </span>
            <span className="absolute bottom-3 left-3 bg-black/80 text-rose-300 text-[10px] font-mono px-2 py-1 rounded">
              {typeof violation.confidence === 'number'
                ? `Person detection confidence: ${(violation.confidence * 100).toFixed(0)}%`
                : 'Confidence not recorded (older entry)'}
            </span>

            <div className="absolute bottom-3 right-3 bg-slate-900/90 text-slate-300 text-xs px-3 py-1.5 rounded-lg backdrop-blur border border-slate-700/80 flex items-center gap-2">
              <Camera className="w-3.5 h-3.5 text-cyan-400" />
              Camera Feed: {violation.cameraId.toUpperCase()}
            </div>
          </div>

          {/* Details Metadata Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-700/50 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs text-slate-400 flex items-center gap-1.5">
                  <UserCheck className="w-3.5 h-3.5 text-slate-400" /> Worker
                </span>
                <span className="text-sm font-semibold text-slate-200">{violation.workerName} ({violation.workerId})</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-xs text-slate-400 flex items-center gap-1.5">
                  <Clock className="w-3.5 h-3.5 text-slate-400" /> Timestamp
                </span>
                <span className="text-xs font-mono text-slate-300">{violation.timestamp}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-xs text-slate-400 flex items-center gap-1.5">
                  <MapPin className="w-3.5 h-3.5 text-slate-400" /> Location
                </span>
                <span className="text-xs text-slate-300">{violation.location}</span>
              </div>
            </div>

            <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-700/50 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs text-slate-400">Risk Severity</span>
                <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${getRiskBadgeColor(violation.riskLevel)}`}>
                  {violation.riskLevel}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-xs text-slate-400">Audit Status</span>
                <span className="text-xs font-medium px-2 py-0.5 rounded bg-slate-700 text-slate-300">
                  {violation.status}
                </span>
              </div>
              <div className="pt-1">
                <p className="text-xs text-slate-400 font-medium mb-1">Inspector Notes:</p>
                <p className="text-xs text-slate-300 italic bg-slate-900/60 p-2 rounded border border-slate-800">
                  "{violation.notes || 'No notes attached.'}"
                </p>
              </div>
            </div>
          </div>
        </div>

        {/* Modal Footer */}
        <div className="flex items-center justify-end px-6 py-3 border-t border-slate-800 bg-slate-800/20">
          <button
            onClick={onClose}
            className="px-4 py-2 text-xs font-medium text-slate-300 bg-slate-800 hover:bg-slate-700 rounded-lg transition-colors border border-slate-700"
          >
            Close Modal
          </button>
        </div>
      </div>
    </div>
  );
};
