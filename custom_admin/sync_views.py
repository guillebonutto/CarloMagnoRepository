import json
import os
import re
import uuid
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import DatabaseError, transaction
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from custom_admin.pos_views import PosValidationError, _parse_decimal
from productos.erp_services import (
    registrar_pago_cuenta_corriente,
    registrar_venta_pos,
)
from productos.models import (
    Categoria,
    Calce,
    Cliente,
    Color,
    CorteCalce,
    Estilo,
    GrupoCliente,
    Marca,
    MovimientoCaja,
    MovimientoCuentaCorriente,
    MovimientoProveedor,
    MovimientoStock,
    MovimientoVendedor,
    Producto,
    ProductoStock,
    Proveedor,
    RubroCaja,
    Talle,
    Tipo,
    Venta,
    Vendedor,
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
    for row in Calce.objects.values_list('id', 'nombre'):
        lineas.append('A|%s|%s' % tuple(_esc(x) for x in row))
    for row in Producto.objects.values_list(
        'id', 'codigo', 'nombre', 'descripcion', 'precio', 'costo_actual', 'imagen',
        'categoria_id', 'marca_id', 'estilo_id', 'tipo_id', 'esta_activo',
        'created_at', 'updated_at', 'calce',
    ):
        lineas.append('P|' + '|'.join(_esc(x) for x in row))
    for row in ProductoStock.objects.values_list('id', 'producto_id', 'color_id', 'talle_id', 'stock'):
        lineas.append('S|%s|%s|%s|%s|%s' % tuple(_esc(x) for x in row))
    for row in RubroCaja.objects.values_list('external_id', 'nombre', 'tipo'):
        lineas.append('R|%s|%s|%s' % tuple(_esc(x) for x in row))
    for row in Cliente.objects.values_list(
        'id',
        'external_id',
        'tratamiento',
        'nombre',
        'apellidos',
        'email',
        'ventas_totales',
        'activado',
        'boletin',
        'ofertas_asociados',
        'fecha_registro',
    ):
        lineas.append('U|' + '|'.join(_esc(x) for x in row))

    lineas.append('DONE|' + timezone.now().isoformat())
    return _text_response(lineas)


@csrf_exempt
@require_POST
def api_sync_catalogo_create(request):
    """Crea registros maestros solicitados por el POS nativo usando el token de sincronización."""
    expected_token = getattr(settings, 'SYNC_API_TOKEN', '') or os.environ.get('SYNC_API_TOKEN', '')
    if not expected_token or expected_token == 'cm-sync-dev-token':
        return JsonResponse({
            'success': False,
            'error': 'Configurá un token de sincronización seguro para administrar el catálogo.',
        }, status=503)
    if not _check_sync_token(request):
        return JsonResponse({'success': False, 'error': 'Token inválido'}, status=401)

    try:
        data = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError, AttributeError):
        return JsonResponse({'success': False, 'error': 'JSON inválido'}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({'success': False, 'error': 'Datos de catálogo inválidos'}, status=400)

    tipo = str(data.get('tipo') or '').strip().lower()
    nombre = str(data.get('nombre') or '').strip()
    if tipo not in {'color', 'talle', 'corte', 'tipo', 'calce', 'marca', 'grupo', 'categoria', 'rubro'}:
        return JsonResponse({'success': False, 'error': 'Tipo de catálogo inválido'}, status=400)
    if not nombre or len(nombre) > 100:
        return JsonResponse({'success': False, 'error': 'El nombre es obligatorio y admite hasta 100 caracteres'}, status=400)
    if tipo == 'rubro':
        if len(nombre) > 80:
            return JsonResponse({'success': False, 'error': 'El rubro admite hasta 80 caracteres'}, status=400)
        rubro_tipo = str(data.get('rubro_tipo') or '').strip().upper()
        if rubro_tipo not in {'INGRESO', 'EGRESO'}:
            return JsonResponse({'success': False, 'error': 'El tipo de rubro debe ser INGRESO o EGRESO'}, status=400)
        try:
            external_id = _to_uuid(data.get('external_id'))
        except (ValueError, TypeError, AttributeError):
            return JsonResponse({'success': False, 'error': 'external_id de rubro inválido'}, status=400)
        try:
            with transaction.atomic():
                rubro = RubroCaja.objects.filter(
                    nombre__iexact=nombre,
                    tipo=rubro_tipo,
                ).order_by('pk').first()
                if rubro:
                    created = False
                else:
                    if RubroCaja.objects.filter(external_id=external_id).exists():
                        return JsonResponse({
                            'success': False,
                            'error': 'El identificador del rubro ya está asociado a otro rubro.',
                        }, status=409)
                    rubro = RubroCaja.objects.create(
                        external_id=external_id,
                        nombre=nombre,
                        tipo=rubro_tipo,
                    )
                    created = True
        except DatabaseError:
            raise
        return _text_response([
            f'OK|{rubro.external_id}|{"CREATED" if created else "EXISTS"}',
        ])

    try:
        with transaction.atomic():
            models_by_type = {
                'color': Color,
                'talle': Talle,
                'corte': Estilo,
                'tipo': Tipo,
                'calce': Calce,
                'marca': Marca,
                'grupo': GrupoCliente,
                'categoria': Categoria,
            }
            model = models_by_type[tipo]
            existing = model.objects.filter(nombre__iexact=nombre).first()
            if existing:
                item_id, created = existing.pk, False
            else:
                last_order = None
                if tipo in {'color', 'talle', 'corte', 'tipo'}:
                    last_order = model.objects.order_by('-order').values_list('order', flat=True).first()
                next_order = (last_order if last_order is not None else -1) + 1
                if tipo == 'color':
                    hex_code = str(data.get('hex_code') or '#000000').strip().upper()
                    if not re.fullmatch(r'#[0-9A-F]{6}', hex_code):
                        return JsonResponse({'success': False, 'error': 'El color debe usar el formato #RRGGBB'}, status=400)
                    item = Color.objects.create(nombre=nombre, hex_code=hex_code, order=next_order, esta_activo=True)
                elif tipo == 'talle':
                    abbreviation = str(data.get('abbreviation') or '').strip()
                    if not abbreviation or len(abbreviation) > 10:
                        return JsonResponse({'success': False, 'error': 'La abreviatura del talle es obligatoria y admite hasta 10 caracteres'}, status=400)
                    item = Talle.objects.create(nombre=nombre, abbreviation=abbreviation, order=next_order, esta_activo=True)
                elif tipo == 'corte':
                    item = Estilo.objects.create(nombre=nombre, order=next_order, esta_activo=True)
                elif tipo == 'tipo':
                    item = Tipo.objects.create(nombre=nombre, order=next_order, esta_activo=True)
                elif tipo == 'calce':
                    item = Calce.objects.create(nombre=nombre)
                elif tipo == 'marca':
                    website = str(data.get('website') or '').strip()
                    if website:
                        try:
                            URLValidator()(website)
                        except ValidationError:
                            return JsonResponse({'success': False, 'error': 'El sitio web debe ser una URL válida'}, status=400)
                    item = Marca.objects.create(nombre=nombre, website=website)
                elif tipo == 'grupo':
                    try:
                        discount = Decimal(str(data.get('descuento') or '0'))
                    except InvalidOperation:
                        return JsonResponse({'success': False, 'error': 'El descuento debe ser numérico'}, status=400)
                    if not discount.is_finite() or discount < 0 or discount > 100:
                        return JsonResponse({'success': False, 'error': 'El descuento debe estar entre 0 y 100%'}, status=400)
                    item = GrupoCliente.objects.create(nombre=nombre, descuento=discount)
                else:
                    item = Categoria.objects.create(
                        nombre=nombre,
                        descripcion=str(data.get('descripcion') or '').strip(),
                    )
                item_id, created = item.pk, True
    except DatabaseError:
        if tipo == 'calce':
            return JsonResponse({
                'success': False,
                'error': 'La tabla de calces no está disponible. Aplicá las migraciones Django antes de sincronizar.',
            }, status=503)
        raise

    return _text_response([f'OK|{item_id}|{"CREATED" if created else "EXISTS"}'])


def _validar_items_venta(items):
    if not isinstance(items, list) or not items:
        raise PosValidationError('El carrito está vacío.')

    preparados = []
    for row in items:
        if not isinstance(row, dict):
            raise PosValidationError('Item de carrito inválido.')
        try:
            producto_id = int(row.get('producto_id') or 0)
            cantidad = int(row.get('cantidad'))
        except (TypeError, ValueError):
            raise PosValidationError('Producto o cantidad inválida.')
        if cantidad < 1 or cantidad > 999:
            raise PosValidationError('La cantidad debe estar entre 1 y 999.')

        codigo = str(row.get('codigo') or '').strip()
        producto = (
            Producto.objects.filter(codigo=codigo).first()
            if codigo else Producto.objects.filter(id=producto_id).first()
        )
        if not producto:
            raise PosValidationError(
                f'No existe el producto {codigo}.' if codigo else f'No existe el producto #{producto_id}.'
            )
        producto_id = producto.pk

        color_id = row.get('color_id') or None
        talle_id = row.get('talle_id') or None
        color_nombre = str(row.get('color') or '').strip()
        talle_nombre = str(row.get('talle') or '').strip()
        if color_nombre:
            color = Color.objects.filter(nombre__iexact=color_nombre).first()
            if not color:
                raise PosValidationError(f'No existe el color {color_nombre}.')
            color_id = color.pk
        elif color_id and not Color.objects.filter(id=color_id).exists():
            raise PosValidationError(f'No existe el color #{color_id}.')
        if talle_nombre:
            talle = Talle.objects.filter(abbreviation__iexact=talle_nombre).first()
            if talle is None:
                talle = Talle.objects.filter(nombre__iexact=talle_nombre).first()
            if not talle:
                raise PosValidationError(f'No existe el talle {talle_nombre}.')
            talle_id = talle.pk
        elif talle_id and not Talle.objects.filter(id=talle_id).exists():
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

    for producto_data in payload.get('productos') or []:
        ext_raw = str(producto_data.get('external_id') or '')
        try:
            _to_uuid(ext_raw)
        except (ValueError, AttributeError, TypeError):
            errores.append({'external_id': ext_raw, 'error': 'external_id inválido.'})
            continue

        try:
            codigo = str(producto_data.get('codigo') or '').strip()
            nombre = str(producto_data.get('nombre') or '').strip()
            descripcion = str(producto_data.get('descripcion') or '').strip()
            marca_nombre = str(producto_data.get('marca') or '').strip()
            calce = str(producto_data.get('calce') or '').strip().upper()
            corte_nombre = str(producto_data.get('corte') or '').strip()
            tipo_nombre = str(producto_data.get('tipo') or '').strip()
            color_nombre = str(producto_data.get('color') or '').strip()
            talle_nombre = str(producto_data.get('talle') or '').strip()
            if not codigo or len(codigo) > 50 or not nombre or len(nombre) > 200 or not descripcion:
                raise PosValidationError('Código, nombre y descripción son obligatorios; revisá sus longitudes.')
            if not all((marca_nombre, calce, corte_nombre, tipo_nombre, color_nombre, talle_nombre)):
                raise PosValidationError('Marca, calce, corte, tipo, color y talle son obligatorios.')
            if calce not in dict(Producto.CALCE_CHOICES):
                raise PosValidationError('El calce indicado no es válido.')
            precio = _parse_decimal(producto_data.get('precio'), 'El precio')
            costo = _parse_decimal(producto_data.get('costo_actual'), 'El costo')
            stock = int(producto_data.get('stock'))
            if stock < 0 or stock > 1_000_000:
                raise PosValidationError('El stock debe estar entre 0 y 1.000.000.')

            with transaction.atomic():
                marca = Marca.objects.filter(nombre__iexact=marca_nombre).first()
                corte = Estilo.objects.filter(nombre__iexact=corte_nombre).first()
                tipo = Tipo.objects.filter(nombre__iexact=tipo_nombre).first()
                color = Color.objects.filter(nombre__iexact=color_nombre).first()
                talle = Talle.objects.filter(abbreviation__iexact=talle_nombre).first()
                if talle is None:
                    talle = Talle.objects.filter(nombre__iexact=talle_nombre).first()
                if not all((marca, corte, tipo, color, talle)):
                    raise PosValidationError('No se encontró uno de los valores del catálogo indicado.')
                producto = Producto.objects.filter(codigo=codigo).first()
                if producto is None:
                    corte_calce, _ = CorteCalce.objects.get_or_create(
                        corte=corte.nombre,
                        calce=calce,
                    )
                    producto = Producto.objects.create(
                        codigo=codigo,
                        nombre=nombre,
                        descripcion=descripcion,
                        precio=precio,
                        costo_actual=costo,
                        marca=marca,
                        calce=calce,
                        estilo=corte,
                        corte_calce=corte_calce,
                        tipo=tipo,
                    )
                elif producto.corte_calce_id is None and (
                    producto.estilo_id or producto.calce
                ):
                    producto.corte_calce, _ = CorteCalce.objects.get_or_create(
                        corte=producto.estilo.nombre if producto.estilo_id else '',
                        calce=producto.calce or '',
                    )
                    producto.save(update_fields=['corte_calce'])
                ProductoStock.objects.get_or_create(
                    producto=producto,
                    color=color,
                    talle=talle,
                    defaults={'stock': stock},
                )
            sincronizados.append(ext_raw)
        except (PosValidationError, InvalidOperation, TypeError, ValueError) as exc:
            errores.append({'external_id': ext_raw, 'error': str(exc)})
        except Exception as exc:
            errores.append({'external_id': ext_raw, 'error': str(exc)[:200]})

    for movimiento_data in payload.get('cuentas') or []:
        ext_raw = str(movimiento_data.get('external_id') or '')
        try:
            ext = _to_uuid(ext_raw)
        except (ValueError, AttributeError, TypeError):
            errores.append({'external_id': ext_raw, 'error': 'external_id inválido.'})
            continue

        if any(model.objects.filter(external_id=ext).exists() for model in (
            MovimientoCuentaCorriente, MovimientoProveedor, MovimientoVendedor
        )):
            omitidos.append(ext_raw)
            sincronizados.append(ext_raw)
            continue

        try:
            entidad_tipo = str(movimiento_data.get('entidad_tipo') or '').strip().lower()
            entidad_nombre = str(movimiento_data.get('entidad_nombre') or '').strip()
            tipo = str(movimiento_data.get('tipo') or '').strip().upper()
            concepto = str(movimiento_data.get('concepto') or '').strip()[:160]
            monto = _parse_decimal(movimiento_data.get('monto'), 'El monto', permitir_cero=False)
            fecha_raw = movimiento_data.get('fecha') or ''
            fecha_dt = parse_datetime(fecha_raw) if fecha_raw else None
            if tipo not in {'CARGO', 'PAGO'}:
                raise PosValidationError('Tipo de movimiento inválido.')
            if not concepto:
                raise PosValidationError('Ingresá un concepto.')
            if not entidad_nombre:
                raise PosValidationError('Indicá el cliente, vendedor o proveedor.')

            with transaction.atomic():
                if entidad_tipo == 'cliente':
                    cliente_external_id = movimiento_data.get('cliente_external_id')
                    if cliente_external_id:
                        try:
                            cliente = Cliente.objects.get(
                                external_id=_to_uuid(cliente_external_id),
                            )
                        except (Cliente.DoesNotExist, ValueError, TypeError):
                            raise PosValidationError(
                                'El identificador estable del cliente no existe.'
                            )
                    else:
                        apellidos, separator, nombre = entidad_nombre.partition(',')
                        if not separator:
                            raise PosValidationError(
                                'El cliente debe indicarse como Apellido, Nombre.'
                            )
                        matches = Cliente.objects.filter(
                            apellidos__iexact=apellidos.strip(),
                            nombre__iexact=nombre.strip(),
                        )
                        if matches.count() != 1:
                            raise PosValidationError(
                                'El cliente no existe o no es único en el servidor.'
                            )
                        cliente = matches.first()

                    cash_external_id = movimiento_data.get(
                        'cash_movement_external_id',
                    )
                    if tipo == 'PAGO' and cash_external_id:
                        registrar_pago_cuenta_corriente(
                            cliente=cliente,
                            monto=monto,
                            medio_pago=movimiento_data.get(
                                'medio_pago',
                                'EFECTIVO',
                            ),
                            concepto=concepto,
                            external_id=ext,
                            external_payment_id=movimiento_data.get(
                                'external_payment_id',
                            ),
                            cash_movement_external_id=cash_external_id,
                        )
                    else:
                        MovimientoCuentaCorriente.objects.create(
                            external_id=ext,
                            cliente=cliente,
                            tipo=tipo,
                            concepto=concepto,
                            monto=monto,
                            fecha=fecha_dt or timezone.now(),
                        )
                elif entidad_tipo == 'vendedor':
                    matches = Vendedor.objects.filter(nombre__iexact=entidad_nombre)
                    if matches.count() != 1:
                        raise PosValidationError('El vendedor no existe o no es único en el servidor.')
                    MovimientoVendedor.objects.create(
                        external_id=ext,
                        vendedor=matches.first(),
                        concepto=concepto,
                        monto=-monto if tipo == 'PAGO' else monto,
                        fecha=fecha_dt or timezone.now(),
                    )
                elif entidad_tipo == 'proveedor':
                    matches = Proveedor.objects.filter(nombre__iexact=entidad_nombre)
                    if matches.count() != 1:
                        raise PosValidationError('El proveedor no existe o no es único en el servidor.')
                    proveedor = matches.first()
                    MovimientoProveedor.objects.create(
                        external_id=ext,
                        proveedor=proveedor,
                        tipo=tipo,
                        concepto=concepto,
                        monto=monto,
                        fecha=fecha_dt or timezone.now(),
                    )
                else:
                    raise PosValidationError('Tipo de cuenta inválido.')
            sincronizados.append(ext_raw)
        except (PosValidationError, InvalidOperation, TypeError, ValueError) as exc:
            errores.append({'external_id': ext_raw, 'error': str(exc)})
        except Exception as exc:
            errores.append({'external_id': ext_raw, 'error': str(exc)[:200]})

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
            if medio not in {
                'EFECTIVO', 'DEBITO', 'CREDITO', 'TRANSFERENCIA',
                'MP', 'QR', 'CTA_CTE', 'MIXTO',
            }:
                raise PosValidationError('Medio de pago inválido.')
            if estado not in {'COBRADA', 'SUSPENDIDA', 'PRESUPUESTO', 'ANULADA'}:
                raise PosValidationError('Estado de venta inválido.')

            descuento = _parse_decimal(venta_data.get('descuento', 0), 'El descuento')
            fecha = venta_data.get('fecha') or None
            cliente = None
            cliente_external_id = venta_data.get('cliente_external_id')
            cliente_id = venta_data.get('cliente_id')
            if cliente_external_id:
                try:
                    cliente = Cliente.objects.get(
                        external_id=_to_uuid(cliente_external_id),
                    )
                except (Cliente.DoesNotExist, TypeError, ValueError):
                    raise PosValidationError(
                        'El identificador estable del cliente no existe en el servidor.'
                    )
            elif cliente_id not in (None, '', 0, '0'):
                raise PosValidationError(
                    'La venta usa un cliente sin identificador estable. '
                    'Actualizá el catálogo local y reintentá la sincronización.'
                )
            else:
                cliente = None
            if estado == 'COBRADA' and tipo != 'PRESUPUESTO' and medio == 'CTA_CTE' and not cliente:
                raise PosValidationError('Seleccioná un cliente para cargar la venta en cuenta corriente.')

            with transaction.atomic():
                venta = registrar_venta_pos(
                    items,
                    tipo_comprobante=tipo,
                    medio_pago=medio,
                    descuento=descuento,
                    cliente=cliente,
                    estado=estado,
                    origen_stock='local',
                    external_id=ext,
                    numero=venta_data.get('numero') or None,
                    fecha=fecha,
                    pagos=venta_data.get('pagos'),
                )
            sincronizados.append(ext_raw)
        except (PosValidationError, InvalidOperation, TypeError, ValueError) as exc:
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
            rubro_external_id = caja_data.get('rubro_external_id')
            if not rubro_external_id:
                raise PosValidationError('Seleccioná un rubro para el movimiento de caja.')
            try:
                rubro = RubroCaja.objects.get(
                    external_id=_to_uuid(rubro_external_id),
                    tipo=tipo,
                )
            except (RubroCaja.DoesNotExist, ValueError, TypeError):
                raise PosValidationError(
                    'El rubro no existe o no corresponde al tipo de movimiento.'
                )

            with transaction.atomic():
                MovimientoCaja.objects.create(
                    external_id=ext,
                    tipo=tipo,
                    rubro=rubro,
                    concepto=concepto,
                    monto=monto,
                    medio_pago=medio,
                    fecha=fecha_dt or timezone.now(),
                )
            sincronizados.append(ext_raw)
        except (PosValidationError, InvalidOperation, TypeError, ValueError) as exc:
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
