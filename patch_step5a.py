"""
Step 5A patch for the SafeSite.AI backend (app.py): sign-in with roles, and worker management.

What it adds:
  1. A users table (Admin and User accounts, passwords stored hashed) and a workers table.
     On first start the workers table is filled from the 5 workers already in app.py, and two demo
     accounts are created:
         admin@safesite.com       /  admin123   (ADMIN)
         supervisor@safesite.com  /  user123    (USER, linked to worker W004)
  2. POST /api/v1/auth/login, GET /api/v1/auth/me   (sign-in returns a token that lasts 12 hours)
  3. Admin only: add, edit and delete workers, and list or create accounts
         POST /api/v1/workers, PUT and DELETE /api/v1/workers/<id>
         GET and POST /api/v1/users, DELETE /api/v1/users/<id>
  4. GET /api/v1/me/summary: the signed-in person's own record and violations (for the User screens)

Existing endpoints are not changed or locked, so the pages that work today keep working.

How to run (backend stopped, script saved in the same folder as app.py):
    python patch_step5a.py

A backup is saved as app.py.before_step5.bak. If your app.py does not match, nothing is changed.
"""
import codecs
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP_PATH = os.path.join(HERE, "app.py")
BACKUP_PATH = os.path.join(HERE, "app.py.before_step5.bak")

IMPORT_OLD = "from datetime import datetime\n"
IMPORT_NEW = '''from datetime import datetime
from functools import wraps
from flask import g
from itsdangerous import URLSafeTimedSerializer, BadSignature
from werkzeug.security import generate_password_hash, check_password_hash
'''

DB_OLD = '''            top_violations TEXT
        )
    """)
    conn.commit()
    conn.close()
'''
DB_NEW = '''            top_violations TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS workers (
            worker_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            zone TEXT,
            role TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL,
            worker_id TEXT
        )
    """)
    seed_workers_and_users(conn)
    conn.commit()
    conn.close()
'''

ANCHOR = '@app.route("/health", methods=["GET"])'

NEW_CODE = '''# ---------------------------------------------------------------------------
# Accounts, roles and worker management
# ---------------------------------------------------------------------------
SECRET_KEY = os.environ.get("SAFESITE_SECRET", "safesite-demo-secret-change-me")
TOKEN_MAX_AGE_SECONDS = 12 * 60 * 60
token_serializer = URLSafeTimedSerializer(SECRET_KEY, salt="safesite-auth")

# (id, email, name, password, role, linked worker)
DEFAULT_USERS = [
    ("U001", "admin@safesite.com", "Site Admin", "admin123", "ADMIN", None),
    ("U002", "supervisor@safesite.com", "Vikram Singh", "user123", "USER", "W004"),
]
ROLES = ("ADMIN", "USER")


def reload_worker_info(conn):
    """The workers table is the source of truth; WORKER_INFO is the in-memory copy the rest of app.py uses."""
    rows = conn.execute("SELECT worker_id, name, zone, role FROM workers ORDER BY worker_id").fetchall()
    WORKER_INFO.clear()
    for worker_id, name, zone, role in rows:
        WORKER_INFO[worker_id] = {"name": name, "zone": zone, "role": role}


def seed_workers_and_users(conn):
    if conn.execute("SELECT COUNT(*) FROM workers").fetchone()[0] == 0:
        for worker_id, info in WORKER_INFO.items():
            conn.execute("INSERT INTO workers (worker_id, name, zone, role) VALUES (?, ?, ?, ?)",
                         (worker_id, info["name"], info["zone"], info["role"]))
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        for user_id, email, name, password, role, worker_id in DEFAULT_USERS:
            conn.execute("INSERT INTO users (id, email, name, password_hash, role, worker_id) VALUES (?, ?, ?, ?, ?, ?)",
                         (user_id, email, name, generate_password_hash(password), role, worker_id))
    reload_worker_info(conn)


def _user_dict(row):
    return {"id": row[0], "email": row[1], "name": row[2], "role": row[3], "workerId": row[4]}


def current_user():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    try:
        data = token_serializer.loads(header[7:], max_age=TOKEN_MAX_AGE_SECONDS)
    except BadSignature:
        return None
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT id, email, name, role, worker_id FROM users WHERE id = ?",
                       (data.get("uid"),)).fetchone()
    conn.close()
    return _user_dict(row) if row else None


def require_role(*roles):
    """Allow only signed-in people; with roles given, only people holding one of those roles."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = current_user()
            if user is None:
                return jsonify({"error": "Please sign in."}), 401
            if roles and user["role"] not in roles:
                return jsonify({"error": "You do not have permission to do this."}), 403
            g.user = user
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def _clean(value, limit=60):
    return str(value or "").strip()[:limit]


def _next_id(conn, table, column, prefix):
    numbers = [int(v[len(prefix):]) for (v,) in conn.execute("SELECT %s FROM %s" % (column, table))
               if str(v).startswith(prefix) and str(v)[len(prefix):].isdigit()]
    return "%s%03d" % (prefix, max(numbers, default=0) + 1)


@app.route("/api/v1/auth/login", methods=["POST"])
def auth_login():
    data = request.get_json(silent=True) or {}
    email = _clean(data.get("email"), 120).lower()
    password = str(data.get("password") or "")
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT id, email, name, role, worker_id, password_hash FROM users WHERE lower(email) = ?",
                       (email,)).fetchone()
    conn.close()
    if row is None or not check_password_hash(row[5], password):
        return jsonify({"error": "Incorrect email or password."}), 401
    user = _user_dict(row)
    return jsonify({"token": token_serializer.dumps({"uid": user["id"]}), "user": user})


@app.route("/api/v1/auth/me", methods=["GET"])
@require_role()
def auth_me():
    return jsonify(g.user)


@app.route("/api/v1/me/summary", methods=["GET"])
@require_role()
def my_summary():
    user = g.user
    worker = None
    violations = []
    info = WORKER_INFO.get(user["workerId"]) if user["workerId"] else None
    if info:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute("""
            SELECT id, timestamp, worker_id, worker_name, violation_type, risk_level, status,
                   location, camera_id, evidence_image_url, notes, confidence
            FROM violations WHERE worker_id = ? ORDER BY timestamp DESC
        """, (user["workerId"],)).fetchall()
        conn.close()
        for row in rows:
            violations.append({
                "id": row[0], "timestamp": row[1], "workerId": row[2], "workerName": row[3],
                "violationType": row[4], "riskLevel": row[5], "status": row[6], "location": row[7],
                "cameraId": row[8], "evidenceImageUrl": row[9], "notes": row[10], "confidence": row[11],
            })
        worker = {
            "id": user["workerId"], "name": info["name"], "role": info["role"],
            "assignedZone": info["zone"], "violationCount": len(rows),
            "safetyScore": max(0, 100 - len(rows) * 15),
        }
    return jsonify({"user": user, "worker": worker, "violations": violations})


@app.route("/api/v1/workers", methods=["POST"])
@require_role("ADMIN")
def add_worker():
    data = request.get_json(silent=True) or {}
    name = _clean(data.get("name"))
    if not name:
        return jsonify({"error": "Worker name is required."}), 400
    zone = _clean(data.get("assignedZone") or data.get("zone")) or "Unassigned Zone"
    role = _clean(data.get("role")) or "Worker"
    conn = sqlite3.connect(DB_PATH)
    worker_id = _clean(data.get("id"), 10).upper() or _next_id(conn, "workers", "worker_id", "W")
    if conn.execute("SELECT 1 FROM workers WHERE worker_id = ?", (worker_id,)).fetchone():
        conn.close()
        return jsonify({"error": "Worker ID %s already exists." % worker_id}), 409
    conn.execute("INSERT INTO workers (worker_id, name, zone, role) VALUES (?, ?, ?, ?)",
                 (worker_id, name, zone, role))
    conn.commit()
    reload_worker_info(conn)
    conn.close()
    return jsonify({"id": worker_id, "name": name, "role": role, "assignedZone": zone}), 201


@app.route("/api/v1/workers/<worker_id>", methods=["PUT"])
@require_role("ADMIN")
def update_worker(worker_id):
    data = request.get_json(silent=True) or {}
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT name, zone, role FROM workers WHERE worker_id = ?", (worker_id,)).fetchone()
    if row is None:
        conn.close()
        return jsonify({"error": "Worker %s not found." % worker_id}), 404
    name = _clean(data.get("name")) if "name" in data else row[0]
    if not name:
        conn.close()
        return jsonify({"error": "Worker name cannot be empty."}), 400
    zone = (_clean(data.get("assignedZone") or data.get("zone")) or row[1]) if ("assignedZone" in data or "zone" in data) else row[1]
    role = (_clean(data.get("role")) or row[2]) if "role" in data else row[2]
    conn.execute("UPDATE workers SET name = ?, zone = ?, role = ? WHERE worker_id = ?", (name, zone, role, worker_id))
    conn.commit()
    reload_worker_info(conn)
    conn.close()
    return jsonify({"id": worker_id, "name": name, "role": role, "assignedZone": zone})


@app.route("/api/v1/workers/<worker_id>", methods=["DELETE"])
@require_role("ADMIN")
def delete_worker(worker_id):
    conn = sqlite3.connect(DB_PATH)
    if conn.execute("SELECT 1 FROM workers WHERE worker_id = ?", (worker_id,)).fetchone() is None:
        conn.close()
        return jsonify({"error": "Worker %s not found." % worker_id}), 404
    conn.execute("DELETE FROM workers WHERE worker_id = ?", (worker_id,))
    conn.execute("UPDATE users SET worker_id = NULL WHERE worker_id = ?", (worker_id,))
    conn.commit()
    reload_worker_info(conn)
    conn.close()
    return jsonify({"deleted": worker_id})


@app.route("/api/v1/users", methods=["GET"])
@require_role("ADMIN")
def list_users():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT id, email, name, role, worker_id FROM users ORDER BY id").fetchall()
    conn.close()
    return jsonify([_user_dict(r) for r in rows])


@app.route("/api/v1/users", methods=["POST"])
@require_role("ADMIN")
def create_user():
    data = request.get_json(silent=True) or {}
    email = _clean(data.get("email"), 120).lower()
    name = _clean(data.get("name"))
    password = str(data.get("password") or "")
    role = _clean(data.get("role"), 10).upper() or "USER"
    worker_id = _clean(data.get("workerId"), 10).upper() or None
    if not email or "@" not in email or not name:
        return jsonify({"error": "A name and a valid email are required."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400
    if role not in ROLES:
        return jsonify({"error": "Role must be ADMIN or USER."}), 400
    if worker_id and worker_id not in WORKER_INFO:
        return jsonify({"error": "Worker %s does not exist." % worker_id}), 400
    conn = sqlite3.connect(DB_PATH)
    if conn.execute("SELECT 1 FROM users WHERE lower(email) = ?", (email,)).fetchone():
        conn.close()
        return jsonify({"error": "An account with this email already exists."}), 409
    user_id = _next_id(conn, "users", "id", "U")
    conn.execute("INSERT INTO users (id, email, name, password_hash, role, worker_id) VALUES (?, ?, ?, ?, ?, ?)",
                 (user_id, email, name, generate_password_hash(password), role, worker_id))
    conn.commit()
    conn.close()
    return jsonify({"id": user_id, "email": email, "name": name, "role": role, "workerId": worker_id}), 201


@app.route("/api/v1/users/<user_id>", methods=["DELETE"])
@require_role("ADMIN")
def delete_user(user_id):
    if user_id == g.user["id"]:
        return jsonify({"error": "You cannot delete the account you are signed in with."}), 400
    conn = sqlite3.connect(DB_PATH)
    deleted = conn.execute("DELETE FROM users WHERE id = ?", (user_id,)).rowcount
    conn.commit()
    conn.close()
    if not deleted:
        return jsonify({"error": "User %s not found." % user_id}), 404
    return jsonify({"deleted": user_id})


@app.route("/health", methods=["GET"])'''


def main():
    if not os.path.exists(APP_PATH):
        sys.exit("Could not find app.py next to this script. Save patch_step5a.py in the "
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

    if "def seed_workers_and_users" in text:
        print("app.py already has this patch. Nothing to do.")
        return

    problems = []
    for name, old in (("imports", IMPORT_OLD), ("init_db end", DB_OLD), ("health route", ANCHOR)):
        found = text.count(old)
        if found != 1:
            problems.append("  - %s: expected 1 match, found %d" % (name, found))
    for needed in ("WORKER_INFO = {", "import sqlite3", "def init_db():"):
        if needed not in text:
            problems.append("  - expected to find '%s' in app.py" % needed)
    if problems:
        print("No changes were made. These checks failed on your app.py:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    text = text.replace(IMPORT_OLD, IMPORT_NEW)
    print("  applied: imports")
    text = text.replace(DB_OLD, DB_NEW)
    print("  applied: users and workers tables, seeding")
    text = text.replace(ANCHOR, NEW_CODE)
    print("  applied: login, workers management, accounts and /me endpoints")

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
    print("Done. Backup saved as app.py.before_step5.bak")
    print("Now restart the backend:  python app.py")


if __name__ == "__main__":
    main()
