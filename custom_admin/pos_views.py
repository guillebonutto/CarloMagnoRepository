"""Backend del POS web (Carlo Magno).

Expone la información del ERP en vivo (PostgreSQL/Supabase) y registra ventas
usando el mismo servicio transaccional que la app de escritorio.
"""
import base64
import io
import json
import uuid
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps

import qrcode
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.db import IntegrityError, transaction
from django.db.models import Case, Count, DecimalField, F, Q, Sum, When
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from requests.exceptions import RequestException

from productos.erp_services import registrar_venta_pos
from productos.mercado_pago_service import MercadoPagoService
from productos.models import (
    Color,
    Cliente,
    MovimientoCaja,
    Producto,
    ProductoStock,
    RubroCaja,
    Talle,
    Venta,
    VentaPosPendienteMercadoPago,
)

TIPOS_COMPROBANTE = [
    {'value': 'TICKET', 'label': 'Ticket interno'},
    {'value': 'FACTURA_INT', 'label': 'Factura interna'},
    {'value': 'PRESUPUESTO', 'label': 'Presupuesto'},
    {'value': 'NC', 'label': 'Nota de crédito'},
]

MEDIOS_PAGO = [
    {'value': 'EFECTIVO', 'label': 'Efectivo'},
    {'value': 'DEBITO', 'label': 'Tarjeta débito'},
    {'value': 'CREDITO', 'label': 'Tarjeta crédito'},
    {'value': 'TRANSFERENCIA', 'label': 'Transferencia'},
    {'value': 'MP', 'label': 'Mercado Pago'},
    {'value': 'QR', 'label': 'QR Mercado Pago'},
    {'value': 'CTA_CTE', 'label': 'Cuenta corriente'},
    {'value': 'MIXTO', 'label': 'Pago dividido'},
]

ESTADOS_POS = {'COBRADA', 'SUSPENDIDA', 'PRESUPUESTO'}


class PosValidationError(Exception):
    """Error de validación que se devuelve al front como JSON."""


def _money(value):
    return float(Decimal(str(value or 0)).quantize(Decimal('0.01')))


def pos_api_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({'ok': False, 'error': 'Sesión expirada. Ingresá nuevamente.'}, status=401)
        if not request.user.is_staff:
            return JsonResponse({'ok': False, 'error': 'No tenés permisos para usar el POS.'}, status=403)
        return view_func(request, *args, **kwargs)
    return _wrapped


def _config_payload():
    return {
        'tipos': TIPOS_COMPROBANTE,
        'medios': MEDIOS_PAGO,
        'mercado_pago_public_key': settings.MERCADO_PAGO_PUBLIC_KEY,
        'usuario': {'nombre': '', 'staff': False},
    }


@staff_member_required(login_url='login')
def pos_app(request):
    """Pantalla única del POS web."""
    config = _config_payload()
    config['usuario'] = {
        'nombre': request.user.get_full_name() or request.user.get_username(),
        'staff': request.user.is_staff,
    }
    return render(request, 'pos.html', {'pos_config': config})


def _producto_payload(producto):
    variantes = []
    for st in producto.stock_items.all():
        color = st.color
        talle = st.talle
        variantes.append({
            'stock_id': st.id,
            'color_id': st.color_id,
            'color': color.nombre if color else 'Sin color',
            'hex': (color.hex_code or '#64748b') if color else '#64748b',
            'talle_id': st.talle_id,
            'talle': (talle.abbreviation or talle.nombre) if talle else 'Único',
            'stock': st.stock,
        })
    variantes.sort(key=lambda v: (v['color'], v['talle']))

    imagen = ''
    if producto.imagen:
        try:
            imagen = producto.imagen.url
        except Exception:
            # Si el backend de medios no está disponible, el POS sigue funcionando.
            imagen = ''

    return {
        'id': producto.id,
        'codigo': producto.codigo or '',
        'nombre': producto.nombre,
        'categoria': producto.categoria.nombre if producto.categoria_id else '',
        'calce': producto.get_calce_display(),
        'corte_calce': (
            str(producto.corte_calce)
            if producto.corte_calce_id
            else ' / '.join(
                value for value in (
                    producto.estilo.nombre if producto.estilo_id else '',
                    producto.get_calce_display() if producto.calce else '',
                ) if value
            )
        ),
        'marca': producto.marca.nombre if producto.marca_id else '',
        'precio': _money(producto.precio),
        'costo': _money(producto.costo_actual),
        'imagen': imagen,
        'stock': sum(v['stock'] for v in variantes),
        'variantes': variantes,
    }


@pos_api_required
@require_GET
def api_catalogo(request):
    """Catálogo en vivo con variantes de color/talle y stock actual."""
    q = request.GET.get('q', '').strip()
    qs = (
        Producto.objects.filter(esta_activo=True)
        .select_related('categoria', 'marca', 'estilo', 'corte_calce')
        .prefetch_related('stock_items__color', 'stock_items__talle')
    )
    if q:
        qs = qs.filter(Q(codigo__icontains=q) | Q(nombre__icontains=q))
    qs = qs.order_by('nombre')[:500]

    productos = [_producto_payload(p) for p in qs]
    categorias = sorted({p['categoria'] for p in productos if p['categoria']})


@pos_api_required
@require_GET
def api_clientes(request):
    q = request.GET.get('q', '').strip()
    clientes = []
    if len(q) >= 2:
        clientes = [
            {
                'external_id': str(cliente.external_id),
                'nombre': f'{cliente.apellidos}, {cliente.nombre}',
                'email': cliente.email,
            }
            for cliente in Cliente.objects.filter(
                Q(nombre__icontains=q)
                | Q(apellidos__icontains=q)
                | Q(email__icontains=q)
            ).order_by('apellidos', 'nombre')[:20]
        ]
    return JsonResponse({'ok': True, 'clientes': clientes})
    return JsonResponse({
        'ok': True,
        'productos': productos,
        'categorias': categorias,
        'tipos': TIPOS_COMPROBANTE,
        'medios': MEDIOS_PAGO,
    })


@pos_api_required
@require_GET
def api_resumen(request):
    """KPIs del dashboard y alertas de stock, directo desde la BD principal."""
    hoy = timezone.localdate()
    cobradas = Venta.objects.filter(
        fecha__date=hoy, estado='COBRADA'
    ).exclude(tipo_comprobante='PRESUPUESTO')
    agg = cobradas.aggregate(
        cantidad=Count('id'),
        facturacion=Sum('total'),
        margen=Sum('margen_bruto'),
    )

    saldo = MovimientoCaja.objects.aggregate(
        total=Sum(
            Case(
                When(tipo='INGRESO', then=F('monto')),
                default=-F('monto'),
                output_field=DecimalField(max_digits=14, decimal_places=2),
            )
        )
    )['total'] or Decimal('0')

    alertas = []
    criticos = (
        ProductoStock.objects.filter(stock__lte=2)
        .select_related('producto', 'color', 'talle')
        .order_by('stock', 'producto__nombre')[:20]
    )
    for st in criticos:
        alertas.append({
            'producto': st.producto.nombre if st.producto_id else '',
            'color': st.color.nombre if st.color_id else '',
            'talle': (st.talle.abbreviation or st.talle.nombre) if st.talle_id else '',
            'stock': st.stock,
        })

    recientes = [
        {
            'numero': v.numero or f'#{v.id}',
            'fecha': timezone.localtime(v.fecha).strftime('%d/%m %H:%M') if v.fecha else '',
            'tipo': v.tipo_comprobante,
            'estado': v.estado,
            'total': _money(v.total),
        }
        for v in Venta.objects.select_related('cliente').order_by('-fecha')[:8]
    ]

    return JsonResponse({
        'ok': True,
        'kpis': {
            'facturacion_hoy': _money(agg['facturacion']),
            'ventas_hoy': agg['cantidad'] or 0,
            'margen_hoy': _money(agg['margen']),
            'saldo_caja': _money(saldo),
        },
        'alertas': alertas,
        'ventas_recientes': recientes,
    })


def _parse_decimal(raw, campo, permitir_cero=True):
    try:
        valor = Decimal(str(raw if raw not in (None, '') else 0))
    except (InvalidOperation, ValueError, TypeError):
        raise PosValidationError(f'{campo} debe ser un número válido.')
    if valor < 0 or (not permitir_cero and valor == 0):
        raise PosValidationError(f'{campo} debe ser mayor que cero.')
    return valor


def _parse_int(raw, campo):
    try:
        return int(raw)
    except (ValueError, TypeError):
        raise PosValidationError(f'{campo} inválido.')


def _preparar_items_venta(items, tipo, estado):
    if not isinstance(items, list) or not items:
        raise PosValidationError('El carrito está vacío.')

    preparados = []
    subtotal = Decimal('0')
    afecta_stock = estado == 'COBRADA' and tipo != 'PRESUPUESTO'
    for row in items:
        if not isinstance(row, dict):
            raise PosValidationError('Item de carrito inválido.')
        producto_id = _parse_int(row.get('producto_id'), 'Producto')
        cantidad = _parse_int(row.get('cantidad'), 'Cantidad')
        if cantidad < 1 or cantidad > 999:
            raise PosValidationError('La cantidad debe estar entre 1 y 999.')

        producto = Producto.objects.filter(id=producto_id).first()
        if not producto:
            raise PosValidationError(f'No existe el producto #{producto_id}.')

        precio = _parse_decimal(producto.precio, 'El precio unitario')
        color_id = row.get('color_id') or None
        talle_id = row.get('talle_id') or None
        if afecta_stock:
            if not color_id or not talle_id:
                raise PosValidationError(
                    f'Seleccioná color y talle de {producto.nombre}'
                )
            stock_row = (
                ProductoStock.objects.select_for_update()
                .filter(
                    producto_id=producto_id,
                    color_id=color_id,
                    talle_id=talle_id,
                )
                .first()
            )
            if not stock_row:
                raise PosValidationError(
                    f'Variante inexistente de {producto.nombre}.'
                )
            if stock_row.stock < cantidad:
                raise PosValidationError(
                    f'Stock insuficiente de {producto.nombre}: hay {stock_row.stock}.'
                )

        preparados.append({
            'producto_id': producto_id,
            'cantidad': cantidad,
            'precio_unitario': str(precio),
            'nombre': producto.nombre,
            'color_id': color_id,
            'talle_id': talle_id,
        })
        subtotal += precio * cantidad

    return preparados, subtotal


def _venta_json(venta):
    return {
        'id': venta.id,
        'numero': venta.numero,
        'total': _money(venta.total),
        'estado': venta.estado,
        'medio_pago': venta.medio_pago,
        'medio_pago_display': venta.get_medio_pago_display(),
        'pagos': [
            {'medio_pago': pago.medio_pago, 'monto': _money(pago.monto)}
            for pago in venta.pagos.order_by('pk')
        ],
    }


@pos_api_required
@require_POST
def api_registrar_venta(request):
    """Crea una venta POS completa (items, pagos, caja y descuento de stock)."""
    try:
        data = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError, AttributeError):
        return JsonResponse({'ok': False, 'error': 'JSON inválido.'}, status=400)

    tipo = str(data.get('tipo_comprobante', 'TICKET')).upper()
    medio = str(data.get('medio_pago', 'EFECTIVO')).upper()
    estado = str(data.get('estado', 'COBRADA')).upper()
    if tipo not in {t['value'] for t in TIPOS_COMPROBANTE}:
        return JsonResponse({'ok': False, 'error': 'Tipo de comprobante inválido.'}, status=400)
    if medio not in {m['value'] for m in MEDIOS_PAGO}:
        return JsonResponse({'ok': False, 'error': 'Medio de pago inválido.'}, status=400)
    if estado not in ESTADOS_POS:
        return JsonResponse({'ok': False, 'error': 'Estado de venta inválido.'}, status=400)
    if estado == 'COBRADA' and medio in {'MP', 'QR', 'DEBITO', 'CREDITO'}:
        return JsonResponse({
            'ok': False,
            'error': 'Confirmá el pago electrónico desde su formulario antes de registrar la venta.',
        }, status=400)

    try:
        descuento = _parse_decimal(data.get('descuento', 0), 'El descuento')
        pagos = data.get('pagos')
        if pagos is not None and not isinstance(pagos, list):
            raise PosValidationError('La lista de pagos no es válida.')
        if estado == 'COBRADA' and medio == 'MIXTO' and not pagos:
            raise PosValidationError('Indicá los importes de cada medio de pago.')
        if estado == 'COBRADA' and isinstance(pagos, list) and any(
            str(pago.get('medio_pago', '')).upper() in {
                'MP', 'QR', 'DEBITO', 'CREDITO',
            }
            for pago in pagos
            if isinstance(pago, dict)
        ):
            raise PosValidationError(
                'Los pagos electrónicos divididos deben confirmarse por la pasarela antes de registrarlos.'
            )

        with transaction.atomic():
            preparados, subtotal = _preparar_items_venta(
                data.get('items') or [],
                tipo,
                estado,
            )
            total = max(Decimal('0'), subtotal - descuento)
            recibido = _parse_decimal(
                data.get('recibido', 0),
                'El monto recibido',
            )
            cliente = None
            cliente_external_id = data.get('cliente_external_id')
            cliente_id = data.get('cliente_id')
            if cliente_external_id:
                try:
                    cliente = Cliente.objects.get(
                        external_id=uuid.UUID(str(cliente_external_id)),
                    )
                except (Cliente.DoesNotExist, ValueError, TypeError):
                    raise PosValidationError('El cliente seleccionado no existe.')
            elif cliente_id not in (None, '', 0, '0'):
                try:
                    cliente = Cliente.objects.get(pk=int(cliente_id))
                except (Cliente.DoesNotExist, TypeError, ValueError):
                    raise PosValidationError('El cliente seleccionado no existe.')
            pagos_cta_cte = medio == 'CTA_CTE' or (
                isinstance(pagos, list)
                and any(
                    isinstance(pago, dict)
                    and str(pago.get('medio_pago', '')).upper() == 'CTA_CTE'
                    for pago in pagos
                )
            )
            if estado == 'COBRADA' and pagos_cta_cte and not cliente:
                raise PosValidationError(
                    'Seleccioná un cliente para cargar la venta en cuenta corriente.'
                )
            if (
                estado == 'COBRADA'
                and medio != 'CTA_CTE'
                and medio != 'MIXTO'
                and recibido < total
            ):
                raise PosValidationError(
                    'El monto recibido no puede ser menor que el total de la venta.'
                )

            venta = registrar_venta_pos(
                preparados,
                tipo_comprobante=tipo,
                medio_pago=medio,
                descuento=descuento,
                cliente=cliente,
                vendedor=request.user,
                estado=estado,
                origen_stock='web',
                pagos=pagos,
            )
    except (PosValidationError, ValueError) as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=400)

    return JsonResponse({
        'ok': True,
        'venta': _venta_json(venta),
        'recibido': _money(recibido),
        'vuelto': _money(max(Decimal('0'), recibido - venta.total)),
    })


@pos_api_required
@require_POST
def api_cobrar_tarjeta_mercado_pago(request):
    try:
        data = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError, AttributeError):
        return JsonResponse({'ok': False, 'error': 'JSON inválido.'}, status=400)

    medio = str(data.get('medio_pago', '')).upper()
    if medio not in {'DEBITO', 'CREDITO'}:
        return JsonResponse({'ok': False, 'error': 'Tipo de tarjeta inválido.'}, status=400)
    if not settings.MERCADO_PAGO_ACCESS_TOKEN:
        return JsonResponse({
            'ok': False,
            'error': 'Mercado Pago no está configurado en el servidor.',
        }, status=503)

    tipo = str(data.get('tipo_comprobante', 'TICKET')).upper()
    if tipo not in {t['value'] for t in TIPOS_COMPROBANTE} or tipo == 'PRESUPUESTO':
        return JsonResponse({'ok': False, 'error': 'Tipo de comprobante inválido.'}, status=400)

    card_data = data.get('card_payment')
    if not isinstance(card_data, dict):
        return JsonResponse({'ok': False, 'error': 'Faltan los datos de la tarjeta.'}, status=400)

    token = str(card_data.get('token') or '').strip()
    payment_method_id = str(card_data.get('payment_method_id') or '').strip()
    if not token or not payment_method_id:
        return JsonResponse({'ok': False, 'error': 'Completá los datos de la tarjeta.'}, status=400)

    try:
        descuento = _parse_decimal(data.get('descuento', 0), 'El descuento')
        installments = _parse_int(card_data.get('installments'), 'Las cuotas')
        if installments < 1:
            raise PosValidationError('La cantidad de cuotas debe ser mayor que cero.')
        if medio == 'DEBITO' and installments != 1:
            raise PosValidationError('Las tarjetas de débito deben cobrarse en una cuota.')

        with transaction.atomic():
            preparados, subtotal = _preparar_items_venta(
                data.get('items') or [],
                tipo,
                'COBRADA',
            )
            total = max(Decimal('0'), subtotal - descuento)
            importe_tarjeta = _parse_decimal(
                card_data.get('transaction_amount'),
                'El importe de la tarjeta',
                permitir_cero=False,
            )
            if total <= 0 or importe_tarjeta != total:
                raise PosValidationError(
                    'El importe de la tarjeta no coincide con el total de la venta.'
                )

            external_reference = uuid.uuid4()
            payer = card_data.get('payer')
            if not isinstance(payer, dict):
                raise PosValidationError('Faltan los datos del titular de la tarjeta.')
            payment_data = {
                'transaction_amount': float(total),
                'token': token,
                'description': 'Venta POS Carlo Magno',
                'installments': installments,
                'payment_method_id': payment_method_id,
                'issuer_id': card_data.get('issuer_id'),
                'payer': payer,
                'external_reference': str(external_reference),
                'statement_descriptor': 'CARLOMAGNO',
            }
            if card_data.get('payment_method_option_id'):
                payment_data['payment_method_option_id'] = card_data['payment_method_option_id']
            if card_data.get('processing_mode'):
                payment_data['processing_mode'] = card_data['processing_mode']

            payment = MercadoPagoService().procesar_pago_tarjeta(payment_data)
            if payment.get('status') != 'approved':
                raise PosValidationError(
                    payment.get('status_detail') or 'Mercado Pago no aprobó el pago.'
                )

            medio_aprobado = {
                'credit_card': 'CREDITO',
                'debit_card': 'DEBITO',
                'prepaid_card': 'DEBITO',
            }.get(payment.get('payment_type_id'))
            if not medio_aprobado:
                raise PosValidationError(
                    'Mercado Pago aprobó un medio de pago distinto a una tarjeta.'
                )

            venta = registrar_venta_pos(
                preparados,
                tipo_comprobante=tipo,
                medio_pago=medio_aprobado,
                descuento=descuento,
                vendedor=request.user,
                estado='COBRADA',
                origen_stock='web',
                external_id=external_reference,
                external_payment_id=str(payment.get('id') or ''),
            )
    except PosValidationError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=400)
    except (ValueError, RequestException) as exc:
        return JsonResponse({
            'ok': False,
            'error': f'No se pudo procesar la tarjeta: {exc}',
        }, status=502)

    return JsonResponse({
        'ok': True,
        'success': True,
        'venta': _venta_json(venta),
        'recibido': _money(venta.total),
        'vuelto': 0,
    })


def _qr_image_data_uri(qr_data):
    image = qrcode.make(qr_data, box_size=8, border=4)
    buffer = io.BytesIO()
    image.save(buffer, format='PNG')
    encoded = base64.b64encode(buffer.getvalue()).decode('ascii')
    return f'data:image/png;base64,{encoded}'


@pos_api_required
@require_POST
def api_crear_pago_qr(request):
    try:
        data = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError, AttributeError):
        return JsonResponse({'ok': False, 'error': 'JSON inválido.'}, status=400)

    if str(data.get('medio_pago', '')).upper() != 'QR':
        return JsonResponse({'ok': False, 'error': 'Elegí QR como medio de pago.'}, status=400)
    if not settings.MERCADO_PAGO_ACCESS_TOKEN or not settings.MERCADO_PAGO_POS_ID:
        return JsonResponse({
            'ok': False,
            'error': 'Configurá Mercado Pago y el identificador de punto de venta para cobrar con QR.',
        }, status=503)

    tipo = str(data.get('tipo_comprobante', 'TICKET')).upper()
    if tipo not in {t['value'] for t in TIPOS_COMPROBANTE} or tipo in {'PRESUPUESTO', 'NC'}:
        return JsonResponse({'ok': False, 'error': 'Tipo de comprobante inválido para cobrar.'}, status=400)

    try:
        descuento = _parse_decimal(
            data.get('descuento', 0),
            'El descuento',
        ).quantize(Decimal('0.01'))
        with transaction.atomic():
            preparados, subtotal = _preparar_items_venta(
                data.get('items') or [],
                tipo,
                'COBRADA',
            )
        total = max(Decimal('0'), subtotal - descuento).quantize(Decimal('0.01'))
        if total <= 0:
            raise PosValidationError('El total debe ser mayor que cero para iniciar el pago.')
    except PosValidationError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=400)

    external_reference = uuid.uuid4()
    expires_at = timezone.now() + timedelta(minutes=10)
    expiration_date = expires_at.isoformat(timespec='milliseconds').replace('+00:00', 'Z')
    descripcion = ', '.join(
        f"{item['cantidad']} × {item['nombre']}"
        for item in preparados
    )
    try:
        qr_order = MercadoPagoService().crear_qr_pos(
            settings.MERCADO_PAGO_POS_ID,
            external_reference,
            total,
            descripcion,
            expiration_date,
        )
        qr_image = _qr_image_data_uri(qr_order['qr_data'])
    except (ValueError, RequestException) as exc:
        return JsonResponse({
            'ok': False,
            'error': f'No se pudo generar el QR de Mercado Pago: {exc}',
        }, status=502)

    pending = dict(request.session.get('pos_qr_pending', {}))
    pending[str(external_reference)] = {
        'items': preparados,
        'tipo_comprobante': tipo,
        'descuento': str(descuento),
        'total': str(total),
        'order_id': qr_order['in_store_order_id'],
        'expires_at': expires_at.timestamp(),
    }
    request.session['pos_qr_pending'] = dict(list(pending.items())[-10:])
    return JsonResponse({
        'ok': True,
        'external_reference': str(external_reference),
        'qr_image': qr_image,
        'total': _money(total),
        'expires_at': expiration_date,
    })


@pos_api_required
@require_POST
def api_confirmar_pago_qr(request):
    try:
        data = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError, AttributeError):
        return JsonResponse({'ok': False, 'error': 'JSON inválido.'}, status=400)

    try:
        external_reference = uuid.UUID(str(data.get('external_reference', '')))
    except (ValueError, AttributeError, TypeError):
        return JsonResponse({'ok': False, 'error': 'Referencia de pago inválida.'}, status=400)

    reference_key = str(external_reference)
    existing_sale = Venta.objects.filter(external_id=external_reference).first()
    pending = request.session.get('pos_qr_pending', {})
    if existing_sale:
        pending.pop(reference_key, None)
        request.session['pos_qr_pending'] = pending
        return JsonResponse({
            'ok': True,
            'paid': True,
            'venta': _venta_json(existing_sale),
            'recibido': _money(existing_sale.total),
            'vuelto': 0,
        })

    pending_sale = pending.get(reference_key)
    if not pending_sale:
        return JsonResponse({
            'ok': False,
            'error': 'No se encontró el cobro QR pendiente en esta sesión.',
        }, status=404)
    qr_expired = timezone.now().timestamp() >= pending_sale['expires_at']
    if not settings.MERCADO_PAGO_ACCESS_TOKEN:
        return JsonResponse({
            'ok': False,
            'error': 'Mercado Pago no está configurado en el servidor.',
        }, status=503)

    try:
        payment_search = MercadoPagoService().buscar_pagos_qr(external_reference)
    except (ValueError, RequestException) as exc:
        return JsonResponse({
            'ok': False,
            'error': f'No se pudo consultar el pago QR: {exc}',
        }, status=502)

    results = payment_search.get('results')
    if not isinstance(results, list):
        return JsonResponse({
            'ok': False,
            'error': 'Mercado Pago devolvió una respuesta de pagos inválida.',
        }, status=502)
    matching_payments = [
        payment for payment in results
        if isinstance(payment, dict)
        and payment.get('external_reference') == reference_key
    ]
    approved_payment = next(
        (payment for payment in matching_payments if payment.get('status') == 'approved'),
        None,
    )
    if not approved_payment:
        if qr_expired:
            pending.pop(reference_key, None)
            request.session['pos_qr_pending'] = pending
            return JsonResponse({
                'ok': True,
                'paid': False,
                'pending': False,
                'message': 'El QR venció. La venta no se registró.',
            })
        return JsonResponse({
            'ok': True,
            'paid': False,
            'pending': True,
            'message': 'Esperando la confirmación del pago QR.',
        })

    try:
        payment_total = Decimal(str(approved_payment.get('transaction_amount')))
    except (InvalidOperation, ValueError, TypeError):
        return JsonResponse({'ok': False, 'error': 'Mercado Pago devolvió un importe inválido.'}, status=502)
    if (
        payment_total != Decimal(pending_sale['total'])
        or approved_payment.get('currency_id') != 'ARS'
    ):
        return JsonResponse({
            'ok': False,
            'error': 'El pago aprobado no coincide con el importe de esta venta.',
        }, status=409)

    try:
        with transaction.atomic():
            prepared_items, _ = _preparar_items_venta(
                pending_sale['items'],
                pending_sale['tipo_comprobante'],
                'COBRADA',
            )
            for current_item, pending_item in zip(prepared_items, pending_sale['items']):
                current_item['precio_unitario'] = pending_item['precio_unitario']
                current_item['nombre'] = pending_item['nombre']
            venta = registrar_venta_pos(
                prepared_items,
                tipo_comprobante=pending_sale['tipo_comprobante'],
                medio_pago='QR',
                descuento=Decimal(pending_sale['descuento']),
                vendedor=request.user,
                estado='COBRADA',
                origen_stock='web',
                external_id=external_reference,
                external_payment_id=str(approved_payment.get('id') or ''),
            )
    except (PosValidationError, ValueError) as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=409)
    except IntegrityError:
        venta = Venta.objects.filter(external_id=external_reference).first()
        if not venta:
            raise

    pending.pop(reference_key, None)
    request.session['pos_qr_pending'] = pending
    return JsonResponse({
        'ok': True,
        'paid': True,
        'venta': _venta_json(venta),
        'recibido': _money(venta.total),
        'vuelto': 0,
    })


@pos_api_required
@require_POST
def api_preferencia_mercado_pago(request):
    try:
        data = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError, AttributeError):
        return JsonResponse({'ok': False, 'error': 'JSON inválido.'}, status=400)

    if not settings.MERCADO_PAGO_ACCESS_TOKEN:
        return JsonResponse({
            'ok': False,
            'error': 'Mercado Pago no está configurado en el servidor.',
        }, status=503)

    tipo = str(data.get('tipo_comprobante', 'TICKET')).upper()
    if tipo not in {t['value'] for t in TIPOS_COMPROBANTE}:
        return JsonResponse({'ok': False, 'error': 'Tipo de comprobante inválido.'}, status=400)
    if str(data.get('medio_pago', '')).upper() != 'MP':
        return JsonResponse({
            'ok': False,
            'error': 'Elegí Mercado Pago como medio de pago para abrir la pasarela.',
        }, status=400)
    if tipo == 'PRESUPUESTO':
        return JsonResponse({
            'ok': False,
            'error': 'Un presupuesto no se puede cobrar con Mercado Pago.',
        }, status=400)

    try:
        descuento = _parse_decimal(data.get('descuento', 0), 'El descuento')
        with transaction.atomic():
            preparados, subtotal = _preparar_items_venta(
                data.get('items') or [],
                tipo,
                'COBRADA',
            )
        total = max(Decimal('0'), subtotal - descuento)
        if total <= 0:
            raise PosValidationError('El total debe ser mayor que cero para iniciar el pago.')
    except PosValidationError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=400)

    external_reference = uuid.uuid4()
    pending_sale = VentaPosPendienteMercadoPago.objects.create(
        external_reference=external_reference,
        items=preparados,
        tipo_comprobante=tipo,
        descuento=descuento,
        total=total,
        vendedor=request.user,
    )
    pos_url = request.build_absolute_uri(reverse('pos_app'))
    success_url = f'{pos_url}?mp_reference={external_reference}'
    failure_url = f'{pos_url}?mp_reference={external_reference}&mp_status=failure'
    pending_url = f'{pos_url}?mp_reference={external_reference}&mp_status=pending'
    color_names = {
        str(pk): nombre
        for pk, nombre in Color.objects.filter(
            pk__in=[
                item['color_id']
                for item in preparados
                if item.get('color_id')
            ]
        ).values_list('pk', 'nombre')
    }
    talle_names = {
        str(pk): abbreviation or nombre
        for pk, nombre, abbreviation in Talle.objects.filter(
            pk__in=[
                item['talle_id']
                for item in preparados
                if item.get('talle_id')
            ]
        ).values_list('pk', 'nombre', 'abbreviation')
    }
    descripcion = ', '.join(
        (
            f"{item['cantidad']} × {item['nombre']} "
            f"· Color: {color_names.get(str(item.get('color_id')), 'Sin color')} "
            f"· Talle: {talle_names.get(str(item.get('talle_id')), 'Único')}"
        )
        for item in preparados
    )

    try:
        preference = MercadoPagoService().crear_preferencia_pos(
            total,
            external_reference,
            descripcion,
            success_url,
            failure_url,
            pending_url,
        )
    except (ValueError, RequestException) as exc:
        pending_sale.delete()
        return JsonResponse({
            'ok': False,
            'error': f'No se pudo iniciar Mercado Pago: {exc}',
        }, status=502)

    if settings.MERCADO_PAGO_ACCESS_TOKEN.startswith('TEST-'):
        init_point = preference.get('sandbox_init_point') or preference.get('init_point')
    else:
        init_point = preference.get('init_point') or preference.get('sandbox_init_point')
    if not init_point:
        pending_sale.delete()
        return JsonResponse({
            'ok': False,
            'error': 'Mercado Pago no devolvió el enlace de pago.',
        }, status=502)

    return JsonResponse({
        'ok': True,
        'init_point': init_point,
        'external_reference': str(external_reference),
    })


@pos_api_required
@require_POST
def api_confirmar_pago_mercado_pago(request):
    try:
        data = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError, AttributeError):
        return JsonResponse({'ok': False, 'error': 'JSON inválido.'}, status=400)

    try:
        external_reference = uuid.UUID(str(data.get('external_reference', '')))
    except (ValueError, AttributeError, TypeError):
        return JsonResponse({'ok': False, 'error': 'Referencia de pago inválida.'}, status=400)

    reference_key = str(external_reference)
    payment_status = str(data.get('status', '')).lower()

    if payment_status in {'pending', 'in_process'}:
        return JsonResponse({
            'ok': True,
            'paid': False,
            'pending': True,
            'message': 'Mercado Pago todavía está procesando el pago.',
        })

    if payment_status != 'approved':
        VentaPosPendienteMercadoPago.objects.filter(
            external_reference=external_reference,
        ).delete()
        return JsonResponse({
            'ok': True,
            'paid': False,
            'message': 'El pago no fue aprobado. La venta no se registró.',
        })

    existing_sale = Venta.objects.filter(external_id=external_reference).first()
    if existing_sale:
        return JsonResponse({
            'ok': True,
            'paid': True,
            'venta': _venta_json(existing_sale),
            'recibido': _money(existing_sale.total),
            'vuelto': 0,
        })
    pending_sale = VentaPosPendienteMercadoPago.objects.filter(
        external_reference=external_reference,
    ).first()
    if not pending_sale:
        return JsonResponse({
            'ok': False,
            'error': 'No se encontró la venta pendiente de este pago en el servidor.',
        }, status=404)

    payment_id = str(data.get('payment_id', ''))
    if not payment_id.isdigit():
        return JsonResponse({'ok': False, 'error': 'Identificador de pago inválido.'}, status=400)
    if not settings.MERCADO_PAGO_ACCESS_TOKEN:
        return JsonResponse({
            'ok': False,
            'error': 'Mercado Pago no está configurado en el servidor.',
        }, status=503)

    try:
        payment = MercadoPagoService().obtener_pago(payment_id)
    except (ValueError, RequestException) as exc:
        return JsonResponse({
            'ok': False,
            'error': f'No se pudo verificar el pago en Mercado Pago: {exc}',
        }, status=502)

    try:
        pago_total = Decimal(str(payment.get('transaction_amount'))).quantize(
            Decimal('0.01'),
        )
        venta_total = pending_sale.total.quantize(Decimal('0.01'))
    except (InvalidOperation, TypeError, AttributeError):
        return JsonResponse({
            'ok': False,
            'error': 'Mercado Pago devolvió un importe inválido.',
        }, status=502)

    if (
        payment.get('status') != 'approved'
        or str(payment.get('external_reference')) != reference_key
        or payment.get('currency_id') != 'ARS'
        or pago_total != venta_total
    ):
        return JsonResponse({
            'ok': False,
            'error': 'El pago no coincide con esta venta o no figura aprobado.',
        }, status=400)

    try:
        with transaction.atomic():
            preparados, subtotal = _preparar_items_venta(
                pending_sale.items,
                pending_sale.tipo_comprobante,
                'COBRADA',
            )
            descuento = pending_sale.descuento
            if max(Decimal('0'), subtotal - descuento) != venta_total:
                raise PosValidationError(
                    'El importe de la venta cambió durante el pago.'
                )
            venta = registrar_venta_pos(
                preparados,
                tipo_comprobante=pending_sale.tipo_comprobante,
                medio_pago='MP',
                descuento=descuento,
                vendedor=pending_sale.vendedor or request.user,
                estado='COBRADA',
                origen_stock='web',
                external_id=external_reference,
                external_payment_id=payment_id,
            )
            pending_sale.delete()
    except (PosValidationError, ValueError) as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=409)

    return JsonResponse({
        'ok': True,
        'paid': True,
        'venta': _venta_json(venta),
        'recibido': _money(venta.total),
        'vuelto': 0,
    })


def _caja_payload():
    movimientos = [
        {
            'id': m.id,
            'fecha': timezone.localtime(m.fecha).strftime('%d/%m %H:%M') if m.fecha else '',
            'tipo': m.tipo,
            'concepto': m.concepto,
            'rubro': m.rubro.nombre if m.rubro_id else '',
            'medio_pago': m.medio_pago,
            'monto': _money(m.monto),
        }
        for m in MovimientoCaja.objects.select_related('rubro').order_by('-fecha')[:150]
    ]
    saldo = MovimientoCaja.objects.aggregate(
        total=Sum(
            Case(
                When(tipo='INGRESO', then=F('monto')),
                default=-F('monto'),
                output_field=DecimalField(max_digits=14, decimal_places=2),
            )
        )
    )['total'] or Decimal('0')
    return {'ok': True, 'movimientos': movimientos, 'saldo': _money(saldo)}


@pos_api_required
@require_GET
def api_caja(request):
    payload = _caja_payload()
    payload['rubros'] = [
        {
            'external_id': str(rubro.external_id),
            'nombre': rubro.nombre,
            'tipo': rubro.tipo,
        }
        for rubro in RubroCaja.objects.order_by('tipo', 'nombre')
    ]
    return JsonResponse(payload)


@pos_api_required
@require_POST
def api_caja_registrar(request):
    try:
        data = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError, AttributeError):
        return JsonResponse({'ok': False, 'error': 'JSON inválido.'}, status=400)

    tipo = str(data.get('tipo', 'EGRESO')).upper()
    if tipo not in {'INGRESO', 'EGRESO'}:
        return JsonResponse({'ok': False, 'error': 'Tipo de movimiento inválido.'}, status=400)

    concepto = str(data.get('concepto', '')).strip()[:160]
    if not concepto:
        return JsonResponse({'ok': False, 'error': 'Ingresá un concepto.'}, status=400)

    medio = str(data.get('medio_pago', 'EFECTIVO')).upper()
    if medio not in {
        m['value'] for m in MEDIOS_PAGO
        if m['value'] not in {'MIXTO', 'CTA_CTE'}
    }:
        return JsonResponse({'ok': False, 'error': 'Medio de pago inválido.'}, status=400)

    try:
        monto = _parse_decimal(data.get('monto'), 'El monto', permitir_cero=False)
    except PosValidationError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=400)

    try:
        rubro_external_id = uuid.UUID(str(data.get('rubro_id') or ''))
        rubro = RubroCaja.objects.get(
            external_id=rubro_external_id,
            tipo=tipo,
        )
    except (ValueError, TypeError, RubroCaja.DoesNotExist):
        return JsonResponse({
            'ok': False,
            'error': 'Seleccioná un rubro válido para este tipo de movimiento.',
        }, status=400)

    MovimientoCaja.objects.create(
        tipo=tipo,
        rubro=rubro,
        concepto=concepto,
        monto=monto,
        medio_pago=medio,
    )
    return JsonResponse(_caja_payload())
