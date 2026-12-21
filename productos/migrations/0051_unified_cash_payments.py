import uuid

from django.db import migrations, models
import django.db.models.deletion
from django.db.models import Q


def backfill_cash_payment_links(apps, schema_editor):
    database = schema_editor.connection.alias
    Cliente = apps.get_model('productos', 'Cliente')
    RubroCaja = apps.get_model('productos', 'RubroCaja')
    MovimientoCaja = apps.get_model('productos', 'MovimientoCaja')
    VentaPago = apps.get_model('productos', 'VentaPago')

    for cliente in Cliente.objects.using(database).filter(external_id__isnull=True):
        Cliente.objects.using(database).filter(pk=cliente.pk).update(
            external_id=uuid.uuid4(),
        )

    ventas_rubros = list(
        RubroCaja.objects.using(database)
        .filter(nombre__iexact='Ventas', tipo='INGRESO')
        .order_by('pk')
    )
    if ventas_rubros:
        ventas_rubro = ventas_rubros[0]
        for duplicate in ventas_rubros[1:]:
            MovimientoCaja.objects.using(database).filter(
                rubro_id=duplicate.pk,
            ).update(rubro_id=ventas_rubro.pk)
            duplicate.delete(using=database)
    else:
        ventas_rubro = RubroCaja.objects.using(database).create(
            nombre='Ventas',
            tipo='INGRESO',
            external_id=uuid.uuid4(),
        )

    for rubro in RubroCaja.objects.using(database).filter(external_id__isnull=True):
        RubroCaja.objects.using(database).filter(pk=rubro.pk).update(
            external_id=uuid.uuid4(),
        )

    MovimientoCaja.objects.using(database).filter(
        rubro__isnull=True,
    ).update(legacy_uncategorized=True)

    provider_ids = (
        VentaPago.objects.using(database)
        .exclude(external_payment_id__isnull=True)
        .exclude(external_payment_id='')
        .values_list('external_payment_id', flat=True)
    )
    seen_provider_ids = set()
    duplicates = set()
    for payment_id in provider_ids.iterator():
        if payment_id in seen_provider_ids:
            duplicates.add(payment_id)
        seen_provider_ids.add(payment_id)
    if duplicates:
        sample = ', '.join(sorted(duplicates)[:5])
        raise RuntimeError(
            'No se puede hacer único external_payment_id; hay pagos repetidos: '
            f'{sample}. Resolverlos antes de migrar.'
        )

    used_movements = set(
        VentaPago.objects.using(database)
        .exclude(movimiento_caja__isnull=True)
        .values_list('movimiento_caja_id', flat=True)
    )
    payments = VentaPago.objects.using(database).select_related('venta').order_by('pk')
    for payment in payments.iterator():
        updates = {}
        if payment.external_id is None:
            updates['external_id'] = uuid.uuid4()
        if payment.external_payment_id == '':
            updates['external_payment_id'] = None

        if payment.medio_pago == 'CTA_CTE':
            updates['estado'] = 'PENDIENTE'
        else:
            updates['estado'] = 'CONFIRMADO'

        if payment.medio_pago != 'CTA_CTE' and payment.movimiento_caja_id is None:
            candidates = [
                candidate
                for candidate in MovimientoCaja.objects.using(database).filter(
                    venta_id=payment.venta_id,
                    tipo='INGRESO',
                    medio_pago=payment.medio_pago,
                    monto=payment.monto,
                ).order_by('pk').iterator()
                if candidate.pk not in used_movements
            ]
            if len(candidates) > 1:
                raise RuntimeError(
                    'No se puede asociar un pago histórico con un movimiento de caja '
                    f'sin ambigüedad (VentaPago {payment.pk}). Revisar movimientos '
                    'duplicados antes de migrar.'
                )
            movement = candidates[0] if candidates else None
            if movement is None:
                movement = MovimientoCaja.objects.using(database).create(
                    tipo='INGRESO',
                    rubro=ventas_rubro,
                    legacy_uncategorized=False,
                    concepto=f'Venta {payment.venta.numero} ({payment.medio_pago})',
                    monto=payment.monto,
                    medio_pago=payment.medio_pago,
                    venta_id=payment.venta_id,
                )
            elif movement.rubro_id != ventas_rubro.pk or movement.legacy_uncategorized:
                movement.rubro_id = ventas_rubro.pk
                movement.legacy_uncategorized = False
                movement.save(
                    using=database,
                    update_fields=['rubro', 'legacy_uncategorized'],
                )
            updates['movimiento_caja_id'] = movement.pk
            used_movements.add(movement.pk)

        if updates:
            VentaPago.objects.using(database).filter(pk=payment.pk).update(**updates)


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0050_productotallemedida'),
    ]

    operations = [
        migrations.AddField(
            model_name='cliente',
            name='external_id',
            field=models.UUIDField(null=True, unique=True, editable=False),
        ),
        migrations.AddField(
            model_name='rubrocaja',
            name='external_id',
            field=models.UUIDField(null=True, unique=True, editable=False),
        ),
        migrations.AddField(
            model_name='movimientocaja',
            name='legacy_uncategorized',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='ventapago',
            name='external_id',
            field=models.UUIDField(null=True, unique=True, editable=False),
        ),
        migrations.AddField(
            model_name='ventapago',
            name='estado',
            field=models.CharField(
                choices=[('CONFIRMADO', 'Confirmado'), ('PENDIENTE', 'Pendiente de cobro')],
                default='PENDIENTE',
                max_length=12,
            ),
        ),
        migrations.AddField(
            model_name='ventapago',
            name='movimiento_caja',
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='pago',
                to='productos.movimientocaja',
            ),
        ),
        migrations.AddField(
            model_name='ventapago',
            name='pedido',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='pagos',
                to='productos.pedido',
            ),
        ),
        migrations.AddField(
            model_name='ventapago',
            name='cliente',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='pagos_caja',
                to='productos.cliente',
            ),
        ),
        migrations.AlterField(
            model_name='ventapago',
            name='venta',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='pagos',
                to='productos.venta',
            ),
        ),
        migrations.AlterField(
            model_name='ventapago',
            name='external_payment_id',
            field=models.CharField(blank=True, null=True, max_length=50),
        ),
        migrations.AddField(
            model_name='movimientocuentacorriente',
            name='venta_pago',
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='movimiento_cuenta_corriente',
                to='productos.ventapago',
            ),
        ),
        migrations.AlterField(
            model_name='venta',
            name='medio_pago',
            field=models.CharField(
                choices=[
                    ('EFECTIVO', 'Efectivo'),
                    ('DEBITO', 'Tarjeta Débito'),
                    ('CREDITO', 'Tarjeta Crédito'),
                    ('TRANSFERENCIA', 'Transferencia'),
                    ('MP', 'Mercado Pago'),
                    ('QR', 'QR Mercado Pago'),
                    ('CTA_CTE', 'Cuenta Corriente'),
                    ('MIXTO', 'Pago dividido'),
                ],
                default='EFECTIVO',
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name='ventapago',
            name='medio_pago',
            field=models.CharField(
                choices=[
                    ('EFECTIVO', 'Efectivo'),
                    ('DEBITO', 'Tarjeta Débito'),
                    ('CREDITO', 'Tarjeta Crédito'),
                    ('TRANSFERENCIA', 'Transferencia'),
                    ('MP', 'Mercado Pago'),
                    ('QR', 'QR Mercado Pago'),
                    ('CTA_CTE', 'Cuenta Corriente'),
                ],
                default='EFECTIVO',
                max_length=20,
            ),
        ),
        migrations.RunPython(backfill_cash_payment_links, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='cliente',
            name='external_id',
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
        migrations.AlterField(
            model_name='rubrocaja',
            name='external_id',
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
        migrations.AlterField(
            model_name='ventapago',
            name='external_id',
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
        migrations.AddConstraint(
            model_name='ventapago',
            constraint=models.CheckConstraint(
                condition=(
                    Q(venta__isnull=False, pedido__isnull=True, cliente__isnull=True)
                    | Q(venta__isnull=True, pedido__isnull=False, cliente__isnull=True)
                    | Q(venta__isnull=True, pedido__isnull=True, cliente__isnull=False)
                ),
                name='ventapago_requires_single_origin',
            ),
        ),
        migrations.AddConstraint(
            model_name='ventapago',
            constraint=models.CheckConstraint(
                condition=~Q(estado='CONFIRMADO') | Q(movimiento_caja__isnull=False),
                name='confirmed_ventapago_requires_cash_movement',
            ),
        ),
        migrations.AddConstraint(
            model_name='ventapago',
            constraint=models.UniqueConstraint(
                condition=Q(external_payment_id__isnull=False),
                fields=('external_payment_id',),
                name='unique_ventapago_provider_payment',
            ),
        ),
        migrations.AddConstraint(
            model_name='movimientocaja',
            constraint=models.CheckConstraint(
                condition=Q(rubro__isnull=False) | Q(legacy_uncategorized=True),
                name='cash_movement_requires_rubro',
            ),
        ),
    ]
