"""
Step 3A patch for the SafeSite.AI backend (app.py): live webcam video.

What it adds:
  1. One camera-reader thread that keeps the newest webcam frame (a webcam can only be opened once).
  2. A detection loop that runs about 1-2 times per second, so the live view stays current. It still
     logs violations every 8 seconds, with the same rules, cooldown and evidence frames as before.
  3. A live video stream with detection boxes drawn on it:
         http://localhost:5000/api/v1/cameras/CAM01-WEBCAM/stream
  4. /api/v1/cameras and /api/v1/cameras/<id>/detections, which the Live Monitoring page will use.

One behaviour change: evidence images are now saved only when a violation is logged
(before, one image was saved every 8 seconds even when nothing was found).

How to run (backend stopped, script saved in the same folder as app.py):
    python patch_step3a.py

A backup is saved as app.py.before_step3.bak. If any edit does not match your app.py,
nothing is changed.
"""
import codecs
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP_PATH = os.path.join(HERE, "app.py")
BACKUP_PATH = os.path.join(HERE, "app.py.before_step3.bak")

LOOP_START = "def webcam_detection_loop():"
LOOP_END = "        time.sleep(WEBCAM_CAPTURE_INTERVAL_SECONDS)"
LOOP_MUST_CONTAIN = [
    "cv2.VideoCapture(0)",
    "filter_cooldown(",
    "save_violations(all_violations, evidence_filename)",
]

NEW_LIVE_BLOCK = '''# ---------------------------------------------------------------------------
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
    global latest_frame, latest_frame_time
    print("[Webcam Loop] Opening webcam...")
    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        print("[Webcam Loop] ERROR: Could not open webcam. Live view and auto-detection disabled.")
        return

    print("[Webcam Loop] Webcam opened. Reading frames continuously.")
    while True:
        ret, frame = cap.read()
        if not ret:
            time.sleep(0.2)
            continue
        with latest_frame_lock:
            latest_frame = frame
            latest_frame_time = time.time()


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
            if frame is None:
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

        time.sleep(LIVE_DETECTION_INTERVAL_SECONDS)'''

NEW_ROUTES = '''def _highest_risk(analysis):
    if not analysis or not analysis["persons"]:
        return "LOW"
    return max((p["risk"] for p in analysis["persons"]), key=RISK_RANK.get)


def _mjpeg_frames(with_overlay):
    delay = 1.0 / STREAM_FPS
    while True:
        frame = get_latest_frame()
        if frame is not None:
            if with_overlay:
                frame = draw_overlay(frame, get_latest_analysis())
            ok, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, STREAM_JPEG_QUALITY])
            if ok:
                yield b"--frame\\r\\nContent-Type: image/jpeg\\r\\n\\r\\n" + buffer.tobytes() + b"\\r\\n"
        time.sleep(delay)


@app.route("/api/v1/cameras", methods=["GET"])
def get_cameras():
    analysis = get_latest_analysis()
    persons = analysis["persons"] if analysis else []
    stream_url = request.host_url.rstrip("/") + "/api/v1/cameras/" + WEBCAM_CAMERA_ID + "/stream"
    return jsonify([{
        "id": WEBCAM_CAMERA_ID,
        "name": "CAM01: Laptop Webcam",
        "location": "Laptop webcam",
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


@app.route("/health", methods=["GET"])'''

SIMPLE_EDITS = [
    (
        "import Response",
        "from flask import Flask, request, jsonify, send_from_directory",
        "from flask import Flask, request, jsonify, send_from_directory, Response",
    ),
    (
        "/detect: lock the model",
        '''    file.save(evidence_path)

    results = model.predict(source=evidence_path, conf=0.3, verbose=False)''',
        '''    file.save(evidence_path)

    with model_lock:
        results = model.predict(source=evidence_path, conf=0.3, verbose=False)''',
    ),
    (
        "new camera routes",
        '@app.route("/health", methods=["GET"])',
        NEW_ROUTES,
    ),
    (
        "start the camera thread",
        '''    webcam_thread = threading.Thread(target=webcam_detection_loop, daemon=True)
    webcam_thread.start()''',
        '''    camera_thread = threading.Thread(target=camera_reader_loop, daemon=True)
    camera_thread.start()
    webcam_thread = threading.Thread(target=webcam_detection_loop, daemon=True)
    webcam_thread.start()''',
    ),
]


def main():
    if not os.path.exists(APP_PATH):
        sys.exit("Could not find app.py next to this script. Save patch_step3a.py in the "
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

    if "def camera_reader_loop" in text:
        print("app.py already has this patch. Nothing to do.")
        return

    problems = []

    # The detection loop is replaced as a whole, from its first line to its last line.
    if text.count(LOOP_START) != 1:
        problems.append("  - detection loop: start not found exactly once")
    if text.count(LOOP_END) != 1:
        problems.append("  - detection loop: end not found exactly once")
    loop_start = text.find(LOOP_START)
    loop_end = text.find(LOOP_END) + len(LOOP_END)
    if not problems:
        old_loop = text[loop_start:loop_end]
        for needle in LOOP_MUST_CONTAIN:
            if needle not in old_loop:
                problems.append("  - detection loop: expected to find %s inside it" % needle)

    for name, old, new in SIMPLE_EDITS:
        found = text.count(old)
        if found != 1:
            problems.append("  - %s: expected 1 match, found %d" % (name, found))

    if problems:
        print("No changes were made. These edits did not match your app.py:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    text = text[:loop_start] + NEW_LIVE_BLOCK + text[loop_end:]
    print("  applied: live camera reader, live detection loop, video overlay")
    for name, old, new in SIMPLE_EDITS:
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
    print("Done. Backup saved as app.py.before_step3.bak")
    print("Now restart the backend:  python app.py")


if __name__ == "__main__":
    main()
