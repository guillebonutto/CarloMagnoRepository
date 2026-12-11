import sqlite3
con = sqlite3.connect("db.sqlite3")
for table in [
    "productos_producto",
    "productos_productostock",
    "productos_venta",
    "productos_ventaitem",
    "productos_ventapago",
    "productos_movimientocaja",
    "productos_movimientostock",
    "pos_sync_queue",
]:
    print(f"\n== {table} ==")
    rows = list(con.execute(f"PRAGMA table_info({table})"))
    if not rows:
        print("(missing)")
        continue
    for r in rows:
        print(f"{r[1]:32} {r[2]:16} notnull={r[3]} default={r[4]!r} pk={r[5]}")
