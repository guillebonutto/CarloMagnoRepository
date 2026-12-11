import uuid

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0031_venta_estado_venta_estado_fiscal_ventapago'),
    ]

    operations = [
        migrations.AddField(
            model_name='movimientocaja',
            name='external_id',
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
            preserve_default=False,
        ),
    ]
