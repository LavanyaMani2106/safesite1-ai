"""
Worker cards show the enrolled face photo.

  Backend (app.py):  GET /api/v1/workers now returns avatarUrl (the enrolled face photo), and the
                     enroll-face response includes it too.
  Frontend:          enrolling or replacing a face updates the card picture straight away.

Run it from anywhere (backend does not need to be stopped, but restart it afterwards):
    py patch_worker_avatars.py

The folders default to your usual ones. To override: set SAFESITE_BACKEND / SAFESITE_FRONTEND.
Backups: app.py.before_avatars.bak and the step_avatars_backup folder (frontend).
If anything does not match, nothing is changed.
"""
import os
import shutil
import sys

BACKEND_DIR = os.environ.get("SAFESITE_BACKEND", r"C:\Users\Lenovo\safesite-ai")
FRONTEND_DIR = os.environ.get("SAFESITE_FRONTEND", r"C:\Users\Lenovo\Construction_Safety-\frontend")
APP_PATH = os.path.join(BACKEND_DIR, "app.py")
API_PATH = os.path.join(FRONTEND_DIR, "src", "services", "api.ts")
WORKERS_PATH = os.path.join(FRONTEND_DIR, "src", "pages", "Workers", "Workers.tsx")
BACKUP_FRONT = os.path.join(FRONTEND_DIR, "step_avatars_backup")

EDITS = {APP_PATH: [], API_PATH: [], WORKERS_PATH: []}


def edit(path, name, old, new):
    EDITS[path].append((name, old, new))


edit(APP_PATH, "backend: worker list reads the face photo",
     '''    face_enrolled_ids = {r[0] for r in face_conn.execute(
        "SELECT worker_id FROM workers WHERE face_feature IS NOT NULL AND face_feature != ''")}
''',
     '''    face_files = {r[0]: r[1] for r in face_conn.execute(
        "SELECT worker_id, face_file FROM workers WHERE face_feature IS NOT NULL AND face_feature != ''")}
    face_enrolled_ids = set(face_files)
''')

edit(APP_PATH, "backend: worker list returns avatarUrl",
     '''            "faceEnrolled": worker_id in face_enrolled_ids
''',
     '''            "faceEnrolled": worker_id in face_enrolled_ids,
            "avatarUrl": _photo_url(face_files.get(worker_id))
''')

edit(APP_PATH, "backend: enroll response returns avatarUrl",
     '''    return jsonify({"id": worker_id, "faceEnrolled": True})''',
     '''    return jsonify({"id": worker_id, "faceEnrolled": True, "avatarUrl": _photo_url(face_file)})''')

edit(API_PATH, "api: enrollWorkerFace returns the new photo address",
     """export const enrollWorkerFace = async (workerId: string, photo: File): Promise<void> => {
  const form = new FormData();
  form.append('photo', photo);
  await httpClient.post(`/workers/${workerId}/face`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
};""",
     """export const enrollWorkerFace = async (
  workerId: string,
  photo: File
): Promise<{ id: string; faceEnrolled: boolean; avatarUrl: string | null }> => {
  const form = new FormData();
  form.append('photo', photo);
  const res = await httpClient.post(`/workers/${workerId}/face`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return res.data;
};""")

edit(WORKERS_PATH, "workers: card picture updates after enrolling",
     """      await api.enrollWorkerFace(worker.id, file);
      setWorkers((prev) => prev.map((w) => (w.id === worker.id ? { ...w, faceEnrolled: true } : w)));""",
     """      const result = await api.enrollWorkerFace(worker.id, file);
      setWorkers((prev) =>
        prev.map((w) =>
          w.id === worker.id ? { ...w, faceEnrolled: true, avatarUrl: result.avatarUrl || w.avatarUrl } : w
        )
      );""")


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


def main():
    files = {path: read_file(path) for path in EDITS}
    if "avatarUrl\": _photo_url(face_files" in files[APP_PATH][0]:
        print("Already patched. Nothing to do.")
        return
    if "def enroll_worker_face" not in files[APP_PATH][0] or "enrollWorkerFace" not in files[API_PATH][0]:
        sys.exit("The face registration patches are not applied yet. Run those first.")

    texts = {path: info[0] for path, info in files.items()}
    problems = []
    for path, edits in EDITS.items():
        for name, old, new in edits:
            found = texts[path].count(old)
            if found != 1:
                problems.append("  - %s: expected 1 match, found %d" % (name, found))
    if problems:
        print("No changes were made. These edits did not match your files:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    notes = []
    for path, edits in EDITS.items():
        for name, old, new in edits:
            texts[path] = texts[path].replace(old, new)
            notes.append(name)

    try:
        compile(texts[APP_PATH], "app.py", "exec")
    except SyntaxError as err:
        sys.exit("The patched app.py would not be valid Python (%s). No changes were made." % err)

    os.makedirs(BACKUP_FRONT, exist_ok=True)
    for path, (original, encoding, crlf) in files.items():
        if path == APP_PATH:
            shutil.copy2(path, os.path.join(BACKEND_DIR, "app.py.before_avatars.bak"))
        else:
            shutil.copy2(path, os.path.join(BACKUP_FRONT, os.path.basename(path)))
        out = texts[path].replace("\n", "\r\n") if crlf else texts[path]
        with open(path, "wb") as f:
            f.write(out.encode(encoding))

    for line in notes:
        print("  applied: " + line)
    print("")
    print("Done. Restart the backend (Ctrl+C, then py app.py) and refresh the browser.")
    print("Workers that already have an enrolled face show it right away.")


if __name__ == "__main__":
    main()
