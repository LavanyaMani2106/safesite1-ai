"""
Worker registration patch for the SafeSite.AI frontend.

Adds to the Workers page (Admins only):
  - a "Register Worker" button and form (name, trade/role, zone)
  - a Remove button on each worker card
Adds addWorker() and deleteWorker() to services/api.ts.

Run from the frontend folder (next to package.json):
    py patch_workers_frontend.py

Backups go into the step_workers_backup folder. If anything does not match, nothing is changed.
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
BACKUP_DIR = os.path.join(HERE, "step_workers_backup")
WORKERS = os.path.join("pages", "Workers", "Workers.tsx")
API = os.path.join("services", "api.ts")
EDITS = {WORKERS: [], API: []}


def edit(rel, name, old, new):
    EDITS[rel].append((name, old, new))


edit(API, "api: addWorker and deleteWorker",
     "// ==========================================\n// 5. VIOLATIONS SERVICE",
     """export interface NewWorkerInput {
  name: string;
  role?: string;
  assignedZone?: string;
}

export const addWorker = async (input: NewWorkerInput): Promise<{ id: string; name: string; role: string; assignedZone: string }> => {
  const res = await httpClient.post('/workers', input);
  return res.data;
};

export const deleteWorker = async (workerId: string): Promise<void> => {
  await httpClient.delete(`/workers/${workerId}`);
};

// ==========================================
// 5. VIOLATIONS SERVICE""")

edit(WORKERS, "workers: imports",
     "import { Users, Search, ShieldCheck, ShieldAlert, CheckCircle2, XCircle, Clock } from 'lucide-react';",
     """import { useAuth } from '../../context/AuthContext';
import { Users, Search, ShieldCheck, ShieldAlert, CheckCircle2, XCircle, Clock, Plus, Trash2 } from 'lucide-react';""")

edit(WORKERS, "workers: state",
     "  const [statusFilter, setStatusFilter] = useState<string>('ALL');\n",
     """  const [statusFilter, setStatusFilter] = useState<string>('ALL');

  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';
  const [showAdd, setShowAdd] = useState<boolean>(false);
  const [newName, setNewName] = useState<string>('');
  const [newRole, setNewRole] = useState<string>('');
  const [newZone, setNewZone] = useState<string>('');
  const [formError, setFormError] = useState<string>('');
  const [saving, setSaving] = useState<boolean>(false);
""")

edit(WORKERS, "workers: handlers",
     "  const getStatusBadge = (status: WorkerStatus) => {",
     """  const handleAddWorker = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError('');
    if (!newName.trim()) {
      setFormError('Please enter the worker name.');
      return;
    }
    setSaving(true);
    try {
      await api.addWorker({
        name: newName.trim(),
        role: newRole.trim() || undefined,
        assignedZone: newZone.trim() || undefined,
      });
      setNewName('');
      setNewRole('');
      setNewZone('');
      setShowAdd(false);
      await fetchWorkers();
    } catch (err: any) {
      setFormError(err.response?.data?.error || err.message || 'Could not register the worker.');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteWorker = async (worker: Worker) => {
    if (!window.confirm('Remove ' + worker.name + ' (' + worker.id + ') from the roster?')) return;
    try {
      await api.deleteWorker(worker.id);
      setWorkers((prev) => prev.filter((w) => w.id !== worker.id));
    } catch (err: any) {
      window.alert(err.response?.data?.error || err.message || 'Could not remove the worker.');
    }
  };

  const getStatusBadge = (status: WorkerStatus) => {""")

FIELD = ("text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700 "
         "focus:outline-none focus:border-cyan-500")

edit(WORKERS, "workers: register form",
     "        {error && <ErrorAlert message={error} onRetry={fetchWorkers} />}\n",
     """        {isAdmin && (
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => {
                setShowAdd((open) => !open);
                setFormError('');
              }}
              className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold text-xs uppercase tracking-wider flex items-center gap-2 shadow-lg shadow-cyan-500/25 transition-all"
            >
              <Plus className="w-4 h-4" />
              {showAdd ? 'Close' : 'Register Worker'}
            </button>
          </div>
        )}

        {isAdmin && showAdd && (
          <form onSubmit={handleAddWorker} className="p-5 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-4">
            <h2 className="text-sm font-bold text-slate-100">Register a new worker</h2>
            {formError && (
              <div role="alert" className="p-3 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-300 text-xs">
                {formError}
              </div>
            )}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <input
                type="text"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Full name (required)"
                aria-label="Worker name"
                className="px-3.5 py-2.5 @@FIELD@@"
              />
              <input
                type="text"
                value={newRole}
                onChange={(e) => setNewRole(e.target.value)}
                placeholder="Trade, e.g. Electrician"
                aria-label="Worker trade"
                className="px-3.5 py-2.5 @@FIELD@@"
              />
              <input
                type="text"
                value={newZone}
                onChange={(e) => setNewZone(e.target.value)}
                placeholder="Assigned zone, e.g. Zone A"
                aria-label="Assigned zone"
                className="px-3.5 py-2.5 @@FIELD@@"
              />
            </div>
            <button
              type="submit"
              disabled={saving}
              className="px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs uppercase tracking-wider disabled:opacity-50 transition-colors"
            >
              {saving ? 'Saving...' : 'Save Worker'}
            </button>
          </form>
        )}

        {error && <ErrorAlert message={error} onRetry={fetchWorkers} />}
""".replace("@@FIELD@@", FIELD))

edit(WORKERS, "workers: remove button",
     """                      <span className="font-semibold text-slate-300">
                        {worker.violationCount} Violations Logged
                      </span>""",
     """                      <span className="flex items-center gap-3">
                        <span className="font-semibold text-slate-300">
                          {worker.violationCount} Violations Logged
                        </span>
                        {isAdmin && (
                          <button
                            type="button"
                            onClick={() => handleDeleteWorker(worker)}
                            title={'Remove ' + worker.name}
                            aria-label={'Remove ' + worker.name}
                            className="p-1.5 rounded-lg text-rose-400 hover:text-rose-300 hover:bg-rose-950/40 border border-rose-900/50 transition-colors"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </span>""")


def read_file(rel):
    path = os.path.join(SRC, rel)
    if not os.path.exists(path):
        sys.exit("Could not find src\\%s. Save this script in the frontend folder (next to package.json)." % rel)
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        text = raw.decode("utf-8-sig" if bom else "utf-8")
    except UnicodeDecodeError:
        sys.exit("src\\%s is not saved as UTF-8. No changes were made." % rel)
    return path, text.replace("\r\n", "\n"), ("utf-8-sig" if bom else "utf-8"), "\r\n" in text


def main():
    files = {rel: read_file(rel) for rel in EDITS}
    if "handleAddWorker" in files[WORKERS][1]:
        print("The Workers page already has this patch. Nothing to do.")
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
    for line in notes:
        print("  applied: " + line)
    print("")
    print("Done. Backups are in the step_workers_backup folder.")
    print("The running frontend reloads by itself; refresh the browser page.")


if __name__ == "__main__":
    main()
