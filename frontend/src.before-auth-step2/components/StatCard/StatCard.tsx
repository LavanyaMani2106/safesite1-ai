import React, { ReactNode } from 'react';

interface StatCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon: ReactNode;
  trend?: {
    value: string;
    isPositive: boolean;
  };
  colorTheme?: 'emerald' | 'rose' | 'amber' | 'cyan' | 'slate';
}

export const StatCard: React.FC<StatCardProps> = ({
  title,
  value,
  subtitle,
  icon,
  trend,
  colorTheme = 'cyan'
}) => {
  const themeStyles = {
    emerald: {
      iconBg: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30',
      glow: 'hover:border-emerald-500/40 shadow-emerald-950/20',
    },
    rose: {
      iconBg: 'bg-rose-500/10 text-rose-400 border-rose-500/30',
      glow: 'hover:border-rose-500/40 shadow-rose-950/20',
    },
    amber: {
      iconBg: 'bg-amber-500/10 text-amber-400 border-amber-500/30',
      glow: 'hover:border-amber-500/40 shadow-amber-950/20',
    },
    cyan: {
      iconBg: 'bg-cyan-500/10 text-cyan-400 border-cyan-500/30',
      glow: 'hover:border-cyan-500/40 shadow-cyan-950/20',
    },
    slate: {
      iconBg: 'bg-slate-700/40 text-slate-300 border-slate-600/40',
      glow: 'hover:border-slate-600/60 shadow-slate-950/20',
    }
  };

  const currentTheme = themeStyles[colorTheme];

  return (
    <div className={`p-5 rounded-2xl bg-slate-900/90 border border-slate-800 transition-all duration-300 hover:-translate-y-0.5 shadow-lg ${currentTheme.glow}`}>
      <div className="flex items-center justify-between mb-3">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          {title}
        </span>
        <div className={`p-2.5 rounded-xl border ${currentTheme.iconBg}`}>
          {icon}
        </div>
      </div>

      <div className="flex items-baseline gap-2">
        <span className="text-2xl font-black text-slate-100 font-outfit tracking-tight">
          {value}
        </span>
        {trend && (
          <span className={`text-xs font-bold px-1.5 py-0.5 rounded ${
            trend.isPositive ? 'text-emerald-400 bg-emerald-950/40' : 'text-rose-400 bg-rose-950/40'
          }`}>
            {trend.value}
          </span>
        )}
      </div>

      {subtitle && (
        <p className="text-xs text-slate-400 mt-1 font-medium">
          {subtitle}
        </p>
      )}
    </div>
  );
};
