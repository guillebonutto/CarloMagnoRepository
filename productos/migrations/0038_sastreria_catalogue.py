from django.db import migrations
from django.db.models import Q


def _style(Estilo, name, using, order):
    estilo = Estilo.objects.using(using).filter(nombre__iexact=name).order_by('pk').first()
    if estilo:
        return estilo
    return Estilo.objects.using(using).create(
        nombre=name,
        order=order,
        esta_activo=True,
    )


def _flatten_children(Categoria, Producto, parent_id, destination_id, using):
    children = list(
        Categoria.objects.using(using).filter(parent_id=parent_id).order_by('pk')
    )
    for child in children:
        Producto.objects.using(using).filter(categoria_id=child.pk).update(
            categoria_id=destination_id,
        )
        _flatten_children(Categoria, Producto, child.pk, destination_id, using)
        child.delete(using=using)


def _category_under(Categoria, Producto, Sastreria, name, aliases, using):
    roots = Categoria.objects.using(using).filter(parent__isnull=True)
    root = roots.filter(nombre__in=aliases).order_by('pk').first()
    destination = (
        Categoria.objects.using(using)
        .filter(parent_id=Sastreria.pk, nombre__iexact=name)
        .order_by('pk')
        .first()
    )

    if root:
        if destination and destination.pk != root.pk:
            Producto.objects.using(using).filter(categoria_id=destination.pk).update(
                categoria_id=root.pk,
            )
            _flatten_children(Categoria, Producto, destination.pk, root.pk, using)
            destination.delete(using=using)
        root.nombre = name
        root.parent_id = Sastreria.pk
        root.save(using=using, update_fields=['nombre', 'parent'])
        destination = root
    elif destination is None:
        destination = Categoria.objects.using(using).create(
            nombre=name,
            parent_id=Sastreria.pk,
        )

    _flatten_children(Categoria, Producto, destination.pk, destination.pk, using)
    return destination


def apply_sastreria_catalogue(apps, schema_editor):
    Categoria = apps.get_model('productos', 'Categoria')
    Producto = apps.get_model('productos', 'Producto')
    Estilo = apps.get_model('productos', 'Estilo')
    Tipo = apps.get_model('productos', 'Tipo')
    using = schema_editor.connection.alias

    next_order = (
        Estilo.objects.using(using).order_by('-order')
        .values_list('order', flat=True)
        .first()
    )
    next_order = (next_order if next_order is not None else -1) + 1
    clasico = _style(Estilo, 'Clásico', using, next_order)
    corte_chino = _style(Estilo, 'Corte Chino', using, next_order + 1)
    slim = _style(Estilo, 'Slim / Entallado', using, next_order + 2)

    Sastreria = (
        Categoria.objects.using(using)
        .filter(nombre__iexact='Sastrería', parent__isnull=True)
        .order_by('pk')
        .first()
    )
    if Sastreria is None:
        Sastreria = Categoria.objects.using(using).create(nombre='Sastrería')

    ambos = _category_under(
        Categoria, Producto, Sastreria, 'Ambos', ('Ambos',), using,
    )
    sacos = _category_under(
        Categoria,
        Producto,
        Sastreria,
        'Sacos / Blazers',
        ('Sacos/Blazers', 'Sacos / Blazers'),
        using,
    )
    pantalones = (
        Categoria.objects.using(using)
        .filter(parent_id=Sastreria.pk, nombre__iexact='Pantalones')
        .order_by('pk')
        .first()
    )
    if pantalones is None:
        pantalones = Categoria.objects.using(using).create(
            nombre='Pantalones',
            parent_id=Sastreria.pk,
        )

    pantalones_generales = (
        Categoria.objects.using(using)
        .filter(nombre__iexact='Pantalones', parent__isnull=True)
        .order_by('pk')
        .first()
    )
    if pantalones_generales:
        chinos = Categoria.objects.using(using).filter(
            parent_id=pantalones_generales.pk,
            nombre__iexact='Chino',
        )
        for chino in chinos:
            Producto.objects.using(using).filter(categoria_id=chino.pk).update(
                categoria_id=pantalones.pk,
                estilo_id=corte_chino.pk,
            )
            _flatten_children(Categoria, Producto, chino.pk, pantalones.pk, using)
            chino.delete(using=using)

        vestir = Producto.objects.using(using).filter(
            categoria_id=pantalones_generales.pk,
        ).filter(
            Q(nombre__icontains='vestir') | Q(tipo__nombre__iexact='Vestir')
        )
        tipo_vestir_ids = set(
            Tipo.objects.using(using)
            .filter(nombre__iexact='Vestir')
            .values_list('pk', flat=True)
        )
        for producto in vestir:
            producto.categoria_id = pantalones.pk
            producto.estilo_id = clasico.pk
            if producto.tipo_id in tipo_vestir_ids:
                producto.tipo_id = None
            producto.save(using=using, update_fields=['categoria', 'estilo', 'tipo'])

    Producto.objects.using(using).filter(
        categoria_id__in=(ambos.pk, sacos.pk),
        nombre__icontains='slim',
    ).update(estilo_id=slim.pk)


def restore_catalogue(apps, schema_editor):
    Categoria = apps.get_model('productos', 'Categoria')
    Producto = apps.get_model('productos', 'Producto')
    Estilo = apps.get_model('productos', 'Estilo')
    Tipo = apps.get_model('productos', 'Tipo')
    using = schema_editor.connection.alias

    Sastreria = (
        Categoria.objects.using(using)
        .filter(nombre__iexact='Sastrería', parent__isnull=True)
        .order_by('pk')
        .first()
    )
    if Sastreria is None:
        return

    ambos = Categoria.objects.using(using).filter(
        parent_id=Sastreria.pk,
        nombre__iexact='Ambos',
    ).order_by('pk').first()
    if ambos:
        ambo = Categoria.objects.using(using).create(
            nombre='Ambo',
            parent_id=ambos.pk,
        )
        Producto.objects.using(using).filter(categoria_id=ambos.pk).update(
            categoria_id=ambo.pk,
        )
        ambos.parent_id = None
        ambos.save(using=using, update_fields=['parent'])

    sacos = Categoria.objects.using(using).filter(
        parent_id=Sastreria.pk,
        nombre__iexact='Sacos / Blazers',
    ).order_by('pk').first()
    if sacos:
        saco_sport = Categoria.objects.using(using).create(
            nombre='Saco Sport',
            parent_id=sacos.pk,
        )
        Producto.objects.using(using).filter(categoria_id=sacos.pk).update(
            categoria_id=saco_sport.pk,
        )
        sacos.nombre = 'Sacos/Blazers'
        sacos.parent_id = None
        sacos.save(using=using, update_fields=['nombre', 'parent'])

    pantalones_sastreria = Categoria.objects.using(using).filter(
        parent_id=Sastreria.pk,
        nombre__iexact='Pantalones',
    ).order_by('pk').first()
    pantalones_generales = Categoria.objects.using(using).filter(
        nombre__iexact='Pantalones',
        parent__isnull=True,
    ).order_by('pk').first()
    if pantalones_sastreria:
        if pantalones_generales is None:
            pantalones_generales = Categoria.objects.using(using).create(
                nombre='Pantalones',
            )
        chino_style = Estilo.objects.using(using).filter(
            nombre__iexact='Corte Chino',
        ).order_by('pk').first()
        if chino_style:
            chinos = Categoria.objects.using(using).create(
                nombre='Chino',
                parent_id=pantalones_generales.pk,
            )
            Producto.objects.using(using).filter(
                categoria_id=pantalones_sastreria.pk,
                estilo_id=chino_style.pk,
            ).update(categoria_id=chinos.pk)
        Producto.objects.using(using).filter(
            categoria_id=pantalones_sastreria.pk,
        ).update(categoria_id=pantalones_generales.pk)

        tipo_vestir = Tipo.objects.using(using).filter(
            nombre__iexact='Vestir',
        ).order_by('pk').first()
        if tipo_vestir:
            Producto.objects.using(using).filter(
                categoria_id=pantalones_generales.pk,
                nombre__icontains='vestir',
                tipo__isnull=True,
            ).update(tipo_id=tipo_vestir.pk)
        pantalones_sastreria.delete(using=using)

    Sastreria.delete(using=using)


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0037_alter_estilo_options_alter_producto_estilo'),
    ]

    operations = [
        migrations.RunPython(apply_sastreria_catalogue, restore_catalogue),
    ]
