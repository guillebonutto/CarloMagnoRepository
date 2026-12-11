"""Copia el catálogo y los comprobantes de Supabase/PostgreSQL al SQLite local.

Está pensado para el POS nativo offline-first: reemplaza el snapshot local por
los datos actuales del servidor y vuelve a aplicar encima las operaciones que
todavía están pendientes de sincronización.
"""
import json
import shutil
import sqlite3
import uuid
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from productos.models import (
    Categoria,
    Color,
    Estilo,
    Marca,
    MovimientoCaja,
    MovimientoStock,
    Producto,
    ProductoStock,
    Talle,
    Tipo,
    Venta,
    VentaItem,
    VentaPago,
)


def _val(value):
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    if hasattr(value, 'isoformat'):
        return value.isoformat(sep=' ')
    if isinstance(value, bool):
        return int(value)
    return value


def _rows(model, fields):
    return [tuple(_val(v) for v in row) for row in model.objects.values_list(*fields).iterator()]


DDL = [
    """CREATE TABLE IF NOT EXISTS pos_sync_queue (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tipo TEXT NOT NULL,
        external_id TEXT NOT NULL UNIQUE,
        numero TEXT NOT NULL DEFAULT '',
        payload TEXT NOT NULL,
        estado TEXT NOT NULL DEFAULT 'pendiente',
        intentos INTEGER NOT NULL DEFAULT 0,
        ultimo_error TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        synced_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS pos_sync_stock (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        queue_id INTEGER NOT NULL,
        stock_id INTEGER NOT NULL,
        cantidad INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS pos_meta (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS productos_venta (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        external_id TEXT NOT NULL UNIQUE,
        numero VARCHAR(30) NOT NULL UNIQUE,
        tipo_comprobante VARCHAR(15) NOT NULL DEFAULT 'TICKET',
        cliente_id INTEGER,
        vendedor_id INTEGER,
        medio_pago VARCHAR(20) NOT NULL DEFAULT 'EFECTIVO',
        subtotal NUMERIC(12,2) NOT NULL DEFAULT 0,
        descuento NUMERIC(12,2) NOT NULL DEFAULT 0,
        total NUMERIC(12,2) NOT NULL DEFAULT 0,
        costo_total_historico NUMERIC(12,2) NOT NULL DEFAULT 0,
        margen_bruto NUMERIC(12,2) NOT NULL DEFAULT 0,
        cae VARCHAR(30) NOT NULL DEFAULT '',
        estado VARCHAR(15) NOT NULL DEFAULT 'COBRADA',
        estado_fiscal VARCHAR(20) NOT NULL DEFAULT 'INTERNA',
        sincronizado INTEGER NOT NULL DEFAULT 0,
        fecha DATETIME NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS productos_ventaitem (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        venta_id INTEGER NOT NULL,
        producto_id INTEGER,
        color_id INTEGER,
        talle_id INTEGER,
        cantidad INTEGER NOT NULL DEFAULT 1,
        precio_unitario NUMERIC(10,2) NOT NULL,
        costo_unitario_historico NUMERIC(10,2) NOT NULL DEFAULT 0,
        subtotal NUMERIC(12,2) NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS productos_ventapago (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        venta_id INTEGER NOT NULL,
        medio_pago VARCHAR(20) NOT NULL DEFAULT 'EFECTIVO',
        monto NUMERIC(12,2) NOT NULL,
        fecha DATETIME NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS productos_movimientocaja (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tipo VARCHAR(10) NOT NULL,
        concepto VARCHAR(160) NOT NULL,
        monto NUMERIC(12,2) NOT NULL,
        medio_pago VARCHAR(20) NOT NULL DEFAULT 'EFECTIVO',
        venta_id INTEGER,
        fecha DATETIME NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS productos_movimientostock (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        external_id TEXT NOT NULL UNIQUE,
        producto_codigo VARCHAR(50) NOT NULL,
        color_nombre VARCHAR(50) NOT NULL DEFAULT '',
        talle_abbr VARCHAR(20) NOT NULL DEFAULT '',
        delta INTEGER NOT NULL,
        motivo VARCHAR(120) NOT NULL DEFAULT '',
        origen VARCHAR(10) NOT NULL DEFAULT 'local',
        sincronizado INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME NOT NULL
    )""",
]


class Command(BaseCommand):
    help = 'Actualiza db.sqlite3 con los datos actuales de Supabase, conservando la cola offline.'

    def handle(self, *args, **options):
        db_path = Path(settings.BASE_DIR) / 'db.sqlite3'
        if not db_path.exists():
            raise SystemExit(f'No existe {db_path}')

        backup = db_path.with_name('db.sqlite3.bak_offlinefirst')
        if not backup.exists():
            shutil.copy2(db_path, backup)
            self.stdout.write(f'Backup creado: {backup.name}')

        conn = sqlite3.connect(db_path)
        conn.execute('PRAGMA foreign_keys = OFF')
        try:
            for sql in DDL:
                conn.execute(sql)

            cols_caja = {r[1] for r in conn.execute('PRAGMA table_info(productos_movimientocaja)')}
            if 'external_id' not in cols_caja:
                conn.execute(
                    'ALTER TABLE productos_movimientocaja '
                    'ADD COLUMN external_id TEXT'
                )
                conn.execute(
                    'CREATE UNIQUE INDEX IF NOT EXISTS idx_movcaja_external_id '
                    'ON productos_movimientocaja(external_id)'
                )

            cols_queue = {r[1] for r in conn.execute('PRAGMA table_info(pos_sync_queue)')}
            if 'numero' not in cols_queue:
                conn.execute("ALTER TABLE pos_sync_queue ADD COLUMN numero TEXT NOT NULL DEFAULT ''")

            cols_prod = {r[1] for r in conn.execute('PRAGMA table_info(productos_producto)')}
            if 'costo_actual' not in cols_prod:
                conn.execute(
                    'ALTER TABLE productos_producto '
                    'ADD COLUMN costo_actual NUMERIC(10,2) DEFAULT 0 NOT NULL'
                )
            if 'calce' not in cols_prod:
                conn.execute(
                    "ALTER TABLE productos_producto "
                    "ADD COLUMN calce VARCHAR(10) NOT NULL DEFAULT ''"
                )

            pendientes = conn.execute(
                "SELECT id, tipo, external_id, payload FROM pos_sync_queue "
                "WHERE COALESCE(estado, 'pendiente') != 'enviado' ORDER BY id"
            ).fetchall()
            ajustes_stock = conn.execute(
                "SELECT q.id, s.stock_id, s.cantidad FROM pos_sync_stock s "
                "JOIN pos_sync_queue q ON q.id = s.queue_id "
                "WHERE COALESCE(q.estado, 'pendiente') != 'enviado'"
            ).fetchall()

            snapshot = self._snapshot()

            with conn:
                self._replace_catalogo(conn, snapshot)
                self._replace_erp(conn, snapshot)
                self._restore_pendientes(conn, pendientes)
                for _queue_id, stock_id, cantidad in ajustes_stock:
                    conn.execute(
                        'UPDATE productos_productostock SET stock = MAX(0, stock - ?) WHERE id = ?',
                        (cantidad, stock_id),
                    )
                for key, value in {
                    'ultima_actualizacion': snapshot['timestamp'],
                    'productos': len(snapshot['productos']),
                    'origen': 'Supabase/PostgreSQL',
                }.items():
                    conn.execute(
                        'INSERT INTO pos_meta(key, value) VALUES (?, ?) '
                        'ON CONFLICT(key) DO UPDATE SET value = excluded.value',
                        (key, str(value)),
                    )
        finally:
            conn.close()

        self.stdout.write(self.style.SUCCESS(
            f' db.sqlite3 actualizado: {len(snapshot["productos"])} productos, '
            f'{len(snapshot["stock"])} variantes, {len(pendientes)} operaciones pendientes conservadas.'
        ))

    def _snapshot(self):
        from django.utils import timezone

        return {
            'timestamp': timezone.now().isoformat(),
            'categorias': _rows(Categoria, ('id', 'nombre', 'descripcion', 'parent_id')),
            'marcas': _rows(Marca, ('id', 'nombre', 'logo', 'website', 'descripcion')),
            'colores': _rows(Color, ('id', 'nombre', 'hex_code', 'order', 'esta_activo')),
            'talles': _rows(Talle, ('id', 'nombre', 'abbreviation', 'order', 'esta_activo')),
            'estilos': _rows(Estilo, ('id', 'nombre', 'order', 'esta_activo')),
            'tipos': _rows(Tipo, ('id', 'nombre', 'order', 'esta_activo')),
            'productos': _rows(Producto, (
                'id', 'nombre', 'descripcion', 'precio', 'imagen', 'created_at', 'updated_at',
                'categoria_id', 'marca_id', 'esta_activo', 'codigo', 'estilo_id', 'tipo_id', 'costo_actual', 'calce',
            )),
            'stock': _rows(ProductoStock, ('id', 'stock', 'color_id', 'talle_id', 'producto_id')),
            'ventas': _rows(Venta, (
                'id', 'external_id', 'numero', 'tipo_comprobante', 'cliente_id', 'vendedor_id',
                'medio_pago', 'subtotal', 'descuento', 'total', 'costo_total_historico',
                'margen_bruto', 'cae', 'estado', 'estado_fiscal', 'sincronizado', 'fecha',
            )),
            'ventaitems': _rows(VentaItem, (
                'id', 'venta_id', 'producto_id', 'color_id', 'talle_id', 'cantidad',
                'precio_unitario', 'costo_unitario_historico', 'subtotal',
            )),
            'ventapagos': _rows(VentaPago, ('id', 'venta_id', 'medio_pago', 'monto', 'fecha')),
            'caja': _rows(MovimientoCaja, (
                'id', 'external_id', 'tipo', 'concepto', 'monto', 'medio_pago', 'venta_id', 'fecha',
            )),
            'movstock': _rows(MovimientoStock, (
                'id', 'external_id', 'producto_codigo', 'color_nombre', 'talle_abbr', 'delta',
                'motivo', 'origen', 'sincronizado', 'created_at',
            )),
        }

    def _insert(self, conn, table, columns, rows):
        if not rows:
            return
        placeholders = ','.join('?' for _ in columns)
        quoted = ','.join(f'"{col}"' for col in columns)
        conn.executemany(
            f'INSERT INTO {table} ({quoted}) VALUES ({placeholders})',
            rows,
        )

    def _replace_catalogo(self, conn, snap):
        for table in (
            'productos_productostock', 'productos_producto', 'productos_marca',
            'productos_categoria', 'productos_color', 'productos_talle',
            'productos_estilo', 'productos_tipo',
        ):
            conn.execute(f'DELETE FROM {table}')

        self._insert(conn, 'productos_categoria', ('id', 'nombre', 'descripcion', 'parent_id'), snap['categorias'])
        self._insert(conn, 'productos_marca', ('id', 'nombre', 'logo', 'website', 'descripcion'), snap['marcas'])
        self._insert(conn, 'productos_color', ('id', 'nombre', 'hex_code', 'order', 'esta_activo'), snap['colores'])
        self._insert(conn, 'productos_talle', ('id', 'nombre', 'abbreviation', 'order', 'esta_activo'), snap['talles'])
        self._insert(conn, 'productos_estilo', ('id', 'nombre', 'order', 'esta_activo'), snap['estilos'])
        self._insert(conn, 'productos_tipo', ('id', 'nombre', 'order', 'esta_activo'), snap['tipos'])
        self._insert(conn, 'productos_producto', (
            'id', 'nombre', 'descripcion', 'precio', 'imagen', 'created_at', 'updated_at',
            'categoria_id', 'marca_id', 'esta_activo', 'codigo', 'estilo_id', 'tipo_id', 'costo_actual', 'calce',
        ), snap['productos'])
        self._insert(conn, 'productos_productostock', (
            'id', 'stock', 'color_id', 'talle_id', 'producto_id',
        ), snap['stock'])

    def _replace_erp(self, conn, snap):
        for table in (
            'productos_ventaitem', 'productos_ventapago', 'productos_movimientocaja',
            'productos_movimientostock', 'productos_venta',
        ):
            conn.execute(f'DELETE FROM {table}')

        self._insert(conn, 'productos_venta', (
            'id', 'external_id', 'numero', 'tipo_comprobante', 'cliente_id', 'vendedor_id',
            'medio_pago', 'subtotal', 'descuento', 'total', 'costo_total_historico',
            'margen_bruto', 'cae', 'estado', 'estado_fiscal', 'sincronizado', 'fecha',
        ), snap['ventas'])
        self._insert(conn, 'productos_ventaitem', (
            'id', 'venta_id', 'producto_id', 'color_id', 'talle_id', 'cantidad',
            'precio_unitario', 'costo_unitario_historico', 'subtotal',
        ), snap['ventaitems'])
        self._insert(conn, 'productos_ventapago', (
            'id', 'venta_id', 'medio_pago', 'monto', 'fecha',
        ), snap['ventapagos'])
        self._insert(conn, 'productos_movimientocaja', (
            'id', 'external_id', 'tipo', 'concepto', 'monto', 'medio_pago', 'venta_id', 'fecha',
        ), snap['caja'])
        self._insert(conn, 'productos_movimientostock', (
            'id', 'external_id', 'producto_codigo', 'color_nombre', 'talle_abbr', 'delta',
            'motivo', 'origen', 'sincronizado', 'created_at',
        ), snap['movstock'])

    def _restore_pendientes(self, conn, pendientes):
        for queue_id, tipo, external_id, payload_raw in pendientes:
            try:
                payload = json.loads(payload_raw)
            except (ValueError, TypeError):
                continue

            if tipo == 'venta':
                numero = payload.get('numero') or f'OFF-{external_id[:8]}'
                if conn.execute('SELECT 1 FROM productos_venta WHERE numero=?', (numero,)).fetchone():
                    numero = f'{numero[:20]}-{external_id[:6]}'
                try:
                    conn.execute(
                        '''INSERT INTO productos_venta
                        (external_id, numero, tipo_comprobante, medio_pago, subtotal, descuento,
                         total, costo_total_historico, margen_bruto, cae, estado, estado_fiscal,
                         sincronizado, fecha)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,'INTERNA',0,?)''',
                        (
                            external_id, numero,
                            payload.get('tipo_comprobante', 'TICKET'),
                            payload.get('medio_pago', 'EFECTIVO'),
                            payload.get('subtotal', 0), payload.get('descuento', 0),
                            payload.get('total', 0), payload.get('costo_total', 0),
                            payload.get('margen', 0), payload.get('cae', ''),
                            payload.get('estado', 'COBRADA'), payload.get('fecha') or '',
                        ),
                    )
                except sqlite3.IntegrityError:
                    continue
                venta_id = conn.execute(
                    'SELECT id FROM productos_venta WHERE external_id=?', (external_id,)
                ).fetchone()[0]

                for index, item in enumerate(payload.get('items') or []):
                    conn.execute(
                        '''INSERT INTO productos_ventaitem
                        (venta_id, producto_id, color_id, talle_id, cantidad, precio_unitario,
                         costo_unitario_historico, subtotal) VALUES (?,?,?,?,?,?,?,?)''',
                        (
                            venta_id, item.get('producto_id'), item.get('color_id'),
                            item.get('talle_id'), item.get('cantidad', 1),
                            item.get('precio_unitario', 0), item.get('costo_unitario', 0),
                            item.get('subtotal', 0),
                        ),
                    )
                    mov_ext = str(uuid.uuid5(uuid.NAMESPACE_URL, f'{external_id}-mov-{index}'))
                    conn.execute(
                        '''INSERT OR IGNORE INTO productos_movimientostock
                        (external_id, producto_codigo, color_nombre, talle_abbr, delta, motivo,
                         origen, sincronizado, created_at) VALUES (?,?,?,?,?,?,'local',0,?)''',
                        (
                            mov_ext, item.get('codigo', ''), item.get('color', ''),
                            item.get('talle', ''), -int(item.get('cantidad', 1)),
                            f"Venta {numero}", payload.get('fecha') or '',
                        ),
                    )
                conn.execute(
                    '''INSERT INTO productos_ventapago (venta_id, medio_pago, monto, fecha)
                    VALUES (?,?,?,?)''',
                    (venta_id, payload.get('medio_pago', 'EFECTIVO'), payload.get('total', 0), payload.get('fecha') or ''),
                )
            elif tipo == 'caja':
                try:
                    conn.execute(
                        '''INSERT OR IGNORE INTO productos_movimientocaja
                        (external_id, tipo, concepto, monto, medio_pago, venta_id, fecha)
                        VALUES (?,?,?,?,?,NULL,?)''',
                        (
                            external_id, payload.get('tipo', 'EGRESO'),
                            payload.get('concepto', ''), payload.get('monto', 0),
                            payload.get('medio_pago', 'EFECTIVO'), payload.get('fecha') or '',
                        ),
                    )
                except sqlite3.IntegrityError:
                    continue
