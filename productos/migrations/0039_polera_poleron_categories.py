from django.db import migrations
from django.db.models import Q


def _find_category(Categoria, name, parent_id, using):
    return (
        Categoria.objects.using(using)
        .filter(nombre__iexact=name, parent_id=parent_id)
        .order_by('pk')
        .first()
    )


def _get_or_create_type(Tipo, name, using):
    fabric = Tipo.objects.using(using).filter(nombre__iexact=name).order_by('pk').first()
    if fabric:
        return fabric
    order = (
        Tipo.objects.using(using).order_by('-order')
        .values_list('order', flat=True)
        .first()
    )
    return Tipo.objects.using(using).create(
        nombre=name,
        order=(order if order is not None else -1) + 1,
        esta_activo=True,
    )


def _move_products(Producto, source, destination, fabric, poleron, using):
    for producto in Producto.objects.using(using).filter(categoria_id=source.pk):
        destination_category = (
            poleron
            if producto.nombre
            and ('poleron' in producto.nombre.casefold() or 'polerón' in producto.nombre.casefold())
            else destination
        )
        producto.categoria_id = destination_category.pk
        if fabric and not producto.tipo_id:
            producto.tipo_id = fabric.pk
        producto.save(using=using, update_fields=['categoria', 'tipo'])


def reorganize_polera_poleron(apps, schema_editor):
    Categoria = apps.get_model('productos', 'Categoria')
    Producto = apps.get_model('productos', 'Producto')
    Tipo = apps.get_model('productos', 'Tipo')
    using = schema_editor.connection.alias

    sweaters = (
        Categoria.objects.using(using)
        .filter(nombre__in=('Sweaters', 'Sweaters / Tejidos'), parent__isnull=True)
        .order_by('pk')
        .first()
    )
    if sweaters is None:
        sweaters = Categoria.objects.using(using).create(nombre='Sweaters / Tejidos')
    else:
        sweaters.nombre = 'Sweaters / Tejidos'
        sweaters.save(using=using, update_fields=['nombre'])

    buzos = (
        Categoria.objects.using(using)
        .filter(nombre__iexact='Buzos', parent__isnull=True)
        .order_by('pk')
        .first()
    )
    if buzos is None:
        buzos = Categoria.objects.using(using).create(nombre='Buzos')

    polera = _find_category(Categoria, 'Polera', sweaters.pk, using)
    if polera is None:
        polera = Categoria.objects.using(using).create(
            nombre='Polera',
            parent_id=sweaters.pk,
        )
    poleron = _find_category(Categoria, 'Polerón', buzos.pk, using)
    if poleron is None:
        poleron = Categoria.objects.using(using).create(
            nombre='Polerón',
            parent_id=buzos.pk,
        )

    algodon = _get_or_create_type(Tipo, 'Algodón', using)
    lana = _get_or_create_type(Tipo, 'Lana', using)

    legacy_categories = list(
        Categoria.objects.using(using).filter(
            parent_id=sweaters.pk,
            nombre__in=(
                'Polera Algodón',
                'Polera Algodon',
                'Polera Lana',
            ),
        ).order_by('pk')
    )
    for legacy in legacy_categories:
        fabric = (
            algodon
            if 'algodon' in legacy.nombre.casefold() or 'algodón' in legacy.nombre.casefold()
            else lana
        )
        _move_products(
            Producto,
            legacy,
            polera,
            fabric,
            poleron,
            using,
        )
        legacy.delete(using=using)


def restore_polera_poleron(apps, schema_editor):
    Categoria = apps.get_model('productos', 'Categoria')
    Producto = apps.get_model('productos', 'Producto')
    Tipo = apps.get_model('productos', 'Tipo')
    using = schema_editor.connection.alias

    sweaters = (
        Categoria.objects.using(using)
        .filter(nombre__iexact='Sweaters / Tejidos', parent__isnull=True)
        .order_by('pk')
        .first()
    )
    buzos = (
        Categoria.objects.using(using)
        .filter(nombre__iexact='Buzos', parent__isnull=True)
        .order_by('pk')
        .first()
    )
    if sweaters is None:
        return

    polera = _find_category(Categoria, 'Polera', sweaters.pk, using)
    polera_algodon = Categoria.objects.using(using).create(
        nombre='Polera Algodón',
        parent_id=sweaters.pk,
    )
    polera_lana = Categoria.objects.using(using).create(
        nombre='Polera Lana',
        parent_id=sweaters.pk,
    )
    algodon = Tipo.objects.using(using).filter(nombre__iexact='Algodón').order_by('pk').first()
    lana = Tipo.objects.using(using).filter(nombre__iexact='Lana').order_by('pk').first()

    if polera:
        if algodon:
            Producto.objects.using(using).filter(
                categoria_id=polera.pk,
                tipo_id=algodon.pk,
            ).update(categoria_id=polera_algodon.pk, tipo_id=None)
        if lana:
            Producto.objects.using(using).filter(
                categoria_id=polera.pk,
                tipo_id=lana.pk,
            ).update(categoria_id=polera_lana.pk, tipo_id=None)
        Producto.objects.using(using).filter(
            categoria_id=polera.pk,
        ).update(categoria_id=polera_lana.pk)
        polera.delete(using=using)

    if buzos:
        poleron = _find_category(Categoria, 'Polerón', buzos.pk, using)
        if poleron:
            moved = Producto.objects.using(using).filter(categoria_id=poleron.pk)
            if lana:
                moved.filter(tipo_id=lana.pk).update(tipo_id=None)
            moved.update(categoria_id=polera_lana.pk)
            poleron.delete(using=using)

    sweaters.nombre = 'Sweaters'
    sweaters.save(using=using, update_fields=['nombre'])


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0038_sastreria_catalogue'),
    ]

    operations = [
        migrations.RunPython(reorganize_polera_poleron, restore_polera_poleron),
    ]
