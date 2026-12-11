import sqlite3

con = sqlite3.connect("db.sqlite3")
tables = [r[0] for r in con.execute(
    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
)]
for name in tables:
    if name.startswith("productos_") or name.startswith("pos_"):
        cols = [r[1] for r in con.execute(f"PRAGMA table_info({name})")]
        print(f"{name}: {', '.join(cols)}")
