"""
Step 1 patch for the SafeSite.AI backend (app.py).

What it changes:
  1. Workers page bug: a worker's violations are grouped by evidence frame instead of by
     exact timestamp, so Helmet / Vest status no longer ignores violations from the same frame.
  2. Real confidence: adds a 'confidence' column to the violations table (existing data is kept),
     saves it, sends it in the live push, and returns it from /api/v1/violations.
  3. The site safety score can no longer drop below 0 (Dashboard and generated reports).

How to run (backend stopped, script saved in the same folder as app.py):
    python patch_step1.py

A backup is saved as app.py.before_step1.bak. If any edit does not match your app.py,
nothing is changed.
"""
import codecs
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP_PATH = os.path.join(HERE, "app.py")
BACKUP_PATH = os.path.join(HERE, "app.py.before_step1.bak")

EDITS = []


def edit(name, old, new):
    EDITS.append((name, old, new))


# ---- Fix 3 (helper): site score that never goes below 0 --------------------------------
edit(
    "site score helper",
    '''def get_worker_info(worker_id):
    return WORKER_INFO.get(worker_id, {"name": f"Unknown ({worker_id})", "zone": "Unassigned Zone"})
''',
    '''def get_worker_info(worker_id):
    return WORKER_INFO.get(worker_id, {"name": f"Unknown ({worker_id})", "zone": "Unassigned Zone"})


def calculate_site_safety_score(total_violations, total_workers):
    """Site score = 100 - (violations per worker x 15), never below 0."""
    return round(max(0.0, 100 - (total_violations / max(total_workers, 1)) * 15), 1)
''',
)

# ---- Fix 2: confidence column ---------------------------------------------------------
edit(
    "database: confidence column",
    '''            evidence_image_url TEXT,
            notes TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS reports (''',
    '''            evidence_image_url TEXT,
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
        CREATE TABLE IF NOT EXISTS reports (''',
)

edit(
    "save: insert columns",
    '''evidence_image_url, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
    '''evidence_image_url, notes, confidence)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
)

edit(
    "save: insert values",
    '''            evidence_url,
            None
        ))''',
    '''            evidence_url,
            None,
            v.get("confidence")
        ))''',
)

edit(
    "save: live push payload",
    '''            "notes": None
        })
    conn.commit()''',
    '''            "notes": None,
            "confidence": v.get("confidence")
        })
    conn.commit()''',
)

edit(
    "violations API: select confidence",
    '''query = "SELECT id, timestamp, worker_id, worker_name, violation_type, risk_level, status, location, camera_id, evidence_image_url, notes FROM violations"''',
    '''query = "SELECT id, timestamp, worker_id, worker_name, violation_type, risk_level, status, location, camera_id, evidence_image_url, notes, confidence FROM violations"''',
)

edit(
    "violations API: return confidence",
    '''            "notes": row[10]
        })''',
    '''            "notes": row[10],
            "confidence": row[11]
        })''',
)

# ---- Fix 1: Workers page helmet / vest status -----------------------------------------
edit(
    "workers: read the evidence frame",
    '''        SELECT worker_id, violation_type, timestamp
        FROM violations
        ORDER BY timestamp DESC
    """).fetchall()
    conn.close()

    worker_violations = {}
    for worker_id, vtype, ts in rows:
        worker_violations.setdefault(worker_id, []).append((vtype, ts))''',
    '''        SELECT worker_id, violation_type, timestamp, evidence_image_url
        FROM violations
        ORDER BY timestamp DESC
    """).fetchall()
    conn.close()

    worker_violations = {}
    for worker_id, vtype, ts, frame in rows:
        worker_violations.setdefault(worker_id, []).append((vtype, ts, frame))''',
)

edit(
    "workers: group by frame",
    '''            latest_ts = v_list[0][1]
            latest_types = [vtype for vtype, ts in v_list if ts == latest_ts]''',
    '''            # Group by evidence frame: every violation from one camera frame shares the same
            # image, even though each one has its own microsecond timestamp.
            latest_frame = v_list[0][2]
            latest_types = [vtype for vtype, ts, frame in v_list if frame == latest_frame]''',
)

# ---- Fix 3: use the helper in both places ---------------------------------------------
edit(
    "site score: dashboard",
    '''    site_safety_score = round(100 - (total_violations / max(total_workers, 1)) * 15, 1)

    return jsonify({''',
    '''    site_safety_score = calculate_site_safety_score(total_violations, total_workers)

    return jsonify({''',
)

edit(
    "site score: generated reports",
    '''    site_safety_score = round(100 - (total_violations / max(total_workers, 1)) * 15, 1)

    type_counts = {}''',
    '''    site_safety_score = calculate_site_safety_score(total_violations, total_workers)

    type_counts = {}''',
)


def main():
    if not os.path.exists(APP_PATH):
        sys.exit("Could not find app.py next to this script. Save patch_step1.py in the "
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

    if "calculate_site_safety_score" in text:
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
    print("Done. Backup saved as app.py.before_step1.bak")
    print("Now restart the backend:  python app.py")


if __name__ == "__main__":
    main()
