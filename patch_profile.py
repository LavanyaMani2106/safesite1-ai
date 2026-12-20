"""
My Profile for SafeSite.AI.

Adds a "My Profile" button to the sidebar (above Sign Out) and a /profile page where ANY signed-in person
(Admin or Worker) can change:
  - their name and profile photo
  - their email and password (the current password must be entered for these two)
The sidebar picture and name update straight away.

  Backend:  PUT /api/v1/auth/profile
  Frontend: pages/Profile/Profile.tsx, a Profile route, a sidebar button, AuthContext.updateUser

Notes: a worker's enrolled FACE photo (used for registration checks) is separate from their profile photo,
and changing the profile photo does not change it. Changing a worker's name here does not rename them on
the Workers page.

Run it from anywhere (restart the backend afterwards):
    py patch_profile.py

The folders default to your usual ones. To override: set SAFESITE_BACKEND / SAFESITE_FRONTEND.
Backups: app.py.before_profile.bak and the step_profile_backup folder (frontend).
If anything does not match, nothing is changed.
"""
import json
import os
import shutil
import sys

BACKEND_DIR = os.environ.get("SAFESITE_BACKEND", r"C:\Users\Lenovo\safesite-ai")
FRONTEND_DIR = os.environ.get("SAFESITE_FRONTEND", r"C:\Users\Lenovo\Construction_Safety-\frontend")
SRC = os.path.join(FRONTEND_DIR, "src")
APP_PATH = os.path.join(BACKEND_DIR, "app.py")
FRONT_PATHS = {
    "api": os.path.join(SRC, "services", "api.ts"),
    "types": os.path.join(SRC, "types", "index.ts"),
    "app": os.path.join(SRC, "App.tsx"),
    "sidebar": os.path.join(SRC, "components", "Sidebar", "Sidebar.tsx"),
    "auth": os.path.join(SRC, "context", "AuthContext.tsx"),
}
BACKUP_FRONT = os.path.join(FRONTEND_DIR, "step_profile_backup")

DATA = json.loads(r'''{"backend_edits": [["backend: profile update route", "@app.route(\"/profiles/<filename>\")", "@app.route(\"/api/v1/auth/profile\", methods=[\"PUT\"])\n@require_role()\ndef update_profile():\n    \"\"\"Lets any signed-in person change their own name, email, password and profile photo.\"\"\"\n    form = request.form\n    name = _clean(form.get(\"name\"))\n    email = _clean(form.get(\"email\"), 120).lower()\n    current_password = str(form.get(\"currentPassword\") or \"\")\n    new_password = str(form.get(\"newPassword\") or \"\")\n    photo = request.files.get(\"photo\")\n    user_id = g.user[\"id\"]\n\n    if not name:\n        return jsonify({\"error\": \"Name cannot be empty.\"}), 400\n    if not email or \"@\" not in email or \".\" not in email.split(\"@\")[-1]:\n        return jsonify({\"error\": \"Enter a valid email address.\"}), 400\n    if new_password and len(new_password) < 6:\n        return jsonify({\"error\": \"The new password must be at least 6 characters.\"}), 400\n\n    new_photo_file = None\n    conn = sqlite3.connect(DB_PATH)\n    try:\n        row = conn.execute(\"SELECT email, password_hash, photo_file FROM users WHERE id = ?\", (user_id,)).fetchone()\n        if row is None:\n            return jsonify({\"error\": \"Account not found.\"}), 404\n        old_photo_file = row[2]\n        email_changed = email != str(row[0]).lower()\n        if (email_changed or new_password) and not check_password_hash(row[1], current_password):\n            return jsonify({\"error\": \"Enter your current password correctly to change your email or password.\"}), 403\n        if email_changed and conn.execute(\"SELECT 1 FROM users WHERE lower(email) = ? AND id != ?\",\n                                          (email, user_id)).fetchone():\n            return jsonify({\"error\": \"Another account already uses this email.\"}), 409\n\n        new_photo_file = old_photo_file\n        if photo is not None and photo.filename:\n            image, problem = _read_upload_image(photo)\n            if problem:\n                return jsonify({\"error\": problem[0]}), problem[1]\n            written = _write_profile_jpeg(image)\n            if written is None:\n                return jsonify({\"error\": \"Could not save the photo. Please try again.\"}), 500\n            new_photo_file = written\n\n        password_hash = generate_password_hash(new_password) if new_password else row[1]\n        try:\n            conn.execute(\"UPDATE users SET name = ?, email = ?, password_hash = ?, photo_file = ? WHERE id = ?\",\n                         (name, email, password_hash, new_photo_file, user_id))\n            conn.commit()\n        except sqlite3.IntegrityError:  # someone took this email at the same moment\n            if new_photo_file != old_photo_file:\n                _remove_profile_file(new_photo_file)\n            return jsonify({\"error\": \"Another account already uses this email.\"}), 409\n    finally:\n        conn.close()\n\n    if new_photo_file != old_photo_file:\n        _remove_profile_file(old_photo_file)\n    return jsonify(_user_dict((user_id, email, name, g.user[\"role\"], g.user[\"workerId\"]), new_photo_file))\n\n\n@app.route(\"/profiles/<filename>\")"]], "backend_blocks": [], "frontend_edits": {"types": [["types: workerId", "  photoUrl?: string | null;\n", "  photoUrl?: string | null;\n  /** The roster worker this account belongs to, if any. */\n  workerId?: string | null;\n"]], "api": [["api: updateProfile", "// ==========================================\n// 5. VIOLATIONS SERVICE", "export const updateProfile = async (input: {\n  name: string;\n  email: string;\n  currentPassword?: string;\n  newPassword?: string;\n  photo?: File | null;\n}): Promise<User> => {\n  const form = new FormData();\n  form.append('name', input.name);\n  form.append('email', input.email);\n  if (input.currentPassword) form.append('currentPassword', input.currentPassword);\n  if (input.newPassword) form.append('newPassword', input.newPassword);\n  if (input.photo) form.append('photo', input.photo);\n  const res = await httpClient.put<User>('/auth/profile', form, {\n    headers: { 'Content-Type': 'multipart/form-data' },\n  });\n  return res.data;\n};\n\n// ==========================================\n// 5. VIOLATIONS SERVICE"]], "auth": [["auth: updateUser in the context type", "  logout: () => void;\n}", "  updateUser: (user: User) => void;\n  logout: () => void;\n}"], ["auth: updateUser function", "  const logout = () => {", "  const updateUser = (next: User) => {\n    setUser(next);\n    localStorage.setItem('safesite_auth_user', JSON.stringify(next));\n  };\n\n  const logout = () => {"], ["auth: updateUser in the provider value", "        logout,\n", "        updateUser,\n        logout,\n"]], "app": [["app: import Profile", "import { Reports } from './pages/Reports/Reports';", "import { Reports } from './pages/Reports/Reports';\nimport { Profile } from './pages/Profile/Profile';"], ["app: /profile route", "<Route path=\"/reports\" element={<Reports />} />", "<Route path=\"/reports\" element={<Reports />} />\n            <Route path=\"/profile\" element={<Profile />} />"]], "sidebar": [["sidebar: icon import", "  LogOut,\n  HardHat", "  LogOut,\n  UserCog,\n  HardHat"], ["sidebar: My Profile button", "        <button\n          onClick={logout}", "        <NavLink\n          to=\"/profile\"\n          className={({ isActive }) =>\n            `w-full flex items-center justify-center gap-2 px-3 py-2 mb-2 text-xs font-semibold rounded-xl border transition-colors ${\n              isActive\n                ? 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40'\n                : 'text-slate-300 hover:text-white bg-slate-800/60 hover:bg-slate-800 border-slate-700/60'\n            }`\n          }\n        >\n          <UserCog className=\"w-3.5 h-3.5\" />\n          My Profile\n        </NavLink>\n\n        <button\n          onClick={logout}"]]}, "frontend_blocks": {}, "files": {"pages/Profile/Profile.tsx": "import React, { useEffect, useState } from 'react';\nimport { Navbar } from '../../components/Navbar/Navbar';\nimport { useAuth } from '../../context/AuthContext';\nimport * as api from '../../services/api';\nimport { Camera, Hash, Lock, Mail, ShieldCheck, User as UserIcon } from 'lucide-react';\n\nconst MAX_PHOTO_BYTES = 3 * 1024 * 1024;\nconst EMAIL_PATTERN = /^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/;\n\nconst inputClass =\n  'w-full pl-10 pr-4 py-2.5 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700/80 focus:outline-none focus:border-cyan-500 transition-colors';\nconst labelClass = 'block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5';\n\nexport const Profile: React.FC = () => {\n  const { user, updateUser } = useAuth();\n\n  const [name, setName] = useState<string>(user?.name || '');\n  const [email, setEmail] = useState<string>(user?.email || '');\n  const [currentPassword, setCurrentPassword] = useState<string>('');\n  const [newPassword, setNewPassword] = useState<string>('');\n  const [confirmPassword, setConfirmPassword] = useState<string>('');\n  const [photo, setPhoto] = useState<File | null>(null);\n  const [photoPreview, setPhotoPreview] = useState<string | null>(null);\n  const [error, setError] = useState<string>('');\n  const [success, setSuccess] = useState<string>('');\n  const [saving, setSaving] = useState<boolean>(false);\n\n  // Free the preview image when it is replaced or the page closes.\n  useEffect(() => {\n    return () => {\n      if (photoPreview) URL.revokeObjectURL(photoPreview);\n    };\n  }, [photoPreview]);\n\n  if (!user) return null;\n\n  const handlePhotoChange = (e: React.ChangeEvent<HTMLInputElement>) => {\n    const file = e.target.files?.[0];\n    if (!file) return;\n    if (!file.type.startsWith('image/')) {\n      setError('Please choose an image file (JPG, PNG or WebP).');\n      e.target.value = '';\n      return;\n    }\n    if (file.size > MAX_PHOTO_BYTES) {\n      setError('The photo must be 3 MB or smaller.');\n      e.target.value = '';\n      return;\n    }\n    setError('');\n    setPhoto(file);\n    setPhotoPreview(URL.createObjectURL(file));\n  };\n\n  const handleSubmit = async (e: React.FormEvent) => {\n    e.preventDefault();\n    setError('');\n    setSuccess('');\n\n    const cleanEmail = email.trim();\n    const emailChanged = cleanEmail.toLowerCase() !== user.email.toLowerCase();\n\n    if (!name.trim()) {\n      setError('Name cannot be empty.');\n      return;\n    }\n    if (!EMAIL_PATTERN.test(cleanEmail)) {\n      setError('Enter a valid email address.');\n      return;\n    }\n    if (newPassword && newPassword.length < 6) {\n      setError('The new password must be at least 6 characters.');\n      return;\n    }\n    if (newPassword !== confirmPassword) {\n      setError('The two new passwords do not match.');\n      return;\n    }\n    if ((emailChanged || newPassword) && !currentPassword) {\n      setError('Enter your current password to change your email or password.');\n      return;\n    }\n\n    setSaving(true);\n    try {\n      const updated = await api.updateProfile({\n        name: name.trim(),\n        email: cleanEmail,\n        currentPassword: currentPassword || undefined,\n        newPassword: newPassword || undefined,\n        photo,\n      });\n      updateUser(updated);\n      setName(updated.name);\n      setEmail(updated.email);\n      setCurrentPassword('');\n      setNewPassword('');\n      setConfirmPassword('');\n      setPhoto(null);\n      setPhotoPreview(null);\n      setSuccess('Your profile was updated.');\n    } catch (err: any) {\n      setError(err.response?.data?.error || err.message || 'Could not update your profile.');\n    } finally {\n      setSaving(false);\n    }\n  };\n\n  const shownPhoto = photoPreview || user.photoUrl || null;\n  const workerId = (user as any).workerId as string | null | undefined;\n\n  return (\n    <div className=\"min-h-screen bg-[#0F172A] pb-12\">\n      <Navbar title=\"My Profile\" subtitle=\"Change your name, email, password and photo\" />\n\n      <div className=\"p-8 max-w-3xl mx-auto\">\n        <form onSubmit={handleSubmit} className=\"p-6 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-6\">\n          {error && (\n            <div role=\"alert\" className=\"p-3.5 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-300 text-xs\">\n              {error}\n            </div>\n          )}\n          {success && (\n            <div className=\"p-3.5 rounded-xl bg-emerald-950/40 border border-emerald-800/60 text-emerald-300 text-xs\">\n              {success}\n            </div>\n          )}\n\n          {/* Photo and read-only facts */}\n          <div className=\"flex items-center gap-5\">\n            <div className=\"w-24 h-24 rounded-full bg-slate-800 border-2 border-slate-700 overflow-hidden flex items-center justify-center shrink-0\">\n              {shownPhoto ? (\n                <img src={shownPhoto} alt=\"Your profile\" className=\"w-full h-full object-cover\" />\n              ) : (\n                <span className=\"text-2xl font-bold text-cyan-400\">{user.name.slice(0, 2).toUpperCase()}</span>\n              )}\n            </div>\n            <div className=\"space-y-2\">\n              <label\n                htmlFor=\"profile-photo\"\n                className=\"inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 cursor-pointer transition-colors\"\n              >\n                <Camera className=\"w-3.5 h-3.5\" />\n                {photo ? 'Choose a different photo' : 'Change photo'}\n              </label>\n              <input\n                id=\"profile-photo\"\n                type=\"file\"\n                accept=\"image/png,image/jpeg,image/webp\"\n                onChange={handlePhotoChange}\n                className=\"hidden\"\n              />\n              <p className=\"text-[11px] text-slate-500\">JPG, PNG or WebP, up to 3 MB.</p>\n              <div className=\"flex items-center gap-2 flex-wrap\">\n                <span className=\"px-2.5 py-0.5 rounded-full text-[10px] font-extrabold border bg-cyan-500/20 text-cyan-300 border-cyan-500/40 flex items-center gap-1\">\n                  <ShieldCheck className=\"w-3 h-3\" />\n                  {user.role}\n                </span>\n                {workerId && (\n                  <span className=\"px-2.5 py-0.5 rounded-full text-[10px] font-extrabold border bg-slate-800 text-slate-300 border-slate-700 flex items-center gap-1\">\n                    <Hash className=\"w-3 h-3\" />\n                    {workerId}\n                  </span>\n                )}\n              </div>\n            </div>\n          </div>\n\n          <div className=\"grid grid-cols-1 md:grid-cols-2 gap-4\">\n            <div>\n              <label className={labelClass} htmlFor=\"profile-name\">\n                Full Name\n              </label>\n              <div className=\"relative\">\n                <UserIcon className=\"w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2\" />\n                <input id=\"profile-name\" type=\"text\" value={name} onChange={(e) => setName(e.target.value)} className={inputClass} />\n              </div>\n            </div>\n            <div>\n              <label className={labelClass} htmlFor=\"profile-email\">\n                Email Address\n              </label>\n              <div className=\"relative\">\n                <Mail className=\"w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2\" />\n                <input id=\"profile-email\" type=\"email\" value={email} onChange={(e) => setEmail(e.target.value)} className={inputClass} />\n              </div>\n            </div>\n          </div>\n\n          <div className=\"pt-2 border-t border-slate-800 space-y-4\">\n            <div>\n              <h2 className=\"text-sm font-bold text-slate-100\">Change password</h2>\n              <p className=\"text-[11px] text-slate-500 mt-1\">\n                Leave the new password empty to keep the current one. Your current password is needed to change your email or\n                password.\n              </p>\n            </div>\n            <div>\n              <label className={labelClass} htmlFor=\"profile-current\">\n                Current Password\n              </label>\n              <div className=\"relative\">\n                <Lock className=\"w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2\" />\n                <input\n                  id=\"profile-current\"\n                  type=\"password\"\n                  value={currentPassword}\n                  onChange={(e) => setCurrentPassword(e.target.value)}\n                  autoComplete=\"current-password\"\n                  className={inputClass}\n                />\n              </div>\n            </div>\n            <div className=\"grid grid-cols-1 md:grid-cols-2 gap-4\">\n              <div>\n                <label className={labelClass} htmlFor=\"profile-new\">\n                  New Password\n                </label>\n                <div className=\"relative\">\n                  <Lock className=\"w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2\" />\n                  <input\n                    id=\"profile-new\"\n                    type=\"password\"\n                    value={newPassword}\n                    onChange={(e) => setNewPassword(e.target.value)}\n                    placeholder=\"At least 6 characters\"\n                    autoComplete=\"new-password\"\n                    className={inputClass}\n                  />\n                </div>\n              </div>\n              <div>\n                <label className={labelClass} htmlFor=\"profile-confirm\">\n                  Confirm New Password\n                </label>\n                <div className=\"relative\">\n                  <Lock className=\"w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2\" />\n                  <input\n                    id=\"profile-confirm\"\n                    type=\"password\"\n                    value={confirmPassword}\n                    onChange={(e) => setConfirmPassword(e.target.value)}\n                    autoComplete=\"new-password\"\n                    className={inputClass}\n                  />\n                </div>\n              </div>\n            </div>\n          </div>\n\n          <button\n            type=\"submit\"\n            disabled={saving}\n            className=\"px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold text-xs uppercase tracking-wider shadow-lg shadow-cyan-500/25 transition-all duration-200 disabled:opacity-50\"\n          >\n            {saving ? 'Saving...' : 'Save changes'}\n          </button>\n        </form>\n      </div>\n    </div>\n  );\n};\n"}}''')




def read_file(path):
    if not os.path.exists(path):
        sys.exit("Could not find %s. Set SAFESITE_BACKEND / SAFESITE_FRONTEND if your folders differ." % path)
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        text = raw.decode("utf-8-sig" if bom else "utf-8")
    except UnicodeDecodeError:
        sys.exit("%s is not saved as UTF-8. No changes were made." % path)
    return text.replace("\r\n", "\n"), ("utf-8-sig" if bom else "utf-8"), "\r\n" in text


def check_and_apply(label, text, edits, blocks, problems):
    """Checks every edit matches exactly once; returns the new text (or the old one if there are problems)."""
    start_len = len(problems)
    for name, old, new in edits:
        if text.count(old) != 1:
            problems.append("  - %s: expected 1 match, found %d" % (name, text.count(old)))
    for name, start, end, new in blocks:
        if text.count(start) != 1 or text.count(end) != 1 or text.find(end) < text.find(start):
            problems.append("  - %s: start/end not found exactly once" % name)
    if len(problems) > start_len:
        return text, []
    applied = []
    for name, old, new in edits:
        text = text.replace(old, new)
        applied.append(name)
    for name, start, end, new in blocks:
        i, j = text.find(start), text.find(end)
        text = text[:i] + new + text[j:]
        applied.append(name)
    return text, applied


def main():
    app_text, app_enc, app_crlf = read_file(APP_PATH)
    front = {key: read_file(path) for key, path in FRONT_PATHS.items()}

    if "def update_profile" in app_text:
        print("Already patched. Nothing to do.")
        return
    if "def _write_profile_jpeg" not in app_text or "register: (input: api.RegisterInput)" not in front["auth"][0]:
        sys.exit("The registration and face patches are not applied yet. Run those first.")

    problems = []
    applied = []
    new_app, done = check_and_apply("app.py", app_text,
                                    [tuple(e) for e in DATA["backend_edits"]],
                                    [tuple(b) for b in DATA["backend_blocks"]], problems)
    applied += done
    new_front = {}
    for key, (text, enc, crlf) in front.items():
        edits = [tuple(e) for e in DATA.get("frontend_edits", {}).get(key, [])]
        blocks = [tuple(b) for b in DATA.get("frontend_blocks", {}).get(key, [])]
        new_front[key], done = check_and_apply(key, text, edits, blocks, problems)
        applied += done
    if problems:
        print("No changes were made. These edits did not match your files:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    try:
        compile(new_app, "app.py", "exec")
    except SyntaxError as err:
        sys.exit("The patched app.py would not be valid Python (%s). No changes were made." % err)

    shutil.copy2(APP_PATH, os.path.join(BACKEND_DIR, "app.py.before_profile.bak"))
    with open(APP_PATH, "wb") as f:
        f.write((new_app.replace("\n", "\r\n") if app_crlf else new_app).encode(app_enc))

    os.makedirs(BACKUP_FRONT, exist_ok=True)
    for key, path in FRONT_PATHS.items():
        text, enc, crlf = front[key]
        shutil.copy2(path, os.path.join(BACKUP_FRONT, os.path.basename(path)))
        out = new_front[key].replace("\n", "\r\n") if crlf else new_front[key]
        with open(path, "wb") as f:
            f.write(out.encode(enc))

    for rel, content in DATA["files"].items():
        target = os.path.join(SRC, *rel.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        existed = os.path.exists(target)
        if existed:
            shutil.copy2(target, os.path.join(BACKUP_FRONT, os.path.basename(target)))
        with open(target, "wb") as f:
            f.write(content.encode("utf-8"))
        applied.append(("REPLACED " if existed else "NEW ") + rel)

    for line in applied:
        print("  applied: " + line)
    print("")
    print("Done. Restart the backend (Ctrl+C, then py app.py) and refresh the browser.")
    print("Then click My Profile in the sidebar (above Sign Out).")


if __name__ == "__main__":
    main()
