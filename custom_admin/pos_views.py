"""Backend del POS web (Carlo Magno).

Expone la información del ERP en vivo (PostgreSQL/Supabase) y registra ventas
usando el mismo servicio transaccional que la app de escritorio.
"""
import json
from decimal import Decimal, InvalidOperation
from functools import wraps

from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Case, Count, DecimalField, F, Q, Sum, When
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from productos.erp_services import registrar_venta_pos
from productos.models import MovimientoCaja, Producto, ProductoStock, Venta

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
    {'value': 'CTA_CTE', 'label': 'Cuenta corriente'},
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
        .select_related('categoria', 'marca')
        .prefetch_related('stock_items__color', 'stock_items__talle')
    )
    if q:
        qs = qs.filter(Q(codigo__icontains=q) | Q(nombre__icontains=q))
    qs = qs.order_by('nombre')[:500]

    productos = [_producto_payload(p) for p in qs]
    categorias = sorted({p['categoria'] for p in productos if p['categoria']})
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

    items = data.get('items') or []
    if not isinstance(items, list) or not items:
        return JsonResponse({'ok': False, 'error': 'El carrito está vacío.'}, status=400)

    try:
        descuento = _parse_decimal(data.get('descuento', 0), 'El descuento')

        with transaction.atomic():
            preparados = []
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

                precio = _parse_decimal(
                    row.get('precio_unitario', producto.precio), 'El precio unitario'
                )
                color_id = row.get('color_id') or None
                talle_id = row.get('talle_id') or None
                afecta_stock = estado == 'COBRADA' and tipo != 'PRESUPUESTO'

                if afecta_stock:
                    if not color_id or not talle_id:
                        raise PosValidationError(
                            f'Seleccioná color y talle de {producto.nombre}'
                        )
                    stock_row = (
                        ProductoStock.objects.select_for_update()
                        .filter(producto_id=producto_id, color_id=color_id, talle_id=talle_id)
                        .first()
                    )
                    if not stock_row:
                        raise PosValidationError(f'Variante inexistente de {producto.nombre}.')
                    if stock_row.stock < cantidad:
                        raise PosValidationError(
                            f'Stock insuficiente de {producto.nombre}: hay {stock_row.stock}.'
                        )

                preparados.append({
                    'producto_id': producto_id,
                    'cantidad': cantidad,
                    'precio_unitario': str(precio),
                    'color_id': color_id,
                    'talle_id': talle_id,
                })

            venta = registrar_venta_pos(
                preparados,
                tipo_comprobante=tipo,
                medio_pago=medio,
                descuento=descuento,
                vendedor=request.user,
                estado=estado,
                origen_stock='web',
            )
    except PosValidationError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=400)

    return JsonResponse({
        'ok': True,
        'venta': {
            'id': venta.id,
            'numero': venta.numero,
            'total': _money(venta.total),
            'estado': venta.estado,
        },
    })


def _caja_payload():
    movimientos = [
        {
            'id': m.id,
            'fecha': timezone.localtime(m.fecha).strftime('%d/%m %H:%M') if m.fecha else '',
            'tipo': m.tipo,
            'concepto': m.concepto,
            'medio_pago': m.medio_pago,
            'monto': _money(m.monto),
        }
        for m in MovimientoCaja.objects.order_by('-fecha')[:150]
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
    return JsonResponse(_caja_payload())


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
    if medio not in {m['value'] for m in MEDIOS_PAGO}:
        return JsonResponse({'ok': False, 'error': 'Medio de pago inválido.'}, status=400)

    try:
        monto = _parse_decimal(data.get('monto'), 'El monto', permitir_cero=False)
    except PosValidationError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=400)

    MovimientoCaja.objects.create(
        tipo=tipo, concepto=concepto, monto=monto, medio_pago=medio
    )
    return JsonResponse(_caja_payload())
