import sqlite3

conn = sqlite3.connect("violations.db")
cur = conn.cursor()

cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [row[0] for row in cur.fetchall()]
print("TABLES:", tables)

for t in tables:
    print(f"\n--- {t} ---")
    cur.execute(f"PRAGMA table_info({t})")
    for col in cur.fetchall():
        print(col)
    cur.execute(f"SELECT COUNT(*) FROM {t}")
    print("row count:", cur.fetchone()[0])

conn.close()