"""
Face-registration patch for the SafeSite.AI backend (app.py).

New rules:
  - A worker can only create a login after an Admin has added them to the roster WITH a face photo.
  - The worker registers with their Worker ID + a live selfie. The selfie must match the enrolled photo.
  - The account is linked to that worker and takes the worker's name. One account per worker.
  - Admin sign-up is unchanged (admin code + profile photo).

What it changes in app.py:
  workers.face_file / workers.face_feature   new columns (existing workers are kept, with no face yet)
  POST /api/v1/workers                       now also accepts a face photo (multipart)
  POST /api/v1/workers/<id>/face             Admin: enroll or replace a worker's face photo
  GET  /api/v1/workers                       now includes faceEnrolled
  DELETE /api/v1/workers/<id>                also deletes the stored face photo
  POST /api/v1/auth/register                 face check for workers

Face matching uses OpenCV's built-in YuNet (detector) and SFace (recognizer). Both run on this computer.
They need two model files in a "models" folder next to app.py (see the setup steps).

How to run (backend stopped, script saved next to app.py):
    py patch_face_backend.py

A backup is saved as app.py.before_face.bak. If any edit does not match, nothing is changed.
"""
import codecs
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP_PATH = os.path.join(HERE, "app.py")
BACKUP_PATH = os.path.join(HERE, "app.py.before_face.bak")

EDITS = []      # (name, old, new): exact single replacement
BLOCKS = []     # (name, start, end, new): replace everything from start up to (not including) end


def edit(name, old, new):
    EDITS.append((name, old, new))


def block(name, start, end, new):
    BLOCKS.append((name, start, end, new))


edit("database: face columns",
     '''    os.makedirs(PROFILE_DIR, exist_ok=True)
    seed_workers_and_users(conn)''',
     '''    # Upgrade databases created before face enrollment existed
    for column in ("face_file", "face_feature"):
        try:
            conn.execute("ALTER TABLE workers ADD COLUMN %s TEXT" % column)
        except sqlite3.OperationalError:
            pass  # column already exists
    os.makedirs(PROFILE_DIR, exist_ok=True)
    seed_workers_and_users(conn)''')

edit("worker list: faceEnrolled lookup",
     '''    workers_list = []
    for worker_id, info in WORKER_INFO.items():''',
     '''    face_conn = sqlite3.connect(DB_PATH)
    face_enrolled_ids = {r[0] for r in face_conn.execute(
        "SELECT worker_id FROM workers WHERE face_feature IS NOT NULL AND face_feature != ''")}
    face_conn.close()

    workers_list = []
    for worker_id, info in WORKER_INFO.items():''')

edit("worker list: faceEnrolled field",
     '''            "assignedZone": info["zone"]
        })''',
     '''            "assignedZone": info["zone"],
            "faceEnrolled": worker_id in face_enrolled_ids
        })''')

block("workers: add with face, enroll face",
      '''@app.route("/api/v1/workers", methods=["POST"])
@require_role("ADMIN")
def add_worker():''',
      '''@app.route("/api/v1/workers/<worker_id>", methods=["PUT"])''',
      '''# ---------------------------------------------------------------------------------------------
# Face recognition (OpenCV YuNet detector + SFace recognizer, both run locally)
# ---------------------------------------------------------------------------------------------
FACE_MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
YUNET_PATH = os.path.join(FACE_MODEL_DIR, "face_detection_yunet_2023mar.onnx")
SFACE_PATH = os.path.join(FACE_MODEL_DIR, "face_recognition_sface_2021dec.onnx")
FACE_MATCH_THRESHOLD = float(os.environ.get("SAFESITE_FACE_THRESHOLD", "0.363"))  # cosine, SFace default
FACE_MAX_SIDE = 960       # larger photos are shrunk before detection
FACE_MIN_SIZE = 60        # smallest usable face, in pixels, after shrinking
FACE_PROBLEMS = {
    "no_face": "No face was found in the photo. Use a clear, front-facing photo with good light.",
    "multiple_faces": "More than one face was found. Use a photo with only one person in it.",
    "small_face": "The face is too small or too far away. Move closer and try again.",
}
_face_lock = threading.Lock()
_face_models = {}


class FaceUnavailable(Exception):
    """Face recognition cannot run on this machine. The message says why and what to do."""


def _get_face_models():
    if _face_models:
        return _face_models["detector"], _face_models["recognizer"]
    if not (hasattr(cv2, "FaceDetectorYN") and hasattr(cv2, "FaceRecognizerSF")):
        raise FaceUnavailable("This OpenCV version has no face recognition. "
                              "Run: py -m pip install --upgrade opencv-python")
    for path in (YUNET_PATH, SFACE_PATH):
        if not os.path.exists(path):
            raise FaceUnavailable("Face model file missing: %s. Put it in the models folder next to app.py."
                                  % os.path.basename(path))
    try:
        _face_models["detector"] = cv2.FaceDetectorYN.create(YUNET_PATH, "", (320, 320), 0.8, 0.3, 5000)
        _face_models["recognizer"] = cv2.FaceRecognizerSF.create(SFACE_PATH, "")
    except Exception as err:
        _face_models.clear()
        raise FaceUnavailable("Could not load the face models (OpenCV %s). If OpenCV is older than 4.8, run: "
                              "py -m pip install --upgrade opencv-python. Details: %s" % (cv2.__version__, err))
    return _face_models["detector"], _face_models["recognizer"]


def _face_feature(image, require_single=False):
    """Returns (feature, None) for the largest face in the image, or (None, reason)."""
    detector, recognizer = _get_face_models()
    height, width = image.shape[:2]
    scale = FACE_MAX_SIDE / float(max(height, width))
    if scale < 1:
        image = cv2.resize(image, (max(1, int(width * scale)), max(1, int(height * scale))),
                           interpolation=cv2.INTER_AREA)
        height, width = image.shape[:2]
    with _face_lock:
        detector.setInputSize((width, height))
        _, faces = detector.detect(image)
        if faces is None or len(faces) == 0:
            return None, "no_face"
        if require_single and len(faces) > 1:
            return None, "multiple_faces"
        face = max(faces, key=lambda f: float(f[2]) * float(f[3]))
        if min(float(face[2]), float(face[3])) < FACE_MIN_SIZE:
            return None, "small_face"
        feature = recognizer.feature(recognizer.alignCrop(image, face))
    return feature, None


def _feature_to_json(feature):
    return json.dumps([round(float(x), 6) for x in np.asarray(feature).flatten()])


def _face_score(stored_json, probe):
    """Cosine similarity between a stored face and a new one. Higher is more alike."""
    _, recognizer = _get_face_models()
    stored = np.array(json.loads(stored_json), dtype=np.float32).reshape(1, -1)
    with _face_lock:
        return float(recognizer.match(stored, np.asarray(probe, dtype=np.float32).reshape(1, -1),
                                      cv2.FaceRecognizerSF_FR_COSINE))


def _read_upload_image(photo):
    """Returns (image, None) or (None, (message, status))."""
    if photo is None or not photo.filename:
        return None, ("A photo is required.", 400)
    raw = photo.read(MAX_PHOTO_BYTES + 1)
    if len(raw) > MAX_PHOTO_BYTES:
        return None, ("The photo must be 3 MB or smaller.", 413)
    image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        return None, ("That file is not a valid image. Use a JPG, PNG or WebP photo.", 400)
    return image, None


def _enrollment_feature(image):
    """Face feature for enrolling a worker. Returns (feature, None) or (None, (message, status))."""
    try:
        feature, reason = _face_feature(image, require_single=True)
    except FaceUnavailable as err:
        return None, (str(err), 503)
    if feature is None:
        return None, (FACE_PROBLEMS[reason], 400)
    return feature, None


def _write_profile_jpeg(image):
    """Shrinks the image to 400 px and saves it as a JPEG in the profiles folder. Returns the file name."""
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


def _remove_profile_file(filename):
    if filename and os.path.basename(filename) == filename:
        try:
            os.remove(os.path.join(PROFILE_DIR, filename))
        except OSError:
            pass


@app.route("/api/v1/workers", methods=["POST"])
@require_role("ADMIN")
def add_worker():
    data = request.form if request.mimetype == "multipart/form-data" else (request.get_json(silent=True) or {})
    name = _clean(data.get("name"))
    if not name:
        return jsonify({"error": "Worker name is required."}), 400
    zone = _clean(data.get("assignedZone") or data.get("zone")) or "Unassigned Zone"
    role = _clean(data.get("role")) or "Worker"

    image = feature = None
    photo = request.files.get("photo")
    if photo is not None and photo.filename:
        image, problem = _read_upload_image(photo)
        if problem:
            return jsonify({"error": problem[0]}), problem[1]
        feature, problem = _enrollment_feature(image)
        if problem:
            return jsonify({"error": problem[0]}), problem[1]

    conn = sqlite3.connect(DB_PATH)
    worker_id = _clean(data.get("id"), 10).upper() or _next_id(conn, "workers", "worker_id", "W")
    if conn.execute("SELECT 1 FROM workers WHERE worker_id = ?", (worker_id,)).fetchone():
        conn.close()
        return jsonify({"error": "Worker ID %s already exists." % worker_id}), 409
    face_file = _write_profile_jpeg(image) if image is not None else None
    conn.execute("INSERT INTO workers (worker_id, name, zone, role, face_file, face_feature) "
                 "VALUES (?, ?, ?, ?, ?, ?)",
                 (worker_id, name, zone, role, face_file,
                  _feature_to_json(feature) if feature is not None else None))
    conn.commit()
    reload_worker_info(conn)
    conn.close()
    return jsonify({"id": worker_id, "name": name, "role": role, "assignedZone": zone,
                    "faceEnrolled": feature is not None}), 201


@app.route("/api/v1/workers/<worker_id>/face", methods=["POST"])
@require_role("ADMIN")
def enroll_worker_face(worker_id):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT face_file FROM workers WHERE worker_id = ?", (worker_id,)).fetchone()
    if row is None:
        conn.close()
        return jsonify({"error": "Worker %s not found." % worker_id}), 404
    image, problem = _read_upload_image(request.files.get("photo"))
    if problem:
        conn.close()
        return jsonify({"error": problem[0]}), problem[1]
    feature, problem = _enrollment_feature(image)
    if problem:
        conn.close()
        return jsonify({"error": problem[0]}), problem[1]
    face_file = _write_profile_jpeg(image)
    conn.execute("UPDATE workers SET face_file = ?, face_feature = ? WHERE worker_id = ?",
                 (face_file, _feature_to_json(feature), worker_id))
    conn.commit()
    conn.close()
    _remove_profile_file(row[0])
    return jsonify({"id": worker_id, "faceEnrolled": True})


''')

block("workers: delete also removes the face photo",
      '''@app.route("/api/v1/workers/<worker_id>", methods=["DELETE"])''',
      '''@app.route("/api/v1/users", methods=["GET"])''',
      '''@app.route("/api/v1/workers/<worker_id>", methods=["DELETE"])
@require_role("ADMIN")
def delete_worker(worker_id):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT face_file FROM workers WHERE worker_id = ?", (worker_id,)).fetchone()
    if row is None:
        conn.close()
        return jsonify({"error": "Worker %s not found." % worker_id}), 404
    conn.execute("DELETE FROM workers WHERE worker_id = ?", (worker_id,))
    conn.execute("UPDATE users SET worker_id = NULL WHERE worker_id = ?", (worker_id,))
    conn.commit()
    reload_worker_info(conn)
    conn.close()
    _remove_profile_file(row[0])
    return jsonify({"deleted": worker_id})


''')

block("registration: workers need a matching face",
      '''@app.route("/api/v1/auth/register", methods=["POST"])
def auth_register():''',
      '''@app.route("/profiles/<filename>")''',
      '''@app.route("/api/v1/auth/register", methods=["POST"])
def auth_register():
    form = request.form
    email = _clean(form.get("email"), 120).lower()
    password = str(form.get("password") or "")
    role = _clean(form.get("role"), 10).upper() or "USER"
    admin_code = str(form.get("adminCode") or "")
    worker_id = _clean(form.get("workerId"), 10).upper()
    name = _clean(form.get("name"))

    if not email or "@" not in email or "." not in email.split("@")[-1]:
        return jsonify({"error": "A valid email is required."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400
    if role not in REGISTER_ROLES:
        return jsonify({"error": "Role must be ADMIN or USER."}), 400
    if role == "ADMIN":
        if not name:
            return jsonify({"error": "A name is required."}), 400
        if not hmac.compare_digest(admin_code.encode("utf-8"), ADMIN_REGISTRATION_CODE.encode("utf-8")):
            return jsonify({"error": "Incorrect admin code."}), 403
    elif not worker_id:
        return jsonify({"error": "Enter your Worker ID."}), 400

    image, problem = _read_upload_image(request.files.get("photo"))
    if problem:
        message = problem[0]
        if role == "USER" and message == "A photo is required.":
            message = "A live photo of your face is required."
        return jsonify({"error": message}), problem[1]

    conn = sqlite3.connect(DB_PATH)
    try:
        if conn.execute("SELECT 1 FROM users WHERE lower(email) = ?", (email,)).fetchone():
            return jsonify({"error": "An account with this email already exists."}), 409

        linked_worker = None
        if role == "USER":
            worker = conn.execute("SELECT name, face_feature FROM workers WHERE worker_id = ?",
                                  (worker_id,)).fetchone()
            if worker is None:
                return jsonify({"error": "No worker with that ID. Ask an Admin to register you first."}), 404
            if not worker[1]:
                return jsonify({"error": "Your face has not been enrolled yet. "
                                         "Ask an Admin to add your photo on the Workers page."}), 403
            if conn.execute("SELECT 1 FROM users WHERE worker_id = ?", (worker_id,)).fetchone():
                return jsonify({"error": "This worker already has an account. Please sign in."}), 409
            try:
                probe, reason = _face_feature(image)
            except FaceUnavailable as err:
                return jsonify({"error": str(err)}), 503
            if probe is None:
                return jsonify({"error": FACE_PROBLEMS[reason]}), 400
            if _face_score(worker[1], probe) < FACE_MATCH_THRESHOLD:
                return jsonify({"error": "Your face does not match the photo enrolled for this Worker ID. "
                                         "Look straight at the camera in good light and try again."}), 403
            linked_worker = worker_id
            name = worker[0]

        photo_file = _write_profile_jpeg(image)
        if photo_file is None:
            return jsonify({"error": "Could not save the photo. Please try again."}), 500
        user_id = _next_id(conn, "users", "id", "U")
        try:
            conn.execute("INSERT INTO users (id, email, name, password_hash, role, worker_id, photo_file) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (user_id, email, name, generate_password_hash(password), role, linked_worker, photo_file))
            conn.commit()
        except sqlite3.IntegrityError:  # same email registered at the same moment
            _remove_profile_file(photo_file)
            return jsonify({"error": "An account with this email already exists."}), 409
    finally:
        conn.close()

    user = _user_dict((user_id, email, name, role, linked_worker), photo_file)
    return jsonify({"token": token_serializer.dumps({"uid": user_id}), "user": user}), 201


''')


def main():
    if not os.path.exists(APP_PATH):
        sys.exit("Could not find app.py next to this script. Save patch_face_backend.py in the "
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

    if "def enroll_worker_face" in text:
        print("app.py already has this patch. Nothing to do.")
        return
    if "def auth_register" not in text:
        sys.exit("app.py does not have the earlier registration patch. Run patch_register_backend.py first.")

    problems = []
    for name, old, new in EDITS:
        found = text.count(old)
        if found != 1:
            problems.append("  - %s: expected 1 match, found %d" % (name, found))
    for name, start, end, new in BLOCKS:
        if text.count(start) != 1:
            problems.append("  - %s: start not found exactly once" % name)
        elif text.count(end) != 1 or text.find(end) < text.find(start):
            problems.append("  - %s: end not found exactly once after the start" % name)
    if problems:
        print("No changes were made. These edits did not match your app.py:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    for name, old, new in EDITS:
        text = text.replace(old, new)
        print("  applied: " + name)
    for name, start, end, new in BLOCKS:
        i = text.find(start)
        j = text.find(end)
        text = text[:i] + new + text[j:]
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
    print("Done. Backup saved as app.py.before_face.bak")
    print("Next: put the two face model files in the models folder, then restart the backend: py app.py")


if __name__ == "__main__":
    main()
