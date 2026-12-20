import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0048_pedido_estado_entrega_venta_comprobante_referencia_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='VentaPosPendienteMercadoPago',
            fields=[
                (
                    'id',
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name='ID',
                    ),
                ),
                (
                    'external_reference',
                    models.UUIDField(editable=False, unique=True),
                ),
                ('items', models.JSONField()),
                ('tipo_comprobante', models.CharField(max_length=15)),
                (
                    'descuento',
                    models.DecimalField(decimal_places=2, max_digits=12),
                ),
                ('total', models.DecimalField(decimal_places=2, max_digits=12)),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                (
                    'vendedor',
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                'ordering': ['-fecha_creacion'],
            },
        ),
    ]
