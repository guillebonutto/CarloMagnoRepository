from django.db import migrations


def corregir_textos(apps, schema_editor):
    database = schema_editor.connection.alias
    Producto = apps.get_model("productos", "Producto")
    Categoria = apps.get_model("productos", "Categoria")

    for producto in Producto.objects.using(database).all().iterator(chunk_size=200):
        nombre = producto.nombre
        descripcion = producto.descripcion
        nombre = nombre.replace("Algod�n", "Algodón")
        nombre = nombre.replace("Pa�o", "Paño")
        nombre = nombre.replace("Pantal�n", "Pantalón")
        nombre = nombre.replace("pu�o", "puño")
        nombre = nombre.replace("Pilot�n", "Pilotín")
        descripcion = descripcion.replace("Algod�n", "Algodón")
        descripcion = descripcion.replace("Pa�o", "Paño")
        descripcion = descripcion.replace("Pantal�n", "Pantalón")
        descripcion = descripcion.replace("pu�o", "puño")

        update_fields = []
        if nombre != producto.nombre:
            producto.nombre = nombre
            update_fields.append("nombre")
        if descripcion != producto.descripcion:
            producto.descripcion = descripcion
            update_fields.append("descripcion")
        if update_fields:
            producto.save(using=database, update_fields=update_fields)

    for categoria in Categoria.objects.using(database).all().iterator(chunk_size=200):
        nombre = categoria.nombre.replace("\ufffd", "ó")
        nombre = nombre.replace("B�xers", "Bóxers")
        if nombre != categoria.nombre:
            categoria.nombre = nombre
            categoria.save(using=database, update_fields=["nombre"])


class Migration(migrations.Migration):

    dependencies = [
        ("productos", "0033_promocion_rubrocaja_tarjeta_vendedor_and_more"),
    ]

    operations = [
        migrations.RunPython(corregir_textos, migrations.RunPython.noop),
    ]
