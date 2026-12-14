from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0041_alter_venta_medio_pago_alter_ventapago_medio_pago'),
    ]

    operations = [
        migrations.AddField(
            model_name='movimientocuentacorriente',
            name='external_id',
            field=models.UUIDField(blank=True, editable=False, null=True, unique=True),
        ),
        migrations.AddField(
            model_name='movimientoproveedor',
            name='external_id',
            field=models.UUIDField(blank=True, editable=False, null=True, unique=True),
        ),
        migrations.AddField(
            model_name='movimientovendedor',
            name='external_id',
            field=models.UUIDField(blank=True, editable=False, null=True, unique=True),
        ),
    ]
