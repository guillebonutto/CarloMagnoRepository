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
    Cliente,
    Color,
    Estilo,
    Marca,
    MovimientoCaja,
    MovimientoCuentaCorriente,
    MovimientoStock,
    Producto,
    ProductoStock,
    RubroCaja,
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


def _ensure_columns(conn, table, columns):
    existing = {row[1] for row in conn.execute(f'PRAGMA table_info({table})')}
    for name, definition in columns.items():
        if name not in existing:
            conn.execute(f'ALTER TABLE {table} ADD COLUMN {name} {definition}')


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
        external_id TEXT,
        venta_id INTEGER,
        pedido_id INTEGER,
        cliente_id INTEGER,
        medio_pago VARCHAR(20) NOT NULL DEFAULT 'EFECTIVO',
        monto NUMERIC(12,2) NOT NULL,
        external_payment_id VARCHAR(50),
        estado VARCHAR(12) NOT NULL DEFAULT 'CONFIRMADO',
        movimiento_caja_id INTEGER,
        monto_recibido NUMERIC(12,2) NOT NULL DEFAULT 0,
        vuelto NUMERIC(12,2) NOT NULL DEFAULT 0,
        fecha DATETIME NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS productos_movimientocaja (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        external_id TEXT,
        tipo VARCHAR(10) NOT NULL,
        rubro_id INTEGER,
        legacy_uncategorized INTEGER NOT NULL DEFAULT 0,
        concepto VARCHAR(160) NOT NULL,
        monto NUMERIC(12,2) NOT NULL,
        medio_pago VARCHAR(20) NOT NULL DEFAULT 'EFECTIVO',
        venta_id INTEGER,
        fecha DATETIME NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS productos_rubrocaja (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        external_id TEXT UNIQUE,
        nombre VARCHAR(80) NOT NULL,
        tipo VARCHAR(10) NOT NULL DEFAULT 'EGRESO'
    )""",
    """CREATE TABLE IF NOT EXISTS productos_cliente (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        external_id TEXT UNIQUE,
        tratamiento VARCHAR(10) NOT NULL DEFAULT 'SR',
        nombre VARCHAR(100) NOT NULL,
        apellidos VARCHAR(100) NOT NULL,
        email VARCHAR(254) NOT NULL DEFAULT '',
        ventas_totales NUMERIC(10,2) NOT NULL DEFAULT 0,
        activado INTEGER NOT NULL DEFAULT 1,
        boletin INTEGER NOT NULL DEFAULT 0,
        ofertas_asociados INTEGER NOT NULL DEFAULT 0,
        fecha_registro DATETIME NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS productos_movimientocuentacorriente (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        external_id TEXT UNIQUE,
        cliente_id INTEGER NOT NULL,
        venta_id INTEGER,
        cash_movement_id INTEGER,
        venta_pago_id INTEGER,
        fecha DATETIME NOT NULL,
        tipo VARCHAR(15) NOT NULL DEFAULT 'CARGO',
        concepto VARCHAR(160) NOT NULL,
        monto NUMERIC(12,2) NOT NULL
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

            _ensure_columns(conn, 'productos_ventapago', {
                'external_id': 'TEXT',
                'pedido_id': 'INTEGER',
                'cliente_id': 'INTEGER',
                'external_payment_id': 'VARCHAR(50)',
                'estado': "VARCHAR(12) NOT NULL DEFAULT 'CONFIRMADO'",
                'movimiento_caja_id': 'INTEGER',
                'monto_recibido': 'NUMERIC(12,2) NOT NULL DEFAULT 0',
                'vuelto': 'NUMERIC(12,2) NOT NULL DEFAULT 0',
            })
            _ensure_columns(conn, 'productos_movimientocaja', {
                'external_id': 'TEXT',
                'rubro_id': 'INTEGER',
                'legacy_uncategorized': 'INTEGER NOT NULL DEFAULT 0',
            })
            _ensure_columns(conn, 'productos_cliente', {
                'external_id': 'TEXT',
            })
            _ensure_columns(conn, 'productos_movimientocuentacorriente', {
                'external_id': 'TEXT',
                'venta_id': 'INTEGER',
                'cash_movement_id': 'INTEGER',
                'venta_pago_id': 'INTEGER',
            })
            conn.execute(
                'CREATE UNIQUE INDEX IF NOT EXISTS idx_movcaja_external_id '
                'ON productos_movimientocaja(external_id)'
            )
            conn.execute(
                'CREATE UNIQUE INDEX IF NOT EXISTS idx_ventapago_external_id '
                'ON productos_ventapago(external_id) WHERE external_id IS NOT NULL'
            )
            conn.execute(
                'CREATE UNIQUE INDEX IF NOT EXISTS idx_ventapago_external_payment_id '
                'ON productos_ventapago(external_payment_id) '
                'WHERE external_payment_id IS NOT NULL'
            )
            conn.execute(
                'CREATE UNIQUE INDEX IF NOT EXISTS idx_cliente_external_id '
                'ON productos_cliente(external_id) WHERE external_id IS NOT NULL'
            )
            conn.execute(
                'CREATE UNIQUE INDEX IF NOT EXISTS idx_rubrocaja_external_id '
                'ON productos_rubrocaja(external_id) WHERE external_id IS NOT NULL'
            )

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
            'rubros': _rows(RubroCaja, ('id', 'external_id', 'nombre', 'tipo')),
            'clientes': _rows(Cliente, (
                'id', 'external_id', 'tratamiento', 'nombre', 'apellidos', 'email',
                'ventas_totales', 'activado', 'boletin', 'ofertas_asociados', 'fecha_registro',
            )),
            'productos': _rows(Producto, (
                'id', 'nombre', 'descripcion', 'precio', 'imagen', 'created_at', 'updated_at',
                'categoria_id', 'marca_id', 'esta_activo', 'codigo', 'estilo_id', 'tipo_id', 'costo_actual', 'calce',
            )),
            'stock': _rows(ProductoStock, ('id', 'stock', 'color_id', 'talle_id', 'producto_id')),
            'ventas': _rows(Venta, (
                'id', 'external_id', 'numero', 'tipo_comprobante', 'cliente__external_id', 'vendedor_id',
                'medio_pago', 'subtotal', 'descuento', 'total', 'costo_total_historico',
                'margen_bruto', 'cae', 'estado', 'estado_fiscal', 'sincronizado', 'fecha',
            )),
            'ventaitems': _rows(VentaItem, (
                'id', 'venta_id', 'producto_id', 'color_id', 'talle_id', 'cantidad',
                'precio_unitario', 'costo_unitario_historico', 'subtotal',
            )),
            'ventapagos': _rows(VentaPago, (
                'id', 'external_id', 'venta_id', 'pedido_id', 'cliente__external_id',
                'medio_pago', 'monto', 'external_payment_id', 'estado',
                'movimiento_caja_id', 'monto_recibido', 'vuelto', 'fecha',
            )),
            'caja': _rows(MovimientoCaja, (
                'id', 'external_id', 'tipo', 'rubro__external_id', 'legacy_uncategorized',
                'concepto', 'monto', 'medio_pago', 'venta_id', 'fecha',
            )),
            'cuenta_corriente': _rows(MovimientoCuentaCorriente, (
                'id', 'external_id', 'cliente__external_id', 'venta_id',
                'venta_pago_id', 'fecha', 'tipo', 'concepto', 'monto',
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

    def _upsert_external(self, conn, table, columns, rows):
        names = tuple(columns)
        external_index = names.index('external_id')
        update_columns = [name for name in names if name not in {'id', 'external_id'}]
        for row in rows:
            external_id = row[external_index]
            local = conn.execute(
                f'SELECT id FROM {table} WHERE external_id=?',
                (external_id,),
            ).fetchone()
            if local:
                assignments = ','.join(f'"{name}"=?' for name in update_columns)
                conn.execute(
                    f'UPDATE {table} SET {assignments} WHERE id=?',
                    tuple(row[names.index(name)] for name in update_columns) + (local[0],),
                )
            else:
                insert_columns = [name for name in names if name != 'id']
                quoted = ','.join(f'"{name}"' for name in insert_columns)
                placeholders = ','.join('?' for _ in insert_columns)
                conn.execute(
                    f'INSERT INTO {table} ({quoted}) VALUES ({placeholders})',
                    tuple(row[names.index(name)] for name in insert_columns),
                )

    def _local_id(self, conn, table, external_id):
        if not external_id:
            return None
        row = conn.execute(
            f'SELECT id FROM {table} WHERE external_id=?',
            (external_id,),
        ).fetchone()
        return row[0] if row else None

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
        self._upsert_external(
            conn,
            'productos_rubrocaja',
            ('id', 'external_id', 'nombre', 'tipo'),
            snap['rubros'],
        )
        self._upsert_external(
            conn,
            'productos_cliente',
            (
                'id', 'external_id', 'tratamiento', 'nombre', 'apellidos', 'email',
                'ventas_totales', 'activado', 'boletin', 'ofertas_asociados', 'fecha_registro',
            ),
            snap['clientes'],
        )

    def _replace_erp(self, conn, snap):
        for table in (
            'productos_movimientocuentacorriente', 'productos_ventaitem',
            'productos_ventapago', 'productos_movimientocaja',
            'productos_movimientostock', 'productos_venta',
        ):
            conn.execute(f'DELETE FROM {table}')

        ventas = []
        for row in snap['ventas']:
            values = list(row)
            values[4] = self._local_id(conn, 'productos_cliente', values[4])
            ventas.append(tuple(values))
        self._insert(conn, 'productos_venta', (
            'id', 'external_id', 'numero', 'tipo_comprobante', 'cliente_id', 'vendedor_id',
            'medio_pago', 'subtotal', 'descuento', 'total', 'costo_total_historico',
            'margen_bruto', 'cae', 'estado', 'estado_fiscal', 'sincronizado', 'fecha',
        ), ventas)
        self._insert(conn, 'productos_ventaitem', (
            'id', 'venta_id', 'producto_id', 'color_id', 'talle_id', 'cantidad',
            'precio_unitario', 'costo_unitario_historico', 'subtotal',
        ), snap['ventaitems'])
        pagos = []
        for row in snap['ventapagos']:
            values = list(row)
            values[4] = self._local_id(conn, 'productos_cliente', values[4])
            pagos.append(tuple(values))
        self._insert(conn, 'productos_ventapago', (
            'id', 'external_id', 'venta_id', 'pedido_id', 'cliente_id', 'medio_pago',
            'monto', 'external_payment_id', 'estado', 'movimiento_caja_id',
            'monto_recibido', 'vuelto', 'fecha',
        ), pagos)
        movimientos = []
        for row in snap['caja']:
            values = list(row)
            values[3] = self._local_id(conn, 'productos_rubrocaja', values[3])
            if values[3] is None:
                values[4] = 1
            movimientos.append(tuple(values))
        self._insert(conn, 'productos_movimientocaja', (
            'id', 'external_id', 'tipo', 'rubro_id', 'legacy_uncategorized',
            'concepto', 'monto', 'medio_pago', 'venta_id', 'fecha',
        ), movimientos)
        cuenta_corriente = []
        for row in snap['cuenta_corriente']:
            values = list(row)
            values[2] = self._local_id(conn, 'productos_cliente', values[2])
            cuenta_corriente.append(tuple(values))
        self._insert(conn, 'productos_movimientocuentacorriente', (
            'id', 'external_id', 'cliente_id', 'venta_id', 'venta_pago_id',
            'fecha', 'tipo', 'concepto', 'monto',
        ), cuenta_corriente)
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
                client_id = self._local_id(
                    conn, 'productos_cliente', payload.get('cliente_external_id')
                )
                try:
                    conn.execute(
                        '''INSERT INTO productos_venta
                        (external_id, numero, tipo_comprobante, cliente_id, medio_pago, subtotal, descuento,
                         total, costo_total_historico, margen_bruto, cae, estado, estado_fiscal,
                         sincronizado, fecha)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'INTERNA',0,?)''',
                        (
                            external_id, numero,
                            payload.get('tipo_comprobante', 'TICKET'),
                            client_id,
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
                pagos = payload.get('pagos') or [{
                    'medio_pago': payload.get('medio_pago', 'EFECTIVO'),
                    'monto': payload.get('total', 0),
                }]
                sales_rubro = conn.execute(
                    "SELECT id FROM productos_rubrocaja "
                    "WHERE nombre='Ventas' COLLATE NOCASE AND tipo='INGRESO' ORDER BY id LIMIT 1"
                ).fetchone()
                for index, pago in enumerate(pagos):
                    payment_external_id = pago.get('external_id') or str(
                        uuid.uuid5(uuid.NAMESPACE_URL, f'{external_id}-payment-{index}')
                    )
                    medium = str(
                        pago.get('medio_pago') or payload.get('medio_pago', 'EFECTIVO')
                    ).upper()
                    amount = pago.get('monto', payload.get('total', 0))
                    movement_external_id = pago.get('cash_movement_external_id')
                    cash_id = None
                    if medium != 'CTA_CTE' and movement_external_id:
                        if not sales_rubro:
                            raise ValueError(
                                'Falta el rubro de ingreso Ventas para restaurar el pago offline.'
                            )
                        conn.execute(
                            '''INSERT OR IGNORE INTO productos_movimientocaja
                            (external_id, tipo, rubro_id, legacy_uncategorized, concepto,
                             monto, medio_pago, venta_id, fecha)
                            VALUES (?, 'INGRESO', ?, 0, ?, ?, ?, ?, ?)''',
                            (
                                movement_external_id, sales_rubro[0],
                                f'Venta {numero} ({medium})', amount, medium,
                                venta_id, payload.get('fecha') or '',
                            ),
                        )
                        cash_row = conn.execute(
                            'SELECT id FROM productos_movimientocaja WHERE external_id=?',
                            (movement_external_id,),
                        ).fetchone()
                        cash_id = cash_row[0] if cash_row else None
                    conn.execute(
                        '''INSERT OR IGNORE INTO productos_ventapago
                        (external_id, venta_id, cliente_id, medio_pago, monto, estado,
                         movimiento_caja_id, fecha)
                        VALUES (?, ?, NULL, ?, ?, ?, ?, ?)''',
                        (
                            payment_external_id, venta_id, medium, amount,
                            'PENDIENTE' if medium == 'CTA_CTE' else 'CONFIRMADO',
                            cash_id, payload.get('fecha') or '',
                        ),
                    )
                    if medium == 'CTA_CTE':
                        if client_id is None:
                            raise ValueError(
                                'No se pudo resolver el UUID del cliente de la venta a cuenta corriente.'
                            )
                        conn.execute(
                            '''INSERT OR IGNORE INTO productos_movimientocuentacorriente
                            (external_id, cliente_id, venta_id, venta_pago_id, fecha, tipo, concepto, monto)
                            VALUES (?, ?, ?, (SELECT id FROM productos_ventapago WHERE external_id=?),
                                    ?, 'CARGO', ?, ?)''',
                            (
                                payment_external_id, client_id, venta_id, payment_external_id,
                                payload.get('fecha') or '', f'Venta {numero}', amount,
                            ),
                        )
            elif tipo == 'caja':
                try:
                    rubro_external_id = payload.get('rubro_external_id')
                    rubro_id = self._local_id(
                        conn, 'productos_rubrocaja', rubro_external_id
                    )
                    conn.execute(
                        '''INSERT OR IGNORE INTO productos_movimientocaja
                        (external_id, tipo, rubro_id, legacy_uncategorized, concepto,
                         monto, medio_pago, venta_id, fecha)
                        VALUES (?,?,?,?,?,?,?,NULL,?)''',
                        (
                            external_id, payload.get('tipo', 'EGRESO'), rubro_id,
                            0 if rubro_id is not None else 1,
                            payload.get('concepto', ''), payload.get('monto', 0),
                            payload.get('medio_pago', 'EFECTIVO'), payload.get('fecha') or '',
                        ),
                    )
                except sqlite3.IntegrityError:
                    continue
            elif tipo == 'cuenta':
                entity_type = str(payload.get('entidad_tipo') or '').lower()
                movement_type = str(payload.get('tipo') or '').upper()
                if entity_type == 'cliente':
                    client_id = self._local_id(
                        conn, 'productos_cliente', payload.get('cliente_external_id')
                    )
                    if client_id is None:
                        raise ValueError(
                            'No se pudo resolver el UUID del cliente en una operación pendiente.'
                        )
                    if movement_type == 'PAGO' and payload.get('cash_movement_external_id'):
                        cash_external_id = payload['cash_movement_external_id']
                        sales_rubro = conn.execute(
                            "SELECT id FROM productos_rubrocaja "
                            "WHERE nombre='Ventas' COLLATE NOCASE AND tipo='INGRESO' ORDER BY id LIMIT 1"
                        ).fetchone()
                        if not sales_rubro:
                            raise ValueError('Falta el rubro de ingreso Ventas para restaurar el cobro.')
                        conn.execute(
                            '''INSERT OR IGNORE INTO productos_movimientocaja
                            (external_id, tipo, rubro_id, legacy_uncategorized, concepto,
                             monto, medio_pago, fecha)
                            VALUES (?, 'INGRESO', ?, 0, ?, ?, ?, ?)''',
                            (
                                cash_external_id, sales_rubro[0],
                                payload.get('concepto', ''), payload.get('monto', 0),
                                payload.get('medio_pago', 'EFECTIVO'), payload.get('fecha') or '',
                            ),
                        )
                        cash_row = conn.execute(
                            'SELECT id FROM productos_movimientocaja WHERE external_id=?',
                            (cash_external_id,),
                        ).fetchone()
                        conn.execute(
                            '''INSERT OR IGNORE INTO productos_ventapago
                            (external_id, cliente_id, medio_pago, monto, estado, movimiento_caja_id, fecha)
                            VALUES (?, ?, ?, ?, 'CONFIRMADO', ?, ?)''',
                            (
                                external_id, client_id, payload.get('medio_pago', 'EFECTIVO'),
                                payload.get('monto', 0), cash_row[0] if cash_row else None,
                                payload.get('fecha') or '',
                            ),
                        )
                        conn.execute(
                            '''INSERT OR IGNORE INTO productos_movimientocuentacorriente
                            (external_id, cliente_id, fecha, tipo, concepto, monto,
                             cash_movement_id, venta_pago_id)
                            VALUES (?, ?, ?, 'PAGO', ?, ?, ?,
                                    (SELECT id FROM productos_ventapago WHERE external_id=?))''',
                            (
                                external_id, client_id, payload.get('fecha') or '',
                                payload.get('concepto', ''), payload.get('monto', 0),
                                cash_row[0] if cash_row else None, external_id,
                            ),
                        )
                    else:
                        conn.execute(
                            '''INSERT OR IGNORE INTO productos_movimientocuentacorriente
                            (external_id, cliente_id, fecha, tipo, concepto, monto)
                            VALUES (?, ?, ?, ?, ?, ?)''',
                            (
                                external_id, client_id, payload.get('fecha') or '',
                                movement_type, payload.get('concepto', ''),
                                payload.get('monto', 0),
                            ),
                        )
                elif entity_type in {'vendedor', 'proveedor'}:
                    entity_table = (
                        'productos_vendedor' if entity_type == 'vendedor'
                        else 'productos_proveedor'
                    )
                    entity = conn.execute(
                        f'SELECT id FROM {entity_table} WHERE nombre=? COLLATE NOCASE LIMIT 1',
                        (payload.get('entidad_nombre', ''),),
                    ).fetchone()
                    if not entity:
                        raise ValueError(
                            f'No se encontró el {entity_type} para restaurar la operación offline.'
                        )
                    if entity_type == 'vendedor':
                        conn.execute(
                            '''INSERT OR IGNORE INTO productos_movimientovendedor
                            (external_id, vendedor_id, fecha, concepto, monto)
                            VALUES (?, ?, ?, ?, ?)''',
                            (
                                external_id, entity[0], payload.get('fecha') or '',
                                payload.get('concepto', ''),
                                -float(payload.get('monto', 0)) if movement_type == 'PAGO'
                                else float(payload.get('monto', 0)),
                            ),
                        )
                    else:
                        conn.execute(
                            '''INSERT OR IGNORE INTO productos_movimientoproveedor
                            (external_id, proveedor_id, fecha, tipo, concepto, monto)
                            VALUES (?, ?, ?, ?, ?, ?)''',
                            (
                                external_id, entity[0], payload.get('fecha') or '',
                                movement_type, payload.get('concepto', ''),
                                payload.get('monto', 0),
                            ),
                        )
