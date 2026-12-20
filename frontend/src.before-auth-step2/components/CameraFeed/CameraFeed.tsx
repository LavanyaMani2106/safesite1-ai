import React, { useState } from 'react';
import { CameraFeedInfo, BoundingBox, RiskLevel } from '../../types';
import { Camera, Eye, ShieldAlert, Radio, Maximize2, Sparkles } from 'lucide-react';

interface CameraFeedProps {
  camera: CameraFeedInfo;
  boundingBoxes?: BoundingBox[];
  showOverlays?: boolean;
  isCompact?: boolean;
  onSelect?: () => void;
}

export const CameraFeed: React.FC<CameraFeedProps> = ({
  camera,
  boundingBoxes = [],
  showOverlays = true,
  isCompact = false,
  onSelect
}) => {
  const [overlaysEnabled, setOverlaysEnabled] = useState<boolean>(showOverlays);

  const getRiskColor = (risk: RiskLevel) => {
    switch (risk) {
      case 'CRITICAL': return 'bg-rose-500 text-white';
      case 'HIGH': return 'bg-red-500 text-white';
      case 'MEDIUM': return 'bg-amber-500 text-black font-bold';
      default: return 'bg-emerald-500 text-black font-bold';
    }
  };

  const getBoxBorderColor = (color: string) => {
    switch (color) {
      case 'red': return 'border-red-500 bg-red-500/10 text-red-300';
      case 'amber': return 'border-amber-500 bg-amber-500/10 text-amber-300';
      case 'cyan': return 'border-cyan-500 bg-cyan-500/10 text-cyan-300';
      default: return 'border-emerald-500 bg-emerald-500/10 text-emerald-300';
    }
  };

  // A live camera serves a real video stream from the backend, and the backend draws the detection
  // boxes onto it, so the overlay button just asks for the stream with or without them.
  const isLiveStream = camera.streamPlaceholderUrl?.includes('/stream') ?? false;
  const imageSrc = isLiveStream
    ? `${camera.streamPlaceholderUrl}?overlay=${overlaysEnabled ? 1 : 0}`
    : camera.streamPlaceholderUrl;

  return (
    <div
      onClick={onSelect}
      className={`relative rounded-2xl overflow-hidden border border-slate-800 bg-slate-950 shadow-xl group transition-all duration-300 ${
        onSelect ? 'cursor-pointer hover:border-cyan-500/60' : ''
      }`}
    >
      {/* Feed Media Canvas Placeholder */}
      <div className={`relative w-full ${isCompact ? 'h-48' : 'h-80 md:h-[420px]'} overflow-hidden bg-slate-900`}>
        <img
          src={imageSrc}
          alt={camera.name}
          className={
            isLiveStream
              ? 'w-full h-full object-contain bg-black'
              : 'w-full h-full object-cover opacity-90 group-hover:scale-105 transition-transform duration-700'
          }
        />

        {/* Scanline & Grid Effect Overlay */}
        <div className="absolute inset-0 bg-gradient-to-t from-slate-950 via-transparent to-slate-950/40 pointer-events-none" />

        {/* Top Floating Live Bar */}
        <div className="absolute top-3 left-3 right-3 flex items-center justify-between pointer-events-none z-10">
          <div className="flex items-center gap-2 bg-slate-950/80 backdrop-blur-md px-3 py-1.5 rounded-xl border border-slate-700/80">
            <Radio className="w-3.5 h-3.5 text-rose-500 animate-pulse" />
            <span className="text-xs font-bold text-slate-100 uppercase tracking-wider">{camera.name}</span>
          </div>

          <div className="flex items-center gap-2">
            <span className={`text-[10px] uppercase font-black px-2.5 py-1 rounded-lg backdrop-blur shadow ${getRiskColor(camera.currentRiskLevel)}`}>
              {camera.currentRiskLevel} RISK
            </span>
          </div>
        </div>

        {/* AI BOUNDING BOX OVERLAYS (Simulated YOLOv8 Detection Layer) */}
        {overlaysEnabled && boundingBoxes.length > 0 && (
          <div className="absolute inset-0 pointer-events-none z-0">
            {boundingBoxes.map((box, idx) => (
              <div
                key={idx}
                style={{
                  left: `${box.x}%`,
                  top: `${box.y}%`,
                  width: `${box.width}%`,
                  height: `${box.height}%`,
                }}
                className={`absolute border-2 rounded transition-all duration-300 ${getBoxBorderColor(box.color)}`}
              >
                <div className="absolute -top-6 left-0 flex items-center gap-1 bg-slate-950/90 text-[10px] font-bold px-2 py-0.5 rounded shadow border border-slate-700 whitespace-nowrap">
                  <span>{box.label}</span>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Bottom Metadata & Overlay Controls Bar */}
        <div className="absolute bottom-3 left-3 right-3 flex items-center justify-between z-10">
          <div className="flex items-center gap-2 bg-slate-950/80 backdrop-blur-md px-3 py-1 rounded-lg border border-slate-800 text-[11px] text-slate-300">
            <Camera className="w-3.5 h-3.5 text-cyan-400" />
            <span>{camera.location}</span>
            <span className="text-slate-600">|</span>
            <span className="font-semibold text-slate-200">{camera.activeWorkersCount} Workers Detected</span>
          </div>

          {!isCompact && (
            <div className="flex items-center gap-2 pointer-events-auto">
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setOverlaysEnabled(!overlaysEnabled);
                }}
                className={`flex items-center gap-1.5 px-3 py-1 text-xs font-semibold rounded-lg backdrop-blur border transition-all ${
                  overlaysEnabled
                    ? 'bg-cyan-500/20 text-cyan-300 border-cyan-500/50'
                    : 'bg-slate-900/80 text-slate-400 border-slate-700'
                }`}
              >
                <Sparkles className="w-3.5 h-3.5" />
                {overlaysEnabled ? 'YOLO Overlay ON' : 'YOLO Overlay OFF'}
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
