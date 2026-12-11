import sqlite3
con = sqlite3.connect("db.sqlite3")
for r in con.execute("SELECT nombre, imagen FROM productos_producto WHERE imagen IS NOT NULL AND imagen!='' LIMIT 5"):
    print(repr(r[0]), repr(r[1])[:200])
print("con imagen", con.execute("SELECT COUNT(*) FROM productos_producto WHERE imagen IS NOT NULL AND imagen!=''").fetchone()[0])
