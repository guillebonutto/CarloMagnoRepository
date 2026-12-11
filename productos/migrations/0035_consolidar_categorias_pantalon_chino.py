from django.db import migrations


SOURCE_CATEGORIES = (
    ('Gabardina Corte Chino', 'Gabardina'),
    ('Poplin Chino', 'Poplin'),
)


def _find_or_create_named(queryset, name, **defaults):
    instance = queryset.filter(nombre__iexact=name).order_by('pk').first()
    if instance is not None:
        return instance
    return queryset.create(nombre=name, **defaults)


def consolidate_chino_categories(apps, schema_editor):
    database = schema_editor.connection.alias
    Categoria = apps.get_model('productos', 'Categoria')
    Producto = apps.get_model('productos', 'Producto')
    Tipo = apps.get_model('productos', 'Tipo')

    pants = Categoria.objects.using(database).filter(
        nombre__iexact='Pantalones',
        parent__isnull=True,
    ).order_by('pk').first()
    if pants is None:
        return

    chino = _find_or_create_named(
        Categoria.objects.using(database).filter(parent_id=pants.pk),
        'Chino',
        parent_id=pants.pk,
    )

    for source_name, fabric_name in SOURCE_CATEGORIES:
        source_categories = Categoria.objects.using(database).filter(
            parent_id=pants.pk,
            nombre__iexact=source_name,
        )
        if not source_categories.exists():
            continue

        tipo = _find_or_create_named(
            Tipo.objects.using(database).all(),
            fabric_name,
            order=0,
            esta_activo=True,
        )
        for source in source_categories:
            products = Producto.objects.using(database).filter(
                categoria_id=source.pk,
            )
            products.filter(tipo__isnull=True).update(tipo_id=tipo.pk)
            products.update(categoria_id=chino.pk)

            if source.pk == chino.pk:
                continue
            if source.descripcion:
                note = '{}: {}'.format(source.nombre, source.descripcion)
                if note not in chino.descripcion:
                    chino.descripcion = '\n'.join(
                        part for part in (chino.descripcion, note) if part
                    )
                    chino.save(using=database, update_fields=['descripcion'])
            if not source.subcategorias.using(database).exists():
                source.delete(using=database)


def restore_chino_categories(apps, schema_editor):
    database = schema_editor.connection.alias
    Categoria = apps.get_model('productos', 'Categoria')
    Producto = apps.get_model('productos', 'Producto')
    Tipo = apps.get_model('productos', 'Tipo')

    pants = Categoria.objects.using(database).filter(
        nombre__iexact='Pantalones',
        parent__isnull=True,
    ).order_by('pk').first()
    if pants is None:
        return

    chino = Categoria.objects.using(database).filter(
        parent_id=pants.pk,
        nombre__iexact='Chino',
    ).order_by('pk').first()
    if chino is None:
        return

    for source_name, fabric_name in SOURCE_CATEGORIES:
        tipo = Tipo.objects.using(database).filter(
            nombre__iexact=fabric_name,
        ).order_by('pk').first()
        if tipo is None:
            continue

        source = _find_or_create_named(
            Categoria.objects.using(database).filter(parent_id=pants.pk),
            source_name,
            parent_id=pants.pk,
            descripcion='',
        )
        Producto.objects.using(database).filter(
            categoria_id=chino.pk,
            tipo_id=tipo.pk,
        ).update(categoria_id=source.pk)

    if (
        not Producto.objects.using(database).filter(categoria_id=chino.pk).exists()
        and not chino.subcategorias.using(database).exists()
    ):
        chino.delete(using=database)


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0034_corregir_textos_catalogo'),
    ]

    operations = [
        migrations.RunPython(
            consolidate_chino_categories,
            restore_chino_categories,
        ),
    ]
