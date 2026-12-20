import React, { useState } from 'react';
import { Bell, Search, ShieldCheck, Activity, Wifi } from 'lucide-react';

interface NavbarProps {
  title?: string;
  subtitle?: string;
}

export const Navbar: React.FC<NavbarProps> = ({
  title = 'Safety Command Dashboard',
  subtitle = 'Metropolis North Tower Construction Site'
}) => {
  const [unreadCount, setUnreadCount] = useState<number>(3);
  const [showNotifications, setShowNotifications] = useState<boolean>(false);

  return (
    <header className="h-16 bg-slate-900/80 backdrop-blur-md border-b border-slate-800 px-8 flex items-center justify-between sticky top-0 z-20">
      {/* Page Title & Site Location */}
      <div>
        <h2 className="text-base font-bold text-slate-100 font-outfit tracking-wide flex items-center gap-2">
          {title}
        </h2>
        <p className="text-xs text-slate-400 font-medium">{subtitle}</p>
      </div>

      {/* Right Controls */}
      <div className="flex items-center gap-4">
        {/* System Status Badge */}
        <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-full bg-slate-800/80 border border-slate-700/60 text-xs">
          <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
          <span className="text-slate-300 font-medium">YOLOv12 Engine:</span>
         <span className="text-emerald-400 font-bold">LIVE</span>
        </div>

        {/* Search Bar */}
        <div className="relative hidden md:block">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Search workers, IDs, cameras..."
            className="pl-9 pr-4 py-1.5 text-xs bg-slate-800/60 text-slate-200 placeholder-slate-500 rounded-xl border border-slate-700/60 focus:outline-none focus:border-cyan-500 transition-colors w-56"
          />
        </div>

        {/* Notifications Bell Button */}
        <div className="relative">
          <button
            onClick={() => {
              setShowNotifications(!showNotifications);
              if (unreadCount > 0) setUnreadCount(0);
            }}
            className="relative p-2 text-slate-300 hover:text-slate-100 bg-slate-800/60 hover:bg-slate-700/80 rounded-xl border border-slate-700/60 transition-colors"
          >
            <Bell className="w-4 h-4" />
            {unreadCount > 0 && (
              <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-rose-500 text-white text-[10px] font-extrabold flex items-center justify-center animate-bounce">
                {unreadCount}
              </span>
            )}
          </button>

          {/* Notifications Dropdown Panel */}
          {showNotifications && (
            <div className="absolute right-0 mt-2 w-80 bg-slate-900 border border-slate-700/80 rounded-2xl shadow-2xl p-4 z-50 animate-fadeIn">
              <div className="flex items-center justify-between pb-3 border-b border-slate-800">
                <h4 className="text-xs font-bold text-slate-200 uppercase tracking-wider">Live System Alerts</h4>
                <span className="text-[10px] bg-slate-800 px-2 py-0.5 rounded text-slate-400">Mock Feed</span>
              </div>
              <div className="py-2 space-y-2 max-h-64 overflow-y-auto">
                <div className="p-2.5 rounded-xl bg-rose-950/30 border border-rose-900/40 text-xs">
                  <p className="font-semibold text-rose-300">🔴 CRITICAL: Restricted Zone Entry</p>
                  <p className="text-[11px] text-slate-400 mt-0.5">Worker WRK-106 detected inside crane swing radius (CAM-03)</p>
                  <span className="text-[10px] text-slate-500">2 mins ago</span>
                </div>
                <div className="p-2.5 rounded-xl bg-amber-950/30 border border-amber-900/40 text-xs">
                  <p className="font-semibold text-amber-300">⚠️ HIGH: Missing Hard Hat</p>
                  <p className="text-[11px] text-slate-400 mt-0.5">Worker WRK-102 unequipped on Level 4 scaffolding (CAM-01)</p>
                  <span className="text-[10px] text-slate-500">8 mins ago</span>
                </div>
              </div>
              <div className="pt-2 border-t border-slate-800 text-center">
                <a href="/alerts" className="text-xs text-cyan-400 hover:text-cyan-300 font-medium">
                  View All Alerts →
                </a>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
};
