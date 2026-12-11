# POS · Carlo Magno

## POS nativo (`CarloMagnoPOS_Native.exe`) — vía principal, offline-first

El ejecutable de C++ es la app principal. Funciona **primero offline**: toda venta, gasto y movimiento de stock se guarda en `db.sqlite3` (SQLite local) y recién se sube a Supabase cuando hay conexión.

### Flujo offline-first

1. **Operar sin internet:** vender, suspender, registrar gastos y ajustar stock funciona igual; cada operación queda en la base local y se encola en `pos_sync_queue` con un `external_id` único.
2. **Sincronizar:** al iniciar, al cobrar/registrar un gasto y con `F5` o el botón «Sincronizar», el POS intenta:
   - bajar el catálogo desde `GET /api/sync/catalogo/?format=txt`;
   - subir ventas y caja pendientes a `POST /api/sync/pos/?format=txt`;
   - subir movimientos de stock pendientes a `POST /api/sync/push/?format=txt`.
3. **Idempotencia:** el servidor usa `external_id`, así que reenviar la cola después de un corte no duplica ventas, caja ni stock.
4. **Stock local:** tras bajar el catálogo se re-aplican las ventas ainda pendientes para que el stock local no «reviva» lo que ya se vendió sin conexión.
5. **Estado visible:** la barra lateral muestra `Pendientes: N` y el resultado de la última sincronización; si no hay red, todo sigue guardado y la cola queda intacta.

### Configuración

El botón «Configurar nube» guarda en `%APPDATA%\CarloMagno\pos.ini`:

```ini
[Sync]
ServerUrl=http://127.0.0.1:8000
Token=cm-sync-dev-token
```

El token se envía como `X-Sync-Token` (o `Authorization: Bearer`). Para un servidor remoto, cargar la URL pública y el token definido en `SYNC_API_TOKEN`.

### Actualizar la base local desde Supabase

Para reemplazar el catálogo SQLite por los datos actuales de PostgreSQL/Supabase, conservando la cola de operaciones pendientes:

```bat
.\.venv\Scripts\python.exe manage.py actualizar_db_local
```

Antes crea `db.sqlite3.bak_offlinefirst`. El resultado esperado es 142 productos, 226 variantes y las operaciones pendientes conservadas.

### Otros detalles del exe

- **Carga de BD:** busca en `CM_DB_PATH`, configuración guardada, directorio actual, junto al exe, directorio padre, `%APPDATA%\CarloMagno` y `%USERPROFILE%\Desktop\CM`; si no la encuentra, abre un selector.
- **Esquema reparado automáticamente:** agrega `costo_actual`, `external_id` en caja y las tablas `pos_sync_queue`, `pos_sync_stock` y `pos_meta`.
- **Interfaz:** barra lateral, filas alternadas, stock crítico en rojo, barra de estado y atajos `F1`–`F4`, `F5` (sincronizar) y `Ctrl+Enter` (cobrar).
- **Verificación:** `dist\CarloMagnoPOS_Native.exe --check` escribe `dist\pos_check.txt`.
- **Sincronización por línea de comandos:** `dist\CarloMagnoPOS_Native.exe --sync` escribe `dist\pos_sync_result.txt` con pendientes y resultado.

Recompilar con:

```bat
build_pos.bat
```

Requiere MinGW-w64 UCRT (WinLibs) y enlaza `winhttp.lib` para la sincronización.

## POS web (opcional)

La versión web sigue disponible para navegador/tablet, pero consulta y escribe **en vivo** la base de Django/PostgreSQL; no es offline-first.

```bat
iniciar_pos_web.bat
```

Ingresá con un usuario **staff**. El enlace «Punto de Venta» también está en la barra lateral del panel. Incluye ventas, inventario, dashboard, caja, tema claro/oscuro y atajos `F1`–`F4`, `/` y `Ctrl+Enter`.

### Backend web

| Ruta | Uso |
| --- | --- |
| `GET /pos/` | Aplicación (requiere usuario staff) |
| `GET /pos/api/catalogo/` | Productos activos con variantes y stock |
| `GET /pos/api/resumen/` | KPIs y alertas |
| `GET /pos/api/caja/` | Movimientos y saldo |
| `POST /pos/api/caja/registrar/` | Alta de ingreso/egreso |
| `POST /pos/api/ventas/` | Venta completa (items, pagos, caja, stock) |

Tras cambiar archivos en `static/`, ejecutar:

```bat
.venv\Scripts\python.exe manage.py collectstatic --noinput
```
