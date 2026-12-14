from decimal import Decimal

from django.db import migrations


def set_product_price(apps, schema_editor):
    Producto = apps.get_model("productos", "Producto")
    Producto.objects.using(schema_editor.connection.alias).filter(
        codigo="001083"
    ).update(precio=Decimal("50000.00"))


class Migration(migrations.Migration):

    dependencies = [
        ("productos", "0043_rename_product_001083_to_corbatin"),
    ]

    operations = [
        migrations.RunPython(set_product_price, migrations.RunPython.noop),
    ]
