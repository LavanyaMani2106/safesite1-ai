import React, { useEffect, useState } from 'react';
import { Navbar } from '../../components/Navbar/Navbar';
import { useAuth } from '../../context/AuthContext';
import { roleLabel } from '../../utils/roles';
import * as api from '../../services/api';
import { Camera, Hash, Lock, Mail, ShieldCheck, User as UserIcon } from 'lucide-react';

const MAX_PHOTO_BYTES = 3 * 1024 * 1024;
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const inputClass =
  'w-full pl-10 pr-4 py-2.5 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700/80 focus:outline-none focus:border-cyan-500 transition-colors';
const labelClass = 'block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5';

export const Profile: React.FC = () => {
  const { user, updateUser } = useAuth();

  const [name, setName] = useState<string>(user?.name || '');
  const [email, setEmail] = useState<string>(user?.email || '');
  const [currentPassword, setCurrentPassword] = useState<string>('');
  const [newPassword, setNewPassword] = useState<string>('');
  const [confirmPassword, setConfirmPassword] = useState<string>('');
  const [photo, setPhoto] = useState<File | null>(null);
  const [photoPreview, setPhotoPreview] = useState<string | null>(null);
  const [error, setError] = useState<string>('');
  const [success, setSuccess] = useState<string>('');
  const [saving, setSaving] = useState<boolean>(false);

  // Free the preview image when it is replaced or the page closes.
  useEffect(() => {
    return () => {
      if (photoPreview) URL.revokeObjectURL(photoPreview);
    };
  }, [photoPreview]);

  if (!user) return null;

  const handlePhotoChange = (e: React.ChangeEvent<HTMLInputElement>) => {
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
    setSuccess('');

    const cleanEmail = email.trim();
    const emailChanged = cleanEmail.toLowerCase() !== user.email.toLowerCase();

    if (!name.trim()) {
      setError('Name cannot be empty.');
      return;
    }
    if (!EMAIL_PATTERN.test(cleanEmail)) {
      setError('Enter a valid email address.');
      return;
    }
    if (newPassword && newPassword.length < 6) {
      setError('The new password must be at least 6 characters.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('The two new passwords do not match.');
      return;
    }
    if ((emailChanged || newPassword) && !currentPassword) {
      setError('Enter your current password to change your email or password.');
      return;
    }

    setSaving(true);
    try {
      const updated = await api.updateProfile({
        name: name.trim(),
        email: cleanEmail,
        currentPassword: currentPassword || undefined,
        newPassword: newPassword || undefined,
        photo,
      });
      updateUser(updated);
      setName(updated.name);
      setEmail(updated.email);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setPhoto(null);
      setPhotoPreview(null);
      setSuccess('Your profile was updated.');
    } catch (err: any) {
      setError(err.response?.data?.error || err.message || 'Could not update your profile.');
    } finally {
      setSaving(false);
    }
  };

  const shownPhoto = photoPreview || user.photoUrl || null;
  const workerId = (user as any).workerId as string | null | undefined;

  return (
    <div className="min-h-screen bg-[#0F172A] pb-12">
      <Navbar title="My Profile" subtitle="Change your name, email, password and photo" />

      <div className="p-8 max-w-3xl mx-auto">
        <form onSubmit={handleSubmit} className="p-6 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-6">
          {error && (
            <div role="alert" className="p-3.5 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-300 text-xs">
              {error}
            </div>
          )}
          {success && (
            <div className="p-3.5 rounded-xl bg-emerald-950/40 border border-emerald-800/60 text-emerald-300 text-xs">
              {success}
            </div>
          )}

          {/* Photo and read-only facts */}
          <div className="flex items-center gap-5">
            <div className="w-24 h-24 rounded-full bg-slate-800 border-2 border-slate-700 overflow-hidden flex items-center justify-center shrink-0">
              {shownPhoto ? (
                <img src={shownPhoto} alt="Your profile" className="w-full h-full object-cover" />
              ) : (
                <span className="text-2xl font-bold text-cyan-400">{user.name.slice(0, 2).toUpperCase()}</span>
              )}
            </div>
            <div className="space-y-2">
              <label
                htmlFor="profile-photo"
                className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 cursor-pointer transition-colors"
              >
                <Camera className="w-3.5 h-3.5" />
                {photo ? 'Choose a different photo' : 'Change photo'}
              </label>
              <input
                id="profile-photo"
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={handlePhotoChange}
                className="hidden"
              />
              <p className="text-[11px] text-slate-500">JPG, PNG or WebP, up to 3 MB.</p>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold border bg-cyan-500/20 text-cyan-300 border-cyan-500/40 flex items-center gap-1">
                  <ShieldCheck className="w-3 h-3" />
                  {roleLabel(user)}
                </span>
                {workerId && (
                  <span className="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold border bg-slate-800 text-slate-300 border-slate-700 flex items-center gap-1">
                    <Hash className="w-3 h-3" />
                    {workerId}
                  </span>
                )}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className={labelClass} htmlFor="profile-name">
                Full Name
              </label>
              <div className="relative">
                <UserIcon className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input id="profile-name" type="text" value={name} onChange={(e) => setName(e.target.value)} className={inputClass} />
              </div>
            </div>
            <div>
              <label className={labelClass} htmlFor="profile-email">
                Email Address
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input id="profile-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} className={inputClass} />
              </div>
            </div>
          </div>

          <div className="pt-2 border-t border-slate-800 space-y-4">
            <div>
              <h2 className="text-sm font-bold text-slate-100">Change password</h2>
              <p className="text-[11px] text-slate-500 mt-1">
                Leave the new password empty to keep the current one. Your current password is needed to change your email or
                password.
              </p>
            </div>
            <div>
              <label className={labelClass} htmlFor="profile-current">
                Current Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  id="profile-current"
                  type="password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  autoComplete="current-password"
                  className={inputClass}
                />
              </div>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className={labelClass} htmlFor="profile-new">
                  New Password
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    id="profile-new"
                    type="password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="At least 6 characters"
                    autoComplete="new-password"
                    className={inputClass}
                  />
                </div>
              </div>
              <div>
                <label className={labelClass} htmlFor="profile-confirm">
                  Confirm New Password
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    id="profile-confirm"
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    autoComplete="new-password"
                    className={inputClass}
                  />
                </div>
              </div>
            </div>
          </div>

          <button
            type="submit"
            disabled={saving}
            className="px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold text-xs uppercase tracking-wider shadow-lg shadow-cyan-500/25 transition-all duration-200 disabled:opacity-50"
          >
            {saving ? 'Saving...' : 'Save changes'}
          </button>
        </form>
      </div>
    </div>
  );
};
