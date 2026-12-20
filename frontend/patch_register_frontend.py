"""
Registration patch for the SafeSite.AI frontend: sign-up for Users and Admins, with a profile photo.

What it changes:
  1. NEW pages/Register/Register.tsx: the sign-up page (photo, User/Admin, admin code, validation).
  2. App.tsx: adds the public /register route.
  3. Login.tsx: adds a "Create an account" link to the sign-up page.
  4. services/api.ts: adds register(), and fixes getCurrentUser() so a page refresh keeps you signed in.
  5. context/AuthContext.tsx: adds register(), which signs the new person in straight away.
  6. components/Sidebar/Sidebar.tsx: shows the profile photo and role, and "Sign Out (Mock)" becomes "Sign Out".
  7. types/index.ts: adds the photoUrl field and the USER role.

How to run (script saved in the frontend folder, next to package.json):
    python patch_register_frontend.py

Backups of every file it changes go into the step_register_backup folder.
If anything does not match your files, nothing is changed.
"""
import codecs
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
BACKUP_DIR = os.path.join(HERE, "step_register_backup")

TYPES = os.path.join("types", "index.ts")
API = os.path.join("services", "api.ts")
AUTH = os.path.join("context", "AuthContext.tsx")
APP = os.path.join("App.tsx")
LOGIN = os.path.join("pages", "Login", "Login.tsx")
SIDEBAR = os.path.join("components", "Sidebar", "Sidebar.tsx")
REGISTER = os.path.join("pages", "Register", "Register.tsx")

EDITS = {TYPES: [], API: [], AUTH: [], APP: [], LOGIN: [], SIDEBAR: []}


def edit(rel, name, old, new):
    EDITS[rel].append((name, old, new))


# ---- types/index.ts ---------------------------------------------------------------
edit(TYPES, "types: USER role",
     "export type UserRole = 'ADMIN' | 'SITE_SUPERVISOR' | 'WORKER';",
     "export type UserRole = 'ADMIN' | 'USER' | 'SITE_SUPERVISOR' | 'WORKER';")

edit(TYPES, "types: photoUrl",
     """  lastLoginAt?: string | null;
}""",
     """  lastLoginAt?: string | null;
  /** Profile photo address. Missing or null for accounts created without a photo. */
  photoUrl?: string | null;
}""")

# ---- services/api.ts --------------------------------------------------------------
edit(API, "api: register() and getCurrentUser fix",
     """export const getCurrentUser = async (): Promise<User> => {
  const res = await httpClient.get<{ user: User }>('/auth/me');
  return res.data.user;
};""",
     """export const getCurrentUser = async (): Promise<User> => {
  // The backend returns the user object itself; older versions wrapped it as { user }. Accept both.
  const res = await httpClient.get<User & { user?: User }>('/auth/me');
  return res.data.user ?? res.data;
};

export interface RegisterInput {
  name: string;
  email: string;
  password: string;
  role: 'USER' | 'ADMIN';
  adminCode?: string;
  photo: File;
}

export const register = async (input: RegisterInput): Promise<LoginResponse> => {
  const form = new FormData();
  form.append('name', input.name);
  form.append('email', input.email);
  form.append('password', input.password);
  form.append('role', input.role);
  if (input.adminCode) form.append('adminCode', input.adminCode);
  form.append('photo', input.photo);
  const res = await httpClient.post<LoginResponse>('/auth/register', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return res.data;
};""")

# ---- context/AuthContext.tsx ------------------------------------------------------
edit(AUTH, "auth: register in the context type",
     """  login: (email: string, pass: string) => Promise<User>;
  logout: () => void;
}""",
     """  login: (email: string, pass: string) => Promise<User>;
  register: (input: api.RegisterInput) => Promise<User>;
  logout: () => void;
}""")

edit(AUTH, "auth: register function",
     """  const logout = () => {""",
     """  const register = async (input: api.RegisterInput): Promise<User> => {
    setIsLoading(true);
    try {
      const response = await api.register(input);
      setUser(response.user);
      setToken(response.token);
      localStorage.setItem('safesite_auth_token', response.token);
      localStorage.setItem('safesite_auth_user', JSON.stringify(response.user));
      return response.user;
    } finally {
      setIsLoading(false);
    }
  };

  const logout = () => {""")

edit(AUTH, "auth: register in the provider value",
     """        login,
        logout,
""",
     """        login,
        register,
        logout,
""")

# ---- App.tsx ----------------------------------------------------------------------
edit(APP, "app: import Register",
     "import { Login } from './pages/Login/Login';",
     """import { Login } from './pages/Login/Login';
import { Register } from './pages/Register/Register';""")

edit(APP, "app: /register route",
     """<Route path="/login" element={<Login />} />""",
     """<Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />""")

# ---- pages/Login/Login.tsx --------------------------------------------------------
edit(LOGIN, "login: import Link",
     "import { useNavigate } from 'react-router-dom';",
     "import { Link, useNavigate } from 'react-router-dom';")

edit(LOGIN, "login: subtitle",
     "Sign in with the account created by your SafeSite.AI administrator.",
     "Sign in to your SafeSite.AI account.")

edit(LOGIN, "login: link to sign-up",
     """          </form>

        </div>""",
     """          </form>

          <p className="text-xs text-slate-400 text-center mt-5">
            New here?{' '}
            <Link to="/register" className="text-cyan-400 hover:text-cyan-300 font-semibold">
              Create an account
            </Link>
          </p>
        </div>""")

# ---- components/Sidebar/Sidebar.tsx -----------------------------------------------
edit(SIDEBAR, "sidebar: profile photo",
     """            <div className="w-8 h-8 rounded-full bg-cyan-500/20 border border-cyan-500/40 flex items-center justify-center font-bold text-cyan-400 text-xs shrink-0">
              {user?.name.slice(0, 2).toUpperCase() || 'SO'}
            </div>""",
     """            <div className="relative w-8 h-8 rounded-full overflow-hidden bg-cyan-500/20 border border-cyan-500/40 flex items-center justify-center font-bold text-cyan-400 text-xs shrink-0">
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
            </div>""")

edit(SIDEBAR, "sidebar: role under the email",
     """<p className="text-[10px] text-slate-400 truncate">{user?.email || 'admin@safety.ai'}</p>""",
     """<p className="text-[10px] text-slate-400 truncate">{user?.email || 'admin@safety.ai'}</p>
              {user?.role && (
                <p className="text-[9px] font-bold uppercase tracking-wider text-cyan-400/80">{user.role}</p>
              )}""")

edit(SIDEBAR, "sidebar: Sign Out label",
     "Sign Out (Mock)",
     "Sign Out")

REGISTER_TSX = r"""import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { HardHat, Lock, Mail, User as UserIcon, KeyRound, Camera, AlertCircle, ArrowRight, Cpu } from 'lucide-react';

const MAX_PHOTO_BYTES = 3 * 1024 * 1024;
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const Register: React.FC = () => {
  const navigate = useNavigate();
  const { register } = useAuth();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [name, setName] = useState<string>('');
  const [email, setEmail] = useState<string>('');
  const [password, setPassword] = useState<string>('');
  const [confirmPassword, setConfirmPassword] = useState<string>('');
  const [role, setRole] = useState<'USER' | 'ADMIN'>('USER');
  const [adminCode, setAdminCode] = useState<string>('');
  const [photo, setPhoto] = useState<File | null>(null);
  const [photoPreview, setPhotoPreview] = useState<string | null>(null);
  const [error, setError] = useState<string>('');
  const [submitting, setSubmitting] = useState<boolean>(false);

  // Free the preview image when it is replaced or the page closes.
  useEffect(() => {
    return () => {
      if (photoPreview) URL.revokeObjectURL(photoPreview);
    };
  }, [photoPreview]);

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

    if (!name.trim()) {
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
      setError('Please add a profile photo.');
      return;
    }

    setSubmitting(true);
    try {
      await register({
        name: name.trim(),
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
            <p className="text-xs text-slate-400 mt-1">Register as a User or an Admin and add your profile photo.</p>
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
            {/* Profile photo */}
            <div className="flex items-center gap-4">
              <div className="w-20 h-20 rounded-full bg-slate-800 border-2 border-dashed border-slate-600 overflow-hidden flex items-center justify-center shrink-0">
                {photoPreview ? (
                  <img src={photoPreview} alt="Your profile preview" className="w-full h-full object-cover" />
                ) : (
                  <Camera className="w-7 h-7 text-slate-500" />
                )}
              </div>
              <div>
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition-colors"
                >
                  {photo ? 'Change photo' : 'Choose photo'}
                </button>
                <p className="text-[11px] text-slate-500 mt-1.5">JPG, PNG or WebP, up to 3 MB. Required.</p>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  onChange={handlePhotoChange}
                  className="hidden"
                  aria-label="Profile photo"
                />
              </div>
            </div>

            {/* Account type */}
            <div>
              <label className={labelClass}>Account Type</label>
              <div className="grid grid-cols-2 gap-2">
                {(['USER', 'ADMIN'] as const).map((option) => (
                  <button
                    key={option}
                    type="button"
                    aria-pressed={role === option}
                    onClick={() => setRole(option)}
                    className={`py-2.5 rounded-xl text-xs font-bold uppercase tracking-wider border transition-colors ${
                      role === option
                        ? 'bg-cyan-500/20 text-cyan-300 border-cyan-500/50'
                        : 'bg-slate-800/80 text-slate-400 border-slate-700/80 hover:bg-slate-800'
                    }`}
                  >
                    {option === 'USER' ? 'User' : 'Admin'}
                  </button>
                ))}
              </div>
            </div>

            {role === 'ADMIN' && (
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
            )}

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

            <button
              type="submit"
              disabled={submitting}
              className="w-full mt-2 py-3 px-4 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold text-xs uppercase tracking-wider flex items-center justify-center gap-2 shadow-lg shadow-cyan-500/25 transition-all duration-200 disabled:opacity-50"
            >
              {submitting ? (
                <span>Creating account...</span>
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
"""


def read_file(rel):
    path = os.path.join(SRC, rel)
    if not os.path.exists(path):
        sys.exit("Could not find src\\%s. Save this script in the frontend folder "
                 "(next to package.json) and run it again." % rel)
    raw = open(path, "rb").read()
    encoding = "utf-8-sig" if raw.startswith(codecs.BOM_UTF8) else "utf-8"
    try:
        text = raw.decode(encoding)
    except UnicodeDecodeError:
        sys.exit("src\\%s is not saved as UTF-8. No changes were made." % rel)
    crlf = "\r\n" in text
    return path, text.replace("\r\n", "\n"), encoding, crlf


def main():
    register_path = os.path.join(SRC, REGISTER)
    files = {rel: read_file(rel) for rel in EDITS}

    if os.path.exists(register_path) or "register: (input: api.RegisterInput)" in files[AUTH][1]:
        print("The frontend already has this patch. Nothing to do.")
        return

    texts = {rel: info[1] for rel, info in files.items()}
    problems = []
    for rel, edits in EDITS.items():
        for name, old, new in edits:
            found = texts[rel].count(old)
            if found != 1:
                problems.append("  - %s: expected 1 match, found %d" % (name, found))
    if problems:
        print("No changes were made. These edits did not match your files:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    notes = []
    for rel, edits in EDITS.items():
        for name, old, new in edits:
            texts[rel] = texts[rel].replace(old, new)
            notes.append(name)

    os.makedirs(BACKUP_DIR, exist_ok=True)
    for rel, (path, original, encoding, crlf) in files.items():
        shutil.copy2(path, os.path.join(BACKUP_DIR, os.path.basename(path)))
        out = texts[rel].replace("\n", "\r\n") if crlf else texts[rel]
        with open(path, "wb") as f:
            f.write(out.encode(encoding))

    os.makedirs(os.path.dirname(register_path), exist_ok=True)
    with open(register_path, "wb") as f:
        f.write(REGISTER_TSX.lstrip("\n").encode("utf-8"))
    notes.append("NEW pages/Register/Register.tsx")

    for line in notes:
        print("  applied: " + line)
    print("")
    print("Done. Backups are in the step_register_backup folder.")
    print("The running frontend reloads by itself; refresh the browser page.")


if __name__ == "__main__":
    main()
