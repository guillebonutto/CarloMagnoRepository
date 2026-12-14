from django.db import migrations


def rename_product(apps, schema_editor):
    Producto = apps.get_model("productos", "Producto")
    Producto.objects.using(schema_editor.connection.alias).filter(
        codigo="001083"
    ).update(nombre="corbatín")


class Migration(migrations.Migration):

    dependencies = [
        ("productos", "0042_movement_external_ids"),
    ]

    operations = [
        migrations.RunPython(rename_product, migrations.RunPython.noop),
    ]
