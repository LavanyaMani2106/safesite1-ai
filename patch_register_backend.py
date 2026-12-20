"""
Registration patch for the SafeSite.AI backend (app.py): sign-up for Users and Admins, with a profile photo.

What it adds:
  POST /api/v1/auth/register     public sign-up (name, email, password, role, photo; admin code for admins)
  GET  /profiles/<file>          serves a saved profile photo
  users.photo_file               new database column (existing accounts are kept; they just have no photo)
  photoUrl                       now included in the login, /auth/me and /users responses

Rules:
  - Anyone can register as a USER.
  - Registering as an ADMIN needs the admin code. Default: SAFESITE-ADMIN-2026
    Change it before any demo:  setx SAFESITE_ADMIN_CODE "your-own-code"   (then reopen PowerShell)
  - The photo is required. It must be a real image up to 3 MB. It is shrunk to 400 px and re-saved as a
    JPEG, which also strips hidden data from the file.
  - After registering, the person is signed in straight away.

How to run (backend stopped, script saved in the same folder as app.py):
    python patch_register_backend.py

A backup is saved as app.py.before_register.bak. If any edit does not match your app.py, nothing is changed.
"""
import codecs
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP_PATH = os.path.join(HERE, "app.py")
BACKUP_PATH = os.path.join(HERE, "app.py.before_register.bak")

EDITS = []


def edit(name, old, new):
    EDITS.append((name, old, new))


edit(
    "imports",
    '''from werkzeug.security import generate_password_hash, check_password_hash
''',
    '''from werkzeug.security import generate_password_hash, check_password_hash
import hmac
import numpy as np
''',
)

edit(
    "database: photo column",
    '''            role TEXT NOT NULL,
            worker_id TEXT
        )
    """)
    seed_workers_and_users(conn)''',
    '''            role TEXT NOT NULL,
            worker_id TEXT,
            photo_file TEXT
        )
    """)
    # Upgrade databases created before profile photos existed
    try:
        conn.execute("ALTER TABLE users ADD COLUMN photo_file TEXT")
    except sqlite3.OperationalError:
        pass  # column already exists
    os.makedirs(PROFILE_DIR, exist_ok=True)
    seed_workers_and_users(conn)''',
)

edit(
    "user dictionary with photo",
    '''def _user_dict(row):
    return {"id": row[0], "email": row[1], "name": row[2], "role": row[3], "workerId": row[4]}
''',
    '''def _photo_url(photo_file):
    if not photo_file:
        return None
    return request.host_url.rstrip("/") + "/profiles/" + photo_file


def _user_dict(row, photo_file=None):
    return {"id": row[0], "email": row[1], "name": row[2], "role": row[3], "workerId": row[4],
            "photoUrl": _photo_url(photo_file)}
''',
)

edit(
    "current_user returns the photo",
    '''    row = conn.execute("SELECT id, email, name, role, worker_id FROM users WHERE id = ?",
                       (data.get("uid"),)).fetchone()
    conn.close()
    return _user_dict(row) if row else None''',
    '''    row = conn.execute("SELECT id, email, name, role, worker_id, photo_file FROM users WHERE id = ?",
                       (data.get("uid"),)).fetchone()
    conn.close()
    return _user_dict(row, row[5]) if row else None''',
)

edit(
    "login returns the photo",
    '''    row = conn.execute("SELECT id, email, name, role, worker_id, password_hash FROM users WHERE lower(email) = ?",
                       (email,)).fetchone()
    conn.close()
    if row is None or not check_password_hash(row[5], password):
        return jsonify({"error": "Incorrect email or password."}), 401
    user = _user_dict(row)''',
    '''    row = conn.execute("SELECT id, email, name, role, worker_id, password_hash, photo_file FROM users WHERE lower(email) = ?",
                       (email,)).fetchone()
    conn.close()
    if row is None or not check_password_hash(row[5], password):
        return jsonify({"error": "Incorrect email or password."}), 401
    user = _user_dict(row, row[6])''',
)

edit(
    "user list returns the photo",
    '''    rows = conn.execute("SELECT id, email, name, role, worker_id FROM users ORDER BY id").fetchall()
    conn.close()
    return jsonify([_user_dict(r) for r in rows])''',
    '''    rows = conn.execute("SELECT id, email, name, role, worker_id, photo_file FROM users ORDER BY id").fetchall()
    conn.close()
    return jsonify([_user_dict(r, r[5]) for r in rows])''',
)

edit(
    "registration route",
    '''@app.route("/api/v1/auth/me", methods=["GET"])''',
    '''PROFILE_DIR = "profiles"
MAX_PHOTO_BYTES = 3 * 1024 * 1024
PROFILE_PHOTO_SIZE = 400  # longest side in pixels
ADMIN_REGISTRATION_CODE = os.environ.get("SAFESITE_ADMIN_CODE", "SAFESITE-ADMIN-2026")
REGISTER_ROLES = ("ADMIN", "USER")


def _save_profile_photo(raw_bytes):
    """Check the upload is a real image, shrink it and save it as a JPEG. Returns the file name, or None."""
    image = cv2.imdecode(np.frombuffer(raw_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        return None
    height, width = image.shape[:2]
    scale = PROFILE_PHOTO_SIZE / float(max(height, width))
    if scale < 1:
        image = cv2.resize(image, (max(1, int(width * scale)), max(1, int(height * scale))),
                           interpolation=cv2.INTER_AREA)
    os.makedirs(PROFILE_DIR, exist_ok=True)
    filename = "%s.jpg" % uuid.uuid4().hex
    if not cv2.imwrite(os.path.join(PROFILE_DIR, filename), image, [cv2.IMWRITE_JPEG_QUALITY, 88]):
        return None
    return filename


@app.route("/api/v1/auth/register", methods=["POST"])
def auth_register():
    form = request.form
    name = _clean(form.get("name"))
    email = _clean(form.get("email"), 120).lower()
    password = str(form.get("password") or "")
    role = _clean(form.get("role"), 10).upper() or "USER"
    admin_code = str(form.get("adminCode") or "")
    photo = request.files.get("photo")

    if not name or not email or "@" not in email or "." not in email.split("@")[-1]:
        return jsonify({"error": "A name and a valid email are required."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400
    if role not in REGISTER_ROLES:
        return jsonify({"error": "Role must be ADMIN or USER."}), 400
    if role == "ADMIN" and not hmac.compare_digest(admin_code.encode("utf-8"),
                                                   ADMIN_REGISTRATION_CODE.encode("utf-8")):
        return jsonify({"error": "Incorrect admin code."}), 403
    if photo is None or not photo.filename:
        return jsonify({"error": "A profile photo is required."}), 400

    raw = photo.read(MAX_PHOTO_BYTES + 1)
    if len(raw) > MAX_PHOTO_BYTES:
        return jsonify({"error": "The photo must be 3 MB or smaller."}), 413

    conn = sqlite3.connect(DB_PATH)
    if conn.execute("SELECT 1 FROM users WHERE lower(email) = ?", (email,)).fetchone():
        conn.close()
        return jsonify({"error": "An account with this email already exists."}), 409

    photo_file = _save_profile_photo(raw)
    if photo_file is None:
        conn.close()
        return jsonify({"error": "That file is not a valid image. Use a JPG, PNG or WebP photo."}), 400

    user_id = _next_id(conn, "users", "id", "U")
    try:
        conn.execute("INSERT INTO users (id, email, name, password_hash, role, worker_id, photo_file) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (user_id, email, name, generate_password_hash(password), role, None, photo_file))
        conn.commit()
    except sqlite3.IntegrityError:  # someone registered the same email at the same moment
        conn.close()
        os.remove(os.path.join(PROFILE_DIR, photo_file))
        return jsonify({"error": "An account with this email already exists."}), 409
    conn.close()

    user = _user_dict((user_id, email, name, role, None), photo_file)
    return jsonify({"token": token_serializer.dumps({"uid": user_id}), "user": user}), 201


@app.route("/profiles/<filename>")
def serve_profile(filename):
    return send_from_directory(PROFILE_DIR, filename)


@app.route("/api/v1/auth/me", methods=["GET"])''',
)


def main():
    if not os.path.exists(APP_PATH):
        sys.exit("Could not find app.py next to this script. Save patch_register_backend.py in the "
                 "safesite-ai folder and run it again.")

    raw = open(APP_PATH, "rb").read()
    if raw.startswith(codecs.BOM_UTF8):
        encoding = "utf-8-sig"
    else:
        try:
            raw.decode("utf-8")
            encoding = "utf-8"
        except UnicodeDecodeError:
            encoding = "cp1252"
    text = raw.decode(encoding)
    uses_crlf = "\r\n" in text
    text = text.replace("\r\n", "\n")

    if "def auth_register" in text:
        print("app.py already has this patch. Nothing to do.")
        return

    problems = []
    for name, old, new in EDITS:
        found = text.count(old)
        if found != 1:
            problems.append("  - %s: expected 1 match, found %d" % (name, found))
    if problems:
        print("No changes were made. These edits did not match your app.py:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    for name, old, new in EDITS:
        text = text.replace(old, new)
        print("  applied: " + name)

    try:
        compile(text, "app.py", "exec")
    except SyntaxError as err:
        print("The patched file would not be valid Python (%s). No changes were made." % err)
        sys.exit(1)

    shutil.copy2(APP_PATH, BACKUP_PATH)
    out = text.replace("\n", "\r\n") if uses_crlf else text
    with open(APP_PATH, "wb") as f:
        f.write(out.encode(encoding))

    print("")
    print("Done. Backup saved as app.py.before_register.bak")
    print("Now restart the backend:  python app.py")


if __name__ == "__main__":
    main()
