from decimal import Decimal
from django.db import transaction
from django.utils.dateparse import parse_datetime

from .models import (
    Color,
    MovimientoCaja,
    MovimientoStock,
    Producto,
    ProductoStock,
    Talle,
    Venta,
    VentaItem,
    VentaPago,
)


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
            pagos_list = pagos if pagos else [{'medio_pago': medio_pago, 'monto': total}]
            for p_row in pagos_list:
                m_pago = p_row.get('medio_pago', medio_pago)
                m_monto = Decimal(str(p_row.get('monto', 0)))
                if m_monto <= 0:
                    continue
                VentaPago.objects.create(
                    venta=venta,
                    medio_pago=m_pago,
                    monto=m_monto,
                    external_payment_id=(
                        str(external_payment_id or '')
                        if m_pago in {'MP', 'QR', 'DEBITO', 'CREDITO'}
                        else ''
                    ),
                )
                if m_pago != 'CTA_CTE':
                    MovimientoCaja.objects.create(
                        tipo='INGRESO',
                        concepto=f"Venta {venta.numero} ({m_pago})",
                        monto=m_monto,
                        medio_pago=m_pago,
                        venta=venta,
                    )

    return venta
