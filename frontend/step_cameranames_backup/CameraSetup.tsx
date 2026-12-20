import React, { useCallback, useEffect, useState } from 'react';
import { Navbar } from '../../components/Navbar/Navbar';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { EmptyState } from '../../components/Common/EmptyState';
import { useAuth } from '../../context/AuthContext';
import * as api from '../../services/api';
import { CameraOption, CameraSettings } from '../../services/api';
import { Camera, RefreshCw } from 'lucide-react';

const errorText = (err: any, fallback: string) => err.response?.data?.error || err.message || fallback;

const DRIVER_CHOICES = [
  { value: 'auto', label: 'Automatic (default)' },
  { value: 'dshow', label: 'DirectShow (try this if Iriun Webcam is missing)' },
  { value: 'msmf', label: 'Windows Media Foundation' },
];

const fieldClass =
  'px-3.5 py-2.5 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500';

export const CameraSetup: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';

  const [current, setCurrent] = useState<CameraSettings | null>(null);
  const [cameras, setCameras] = useState<CameraOption[] | null>(null);
  const [driver, setDriver] = useState<string>('auto');
  const [label, setLabel] = useState<string>('');
  const [scanning, setScanning] = useState<boolean>(false);
  const [switchingTo, setSwitchingTo] = useState<number | null>(null);
  const [error, setError] = useState<string>('');
  const [notice, setNotice] = useState<string>('');

  const loadSettings = useCallback(async () => {
    try {
      const settings = await api.getCameraSettings();
      setCurrent(settings);
      return settings;
    } catch (err: any) {
      setError(errorText(err, 'Could not read the camera settings.'));
      return null;
    }
  }, []);

  useEffect(() => {
    if (!isAdmin) return;
    void loadSettings().then((settings) => {
      if (settings) {
        setDriver(settings.driver);
        setLabel(settings.label);
      }
    });
  }, [isAdmin, loadSettings]);

  const handleScan = async () => {
    setScanning(true);
    setError('');
    setNotice('');
    try {
      setCameras(await api.scanCameras(driver));
      await loadSettings();
    } catch (err: any) {
      setError(errorText(err, 'The camera scan failed.'));
    } finally {
      setScanning(false);
    }
  };

  const handleUse = async (index: number) => {
    setSwitchingTo(index);
    setError('');
    setNotice('');
    try {
      const result = await api.selectCamera(index, driver, label.trim());
      setCameras((prev) => (prev ? prev.map((cam) => ({ ...cam, active: cam.index === index })) : prev));
      setCurrent((prev) => ({ index, driver: result.driver, label: result.label, online: prev?.online ?? true }));
      setLabel(result.label);
      setNotice('Now using camera ' + index + ' as "' + result.label + '". The live view and the face watcher switch over within a few seconds.');
    } catch (err: any) {
      setError(errorText(err, 'Could not switch to that camera.'));
    } finally {
      setSwitchingTo(null);
    }
  };

  if (!isAdmin) {
    return (
      <div className="min-h-screen bg-[#0F172A] pb-12">
        <Navbar title="Camera Setup" subtitle="Choose the camera the safety monitoring uses" />
        <div className="p-8 max-w-7xl mx-auto">
          <EmptyState title="Admins only" description="Only an Admin can change the site camera." />
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <Navbar title="Camera Setup" subtitle="Choose the camera the safety monitoring and face watcher use" />

      <div className="p-8 space-y-6 max-w-7xl mx-auto">
        <div className="p-5 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-4">
          <p className="text-xs text-slate-300">
            The backend uses one camera at a time for PPE detection, the live view and unknown-face alerts. Scan, compare the
            previews, then choose one.
          </p>
          <ul className="text-[11px] text-slate-500 list-disc pl-5 space-y-1">
            <li>The laptop camera shows a live picture of the room.</li>
            <li>
              Iriun Webcam only appears once the Iriun app is running on your phone and PC. If it is running and still
              missing, set the driver to DirectShow and scan again.
            </li>
            <li>The camera in use is held by the backend, so its preview is its latest live frame.</li>
          </ul>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label htmlFor="camera-driver" className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                Camera driver
              </label>
              <select
                id="camera-driver"
                value={driver}
                onChange={(e) => {
                  setDriver(e.target.value);
                  setCameras(null);
                }}
                className={fieldClass + ' w-full'}
              >
                {DRIVER_CHOICES.map((choice) => (
                  <option key={choice.value} value={choice.value}>
                    {choice.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="camera-label" className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                Name shown on Live Monitoring
              </label>
              <input
                id="camera-label"
                type="text"
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                placeholder="e.g. Iriun phone camera"
                maxLength={40}
                className={fieldClass + ' w-full'}
              />
            </div>
          </div>

          <div className="flex items-center gap-3 flex-wrap">
            <button
              type="button"
              onClick={() => void handleScan()}
              disabled={scanning}
              className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold text-xs uppercase tracking-wider flex items-center gap-2 shadow-lg shadow-cyan-500/25 disabled:opacity-50 transition-all"
            >
              <RefreshCw className={`w-4 h-4 ${scanning ? 'animate-spin' : ''}`} />
              {scanning ? 'Scanning...' : 'Scan cameras'}
            </button>
            {current && (
              <span className="text-xs text-slate-400">
                Using camera {current.index} as "{current.label}" ({current.online ? 'online' : 'not delivering frames'})
              </span>
            )}
          </div>
        </div>

        {error && (
          <div role="alert" className="p-3.5 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-300 text-xs">
            {error}
          </div>
        )}
        {notice && (
          <div className="p-3.5 rounded-xl bg-emerald-950/40 border border-emerald-800/60 text-emerald-300 text-xs">
            {notice}
          </div>
        )}

        {scanning && !cameras && <LoadingSpinner message="Scanning for cameras. This can take up to 20 seconds..." size="lg" />}

        {cameras && cameras.length === 0 && (
          <EmptyState
            title="No cameras found"
            description="Start Iriun Webcam or plug in a camera. If it is running, try the DirectShow driver and scan again."
          />
        )}

        {cameras && cameras.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {cameras.map((cam) => (
              <div
                key={cam.index}
                className={`p-4 rounded-2xl bg-slate-900/90 border shadow-xl space-y-3 ${
                  cam.active ? 'border-cyan-500/60' : 'border-slate-800'
                }`}
              >
                <div className="aspect-video rounded-xl bg-slate-950 border border-slate-800 overflow-hidden flex items-center justify-center">
                  {cam.thumbnail ? (
                    <img src={cam.thumbnail} alt={'Camera ' + cam.index} className="w-full h-full object-cover" />
                  ) : (
                    <Camera className="w-10 h-10 text-slate-600" />
                  )}
                </div>
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <p className="text-sm font-bold text-slate-100">Camera {cam.index}</p>
                    <p className="text-[11px] text-slate-500">
                      {cam.width && cam.height ? cam.width + ' x ' + cam.height : 'No picture'}
                    </p>
                  </div>
                  {cam.active && (
                    <span className="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold border bg-cyan-500/20 text-cyan-300 border-cyan-500/40">
                      IN USE
                    </span>
                  )}
                </div>
                {cam.dark && (
                  <p className="text-[11px] text-amber-300">
                    The picture is black. A virtual camera such as Iriun may not be started yet.
                  </p>
                )}
                {!cam.available && <p className="text-[11px] text-amber-300">This camera is not delivering frames.</p>}
                {!cam.active && (
                  <button
                    type="button"
                    disabled={!cam.available || switchingTo !== null}
                    onClick={() => void handleUse(cam.index)}
                    className="w-full px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs uppercase tracking-wider disabled:opacity-40 transition-colors"
                  >
                    {switchingTo === cam.index ? 'Switching...' : 'Use this camera'}
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
