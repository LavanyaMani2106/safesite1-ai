import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { HardHat, Lock, Mail, User as UserIcon, KeyRound, Camera, AlertCircle, ArrowRight, Cpu, Hash } from 'lucide-react';

const MAX_PHOTO_BYTES = 3 * 1024 * 1024;
const SAVED_CAMERA_KEY = 'safesite_camera_id';
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const Register: React.FC = () => {
  const navigate = useNavigate();
  const { register } = useAuth();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const [role, setRole] = useState<'USER' | 'ADMIN'>('USER');
  const [workerId, setWorkerId] = useState<string>('');
  const [name, setName] = useState<string>('');
  const [email, setEmail] = useState<string>('');
  const [password, setPassword] = useState<string>('');
  const [confirmPassword, setConfirmPassword] = useState<string>('');
  const [adminCode, setAdminCode] = useState<string>('');
  const [photo, setPhoto] = useState<File | null>(null);
  const [photoPreview, setPhotoPreview] = useState<string | null>(null);
  const [cameraOn, setCameraOn] = useState<boolean>(false);
  const [cameras, setCameras] = useState<MediaDeviceInfo[]>([]);
  const [cameraId, setCameraId] = useState<string>('');
  const [error, setError] = useState<string>('');
  const [submitting, setSubmitting] = useState<boolean>(false);

  // Free the preview image when it is replaced or the page closes.
  useEffect(() => {
    return () => {
      if (photoPreview) URL.revokeObjectURL(photoPreview);
    };
  }, [photoPreview]);

  // Switch the camera off when the page closes.
  useEffect(() => {
    return () => {
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    };
  }, []);

  // Attach the camera stream once the video element is on screen.
  useEffect(() => {
    if (cameraOn && videoRef.current && streamRef.current) {
      videoRef.current.srcObject = streamRef.current;
      void videoRef.current.play().catch(() => undefined);
    }
  }, [cameraOn]);

  const stopCamera = () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    setCameraOn(false);
  };

  const startCamera = async (preferredId?: string) => {
    setError('');
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setError('This browser cannot open the camera here. Use Chrome or Edge at http://localhost:3000.');
      return;
    }
    let wanted = preferredId ?? cameraId;
    if (!wanted) {
      try {
        wanted = localStorage.getItem(SAVED_CAMERA_KEY) || '';
      } catch {
        wanted = '';
      }
    }
    const sizes = { width: { ideal: 640 }, height: { ideal: 480 } };
    try {
      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: wanted ? { deviceId: { exact: wanted }, ...sizes } : { facingMode: 'user', ...sizes },
          audio: false,
        });
      } catch (firstError) {
        if (!wanted) throw firstError;
        // The remembered camera is gone (unplugged, or its app is closed): fall back to the default camera.
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user', ...sizes }, audio: false });
      }
      streamRef.current = stream;
      const activeId = stream.getVideoTracks()[0]?.getSettings().deviceId || '';
      setCameraId(activeId);
      try {
        if (activeId) localStorage.setItem(SAVED_CAMERA_KEY, activeId);
      } catch {
        // Remembering the camera is optional.
      }
      try {
        const devices = await navigator.mediaDevices.enumerateDevices();
        setCameras(devices.filter((device) => device.kind === 'videoinput'));
      } catch {
        // The camera list is optional.
      }
      setCameraOn(true);
    } catch {
      setError('Could not open the camera. Allow camera access for this site in the browser, then try again.');
    }
  };

  const switchCamera = async (id: string) => {
    stopCamera();
    clearPhoto();
    await startCamera(id);
  };

  const clearPhoto = () => {
    setPhoto(null);
    setPhotoPreview(null);
  };

  const capturePhoto = () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth) {
      setError('The camera is not ready yet. Wait a second and try again.');
      return;
    }
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext('2d');
    context?.drawImage(video, 0, 0);
    if (context) {
      const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
      let total = 0;
      let samples = 0;
      for (let i = 0; i < pixels.length; i += 4 * 97) {
        total += pixels[i] + pixels[i + 1] + pixels[i + 2];
        samples += 3;
      }
      if (samples > 0 && total / samples < 12) {
        setError('The camera picture is black. Choose a different camera from the list, or start the camera app (for example Iriun Webcam).');
        return;
      }
    }
    canvas.toBlob(
      (blob) => {
        if (!blob) {
          setError('Could not capture the photo. Please try again.');
          return;
        }
        const file = new File([blob], 'selfie.jpg', { type: 'image/jpeg' });
        setError('');
        setPhoto(file);
        setPhotoPreview(URL.createObjectURL(file));
        stopCamera();
      },
      'image/jpeg',
      0.92
    );
  };

  const retakePhoto = () => {
    clearPhoto();
    void startCamera();
  };

  const changeRole = (next: 'USER' | 'ADMIN') => {
    if (next === role) return;
    setRole(next);
    setError('');
    stopCamera();
    clearPhoto();
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.type.startsWith('image/')) {
      setError('Please choose an image file (JPG, PNG or WebP).');
      e.target.value = '';
      return;
    }
    if (file.size > MAX_PHOTO_BYTES) {
      setError('The photo must be 3 MB or smaller.');
      e.target.value = '';
      return;
    }
    setError('');
    setPhoto(file);
    setPhotoPreview(URL.createObjectURL(file));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');

    if (role === 'USER' && !workerId.trim()) {
      setError('Enter your Worker ID. An Admin must have registered you first.');
      return;
    }
    if (role === 'ADMIN' && !name.trim()) {
      setError('Please enter your full name.');
      return;
    }
    if (!EMAIL_PATTERN.test(email.trim())) {
      setError('Please enter a valid email address.');
      return;
    }
    if (password.length < 6) {
      setError('Password must be at least 6 characters.');
      return;
    }
    if (password !== confirmPassword) {
      setError('The two passwords do not match.');
      return;
    }
    if (role === 'ADMIN' && !adminCode.trim()) {
      setError('Enter the admin code to register as an Admin.');
      return;
    }
    if (!photo) {
      setError(role === 'USER' ? 'Take a live photo of your face first.' : 'Please add a profile photo.');
      return;
    }

    setSubmitting(true);
    try {
      await register({
        name: role === 'ADMIN' ? name.trim() : undefined,
        workerId: role === 'USER' ? workerId.trim().toUpperCase() : undefined,
        email: email.trim(),
        password,
        role,
        adminCode: role === 'ADMIN' ? adminCode.trim() : undefined,
        photo,
      });
      navigate('/dashboard');
    } catch (err: any) {
      setError(err.response?.data?.error || err.message || 'Registration failed. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  const inputClass =
    'w-full pl-10 pr-4 py-2.5 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700/80 focus:outline-none focus:border-cyan-500 transition-colors';
  const labelClass = 'block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5';
  const secondaryButton =
    'px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition-colors';

  return (
    <div className="min-h-screen bg-[#0F172A] flex items-center justify-center p-4 relative overflow-hidden">
      <div className="absolute top-1/4 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[600px] bg-cyan-600/10 rounded-full blur-[140px] pointer-events-none" />
      <div className="absolute bottom-10 right-10 w-96 h-96 bg-blue-600/10 rounded-full blur-[120px] pointer-events-none" />

      <div className="w-full max-w-md z-10 py-6">
        <div className="text-center mb-6">
          <div className="inline-flex p-3.5 bg-gradient-to-br from-cyan-500 to-blue-600 rounded-2xl shadow-xl shadow-cyan-500/20 text-white mb-4">
            <HardHat className="w-10 h-10" />
          </div>
          <h1 className="text-3xl font-extrabold text-slate-100 tracking-tight font-outfit">
            SafeSite<span className="text-cyan-400">.AI</span>
          </h1>
          <p className="text-xs text-slate-400 font-medium uppercase tracking-widest mt-1">
            Autonomous Construction Safety Auditor
          </p>
        </div>

        <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-8 shadow-2xl backdrop-blur-xl">
          <div className="mb-5">
            <h2 className="text-xl font-bold text-slate-100">Create Account</h2>
            <p className="text-xs text-slate-400 mt-1">
              {role === 'USER'
                ? 'Workers verify their face against the photo an Admin enrolled.'
                : 'Admins need the admin code and a profile photo.'}
            </p>
          </div>

          {error && (
            <div
              role="alert"
              className="mb-5 p-3.5 rounded-xl bg-rose-950/50 border border-rose-800/80 flex items-center gap-2.5 text-rose-300 text-xs"
            >
              <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {/* Account type */}
            <div>
              <label className={labelClass}>Account Type</label>
              <div className="grid grid-cols-2 gap-2">
                {(['USER', 'ADMIN'] as const).map((option) => (
                  <button
                    key={option}
                    type="button"
                    aria-pressed={role === option}
                    onClick={() => changeRole(option)}
                    className={`py-2.5 rounded-xl text-xs font-bold uppercase tracking-wider border transition-colors ${
                      role === option
                        ? 'bg-cyan-500/20 text-cyan-300 border-cyan-500/50'
                        : 'bg-slate-800/80 text-slate-400 border-slate-700/80 hover:bg-slate-800'
                    }`}
                  >
                    {option === 'USER' ? 'Worker' : 'Admin'}
                  </button>
                ))}
              </div>
            </div>

            {role === 'USER' ? (
              <div>
                <label className={labelClass} htmlFor="reg-worker-id">Worker ID</label>
                <div className="relative">
                  <Hash className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    id="reg-worker-id"
                    type="text"
                    value={workerId}
                    onChange={(e) => setWorkerId(e.target.value)}
                    placeholder="e.g. W006 (given by your Admin)"
                    className={inputClass}
                  />
                </div>
              </div>
            ) : (
              <>
                <div>
                  <label className={labelClass} htmlFor="reg-admin-code">Admin Code</label>
                  <div className="relative">
                    <KeyRound className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                    <input
                      id="reg-admin-code"
                      type="password"
                      value={adminCode}
                      onChange={(e) => setAdminCode(e.target.value)}
                      placeholder="Code given by the site owner"
                      className={inputClass}
                    />
                  </div>
                </div>
                <div>
                  <label className={labelClass} htmlFor="reg-name">Full Name</label>
                  <div className="relative">
                    <UserIcon className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                    <input
                      id="reg-name"
                      type="text"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="Your name"
                      className={inputClass}
                    />
                  </div>
                </div>
              </>
            )}

            <div>
              <label className={labelClass} htmlFor="reg-email">Email Address</label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  id="reg-email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className={inputClass}
                />
              </div>
            </div>

            <div>
              <label className={labelClass} htmlFor="reg-password">Password</label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  id="reg-password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="At least 6 characters"
                  className={inputClass}
                />
              </div>
            </div>

            <div>
              <label className={labelClass} htmlFor="reg-confirm">Confirm Password</label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  id="reg-confirm"
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Type the password again"
                  className={inputClass}
                />
              </div>
            </div>

            {role === 'USER' ? (
              /* Live face capture for workers */
              <div>
                <label className={labelClass}>Face Verification</label>
                <div className="rounded-2xl bg-slate-800/60 border border-slate-700/80 p-3">
                  <div className="w-full aspect-[4/3] rounded-xl bg-slate-900 border border-dashed border-slate-600 overflow-hidden flex items-center justify-center">
                    {photoPreview ? (
                      <img src={photoPreview} alt="Your captured face" className="w-full h-full object-cover" />
                    ) : cameraOn ? (
                      <video
                        ref={videoRef}
                        autoPlay
                        playsInline
                        muted
                        className="w-full h-full object-cover"
                        style={{ transform: 'scaleX(-1)' }}
                      />
                    ) : (
                      <Camera className="w-10 h-10 text-slate-600" />
                    )}
                  </div>
                  {cameras.length > 1 && (
                    <select
                      value={cameraId}
                      onChange={(e) => void switchCamera(e.target.value)}
                      aria-label="Camera"
                      className="mt-3 w-full px-3 py-2 text-xs bg-slate-800 text-slate-200 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500"
                    >
                      {cameras.map((cam, i) => (
                        <option key={cam.deviceId || i} value={cam.deviceId}>
                          {cam.label || 'Camera ' + (i + 1)}
                        </option>
                      ))}
                    </select>
                  )}
                  <div className="flex items-center gap-2 mt-3">
                    {photoPreview ? (
                      <button type="button" onClick={retakePhoto} className={secondaryButton}>
                        Retake photo
                      </button>
                    ) : cameraOn ? (
                      <>
                        <button
                          type="button"
                          onClick={capturePhoto}
                          className="px-3.5 py-2 rounded-xl bg-cyan-500/20 hover:bg-cyan-500/30 text-cyan-300 text-xs font-bold border border-cyan-500/50 transition-colors"
                        >
                          Capture photo
                        </button>
                        <button type="button" onClick={stopCamera} className={secondaryButton}>
                          Cancel
                        </button>
                      </>
                    ) : (
                      <button type="button" onClick={() => void startCamera()} className={secondaryButton}>
                        Open camera
                      </button>
                    )}
                  </div>
                  <p className="text-[11px] text-slate-500 mt-2">
                    Look straight at the camera in good light, with nobody else in view. Your face must match the photo
                    your Admin enrolled.
                  </p>
                </div>
              </div>
            ) : (
              /* Profile photo upload for admins */
              <div className="flex items-center gap-4">
                <div className="w-20 h-20 rounded-full bg-slate-800 border-2 border-dashed border-slate-600 overflow-hidden flex items-center justify-center shrink-0">
                  {photoPreview ? (
                    <img src={photoPreview} alt="Your profile preview" className="w-full h-full object-cover" />
                  ) : (
                    <Camera className="w-7 h-7 text-slate-500" />
                  )}
                </div>
                <div>
                  <button type="button" onClick={() => fileInputRef.current?.click()} className={secondaryButton}>
                    {photo ? 'Change photo' : 'Choose photo'}
                  </button>
                  <p className="text-[11px] text-slate-500 mt-1.5">JPG, PNG or WebP, up to 3 MB. Required.</p>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    onChange={handleFileChange}
                    className="hidden"
                    aria-label="Profile photo"
                  />
                </div>
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full mt-2 py-3 px-4 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold text-xs uppercase tracking-wider flex items-center justify-center gap-2 shadow-lg shadow-cyan-500/25 transition-all duration-200 disabled:opacity-50"
            >
              {submitting ? (
                <span>{role === 'USER' ? 'Verifying face...' : 'Creating account...'}</span>
              ) : (
                <>
                  <span>Create Account</span>
                  <ArrowRight className="w-4 h-4" />
                </>
              )}
            </button>
          </form>

          <p className="text-xs text-slate-400 text-center mt-5">
            Already have an account?{' '}
            <Link to="/login" className="text-cyan-400 hover:text-cyan-300 font-semibold">
              Sign in
            </Link>
          </p>
        </div>

        <p className="text-[11px] text-slate-500 text-center mt-6 flex items-center justify-center gap-1.5">
          <Cpu className="w-3.5 h-3.5" /> Role-secured construction site safety monitoring
        </p>
      </div>
    </div>
  );
};
