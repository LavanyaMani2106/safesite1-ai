import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ShieldAlert, X } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useAccessSocket } from '../../hooks/useAccessSocket';
import { AccessAlert } from '../../services/api';

const SHOW_FOR_MS = 45000;

/** Admin-only pop-up with a beep when the site camera sees a face nobody has approved. */
export const AccessAlertBanner: React.FC = () => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isAdmin = user?.role === 'ADMIN';
  const [current, setCurrent] = useState<AccessAlert | null>(null);
  const hideTimer = useRef<number | undefined>(undefined);

  const beep = () => {
    try {
      const Ctx = (window as any).AudioContext || (window as any).webkitAudioContext;
      if (!Ctx) return;
      const ctx = new Ctx();
      const oscillator = ctx.createOscillator();
      const gain = ctx.createGain();
      oscillator.type = 'square';
      oscillator.frequency.value = 880;
      gain.gain.value = 0.08;
      oscillator.connect(gain);
      gain.connect(ctx.destination);
      oscillator.start();
      oscillator.stop(ctx.currentTime + 0.35);
      window.setTimeout(() => ctx.close(), 600);
    } catch {
      // The sound is optional; browsers may block it until the page has been clicked once.
    }
  };

  useAccessSocket(
    {
      onUnknownFace: (alert) => {
        setCurrent(alert);
        beep();
        window.clearTimeout(hideTimer.current);
        hideTimer.current = window.setTimeout(() => setCurrent(null), SHOW_FOR_MS);
      },
    },
    isAdmin
  );

  useEffect(() => {
    return () => window.clearTimeout(hideTimer.current);
  }, []);

  if (!isAdmin || !current) return null;

  return (
    <div
      role="alert"
      className="fixed top-4 right-4 z-50 w-96 max-w-[calc(100vw-2rem)] p-4 rounded-2xl bg-rose-950/95 border border-rose-700 shadow-2xl shadow-rose-950/60 flex items-start gap-3"
    >
      {current.snapshotUrl ? (
        <img src={current.snapshotUrl} alt="Unknown person" className="w-16 h-16 rounded-xl object-cover border border-rose-800 shrink-0" />
      ) : (
        <ShieldAlert className="w-10 h-10 text-rose-300 shrink-0" />
      )}
      <div className="flex-1 min-w-0">
        <p className="text-sm font-bold text-rose-100">
          {current.repeat ? 'Denied person seen again' : 'Unknown person at the site camera'}
        </p>
        {current.note && <p className="text-[11px] text-rose-300 mt-0.5">{current.note}</p>}
        <p className="text-[11px] text-rose-300/80 mt-0.5">Alert {current.id}. Approve or deny access.</p>
        <button
          type="button"
          onClick={() => {
            setCurrent(null);
            navigate('/access');
          }}
          className="mt-2 px-3 py-1.5 rounded-lg bg-rose-500/30 hover:bg-rose-500/40 text-rose-100 text-xs font-bold border border-rose-500/50 transition-colors"
        >
          Review now
        </button>
      </div>
      <button
        type="button"
        onClick={() => setCurrent(null)}
        aria-label="Dismiss"
        className="p-1 rounded-lg text-rose-300 hover:text-rose-100 hover:bg-rose-900/60 transition-colors"
      >
        <X className="w-4 h-4" />
      </button>
    </div>
  );
};
