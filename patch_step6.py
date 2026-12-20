"""
Step 6 patch for the SafeSite.AI backend (app.py).

1. Scores use a time window. Site score, worker scores, analytics and generated reports count only
   the last 30 days (SCORE_WINDOW_DAYS), so a score can recover. Violation history is untouched.
2. Reports state their real period, e.g. "Last 30 days (29 Sep 2026 to 29 Oct 2026)", and count only
   that period. Reports saved earlier are relabelled "All recorded violations" (that is what they counted).
3. The Analytics "critical" line now shows real numbers instead of always 0.
4. The camera reconnects by itself if it cannot be opened or stops delivering frames. While it is
   offline the live view shows "CAMERA OFFLINE" and no new detections are made from a frozen picture.
5. Evidence photos older than 30 days (EVIDENCE_KEEP_DAYS) are deleted automatically (they show faces).

Run with the backend stopped, from the folder that holds app.py:
    python patch_step6.py
A backup is saved as app.py.before_step6.bak. If anything does not match, nothing is changed.
"""
import codecs
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP_PATH = os.path.join(HERE, "app.py")
BACKUP_PATH = os.path.join(HERE, "app.py.before_step6.bak")

CAMERA_START = "def camera_reader_loop():"
CAMERA_END = "def analyze_frame(result):"
CAMERA_MUST_CONTAIN = ["cv2.VideoCapture(0)", "latest_frame_time = time.time()"]

NEW_CAMERA_BLOCK = '''def camera_reader_loop():
    """Keep the newest webcam frame in memory. If the camera cannot be opened, or stops delivering
    frames (unplugged, taken by another app), keep retrying instead of giving up."""
    global latest_frame, latest_frame_time
    cap = None
    failed_reads = 0
    retry_seconds = 2.0

    while True:
        if cap is None:
            print("[Webcam Loop] Opening webcam...")
            cap = cv2.VideoCapture(0)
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


'''

EDITS = [
    ("import timedelta",
     "from datetime import datetime\n",
     "from datetime import datetime, timedelta\n"),

    ("score window helper",
     "    return round(max(0.0, 100 - (total_violations / max(total_workers, 1)) * 15), 1)\n",
     '''    return round(max(0.0, 100 - (total_violations / max(total_workers, 1)) * 15), 1)


SCORE_WINDOW_DAYS = 30   # scores, analytics and reports count only this many recent days
EVIDENCE_KEEP_DAYS = 30  # evidence photos older than this are deleted


def window_start():
    """ISO timestamp where the scoring window begins (violation timestamps are stored as ISO text)."""
    return (datetime.now() - timedelta(days=SCORE_WINDOW_DAYS)).isoformat()
'''),

    ("relabel old reports",
     "    seed_workers_and_users(conn)\n    conn.commit()\n",
     '''    seed_workers_and_users(conn)
    # Reports made before the 30-day window counted every recorded violation; say so honestly.
    conn.execute("UPDATE reports SET date_range = 'All recorded violations' WHERE date_range = 'Current Month to Date'")
    conn.commit()
'''),

    ("workers: only the last 30 days",
     '''        SELECT worker_id, violation_type, timestamp, evidence_image_url
        FROM violations
        ORDER BY timestamp DESC
    """).fetchall()''',
     '''        SELECT worker_id, violation_type, timestamp, evidence_image_url
        FROM violations
        WHERE timestamp >= ?
        ORDER BY timestamp DESC
    """, (window_start(),)).fetchall()'''),

    ("my summary: only the last 30 days",
     '''        worker = {
            "id": user["workerId"], "name": info["name"], "role": info["role"],
            "assignedZone": info["zone"], "violationCount": len(rows),
            "safetyScore": max(0, 100 - len(rows) * 15),
        }''',
     '''        recent = sum(1 for r in rows if r[1] >= window_start())
        worker = {
            "id": user["workerId"], "name": info["name"], "role": info["role"],
            "assignedZone": info["zone"], "violationCount": recent,
            "safetyScore": max(0, 100 - recent * 15),
        }'''),

    ("analytics: only the last 30 days",
     '''        SELECT worker_id, violation_type, risk_level, timestamp
        FROM violations
    """).fetchall()''',
     '''        SELECT worker_id, violation_type, risk_level, timestamp
        FROM violations
        WHERE timestamp >= ?
    """, (window_start(),)).fetchall()'''),

    ("analytics: real critical count per day",
     '''    violations_per_day = [
        {"date": d, "count": c, "criticalCount": 0}
        for d, c in sorted(day_counts.items())
    ]''',
     '''    critical_by_day = {}
    for r in rows:
        if r[2] == "CRITICAL":
            critical_by_day[r[3][:10]] = critical_by_day.get(r[3][:10], 0) + 1
    violations_per_day = [
        {"date": d, "count": c, "criticalCount": critical_by_day.get(d, 0)}
        for d, c in sorted(day_counts.items())
    ]'''),

    ("report: only the last 30 days",
     '''    rows = conn.execute("SELECT violation_type, risk_level, status FROM violations").fetchall()''',
     '''    rows = conn.execute("SELECT violation_type, risk_level, status FROM violations WHERE timestamp >= ?",
                        (window_start(),)).fetchall()'''),

    ("report: real period label",
     '''    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn.execute("""
        INSERT INTO reports''',
     '''    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    window_end = datetime.now()
    window_begin = window_end - timedelta(days=SCORE_WINDOW_DAYS)
    date_range = "Last %d days (%s to %s)" % (
        SCORE_WINDOW_DAYS, window_begin.strftime("%d %b %Y"), window_end.strftime("%d %b %Y"))

    conn.execute("""
        INSERT INTO reports'''),

    ("report: save the label",
     '''report_id, generated_at, site_name, "Current Month to Date",''',
     '''report_id, generated_at, site_name, date_range,'''),

    ("report: return the label",
     '''"dateRange": "Current Month to Date",''',
     '''"dateRange": date_range,'''),

    ("PDF wording",
     '''"<b>Site safety score = 100 - (violations / workers audited x 15)</b>, and never goes below 0. "''',
     '''"<b>Site safety score = 100 - (violations / workers audited x 15)</b>, counting only the violations "
        "inside the audit period, and never goes below 0. "'''),

    ("video shows CAMERA OFFLINE",
     '''        frame = get_latest_frame()
        if frame is not None:
            if with_overlay:
                frame = draw_overlay(frame, get_latest_analysis())''',
     '''        frame = get_latest_frame()
        online = camera_is_online()
        if frame is not None and not online:
            frame = offline_frame(frame)
        if frame is not None:
            if with_overlay and online:
                frame = draw_overlay(frame, get_latest_analysis())'''),

    ("no detections while the camera is offline",
     '''            frame = get_latest_frame()
            if frame is None:
                time.sleep(0.5)
                continue''',
     '''            frame = get_latest_frame()
            if frame is None or not camera_is_online():
                time.sleep(0.5)
                continue'''),

    ("start the evidence cleanup",
     '''    camera_thread = threading.Thread(target=camera_reader_loop, daemon=True)
    camera_thread.start()''',
     '''    cleanup_thread = threading.Thread(target=evidence_cleanup_loop, daemon=True)
    cleanup_thread.start()
    camera_thread = threading.Thread(target=camera_reader_loop, daemon=True)
    camera_thread.start()'''),
]


def main():
    if not os.path.exists(APP_PATH):
        sys.exit("Could not find app.py next to this script. Save patch_step6.py in the "
                 "folder that holds app.py and run it again.")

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

    if "def delete_old_evidence" in text:
        print("app.py already has this patch. Nothing to do.")
        return

    problems = []
    for name, old, new in EDITS:
        found = text.count(old)
        if found != 1:
            problems.append("  - %s: expected 1 match, found %d" % (name, found))

    if text.count(CAMERA_START) != 1 or text.count(CAMERA_END) != 1:
        problems.append("  - camera reader: start or end not found exactly once")
    else:
        start, end = text.index(CAMERA_START), text.index(CAMERA_END)
        if start > end:
            problems.append("  - camera reader: unexpected order in the file")
        else:
            old_block = text[start:end]
            for needle in CAMERA_MUST_CONTAIN:
                if needle not in old_block:
                    problems.append("  - camera reader: expected to find %s inside it" % needle)

    if problems:
        print("No changes were made. These edits did not match your app.py:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    start, end = text.index(CAMERA_START), text.index(CAMERA_END)
    text = text[:start] + NEW_CAMERA_BLOCK + text[end:]
    print("  applied: camera auto-reconnect, offline notice, evidence cleanup")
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
    print("Done. Backup saved as app.py.before_step6.bak")
    print("Now restart the backend:  python app.py")


if __name__ == "__main__":
    main()
