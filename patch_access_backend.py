"""
Site-access patch for the SafeSite.AI backend (app.py): unknown-face alerts, admin approve/deny,
visitor passes and an audit log.

What it adds:
  - A watcher that checks the site camera for faces every ~1.5 s. A face that matches no enrolled worker
    and no ACTIVE visitor pass raises an alert (with a snapshot) and is pushed live to the admin's browser.
  - Admin approve (creates a time-limited visitor pass) or deny.
  - Visitor passes registered ahead of time, with a face photo and an end time. Expired or revoked passes
    count as unknown again.
  - An audit log of alerts, approvals, denials and passes.
  Routes (Admin only): /api/v1/access/status, /alerts, /alerts/<id>/approve, /alerts/<id>/deny,
                       /passes, /passes/<id>/revoke, /log

Run (backend stopped, script saved next to app.py):
    py patch_access_backend.py

A backup is saved as app.py.before_access.bak. If any edit does not match, nothing is changed.
"""
import codecs
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP_PATH = os.path.join(HERE, "app.py")
BACKUP_PATH = os.path.join(HERE, "app.py.before_access.bak")

EDITS = []


def edit(name, old, new):
    EDITS.append((name, old, new))


edit("database: access tables",
     '''    os.makedirs(PROFILE_DIR, exist_ok=True)
    seed_workers_and_users(conn)''',
     '''    conn.execute("""
        CREATE TABLE IF NOT EXISTS access_alerts (
            id TEXT PRIMARY KEY,
            first_seen TEXT NOT NULL,
            last_seen TEXT NOT NULL,
            last_notified TEXT,
            seen_count INTEGER NOT NULL DEFAULT 1,
            snapshot_file TEXT,
            face_feature TEXT,
            status TEXT NOT NULL DEFAULT 'PENDING',
            note TEXT,
            decided_by TEXT,
            decided_at TEXT,
            pass_id TEXT,
            camera_id TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS visitor_passes (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            reason TEXT,
            area TEXT,
            face_file TEXT,
            face_feature TEXT NOT NULL,
            valid_from TEXT NOT NULL,
            valid_until TEXT NOT NULL,
            created_by TEXT,
            created_at TEXT NOT NULL,
            revoked INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS access_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            detail TEXT
        )
    """)
    os.makedirs(PROFILE_DIR, exist_ok=True)
    seed_workers_and_users(conn)''')

edit("access module and routes",
     '''@app.route("/health", methods=["GET"])''',
     r'''# =============================================================================================
# Site access: unknown-face alerts, admin approval, visitor passes, audit log
# =============================================================================================
ACCESS_CHECK_INTERVAL_SECONDS = 1.5   # how often the site camera is checked for faces
ACCESS_REALERT_SECONDS = 120          # a denied person seen again alerts the admin at most this often
ACCESS_MEMORY_HOURS = 24              # an unknown face is matched to an existing alert for this long
ACCESS_DEFAULT_PASS_HOURS = 8
ACCESS_PASS_MAX_HOURS = 24 * 14
access_status = {"running": False, "message": "Starting...", "lastCheck": None, "facesInView": 0}
access_status_lock = threading.Lock()


def _now_iso():
    return datetime.now().isoformat(timespec="seconds")


def _set_access_status(**changes):
    with access_status_lock:
        access_status.update(changes)


def _log_access(conn, actor, action, detail=""):
    conn.execute("INSERT INTO access_log (timestamp, actor, action, detail) VALUES (?, ?, ?, ?)",
                 (_now_iso(), actor, action, detail))


def _evidence_url(filename):
    if not filename:
        return None
    from flask import has_request_context
    base = request.host_url.rstrip("/") if has_request_context() else "http://127.0.0.1:5000"
    return base + "/evidence/" + filename


ALERT_COLUMNS = "id, first_seen, last_seen, seen_count, snapshot_file, status, note, decided_by, decided_at, pass_id"
PASS_COLUMNS = "id, name, reason, area, face_file, valid_from, valid_until, created_by, created_at, revoked"


def _alert_dict(row):
    return {"id": row[0], "firstSeen": row[1], "lastSeen": row[2], "seenCount": row[3],
            "snapshotUrl": _evidence_url(row[4]), "status": row[5], "note": row[6],
            "decidedBy": row[7], "decidedAt": row[8], "passId": row[9]}


def _pass_status(valid_from, valid_until, revoked):
    now = _now_iso()
    if revoked:
        return "REVOKED"
    if now < valid_from:
        return "UPCOMING"
    if now > valid_until:
        return "EXPIRED"
    return "ACTIVE"


def _pass_dict(row):
    return {"id": row[0], "name": row[1], "reason": row[2], "area": row[3], "photoUrl": _photo_url(row[4]),
            "validFrom": row[5], "validUntil": row[6], "createdBy": row[7], "createdAt": row[8],
            "status": _pass_status(row[5], row[6], row[9])}


def _faces_in_frame(frame, max_faces=5):
    """Returns ([(feature, face_box), ...], frame_used). Raises FaceUnavailable if the models cannot run."""
    detector, recognizer = _get_face_models()
    height, width = frame.shape[:2]
    scale = FACE_MAX_SIDE / float(max(height, width))
    if scale < 1:
        frame = cv2.resize(frame, (max(1, int(width * scale)), max(1, int(height * scale))),
                           interpolation=cv2.INTER_AREA)
        height, width = frame.shape[:2]
    found = []
    with _face_lock:
        detector.setInputSize((width, height))
        _, faces = detector.detect(frame)
        if faces is None:
            return found, frame
        for face in sorted(faces, key=lambda f: -float(f[2]) * float(f[3]))[:max_faces]:
            if min(float(face[2]), float(face[3])) < FACE_MIN_SIZE:
                continue
            found.append((recognizer.feature(recognizer.alignCrop(frame, face)), face))
    return found, frame


def _load_known_faces(conn):
    """Everyone the site camera should recognise: enrolled workers and visitor passes (active or not)."""
    known = []
    for worker_id, name, feature in conn.execute(
            "SELECT worker_id, name, face_feature FROM workers WHERE face_feature IS NOT NULL AND face_feature != ''"):
        known.append(("WORKER", worker_id, name, feature, True))
    for pass_id, name, feature, valid_from, valid_until, revoked in conn.execute(
            "SELECT id, name, face_feature, valid_from, valid_until, revoked FROM visitor_passes"):
        known.append(("PASS", pass_id, name, feature, _pass_status(valid_from, valid_until, revoked) == "ACTIVE"))
    return known


def _classify_face(feature, known):
    """Returns ("KNOWN", name) or ("UNKNOWN", note). A match with an expired or revoked pass is unknown."""
    note = None
    for kind, ident, name, stored, active in known:
        if _face_score(stored, feature) >= FACE_MATCH_THRESHOLD:
            if active:
                return "KNOWN", name
            note = "Expired or revoked pass: %s" % name
    return "UNKNOWN", note


def _alert_payload(conn, alert_id):
    row = conn.execute("SELECT %s FROM access_alerts WHERE id = ?" % ALERT_COLUMNS, (alert_id,)).fetchone()
    return _alert_dict(row)


def _handle_unknown_face(conn, feature, frame, face, note):
    now = _now_iso()
    cutoff = (datetime.now() - timedelta(hours=ACCESS_MEMORY_HOURS)).isoformat(timespec="seconds")
    rows = conn.execute("SELECT id, face_feature, status, last_notified, seen_count FROM access_alerts "
                        "WHERE last_seen >= ? AND status IN ('PENDING', 'DENIED')", (cutoff,)).fetchall()
    for alert_id, stored, status, last_notified, seen_count in rows:
        if stored and _face_score(stored, feature) >= FACE_MATCH_THRESHOLD:
            conn.execute("UPDATE access_alerts SET last_seen = ?, seen_count = ? WHERE id = ?",
                         (now, seen_count + 1, alert_id))
            quiet_for = (datetime.now() - datetime.fromisoformat(last_notified)).total_seconds() if last_notified else 1e9
            if status == "DENIED" and quiet_for >= ACCESS_REALERT_SECONDS:
                conn.execute("UPDATE access_alerts SET last_notified = ? WHERE id = ?", (now, alert_id))
                _log_access(conn, "SYSTEM", "DENIED_PERSON_SEEN_AGAIN", "Alert %s" % alert_id)
                conn.commit()
                socketio.emit("unknown_face", dict(_alert_payload(conn, alert_id), repeat=True))
            else:
                conn.commit()
            return
    x, y, w, h = [int(float(v)) for v in face[:4]]
    margin_x, margin_y = int(w * 0.6), int(h * 0.6)
    crop = frame[max(0, y - margin_y):y + h + margin_y, max(0, x - margin_x):x + w + margin_x]
    snapshot = None
    if crop.size:
        os.makedirs(EVIDENCE_DIR, exist_ok=True)
        snapshot = "access_%s.jpg" % uuid.uuid4().hex[:12]
        cv2.imwrite(os.path.join(EVIDENCE_DIR, snapshot), crop)
    alert_id = _next_id(conn, "access_alerts", "id", "AA")
    conn.execute("INSERT INTO access_alerts (id, first_seen, last_seen, last_notified, seen_count, snapshot_file, "
                 "face_feature, status, note, camera_id) VALUES (?, ?, ?, ?, 1, ?, ?, 'PENDING', ?, ?)",
                 (alert_id, now, now, now, snapshot, _feature_to_json(feature), note, WEBCAM_CAMERA_ID))
    _log_access(conn, "SYSTEM", "UNKNOWN_FACE_ALERT", "Alert %s%s" % (alert_id, (" - " + note) if note else ""))
    conn.commit()
    socketio.emit("unknown_face", _alert_payload(conn, alert_id))


def access_check_frame(frame):
    """One pass over a camera frame. Returns the number of usable faces seen."""
    faces, scaled = _faces_in_frame(frame)
    _set_access_status(running=True, message="Watching the site camera", lastCheck=_now_iso(), facesInView=len(faces))
    if not faces:
        return 0
    conn = sqlite3.connect(DB_PATH)
    try:
        known = _load_known_faces(conn)
        for feature, face in faces:
            verdict, note = _classify_face(feature, known)
            if verdict == "UNKNOWN":
                _handle_unknown_face(conn, feature, scaled, face, note)
    finally:
        conn.close()
    return len(faces)


def access_watcher_loop():
    print("[Access Watcher] Starting unknown-face watcher...")
    while True:
        try:
            frame = get_latest_frame()
            if frame is None or not camera_is_online():
                _set_access_status(running=False, message="Waiting for the camera", facesInView=0)
                time.sleep(2)
                continue
            access_check_frame(frame)
        except FaceUnavailable as err:
            _set_access_status(running=False, message="Face recognition unavailable: %s" % err, facesInView=0)
            time.sleep(15)
            continue
        except Exception as err:
            print("[Access Watcher] Error: %s" % err)
            time.sleep(2)
        time.sleep(ACCESS_CHECK_INTERVAL_SECONDS)


def _parse_hours(value):
    try:
        hours = float(value) if value not in (None, "") else float(ACCESS_DEFAULT_PASS_HOURS)
    except (TypeError, ValueError):
        return None
    return hours if 0.25 <= hours <= ACCESS_PASS_MAX_HOURS else None


def _insert_pass(conn, name, reason, area, face_file, feature_json, hours, created_by):
    now = datetime.now()
    pass_id = _next_id(conn, "visitor_passes", "id", "VP")
    valid_until = (now + timedelta(hours=hours)).isoformat(timespec="seconds")
    conn.execute("INSERT INTO visitor_passes (id, name, reason, area, face_file, face_feature, valid_from, "
                 "valid_until, created_by, created_at, revoked) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)",
                 (pass_id, name, reason, area, face_file, feature_json, now.isoformat(timespec="seconds"),
                  valid_until, created_by, now.isoformat(timespec="seconds")))
    return pass_id, valid_until


@app.route("/api/v1/access/status", methods=["GET"])
@require_role("ADMIN")
def access_get_status():
    with access_status_lock:
        watcher = dict(access_status)
    conn = sqlite3.connect(DB_PATH)
    pending = conn.execute("SELECT COUNT(*) FROM access_alerts WHERE status = 'PENDING'").fetchone()[0]
    conn.close()
    return jsonify({"watcher": watcher, "pending": pending})


@app.route("/api/v1/access/alerts", methods=["GET"])
@require_role("ADMIN")
def access_list_alerts():
    status = _clean(request.args.get("status"), 10).upper()
    conn = sqlite3.connect(DB_PATH)
    if status in ("PENDING", "APPROVED", "DENIED"):
        rows = conn.execute("SELECT %s FROM access_alerts WHERE status = ? ORDER BY last_seen DESC LIMIT 200"
                            % ALERT_COLUMNS, (status,)).fetchall()
    else:
        rows = conn.execute("SELECT %s FROM access_alerts ORDER BY last_seen DESC LIMIT 200" % ALERT_COLUMNS).fetchall()
    conn.close()
    return jsonify([_alert_dict(r) for r in rows])


@app.route("/api/v1/access/alerts/<alert_id>/approve", methods=["POST"])
@require_role("ADMIN")
def access_approve(alert_id):
    data = request.get_json(silent=True) or {}
    name = _clean(data.get("name"))
    if not name:
        return jsonify({"error": "Enter the visitor's name before approving."}), 400
    hours = _parse_hours(data.get("hours"))
    if hours is None:
        return jsonify({"error": "Access time must be between 15 minutes and 14 days."}), 400
    conn = sqlite3.connect(DB_PATH)
    try:
        row = conn.execute("SELECT status, face_feature, snapshot_file FROM access_alerts WHERE id = ?",
                           (alert_id,)).fetchone()
        if row is None:
            return jsonify({"error": "Alert not found."}), 404
        if row[0] == "APPROVED":
            return jsonify({"error": "This alert is already approved."}), 409
        if not row[1]:
            return jsonify({"error": "This alert has no face data to approve."}), 400
        face_file = None
        if row[2]:
            image = cv2.imread(os.path.join(EVIDENCE_DIR, row[2]))
            if image is not None:
                face_file = _write_profile_jpeg(image)
        actor = g.user["name"]
        pass_id, valid_until = _insert_pass(conn, name, _clean(data.get("reason"), 200),
                                            _clean(data.get("area"), 100), face_file, row[1], hours, actor)
        conn.execute("UPDATE access_alerts SET status = 'APPROVED', decided_by = ?, decided_at = ?, pass_id = ? "
                     "WHERE id = ?", (actor, _now_iso(), pass_id, alert_id))
        _log_access(conn, actor, "APPROVED", "Alert %s: %s allowed until %s (pass %s)"
                    % (alert_id, name, valid_until, pass_id))
        conn.commit()
    finally:
        conn.close()
    socketio.emit("access_update", {"alertId": alert_id})
    return jsonify({"passId": pass_id, "validUntil": valid_until})


@app.route("/api/v1/access/alerts/<alert_id>/deny", methods=["POST"])
@require_role("ADMIN")
def access_deny(alert_id):
    data = request.get_json(silent=True) or {}
    note = _clean(data.get("note"), 200)
    conn = sqlite3.connect(DB_PATH)
    try:
        row = conn.execute("SELECT status FROM access_alerts WHERE id = ?", (alert_id,)).fetchone()
        if row is None:
            return jsonify({"error": "Alert not found."}), 404
        if row[0] == "APPROVED":
            return jsonify({"error": "This alert was approved. Revoke the visitor pass instead."}), 409
        actor = g.user["name"]
        conn.execute("UPDATE access_alerts SET status = 'DENIED', decided_by = ?, decided_at = ?, "
                     "note = COALESCE(NULLIF(?, ''), note), last_notified = ? WHERE id = ?",
                     (actor, _now_iso(), note, _now_iso(), alert_id))
        _log_access(conn, actor, "DENIED", "Alert %s%s" % (alert_id, (": " + note) if note else ""))
        conn.commit()
    finally:
        conn.close()
    socketio.emit("access_update", {"alertId": alert_id})
    return jsonify({"id": alert_id, "status": "DENIED"})


@app.route("/api/v1/access/passes", methods=["GET"])
@require_role("ADMIN")
def access_list_passes():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT %s FROM visitor_passes ORDER BY created_at DESC LIMIT 200" % PASS_COLUMNS).fetchall()
    conn.close()
    return jsonify([_pass_dict(r) for r in rows])


@app.route("/api/v1/access/passes", methods=["POST"])
@require_role("ADMIN")
def access_create_pass():
    form = request.form
    name = _clean(form.get("name"))
    if not name:
        return jsonify({"error": "The visitor's name is required."}), 400
    hours = _parse_hours(form.get("hours"))
    if hours is None:
        return jsonify({"error": "Access time must be between 15 minutes and 14 days."}), 400
    image, problem = _read_upload_image(request.files.get("photo"))
    if problem:
        return jsonify({"error": problem[0]}), problem[1]
    feature, problem = _enrollment_feature(image)
    if problem:
        return jsonify({"error": problem[0]}), problem[1]
    face_file = _write_profile_jpeg(image)
    conn = sqlite3.connect(DB_PATH)
    try:
        actor = g.user["name"]
        pass_id, valid_until = _insert_pass(conn, name, _clean(form.get("reason"), 200), _clean(form.get("area"), 100),
                                            face_file, _feature_to_json(feature), hours, actor)
        _log_access(conn, actor, "PASS_CREATED", "%s (pass %s) allowed until %s" % (name, pass_id, valid_until))
        conn.commit()
    finally:
        conn.close()
    socketio.emit("access_update", {"passId": pass_id})
    return jsonify({"id": pass_id, "validUntil": valid_until}), 201


@app.route("/api/v1/access/passes/<pass_id>/revoke", methods=["POST"])
@require_role("ADMIN")
def access_revoke_pass(pass_id):
    conn = sqlite3.connect(DB_PATH)
    try:
        row = conn.execute("SELECT name, revoked FROM visitor_passes WHERE id = ?", (pass_id,)).fetchone()
        if row is None:
            return jsonify({"error": "Pass not found."}), 404
        conn.execute("UPDATE visitor_passes SET revoked = 1 WHERE id = ?", (pass_id,))
        _log_access(conn, g.user["name"], "PASS_REVOKED", "%s (pass %s)" % (row[0], pass_id))
        conn.commit()
    finally:
        conn.close()
    socketio.emit("access_update", {"passId": pass_id})
    return jsonify({"id": pass_id, "status": "REVOKED"})


@app.route("/api/v1/access/log", methods=["GET"])
@require_role("ADMIN")
def access_get_log():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT id, timestamp, actor, action, detail FROM access_log ORDER BY id DESC LIMIT 300").fetchall()
    conn.close()
    return jsonify([{"id": r[0], "timestamp": r[1], "actor": r[2], "action": r[3], "detail": r[4]} for r in rows])


''' + '''@app.route("/health", methods=["GET"])''')

edit("start the watcher",
     '''    webcam_thread.start()
''',
     '''    webcam_thread.start()
    access_thread = threading.Thread(target=access_watcher_loop, daemon=True)
    access_thread.start()
''')


def main():
    if not os.path.exists(APP_PATH):
        sys.exit("Could not find app.py next to this script. Save patch_access_backend.py in the "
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

    if "def access_watcher_loop" in text:
        print("app.py already has this patch. Nothing to do.")
        return
    if "def enroll_worker_face" not in text:
        sys.exit("app.py does not have the face registration patch. Run patch_face_backend.py first.")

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
    print("Done. Backup saved as app.py.before_access.bak")
    print("Now restart the backend:  py app.py")


if __name__ == "__main__":
    main()
