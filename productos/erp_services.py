from decimal import Decimal
import uuid

from django.db import transaction
from django.db.models import Sum
from django.utils.dateparse import parse_datetime

from .models import (
    Cliente,
    Color,
    MovimientoCaja,
    MovimientoCuentaCorriente,
    MovimientoStock,
    Producto,
    ProductoStock,
    Talle,
    Venta,
    VentaItem,
    VentaPago,
    RubroCaja,
)


MEDIOS_ELECTRONICOS = {'MP', 'QR', 'DEBITO', 'CREDITO'}


def _rubro_ventas():
    rubro = RubroCaja.objects.filter(
        nombre__iexact='Ventas',
        tipo='INGRESO',
    ).order_by('pk').first()
    if rubro:
        return rubro
    return RubroCaja.objects.create(nombre='Ventas', tipo='INGRESO')


def registrar_venta_pos(
    items_data,
    tipo_comprobante='TICKET',
    medio_pago='EFECTIVO',
    descuento=Decimal('0'),
    cliente=None,
    vendedor=None,
    estado='COBRADA',
    pagos=None,
    origen_stock='local',
    external_id=None,
    external_payment_id=None,
    numero=None,
    fecha=None,
):
    """
    Registra una venta unificada:
    - Crea Venta + VentaItem con costo histórico
    - Si estado == 'COBRADA' y tipo != 'PRESUPUESTO': descuenta stock exacto, encola MovimientoStock y registra VentaPago + MovimientoCaja
    """
    descuento = Decimal(str(descuento or 0))
    subtotal = Decimal('0')
    costo_total = Decimal('0')
    afecta_stock = (estado == 'COBRADA' and tipo_comprobante != 'PRESUPUESTO')
    pagos_list = pagos if pagos is not None else [
        {'medio_pago': medio_pago, 'monto': None},
    ]

    with transaction.atomic():
        datos_venta = dict(
            tipo_comprobante=tipo_comprobante,
            medio_pago=medio_pago,
            cliente=cliente,
            vendedor=vendedor,
            descuento=descuento,
            estado=estado,
            estado_fiscal='INTERNA',
        )
        if external_id:
            datos_venta['external_id'] = external_id
        if numero:
            datos_venta['numero'] = numero
        venta = Venta.objects.create(**datos_venta)
        if not venta.numero:
            venta.numero = f"{tipo_comprobante[:3]}-{venta.id:06d}"
        if fecha:
            fecha_dt = parse_datetime(str(fecha)) if isinstance(fecha, str) else fecha
            if fecha_dt is not None:
                Venta.objects.filter(pk=venta.pk).update(fecha=fecha_dt)
                venta.fecha = fecha_dt

        for row in items_data:
            producto = Producto.objects.get(id=row['producto_id'])
            cantidad = int(row['cantidad'])
            color = Color.objects.filter(id=row.get('color_id')).first() if row.get('color_id') else None
            talle = Talle.objects.filter(id=row.get('talle_id')).first() if row.get('talle_id') else None

            precio_unit = Decimal(str(row.get('precio_unitario', producto.precio)))
            costo_unit = producto.costo_actual or Decimal('0')
            item_sub = precio_unit * cantidad

            VentaItem.objects.create(
                venta=venta,
                producto=producto,
                color=color,
                talle=talle,
                cantidad=cantidad,
                precio_unitario=precio_unit,
                costo_unitario_historico=costo_unit,
                subtotal=item_sub,
            )

            subtotal += item_sub
            costo_total += costo_unit * cantidad

            if afecta_stock and color and talle:
                stock_obj, _ = ProductoStock.objects.get_or_create(
                    producto=producto, color=color, talle=talle, defaults={'stock': 0}
                )
                stock_obj.stock = max(0, stock_obj.stock - cantidad)
                stock_obj.save(update_fields=['stock'])

                MovimientoStock.objects.create(
                    producto_codigo=producto.codigo or '',
                    color_nombre=color.nombre,
                    talle_abbr=talle.abbreviation or talle.nombre,
                    delta=-cantidad,
                    motivo=f"Venta {venta.numero}",
                    origen=origen_stock,
                    sincronizado=origen_stock != 'local',
                )

        total = max(Decimal('0'), subtotal - descuento)
        venta.subtotal = subtotal
        venta.total = total
        venta.costo_total_historico = costo_total
        venta.margen_bruto = total - costo_total
        venta.save(update_fields=['numero', 'subtotal', 'total', 'costo_total_historico', 'margen_bruto'])

        if afecta_stock and total > 0:
            if not pagos_list:
                raise ValueError('La venta debe incluir al menos un medio de pago.')
            pagos_preparados = []
            total_pagado = Decimal('0')
            for p_row in pagos_list:
                m_pago = str(p_row.get('medio_pago', medio_pago)).upper()
                if m_pago not in {
                    choice[0] for choice in VentaPago._meta.get_field('medio_pago').choices
                }:
                    raise ValueError(f'Medio de pago inválido: {m_pago}.')
                m_monto = Decimal(str(
                    total if p_row.get('monto') is None else p_row.get('monto')
                ))
                if m_monto <= 0 or m_monto.as_tuple().exponent < -2:
                    raise ValueError('Cada importe de pago debe ser positivo y tener hasta dos decimales.')
                payment_id = p_row.get('external_payment_id')
                if payment_id is None and len(pagos_list) == 1:
                    payment_id = external_payment_id
                if m_pago in MEDIOS_ELECTRONICOS and not payment_id:
                    raise ValueError(
                        f'El pago con {m_pago} requiere una confirmación de la pasarela.'
                    )
                pagos_preparados.append((p_row, m_pago, m_monto, payment_id))
                total_pagado += m_monto

            if total_pagado != total:
                raise ValueError('La suma de los pagos debe coincidir con el total de la venta.')
            if medio_pago == 'MIXTO' and len(pagos_preparados) < 2:
                raise ValueError('Un pago dividido debe incluir al menos dos medios de pago.')

            for p_row, m_pago, m_monto, payment_id in pagos_preparados:
                movimiento = None
                if m_pago != 'CTA_CTE':
                    cash_external_id = p_row.get('cash_movement_external_id')
                    movimiento = MovimientoCaja.objects.create(
                        external_id=(
                            uuid.UUID(str(cash_external_id))
                            if cash_external_id
                            else uuid.uuid4()
                        ),
                        tipo='INGRESO',
                        rubro=_rubro_ventas(),
                        concepto=f"Venta {venta.numero} ({m_pago})",
                        monto=m_monto,
                        medio_pago=m_pago,
                        venta=venta,
                    )
                payment_external_id = p_row.get('external_id')
                if payment_external_id:
                    payment_external_id = uuid.UUID(str(payment_external_id))
                payment = VentaPago.objects.create(
                    external_id=payment_external_id or uuid.uuid4(),
                    venta=venta,
                    medio_pago=m_pago,
                    monto=m_monto,
                    external_payment_id=str(payment_id) if payment_id else None,
                    estado='CONFIRMADO' if movimiento else 'PENDIENTE',
                    movimiento_caja=movimiento,
                )
                if m_pago == 'CTA_CTE':
                    if not cliente:
                        raise ValueError(
                            'Seleccioná un cliente para cargar la venta en cuenta corriente.'
                        )
                    MovimientoCuentaCorriente.objects.create(
                        external_id=payment_external_id,
                        cliente=cliente,
                        venta=venta,
                        venta_pago=payment,
                        tipo='CARGO',
                        concepto=f'Venta {venta.numero}',
                        monto=m_monto,
                    )

    return venta


@transaction.atomic
def registrar_pago_cuenta_corriente(
    cliente,
    monto,
    medio_pago='EFECTIVO',
    concepto='Pago de cuenta corriente',
    external_id=None,
    external_payment_id=None,
    cash_movement_external_id=None,
):
    monto = Decimal(str(monto))
    medio_pago = str(medio_pago).upper()
    if monto <= 0 or monto.as_tuple().exponent < -2:
        raise ValueError('El pago debe ser positivo y tener hasta dos decimales.')
    if medio_pago not in {
        choice[0] for choice in VentaPago._meta.get_field('medio_pago').choices
    } or medio_pago == 'CTA_CTE':
        raise ValueError('Medio de pago inválido para cobrar una cuenta corriente.')
    if medio_pago in MEDIOS_ELECTRONICOS and not external_payment_id:
        raise ValueError('El pago electrónico debe estar aprobado por la pasarela.')

    payment_external_id = uuid.UUID(str(external_id)) if external_id else uuid.uuid4()
    provider_payment_id = str(external_payment_id) if external_payment_id else None
    existing = VentaPago.objects.filter(external_id=payment_external_id).first()
    if existing:
        if (
            existing.cliente_id != cliente.pk
            or existing.monto != monto
            or existing.medio_pago != medio_pago
            or existing.external_payment_id != provider_payment_id
        ):
            raise ValueError('El identificador del pago ya fue usado con otros datos.')
        return existing

    cliente = Cliente.objects.select_for_update().get(pk=cliente.pk)
    resumen = MovimientoCuentaCorriente.objects.filter(
        cliente=cliente,
    ).values('tipo').annotate(total=Sum('monto'))
    saldo = sum(
        (row['total'] if row['tipo'] == 'CARGO' else -row['total'])
        for row in resumen
    )
    if monto > saldo:
        raise ValueError(f'El pago no puede superar el saldo pendiente de ${saldo:.2f}.')

    movimiento = MovimientoCaja.objects.create(
        external_id=(
            uuid.UUID(str(cash_movement_external_id))
            if cash_movement_external_id
            else uuid.uuid4()
        ),
        tipo='INGRESO',
        rubro=_rubro_ventas(),
        concepto=concepto[:160],
        monto=monto,
        medio_pago=medio_pago,
    )
    pago = VentaPago.objects.create(
        external_id=payment_external_id,
        cliente=cliente,
        medio_pago=medio_pago,
        monto=monto,
        external_payment_id=provider_payment_id,
        estado='CONFIRMADO',
        movimiento_caja=movimiento,
    )
    MovimientoCuentaCorriente.objects.create(
        external_id=payment_external_id,
        cliente=cliente,
        venta_pago=pago,
        tipo='PAGO',
        concepto=concepto[:160],
        monto=monto,
    )
    return pago


@transaction.atomic
def registrar_pago_pedido(
    pedido,
    medio_pago,
    external_payment_id,
    external_id=None,
):
    medio_pago = str(medio_pago).upper()
    provider_payment_id = str(external_payment_id or '')
    if not provider_payment_id:
        raise ValueError('Falta el identificador de la aprobación del pago.')
    if medio_pago not in MEDIOS_ELECTRONICOS:
        raise ValueError('Medio electrónico no admitido para este pedido.')
    if pedido.estado_pago != 'pagado':
        raise ValueError('Solo se puede registrar un pedido con pago aprobado.')

    importe = Decimal(str(pedido.total))
    existing = VentaPago.objects.filter(
        external_payment_id=provider_payment_id,
    ).first()
    if existing:
        if (
            existing.pedido_id != pedido.pk
            or existing.monto != importe
            or existing.medio_pago != medio_pago
        ):
            raise ValueError('El pago de Mercado Pago ya está asociado a otro pedido.')
        return existing

    movimiento = MovimientoCaja.objects.create(
        tipo='INGRESO',
        rubro=_rubro_ventas(),
        concepto=f'Pedido web #{pedido.pk} ({medio_pago})',
        monto=importe,
        medio_pago=medio_pago,
    )
    payment_external_id = uuid.UUID(str(external_id)) if external_id else uuid.uuid4()
    return VentaPago.objects.create(
        external_id=payment_external_id,
        pedido=pedido,
        medio_pago=medio_pago,
        monto=importe,
        external_payment_id=provider_payment_id,
        estado='CONFIRMADO',
        movimiento_caja=movimiento,
    )
