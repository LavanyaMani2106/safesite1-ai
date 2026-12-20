import React from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  Video,
  AlertOctagon,
  Users,
  Bell,
  BarChart3,
  FileText,
  ShieldCheck,
  ShieldAlert,
  Settings,
  LogOut,
  UserCog,
  Volume2,
  VolumeX,
  UserCheck,
  HardHat
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { roleLabel } from '../../utils/roles';
import { useBuzzer } from '../../context/BuzzerContext';

export const Sidebar: React.FC = () => {
  const { logout, user } = useAuth();
  const { enabled: buzzerOn, setEnabled: setBuzzerOn, test: testBuzzer } = useBuzzer();

  const navItems = [
    { label: 'Dashboard', path: '/dashboard', icon: LayoutDashboard },
    { label: 'Live Monitoring', path: '/live', icon: Video },
    { label: 'Violations', path: '/violations', icon: AlertOctagon },
    { label: 'Workers', path: '/workers', icon: Users },
    { label: 'Alerts', path: '/alerts', icon: Bell },
    { label: 'Analytics', path: '/analytics', icon: BarChart3 },
    { label: 'Reports', path: '/reports', icon: FileText },
    { label: 'My Page', path: '/me', icon: LayoutDashboard, workerOnly: true },
    { label: 'Site Access', path: '/access', icon: ShieldAlert, adminOnly: true },
    { label: 'Camera Setup', path: '/camera', icon: Settings, adminOnly: true },
    { label: 'Accounts', path: '/accounts', icon: UserCheck, headOnly: true },
  ];

  return (
    <aside className="w-64 bg-slate-900 border-r border-slate-800 flex flex-col h-screen sticky top-0 shrink-0 select-none z-30">
      {/* Brand Header */}
      <div className="h-16 flex items-center gap-3 px-6 border-b border-slate-800 bg-slate-900/60">
        <div className="p-2 bg-gradient-to-br from-cyan-500 to-blue-600 rounded-xl shadow-lg shadow-cyan-500/20 text-white">
          <HardHat className="w-6 h-6" />
        </div>
        <div>
          <h1 className="font-extrabold tracking-tight text-slate-100 text-lg leading-none font-outfit">
            SafeSite<span className="text-cyan-400">.AI</span>
          </h1>
          <p className="text-[10px] uppercase font-bold tracking-wider text-slate-500 mt-0.5">
            Safety Auditor
          </p>
        </div>
      </div>

      {/* Navigation Links */}
      <nav className="flex-1 py-6 px-3 space-y-1 overflow-y-auto">
        <div className="px-3 mb-2 text-[10px] font-bold uppercase tracking-wider text-slate-500">
          Core Audit Menu
        </div>
        {navItems
          .filter((item) => {
            if (user?.role === 'USER') return !!item.workerOnly;
            if (item.workerOnly) return false;
            if (item.headOnly) return !!user?.isHead;
            return !item.adminOnly || user?.role === 'ADMIN';
          })
          .map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.path}
              to={item.path}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3.5 py-2.5 rounded-xl font-medium text-sm transition-all duration-200 group ${
                  isActive
                    ? 'bg-gradient-to-r from-cyan-500/15 to-blue-500/10 text-cyan-400 border border-cyan-500/30 shadow-md shadow-cyan-950/40'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/60'
                }`
              }
            >
              <Icon className="w-5 h-5 transition-transform group-hover:scale-110" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      {/* User Info & Logout Footer */}
      <div className="p-4 border-t border-slate-800 bg-slate-900/40">
        <div className="flex items-center justify-between p-2.5 rounded-xl bg-slate-800/40 border border-slate-700/40 mb-2">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="relative w-8 h-8 rounded-full overflow-hidden bg-cyan-500/20 border border-cyan-500/40 flex items-center justify-center font-bold text-cyan-400 text-xs shrink-0">
              {user?.name.slice(0, 2).toUpperCase() || 'SO'}
              {user?.photoUrl && (
                <img
                  src={user.photoUrl}
                  alt={user.name}
                  onError={(e) => {
                    e.currentTarget.style.display = 'none';
                  }}
                  className="absolute inset-0 w-full h-full object-cover"
                />
              )}
            </div>
            <div className="truncate">
              <p className="text-xs font-semibold text-slate-200 truncate">{user?.name || 'Safety Officer'}</p>
              <p className="text-[10px] text-slate-400 truncate">{user?.email || 'admin@safety.ai'}</p>
              {user?.role && (
                <p className="text-[9px] font-bold uppercase tracking-wider text-cyan-400/80">{roleLabel(user)}</p>
              )}
            </div>
          </div>
        </div>

        {user?.role === 'ADMIN' && (
          <div className="flex items-center gap-2 mb-2">
            <button
              type="button"
              onClick={() => setBuzzerOn(!buzzerOn)}
              aria-pressed={buzzerOn}
              title={buzzerOn ? 'Click to switch the buzzer off' : 'Click to switch the buzzer on'}
              className={`flex-1 flex items-center justify-center gap-2 px-3 py-2 text-xs font-semibold rounded-xl border transition-colors ${
                buzzerOn
                  ? 'bg-amber-500/15 text-amber-300 border-amber-500/40 hover:bg-amber-500/25'
                  : 'bg-slate-800/60 text-slate-400 border-slate-700/60 hover:bg-slate-800'
              }`}
            >
              {buzzerOn ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
              Buzzer {buzzerOn ? 'ON' : 'OFF'}
            </button>
            <button
              type="button"
              onClick={testBuzzer}
              title="Play a short test sound"
              className="px-3 py-2 text-xs font-semibold rounded-xl border text-slate-300 hover:text-white bg-slate-800/60 hover:bg-slate-800 border-slate-700/60 transition-colors"
            >
              Test
            </button>
          </div>
        )}

        <NavLink
          to="/profile"
          className={({ isActive }) =>
            `w-full flex items-center justify-center gap-2 px-3 py-2 mb-2 text-xs font-semibold rounded-xl border transition-colors ${
              isActive
                ? 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40'
                : 'text-slate-300 hover:text-white bg-slate-800/60 hover:bg-slate-800 border-slate-700/60'
            }`
          }
        >
          <UserCog className="w-3.5 h-3.5" />
          My Profile
        </NavLink>

        <button
          onClick={logout}
          className="w-full flex items-center justify-center gap-2 px-3 py-2 text-xs font-semibold text-rose-400 hover:text-rose-300 bg-rose-950/30 hover:bg-rose-900/40 border border-rose-900/50 rounded-xl transition-colors"
        >
          <LogOut className="w-3.5 h-3.5" />
          Sign Out
        </button>
      </div>
    </aside>
  );
};
