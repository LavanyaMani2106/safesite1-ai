import React from 'react';
import { AlertItem, RiskLevel } from '../../types';
import { ShieldAlert, Video, CheckCircle2, Clock, MapPin } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

interface AlertCardProps {
  alert: AlertItem;
  onResolve?: (id: string) => void;
}

export const AlertCard: React.FC<AlertCardProps> = ({ alert, onResolve }) => {
  const navigate = useNavigate();

  const getRiskStyles = (risk: RiskLevel) => {
    switch (risk) {
      case 'CRITICAL':
        return {
          border: 'border-rose-600/70 bg-gradient-to-r from-rose-950/40 via-slate-900 to-slate-900',
          badge: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
          iconColor: 'text-rose-400 bg-rose-500/10 border-rose-500/30'
        };
      case 'HIGH':
        return {
          border: 'border-red-600/50 bg-slate-900',
          badge: 'bg-red-500/20 text-red-300 border-red-500/40',
          iconColor: 'text-red-400 bg-red-500/10 border-red-500/30'
        };
      case 'MEDIUM':
        return {
          border: 'border-amber-600/50 bg-slate-900',
          badge: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
          iconColor: 'text-amber-400 bg-amber-500/10 border-amber-500/30'
        };
      default:
        return {
          border: 'border-slate-800 bg-slate-900',
          badge: 'bg-slate-700 text-slate-300 border-slate-600',
          iconColor: 'text-cyan-400 bg-cyan-500/10 border-cyan-500/30'
        };
    }
  };

  const styles = getRiskStyles(alert.riskLevel);

  return (
    <div className={`p-5 rounded-2xl border ${styles.border} transition-all duration-200 hover:border-slate-700 shadow-md`}>
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        {/* Left Info */}
        <div className="flex items-start gap-4">
          <div className={`p-3 rounded-xl border shrink-0 ${styles.iconColor}`}>
            <ShieldAlert className="w-6 h-6" />
          </div>

          <div>
            <div className="flex items-center gap-2 flex-wrap mb-1">
              <span className={`text-[10px] font-extrabold uppercase px-2.5 py-0.5 rounded-full border ${styles.badge}`}>
                {alert.riskLevel} SEVERITY
              </span>
              {alert.isResolved ? (
                <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-emerald-950/60 text-emerald-400 border border-emerald-800/60 flex items-center gap-1">
                  <CheckCircle2 className="w-3 h-3" /> RESOLVED
                </span>
              ) : (
                <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-rose-950/60 text-rose-400 border border-rose-800/60">
                  ACTION REQUIRED
                </span>
              )}
            </div>

            <h3 className="text-base font-bold text-slate-100 font-outfit">{alert.title}</h3>
            <p className="text-xs text-slate-300 mt-1 max-w-2xl">{alert.description}</p>

            <div className="flex items-center gap-4 mt-3 text-xs text-slate-400">
              <span className="flex items-center gap-1">
                <Clock className="w-3.5 h-3.5 text-slate-500" /> {alert.timestamp}
              </span>
              <span className="flex items-center gap-1">
                <MapPin className="w-3.5 h-3.5 text-slate-500" /> {alert.location}
              </span>
              <span className="font-semibold text-slate-300">
                Worker: {alert.workerName} ({alert.workerId})
              </span>
            </div>
          </div>
        </div>

        {/* Right Actions */}
        <div className="flex items-center gap-2 self-end sm:self-center shrink-0">
          <button
            onClick={() => navigate(`/live?camera=${alert.cameraId}`)}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-xl border border-slate-700 transition-colors"
          >
            <Video className="w-3.5 h-3.5 text-cyan-400" />
            View Camera
          </button>

          {!alert.isResolved && onResolve && (
            <button
              onClick={() => onResolve(alert.id)}
              className="flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl transition-colors shadow-md shadow-emerald-950/40"
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              Mark Resolved
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
