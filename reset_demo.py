import sqlite3
import os
import glob

# --- Reset the violations table ---
conn = sqlite3.connect("violations.db")
cur = conn.cursor()

cur.execute("SELECT COUNT(*) FROM violations")
before = cur.fetchone()[0]

cur.execute("DELETE FROM violations")

# Reset autoincrement counter if sqlite_sequence exists
cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='sqlite_sequence'")
if cur.fetchone():
    cur.execute("DELETE FROM sqlite_sequence WHERE name='violations'")

conn.commit()

cur.execute("SELECT COUNT(*) FROM violations")
after = cur.fetchone()[0]
conn.close()

print(f"violations table: {before} rows -> {after} rows")

# --- Clear evidence folder (keep the folder itself) ---
evidence_dir = "evidence"
removed = 0
if os.path.isdir(evidence_dir):
    for f in glob.glob(os.path.join(evidence_dir, "*")):
        if os.path.isfile(f):
            os.remove(f)
            removed += 1

print(f"evidence folder: removed {removed} file(s)")
print("\nReset complete. Ready for a clean demo run.")