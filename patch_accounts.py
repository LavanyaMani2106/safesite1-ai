"""
Approval rule and Accounts page for SafeSite.AI (run after patch_profile.py).

  Rule: a worker account (role USER) can sign in ONLY while it is linked to a worker an Admin registered
        on the Workers page. Accounts created while sign-up was still open to anyone, and accounts whose
        worker was removed, are blocked: they cannot sign in and an open session ends on its next request.
        The person sees: "Your account has not been approved by an Admin..."
  Page: "Accounts" in the sidebar (Admins only) lists every account with CAN SIGN IN / BLOCKED, the linked
        worker, and a delete button. Delete a blocked account so the person can sign up again properly with
        their Worker ID and face.

Admin accounts are not affected.

Run it from anywhere (restart the backend afterwards):
    py patch_accounts.py

The folders default to your usual ones. To override: set SAFESITE_BACKEND / SAFESITE_FRONTEND.
Backups: app.py.before_accounts.bak and the step_accounts_backup folder (frontend).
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
    "app": os.path.join(SRC, "App.tsx"),
    "sidebar": os.path.join(SRC, "components", "Sidebar", "Sidebar.tsx"),
}
BACKUP_FRONT = os.path.join(FRONTEND_DIR, "step_accounts_backup")

DATA = json.loads(r'''{"backend_edits": [["backend: workers need an admin-registered worker to sign in (helper)", "def current_user():", "ACCOUNT_NOT_APPROVED = (\"Your account has not been approved by an Admin. Ask an Admin to register you as a worker \"\n                        \"and enroll your face, then sign up with your Worker ID.\")\n\n\ndef _account_blocked_reason(role, worker_id):\n    \"\"\"Worker accounts (role USER) may only sign in while linked to a worker an Admin registered.\"\"\"\n    if role != \"USER\":\n        return None\n    if not worker_id:\n        return ACCOUNT_NOT_APPROVED\n    conn = sqlite3.connect(DB_PATH)\n    try:\n        exists = conn.execute(\"SELECT 1 FROM workers WHERE worker_id = ?\", (worker_id,)).fetchone()\n    finally:\n        conn.close()\n    return None if exists else ACCOUNT_NOT_APPROVED\n\n\ndef current_user():"], ["backend: unapproved accounts lose their session", "    return _user_dict(row, row[5]) if row else None", "    if row and _account_blocked_reason(row[3], row[4]):\n        return None\n    return _user_dict(row, row[5]) if row else None"], ["backend: unapproved accounts cannot sign in", "    if row is None or not check_password_hash(row[5], password):\n        return jsonify({\"error\": \"Incorrect email or password.\"}), 401\n", "    if row is None or not check_password_hash(row[5], password):\n        return jsonify({\"error\": \"Incorrect email or password.\"}), 401\n    blocked = _account_blocked_reason(row[3], row[4])\n    if blocked:\n        return jsonify({\"error\": blocked}), 403\n"], ["backend: accounts list for admins", "@app.route(\"/profiles/<filename>\")", "@app.route(\"/api/v1/admin/accounts\", methods=[\"GET\"])\n@require_role(\"ADMIN\")\ndef admin_list_accounts():\n    conn = sqlite3.connect(DB_PATH)\n    rows = conn.execute(\"SELECT u.id, u.email, u.name, u.role, u.worker_id, u.photo_file, w.name \"\n                        \"FROM users u LEFT JOIN workers w ON w.worker_id = u.worker_id ORDER BY u.id\").fetchall()\n    conn.close()\n    accounts = []\n    for user_id, email, name, role, worker_id, photo_file, worker_name in rows:\n        reason = None\n        if role == \"USER\" and not (worker_id and worker_name):\n            reason = \"Not linked to a worker an Admin registered, so this person cannot sign in.\"\n        accounts.append({\"id\": user_id, \"email\": email, \"name\": name, \"role\": role,\n                         \"workerId\": worker_id if worker_name else None, \"workerName\": worker_name,\n                         \"photoUrl\": _photo_url(photo_file), \"canSignIn\": reason is None, \"blockedReason\": reason})\n    return jsonify(accounts)\n\n\n@app.route(\"/profiles/<filename>\")"]], "backend_blocks": [], "frontend_edits": {"api": [["api: accounts calls", "// ==========================================\n// 5. VIOLATIONS SERVICE", "export interface AccountInfo {\n  id: string;\n  email: string;\n  name: string;\n  role: string;\n  workerId: string | null;\n  workerName: string | null;\n  photoUrl: string | null;\n  canSignIn: boolean;\n  blockedReason: string | null;\n}\n\nexport const getAccounts = async (): Promise<AccountInfo[]> => {\n  const res = await httpClient.get('/admin/accounts');\n  return res.data;\n};\n\nexport const deleteAccount = async (userId: string): Promise<void> => {\n  await httpClient.delete(`/users/${userId}`);\n};\n\n// ==========================================\n// 5. VIOLATIONS SERVICE"]], "app": [["app: import Accounts", "import { Profile } from './pages/Profile/Profile';", "import { Profile } from './pages/Profile/Profile';\nimport { Accounts } from './pages/Accounts/Accounts';"], ["app: /accounts route", "<Route path=\"/profile\" element={<Profile />} />", "<Route path=\"/profile\" element={<Profile />} />\n            <Route path=\"/accounts\" element={<Accounts />} />"]], "sidebar": [["sidebar: icon import", "  UserCog,\n  HardHat", "  UserCog,\n  UserCheck,\n  HardHat"], ["sidebar: Accounts item", "    { label: 'Camera Setup', path: '/camera', icon: Settings, adminOnly: true },\n  ];", "    { label: 'Camera Setup', path: '/camera', icon: Settings, adminOnly: true },\n    { label: 'Accounts', path: '/accounts', icon: UserCheck, adminOnly: true },\n  ];"]]}, "frontend_blocks": {}, "files": {"pages/Accounts/Accounts.tsx": "import React, { useCallback, useEffect, useState } from 'react';\nimport { Navbar } from '../../components/Navbar/Navbar';\nimport { LoadingSpinner } from '../../components/Common/LoadingSpinner';\nimport { ErrorAlert } from '../../components/Common/ErrorAlert';\nimport { EmptyState } from '../../components/Common/EmptyState';\nimport { useAuth } from '../../context/AuthContext';\nimport * as api from '../../services/api';\nimport { AccountInfo } from '../../services/api';\nimport { Trash2 } from 'lucide-react';\n\nexport const Accounts: React.FC = () => {\n  const { user } = useAuth();\n  const isAdmin = user?.role === 'ADMIN';\n\n  const [accounts, setAccounts] = useState<AccountInfo[]>([]);\n  const [loading, setLoading] = useState<boolean>(true);\n  const [error, setError] = useState<string | null>(null);\n  const [actionError, setActionError] = useState<string>('');\n\n  const load = useCallback(async () => {\n    setLoading(true);\n    setError(null);\n    try {\n      setAccounts(await api.getAccounts());\n    } catch (err: any) {\n      setError(err.response?.data?.error || err.message || 'Failed to load accounts.');\n    } finally {\n      setLoading(false);\n    }\n  }, []);\n\n  useEffect(() => {\n    if (isAdmin) void load();\n    else setLoading(false);\n  }, [isAdmin, load]);\n\n  const handleDelete = async (account: AccountInfo) => {\n    if (!window.confirm('Delete the account for ' + account.name + ' (' + account.email + ')? This cannot be undone.')) return;\n    setActionError('');\n    try {\n      await api.deleteAccount(account.id);\n      setAccounts((prev) => prev.filter((a) => a.id !== account.id));\n    } catch (err: any) {\n      setActionError(err.response?.data?.error || err.message || 'Could not delete the account.');\n    }\n  };\n\n  if (!isAdmin) {\n    return (\n      <div className=\"min-h-screen bg-[#0F172A] pb-12\">\n        <Navbar title=\"Accounts\" subtitle=\"Who can sign in to SafeSite.AI\" />\n        <div className=\"p-8 max-w-7xl mx-auto\">\n          <EmptyState title=\"Admins only\" description=\"Only an Admin can see and manage accounts.\" />\n        </div>\n      </div>\n    );\n  }\n\n  const blockedCount = accounts.filter((a) => !a.canSignIn).length;\n\n  return (\n    <div className=\"min-h-screen bg-[#0F172A] pb-12\">\n      <Navbar title=\"Accounts\" subtitle=\"Who can sign in to SafeSite.AI\" />\n\n      <div className=\"p-8 space-y-6 max-w-5xl mx-auto\">\n        <div className=\"p-4 rounded-2xl bg-slate-900 border border-slate-800 text-xs text-slate-300 space-y-1\">\n          <p>\n            A worker account can sign in only while it is linked to a worker you registered on the Workers page. Accounts\n            that are not linked are blocked until you delete them. The person can then sign up again with their Worker ID\n            and a matching face.\n          </p>\n          <p className=\"text-slate-500\">\n            {accounts.length} account(s), {blockedCount} blocked.\n          </p>\n        </div>\n\n        {error && <ErrorAlert message={error} onRetry={() => void load()} />}\n        {actionError && (\n          <div role=\"alert\" className=\"p-3.5 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-300 text-xs\">\n            {actionError}\n          </div>\n        )}\n\n        {loading ? (\n          <LoadingSpinner message=\"Loading accounts...\" size=\"lg\" />\n        ) : accounts.length === 0 ? (\n          <EmptyState title=\"No accounts\" description=\"Accounts appear here once people sign up.\" />\n        ) : (\n          <div className=\"space-y-3\">\n            {accounts.map((account) => (\n              <div\n                key={account.id}\n                className=\"p-4 rounded-2xl bg-slate-900/90 border border-slate-800 shadow-xl flex items-center gap-4 flex-wrap\"\n              >\n                <div className=\"w-12 h-12 rounded-full bg-slate-800 border border-slate-700 overflow-hidden flex items-center justify-center shrink-0\">\n                  {account.photoUrl ? (\n                    <img src={account.photoUrl} alt={account.name} className=\"w-full h-full object-cover\" />\n                  ) : (\n                    <span className=\"text-sm font-bold text-cyan-400\">{account.name.slice(0, 2).toUpperCase()}</span>\n                  )}\n                </div>\n                <div className=\"flex-1 min-w-[12rem]\">\n                  <p className=\"text-sm font-bold text-slate-100\">\n                    {account.name}\n                    {account.id === user?.id && <span className=\"ml-2 text-[10px] font-semibold text-slate-500\">(you)</span>}\n                  </p>\n                  <p className=\"text-[11px] text-slate-400\">{account.email}</p>\n                  <p className=\"text-[10px] font-mono text-slate-500\">{account.id}</p>\n                </div>\n                <div className=\"text-[11px] text-slate-400 min-w-[10rem]\">\n                  <p>\n                    Role: <span className=\"font-semibold text-slate-200\">{account.role}</span>\n                  </p>\n                  <p>\n                    Worker:{' '}\n                    <span className=\"font-semibold text-slate-200\">\n                      {account.workerId ? account.workerId + (account.workerName ? ' (' + account.workerName + ')' : '') : 'none'}\n                    </span>\n                  </p>\n                </div>\n                <span\n                  title={account.blockedReason || ''}\n                  className={`px-2.5 py-1 rounded-full text-[10px] font-extrabold border ${\n                    account.canSignIn\n                      ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'\n                      : 'bg-rose-500/20 text-rose-300 border-rose-500/40'\n                  }`}\n                >\n                  {account.canSignIn ? 'CAN SIGN IN' : 'BLOCKED'}\n                </span>\n                {account.id !== user?.id && (\n                  <button\n                    type=\"button\"\n                    onClick={() => void handleDelete(account)}\n                    aria-label={'Delete ' + account.name}\n                    title={'Delete ' + account.name}\n                    className=\"p-2 rounded-lg text-rose-400 hover:text-rose-300 hover:bg-rose-950/40 border border-rose-900/50 transition-colors\"\n                  >\n                    <Trash2 className=\"w-4 h-4\" />\n                  </button>\n                )}\n                {!account.canSignIn && account.blockedReason && (\n                  <p className=\"basis-full text-[11px] text-amber-300\">{account.blockedReason}</p>\n                )}\n              </div>\n            ))}\n          </div>\n        )}\n      </div>\n    </div>\n  );\n};\n"}}''')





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

    if "def admin_list_accounts" in app_text:
        print("Already patched. Nothing to do.")
        return
    if "def update_profile" not in app_text or "UserCog" not in front["sidebar"][0]:
        sys.exit("The profile patch is not applied yet. Run patch_profile.py first.")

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

    shutil.copy2(APP_PATH, os.path.join(BACKEND_DIR, "app.py.before_accounts.bak"))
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
    print("Then open Accounts in the sidebar to see who is blocked.")


if __name__ == "__main__":
    main()
