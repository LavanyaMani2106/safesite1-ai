import cv2
import threading
import time
from flask import Flask, request, jsonify, send_from_directory, Response
from flask_cors import CORS
from flask_socketio import SocketIO
from ultralytics import YOLO
import sqlite3
import uuid
import os
import json
from datetime import datetime, timedelta
from functools import wraps
from flask import g
from itsdangerous import URLSafeTimedSerializer, BadSignature
from werkzeug.security import generate_password_hash, check_password_hash
import hmac
import numpy as np

app = Flask(__name__)
CORS(app)  # allow frontend (localhost:3000) to call this API
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")


def _guarded(fn, roles, head_only):
    """Sign-in check used by require_role / require_head. current_user is looked up when a request arrives,
    so these decorators can be used by routes defined anywhere in the file."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if user is None:
            return jsonify({"error": "Please sign in."}), 401
        if head_only and not user.get("isHead"):
            return jsonify({"error": "Only the Admin Head can do this."}), 403
        if roles and user["role"] not in roles:
            return jsonify({"error": "You do not have permission to do this."}), 403
        g.user = user
        return fn(*args, **kwargs)
    return wrapper


def require_role(*roles):
    """Allow only signed-in people; with roles given, only people holding one of those roles."""
    def decorator(fn):
        return _guarded(fn, roles, False)
    return decorator


def require_head(fn):
    """Only the one Admin Head may use this route."""
    return _guarded(fn, None, True)

model = YOLO("best.pt")

RISK_LEVELS = {
    "NO_HELMET": "HIGH",
    "NO_VEST": "MEDIUM",
    "RESTRICTED_ZONE": "CRITICAL"
}

CAMERA_ID = "CAM01"
PERSON_DEDUPE_IOU = 0.35
DB_PATH = "violations.db"
EVIDENCE_DIR = "evidence"
WEBCAM_CAMERA_ID = "CAM01-WEBCAM"
WEBCAM_CAPTURE_INTERVAL_SECONDS = 8
WEBCAM_COOLDOWN_SECONDS = 120  # 2 minutes
last_logged = {}  # (worker_id, violation_type) -> last logged datetime

# Restricted zone, defined as a fraction of the frame (x1, y1, x2, y2), each 0.0-1.0.
RESTRICTED_ZONE_NORM = (0.0, 0.0, 0.33, 1.0)
RESTRICTED_ZONE_OVERLAP_THRESHOLD = 0.30  # fraction of the person's box that must be inside the zone

# Simple worker lookup — edit/add entries as needed for your demo
WORKER_INFO = {
    "W001": {"name": "Ramesh Kumar", "zone": "Zone A - Foundation", "role": "Foundation Worker"},
    "W002": {"name": "Suresh Patel", "zone": "Zone B - Structure", "role": "Steel Erector"},
    "W003": {"name": "Anil Sharma", "zone": "Zone C - Scaffolding", "role": "Scaffolder"},
    "W004": {"name": "Vikram Singh", "zone": "Zone A - Foundation", "role": "Site Supervisor"},
    "W005": {"name": "Manoj Yadav", "zone": "Zone D - Electrical", "role": "Electrician"},
}


def get_worker_info(worker_id):
    return WORKER_INFO.get(worker_id, {"name": f"Unknown ({worker_id})", "zone": "Unassigned Zone"})


def calculate_site_safety_score(total_violations, total_workers):
    """Site score = 100 - (violations per worker x 15), never below 0."""
    return round(max(0.0, 100 - (total_violations / max(total_workers, 1)) * 15), 1)


SCORE_WINDOW_DAYS = 30   # scores, analytics and reports count only this many recent days
EVIDENCE_KEEP_DAYS = 30  # evidence photos older than this are deleted


def window_start():
    """ISO timestamp where the scoring window begins (violation timestamps are stored as ISO text)."""
    return (datetime.now() - timedelta(days=SCORE_WINDOW_DAYS)).isoformat()


VIOLATION_ALERT_TEXT = {
    "NO_HELMET": ("No Helmet Detected", "detected without a helmet"),
    "NO_VEST": ("No Safety Vest", "detected without a safety vest"),
    "RESTRICTED_ZONE": ("Restricted Zone Ingress", "entered a restricted zone"),
    "HAZARD_PROXIMITY": ("Hazard Proximity", "detected near a hazard"),
    "UNAUTHORIZED_ACCESS": ("Unauthorized Access", "detected in an unauthorized area"),
}


def build_alert_from_row(row):
    """row = (id, timestamp, worker_id, worker_name, violation_type, risk_level,
              status, location, camera_id, evidence_image_url, notes)"""
    (vio_id, timestamp, worker_id, worker_name, violation_type, risk_level,
     status, location, camera_id, evidence_image_url, notes) = row

    title, phrase = VIOLATION_ALERT_TEXT.get(
        violation_type, (violation_type.replace("_", " ").title(), "flagged")
    )

    return {
        "id": vio_id,
        "timestamp": timestamp,
        "workerId": worker_id,
        "workerName": worker_name,
        "title": title,
        "description": f"{worker_name} was {phrase} in {location}.",
        "riskLevel": risk_level,
        "cameraId": camera_id,
        "location": location,
        "isResolved": status == "RESOLVED",
    }


def init_db():
    os.makedirs(EVIDENCE_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS violations (
            id TEXT PRIMARY KEY,
            timestamp TEXT,
            worker_id TEXT,
            worker_name TEXT,
            violation_type TEXT,
            risk_level TEXT,
            status TEXT DEFAULT 'OPEN',
            location TEXT,
            camera_id TEXT,
            evidence_image_url TEXT,
            notes TEXT,
            confidence REAL
        )
    """)
    # Upgrade databases created before the confidence column existed
    try:
        conn.execute("ALTER TABLE violations ADD COLUMN confidence REAL")
    except sqlite3.OperationalError:
        pass  # column already exists
    conn.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id TEXT PRIMARY KEY,
            generated_at TEXT,
            site_name TEXT,
            date_range TEXT,
            total_workers_audited INTEGER,
            total_violations INTEGER,
            resolved_violations INTEGER,
            site_safety_score REAL,
            critical_incidents INTEGER,
            top_violations TEXT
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
            worker_id TEXT,
            photo_file TEXT
        )
    """)
    # Upgrade databases created before profile photos existed
    try:
        conn.execute("ALTER TABLE users ADD COLUMN photo_file TEXT")
    except sqlite3.OperationalError:
        pass  # column already exists
    # Upgrade databases created before face enrollment existed
    for column in ("face_file", "face_feature"):
        try:
            conn.execute("ALTER TABLE workers ADD COLUMN %s TEXT" % column)
        except sqlite3.OperationalError:
            pass  # column already exists
    conn.execute("""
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
    for table, column, definition in (("users", "is_head", "INTEGER NOT NULL DEFAULT 0"),
                                      ("users", "active", "INTEGER NOT NULL DEFAULT 1"),
                                      ("workers", "access_until", "TEXT")):
        try:
            conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, column, definition))
        except sqlite3.OperationalError:
            pass  # column already exists
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_admin_head ON users(is_head) WHERE is_head = 1")
    os.makedirs(PROFILE_DIR, exist_ok=True)
    seed_workers_and_users(conn)
    # Exactly one Admin Head. An existing database gets one: the admin with ADMIN_HEAD_EMAIL, else the oldest admin.
    if not conn.execute("SELECT 1 FROM users WHERE is_head = 1").fetchone():
        conn.execute("UPDATE users SET is_head = 1 WHERE id = (SELECT id FROM users WHERE role = 'ADMIN' "
                     "ORDER BY (lower(email) = ?) DESC, id LIMIT 1)", (ADMIN_HEAD_EMAIL,))
    # Reports made before the 30-day window counted every recorded violation; say so honestly.
    conn.execute("UPDATE reports SET date_range = 'All recorded violations' WHERE date_range = 'Current Month to Date'")
    conn.commit()
    conn.close()


def save_violations(violations, evidence_filename):
    conn = sqlite3.connect(DB_PATH)
    evidence_url = f"http://127.0.0.1:5000/evidence/{evidence_filename}"
    broadcast_payload = []
    for v in violations:
        info = get_worker_info(v["worker_id"])
        vio_id = f"VIO-{uuid.uuid4().hex[:8]}"
        conn.execute("""
            INSERT INTO violations
            (id, timestamp, worker_id, worker_name, violation_type, risk_level, status, location, camera_id, evidence_image_url, notes, confidence)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            vio_id,
            v["timestamp"],
            v["worker_id"],
            info["name"],
            v["violation"],
            v["risk"],
            "OPEN",
            info["zone"],
            v["camera_id"],
            evidence_url,
            None,
            v.get("confidence")
        ))
        broadcast_payload.append({
            "id": vio_id,
            "timestamp": v["timestamp"],
            "workerId": v["worker_id"],
            "workerName": info["name"],
            "violationType": v["violation"],
            "riskLevel": v["risk"],
            "status": "OPEN",
            "location": info["zone"],
            "cameraId": v["camera_id"],
            "evidenceImageUrl": evidence_url,
            "notes": None,
            "confidence": v.get("confidence")
        })
    conn.commit()
    conn.close()

    # Push each new violation to any connected frontend clients instantly
    for payload in broadcast_payload:
        socketio.emit("new_violation", payload)


def iou(box1, box2):
    x1, y1, x2, y2 = box1
    x3, y3, x4, y4 = box2
    ix1, iy1 = max(x1, x3), max(y1, y3)
    ix2, iy2 = min(x2, x4), min(y2, y4)
    iw, ih = max(0, ix2 - ix1), max(0, iy2 - iy1)
    intersection = iw * ih
    area1 = max(0, x2 - x1) * max(0, y2 - y1)
    area2 = max(0, x4 - x3) * max(0, y4 - y3)
    union = area1 + area2 - intersection
    return intersection / union if union > 0 else 0


def dedupe_persons(persons):
    persons_sorted = sorted(persons, key=lambda p: p[1], reverse=True)
    kept = []
    for pbox, pconf in persons_sorted:
        is_duplicate = any(iou(pbox, kbox) > PERSON_DEDUPE_IOU for kbox, _ in kept)
        if not is_duplicate:
            kept.append((pbox, pconf))
    return kept


def center_in_zone(item_box, person_box, zone="top"):
    ix1, iy1, ix2, iy2 = item_box
    px1, py1, px2, py2 = person_box
    cx = (ix1 + ix2) / 2
    cy = (iy1 + iy2) / 2
    if not (px1 <= cx <= px2):
        return False
    person_height = py2 - py1
    if person_height <= 0:
        return False
    if zone == "top":
        return py1 <= cy <= py1 + 0.35 * person_height
    elif zone == "torso":
        return py1 + 0.20 * person_height <= cy <= py1 + 0.85 * person_height
    return False


def person_in_restricted_zone(person_box, frame_width, frame_height):
    """Check whether a person's bounding box sufficiently overlaps the restricted zone."""
    zx1, zy1, zx2, zy2 = RESTRICTED_ZONE_NORM
    zone_box = (zx1 * frame_width, zy1 * frame_height, zx2 * frame_width, zy2 * frame_height)

    px1, py1, px2, py2 = person_box
    zx1p, zy1p, zx2p, zy2p = zone_box

    ix1, iy1 = max(px1, zx1p), max(py1, zy1p)
    ix2, iy2 = min(px2, zx2p), min(py2, zy2p)
    iw, ih = max(0, ix2 - ix1), max(0, iy2 - iy1)
    intersection = iw * ih

    person_area = max(0, px2 - px1) * max(0, py2 - py1)
    if person_area <= 0:
        return False

    overlap_fraction = intersection / person_area
    return overlap_fraction >= RESTRICTED_ZONE_OVERLAP_THRESHOLD


def process_frame(result, camera_id):
    violations = []
    boxes = result.boxes
    names = result.names

    frame_height, frame_width = result.orig_shape  # (height, width) from Ultralytics

    raw_persons = []
    helmets = []
    vests = []

    for box in boxes:
        cls_id = int(box.cls[0])
        cls_name = names[cls_id]
        conf = float(box.conf[0])
        xyxy = box.xyxy[0].tolist()

        if cls_name == "Person":
            raw_persons.append((xyxy, conf))
        elif cls_name == "Helmet":
            helmets.append(xyxy)
        elif cls_name == "Vest":
            vests.append(xyxy)

    persons = dedupe_persons(raw_persons)

    for i, (pbox, pconf) in enumerate(persons):
        worker_id = f"W{i+1:03d}"
        has_helmet = any(center_in_zone(hbox, pbox, "top") for hbox in helmets)
        has_vest = any(center_in_zone(vbox, pbox, "torso") for vbox in vests)
        in_restricted_zone = person_in_restricted_zone(pbox, frame_width, frame_height)

        if not has_helmet:
            violations.append({
                "worker_id": worker_id,
                "violation": "NO_HELMET",
                "confidence": round(pconf, 2),
                "risk": RISK_LEVELS["NO_HELMET"],
                "camera_id": camera_id,
                "timestamp": datetime.now().isoformat()
            })
        if not has_vest:
            violations.append({
                "worker_id": worker_id,
                "violation": "NO_VEST",
                "confidence": round(pconf, 2),
                "risk": RISK_LEVELS["NO_VEST"],
                "camera_id": camera_id,
                "timestamp": datetime.now().isoformat()
            })
        if in_restricted_zone:
            violations.append({
                "worker_id": worker_id,
                "violation": "RESTRICTED_ZONE",
                "confidence": round(pconf, 2),
                "risk": RISK_LEVELS["RESTRICTED_ZONE"],
                "camera_id": camera_id,
                "timestamp": datetime.now().isoformat()
            })

    return violations


def filter_cooldown(violations):
    """Only keep violations not logged within the cooldown window (webcam loop only)."""
    now = datetime.now()
    filtered = []
    for v in violations:
        key = (v["worker_id"], v["violation"])
        last_time = last_logged.get(key)
        if last_time is None or (now - last_time).total_seconds() >= WEBCAM_COOLDOWN_SECONDS:
            filtered.append(v)
            last_logged[key] = now
    return filtered


# ---------------------------------------------------------------------------
# Live camera
#   - camera_reader_loop keeps the newest webcam frame in memory
#   - webcam_detection_loop runs YOLO on it a few times per second (live boxes) and logs
#     violations every WEBCAM_CAPTURE_INTERVAL_SECONDS
#   - the video stream and the detection endpoint read what those two loops produce
# ---------------------------------------------------------------------------
LIVE_DETECTION_INTERVAL_SECONDS = 0.5  # pause between detection passes (lower = smoother boxes, more CPU)
STREAM_FPS = 15
STREAM_JPEG_QUALITY = 70
STALE_AFTER_SECONDS = 5.0
RISK_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}

latest_frame = None
latest_frame_time = 0.0
latest_frame_lock = threading.Lock()
latest_analysis = None
latest_analysis_lock = threading.Lock()
model_lock = threading.Lock()  # the YOLO model must not be called from two threads at once


def get_latest_frame():
    with latest_frame_lock:
        return latest_frame


def camera_is_online():
    with latest_frame_lock:
        return latest_frame is not None and (time.time() - latest_frame_time) < STALE_AFTER_SECONDS


def get_latest_analysis():
    with latest_analysis_lock:
        analysis = latest_analysis
    if analysis is not None and time.time() - analysis["time"] > STALE_AFTER_SECONDS:
        return None  # detection has stalled; do not show old boxes
    return analysis


def camera_reader_loop():
    """Keep the newest webcam frame in memory. If the camera cannot be opened, or stops delivering
    frames (unplugged, taken by another app), keep retrying instead of giving up."""
    global latest_frame, latest_frame_time
    cap = None
    opened_index = camera_settings["index"]
    opened_driver = camera_settings["driver"]
    failed_reads = 0
    retry_seconds = 2.0

    while True:
        if camera_settings.get("source") == "browser":
            # The browser supplies the pictures, so the computer's own camera is released.
            if cap is not None:
                cap.release()
                cap = None
            time.sleep(0.5)
            continue

        if cap is None:
            print("[Webcam Loop] Opening webcam...")
            opened_index = camera_settings["index"]
            opened_driver = camera_settings["driver"]
            cap = _open_camera(opened_index, opened_driver)
            if not cap.isOpened():
                cap.release()
                cap = None
                print("[Webcam Loop] Could not open the webcam. Trying again in %d s." % retry_seconds)
                time.sleep(retry_seconds)
                retry_seconds = min(retry_seconds * 2, 15.0)
                continue
            print("[Webcam Loop] Webcam opened. Reading frames continuously.")
            failed_reads = 0
            retry_seconds = 2.0

        if camera_settings["index"] != opened_index or camera_settings["driver"] != opened_driver:
            print("[Webcam Loop] Camera choice changed. Switching camera...")
            cap.release()
            cap = None
            continue

        ret, frame = cap.read()
        if not ret:
            failed_reads += 1
            if failed_reads >= 25:  # about 5 seconds without a frame
                print("[Webcam Loop] Camera stopped delivering frames. Reconnecting...")
                cap.release()
                cap = None
            time.sleep(0.2)
            continue

        failed_reads = 0
        with latest_frame_lock:
            latest_frame = frame
            latest_frame_time = time.time()


def offline_frame(last_frame):
    """The last good frame, darkened, with a notice, shown while the camera is unavailable."""
    out = (last_frame * 0.35).astype(last_frame.dtype)
    cv2.putText(out, "CAMERA OFFLINE - reconnecting...", (20, 40), cv2.FONT_HERSHEY_SIMPLEX,
                0.8, (255, 255, 255), 2, cv2.LINE_AA)
    return out


def delete_old_evidence():
    """Delete evidence photos older than EVIDENCE_KEEP_DAYS (they show people's faces)."""
    cutoff = time.time() - EVIDENCE_KEEP_DAYS * 24 * 3600
    removed = 0
    for name in os.listdir(EVIDENCE_DIR):
        path = os.path.join(EVIDENCE_DIR, name)
        try:
            if os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                os.remove(path)
                removed += 1
        except OSError:
            pass
    return removed


def evidence_cleanup_loop():
    while True:
        try:
            removed = delete_old_evidence()
            if removed:
                print("[Cleanup] Deleted %d evidence photo(s) older than %d days." % (removed, EVIDENCE_KEEP_DAYS))
        except Exception as e:
            print("[Cleanup] Error: %s" % e)
        time.sleep(6 * 3600)


def analyze_frame(result):
    """Describe what the model sees, using the same rules as process_frame (for the live view)."""
    frame_height, frame_width = result.orig_shape

    raw_persons = []
    helmets = []
    vests = []
    for box in result.boxes:
        cls_name = result.names[int(box.cls[0])]
        conf = float(box.conf[0])
        xyxy = box.xyxy[0].tolist()
        if cls_name == "Person":
            raw_persons.append((xyxy, conf))
        elif cls_name == "Helmet":
            helmets.append(xyxy)
        elif cls_name == "Vest":
            vests.append(xyxy)

    persons = []
    for i, (pbox, pconf) in enumerate(dedupe_persons(raw_persons)):
        has_helmet = any(center_in_zone(hbox, pbox, "top") for hbox in helmets)
        has_vest = any(center_in_zone(vbox, pbox, "torso") for vbox in vests)
        in_zone = person_in_restricted_zone(pbox, frame_width, frame_height)

        risks = ["LOW"]
        if not has_helmet:
            risks.append(RISK_LEVELS["NO_HELMET"])
        if not has_vest:
            risks.append(RISK_LEVELS["NO_VEST"])
        if in_zone:
            risks.append(RISK_LEVELS["RESTRICTED_ZONE"])

        persons.append({
            "worker_id": f"W{i+1:03d}",
            "box": pbox,
            "confidence": round(pconf, 2),
            "has_helmet": has_helmet,
            "has_vest": has_vest,
            "in_restricted_zone": in_zone,
            "risk": max(risks, key=RISK_RANK.get),
        })

    return {
        "time": time.time(),
        "timestamp": datetime.now().isoformat(),
        "frame_width": frame_width,
        "frame_height": frame_height,
        "persons": persons,
        "helmets": helmets,
        "vests": vests,
    }


RISK_COLORS_BGR = {
    "LOW": (80, 200, 60),
    "MEDIUM": (0, 191, 255),
    "HIGH": (60, 60, 255),
    "CRITICAL": (150, 0, 255),
}


def _draw_label(img, text, x, y, color, scale=0.5):
    (text_w, text_h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
    y = max(y, text_h + 6)
    cv2.rectangle(img, (x, y - text_h - 6), (x + text_w + 6, y), color, -1)
    cv2.putText(img, text, (x + 3, y - 4), cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), 1, cv2.LINE_AA)


def draw_overlay(frame, analysis):
    """Draw the restricted zone and the current detections onto a copy of the frame."""
    out = frame.copy()
    height, width = out.shape[:2]

    zx1, zy1, zx2, zy2 = RESTRICTED_ZONE_NORM
    z1 = (int(zx1 * width), int(zy1 * height))
    z2 = (int(zx2 * width), int(zy2 * height))
    amber = (0, 165, 255)
    tint = out.copy()
    cv2.rectangle(tint, z1, z2, amber, -1)
    out = cv2.addWeighted(tint, 0.15, out, 0.85, 0)
    cv2.rectangle(out, z1, z2, amber, 2)
    _draw_label(out, "RESTRICTED ZONE", z1[0] + 4, z2[1] - 6, amber)

    if analysis is None:
        return out

    for name, boxes in (("Helmet", analysis["helmets"]), ("Vest", analysis["vests"])):
        for box in boxes:
            x1, y1, x2, y2 = [int(v) for v in box]
            cv2.rectangle(out, (x1, y1), (x2, y2), (200, 160, 0), 1)
            _draw_label(out, name, x1, y2, (200, 160, 0), scale=0.4)

    for person in analysis["persons"]:
        x1, y1, x2, y2 = [int(v) for v in person["box"]]
        color = RISK_COLORS_BGR[person["risk"]]
        problems = []
        if not person["has_helmet"]:
            problems.append("NO HELMET")
        if not person["has_vest"]:
            problems.append("NO VEST")
        if person["in_restricted_zone"]:
            problems.append("RESTRICTED ZONE")
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        header_y = max(y1, 22)
        _draw_label(out, "%s  %d%%" % (person["worker_id"], int(person["confidence"] * 100)), x1, header_y, color)
        for line_number, line in enumerate(problems if problems else ["OK"], start=1):
            _draw_label(out, line, x1 + 2, header_y + 22 * line_number, color, scale=0.45)

    return out


def webcam_detection_loop():
    global latest_analysis
    print("[Webcam Loop] Starting background webcam detection thread...")
    last_violation_pass = 0.0

    while True:
        try:
            frame = get_latest_frame()
            if frame is None or not camera_is_online():
                time.sleep(0.5)
                continue

            with model_lock:
                results = model.predict(source=frame, conf=0.3, verbose=False)
            result = results[0]

            # Every pass refreshes the live view
            analysis = analyze_frame(result)
            with latest_analysis_lock:
                latest_analysis = analysis

            # Violations are logged every WEBCAM_CAPTURE_INTERVAL_SECONDS, as before
            if time.time() - last_violation_pass >= WEBCAM_CAPTURE_INTERVAL_SECONDS:
                last_violation_pass = time.time()
                raw_violations = process_frame(result, WEBCAM_CAMERA_ID)
                all_violations = filter_cooldown(raw_violations)

                if all_violations:
                    evidence_filename = f"webcam_{uuid.uuid4().hex[:10]}.jpg"
                    cv2.imwrite(os.path.join(EVIDENCE_DIR, evidence_filename), frame)
                    save_violations(all_violations, evidence_filename)
                    print(f"[Webcam Loop] {len(all_violations)} violation(s) detected and saved.")
                elif raw_violations:
                    print(f"[Webcam Loop] {len(raw_violations)} violation(s) detected but SUPPRESSED by cooldown.")
                else:
                    print("[Webcam Loop] No person/violations detected this frame")

        except Exception as e:
            print(f"[Webcam Loop] Error during capture/detection: {e}")
            time.sleep(1)

        time.sleep(LIVE_DETECTION_INTERVAL_SECONDS)


@app.route("/detect", methods=["POST"])
@require_role("ADMIN")
def detect():
    if "image" not in request.files:
        return jsonify({"error": "No image file provided. Send as form-data with key 'image'."}), 400

    file = request.files["image"]
    camera_id = request.form.get("camera_id", CAMERA_ID)

    evidence_filename = f"{uuid.uuid4().hex[:10]}.jpg"
    evidence_path = os.path.join(EVIDENCE_DIR, evidence_filename)
    file.save(evidence_path)

    with model_lock:
        results = model.predict(source=evidence_path, conf=0.3, verbose=False)

    all_violations = []
    for r in results:
        all_violations.extend(process_frame(r, camera_id))

    if all_violations:
        save_violations(all_violations, evidence_filename)

    return jsonify({
        "camera_id": camera_id,
        "violation_count": len(all_violations),
        "violations": all_violations
    })


@app.route("/evidence/<filename>")
def serve_evidence(filename):
    return send_from_directory(EVIDENCE_DIR, filename)


@app.route("/api/v1/violations", methods=["GET"])
@require_role()
def get_violations():
    risk_level = request.args.get("riskLevel")
    status = request.args.get("status")

    query = "SELECT id, timestamp, worker_id, worker_name, violation_type, risk_level, status, location, camera_id, evidence_image_url, notes, confidence FROM violations"
    conditions = []
    params = []
    if risk_level:
        conditions.append("risk_level = ?")
        params.append(risk_level)
    if status:
        conditions.append("status = ?")
        params.append(status)
    if g.user["role"] == "USER":
        conditions.append("worker_id = ?")
        params.append(g.user["workerId"] or "")
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY timestamp DESC"

    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(query, params).fetchall()
    conn.close()

    violations = []
    for row in rows:
        violations.append({
            "id": row[0],
            "timestamp": row[1],
            "workerId": row[2],
            "workerName": row[3],
            "violationType": row[4],
            "riskLevel": row[5],
            "status": row[6],
            "location": row[7],
            "cameraId": row[8],
            "evidenceImageUrl": row[9],
            "notes": row[10],
            "confidence": row[11]
        })

    return jsonify(violations)


@app.route("/api/v1/workers", methods=["GET"])
@require_role("ADMIN")
def get_workers():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("""
        SELECT worker_id, violation_type, timestamp, evidence_image_url
        FROM violations
        WHERE timestamp >= ?
        ORDER BY timestamp DESC
    """, (window_start(),)).fetchall()
    conn.close()

    worker_violations = {}
    for worker_id, vtype, ts, frame in rows:
        worker_violations.setdefault(worker_id, []).append((vtype, ts, frame))

    face_conn = sqlite3.connect(DB_PATH)
    face_files = {r[0]: r[1] for r in face_conn.execute(
        "SELECT worker_id, face_file FROM workers WHERE face_feature IS NOT NULL AND face_feature != ''")}
    face_enrolled_ids = set(face_files)
    until_by_worker = dict(face_conn.execute("SELECT worker_id, access_until FROM workers"))
    face_conn.close()

    workers_list = []
    for worker_id, info in WORKER_INFO.items():
        v_list = worker_violations.get(worker_id, [])
        violation_count = len(v_list)
        safety_score = max(0, 100 - violation_count * 15)

        if v_list:
            # Group by evidence frame: every violation from one camera frame shares the same
            # image, even though each one has its own microsecond timestamp.
            latest_frame = v_list[0][2]
            latest_types = [vtype for vtype, ts, frame in v_list if frame == latest_frame]
            has_helmet = "NO_HELMET" not in latest_types
            has_vest = "NO_VEST" not in latest_types
        else:
            has_helmet = True
            has_vest = True

        if violation_count == 0:
            status = "SAFE"
        elif has_helmet and has_vest:
            status = "AT_RISK"
        else:
            status = "VIOLATION"

        workers_list.append({
            "id": worker_id,
            "name": info["name"],
            "role": info["role"],
            "status": status,
            "safetyScore": safety_score,
            "violationCount": violation_count,
            "lastDetectedTime": v_list[0][1] if v_list else "N/A",
            "hasHelmet": has_helmet,
            "hasVest": has_vest,
            "assignedZone": info["zone"],
            "faceEnrolled": worker_id in face_enrolled_ids,
            "avatarUrl": _photo_url(face_files.get(worker_id)),
            "accessUntil": until_by_worker.get(worker_id),
            "accessStatus": _access_status(until_by_worker.get(worker_id))
        })

    return jsonify(workers_list)


@app.route("/api/v1/analytics/overview", methods=["GET"])
@require_role("ADMIN")
def get_analytics_overview():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("""
        SELECT worker_id, violation_type, risk_level, timestamp
        FROM violations
        WHERE timestamp >= ?
    """, (window_start(),)).fetchall()
    conn.close()

    total_workers = len(WORKER_INFO)
    violated_worker_ids = set(r[0] for r in rows)
    safe_workers = total_workers - len(violated_worker_ids)

    today_str = datetime.now().strftime("%Y-%m-%d")
    violations_today = sum(1 for r in rows if r[3].startswith(today_str))

    critical_count = sum(1 for r in rows if r[2] == "CRITICAL")

    type_counts = {}
    for r in rows:
        type_counts[r[1]] = type_counts.get(r[1], 0) + 1
    violations_by_type = [{"type": k, "count": v} for k, v in type_counts.items()]

    risk_counts = {}
    for r in rows:
        risk_counts[r[2]] = risk_counts.get(r[2], 0) + 1
    total_violations = len(rows)
    risk_distribution = []
    for level in ["LOW", "MEDIUM", "HIGH", "CRITICAL"]:
        count = risk_counts.get(level, 0)
        pct = round((count / total_violations * 100), 1) if total_violations else 0
        risk_distribution.append({"risk": level, "count": count, "percentage": pct})

    day_counts = {}
    for r in rows:
        day = r[3][:10]
        day_counts[day] = day_counts.get(day, 0) + 1
    critical_by_day = {}
    for r in rows:
        if r[2] == "CRITICAL":
            critical_by_day[r[3][:10]] = critical_by_day.get(r[3][:10], 0) + 1
    violations_per_day = [
        {"date": d, "count": c, "criticalCount": critical_by_day.get(d, 0)}
        for d, c in sorted(day_counts.items())
    ]

    zone_data = {}
    for worker_id, info in WORKER_INFO.items():
        zone = info["zone"]
        zone_data.setdefault(zone, {"activeWorkers": 0, "violationCount": 0})
        zone_data[zone]["activeWorkers"] += 1
    for r in rows:
        w_id = r[0]
        if w_id in WORKER_INFO:
            zone = WORKER_INFO[w_id]["zone"]
            zone_data[zone]["violationCount"] += 1
    zone_overview = []
    for zone, data in zone_data.items():
        risk = "HIGH" if data["violationCount"] > 0 else "LOW"
        zone_overview.append({
            "zoneName": zone,
            "activeWorkers": data["activeWorkers"],
            "violationCount": data["violationCount"],
            "riskLevel": risk
        })

    site_safety_score = calculate_site_safety_score(total_violations, total_workers)

    return jsonify({
        "totalWorkers": total_workers,
        "safeWorkers": safe_workers,
        "totalViolationsToday": violations_today,
        "criticalAlertsCount": critical_count,
        "siteSafetyScore": site_safety_score,
        "violationsPerDay": violations_per_day,
        "violationsByType": violations_by_type,
        "riskDistribution": risk_distribution,
        "zoneOverview": zone_overview
    })


@app.route("/api/v1/alerts", methods=["GET"])
@require_role("ADMIN")
def get_alerts():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("""
        SELECT id, timestamp, worker_id, worker_name, violation_type, risk_level,
               status, location, camera_id, evidence_image_url, notes
        FROM violations
        WHERE risk_level IN ('HIGH', 'CRITICAL')
        ORDER BY timestamp DESC
    """).fetchall()
    conn.close()

    alerts = [build_alert_from_row(row) for row in rows]
    return jsonify(alerts)


@app.route("/api/v1/alerts/<alert_id>/resolve", methods=["PUT"])
@require_role("ADMIN")
def resolve_alert(alert_id):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("UPDATE violations SET status = 'RESOLVED' WHERE id = ?", (alert_id,))
    conn.commit()

    row = conn.execute("""
        SELECT id, timestamp, worker_id, worker_name, violation_type, risk_level,
               status, location, camera_id, evidence_image_url, notes
        FROM violations WHERE id = ?
    """, (alert_id,)).fetchone()
    conn.close()

    if row is None:
        return jsonify({"error": f"Alert {alert_id} not found."}), 404

    return jsonify(build_alert_from_row(row))


@app.route("/api/v1/reports", methods=["GET"])
@require_role("ADMIN")
def get_reports():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("""
        SELECT id, generated_at, site_name, date_range, total_workers_audited,
               total_violations, resolved_violations, site_safety_score,
               critical_incidents, top_violations
        FROM reports
        ORDER BY generated_at DESC
    """).fetchall()
    conn.close()

    reports = []
    for row in rows:
        reports.append({
            "id": row[0],
            "generatedAt": row[1],
            "siteName": row[2],
            "dateRange": row[3],
            "totalWorkersAudited": row[4],
            "totalViolations": row[5],
            "resolvedViolations": row[6],
            "siteSafetyScore": row[7],
            "criticalIncidents": row[8],
            "topViolations": json.loads(row[9]) if row[9] else [],
        })

    return jsonify(reports)


@app.route("/api/v1/reports/generate", methods=["POST"])
@require_role("ADMIN")
def generate_report():
    body = request.get_json(silent=True) or {}
    site_name = body.get("siteName", "SafeSite Monitoring Site")

    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT violation_type, risk_level, status FROM violations WHERE timestamp >= ?",
                        (window_start(),)).fetchall()

    total_violations = len(rows)
    resolved_violations = sum(1 for r in rows if r[2] == "RESOLVED")
    critical_incidents = sum(1 for r in rows if r[1] == "CRITICAL")
    total_workers = len(WORKER_INFO)
    site_safety_score = calculate_site_safety_score(total_violations, total_workers)

    type_counts = {}
    for r in rows:
        type_counts[r[0]] = type_counts.get(r[0], 0) + 1
    top_violations = [
        {"type": VIOLATION_ALERT_TEXT.get(k, (k.replace("_", " ").title(),))[0], "count": v}
        for k, v in sorted(type_counts.items(), key=lambda x: x[1], reverse=True)
    ]

    report_id = f"RPT-{uuid.uuid4().hex[:6]}"
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    window_end = datetime.now()
    window_begin = window_end - timedelta(days=SCORE_WINDOW_DAYS)
    date_range = "Last %d days (%s to %s)" % (
        SCORE_WINDOW_DAYS, window_begin.strftime("%d %b %Y"), window_end.strftime("%d %b %Y"))

    conn.execute("""
        INSERT INTO reports
        (id, generated_at, site_name, date_range, total_workers_audited,
         total_violations, resolved_violations, site_safety_score,
         critical_incidents, top_violations)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        report_id, generated_at, site_name, date_range,
        total_workers, total_violations, resolved_violations,
        site_safety_score, critical_incidents, json.dumps(top_violations)
    ))
    conn.commit()
    conn.close()

    return jsonify({
        "id": report_id,
        "generatedAt": generated_at,
        "siteName": site_name,
        "dateRange": date_range,
        "totalWorkersAudited": total_workers,
        "totalViolations": total_violations,
        "resolvedViolations": resolved_violations,
        "siteSafetyScore": site_safety_score,
        "criticalIncidents": critical_incidents,
        "topViolations": top_violations,
    })


def _highest_risk(analysis):
    if not analysis or not analysis["persons"]:
        return "LOW"
    return max((p["risk"] for p in analysis["persons"]), key=RISK_RANK.get)


def _mjpeg_frames(with_overlay):
    delay = 1.0 / STREAM_FPS
    while True:
        frame = get_latest_frame()
        online = camera_is_online()
        if frame is not None and not online:
            frame = offline_frame(frame)
        if frame is not None:
            if with_overlay and online:
                frame = draw_overlay(frame, get_latest_analysis())
            ok, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, STREAM_JPEG_QUALITY])
            if ok:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + buffer.tobytes() + b"\r\n"
        time.sleep(delay)


@app.route("/api/v1/cameras", methods=["GET"])
@require_role("ADMIN")
def get_cameras():
    analysis = get_latest_analysis()
    persons = analysis["persons"] if analysis else []
    stream_url = request.host_url.rstrip("/") + "/api/v1/cameras/" + WEBCAM_CAMERA_ID + "/stream"
    return jsonify([{
        "id": WEBCAM_CAMERA_ID,
        "name": "CAM01: " + camera_settings["label"],
        "location": camera_settings["label"],
        "activeWorkersCount": len(persons),
        "currentRiskLevel": _highest_risk(analysis),
        "streamPlaceholderUrl": stream_url,
        "isOnline": camera_is_online(),
    }])


@app.route("/api/v1/cameras/<camera_id>/stream", methods=["GET"])
def camera_stream(camera_id):
    if camera_id != WEBCAM_CAMERA_ID:
        return jsonify({"error": "Unknown camera."}), 404

    for _ in range(30):  # give the camera up to 3 seconds to deliver its first frame
        if get_latest_frame() is not None:
            break
        time.sleep(0.1)
    else:
        return jsonify({"error": "Camera is not available."}), 503

    with_overlay = request.args.get("overlay", "1") != "0"
    return Response(_mjpeg_frames(with_overlay), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/api/v1/cameras/<camera_id>/detections", methods=["GET"])
@require_role("ADMIN")
def get_camera_detections(camera_id):
    if camera_id != WEBCAM_CAMERA_ID:
        return jsonify({"error": "Unknown camera."}), 404

    analysis = get_latest_analysis()
    persons = analysis["persons"] if analysis else []
    first = persons[0] if persons else None
    info = get_worker_info(first["worker_id"]) if first else None

    return jsonify({
        "id": "det-%d" % int(time.time() * 1000),
        "cameraId": camera_id,
        "timestamp": analysis["timestamp"] if analysis else datetime.now().isoformat(),
        "riskLevel": _highest_risk(analysis),
        "hasHelmet": all(p["has_helmet"] for p in persons),
        "hasVest": all(p["has_vest"] for p in persons),
        "inRestrictedZone": any(p["in_restricted_zone"] for p in persons),
        "workerId": first["worker_id"] if first else None,
        "workerName": info["name"] if info else None,
        "personCount": len(persons),
        "boundingBoxes": [],
    })


def build_report_pdf(row):
    """Build the PDF for one stored report row and return it as bytes (needs reportlab)."""
    import io
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    (report_id, generated_at, site_name, date_range, workers, total, resolved,
     score, critical, top_json) = row
    top = json.loads(top_json) if top_json else []
    score = score if score is not None else 0.0
    open_count = max((total or 0) - (resolved or 0), 0)

    navy = colors.HexColor("#1e3a8a")
    light = colors.HexColor("#eef1fa")
    line = colors.HexColor("#c5cbe0")
    if score >= 80:
        score_hex = "#15803d"
    elif score >= 50:
        score_hex = "#b45309"
    else:
        score_hex = "#b91c1c"

    base = getSampleStyleSheet()["Normal"]
    title_style = ParagraphStyle("title", parent=base, fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=navy)
    site_style = ParagraphStyle("site", parent=base, fontName="Helvetica-Bold", fontSize=14, leading=18, spaceBefore=4)
    small_style = ParagraphStyle("small", parent=base, fontSize=9, leading=12, textColor=colors.HexColor("#555555"))
    label_style = ParagraphStyle("label", parent=base, fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=colors.HexColor("#555555"))
    heading_style = ParagraphStyle("heading", parent=base, fontName="Helvetica-Bold", fontSize=12, leading=16, textColor=navy, spaceBefore=10, spaceAfter=4)
    body_style = ParagraphStyle("body", parent=base, fontSize=9.5, leading=14)
    cell_style = ParagraphStyle("cell", parent=base, fontSize=10, leading=13)
    score_style = ParagraphStyle("score", parent=base, fontName="Helvetica-Bold", fontSize=30, leading=34,
                                 textColor=colors.HexColor(score_hex), alignment=2)

    story = [
        Paragraph("Construction Safety Audit Report", title_style),
        Paragraph(escape(str(site_name)), site_style),
        Paragraph("Report ID %s  |  Generated %s  |  Audit period: %s" % (
            escape(str(report_id)), escape(str(generated_at)), escape(str(date_range))), small_style),
        Spacer(1, 8 * mm),
    ]

    score_box = Table(
        [[Paragraph("SITE SAFETY COMPLIANCE SCORE", label_style),
          Paragraph("%.1f%%" % score, score_style)]],
        colWidths=[95 * mm, 75 * mm], rowHeights=[20 * mm])
    score_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), light),
        ("BOX", (0, 0), (-1, -1), 0.8, line),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("RIGHTPADDING", (1, 0), (1, 0), 14),
    ]))
    story += [score_box, Spacer(1, 6 * mm), Paragraph("Summary", heading_style)]

    summary_rows = [
        ["Workers audited", str(workers)],
        ["Total violations flagged", str(total)],
        ["Resolved infractions", str(resolved)],
        ["Still open", str(open_count)],
        ["Critical incidents (restricted zone)", str(critical)],
    ]
    summary = Table([[Paragraph(a, cell_style), Paragraph("<b>%s</b>" % b, cell_style)] for a, b in summary_rows],
                    colWidths=[120 * mm, 50 * mm])
    summary.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, line),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, light]),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [summary, Paragraph("Top safety infractions", heading_style)]

    header = [Paragraph('<font color="white"><b>Infraction category</b></font>', cell_style),
              Paragraph('<font color="white"><b>Occurrences</b></font>', cell_style)]
    if top:
        data_rows = [[Paragraph(escape(str(item.get("type", ""))), cell_style),
                      Paragraph(str(item.get("count", 0)), cell_style)] for item in top]
    else:
        data_rows = [[Paragraph("No violations recorded", cell_style), Paragraph("0", cell_style)]]
    infractions = Table([header] + data_rows, colWidths=[120 * mm, 50 * mm])
    infractions.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("GRID", (0, 0), (-1, -1), 0.5, line),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, light]),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [infractions, Paragraph("How these numbers are produced", heading_style)]

    story.append(Paragraph(
        "A camera frame is checked by an AI model (YOLOv8) that finds people, helmets and safety vests. "
        "A violation is logged when a person has no helmet, no vest, or stands inside the restricted zone. "
        "The same violation for the same worker is not logged again for %d minutes. "
        "<b>Site safety score = 100 - (violations / workers audited x 15)</b>, counting only the violations "
        "inside the audit period, and never goes below 0. "
        "Worker IDs are assigned by detection order in the frame; they are not face or identity recognition."
        % (WEBCAM_COOLDOWN_SECONDS // 60), body_style))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(20 * mm, 10 * mm, "SafeSite.AI - automated safety audit")
        canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, "Page %d" % doc.page)
        canvas.restoreState()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=18 * mm, bottomMargin=18 * mm,
                            title="Safety Audit Report " + str(report_id), author="SafeSite.AI")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


@app.route("/api/v1/reports/<report_id>/pdf", methods=["GET"])
def download_report_pdf(report_id):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("""
        SELECT id, generated_at, site_name, date_range, total_workers_audited,
               total_violations, resolved_violations, site_safety_score,
               critical_incidents, top_violations
        FROM reports WHERE id = ?
    """, (report_id,)).fetchone()
    conn.close()

    if row is None:
        return jsonify({"error": "Report %s not found." % report_id}), 404

    try:
        pdf_bytes = build_report_pdf(row)
    except ImportError:
        return jsonify({"error": "PDF support is not installed. Run: python -m pip install reportlab"}), 501

    disposition = "attachment" if request.args.get("download") == "1" else "inline"
    return Response(pdf_bytes, mimetype="application/pdf",
                    headers={"Content-Disposition": '%s; filename="%s.pdf"' % (disposition, report_id)})


# ---------------------------------------------------------------------------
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


def _photo_url(photo_file):
    if not photo_file:
        return None
    return request.host_url.rstrip("/") + "/profiles/" + photo_file


def _user_dict(row, photo_file=None):
    return {"id": row[0], "email": row[1], "name": row[2], "role": row[3], "workerId": row[4],
            "photoUrl": _photo_url(photo_file)}


ACCOUNT_NOT_APPROVED = ("Your account has not been approved by an Admin. Ask an Admin to register you as a worker "
                        "and enroll your face, then sign up with your Worker ID.")


def _account_blocked_reason(role, worker_id):
    """Worker accounts (role USER) may sign in only while linked to a worker an Admin registered and while
    that worker's site access has not ended."""
    if role != "USER":
        return None
    if not worker_id:
        return ACCOUNT_NOT_APPROVED
    conn = sqlite3.connect(DB_PATH)
    try:
        row = conn.execute("SELECT access_until FROM workers WHERE worker_id = ?", (worker_id,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return ACCOUNT_NOT_APPROVED
    if row[0] and _now_iso() > row[0]:
        return ACCESS_ENDED
    return None


def current_user():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    try:
        data = token_serializer.loads(header[7:], max_age=TOKEN_MAX_AGE_SECONDS)
    except BadSignature:
        return None
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT id, email, name, role, worker_id, photo_file, is_head, active FROM users WHERE id = ?",
                       (data.get("uid"),)).fetchone()
    conn.close()
    if row is None or not row[7] or _account_blocked_reason(row[3], row[4]):
        return None
    user = _user_dict(row, row[5])
    user["isHead"] = bool(row[6])
    return user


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


ADMIN_HEAD_EMAIL = "admin@safesite.com"   # picks the Admin Head once, when an existing database is upgraded
ACCESS_ENDED = "Your site access has ended. Ask a Site Manager to renew it."
WORKER_MAX_ACCESS_DAYS = 90
WORKER_DEFAULT_ACCESS_DAYS = 7


def _parse_days(value):
    """Days of site access for a worker: 1 to 90, default 7. Returns None when invalid."""
    try:
        days = int(value) if value not in (None, "") else WORKER_DEFAULT_ACCESS_DAYS
    except (TypeError, ValueError):
        return None
    return days if 1 <= days <= WORKER_MAX_ACCESS_DAYS else None


def _access_status(until):
    """NONE (no end date), ACTIVE, EXPIRING (under 24 hours left) or EXPIRED."""
    if not until:
        return "NONE"
    if _now_iso() > until:
        return "EXPIRED"
    if until <= (datetime.now() + timedelta(hours=24)).isoformat(timespec="seconds"):
        return "EXPIRING"
    return "ACTIVE"


def _role_label(role, is_head):
    return "ADMIN HEAD" if is_head else ("SITE MANAGER" if role == "ADMIN" else "WORKER")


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
    row = conn.execute("SELECT id, email, name, role, worker_id, password_hash, photo_file, is_head, active FROM users WHERE lower(email) = ?",
                       (email,)).fetchone()
    conn.close()
    if row is None or not check_password_hash(row[5], password):
        return jsonify({"error": "Incorrect email or password."}), 401
    if not row[8]:
        return jsonify({"error": "This account has been disabled. Contact the Admin Head."}), 403
    blocked = _account_blocked_reason(row[3], row[4])
    if blocked:
        return jsonify({"error": blocked}), 403
    user = _user_dict(row, row[6])
    user["isHead"] = bool(row[7])
    return jsonify({"token": token_serializer.dumps({"uid": user["id"]}), "user": user})


PROFILE_DIR = "profiles"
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
        return jsonify({"error": "Admin accounts cannot be created here. The Admin Head creates Site Manager accounts."}), 403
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
            worker = conn.execute("SELECT name, face_feature, access_until FROM workers WHERE worker_id = ?",
                                  (worker_id,)).fetchone()
            if worker is None:
                return jsonify({"error": "No worker with that ID. Ask an Admin to register you first."}), 404
            if not worker[1]:
                return jsonify({"error": "Your face has not been enrolled yet. "
                                         "Ask an Admin to add your photo on the Workers page."}), 403
            if worker[2] and _now_iso() > worker[2]:
                return jsonify({"error": ACCESS_ENDED}), 403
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


@app.route("/api/v1/auth/profile", methods=["PUT"])
@require_role()
def update_profile():
    """Lets any signed-in person change their own name, email, password and profile photo."""
    form = request.form
    name = _clean(form.get("name"))
    email = _clean(form.get("email"), 120).lower()
    current_password = str(form.get("currentPassword") or "")
    new_password = str(form.get("newPassword") or "")
    photo = request.files.get("photo")
    user_id = g.user["id"]

    if not name:
        return jsonify({"error": "Name cannot be empty."}), 400
    if not email or "@" not in email or "." not in email.split("@")[-1]:
        return jsonify({"error": "Enter a valid email address."}), 400
    if new_password and len(new_password) < 6:
        return jsonify({"error": "The new password must be at least 6 characters."}), 400

    new_photo_file = None
    conn = sqlite3.connect(DB_PATH)
    try:
        row = conn.execute("SELECT email, password_hash, photo_file FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            return jsonify({"error": "Account not found."}), 404
        old_photo_file = row[2]
        email_changed = email != str(row[0]).lower()
        if (email_changed or new_password) and not check_password_hash(row[1], current_password):
            return jsonify({"error": "Enter your current password correctly to change your email or password."}), 403
        if email_changed and conn.execute("SELECT 1 FROM users WHERE lower(email) = ? AND id != ?",
                                          (email, user_id)).fetchone():
            return jsonify({"error": "Another account already uses this email."}), 409

        new_photo_file = old_photo_file
        if photo is not None and photo.filename:
            image, problem = _read_upload_image(photo)
            if problem:
                return jsonify({"error": problem[0]}), problem[1]
            written = _write_profile_jpeg(image)
            if written is None:
                return jsonify({"error": "Could not save the photo. Please try again."}), 500
            new_photo_file = written

        password_hash = generate_password_hash(new_password) if new_password else row[1]
        try:
            conn.execute("UPDATE users SET name = ?, email = ?, password_hash = ?, photo_file = ? WHERE id = ?",
                         (name, email, password_hash, new_photo_file, user_id))
            conn.commit()
        except sqlite3.IntegrityError:  # someone took this email at the same moment
            if new_photo_file != old_photo_file:
                _remove_profile_file(new_photo_file)
            return jsonify({"error": "Another account already uses this email."}), 409
    finally:
        conn.close()

    if new_photo_file != old_photo_file:
        _remove_profile_file(old_photo_file)
    updated = _user_dict((user_id, email, name, g.user["role"], g.user["workerId"]), new_photo_file)
    updated["isHead"] = bool(g.user.get("isHead"))
    return jsonify(updated)


@app.route("/api/v1/admin/accounts", methods=["GET"])
@require_head
def admin_list_accounts():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT u.id, u.email, u.name, u.role, u.worker_id, u.photo_file, u.is_head, u.active, "
                        "w.name, w.access_until FROM users u LEFT JOIN workers w ON w.worker_id = u.worker_id "
                        "ORDER BY u.is_head DESC, u.role, u.id").fetchall()
    conn.close()
    accounts = []
    for user_id, email, name, role, worker_id, photo_file, is_head, active, worker_name, until in rows:
        reason = None
        if not active:
            reason = "Disabled by the Admin Head."
        elif role == "USER" and not (worker_id and worker_name):
            reason = "Not linked to a worker a manager registered, so this person cannot sign in."
        elif role == "USER" and until and _now_iso() > until:
            reason = "Site access ended on %s." % until.replace("T", " ")
        accounts.append({"id": user_id, "email": email, "name": name, "role": role,
                         "label": _role_label(role, is_head), "isHead": bool(is_head), "active": bool(active),
                         "workerId": worker_id if worker_name else None, "workerName": worker_name,
                         "accessUntil": until if role == "USER" else None,
                         "photoUrl": _photo_url(photo_file), "canSignIn": reason is None, "blockedReason": reason})
    return jsonify(accounts)


@app.route("/api/v1/managers", methods=["POST"])
@require_head
def create_manager():
    data = request.get_json(silent=True) or {}
    name = _clean(data.get("name"))
    email = _clean(data.get("email"), 120).lower()
    password = str(data.get("password") or "")
    if not name:
        return jsonify({"error": "Enter the manager's name."}), 400
    if not email or "@" not in email or "." not in email.split("@")[-1]:
        return jsonify({"error": "Enter a valid email address."}), 400
    if len(password) < 8:
        return jsonify({"error": "The starting password must be at least 8 characters."}), 400
    conn = sqlite3.connect(DB_PATH)
    try:
        if conn.execute("SELECT 1 FROM users WHERE lower(email) = ?", (email,)).fetchone():
            return jsonify({"error": "An account with this email already exists."}), 409
        user_id = _next_id(conn, "users", "id", "U")
        conn.execute("INSERT INTO users (id, email, name, password_hash, role, worker_id, is_head, active) "
                     "VALUES (?, ?, ?, ?, 'ADMIN', NULL, 0, 1)", (user_id, email, name, generate_password_hash(password)))
        _log_access(conn, g.user["name"], "MANAGER_CREATED", "%s <%s> (%s)" % (name, email, user_id))
        conn.commit()
    finally:
        conn.close()
    return jsonify({"id": user_id, "email": email, "name": name, "label": "SITE MANAGER"}), 201


@app.route("/api/v1/accounts/<user_id>/active", methods=["POST"])
@require_head
def set_account_active(user_id):
    data = request.get_json(silent=True) or {}
    if "active" not in data:
        return jsonify({"error": "Say whether the account should be active."}), 400
    active = 1 if data.get("active") else 0
    if user_id == g.user["id"]:
        return jsonify({"error": "You cannot disable your own account."}), 400
    conn = sqlite3.connect(DB_PATH)
    try:
        row = conn.execute("SELECT name, email FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            return jsonify({"error": "Account not found."}), 404
        conn.execute("UPDATE users SET active = ? WHERE id = ?", (active, user_id))
        _log_access(conn, g.user["name"], "ACCOUNT_ENABLED" if active else "ACCOUNT_DISABLED",
                    "%s <%s> (%s)" % (row[0], row[1], user_id))
        conn.commit()
    finally:
        conn.close()
    return jsonify({"id": user_id, "active": bool(active)})


@app.route("/api/v1/accounts/<user_id>/make-head", methods=["POST"])
@require_head
def make_account_head(user_id):
    data = request.get_json(silent=True) or {}
    if user_id == g.user["id"]:
        return jsonify({"error": "You are already the Admin Head."}), 400
    conn = sqlite3.connect(DB_PATH)
    try:
        mine = conn.execute("SELECT password_hash FROM users WHERE id = ?", (g.user["id"],)).fetchone()
        if mine is None or not check_password_hash(mine[0], str(data.get("currentPassword") or "")):
            return jsonify({"error": "Enter your current password correctly to hand over the Admin Head role."}), 403
        target = conn.execute("SELECT name, role, active FROM users WHERE id = ?", (user_id,)).fetchone()
        if target is None:
            return jsonify({"error": "Account not found."}), 404
        if target[1] != "ADMIN" or not target[2]:
            return jsonify({"error": "Only an active Site Manager can become the Admin Head."}), 400
        conn.execute("UPDATE users SET is_head = 0 WHERE is_head = 1")
        conn.execute("UPDATE users SET is_head = 1 WHERE id = ?", (user_id,))
        _log_access(conn, g.user["name"], "HEAD_TRANSFERRED", "Admin Head is now %s (%s)" % (target[0], user_id))
        conn.commit()
    finally:
        conn.close()
    return jsonify({"id": user_id, "isHead": True})


@app.route("/api/v1/workers/<worker_id>/renew", methods=["POST"])
@require_role("ADMIN")
def renew_worker_access(worker_id):
    data = request.get_json(silent=True) or {}
    days = _parse_days(data.get("days"))
    if days is None:
        return jsonify({"error": "Site access must be between 1 and %d days." % WORKER_MAX_ACCESS_DAYS}), 400
    conn = sqlite3.connect(DB_PATH)
    try:
        row = conn.execute("SELECT name, access_until FROM workers WHERE worker_id = ?", (worker_id,)).fetchone()
        if row is None:
            return jsonify({"error": "Worker %s not found." % worker_id}), 404
        start = datetime.now()
        if row[1]:
            try:
                start = max(start, datetime.fromisoformat(row[1]))
            except ValueError:
                pass
        until = (start + timedelta(days=days)).isoformat(timespec="seconds")
        conn.execute("UPDATE workers SET access_until = ? WHERE worker_id = ?", (until, worker_id))
        _log_access(conn, g.user["name"], "WORKER_ACCESS_RENEWED", "%s (%s) until %s" % (row[0], worker_id, until))
        conn.commit()
    finally:
        conn.close()
    return jsonify({"id": worker_id, "accessUntil": until, "accessStatus": _access_status(until)})


@app.route("/profiles/<filename>")
def serve_profile(filename):
    return send_from_directory(PROFILE_DIR, filename)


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
        recent = sum(1 for r in rows if r[1] >= window_start())
        worker = {
            "id": user["workerId"], "name": info["name"], "role": info["role"],
            "assignedZone": info["zone"], "violationCount": recent,
            "safetyScore": max(0, 100 - recent * 15),
        }
        access_conn = sqlite3.connect(DB_PATH)
        access_row = access_conn.execute("SELECT access_until FROM workers WHERE worker_id = ?",
                                         (user["workerId"],)).fetchone()
        access_conn.close()
        until = access_row[0] if access_row else None
        worker["accessUntil"] = until
        worker["accessStatus"] = _access_status(until)
    return jsonify({"user": user, "worker": worker, "violations": violations})


# ---------------------------------------------------------------------------------------------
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
    days = _parse_days(data.get("days"))
    if days is None:
        return jsonify({"error": "Site access must be between 1 and %d days." % WORKER_MAX_ACCESS_DAYS}), 400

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
    access_until = (datetime.now() + timedelta(days=days)).isoformat(timespec="seconds")
    conn.execute("INSERT INTO workers (worker_id, name, zone, role, face_file, face_feature, access_until) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?)",
                 (worker_id, name, zone, role, face_file,
                  _feature_to_json(feature) if feature is not None else None, access_until))
    _log_access(conn, g.user["name"], "WORKER_REGISTERED", "%s (%s), site access until %s" % (name, worker_id, access_until))
    conn.commit()
    reload_worker_info(conn)
    conn.close()
    return jsonify({"id": worker_id, "name": name, "role": role, "assignedZone": zone,
                    "faceEnrolled": feature is not None, "accessUntil": access_until,
                    "accessStatus": _access_status(access_until)}), 201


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
    return jsonify({"id": worker_id, "faceEnrolled": True, "avatarUrl": _photo_url(face_file)})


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
    row = conn.execute("SELECT face_file FROM workers WHERE worker_id = ?", (worker_id,)).fetchone()
    if row is None:
        conn.close()
        return jsonify({"error": "Worker %s not found." % worker_id}), 404
    conn.execute("DELETE FROM workers WHERE worker_id = ?", (worker_id,))
    _log_access(conn, g.user["name"], "WORKER_REMOVED", worker_id)
    conn.execute("UPDATE users SET worker_id = NULL WHERE worker_id = ?", (worker_id,))
    conn.commit()
    reload_worker_info(conn)
    conn.close()
    _remove_profile_file(row[0])
    return jsonify({"deleted": worker_id})


@app.route("/api/v1/users", methods=["GET"])
@require_head
def list_users():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT id, email, name, role, worker_id, photo_file FROM users ORDER BY id").fetchall()
    conn.close()
    return jsonify([_user_dict(r, r[5]) for r in rows])


@app.route("/api/v1/users", methods=["POST"])
@require_head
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
@require_head
def delete_user(user_id):
    if user_id == g.user["id"]:
        return jsonify({"error": "You cannot delete the account you are signed in with."}), 400
    conn = sqlite3.connect(DB_PATH)
    gone = conn.execute("SELECT email, name FROM users WHERE id = ?", (user_id,)).fetchone()
    deleted = conn.execute("DELETE FROM users WHERE id = ?", (user_id,)).rowcount
    if deleted and gone:
        _log_access(conn, g.user["name"], "ACCOUNT_DELETED", "%s <%s> (%s)" % (gone[1], gone[0], user_id))
    conn.commit()
    conn.close()
    if not deleted:
        return jsonify({"error": "User %s not found." % user_id}), 404
    return jsonify({"deleted": user_id})


# =============================================================================================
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
    for worker_id, name, feature, until in conn.execute(
            "SELECT worker_id, name, face_feature, access_until FROM workers "
            "WHERE face_feature IS NOT NULL AND face_feature != ''"):
        known.append(("WORKER", worker_id, name, feature, _access_status(until) != "EXPIRED"))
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
            note = ("Expired access: %s" if kind == "WORKER" else "Expired or revoked pass: %s") % name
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


# =============================================================================================
# Camera selection: choose which camera the safety monitoring and site watcher use
# =============================================================================================
CAMERA_SETTINGS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "camera_settings.json")
CAMERA_SCAN_MAX_INDEX = 5    # cameras 0 to 5 are tried when scanning
CAMERA_DARK_LEVEL = 12       # an image darker than this (0-255) is treated as black
camera_settings = {"index": 0}
camera_scan_lock = threading.Lock()


CAMERA_DRIVERS = {"auto": getattr(cv2, "CAP_ANY", 0), "dshow": getattr(cv2, "CAP_DSHOW", 700),
                  "msmf": getattr(cv2, "CAP_MSMF", 1400)}
CAMERA_DEFAULT_LABEL = "Laptop webcam"
CAMERA_SOURCES = ("device", "browser")
CAMERA_MAX_FRAME_BYTES = 2 * 1024 * 1024


def _open_camera(index, driver="auto"):
    return cv2.VideoCapture(index, CAMERA_DRIVERS.get(driver, CAMERA_DRIVERS["auto"]))


def _clean_label(value):
    return _clean(value, 40) or CAMERA_DEFAULT_LABEL


def _load_camera_settings():
    saved = {}
    index = os.environ.get("SAFESITE_CAMERA_INDEX")
    try:
        if os.path.exists(CAMERA_SETTINGS_PATH):
            with open(CAMERA_SETTINGS_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
        if index is None:
            index = saved.get("index")
        camera_settings["index"] = max(0, int(index)) if index is not None else 0
    except Exception:
        camera_settings["index"] = 0
    driver = os.environ.get("SAFESITE_CAMERA_DRIVER") or saved.get("driver") or "auto"
    camera_settings["driver"] = driver if driver in CAMERA_DRIVERS else "auto"
    camera_settings["label"] = _clean_label(saved.get("label"))
    source = saved.get("source")
    camera_settings["source"] = source if source in CAMERA_SOURCES else "device"


def _save_camera_settings():
    try:
        with open(CAMERA_SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump({"index": camera_settings["index"], "driver": camera_settings["driver"],
                       "label": camera_settings["label"], "source": camera_settings["source"]}, f)
    except OSError as err:
        print("[Camera] Could not save the camera choice: %s" % err)


_load_camera_settings()


def _thumbnail_data_url(frame, width=240):
    import base64
    height, original_width = frame.shape[:2]
    scale = width / float(original_width)
    small = cv2.resize(frame, (width, max(1, int(height * scale))), interpolation=cv2.INTER_AREA)
    ok, buffer = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])
    if not ok:
        return None
    return "data:image/jpeg;base64," + base64.b64encode(buffer.tobytes()).decode("ascii")


def _probe_camera(index, driver="auto"):
    """Opens a camera briefly. Returns (opened, last_frame_or_None)."""
    cap = _open_camera(index, driver)
    try:
        if not cap.isOpened():
            return False, None
        frame = None
        for _ in range(6):  # the first frames of many cameras are dark while they warm up
            ok, grabbed = cap.read()
            if ok:
                frame = grabbed
            time.sleep(0.08)
        return True, frame
    finally:
        cap.release()


def _camera_entry(index, active, frame):
    entry = {"index": index, "active": active, "available": frame is not None, "thumbnail": None,
             "width": None, "height": None, "dark": False}
    if frame is not None:
        entry["thumbnail"] = _thumbnail_data_url(frame)
        entry["height"], entry["width"] = frame.shape[:2]
        entry["dark"] = float(frame.mean()) < CAMERA_DARK_LEVEL
    return entry


def _requested_driver(data):
    driver = _clean(data.get("driver"), 10).lower() or camera_settings["driver"]
    return driver if driver in CAMERA_DRIVERS else None


def _camera_settings_json():
    return {"index": camera_settings["index"], "driver": camera_settings["driver"],
            "label": camera_settings["label"], "source": camera_settings["source"]}


@app.route("/api/v1/camera/settings", methods=["GET"])
@require_role("ADMIN")
def camera_get_settings():
    return jsonify(dict(_camera_settings_json(), online=camera_is_online()))


@app.route("/api/v1/camera/scan", methods=["POST"])
@require_role("ADMIN")
def camera_scan():
    data = request.get_json(silent=True) or {}
    driver = _requested_driver(data)
    if driver is None:
        return jsonify({"error": "Unknown camera driver."}), 400
    if not camera_scan_lock.acquire(blocking=False):
        return jsonify({"error": "A camera scan is already running."}), 409
    try:
        # Camera numbers mean different devices under different drivers, so only the driver in use has an active one.
        in_use = camera_settings["source"] == "device" and driver == camera_settings["driver"]
        active = camera_settings["index"] if in_use else None
        cameras = []
        for index in range(CAMERA_SCAN_MAX_INDEX + 1):
            if index == active:
                cameras.append(_camera_entry(index, True, get_latest_frame()))
                continue
            opened, frame = _probe_camera(index, driver)
            if opened:
                cameras.append(_camera_entry(index, False, frame))
        return jsonify(cameras)
    finally:
        camera_scan_lock.release()


@app.route("/api/v1/camera/select", methods=["POST"])
@require_role("ADMIN")
def camera_select():
    data = request.get_json(silent=True) or {}
    source = _clean(data.get("source"), 10).lower() or "device"
    if source not in CAMERA_SOURCES:
        return jsonify({"error": "Unknown camera source."}), 400
    if source == "browser":
        # The browser opens the camera (chosen by name) and posts pictures to /api/v1/camera/frame.
        camera_settings["source"] = "browser"
        camera_settings["label"] = _clean_label(data.get("label"))
        _save_camera_settings()
        print("[Camera] Site camera is now a browser camera: %s" % camera_settings["label"])
        return jsonify(_camera_settings_json())

    driver = _requested_driver(data)
    if driver is None:
        return jsonify({"error": "Unknown camera driver."}), 400
    try:
        index = int(data.get("index"))
    except (TypeError, ValueError):
        return jsonify({"error": "Choose a camera number."}), 400
    if not 0 <= index <= CAMERA_SCAN_MAX_INDEX:
        return jsonify({"error": "Camera number must be between 0 and %d." % CAMERA_SCAN_MAX_INDEX}), 400
    if camera_settings["source"] != "device" or index != camera_settings["index"] or driver != camera_settings["driver"]:
        opened, frame = _probe_camera(index, driver)
        if not opened or frame is None:
            return jsonify({"error": "Could not read from camera %d. Another app may be using it." % index}), 400
        camera_settings["index"] = index
        camera_settings["driver"] = driver
        print("[Camera] Switched to camera %d (%s driver)" % (index, driver))
    camera_settings["source"] = "device"
    if data.get("label") is not None:
        camera_settings["label"] = _clean_label(data.get("label"))
    _save_camera_settings()
    return jsonify(_camera_settings_json())


@app.route("/api/v1/camera/frame", methods=["POST"])
@require_role("ADMIN")
def camera_receive_frame():
    """Receives one JPEG picture from the browser camera and makes it the site camera's latest frame."""
    global latest_frame, latest_frame_time
    if camera_settings["source"] != "browser":
        return jsonify({"error": "The site camera is not set to a browser camera."}), 409
    raw = request.get_data()
    if not raw or len(raw) > CAMERA_MAX_FRAME_BYTES:
        return jsonify({"error": "Send one JPEG picture of up to 2 MB."}), 400
    frame = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        return jsonify({"error": "That is not a valid picture."}), 400
    with latest_frame_lock:
        latest_frame = frame
        latest_frame_time = time.time()
    return "", 204


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    init_db()
    cleanup_thread = threading.Thread(target=evidence_cleanup_loop, daemon=True)
    cleanup_thread.start()
    camera_thread = threading.Thread(target=camera_reader_loop, daemon=True)
    camera_thread.start()
    webcam_thread = threading.Thread(target=webcam_detection_loop, daemon=True)
    webcam_thread.start()
    access_thread = threading.Thread(target=access_watcher_loop, daemon=True)
    access_thread.start()
    socketio.run(app, debug=True, host="0.0.0.0", port=5000, use_reloader=False, allow_unsafe_werkzeug=True)