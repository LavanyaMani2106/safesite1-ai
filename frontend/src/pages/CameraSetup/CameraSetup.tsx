import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Navbar } from '../../components/Navbar/Navbar';
import { LoadingSpinner } from '../../components/Common/LoadingSpinner';
import { EmptyState } from '../../components/Common/EmptyState';
import { CAMERA_CHANGED_EVENT, SITE_CAMERA_STORAGE_KEY } from '../../components/BrowserCameraUplink/BrowserCameraUplink';
import { useAuth } from '../../context/AuthContext';
import * as api from '../../services/api';
import { CameraOption, CameraSettings } from '../../services/api';
import { Camera, RefreshCw } from 'lucide-react';

const errorText = (err: any, fallback: string) => err.response?.data?.error || err.message || fallback;

const DRIVER_CHOICES = [
  { value: 'auto', label: 'Automatic (default)' },
  { value: 'dshow', label: 'DirectShow' },
  { value: 'msmf', label: 'Windows Media Foundation' },
];

const fieldClass =
  'px-3.5 py-2.5 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500';
const labelClass = 'block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5';

export const CameraSetup: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';
  const videoRef = useRef<HTMLVideoElement>(null);

  const [current, setCurrent] = useState<CameraSettings | null>(null);
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [selectedId, setSelectedId] = useState<string>('');
  const [label, setLabel] = useState<string>('');
  const [listError, setListError] = useState<string>('');
  const [previewError, setPreviewError] = useState<string>('');
  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string>('');
  const [notice, setNotice] = useState<string>('');

  // Advanced: cameras the backend opens by number
  const [cameras, setCameras] = useState<CameraOption[] | null>(null);
  const [driver, setDriver] = useState<string>('auto');
  const [scanning, setScanning] = useState<boolean>(false);
  const [switchingTo, setSwitchingTo] = useState<number | null>(null);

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

  const loadDevices = useCallback(async () => {
    setListError('');
    if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) {
      setListError('This browser cannot list cameras. Use Chrome or Edge at http://localhost:3000.');
      return;
    }
    try {
      // Camera names are only shown after the browser has been given permission once.
      const probe = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      probe.getTracks().forEach((track) => track.stop());
    } catch {
      setListError('Allow camera access for this site so the camera names can be shown, then click Refresh list.');
    }
    const all = (await navigator.mediaDevices.enumerateDevices()).filter((device) => device.kind === 'videoinput');
    setDevices(all);
    let saved = '';
    try {
      saved = localStorage.getItem(SITE_CAMERA_STORAGE_KEY) || '';
    } catch {
      saved = '';
    }
    setSelectedId((previous) => previous || (all.some((d) => d.deviceId === saved) ? saved : all[0]?.deviceId || ''));
  }, []);

  useEffect(() => {
    if (!isAdmin) return;
    void loadSettings().then((settings) => {
      if (settings) setDriver(settings.driver);
    });
    void loadDevices();
  }, [isAdmin, loadSettings, loadDevices]);

  // Live preview of the camera chosen in the dropdown
  useEffect(() => {
    let cancelled = false;
    let stream: MediaStream | null = null;
    const device = devices.find((d) => d.deviceId === selectedId);
    setLabel(device?.label || '');
    setPreviewError('');
    if (!selectedId || !navigator.mediaDevices) return undefined;

    const run = async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { deviceId: { exact: selectedId } }, audio: false });
        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play().catch(() => undefined);
        }
      } catch {
        setPreviewError(
          'Could not open this camera. Another app may be using it, or its app (for example Iriun Webcam) is not running.'
        );
      }
    };
    void run();
    return () => {
      cancelled = true;
      stream?.getTracks().forEach((track) => track.stop());
    };
  }, [selectedId, devices]);

  const handleUseBrowserCamera = async () => {
    const device = devices.find((d) => d.deviceId === selectedId);
    if (!device) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      localStorage.setItem(SITE_CAMERA_STORAGE_KEY, device.deviceId);
      const result = await api.selectCamera({ source: 'browser', label: label.trim() || device.label || 'Browser camera' });
      window.dispatchEvent(new Event(CAMERA_CHANGED_EVENT));
      setCurrent((prev) => ({ index: prev?.index ?? 0, driver: result.driver, label: result.label, source: 'browser', online: prev?.online ?? false }));
      setNotice(
        'The site camera is now "' + result.label + '". Keep this app open in a browser tab: the picture is sent from the browser, ' +
          'and monitoring stops if you sign out or close the tab. Open Live Monitoring to check it.'
      );
    } catch (err: any) {
      setError(errorText(err, 'Could not switch the site camera.'));
    } finally {
      setBusy(false);
    }
  };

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

  const handleUseBackendCamera = async (index: number) => {
    setSwitchingTo(index);
    setError('');
    setNotice('');
    try {
      const result = await api.selectCamera({ source: 'device', index, driver, label: label.trim() || undefined });
      setCameras((prev) => (prev ? prev.map((cam) => ({ ...cam, active: cam.index === index })) : prev));
      setCurrent((prev) => ({ index, driver: result.driver, label: result.label, source: 'device', online: prev?.online ?? true }));
      window.dispatchEvent(new Event(CAMERA_CHANGED_EVENT));
      setNotice('Now using backend camera ' + index + '. The live view and the face watcher switch over within a few seconds.');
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

  const savedId = (() => {
    try {
      return localStorage.getItem(SITE_CAMERA_STORAGE_KEY) || '';
    } catch {
      return '';
    }
  })();
  const inUseHere = current?.source === 'browser' && savedId !== '' && savedId === selectedId;

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <Navbar title="Camera Setup" subtitle="Choose the camera the safety monitoring and face watcher use" />

      <div className="p-8 space-y-6 max-w-7xl mx-auto">
        {/* Named camera dropdown */}
        <div className="p-5 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-4">
          <div>
            <h2 className="text-sm font-bold text-slate-100">Site camera</h2>
            <p className="text-[11px] text-slate-500 mt-1">
              Pick a camera by name, for example your laptop camera or Iriun Webcam. Your browser sends its picture to the
              backend for PPE detection and unknown-face alerts.
            </p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="space-y-4">
              <div>
                <label htmlFor="site-camera" className={labelClass}>
                  Camera
                </label>
                <select
                  id="site-camera"
                  value={selectedId}
                  onChange={(e) => setSelectedId(e.target.value)}
                  className={fieldClass + ' w-full'}
                >
                  {devices.length === 0 && <option value="">No cameras found</option>}
                  {devices.map((device, i) => (
                    <option key={device.deviceId || i} value={device.deviceId}>
                      {(device.label || 'Camera ' + (i + 1)) +
                        (current?.source === 'browser' && device.deviceId === savedId ? '  (in use)' : '')}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="site-camera-name" className={labelClass}>
                  Name shown on Live Monitoring
                </label>
                <input
                  id="site-camera-name"
                  type="text"
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  maxLength={40}
                  className={fieldClass + ' w-full'}
                />
              </div>
              <div className="flex items-center gap-3 flex-wrap">
                <button
                  type="button"
                  disabled={busy || !selectedId}
                  onClick={() => void handleUseBrowserCamera()}
                  className="px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs uppercase tracking-wider disabled:opacity-40 transition-colors"
                >
                  {busy ? 'Saving...' : inUseHere ? 'Update name' : 'Use this camera'}
                </button>
                <button
                  type="button"
                  onClick={() => void loadDevices()}
                  className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold text-xs border border-slate-700 flex items-center gap-2 transition-colors"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  Refresh list
                </button>
              </div>
              {current && (
                <p className="text-[11px] text-slate-500">
                  Site camera now:{' '}
                  <span className="text-slate-300">
                    {current.label} ({current.source === 'browser' ? 'browser camera' : 'backend camera ' + current.index},{' '}
                    {current.online ? 'online' : 'no picture yet'})
                  </span>
                </p>
              )}
              {listError && <p className="text-[11px] text-amber-300">{listError}</p>}
            </div>

            <div>
              <p className={labelClass}>Preview</p>
              <div className="aspect-video rounded-xl bg-slate-950 border border-slate-800 overflow-hidden flex items-center justify-center">
                <video ref={videoRef} autoPlay playsInline muted className="w-full h-full object-cover" />
              </div>
              {previewError ? (
                <p className="text-[11px] text-amber-300 mt-2">{previewError}</p>
              ) : (
                <p className="text-[11px] text-slate-500 mt-2">
                  Iriun Webcam shows a black screen with "Please start Iriun Webcam" until the Iriun app is running on your
                  phone and PC.
                </p>
              )}
            </div>
          </div>
        </div>

        {error && (
          <div role="alert" className="p-3.5 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-300 text-xs">
            {error}
          </div>
        )}
        {notice && (
          <div className="p-3.5 rounded-xl bg-emerald-950/40 border border-emerald-800/60 text-emerald-300 text-xs">{notice}</div>
        )}

        {/* Advanced: backend cameras by number */}
        <details className="p-5 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl">
          <summary className="cursor-pointer text-sm font-bold text-slate-100">
            Advanced: let the backend open a camera by number
          </summary>
          <div className="mt-4 space-y-4">
            <p className="text-[11px] text-slate-500">
              Use this only if you do not want to keep a browser tab open. Cameras are listed by number, not by name, and
              virtual cameras such as Iriun are sometimes missing.
            </p>
            <div className="flex items-end gap-3 flex-wrap">
              <div>
                <label htmlFor="camera-driver" className={labelClass}>
                  Camera driver
                </label>
                <select
                  id="camera-driver"
                  value={driver}
                  onChange={(e) => {
                    setDriver(e.target.value);
                    setCameras(null);
                  }}
                  className={fieldClass}
                >
                  {DRIVER_CHOICES.map((choice) => (
                    <option key={choice.value} value={choice.value}>
                      {choice.label}
                    </option>
                  ))}
                </select>
              </div>
              <button
                type="button"
                onClick={() => void handleScan()}
                disabled={scanning}
                className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold text-xs border border-slate-700 flex items-center gap-2 disabled:opacity-50 transition-colors"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${scanning ? 'animate-spin' : ''}`} />
                {scanning ? 'Scanning...' : 'Scan cameras'}
              </button>
            </div>

            {scanning && !cameras && <LoadingSpinner message="Scanning for cameras. This can take up to 20 seconds..." size="lg" />}
            {cameras && cameras.length === 0 && (
              <p className="text-xs text-amber-300">No cameras found with this driver. Try another driver.</p>
            )}
            {cameras && cameras.length > 0 && (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {cameras.map((cam) => (
                  <div
                    key={cam.index}
                    className={`p-3 rounded-2xl bg-slate-950/60 border space-y-2 ${cam.active ? 'border-cyan-500/60' : 'border-slate-800'}`}
                  >
                    <div className="aspect-video rounded-xl bg-slate-950 border border-slate-800 overflow-hidden flex items-center justify-center">
                      {cam.thumbnail ? (
                        <img src={cam.thumbnail} alt={'Camera ' + cam.index} className="w-full h-full object-cover" />
                      ) : (
                        <Camera className="w-8 h-8 text-slate-600" />
                      )}
                    </div>
                    <div className="flex items-center justify-between">
                      <p className="text-xs font-bold text-slate-100">Camera {cam.index}</p>
                      {cam.active && <span className="text-[10px] font-extrabold text-cyan-300">IN USE</span>}
                    </div>
                    {cam.dark && <p className="text-[11px] text-amber-300">The picture is black.</p>}
                    {!cam.active && (
                      <button
                        type="button"
                        disabled={!cam.available || switchingTo !== null}
                        onClick={() => void handleUseBackendCamera(cam.index)}
                        className="w-full px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-[11px] uppercase tracking-wider disabled:opacity-40 transition-colors"
                      >
                        {switchingTo === cam.index ? 'Switching...' : 'Use this camera'}
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </details>
      </div>
    </div>
  );
};
