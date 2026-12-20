import React, { useEffect } from 'react';
import { useAuth } from '../../context/AuthContext';
import * as api from '../../services/api';

export const SITE_CAMERA_STORAGE_KEY = 'safesite_site_camera_id';
export const CAMERA_CHANGED_EVENT = 'safesite-camera-changed';

const SEND_EVERY_MS = 250;
const SEND_WIDTH = 640;
const SYNC_EVERY_MS = 5000;

/**
 * Admin only. While the site camera is set to a browser camera (chosen by name on the Camera Setup page),
 * this sends that camera's pictures to the backend, which runs PPE detection and the face watcher on them.
 * It works only while the app is open in a browser tab and an Admin is signed in.
 */
export const BrowserCameraUplink: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';

  useEffect(() => {
    if (!isAdmin) return undefined;

    let cancelled = false;
    let stream: MediaStream | null = null;
    let streamDeviceId = '';
    let sendTimer: number | undefined;
    let sending = false;
    const video = document.createElement('video');
    video.muted = true;
    video.playsInline = true;
    const canvas = document.createElement('canvas');

    const stop = () => {
      if (sendTimer !== undefined) {
        window.clearInterval(sendTimer);
        sendTimer = undefined;
      }
      stream?.getTracks().forEach((track) => track.stop());
      stream = null;
      streamDeviceId = '';
      video.srcObject = null;
    };

    const sendFrame = () => {
      if (sending || !video.videoWidth) return;
      sending = true;
      const width = Math.min(SEND_WIDTH, video.videoWidth);
      canvas.width = width;
      canvas.height = Math.round((video.videoHeight * width) / video.videoWidth);
      canvas.getContext('2d')?.drawImage(video, 0, 0, canvas.width, canvas.height);
      canvas.toBlob(
        (blob) => {
          if (!blob) {
            sending = false;
            return;
          }
          api
            .sendCameraFrame(blob)
            .catch((err: any) => {
              // 409: the backend no longer expects pictures from the browser.
              if (err?.response?.status === 409) stop();
            })
            .finally(() => {
              sending = false;
            });
        },
        'image/jpeg',
        0.7
      );
    };

    const start = async (deviceId: string) => {
      const sizes = { width: { ideal: 1280 }, height: { ideal: 720 } };
      let next: MediaStream;
      try {
        next = await navigator.mediaDevices.getUserMedia({
          video: deviceId ? { deviceId: { exact: deviceId }, ...sizes } : sizes,
          audio: false,
        });
      } catch {
        return; // camera busy or missing; try again at the next sync
      }
      if (cancelled) {
        next.getTracks().forEach((track) => track.stop());
        return;
      }
      stream = next;
      streamDeviceId = deviceId;
      video.srcObject = next;
      try {
        await video.play();
      } catch {
        // playback starts as soon as the first frame arrives
      }
      sendTimer = window.setInterval(sendFrame, SEND_EVERY_MS);
    };

    const sync = async () => {
      try {
        const settings = await api.getCameraSettings();
        if (cancelled) return;
        const deviceId = localStorage.getItem(SITE_CAMERA_STORAGE_KEY) || '';
        if (settings.source !== 'browser' || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
          stop();
          return;
        }
        if (stream && streamDeviceId === deviceId) return;
        stop();
        await start(deviceId);
      } catch {
        // backend unreachable; try again at the next sync
      }
    };

    void sync();
    const poll = window.setInterval(() => void sync(), SYNC_EVERY_MS);
    const onChanged = () => void sync();
    window.addEventListener(CAMERA_CHANGED_EVENT, onChanged);

    return () => {
      cancelled = true;
      window.clearInterval(poll);
      window.removeEventListener(CAMERA_CHANGED_EVENT, onChanged);
      stop();
    };
  }, [isAdmin]);

  return null;
};
