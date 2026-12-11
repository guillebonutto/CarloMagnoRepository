import json
import os
import uuid
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from custom_admin.pos_views import PosValidationError, _parse_decimal
from productos.erp_services import registrar_venta_pos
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
)


def _check_sync_token(request):
    expected = getattr(settings, 'SYNC_API_TOKEN', '') or os.environ.get('SYNC_API_TOKEN', 'cm-sync-dev-token')
    auth = request.headers.get('Authorization', '')
    if auth.startswith('Bearer '):
        token = auth[7:].strip()
    else:
        token = request.headers.get('X-Sync-Token', '').strip()
    return bool(expected) and token == expected


def _text_response(lineas):
    return HttpResponse('\n'.join(lineas) + '\n', content_type='text/plain; charset=utf-8')


def _esc(raw):
    return (
        str(raw if raw is not None else '')
        .replace('\\', '\\\\')
        .replace('|', '\\u007c')
        .replace('\r', ' ')
        .replace('\n', ' ')
    )


def _to_uuid(raw):
    return uuid.UUID(str(raw))


@csrf_exempt
@require_POST
def api_sync_push(request):
    """Recibe movimientos de stock desde el módulo gerencial (.exe) de forma idempotente."""
    if not _check_sync_token(request):
        return JsonResponse({'success': False, 'error': 'Token inválido'}, status=401)

    try:
        payload = json.loads(request.body.decode('utf-8'))
        movimientos = payload.get('movimientos', [])
    except (ValueError, AttributeError):
        return JsonResponse({'success': False, 'error': 'JSON inválido'}, status=400)

    aplicados = []
    omitidos = []

    with transaction.atomic():
        for mov in movimientos:
            ext_id = mov.get('external_id')
            if not ext_id or MovimientoStock.objects.filter(external_id=ext_id).exists():
                if ext_id:
                    omitidos.append(str(ext_id))
                continue

            codigo = (mov.get('producto_codigo') or '').strip()
            color_nombre = (mov.get('color_nombre') or '').strip()
            talle_abbr = (mov.get('talle_abbr') or '').strip()
            delta = int(mov.get('delta') or 0)

            producto = Producto.objects.filter(codigo=codigo).first()
            if producto and delta != 0:
                color = Color.objects.filter(nombre__iexact=color_nombre).first() if color_nombre else None
                talle = Talle.objects.filter(abbreviation__iexact=talle_abbr).first() if talle_abbr else None
                if color and talle:
                    stock_obj, _ = ProductoStock.objects.get_or_create(
                        producto=producto, color=color, talle=talle, defaults={'stock': 0}
                    )
                    stock_obj.stock = max(0, stock_obj.stock + delta)
                    stock_obj.save(update_fields=['stock'])

            MovimientoStock.objects.create(
                external_id=ext_id,
                producto_codigo=codigo,
                color_nombre=color_nombre,
                talle_abbr=talle_abbr,
                delta=delta,
                motivo=(mov.get('motivo') or '')[:120],
                origen=mov.get('origen') or 'local',
                sincronizado=True,
            )
            aplicados.append(str(ext_id))

    if request.GET.get('format') == 'txt':
        lineas = ['OK ' + x for x in aplicados]
        lineas += ['SKIP ' + x for x in omitidos]
        lineas.append('DONE')
        return _text_response(lineas)

    return JsonResponse({'success': True, 'aplicados': aplicados, 'omitidos': omitidos})


@require_GET
def api_sync_pull(request):
    """Devuelve movimientos de stock de la web posteriores a `since` (ISO-8601)."""
    if not _check_sync_token(request):
        return JsonResponse({'success': False, 'error': 'Token inválido'}, status=401)

    qs = MovimientoStock.objects.filter(origen='web').order_by('created_at')
    since_raw = request.GET.get('since', '').strip()
    if since_raw:
        since_dt = parse_datetime(since_raw)
        if since_dt:
            qs = qs.filter(created_at__gt=since_dt)

    data = [
        {
            'external_id': str(m.external_id),
            'producto_codigo': m.producto_codigo,
            'color_nombre': m.color_nombre,
            'talle_abbr': m.talle_abbr,
            'delta': m.delta,
            'motivo': m.motivo,
            'origen': m.origen,
            'created_at': m.created_at.isoformat(),
        }
        for m in qs[:200]
    ]
    return JsonResponse({'success': True, 'movimientos': data})


@require_GET
def api_sync_catalogo(request):
    """Snapshot del catálogo en texto plano, pensado para el POS nativo offline-first.

    Formato: una línea por registro, campos separados por '|'.
    `DONE|fecha` marca el final y sirve como timestamp de la última actualización.
    """
    if not _check_sync_token(request):
        return JsonResponse({'success': False, 'error': 'Token inválido'}, status=401)

    lineas = []

    for row in Categoria.objects.values_list('id', 'nombre', 'descripcion', 'parent_id'):
        lineas.append('C|%s|%s|%s|%s' % tuple(_esc(x) for x in row))
    for row in Marca.objects.values_list('id', 'nombre', 'logo', 'website', 'descripcion'):
        lineas.append('M|%s|%s|%s|%s|%s' % tuple(_esc(x) for x in row))
    for row in Color.objects.values_list('id', 'nombre', 'hex_code', 'order', 'esta_activo'):
        lineas.append('O|%s|%s|%s|%s|%s' % tuple(_esc(x) for x in row))
    for row in Talle.objects.values_list('id', 'nombre', 'abbreviation', 'order', 'esta_activo'):
        lineas.append('T|%s|%s|%s|%s|%s' % tuple(_esc(x) for x in row))
    for row in Estilo.objects.values_list('id', 'nombre', 'order', 'esta_activo'):
        lineas.append('E|%s|%s|%s|%s' % tuple(_esc(x) for x in row))
    for row in Tipo.objects.values_list('id', 'nombre', 'order', 'esta_activo'):
        lineas.append('I|%s|%s|%s|%s' % tuple(_esc(x) for x in row))
    for row in Producto.objects.values_list(
        'id', 'codigo', 'nombre', 'descripcion', 'precio', 'costo_actual', 'imagen',
        'categoria_id', 'marca_id', 'estilo_id', 'tipo_id', 'esta_activo',
        'created_at', 'updated_at', 'calce',
    ):
        lineas.append('P|' + '|'.join(_esc(x) for x in row))
    for row in ProductoStock.objects.values_list('id', 'producto_id', 'color_id', 'talle_id', 'stock'):
        lineas.append('S|%s|%s|%s|%s|%s' % tuple(_esc(x) for x in row))

    lineas.append('DONE|' + timezone.now().isoformat())
    return _text_response(lineas)


def _validar_items_venta(items):
    if not isinstance(items, list) or not items:
        raise PosValidationError('El carrito está vacío.')

    preparados = []
    for row in items:
        if not isinstance(row, dict):
            raise PosValidationError('Item de carrito inválido.')
        try:
            producto_id = int(row.get('producto_id'))
            cantidad = int(row.get('cantidad'))
        except (TypeError, ValueError):
            raise PosValidationError('Producto o cantidad inválida.')
        if cantidad < 1 or cantidad > 999:
            raise PosValidationError('La cantidad debe estar entre 1 y 999.')

        producto = Producto.objects.filter(id=producto_id).first()
        if not producto:
            raise PosValidationError(f'No existe el producto #{producto_id}.')

        color_id = row.get('color_id') or None
        talle_id = row.get('talle_id') or None
        if color_id and not Color.objects.filter(id=color_id).exists():
            raise PosValidationError(f'No existe el color #{color_id}.')
        if talle_id and not Talle.objects.filter(id=talle_id).exists():
            raise PosValidationError(f'No existe el talle #{talle_id}.')

        stock_row = None
        if color_id and talle_id:
            stock_row = (
                ProductoStock.objects.select_for_update()
                .filter(producto_id=producto_id, color_id=color_id, talle_id=talle_id)
                .first()
            )
            if stock_row and stock_row.stock < cantidad:
                raise PosValidationError(
                    f'Stock insuficiente de {producto.nombre}: hay {stock_row.stock}.'
                )

        precio = _parse_decimal(row.get('precio_unitario', producto.precio), 'El precio unitario')
        preparados.append({
            'producto_id': producto_id,
            'cantidad': cantidad,
            'precio_unitario': str(precio),
            'color_id': color_id,
            'talle_id': talle_id,
        })
    return preparados


@csrf_exempt
@require_POST
def api_sync_pos(request):
    """Recibe ventas y movimientos de caja creados offline por el POS nativo.

    Idempotente: usa `external_id` para no duplicar operaciones reenviadas.
    """
    if not _check_sync_token(request):
        return JsonResponse({'success': False, 'error': 'Token inválido'}, status=401)

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError, AttributeError):
        return JsonResponse({'success': False, 'error': 'JSON inválido'}, status=400)

    sincronizados = []
    omitidos = []
    errores = []

    for venta_data in payload.get('ventas') or []:
        ext_raw = str(venta_data.get('external_id') or '')
        try:
            ext = _to_uuid(ext_raw)
        except (ValueError, AttributeError, TypeError):
            errores.append({'external_id': ext_raw, 'error': 'external_id inválido.'})
            continue

        if Venta.objects.filter(external_id=ext).exists():
            omitidos.append(ext_raw)
            sincronizados.append(ext_raw)
            continue

        try:
            items = _validar_items_venta(venta_data.get('items') or [])
            tipo = str(venta_data.get('tipo_comprobante', 'TICKET')).upper()
            medio = str(venta_data.get('medio_pago', 'EFECTIVO')).upper()
            estado = str(venta_data.get('estado', 'COBRADA')).upper()
            if tipo not in {'TICKET', 'FACTURA_INT', 'PRESUPUESTO', 'NC'}:
                raise PosValidationError('Tipo de comprobante inválido.')
            if medio not in {'EFECTIVO', 'DEBITO', 'CREDITO', 'TRANSFERENCIA', 'MP', 'CTA_CTE'}:
                raise PosValidationError('Medio de pago inválido.')
            if estado not in {'COBRADA', 'SUSPENDIDA', 'PRESUPUESTO', 'ANULADA'}:
                raise PosValidationError('Estado de venta inválido.')

            descuento = _parse_decimal(venta_data.get('descuento', 0), 'El descuento')
            fecha = venta_data.get('fecha') or None

            with transaction.atomic():
                registrar_venta_pos(
                    items,
                    tipo_comprobante=tipo,
                    medio_pago=medio,
                    descuento=descuento,
                    estado=estado,
                    origen_stock='local',
                    external_id=ext,
                    numero=venta_data.get('numero') or None,
                    fecha=fecha,
                )
            sincronizados.append(ext_raw)
        except (PosValidationError, InvalidOperation) as exc:
            errores.append({'external_id': ext_raw, 'error': str(exc)})
        except Exception as exc:
            errores.append({'external_id': ext_raw, 'error': str(exc)[:200]})

    for caja_data in payload.get('cajas') or []:
        ext_raw = str(caja_data.get('external_id') or '')
        try:
            ext = _to_uuid(ext_raw)
        except (ValueError, AttributeError, TypeError):
            errores.append({'external_id': ext_raw, 'error': 'external_id inválido.'})
            continue

        if MovimientoCaja.objects.filter(external_id=ext).exists():
            omitidos.append(ext_raw)
            sincronizados.append(ext_raw)
            continue

        try:
            tipo = str(caja_data.get('tipo', 'EGRESO')).upper()
            if tipo not in {'INGRESO', 'EGRESO'}:
                raise PosValidationError('Tipo de movimiento inválido.')
            concepto = str(caja_data.get('concepto', '')).strip()[:160]
            if not concepto:
                raise PosValidationError('Ingresá un concepto.')
            medio = str(caja_data.get('medio_pago', 'EFECTIVO')).upper()
            monto = _parse_decimal(caja_data.get('monto'), 'El monto', permitir_cero=False)
            fecha = caja_data.get('fecha') or None
            fecha_dt = parse_datetime(fecha) if fecha else None

            with transaction.atomic():
                MovimientoCaja.objects.create(
                    external_id=ext,
                    tipo=tipo,
                    concepto=concepto,
                    monto=monto,
                    medio_pago=medio,
                    fecha=fecha_dt or timezone.now(),
                )
            sincronizados.append(ext_raw)
        except (PosValidationError, InvalidOperation) as exc:
            errores.append({'external_id': ext_raw, 'error': str(exc)})
        except Exception as exc:
            errores.append({'external_id': ext_raw, 'error': str(exc)[:200]})

    if request.GET.get('format') == 'txt':
        lineas = ['OK ' + x for x in sincronizados]
        lineas += ['FAIL ' + e['external_id'] + ' ' + _esc(e['error']) for e in errores]
        lineas.append('DONE')
        return _text_response(lineas)

    return JsonResponse({
        'success': True,
        'sincronizados': sincronizados,
        'omitidos': omitidos,
        'errores': errores,
    })
