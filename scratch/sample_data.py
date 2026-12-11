import sqlite3

con = sqlite3.connect("db.sqlite3")
con.row_factory = sqlite3.Row
for r in con.execute(
    """SELECT p.codigo, p.nombre, p.precio, COALESCE(m.nombre,'') marca,
              COALESCE(s.stock,0) stock, COALESCE(c.nombre,'') color, COALESCE(t.abbreviation,'') talle
       FROM productos_producto p
       LEFT JOIN productos_marca m ON m.id=p.marca_id
       LEFT JOIN productos_productostock s ON s.producto_id=p.id
       LEFT JOIN productos_color c ON c.id=s.color_id
       LEFT JOIN productos_talle t ON t.id=s.talle_id
       WHERE p.esta_activo=1 ORDER BY p.nombre LIMIT 8"""
):
    print(dict(r))
print("productos", con.execute("select count(*) from productos_producto").fetchone()[0])
print("clientes", con.execute("select count(*) from productos_cliente").fetchone()[0])
print("ventas", con.execute("select count(*) from productos_venta").fetchone()[0])
